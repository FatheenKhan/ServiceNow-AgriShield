"""Scenario run activation and reset for a simulated external system.

The Scenario Orchestrator activates one scenario run in each of the four systems
with the same ``scenario_id``, ``farm_id`` and ``correlation_id``. Each system:

* captures a **snapshot** of the farm's current state in that system,
* **applies** its part of the scenario configuration,
* on **reset**, restores the snapshot (only for that farm; other farms untouched).

Only one run is active per farm. Activating a new run on a farm first restores the
previous run's snapshot (status ``SUPERSEDED``), so every run starts from the same
baseline and runs never leak into each other.

A service plugs in with a :class:`ScenarioAdapter`, a request model subclassing
:class:`ScenarioActivationBase` (adding a typed ``state`` field) and a table using
:class:`ScenarioRunMixin`.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Protocol

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_serializer
from sqlalchemy import String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from shared.utilities.database import get_db
from shared.utilities.errors import ApiError
from shared.utilities.ids import CORRELATION_ID_PATTERN, FARM_ID_PATTERN, SCENARIO_ID_PATTERN
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import to_iso_utc, utc_now

logger = logging.getLogger(__name__)

SCENARIO_KEY_PATTERN = r"^[A-Z][A-Z0-9_]{2,39}$"


class ScenarioRunStatus(str, Enum):
    ACTIVE = "ACTIVE"
    RESET = "RESET"
    SUPERSEDED = "SUPERSEDED"


class ScenarioRunMixin:
    scenario_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scenario_key: Mapped[str] = mapped_column(String(40))
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    correlation_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), index=True)
    started_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    snapshot_json: Mapped[str] = mapped_column(Text)
    applied_json: Mapped[str] = mapped_column(Text)
    activated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    reset_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reset_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class ScenarioActivationBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(pattern=SCENARIO_ID_PATTERN, examples=["SCN-3F2A9C1B7D10"])
    scenario_key: str = Field(pattern=SCENARIO_KEY_PATTERN, examples=["INSECT_INFESTATION"])
    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    correlation_id: str = Field(pattern=CORRELATION_ID_PATTERN)
    started_by: str | None = Field(default=None, max_length=100)


class ScenarioRunResponse(BaseModel):
    scenario_id: str
    scenario_key: str
    farm_id: str
    correlation_id: str
    status: ScenarioRunStatus
    started_by: str | None
    activated_at: datetime
    reset_at: datetime | None
    reset_reason: str | None
    applied: dict[str, Any]
    simulated: bool = True

    @field_serializer("activated_at", "reset_at")
    def _ts(self, value: datetime | None) -> str | None:
        return to_iso_utc(value)


class ScenarioAdapter(Protocol):
    def snapshot(self, db: Session, farm_id: str) -> dict[str, Any]:
        """Serializable copy of everything this system holds for ``farm_id``."""

    def apply(self, db: Session, farm_id: str, state: Any, scenario_id: str) -> dict[str, Any]:
        """Apply the scenario state; return a summary of the resulting state."""

    def restore(self, db: Session, farm_id: str, snapshot: dict[str, Any], scenario_id: str) -> None:
        """Put ``farm_id`` back exactly as captured in ``snapshot``."""


def _run_response(run: Any) -> ScenarioRunResponse:
    return ScenarioRunResponse(
        scenario_id=run.scenario_id,
        scenario_key=run.scenario_key,
        farm_id=run.farm_id,
        correlation_id=run.correlation_id,
        status=ScenarioRunStatus(run.status),
        started_by=run.started_by,
        activated_at=run.activated_at,
        reset_at=run.reset_at,
        reset_reason=run.reset_reason,
        applied=json.loads(run.applied_json),
    )


def _hash(request: BaseModel) -> str:
    canonical = json.dumps(request.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _restore(db: Session, adapter: ScenarioAdapter, run: Any, status: ScenarioRunStatus, reason: str) -> None:
    adapter.restore(db, run.farm_id, json.loads(run.snapshot_json), run.scenario_id)
    run.status = status.value
    run.reset_at = utc_now()
    run.reset_reason = reason[:200]


def build_scenario_router(
    adapter: ScenarioAdapter,
    request_model: type[ScenarioActivationBase],
    run_model: type,
    require_orchestrator: Callable[..., Any],
    require_reader: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/scenario-runs", tags=["Scenario runs"])

    def activate(body, db: Session = Depends(get_db), _client=Depends(require_orchestrator)) -> JSONResponse:
        fingerprint = _hash(body)
        existing = db.get(run_model, body.scenario_id)
        if existing is not None:
            if existing.request_hash != fingerprint:
                raise ApiError(409, "SCENARIO_CONFLICT", f"Scenario run {body.scenario_id} was already activated with different content.")
            if existing.status != ScenarioRunStatus.ACTIVE.value:
                raise ApiError(409, "SCENARIO_ALREADY_RESET", f"Scenario run {body.scenario_id} was reset; start a new run.")
            return JSONResponse(status_code=200, content=_run_response(existing).model_dump(mode="json"))
        try:
            previous = db.scalar(
                select(run_model).where(run_model.farm_id == body.farm_id, run_model.status == ScenarioRunStatus.ACTIVE.value)
            )
            if previous is not None:
                _restore(db, adapter, previous, ScenarioRunStatus.SUPERSEDED, f"Superseded by {body.scenario_id}")
                db.flush()
                logger.info("Scenario run %s superseded by %s on %s", previous.scenario_id, body.scenario_id, body.farm_id)
            snapshot = adapter.snapshot(db, body.farm_id)
            applied = adapter.apply(db, body.farm_id, body.state, body.scenario_id)  # type: ignore[attr-defined]
            run = run_model(
                scenario_id=body.scenario_id,
                scenario_key=body.scenario_key,
                farm_id=body.farm_id,
                correlation_id=body.correlation_id,
                status=ScenarioRunStatus.ACTIVE.value,
                started_by=body.started_by,
                request_hash=fingerprint,
                snapshot_json=json.dumps(snapshot),
                applied_json=json.dumps(applied),
            )
            db.add(run)
            db.commit()
        except Exception:
            db.rollback()
            raise
        logger.info("Scenario run %s (%s) activated on %s", run.scenario_id, run.scenario_key, run.farm_id)
        return JSONResponse(status_code=201, content=_run_response(run).model_dump(mode="json"))

    # Annotations are strings under `from __future__ import annotations`; give FastAPI
    # the concrete request model so the body is parsed and validated.
    activate.__annotations__["body"] = request_model
    router.add_api_route(
        "",
        activate,
        methods=["POST"],
        status_code=201,
        response_model=ScenarioRunResponse,
        summary="Activate a scenario run for a farm (orchestrator only)",
    )

    @router.post("/{scenario_id}/reset", response_model=ScenarioRunResponse, summary="Reset a scenario run (restores the farm's previous state)")
    def reset(scenario_id: str, db: Session = Depends(get_db), _client=Depends(require_orchestrator)) -> ScenarioRunResponse:
        run = db.get(run_model, scenario_id)
        if run is None:
            raise ApiError(404, "SCENARIO_NOT_FOUND", f"Scenario run {scenario_id} was not found.")
        if run.status == ScenarioRunStatus.ACTIVE.value:
            try:
                _restore(db, adapter, run, ScenarioRunStatus.RESET, "Reset requested")
                db.commit()
            except Exception:
                db.rollback()
                raise
            logger.info("Scenario run %s reset on %s", run.scenario_id, run.farm_id)
        return _run_response(run)

    @router.get("/{scenario_id}", response_model=ScenarioRunResponse, summary="Get a scenario run")
    def get_run(scenario_id: str, db: Session = Depends(get_db), _client=Depends(require_reader)) -> ScenarioRunResponse:
        run = db.get(run_model, scenario_id)
        if run is None:
            raise ApiError(404, "SCENARIO_NOT_FOUND", f"Scenario run {scenario_id} was not found.")
        return _run_response(run)

    @router.get("", response_model=list[ScenarioRunResponse], summary="List scenario runs (newest first)")
    def list_runs(
        farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
        status: ScenarioRunStatus | None = None,
        limit: int = Query(default=20, ge=1, le=200),
        db: Session = Depends(get_db),
        _client=Depends(require_reader),
    ) -> list[ScenarioRunResponse]:
        query = select(run_model).order_by(run_model.activated_at.desc()).limit(limit)
        if farm_id:
            query = query.where(run_model.farm_id == farm_id)
        if status:
            query = query.where(run_model.status == status.value)
        return [_run_response(r) for r in db.scalars(query)]

    return router


def active_scenario(db: Session, run_model: type, farm_id: str) -> Any | None:
    """The active scenario run for a farm, if any."""
    return db.scalar(select(run_model).where(run_model.farm_id == farm_id, run_model.status == ScenarioRunStatus.ACTIVE.value))


def resolve_scenario_correlation(
    db: Session, run_model: type, farm_id: str, scenario_id: str | None, correlation_id: str | None
) -> str | None:
    """Validate a scenario reference on an event; return the correlation ID to use.

    An event that names a scenario run must belong to the farm's *active* run in this
    system and must carry that run's correlation ID (or none, in which case the run's
    correlation ID is used), so every event of a run is correlated in ServiceNow.
    """
    if scenario_id is None:
        return correlation_id
    run = active_scenario(db, run_model, farm_id)
    if run is None or run.scenario_id != scenario_id:
        raise ApiError(409, "SCENARIO_NOT_ACTIVE", f"Scenario run {scenario_id} is not the active run for {farm_id}.")
    if correlation_id and correlation_id != run.correlation_id:
        raise ApiError(400, "CORRELATION_MISMATCH", f"Scenario run {scenario_id} uses correlation ID {run.correlation_id}.")
    return run.correlation_id
