from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from services.drone_service.app.models.enums import DeliveryStatus
from shared.schemas.events import EVENT_VERSION, CropAnomalyData, EventType, validate_utc
from shared.utilities.ids import CORRELATION_ID_PATTERN, EVENT_ID_PATTERN, FARM_ID_PATTERN
from shared.utilities.time import to_iso_utc


class PublishEventRequest(BaseModel):
    """A drone event to publish to ServiceNow.

    ``event_id``, ``occurred_at`` and ``correlation_id`` are optional and are
    generated when omitted. Supply ``event_id`` to make retries idempotent.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "event_id": "6f1c2b8e-8f0e-4b8c-9a55-0c8f3c1d2e01",
                    "event_type": "CROP_ANOMALY_DETECTED",
                    "occurred_at": "2026-12-08T08:30:00Z",
                    "farm_id": "FARM-101",
                    "correlation_id": "corr-10001",
                    "data": {
                        "drone_id": "DRONE-001",
                        "anomaly_type": "POSSIBLE_CROP_DISEASE",
                        "confidence": 0.94,
                        "affected_area_acres": 4.5,
                    },
                }
            ]
        },
    )

    event_id: str | None = Field(default=None, pattern=EVENT_ID_PATTERN)
    event_type: Literal[EventType.CROP_ANOMALY_DETECTED]
    source_system: Literal["DRONE_MANAGEMENT"] | None = None
    event_version: Literal["1.0"] = EVENT_VERSION
    occurred_at: datetime | None = None
    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    correlation_id: str | None = Field(default=None, pattern=CORRELATION_ID_PATTERN)
    data: CropAnomalyData

    @field_validator("occurred_at")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return None if value is None else validate_utc(value)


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
    occurred_at: datetime
    delivery_status: DeliveryStatus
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
