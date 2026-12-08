"""Resource Management business logic (deterministic)."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.resource_service.app.models import FieldOfficer, InventoryItem, ResourceRequest
from services.resource_service.app.schemas import (
    TERMINAL,
    TRANSITIONS,
    AnomalyType,
    InventoryItemResponse,
    OfficerResponse,
    RequestLineResponse,
    RequestStatus,
    RequestType,
    ResourceCategory,
    ResourceRequestCreate,
    ResourceRequestResponse,
    ResourceRequestUpdate,
    TreatmentOption,
    TreatmentPlanResponse,
)
from shared.integrations.outbox import request_hash
from shared.scenarios.framework import resolve_scenario_correlation
from shared.utilities.errors import ApiError
from shared.utilities.time import utc_now


def _q(value: float) -> float:
    return round(value + 1e-9, 2)


# ---- inventory and officers ----------------------------------------------

def item_response(item: InventoryItem) -> InventoryItemResponse:
    return InventoryItemResponse(
        resource_id=item.resource_id,
        farm_id=item.farm_id,
        name=item.name,
        category=ResourceCategory(item.category),
        unit=item.unit,
        quantity_available=item.quantity_available,
        reorder_level=item.reorder_level,
        below_reorder_level=item.quantity_available < item.reorder_level,
        treats=[AnomalyType(t) for t in json.loads(item.treats_json)],
        application_rate_per_acre=item.application_rate_per_acre,
        is_simulated=item.is_simulated,
    )


def officer_response(o: FieldOfficer) -> OfficerResponse:
    return OfficerResponse(
        officer_id=o.officer_id, farm_id=o.farm_id, name=o.name, specialisation=o.specialisation,
        available=o.available, assigned_request_id=o.assigned_request_id, is_simulated=o.is_simulated,
    )


def get_item(db: Session, resource_id: str) -> InventoryItem:
    item = db.get(InventoryItem, resource_id)
    if item is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", f"Resource {resource_id} was not found.")
    return item


def treatment_plan(db: Session, farm_id: str, anomaly_type: AnomalyType, area: float) -> TreatmentPlanResponse:
    """Required quantity = application rate x affected area, per treatment in the farm's depot."""
    items = db.scalars(
        select(InventoryItem).where(
            InventoryItem.farm_id == farm_id,
            InventoryItem.category == ResourceCategory.TREATMENT_SUPPLY.value,
            InventoryItem.application_rate_per_acre.is_not(None),
        ).order_by(InventoryItem.resource_id)
    ).all()
    options = []
    for item in items:
        if anomaly_type.value not in json.loads(item.treats_json):
            continue
        required = _q(item.application_rate_per_acre * area)
        shortfall = _q(max(0.0, required - item.quantity_available))
        options.append(TreatmentOption(
            resource_id=item.resource_id, name=item.name, unit=item.unit,
            application_rate_per_acre=item.application_rate_per_acre, required_quantity=required,
            available_quantity=item.quantity_available, shortfall=shortfall, sufficient=shortfall == 0,
        ))
    # Prefer a treatment that covers the whole area, then the smallest shortfall.
    options.sort(key=lambda o: (not o.sufficient, o.shortfall, o.resource_id))
    recommended = options[0] if options else None
    stock_status = "NO_TREATMENT_IN_STOCK" if not options else ("SUFFICIENT" if recommended.sufficient else "INSUFFICIENT")
    return TreatmentPlanResponse(
        farm_id=farm_id, anomaly_type=anomaly_type, affected_area_acres=area,
        recommended=recommended, options=options, stock_status=stock_status,
    )


# ---- requests --------------------------------------------------------------

def _line_views(db: Session, request: ResourceRequest) -> list[RequestLineResponse]:
    views = []
    for line in json.loads(request.lines_json):
        item = db.get(InventoryItem, line["resource_id"])
        available = item.quantity_available if item else 0.0
        procurement = request.request_type == RequestType.PROCUREMENT.value
        views.append(RequestLineResponse(
            resource_id=line["resource_id"],
            name=item.name if item else line.get("name", line["resource_id"]),
            unit=item.unit if item else line.get("unit", ""),
            quantity=line["quantity"],
            available_quantity=available,
            shortfall=0.0 if procurement else _q(max(0.0, line["quantity"] - available)),
        ))
    return views


def request_response(db: Session, r: ResourceRequest, duplicate: bool = False) -> ResourceRequestResponse:
    lines = _line_views(db, r)
    sufficient = all(line.shortfall == 0 for line in lines)
    return ResourceRequestResponse(
        request_id=r.request_id, farm_id=r.farm_id, request_type=RequestType(r.request_type), status=RequestStatus(r.status),
        lines=lines, officer_id=r.officer_id, stock_sufficient=sufficient,
        procurement_required=not sufficient and RequestStatus(r.status) not in TERMINAL,
        purpose=r.purpose, incident_number=r.incident_number, requested_by=r.requested_by,
        approval_reference=r.approval_reference, scenario_id=r.scenario_id, correlation_id=r.correlation_id,
        notes=r.notes, created_at=r.created_at, updated_at=r.updated_at, fulfilled_at=r.fulfilled_at,
        duplicate_request=duplicate,
    )


def get_request(db: Session, request_id: str) -> ResourceRequest:
    r = db.get(ResourceRequest, request_id)
    if r is None:
        raise ApiError(404, "REQUEST_NOT_FOUND", f"Resource request {request_id} was not found.")
    return r


def create_request(db: Session, body: ResourceRequestCreate, requested_by: str, run_model: type) -> tuple[ResourceRequest, bool]:
    fingerprint = request_hash(body.model_dump(mode="json", exclude_none=True))
    if body.idempotency_key:
        existing = db.scalar(select(ResourceRequest).where(ResourceRequest.idempotency_key == body.idempotency_key))
        if existing is not None:
            if existing.request_hash != fingerprint:
                raise ApiError(409, "IDEMPOTENCY_KEY_CONFLICT", "idempotency_key was already used for a different request.")
            return existing, True

    correlation_id = resolve_scenario_correlation(db, run_model, body.farm_id, body.scenario_id, body.correlation_id)
    lines = []
    for line in body.lines:
        item = get_item(db, line.resource_id)
        if item.farm_id != body.farm_id:
            raise ApiError(400, "RESOURCE_FARM_MISMATCH", f"Resource {item.resource_id} is held for {item.farm_id}, not {body.farm_id}.")
        expected = ResourceCategory.EQUIPMENT if body.request_type == RequestType.EQUIPMENT else None
        if expected and item.category != expected.value:
            raise ApiError(400, "RESOURCE_CATEGORY_MISMATCH", f"Resource {item.resource_id} is not equipment.")
        if body.request_type == RequestType.TREATMENT_SUPPLY and item.category == ResourceCategory.EQUIPMENT.value:
            raise ApiError(400, "RESOURCE_CATEGORY_MISMATCH", f"Resource {item.resource_id} is equipment; use an EQUIPMENT request.")
        lines.append({"resource_id": item.resource_id, "quantity": line.quantity, "name": item.name, "unit": item.unit})
    if body.officer_id:
        officer = db.get(FieldOfficer, body.officer_id)
        if officer is None:
            raise ApiError(404, "OFFICER_NOT_FOUND", f"Officer {body.officer_id} was not found.")
        if officer.farm_id != body.farm_id:
            raise ApiError(400, "OFFICER_FARM_MISMATCH", f"Officer {officer.officer_id} serves {officer.farm_id}, not {body.farm_id}.")
        if not officer.available:
            raise ApiError(409, "OFFICER_UNAVAILABLE", f"Officer {officer.officer_id} is not available.")

    request = ResourceRequest(
        request_id=f"RR-{uuid.uuid4().hex[:10].upper()}",
        farm_id=body.farm_id,
        request_type=body.request_type.value,
        status=RequestStatus.SUBMITTED.value,
        lines_json=json.dumps(lines),
        officer_id=body.officer_id,
        purpose=body.purpose,
        incident_number=body.incident_number,
        requested_by=requested_by,
        idempotency_key=body.idempotency_key,
        request_hash=fingerprint,
        scenario_id=body.scenario_id,
        correlation_id=correlation_id,
    )
    db.add(request)
    db.commit()
    return request, False


def update_request(db: Session, r: ResourceRequest, body: ResourceRequestUpdate, client_roles: frozenset[str]) -> ResourceRequest:
    current = RequestStatus(r.status)
    target = body.status
    if target == current:
        return r  # idempotent repeat
    if target not in TRANSITIONS.get(current, set()):
        raise ApiError(409, "INVALID_STATUS_TRANSITION", f"Cannot change a {current.value} request to {target.value}.")
    if target == RequestStatus.APPROVED:
        # Human approval happens in ServiceNow; only ServiceNow may record it, with its reference.
        if "servicenow" not in client_roles:
            raise ApiError(403, "APPROVAL_REQUIRES_SERVICENOW", "Only ServiceNow can approve a resource request.")
        if not body.approval_reference:
            raise ApiError(400, "APPROVAL_REFERENCE_REQUIRED", "approval_reference (the ServiceNow approval record) is required.")
        r.approval_reference = body.approval_reference
        if r.officer_id:
            officer = db.get(FieldOfficer, r.officer_id)
            if officer is None or not officer.available:
                raise ApiError(409, "OFFICER_UNAVAILABLE", f"Officer {r.officer_id} is no longer available.")
            officer.available = False
            officer.assigned_request_id = r.request_id
    if target == RequestStatus.FULFILLED:
        _fulfil(db, r)
    if target in TERMINAL and r.officer_id:
        officer = db.get(FieldOfficer, r.officer_id)
        if officer is not None and officer.assigned_request_id == r.request_id:
            officer.available = True
            officer.assigned_request_id = None
    r.status = target.value
    if body.notes:
        r.notes = body.notes
    db.commit()
    return r


def _fulfil(db: Session, r: ResourceRequest) -> None:
    lines = json.loads(r.lines_json)
    items = {line["resource_id"]: get_item(db, line["resource_id"]) for line in lines}
    if r.request_type == RequestType.PROCUREMENT.value:
        for line in lines:  # purchased stock arrives at the depot
            items[line["resource_id"]].quantity_available = _q(items[line["resource_id"]].quantity_available + line["quantity"])
    else:
        short = [f"{line['resource_id']} (short {_q(line['quantity'] - items[line['resource_id']].quantity_available):g})"
                 for line in lines if items[line["resource_id"]].quantity_available < line["quantity"]]
        if short:
            raise ApiError(409, "INSUFFICIENT_STOCK", f"Not enough stock to fulfil: {', '.join(short)}. Fulfil a procurement request first.")
        for line in lines:
            items[line["resource_id"]].quantity_available = _q(items[line["resource_id"]].quantity_available - line["quantity"])
    r.fulfilled_at = utc_now()
