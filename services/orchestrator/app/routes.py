from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.orchestrator.app.generator import validation_errors
from services.orchestrator.app.models import RunRecord
from services.orchestrator.app.runner import BUSY_STATUSES, LIVE_STATUSES, RunStatus, execute_run, reset_run
from services.orchestrator.app.scenario_config import (
    SYSTEMS,
    ScenarioConfig,
    activation_payloads,
    planned_events,
    warnings_for,
)
from services.orchestrator.app.systems import SYSTEM_LABELS, SystemsClient
from shared.utilities.database import get_db
from shared.utilities.errors import ApiError
from shared.utilities.ids import FARM_ID_PATTERN, new_correlation_id, new_scenario_id
from shared.utilities.time import to_iso_utc

router = APIRouter(prefix="/api")


def systems(request: Request) -> SystemsClient:
    return request.app.state.systems


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config: dict[str, Any]
    started_by: str | None = Field(default=None, max_length=100)


class RunRequest(PreviewRequest):
    pass


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=10, max_length=2000)


def run_view(run: RunRecord, include_config: bool = True) -> dict[str, Any]:
    view = {
        "scenario_id": run.scenario_id,
        "scenario_key": run.scenario_key,
        "title": run.title,
        "source": run.source,
        "farm_id": run.farm_id,
        "correlation_id": run.correlation_id,
        "status": run.status,
        "busy": run.status in BUSY_STATUSES,
        "live": run.status in LIVE_STATUSES,
        "started_by": run.started_by,
        "created_at": to_iso_utc(run.created_at),
        "updated_at": to_iso_utc(run.updated_at),
        "reset_at": to_iso_utc(run.reset_at),
        "results": json.loads(run.results_json or "{}"),
        "simulated": True,
    }
    if include_config:
        view["config"] = json.loads(run.config_json)
        view["steps"] = json.loads(run.steps_json or "[]")
    return view


def _validate(config: dict[str, Any]) -> tuple[ScenarioConfig | None, list[dict[str, str]]]:
    try:
        return ScenarioConfig.model_validate(config), []
    except ValidationError as exc:
        return None, validation_errors(exc)


@router.get("/health", tags=["Orchestrator"], summary="Orchestrator health")
def health(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "service": "scenario-orchestrator",
        "presets": len(request.app.state.presets),
        "claude_generation_configured": settings.claude_configured,
        "systems_api_key_configured": bool(settings.systems_api_key.get_secret_value()),
    }


@router.get("/systems", tags=["Orchestrator"], summary="Connectivity of the four simulated systems")
def system_status(request: Request) -> dict[str, Any]:
    client = systems(request)
    out = []
    for system in SYSTEMS:
        res = client.health(system)
        body = res.body if isinstance(res.body, dict) else {}
        out.append({
            "system": system,
            "label": SYSTEM_LABELS[system],
            "url": client.urls[system],
            "reachable": res.ok,
            "latency_ms": res.duration_ms,
            "servicenow_events_configured": body.get("servicenow_events_configured"),
            "error": res.error,
        })
    return {"systems": out}


@router.get("/scenarios", tags=["Scenarios"], summary="Preset scenarios")
def list_scenarios(request: Request) -> dict[str, Any]:
    return {"scenarios": request.app.state.presets}


@router.get("/generator", tags=["Scenarios"], summary="Claude generation status")
def generator_status(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    return {
        "configured": settings.claude_configured,
        "model": settings.claude_model if settings.claude_configured else None,
        "message": None if settings.claude_configured else "Claude generation is not configured: set ANTHROPIC_API_KEY in .env and restart the orchestrator.",
    }


@router.post("/scenarios/generate", tags=["Scenarios"], summary="Draft a scenario with Claude (review before running)")
def generate(body: GenerateRequest, request: Request) -> dict[str, Any]:
    generator = request.app.state.generator
    if generator is None:
        raise ApiError(503, "CLAUDE_NOT_CONFIGURED", "Claude generation is not configured: set ANTHROPIC_API_KEY and restart the orchestrator.")
    result = generator.generate(body.description)
    return {
        "config": result.config,
        "valid": result.valid,
        "errors": result.errors,
        "model": result.model,
        "attempts": result.attempts,
        "notes": result.notes,
        "simulated": True,
    }


@router.post("/scenarios/preview", tags=["Scenarios"], summary="Validate a configuration and show the four payloads")
def preview(body: PreviewRequest) -> dict[str, Any]:
    config, errors = _validate(body.config)
    if config is None:
        return {"valid": False, "errors": errors, "warnings": [], "payloads": None, "events": None}
    scenario_id, correlation_id = "SCN-PREVIEW", "corr-preview"
    return {
        "valid": True,
        "errors": [],
        "warnings": warnings_for(config),
        "payloads": activation_payloads(config, scenario_id, correlation_id, body.started_by),
        "events": planned_events(config, scenario_id),
        "note": "IDs are placeholders; a real run gets a new scenario_id and correlation_id.",
    }


@router.post("/runs", status_code=202, tags=["Runs"], summary="Start a scenario run (activates all four systems, then sends events)")
def start_run(body: RunRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)) -> JSONResponse:
    config, errors = _validate(body.config)
    if config is None:
        raise ApiError(400, "VALIDATION_ERROR", "The scenario configuration is invalid.", details=errors)
    busy = db.scalar(select(RunRecord).where(RunRecord.farm_id == config.farm.farm_id, RunRecord.status.in_(BUSY_STATUSES)))
    if busy is not None:
        raise ApiError(409, "RUN_IN_PROGRESS", f"Run {busy.scenario_id} on {busy.farm_id} is still {busy.status}.")
    run = RunRecord(
        scenario_id=new_scenario_id(),
        scenario_key=config.scenario_key,
        title=config.title,
        source=config.source.value,
        farm_id=config.farm.farm_id,
        correlation_id=new_correlation_id(),
        status=RunStatus.PENDING,
        started_by=body.started_by,
        config_json=config.model_dump_json(),
    )
    db.add(run)
    db.commit()
    background.add_task(request.app.state.execute, run.scenario_id)
    return JSONResponse(status_code=202, content=run_view(run))


@router.get("/runs", tags=["Runs"], summary="Recent runs (newest first)")
def list_runs(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    started_by: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(RunRecord).order_by(RunRecord.created_at.desc()).limit(limit)
    if farm_id:
        query = query.where(RunRecord.farm_id == farm_id)
    if started_by:
        query = query.where(RunRecord.started_by == started_by)
    return {"runs": [run_view(r, include_config=False) for r in db.scalars(query)]}


def _get_run(db: Session, scenario_id: str) -> RunRecord:
    run = db.get(RunRecord, scenario_id)
    if run is None:
        raise ApiError(404, "RUN_NOT_FOUND", f"Run {scenario_id} was not found.")
    return run


@router.get("/runs/{scenario_id}", tags=["Runs"], summary="One run with its step timeline")
def get_run(scenario_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return run_view(_get_run(db, scenario_id))


@router.post("/runs/{scenario_id}/reset", status_code=202, tags=["Runs"], summary="Reset a run (restores the farm in all four systems)")
def reset(scenario_id: str, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)) -> JSONResponse:
    run = _get_run(db, scenario_id)
    if run.status in BUSY_STATUSES:
        raise ApiError(409, "RUN_IN_PROGRESS", f"Run {scenario_id} is {run.status}; wait for it to finish.")
    if run.status not in LIVE_STATUSES:
        raise ApiError(409, "RUN_NOT_ACTIVE", f"Run {scenario_id} is {run.status}; there is nothing to reset.")
    run.status = RunStatus.RESETTING
    db.commit()
    background.add_task(request.app.state.reset, run.scenario_id)
    return JSONResponse(status_code=202, content=run_view(run))


@router.get("/farms/{farm_id}/state", tags=["Farms"], summary="What each system currently holds for a farm")
def farm_state(request: Request, farm_id: str = Path(pattern=FARM_ID_PATTERN)) -> dict[str, Any]:
    client = systems(request)
    calls = {
        "drone": ("/api/v1/drones", {"farm_id": farm_id}),
        "iot": (f"/api/v1/farms/{farm_id}/readings/latest", None),
        "weather": (f"/api/v1/flight-suitability/{farm_id}", None),
        "resource_inventory": ("/api/v1/inventory", {"farm_id": farm_id}),
        "resource_requests": ("/api/v1/resource-requests", {"farm_id": farm_id, "limit": 10}),
    }
    out: dict[str, Any] = {"farm_id": farm_id, "simulated": True}
    for key, (path, params) in calls.items():
        res = client.call(key.split("_")[0], "GET", path, params=params)
        out[key] = {"ok": res.ok, "http_status": res.status_code, "data": res.body if res.ok else None, "error": res.error}
    return out
