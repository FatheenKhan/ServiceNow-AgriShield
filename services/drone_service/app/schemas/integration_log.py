from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_serializer

from shared.utilities.time import to_iso_utc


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
