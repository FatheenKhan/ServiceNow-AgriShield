from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from services.iot_service.app.rules import check_range
from shared.scenarios.framework import ScenarioActivationBase
from shared.schemas.events import ReadingType, validate_utc
from shared.utilities.ids import CORRELATION_ID_PATTERN, EVENT_ID_PATTERN, FARM_ID_PATTERN, SCENARIO_ID_PATTERN, SENSOR_ID_PATTERN
from shared.utilities.time import to_iso_utc


class SensorResponse(BaseModel):
    sensor_id: str
    farm_id: str
    name: str
    field_zone: str | None
    measures: list[ReadingType]
    status: str
    is_simulated: bool


class SensorListResponse(BaseModel):
    count: int
    sensors: list[SensorResponse]


class ReadingValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reading_type: ReadingType
    value: float

    @model_validator(mode="after")
    def _range(self) -> "ReadingValue":
        check_range(self.reading_type, self.value)
        return self


class ReadingBatchRequest(BaseModel):
    """Readings from one sensor at one moment (posted by the simulated device)."""

    model_config = ConfigDict(extra="forbid")

    sensor_id: str = Field(pattern=SENSOR_ID_PATTERN, examples=["SENSOR-205"])
    recorded_at: datetime | None = Field(default=None, description="Defaults to now (UTC).")
    readings: list[ReadingValue] = Field(min_length=1, max_length=4)

    _utc = field_validator("recorded_at")(lambda v: validate_utc(v) if v else v)

    @model_validator(mode="after")
    def _unique(self) -> "ReadingBatchRequest":
        types = [r.reading_type for r in self.readings]
        if len(types) != len(set(types)):
            raise ValueError("each reading_type may appear once per batch")
        return self


class ReadingResponse(BaseModel):
    reading_id: int
    sensor_id: str
    farm_id: str
    reading_type: ReadingType
    value: float
    unit: str
    recorded_at: datetime
    scenario_id: str | None
    threshold: float
    comparison: str
    threshold_breached: bool
    simulated: bool = True

    @field_serializer("recorded_at")
    def _ts(self, value: datetime) -> str | None:
        return to_iso_utc(value)


class ReadingBatchResponse(BaseModel):
    sensor_id: str
    farm_id: str
    readings: list[ReadingResponse]
    breaches: list[ReadingResponse]


class LatestReadingsResponse(BaseModel):
    farm_id: str
    sensor_count: int
    readings: list[ReadingResponse]
    breaches: list[ReadingResponse]
    status: str  # NORMAL | THRESHOLD_BREACHED | NO_DATA
    simulated: bool = True


class ThresholdResponse(BaseModel):
    reading_type: ReadingType
    comparison: str
    value: float
    unit: str


class AlertRequest(BaseModel):
    """Raise a SENSOR_THRESHOLD_BREACHED event for a breached reading.

    Give ``reading_id``, or ``reading_type`` to use the farm's latest reading of that type.
    """

    model_config = ConfigDict(extra="forbid")

    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    reading_id: int | None = Field(default=None, ge=1)
    reading_type: ReadingType | None = None
    event_id: str | None = Field(default=None, pattern=EVENT_ID_PATTERN)
    correlation_id: str | None = Field(default=None, pattern=CORRELATION_ID_PATTERN)
    scenario_id: str | None = Field(default=None, pattern=SCENARIO_ID_PATTERN)
    occurred_at: datetime | None = None

    _utc = field_validator("occurred_at")(lambda v: validate_utc(v) if v else v)

    @model_validator(mode="after")
    def _one_reference(self) -> "AlertRequest":
        if (self.reading_id is None) == (self.reading_type is None):
            raise ValueError("give exactly one of reading_id or reading_type")
        return self


# ---- scenario activation -------------------------------------------------

class ScenarioSensor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sensor_id: str = Field(pattern=SENSOR_ID_PATTERN)
    name: str | None = Field(default=None, max_length=100)
    field_zone: str | None = Field(default=None, max_length=100)
    readings: dict[ReadingType, float] = Field(min_length=1)

    @model_validator(mode="after")
    def _ranges(self) -> "ScenarioSensor":
        for reading_type, value in self.readings.items():
            check_range(reading_type, value)
        return self


class IotScenarioState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sensors: list[ScenarioSensor] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def _unique(self) -> "IotScenarioState":
        ids = [s.sensor_id for s in self.sensors]
        if len(ids) != len(set(ids)):
            raise ValueError("sensor_id values must be unique")
        return self


class IotScenarioActivation(ScenarioActivationBase):
    state: IotScenarioState
