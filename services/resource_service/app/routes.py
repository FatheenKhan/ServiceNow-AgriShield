from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.resource_service.app.logic import (
    create_request,
    get_item,
    get_request,
    item_response,
    officer_response,
    request_response,
    treatment_plan,
    update_request,
)
from services.resource_service.app.models import FieldOfficer, InventoryItem, ResourceRequest, ScenarioRun
from services.resource_service.app.schemas import (
    AnomalyType,
    InventoryItemResponse,
    InventoryListResponse,
    OfficerListResponse,
    RequestStatus,
    ResourceCategory,
    ResourceRequestCreate,
    ResourceRequestListResponse,
    ResourceRequestResponse,
    ResourceRequestUpdate,
    TreatmentPlanResponse,
)
from shared.authentication import ApiClient
from shared.service_app import require_any_client, require_servicenow_or_operator
from shared.utilities.database import get_db
from shared.utilities.ids import FARM_ID_PATTERN

router = APIRouter(prefix="/api/v1")


@router.get("/inventory", response_model=InventoryListResponse, tags=["Inventory"], summary="Simulated depot inventory")
def list_inventory(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    category: ResourceCategory | None = None,
    db: Session = Depends(get_db),
    _c=Depends(require_any_client),
) -> InventoryListResponse:
    query = select(InventoryItem).order_by(InventoryItem.resource_id)
    if farm_id:
        query = query.where(InventoryItem.farm_id == farm_id)
    if category:
        query = query.where(InventoryItem.category == category.value)
    items = [item_response(i) for i in db.scalars(query)]
    return InventoryListResponse(count=len(items), items=items)


@router.get("/inventory/{resource_id}", response_model=InventoryItemResponse, tags=["Inventory"], summary="One inventory item")
def one_item(resource_id: str, db: Session = Depends(get_db), _c=Depends(require_any_client)) -> InventoryItemResponse:
    return item_response(get_item(db, resource_id))


@router.get("/officers/available", response_model=OfficerListResponse, tags=["Field officers"], summary="Available field officers")
def available_officers(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    specialisation: str | None = Query(default=None, max_length=40),
    db: Session = Depends(get_db),
    _c=Depends(require_any_client),
) -> OfficerListResponse:
    query = select(FieldOfficer).where(FieldOfficer.available.is_(True)).order_by(FieldOfficer.officer_id)
    if farm_id:
        query = query.where(FieldOfficer.farm_id == farm_id)
    if specialisation:
        query = query.where(FieldOfficer.specialisation == specialisation)
    officers = [officer_response(o) for o in db.scalars(query)]
    return OfficerListResponse(count=len(officers), officers=officers)


@router.get("/treatment-plan", response_model=TreatmentPlanResponse, tags=["Inventory"], summary="Treatment quantity needed vs stock (deterministic)")
def get_treatment_plan(
    farm_id: str = Query(pattern=FARM_ID_PATTERN),
    anomaly_type: AnomalyType = Query(),
    affected_area_acres: float = Query(gt=0, le=100000),
    db: Session = Depends(get_db),
    _c=Depends(require_any_client),
) -> TreatmentPlanResponse:
    return treatment_plan(db, farm_id, anomaly_type, affected_area_acres)


@router.post("/resource-requests", response_model=ResourceRequestResponse, status_code=201, tags=["Resource requests"], summary="Create a resource request")
def post_request(
    body: ResourceRequestCreate,
    db: Session = Depends(get_db),
    client: ApiClient = Depends(require_servicenow_or_operator),
) -> JSONResponse:
    request, duplicate = create_request(db, body, client.name, ScenarioRun)
    return JSONResponse(status_code=200 if duplicate else 201, content=request_response(db, request, duplicate).model_dump(mode="json"))


@router.get("/resource-requests", response_model=ResourceRequestListResponse, tags=["Resource requests"], summary="List resource requests (newest first)")
def list_requests(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    status: RequestStatus | None = None,
    scenario_id: str | None = None,
    incident_number: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    _c=Depends(require_any_client),
) -> ResourceRequestListResponse:
    query = select(ResourceRequest).order_by(ResourceRequest.created_at.desc()).limit(limit)
    for column, value in ((ResourceRequest.farm_id, farm_id), (ResourceRequest.scenario_id, scenario_id), (ResourceRequest.incident_number, incident_number)):
        if value:
            query = query.where(column == value)
    if status:
        query = query.where(ResourceRequest.status == status.value)
    rows = [request_response(db, r) for r in db.scalars(query)]
    return ResourceRequestListResponse(count=len(rows), requests=rows)


@router.get("/resource-requests/{request_id}", response_model=ResourceRequestResponse, tags=["Resource requests"], summary="One resource request")
def one_request(request_id: str, db: Session = Depends(get_db), _c=Depends(require_any_client)) -> ResourceRequestResponse:
    return request_response(db, get_request(db, request_id))


@router.patch(
    "/resource-requests/{request_id}",
    response_model=ResourceRequestResponse,
    tags=["Resource requests"],
    summary="Update request status (approval only from ServiceNow, with its approval reference)",
)
def patch_request(
    body: ResourceRequestUpdate,
    request_id: str = Path(max_length=20),
    db: Session = Depends(get_db),
    client: ApiClient = Depends(require_servicenow_or_operator),
) -> ResourceRequestResponse:
    r = update_request(db, get_request(db, request_id), body, client.roles)
    return request_response(db, r)
