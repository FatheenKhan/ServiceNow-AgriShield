"""Common event envelope (CLAUDE.md section 6) and event payload schemas.

The envelope is what every external system sends to the ServiceNow Scripted REST
API. ServiceNow validates the same rules on its side
(servicenow/script_includes/AgriShieldEventProcessor.js).
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from shared.utilities.ids import (
    CORRELATION_ID_PATTERN,
    DRONE_ID_PATTERN,
    EVENT_ID_PATTERN,
    FARM_ID_PATTERN,
    SCENARIO_ID_PATTERN,
    SENSOR_ID_PATTERN,
)
from shared.utilities.time import ensure_utc, to_iso_utc

EVENT_VERSION = "1.0"


class SourceSystem(str, Enum):
    DRONE_MANAGEMENT = "DRONE_MANAGEMENT"
    IOT_MONITORING = "IOT_MONITORING"
    WEATHER_MONITORING = "WEATHER_MONITORING"
    RESOURCE_MANAGEMENT = "RESOURCE_MANAGEMENT"


class EventType(str, Enum):
    CROP_ANOMALY_DETECTED = "CROP_ANOMALY_DETECTED"        # Drone Management
    CROP_SURVEY_COMPLETED = "CROP_SURVEY_COMPLETED"        # Drone Management
    SENSOR_THRESHOLD_BREACHED = "SENSOR_THRESHOLD_BREACHED"  # IoT Monitoring
    WEATHER_ALERT = "WEATHER_ALERT"                        # Weather Monitoring


class AnomalyType(str, Enum):
    POSSIBLE_CROP_DISEASE = "POSSIBLE_CROP_DISEASE"
    POSSIBLE_INSECT_INFESTATION = "POSSIBLE_INSECT_INFESTATION"
    POSSIBLE_PEST_DAMAGE = "POSSIBLE_PEST_DAMAGE"
    POSSIBLE_NUTRIENT_DEFICIENCY = "POSSIBLE_NUTRIENT_DEFICIENCY"
    POSSIBLE_WATER_STRESS = "POSSIBLE_WATER_STRESS"
    POSSIBLE_WEED_INFESTATION = "POSSIBLE_WEED_INFESTATION"
    UNKNOWN = "UNKNOWN"


class ReadingType(str, Enum):
    SOIL_MOISTURE = "SOIL_MOISTURE"
    TEMPERATURE = "TEMPERATURE"
    HUMIDITY = "HUMIDITY"
    WATER_LEVEL = "WATER_LEVEL"


class FlightSuitability(str, Enum):
    SUITABLE = "SUITABLE"
    MARGINAL = "MARGINAL"
    UNSUITABLE = "UNSUITABLE"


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
    vegetation_index: float | None = Field(
        default=None, ge=-1, le=1, description="Simulated NDVI of the affected area (healthy paddy is roughly 0.6-0.8)."
    )
    location: GeoPoint | None = Field(default=None, description="Approximate centre of the affected area.")
    image_reference: str | None = Field(default=None, max_length=255, description="Reference to simulated imagery.")
    notes: str | None = Field(default=None, max_length=1000)


class CropSurveyData(BaseModel):
    """``data`` of a CROP_SURVEY_COMPLETED event (routine survey, no anomaly)."""

    model_config = ConfigDict(extra="forbid")

    drone_id: str = Field(pattern=DRONE_ID_PATTERN)
    surveyed_area_acres: float = Field(gt=0, le=100000)
    result: Literal["NO_ANOMALY_DETECTED"] = "NO_ANOMALY_DETECTED"
    vegetation_index: float | None = Field(default=None, ge=-1, le=1)
    notes: str | None = Field(default=None, max_length=1000)


class SensorThresholdData(BaseModel):
    """``data`` of a SENSOR_THRESHOLD_BREACHED event."""

    model_config = ConfigDict(extra="forbid")

    sensor_id: str = Field(pattern=SENSOR_ID_PATTERN)
    reading_type: ReadingType
    value: float
    unit: str = Field(max_length=10)
    threshold: float
    comparison: Literal["BELOW", "ABOVE"]
    recorded_at: str = Field(description="ISO 8601 UTC timestamp of the reading.")


class WeatherAlertData(BaseModel):
    """``data`` of a WEATHER_ALERT event."""

    model_config = ConfigDict(extra="forbid")

    condition: str = Field(max_length=40)
    temperature_c: float
    wind_speed_kmph: float = Field(ge=0)
    rainfall_probability_pct: float = Field(ge=0, le=100)
    flight_suitability: FlightSuitability
    reasons: list[str] = Field(default_factory=list, max_length=10)


EVENT_DATA_MODELS: dict[EventType, type[BaseModel]] = {
    EventType.CROP_ANOMALY_DETECTED: CropAnomalyData,
    EventType.CROP_SURVEY_COMPLETED: CropSurveyData,
    EventType.SENSOR_THRESHOLD_BREACHED: SensorThresholdData,
    EventType.WEATHER_ALERT: WeatherAlertData,
}


class EventEnvelope(BaseModel):
    """The common event structure sent to ServiceNow.

    ``scenario_id`` identifies the scenario run that produced the event (all four
    systems share it during a run). It is omitted for events outside a scenario.
    """

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(pattern=EVENT_ID_PATTERN)
    event_type: EventType
    source_system: SourceSystem
    event_version: str = Field(default=EVENT_VERSION, pattern=r"^1\.0$")
    occurred_at: datetime
    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    correlation_id: str = Field(pattern=CORRELATION_ID_PATTERN)
    scenario_id: str | None = Field(default=None, pattern=SCENARIO_ID_PATTERN)
    data: dict[str, Any]

    _utc = field_validator("occurred_at")(validate_utc)

    @field_serializer("occurred_at")
    def _serialize_occurred_at(self, value: datetime) -> str:
        return to_iso_utc(value)  # type: ignore[return-value]
