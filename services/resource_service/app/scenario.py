"""Scenario adapter: sets a farm depot's simulated stock and officers for a run.

On reset, stock and officers are restored and requests opened during the run are
cancelled (kept for audit, never deleted).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.resource_service.app.logic import officer_response, item_response, treatment_plan
from services.resource_service.app.models import FieldOfficer, InventoryItem, ResourceRequest
from services.resource_service.app.schemas import TERMINAL, RequestStatus, ResourceScenarioState
from shared.utilities.errors import ApiError

ITEM_FIELDS = ("name", "category", "unit", "quantity_available", "reorder_level", "treats_json", "application_rate_per_acre", "is_simulated")
OFFICER_FIELDS = ("name", "specialisation", "available", "assigned_request_id", "is_simulated")


def _restore_rows(db: Session, model, key: str, farm_id: str, saved_rows: list[dict], fields: tuple[str, ...]) -> None:
    saved = {row[key]: row for row in saved_rows}
    for row in db.scalars(select(model).where(model.farm_id == farm_id)).all():
        previous = saved.pop(getattr(row, key), None)
        if previous is None:
            db.delete(row)
            continue
        for f in fields:
            setattr(row, f, previous[f])
    for previous in saved.values():
        db.add(model(farm_id=farm_id, **previous))


class ResourceScenarioAdapter:
    def snapshot(self, db: Session, farm_id: str) -> dict[str, Any]:
        items = db.scalars(select(InventoryItem).where(InventoryItem.farm_id == farm_id)).all()
        officers = db.scalars(select(FieldOfficer).where(FieldOfficer.farm_id == farm_id)).all()
        requests = db.scalars(select(ResourceRequest.request_id).where(ResourceRequest.farm_id == farm_id)).all()
        return {
            "inventory": [{"resource_id": i.resource_id, **{f: getattr(i, f) for f in ITEM_FIELDS}} for i in items],
            "officers": [{"officer_id": o.officer_id, **{f: getattr(o, f) for f in OFFICER_FIELDS}} for o in officers],
            "request_ids": list(requests),
        }

    def apply(self, db: Session, farm_id: str, state: ResourceScenarioState, scenario_id: str) -> dict[str, Any]:
        for spec in state.inventory:
            item = db.get(InventoryItem, spec.resource_id)
            if item is not None and item.farm_id != farm_id:
                raise ApiError(409, "RESOURCE_FARM_CONFLICT", f"Resource {spec.resource_id} is held for {item.farm_id}.")
            values = spec.model_dump(mode="json")
            values["treats_json"] = json.dumps(values.pop("treats"))
            values.pop("resource_id")
            if item is None:
                db.add(InventoryItem(resource_id=spec.resource_id, farm_id=farm_id, is_simulated=True, **values))
            else:
                for k, v in values.items():
                    setattr(item, k, v)
        for spec in state.officers:
            officer = db.get(FieldOfficer, spec.officer_id)
            if officer is not None and officer.farm_id != farm_id:
                raise ApiError(409, "OFFICER_FARM_CONFLICT", f"Officer {spec.officer_id} serves {officer.farm_id}.")
            if officer is None:
                db.add(FieldOfficer(farm_id=farm_id, is_simulated=True, assigned_request_id=None, **spec.model_dump()))
            else:
                for k, v in spec.model_dump().items():
                    setattr(officer, k, v)
                officer.assigned_request_id = None
        db.flush()
        items = db.scalars(select(InventoryItem).where(InventoryItem.farm_id == farm_id).order_by(InventoryItem.resource_id)).all()
        officers = db.scalars(select(FieldOfficer).where(FieldOfficer.farm_id == farm_id).order_by(FieldOfficer.officer_id)).all()
        summary: dict[str, Any] = {
            "inventory": [item_response(i).model_dump(mode="json") for i in items],
            "officers_available": [officer_response(o).model_dump(mode="json") for o in officers if o.available],
        }
        if state.treatment_check:
            plan = treatment_plan(db, farm_id, state.treatment_check.anomaly_type, state.treatment_check.affected_area_acres)
            summary["treatment_plan"] = plan.model_dump(mode="json")
        return summary

    def restore(self, db: Session, farm_id: str, snapshot: dict[str, Any], scenario_id: str) -> None:
        before = set(snapshot["request_ids"])
        for r in db.scalars(select(ResourceRequest).where(ResourceRequest.farm_id == farm_id)).all():
            if r.request_id not in before and RequestStatus(r.status) not in TERMINAL:
                r.status = RequestStatus.CANCELLED.value
                r.notes = ((r.notes + " | ") if r.notes else "") + f"Cancelled: scenario run {scenario_id} was reset."
        _restore_rows(db, InventoryItem, "resource_id", farm_id, snapshot["inventory"], ITEM_FIELDS)
        _restore_rows(db, FieldOfficer, "officer_id", farm_id, snapshot["officers"], OFFICER_FIELDS)
        db.flush()
