"""Response schemas for published (outbox) events, shared by all services."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, field_serializer

from shared.utilities.time import to_iso_utc


class ServiceNowOutcome(BaseModel):
    """What ServiceNow reported for the delivered event (from its ``result`` object)."""

    status: str | None = None
    incident_number: str | None = None
    incident_sys_id: str | None = None
    external_event_sys_id: str | None = None
    message: str | None = None
    error_code: str | None = None


class PublishedEventResponse(BaseModel):
    event_id: str
    event_type: str
    farm_id: str
    correlation_id: str
    scenario_id: str | None = None
    occurred_at: datetime
    delivery_status: str
    delivery_attempts: int
    duplicate_request: bool = False
    servicenow_http_status: int | None = None
    servicenow: ServiceNowOutcome | None = None
    last_error: str | None = None
    envelope: dict[str, Any]
    created_at: datetime
    delivered_at: datetime | None = None

    @field_serializer("occurred_at", "created_at", "delivered_at")
    def _ts(self, value: datetime | None) -> str | None:
        return to_iso_utc(value)


class PublishedEventListResponse(BaseModel):
    count: int
    events: list[PublishedEventResponse]
