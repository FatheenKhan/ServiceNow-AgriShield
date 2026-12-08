"""Deterministic threshold rules (demonstration thresholds, configurable)."""

from __future__ import annotations

from dataclasses import dataclass

from shared.schemas.events import ReadingType

UNITS = {
    ReadingType.SOIL_MOISTURE: "%",
    ReadingType.TEMPERATURE: "C",
    ReadingType.HUMIDITY: "%",
    ReadingType.WATER_LEVEL: "%",
}

VALUE_RANGES = {
    ReadingType.SOIL_MOISTURE: (0.0, 100.0),
    ReadingType.TEMPERATURE: (-20.0, 60.0),
    ReadingType.HUMIDITY: (0.0, 100.0),
    ReadingType.WATER_LEVEL: (0.0, 100.0),
}


@dataclass(frozen=True)
class Threshold:
    reading_type: ReadingType
    comparison: str  # BELOW | ABOVE
    value: float
    unit: str

    def breached(self, reading: float) -> bool:
        return reading < self.value if self.comparison == "BELOW" else reading > self.value


def thresholds_from(settings) -> dict[ReadingType, Threshold]:
    return {
        ReadingType.SOIL_MOISTURE: Threshold(ReadingType.SOIL_MOISTURE, "BELOW", settings.soil_moisture_min_pct, "%"),
        ReadingType.TEMPERATURE: Threshold(ReadingType.TEMPERATURE, "ABOVE", settings.temperature_max_c, "C"),
        ReadingType.HUMIDITY: Threshold(ReadingType.HUMIDITY, "BELOW", settings.humidity_min_pct, "%"),
        ReadingType.WATER_LEVEL: Threshold(ReadingType.WATER_LEVEL, "BELOW", settings.water_level_min_pct, "%"),
    }


def check_range(reading_type: ReadingType, value: float) -> None:
    low, high = VALUE_RANGES[reading_type]
    if not low <= value <= high:
        raise ValueError(f"{reading_type.value} must be between {low:g} and {high:g}")
