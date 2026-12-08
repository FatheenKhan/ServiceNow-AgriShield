from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from services.weather_service.app.rules import WeatherCondition
from shared.scenarios.framework import ScenarioActivationBase
from shared.schemas.events import FlightSuitability, validate_utc
from shared.utilities.ids import CORRELATION_ID_PATTERN, EVENT_ID_PATTERN, FARM_ID_PATTERN, SCENARIO_ID_PATTERN
from shared.utilities.time import to_iso_utc


class CurrentWeatherResponse(BaseModel):
    farm_id: str
    location_name: str | None
    condition: WeatherCondition
    temperature_c: float
    humidity_pct: float
    wind_speed_kmph: float
    rainfall_probability_pct: float
    observed_at: datetime
    flight_suitability: FlightSuitability
    scenario_id: str | None
    simulated: bool = True

    @field_serializer("observed_at")
    def _ts(self, value: datetime) -> str | None:
        return to_iso_utc(value)


class ForecastPeriodResponse(BaseModel):
    starts_at: datetime
    duration_hours: int
    condition: WeatherCondition
    temperature_c: float
    wind_speed_kmph: float
    rainfall_probability_pct: float
    flight_suitability: FlightSuitability

    @field_serializer("starts_at")
    def _ts(self, value: datetime) -> str | None:
        return to_iso_utc(value)


class ForecastResponse(BaseModel):
    farm_id: str
    periods: list[ForecastPeriodResponse]
    simulated: bool = True


class FlightSuitabilityResponse(BaseModel):
    farm_id: str
    flight_suitability: FlightSuitability
    flight_permitted: bool
    reasons: list[str]
    evaluated_window_hours: int
    limits: dict[str, float]
    rule_source: str = "DETERMINISTIC_RULES"
    current: CurrentWeatherResponse
    simulated: bool = True


class WeatherAlertRequest(BaseModel):
    """Send a WEATHER_ALERT to ServiceNow for the farm's current conditions.

    Rejected (409) when conditions are suitable for flight: there is nothing to alert.
    """

    model_config = ConfigDict(extra="forbid")

    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    event_id: str | None = Field(default=None, pattern=EVENT_ID_PATTERN)
    correlation_id: str | None = Field(default=None, pattern=CORRELATION_ID_PATTERN)
    scenario_id: str | None = Field(default=None, pattern=SCENARIO_ID_PATTERN)
    occurred_at: datetime | None = None

    _utc = field_validator("occurred_at")(lambda v: validate_utc(v) if v else v)


class WeatherValues(BaseModel):
    model_config = ConfigDict(extra="forbid")

    condition: WeatherCondition
    temperature_c: float = Field(ge=-20, le=60)
    wind_speed_kmph: float = Field(ge=0, le=250)
    rainfall_probability_pct: float = Field(ge=0, le=100)


class ScenarioCurrentWeather(WeatherValues):
    humidity_pct: float = Field(default=60, ge=0, le=100)
    location_name: str | None = Field(default=None, max_length=100)


class ScenarioForecastPeriod(WeatherValues):
    starts_in_hours: int = Field(ge=0, le=168)
    duration_hours: int = Field(default=3, ge=1, le=24)


class WeatherScenarioState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current: ScenarioCurrentWeather
    forecast: list[ScenarioForecastPeriod] = Field(default_factory=list, max_length=16)


class WeatherScenarioActivation(ScenarioActivationBase):
    state: WeatherScenarioState
