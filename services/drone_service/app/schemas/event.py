from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

from shared.schemas.events import EVENT_VERSION, CropAnomalyData, CropSurveyData, EventType, validate_utc
from shared.schemas.outbox import PublishedEventListResponse, PublishedEventResponse, ServiceNowOutcome
from shared.utilities.ids import CORRELATION_ID_PATTERN, EVENT_ID_PATTERN, FARM_ID_PATTERN, SCENARIO_ID_PATTERN

__all__ = [
    "PublishEventRequest",
    "PublishedEventResponse",
    "PublishedEventListResponse",
    "ServiceNowOutcome",
]


class _PublishEventBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str | None = Field(default=None, pattern=EVENT_ID_PATTERN)
    source_system: Literal["DRONE_MANAGEMENT"] | None = None
    event_version: Literal["1.0"] = EVENT_VERSION
    occurred_at: datetime | None = None
    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    correlation_id: str | None = Field(default=None, pattern=CORRELATION_ID_PATTERN)
    scenario_id: str | None = Field(
        default=None,
        pattern=SCENARIO_ID_PATTERN,
        description="Scenario run that produced the event. Must be the farm's active run in this system.",
    )

    @field_validator("occurred_at")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return None if value is None else validate_utc(value)


class CropAnomalyEventRequest(_PublishEventBase):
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

    event_type: Literal[EventType.CROP_ANOMALY_DETECTED]
    data: CropAnomalyData


class CropSurveyEventRequest(_PublishEventBase):
    event_type: Literal[EventType.CROP_SURVEY_COMPLETED]
    data: CropSurveyData


PublishEventRequest = Annotated[
    Union[CropAnomalyEventRequest, CropSurveyEventRequest],
    Field(discriminator="event_type"),
]
