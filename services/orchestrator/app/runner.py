"""Executes a scenario run: activate in all four systems, send events, record every step.

Sequence (CLAUDE.md 20.2):

1. Reset the farm's previous active run in all four systems (status SUPERSEDED).
2. Activate the new run in Drone, IoT, Weather and Resource with the same
   scenario_id / farm_id / correlation_id. If any activation fails, the systems
   already activated are reset again (rollback) and the run is FAILED.
3. Send events to ServiceNow through the owning systems: the drone observation, then
   an IoT alert per threshold breach and a weather alert if flight is not SUITABLE —
   both decided by those systems' own rules, not by the orchestrator.

Every HTTP call is stored as a step with its real status code and response.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.orchestrator.app.models import RunRecord
from services.orchestrator.app.scenario_config import SYSTEMS, ScenarioConfig, activation_payloads, drone_event
from services.orchestrator.app.systems import SYSTEM_LABELS, CallResult, SystemsClient
from shared.utilities.time import to_iso_utc, utc_now

logger = logging.getLogger(__name__)


class RunStatus:
    PENDING = "PENDING"
    ACTIVATING = "ACTIVATING"
    SENDING_EVENTS = "SENDING_EVENTS"
    ACTIVE = "ACTIVE"
    ACTIVE_WITH_ERRORS = "ACTIVE_WITH_ERRORS"
    FAILED = "FAILED"
    RESETTING = "RESETTING"
    RESET = "RESET"
    RESET_INCOMPLETE = "RESET_INCOMPLETE"
    SUPERSEDED = "SUPERSEDED"


LIVE_STATUSES = {RunStatus.ACTIVE, RunStatus.ACTIVE_WITH_ERRORS, RunStatus.RESET_INCOMPLETE}
BUSY_STATUSES = {RunStatus.PENDING, RunStatus.ACTIVATING, RunStatus.SENDING_EVENTS, RunStatus.RESETTING}
MAX_BODY_CHARS = 6000


def _trim(value: Any) -> Any:
    text = json.dumps(value, default=str)
    if len(text) <= MAX_BODY_CHARS:
        return value
    return {"truncated": True, "preview": text[:MAX_BODY_CHARS]}


class RunRecorder:
    """Appends steps to a run and commits after each one so the UI sees live progress."""

    def __init__(self, db: Session, run: RunRecord) -> None:
        self.db = db
        self.run = run
        self.steps: list[dict[str, Any]] = json.loads(run.steps_json or "[]")
        self.results: dict[str, Any] = json.loads(run.results_json or "{}")

    def status(self, status: str) -> None:
        self.run.status = status
        self._save()

    def step(self, phase: str, title: str, result: CallResult | None = None, status: str | None = None, message: str | None = None) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "index": len(self.steps) + 1,
            "phase": phase,
            "title": title,
            "at": to_iso_utc(utc_now()),
            "status": status or ("OK" if result is None or result.ok else "FAILED"),
            "message": message,
        }
        if result is not None:
            entry.update(
                system=result.system,
                system_label=SYSTEM_LABELS[result.system],
                method=result.method,
                path=result.path,
                http_status=result.status_code,
                duration_ms=result.duration_ms,
                request=_trim(result.request),
                response=_trim(result.body),
                error=result.error,
            )
        self.steps.append(entry)
        self._save()
        return entry

    def result(self, key: str, value: Any) -> None:
        self.results[key] = value
        self._save()

    def _save(self) -> None:
        self.run.steps_json = json.dumps(self.steps, default=str)
        self.run.results_json = json.dumps(self.results, default=str)
        self.db.commit()


def _reset_in_systems(systems: SystemsClient, recorder: RunRecorder, scenario_id: str, correlation_id: str, phase: str, which=SYSTEMS) -> bool:
    all_ok = True
    for system in which:
        res = systems.call(system, "POST", f"/api/v1/scenario-runs/{scenario_id}/reset", correlation_id=correlation_id)
        if res.ok:
            recorder.step(phase, f"{SYSTEM_LABELS[system]}: restored the farm's previous state", res)
        elif res.status_code == 404:
            recorder.step(phase, f"{SYSTEM_LABELS[system]}: run was not active here", res, status="SKIPPED")
        else:
            all_ok = False
            recorder.step(phase, f"{SYSTEM_LABELS[system]}: reset failed", res)
    return all_ok


def supersede_previous(db: Session, systems: SystemsClient, recorder: RunRecorder, farm_id: str) -> None:
    previous = db.scalars(
        select(RunRecord).where(
            RunRecord.farm_id == farm_id,
            RunRecord.scenario_id != recorder.run.scenario_id,
            RunRecord.status.in_(LIVE_STATUSES),
        )
    ).all()
    for old in previous:
        prev_recorder = RunRecorder(db, old)
        ok = _reset_in_systems(systems, recorder, old.scenario_id, old.correlation_id, "SUPERSEDE")
        prev_recorder.step("SUPERSEDE", f"Superseded by run {recorder.run.scenario_id}", status="OK" if ok else "FAILED")
        old.reset_at = utc_now()
        prev_recorder.status(RunStatus.SUPERSEDED if ok else RunStatus.RESET_INCOMPLETE)


def _event_step(recorder: RunRecorder, title: str, res: CallResult) -> dict[str, Any]:
    body = res.body if isinstance(res.body, dict) else {}
    delivery = body.get("delivery_status")
    if delivery == "DELIVERED":
        status, message = "OK", None
    elif delivery:
        status = "WARNING"
        message = f"Stored by the {SYSTEM_LABELS[res.system]} system but not delivered to ServiceNow ({delivery}). {body.get('last_error') or ''}".strip()
    else:
        status, message = "FAILED", res.error
    step = recorder.step("EVENTS", title, res, status=status, message=message)
    sn = body.get("servicenow") or {}
    return {
        "system": res.system,
        "event_id": body.get("event_id"),
        "event_type": body.get("event_type"),
        "delivery_status": delivery or "NOT_STORED",
        "servicenow_http_status": body.get("servicenow_http_status"),
        "servicenow_status": sn.get("status"),
        "incident_number": sn.get("incident_number"),
        "step": step["index"],
    }


def execute_run(db: Session, systems: SystemsClient, run: RunRecord) -> None:
    recorder = RunRecorder(db, run)
    config = ScenarioConfig.model_validate_json(run.config_json)
    try:
        recorder.status(RunStatus.ACTIVATING)
        supersede_previous(db, systems, recorder, run.farm_id)

        payloads = activation_payloads(config, run.scenario_id, run.correlation_id, run.started_by)
        activated: list[str] = []
        applied: dict[str, Any] = {}
        for system in SYSTEMS:
            res = systems.call(system, "POST", "/api/v1/scenario-runs", json=payloads[system], correlation_id=run.correlation_id)
            recorder.step("ACTIVATE", f"{SYSTEM_LABELS[system]}: activate scenario", res)
            if not res.ok:
                recorder.step("ROLLBACK", "Activation failed - restoring the systems already activated", status="WARNING")
                _reset_in_systems(systems, recorder, run.scenario_id, run.correlation_id, "ROLLBACK", activated)
                recorder.result("failure", {"system": system, "error": res.error, "error_code": res.error_code})
                recorder.status(RunStatus.FAILED)
                return
            activated.append(system)
            applied[system] = res.body.get("applied", {}) if isinstance(res.body, dict) else {}
        recorder.result("applied", applied)
        recorder.result("derived", derive(applied))

        recorder.status(RunStatus.SENDING_EVENTS)
        events: list[dict[str, Any]] = []
        res = systems.call("drone", "POST", "/api/v1/events", json=drone_event(config, run.scenario_id), correlation_id=run.correlation_id)
        events.append(_event_step(recorder, f"Drone: {drone_event(config, run.scenario_id)['event_type']} sent to ServiceNow", res))

        for breach in applied.get("iot", {}).get("breaches", []):
            payload = {
                "farm_id": run.farm_id,
                "reading_id": breach["reading_id"],
                "scenario_id": run.scenario_id,
                "event_id": f"{run.scenario_id}-iot-{breach['reading_type']}",
            }
            res = systems.call("iot", "POST", "/api/v1/alerts", json=payload, correlation_id=run.correlation_id)
            events.append(_event_step(recorder, f"IoT: {breach['reading_type']} threshold alert sent to ServiceNow", res))
        if not applied.get("iot", {}).get("breaches"):
            recorder.step("EVENTS", "IoT: all readings within thresholds - no alert", status="SKIPPED")

        suitability = applied.get("weather", {}).get("flight_suitability")
        if suitability and suitability != "SUITABLE":
            payload = {"farm_id": run.farm_id, "scenario_id": run.scenario_id, "event_id": f"{run.scenario_id}-weather"}
            res = systems.call("weather", "POST", "/api/v1/alerts", json=payload, correlation_id=run.correlation_id)
            events.append(_event_step(recorder, f"Weather: {suitability} flight conditions alert sent to ServiceNow", res))
        else:
            recorder.step("EVENTS", "Weather: flight SUITABLE - no alert", status="SKIPPED")

        recorder.result("events", events)
        incidents = sorted({e["incident_number"] for e in events if e.get("incident_number")})
        recorder.result("servicenow", {"incident_numbers": incidents, "all_delivered": all(e["delivery_status"] == "DELIVERED" for e in events)})
        recorder.status(RunStatus.ACTIVE if all(e["delivery_status"] == "DELIVERED" for e in events) else RunStatus.ACTIVE_WITH_ERRORS)
    except Exception as exc:  # pragma: no cover - defensive: never leave a run stuck
        logger.exception("Run %s failed unexpectedly", run.scenario_id)
        db.rollback()
        recorder.step("ERROR", "Unexpected orchestrator error", status="FAILED", message=str(exc)[:500])
        recorder.status(RunStatus.FAILED)


def reset_run(db: Session, systems: SystemsClient, run: RunRecord) -> None:
    recorder = RunRecorder(db, run)
    recorder.status(RunStatus.RESETTING)
    ok = _reset_in_systems(systems, recorder, run.scenario_id, run.correlation_id, "RESET")
    recorder.step(
        "RESET",
        "ServiceNow records are kept for audit (marking them as a reset run is a later ServiceNow phase)",
        status="SKIPPED",
    )
    run.reset_at = utc_now()
    recorder.status(RunStatus.RESET if ok else RunStatus.RESET_INCOMPLETE)


def derive(applied: dict[str, Any]) -> dict[str, Any]:
    """Pick out the values the systems' own rules computed (shown in the UI)."""
    drone = applied.get("drone", {})
    iot = applied.get("iot", {})
    weather = applied.get("weather", {})
    resource = applied.get("resource", {})
    plan = resource.get("treatment_plan") or {}
    rec = plan.get("recommended") or {}
    return {
        "drone": {"eligible_drones": drone.get("eligible_drones"), "min_mission_battery_percent": drone.get("min_mission_battery_percent"),
                  "drones": drone.get("drones", [])},
        "iot": {"status": iot.get("status"), "breaches": [
            {"sensor_id": b["sensor_id"], "reading_type": b["reading_type"], "value": b["value"], "unit": b["unit"],
             "threshold": b["threshold"], "comparison": b["comparison"]} for b in iot.get("breaches", [])
        ]},
        "weather": {"flight_suitability": weather.get("flight_suitability"), "reasons": weather.get("reasons", [])},
        "resource": {
            "stock_status": plan.get("stock_status"),
            "resource_id": rec.get("resource_id"),
            "name": rec.get("name"),
            "required_quantity": rec.get("required_quantity"),
            "available_quantity": rec.get("available_quantity"),
            "shortfall": rec.get("shortfall"),
            "unit": rec.get("unit"),
        } if plan else {"stock_status": "NOT_EVALUATED"},
    }


RunExecutor = Callable[[str], None]
