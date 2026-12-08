"""Common event envelope (CLAUDE.md section 6) and event payload schemas.

The envelope is what every external system sends to the ServiceNow Scripted
REST API. ServiceNow validates the same rules on its side
(servicenow/script_includes/AgriShieldEventProcessor.js).
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from shared.utilities.ids import CORRELATION_ID_PATTERN, DRONE_ID_PATTERN, EVENT_ID_PATTERN, FARM_ID_PATTERN
from shared.utilities.time import ensure_utc, to_iso_utc

EVENT_VERSION = "1.0"


class SourceSystem(str, Enum):
    DRONE_MANAGEMENT = "DRONE_MANAGEMENT"
    IOT_MONITORING = "IOT_MONITORING"
    WEATHER_MONITORING = "WEATHER_MONITORING"
    RESOURCE_MANAGEMENT = "RESOURCE_MANAGEMENT"


class EventType(str, Enum):
    CROP_ANOMALY_DETECTED = "CROP_ANOMALY_DETECTED"


class AnomalyType(str, Enum):
    POSSIBLE_CROP_DISEASE = "POSSIBLE_CROP_DISEASE"
    POSSIBLE_PEST_DAMAGE = "POSSIBLE_PEST_DAMAGE"
    POSSIBLE_NUTRIENT_DEFICIENCY = "POSSIBLE_NUTRIENT_DEFICIENCY"
    POSSIBLE_WATER_STRESS = "POSSIBLE_WATER_STRESS"
    POSSIBLE_WEED_INFESTATION = "POSSIBLE_WEED_INFESTATION"
    UNKNOWN = "UNKNOWN"


def validate_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp must include a UTC offset, for example 2026-12-08T08:30:00Z")
    return ensure_utc(value).replace(microsecond=0)


class GeoPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class CropAnomalyData(BaseModel):
    """``data`` of a CROP_ANOMALY_DETECTED event."""

    model_config = ConfigDict(extra="forbid")

    drone_id: str = Field(pattern=DRONE_ID_PATTERN, examples=["DRONE-001"])
    anomaly_type: AnomalyType = Field(examples=["POSSIBLE_CROP_DISEASE"])
    confidence: float = Field(ge=0, le=1, description="Detection confidence between 0 and 1.", examples=[0.94])
    affected_area_acres: float = Field(gt=0, le=100000, examples=[4.5])
    location: GeoPoint | None = Field(default=None, description="Approximate centre of the affected area.")
    image_reference: str | None = Field(default=None, max_length=255, description="Reference to simulated imagery.")
    notes: str | None = Field(default=None, max_length=1000)


class EventEnvelope(BaseModel):
    """The common event structure sent to ServiceNow."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(pattern=EVENT_ID_PATTERN)
    event_type: EventType
    source_system: SourceSystem
    event_version: str = Field(default=EVENT_VERSION, pattern=r"^1\.0$")
    occurred_at: datetime
    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    correlation_id: str = Field(pattern=CORRELATION_ID_PATTERN)
    data: dict[str, Any]

    _utc = field_validator("occurred_at")(validate_utc)

    @field_serializer("occurred_at")
    def _serialize_occurred_at(self, value: datetime) -> str:
        return to_iso_utc(value)  # type: ignore[return-value]
