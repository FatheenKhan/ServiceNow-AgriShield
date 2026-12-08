from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from services.drone_service.app.database import get_db
from services.drone_service.app.dependencies import get_servicenow_client, require_any_client, require_operator
from services.drone_service.app.models.enums import DeliveryStatus
from services.drone_service.app.schemas.event import (
    PublishedEventListResponse,
    PublishedEventResponse,
    PublishEventRequest,
)
from services.drone_service.app.services.event_publisher import EventPublisher
from shared.integrations.outbox import http_status_for, to_response
from shared.integrations.servicenow import ServiceNowClient
from shared.utilities.correlation import CORRELATION_HEADER, get_correlation_id
from shared.utilities.ids import FARM_ID_PATTERN

router = APIRouter(prefix="/api/v1/events", tags=["Events"])

_RESPONSES = {
    200: {"description": "Duplicate request: the stored event is returned and nothing is resent."},
    201: {"description": "Event delivered to ServiceNow."},
    400: {"description": "Invalid event."},
    404: {"description": "Unknown drone."},
    409: {"description": "Event ID already used with different content, or scenario run not active."},
    502: {"description": "Event stored, but ServiceNow rejected it or could not be reached. Use /redeliver."},
    503: {"description": "Event stored, but the ServiceNow integration is not configured."},
}


def _respond(event, duplicate: bool, client: ServiceNowClient, status_code: int | None = None) -> JSONResponse:
    body = to_response(event, duplicate_request=duplicate).model_dump(mode="json")
    code = status_code or http_status_for(event, duplicate, client.settings.events_configured)
    return JSONResponse(status_code=code, content=body, headers={CORRELATION_HEADER: event.correlation_id})


@router.post(
    "",
    response_model=PublishedEventResponse,
    status_code=201,
    responses=_RESPONSES,
    summary="Publish a drone event (CROP_ANOMALY_DETECTED or CROP_SURVEY_COMPLETED) to ServiceNow",
)
def publish_event(
    request: PublishEventRequest,
    db: Session = Depends(get_db),
    client: ServiceNowClient = Depends(get_servicenow_client),
    _client=Depends(require_operator),
) -> JSONResponse:
    outcome = EventPublisher(db, client).publish_request(request, get_correlation_id())
    return _respond(outcome.event, outcome.duplicate_request, client)


@router.post(
    "/{event_id}/redeliver",
    response_model=PublishedEventResponse,
    responses=_RESPONSES,
    summary="Retry delivery of a stored event that was not delivered",
)
def redeliver_event(
    event_id: str,
    db: Session = Depends(get_db),
    client: ServiceNowClient = Depends(get_servicenow_client),
    _client=Depends(require_operator),
) -> JSONResponse:
    publisher = EventPublisher(db, client)
    already_delivered = publisher.get(event_id).delivery_status == DeliveryStatus.DELIVERED.value
    event = publisher.redeliver(event_id)
    delivered = event.delivery_status == DeliveryStatus.DELIVERED.value
    return _respond(event, already_delivered, client, status_code=200 if delivered else None)


@router.get("", response_model=PublishedEventListResponse, summary="List published events (newest first)")
def list_events(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    delivery_status: DeliveryStatus | None = None,
    scenario_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    client: ServiceNowClient = Depends(get_servicenow_client),
    _client=Depends(require_any_client),
) -> PublishedEventListResponse:
    events = EventPublisher(db, client).list(
        farm_id, delivery_status.value if delivery_status else None, limit, scenario_id
    )
    return PublishedEventListResponse(count=len(events), events=[to_response(e) for e in events])


@router.get("/{event_id}", response_model=PublishedEventResponse, summary="Get a published event and its delivery status")
def get_event(
    event_id: str,
    db: Session = Depends(get_db),
    client: ServiceNowClient = Depends(get_servicenow_client),
    _client=Depends(require_any_client),
) -> PublishedEventResponse:
    return to_response(EventPublisher(db, client).get(event_id))
