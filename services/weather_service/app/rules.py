"""Deterministic drone-flight suitability rules.

This is the weather safety check (CLAUDE.md 5.3). It is plain application logic:
AI output never changes it. Limits are configurable demonstration values.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from shared.schemas.events import FlightSuitability


class WeatherCondition(str, Enum):
    CLEAR = "CLEAR"
    PARTLY_CLOUDY = "PARTLY_CLOUDY"
    CLOUDY = "CLOUDY"
    LIGHT_RAIN = "LIGHT_RAIN"
    POSSIBLE_HEAVY_RAIN = "POSSIBLE_HEAVY_RAIN"
    HEAVY_RAIN = "HEAVY_RAIN"
    THUNDERSTORM = "THUNDERSTORM"
    STRONG_WIND = "STRONG_WIND"
    FOG = "FOG"


UNSUITABLE_CONDITIONS = {
    WeatherCondition.POSSIBLE_HEAVY_RAIN,
    WeatherCondition.HEAVY_RAIN,
    WeatherCondition.THUNDERSTORM,
    WeatherCondition.STRONG_WIND,
}
MARGINAL_CONDITIONS = {WeatherCondition.LIGHT_RAIN, WeatherCondition.FOG}

_RANK = {FlightSuitability.SUITABLE: 0, FlightSuitability.MARGINAL: 1, FlightSuitability.UNSUITABLE: 2}


@dataclass(frozen=True)
class FlightLimits:
    unsuitable_wind_kmph: float
    marginal_wind_kmph: float
    unsuitable_rain_pct: float
    marginal_rain_pct: float
    unsuitable_temperature_c: float

    @classmethod
    def from_settings(cls, s) -> "FlightLimits":
        return cls(s.unsuitable_wind_kmph, s.marginal_wind_kmph, s.unsuitable_rain_pct, s.marginal_rain_pct, s.unsuitable_temperature_c)

    def as_dict(self) -> dict[str, float]:
        return self.__dict__.copy()


@dataclass
class Assessment:
    suitability: FlightSuitability
    reasons: list[str]


def assess(limits: FlightLimits, condition: str, wind_kmph: float, rain_pct: float, temperature_c: float, label: str = "Current") -> Assessment:
    unsuitable: list[str] = []
    marginal: list[str] = []
    cond = WeatherCondition(condition)
    if cond in UNSUITABLE_CONDITIONS:
        unsuitable.append(f"{label}: condition {cond.value}")
    elif cond in MARGINAL_CONDITIONS:
        marginal.append(f"{label}: condition {cond.value}")
    if wind_kmph > limits.unsuitable_wind_kmph:
        unsuitable.append(f"{label}: wind {wind_kmph:g} km/h exceeds {limits.unsuitable_wind_kmph:g} km/h")
    elif wind_kmph > limits.marginal_wind_kmph:
        marginal.append(f"{label}: wind {wind_kmph:g} km/h exceeds {limits.marginal_wind_kmph:g} km/h")
    if rain_pct >= limits.unsuitable_rain_pct:
        unsuitable.append(f"{label}: rainfall probability {rain_pct:g}% is at least {limits.unsuitable_rain_pct:g}%")
    elif rain_pct >= limits.marginal_rain_pct:
        marginal.append(f"{label}: rainfall probability {rain_pct:g}% is at least {limits.marginal_rain_pct:g}%")
    if temperature_c >= limits.unsuitable_temperature_c:
        unsuitable.append(f"{label}: temperature {temperature_c:g} C is at least {limits.unsuitable_temperature_c:g} C")
    if unsuitable:
        return Assessment(FlightSuitability.UNSUITABLE, unsuitable)
    if marginal:
        return Assessment(FlightSuitability.MARGINAL, marginal)
    return Assessment(FlightSuitability.SUITABLE, [])


def combine(assessments: list[Assessment]) -> Assessment:
    worst = max((a.suitability for a in assessments), key=_RANK.__getitem__, default=FlightSuitability.SUITABLE)
    reasons = [r for a in assessments if a.suitability == worst for r in a.reasons]
    return Assessment(worst, reasons)
