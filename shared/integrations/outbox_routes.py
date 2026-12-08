"""Read / redeliver routes for a service's event outbox and integration logs."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from shared.integrations.outbox import DeliveryStatus, OutboxPublisher, PublishOutcome, http_status_for, to_response
from shared.integrations.servicenow import ServiceNowClient
from shared.schemas.outbox import PublishedEventListResponse, PublishedEventResponse
from shared.service_app import get_servicenow_client
from shared.utilities.correlation import CORRELATION_HEADER
from shared.utilities.database import get_db
from shared.utilities.ids import FARM_ID_PATTERN
from shared.utilities.time import to_iso_utc
from datetime import datetime


class IntegrationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    integration_name: str
    endpoint: str
    http_method: str
    attempt: int
    request_status: str
    response_status: int | None
    correlation_id: str | None
    event_id: str | None
    duration_ms: int
    error_details: str | None
    timestamp: datetime

    @field_serializer("timestamp")
    def _ts(self, value: datetime) -> str | None:
        return to_iso_utc(value)


class IntegrationLogListResponse(BaseModel):
    count: int
    logs: list[IntegrationLogResponse]


def publish_response(outcome: PublishOutcome, client: ServiceNowClient) -> JSONResponse:
    event = outcome.event
    body = to_response(event, duplicate_request=outcome.duplicate_request).model_dump(mode="json")
    code = http_status_for(event, outcome.duplicate_request, client.settings.events_configured)
    return JSONResponse(status_code=code, content=body, headers={CORRELATION_HEADER: event.correlation_id})


def build_outbox_routers(
    event_model: type,
    log_model: type,
    require_operator: Callable[..., Any],
    require_reader: Callable[..., Any],
) -> list[APIRouter]:
    events = APIRouter(prefix="/api/v1/events", tags=["Events"])
    logs = APIRouter(prefix="/api/v1/integration-logs", tags=["Integration monitoring"])

    def publisher(db: Session, client: ServiceNowClient) -> OutboxPublisher:
        return OutboxPublisher(db, client, event_model, log_model)

    @events.get("", response_model=PublishedEventListResponse, summary="Events published to ServiceNow (newest first)")
    def list_events(
        farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
        delivery_status: DeliveryStatus | None = None,
        scenario_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        db: Session = Depends(get_db),
        client: ServiceNowClient = Depends(get_servicenow_client),
        _client=Depends(require_reader),
    ) -> PublishedEventListResponse:
        items = publisher(db, client).list(farm_id, delivery_status.value if delivery_status else None, limit, scenario_id)
        return PublishedEventListResponse(count=len(items), events=[to_response(e) for e in items])

    @events.get("/{event_id}", response_model=PublishedEventResponse, summary="One published event")
    def get_event(
        event_id: str,
        db: Session = Depends(get_db),
        client: ServiceNowClient = Depends(get_servicenow_client),
        _client=Depends(require_reader),
    ) -> PublishedEventResponse:
        return to_response(publisher(db, client).get(event_id))

    @events.post("/{event_id}/redeliver", response_model=PublishedEventResponse, summary="Retry delivery of an undelivered event")
    def redeliver(
        event_id: str,
        db: Session = Depends(get_db),
        client: ServiceNowClient = Depends(get_servicenow_client),
        _client=Depends(require_operator),
    ) -> JSONResponse:
        pub = publisher(db, client)
        already = pub.get(event_id).delivery_status == DeliveryStatus.DELIVERED.value
        event = pub.redeliver(event_id)
        delivered = event.delivery_status == DeliveryStatus.DELIVERED.value
        body = to_response(event, duplicate_request=already).model_dump(mode="json")
        code = 200 if delivered else http_status_for(event, False, client.settings.events_configured)
        return JSONResponse(status_code=code, content=body)

    @logs.get("", response_model=IntegrationLogListResponse, summary="Outbound integration attempts (newest first)")
    def list_logs(
        event_id: str | None = None,
        correlation_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        db: Session = Depends(get_db),
        _client=Depends(require_reader),
    ) -> IntegrationLogListResponse:
        query = select(log_model).order_by(log_model.id.desc()).limit(limit)
        if event_id:
            query = query.where(log_model.event_id == event_id)
        if correlation_id:
            query = query.where(log_model.correlation_id == correlation_id)
        rows = [IntegrationLogResponse.model_validate(r) for r in db.scalars(query)]
        return IntegrationLogListResponse(count=len(rows), logs=rows)

    return [events, logs]
