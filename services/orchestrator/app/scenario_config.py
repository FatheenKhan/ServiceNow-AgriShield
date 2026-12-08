"""One scenario configuration, validated as a whole, split into four system payloads.

The configuration reuses the activation schemas of the four simulated systems, so a
configuration that passes here is exactly what those systems accept. Derived values
(threshold breaches, flight suitability, stock shortfall, mission eligibility) are
NOT part of the configuration: each owning system computes them with its own
deterministic rules when the scenario is activated.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.drone_service.app.services.scenario_adapter import ScenarioDrone
from services.iot_service.app.schemas import ScenarioSensor
from services.resource_service.app.schemas import ScenarioInventoryItem, ScenarioOfficer
from services.weather_service.app.schemas import WeatherScenarioState
from shared.schemas.events import AnomalyType
from shared.scenarios.framework import SCENARIO_KEY_PATTERN
from shared.utilities.ids import FARM_ID_PATTERN

# Demonstration operating limit used only for a preview *hint*; the Drone service decides.
DRONE_MIN_BATTERY_HINT = 40


class ScenarioSource(str, Enum):
    PRESET = "PRESET"
    CLAUDE = "CLAUDE"
    CUSTOM = "CUSTOM"


class FarmConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    farm_name: str = Field(min_length=2, max_length=100)
    farmer_name: str = Field(min_length=2, max_length=100)
    location: str = Field(min_length=2, max_length=200)
    crop_type: str = Field(min_length=2, max_length=60)
    total_area_acres: float = Field(gt=0, le=10000)


class ObservationConfig(BaseModel):
    """What the drone reports: a routine survey or a possible anomaly."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["SURVEY", "ANOMALY"]
    anomaly_type: AnomalyType | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    affected_area_acres: float | None = Field(default=None, gt=0)
    surveyed_area_acres: float | None = Field(default=None, gt=0)
    vegetation_index: float | None = Field(default=None, ge=-1, le=1)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _shape(self) -> "ObservationConfig":
        if self.kind == "ANOMALY":
            missing = [n for n in ("anomaly_type", "confidence", "affected_area_acres") if getattr(self, n) is None]
            if missing:
                raise ValueError(f"an ANOMALY observation needs {', '.join(missing)}")
        elif self.anomaly_type or self.affected_area_acres or self.confidence is not None:
            raise ValueError("a SURVEY observation has no anomaly_type, confidence or affected_area_acres")
        return self


class ResourcesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inventory: list[ScenarioInventoryItem] = Field(default_factory=list, max_length=30)
    officers: list[ScenarioOfficer] = Field(default_factory=list, max_length=20)


class ScenarioConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_key: str = Field(pattern=SCENARIO_KEY_PATTERN)
    title: str = Field(min_length=3, max_length=120)
    summary: str = Field(min_length=3, max_length=1000)
    source: ScenarioSource = ScenarioSource.CUSTOM
    farm: FarmConfig
    drone: ScenarioDrone
    observation: ObservationConfig
    sensors: list[ScenarioSensor] = Field(min_length=1, max_length=5)
    weather: WeatherScenarioState
    resources: ResourcesConfig
    expected_outcome: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="What the scenario is designed to show. Documentation only: actual results come from the systems and ServiceNow.",
    )

    @model_validator(mode="after")
    def _cross_checks(self) -> "ScenarioConfig":
        errors = cross_system_errors(self)
        if errors:
            raise ValueError("; ".join(errors))
        return self


def cross_system_errors(config: ScenarioConfig) -> list[str]:
    """Consistency rules across systems (one configuration must never contradict itself)."""
    errors: list[str] = []
    area = config.farm.total_area_acres
    obs = config.observation
    if obs.affected_area_acres and obs.affected_area_acres > area:
        errors.append(f"affected area {obs.affected_area_acres:g} ac exceeds farm area {area:g} ac")
    if obs.surveyed_area_acres and obs.surveyed_area_acres > area:
        errors.append(f"surveyed area {obs.surveyed_area_acres:g} ac exceeds farm area {area:g} ac")
    sensor_ids = [s.sensor_id for s in config.sensors]
    if len(sensor_ids) != len(set(sensor_ids)):
        errors.append("sensor_id values must be unique")
    resource_ids = [i.resource_id for i in config.resources.inventory]
    if len(resource_ids) != len(set(resource_ids)):
        errors.append("resource_id values must be unique")
    officer_ids = [o.officer_id for o in config.resources.officers]
    if len(officer_ids) != len(set(officer_ids)):
        errors.append("officer_id values must be unique")
    return errors


def warnings_for(config: ScenarioConfig) -> list[str]:
    """Non-blocking notes shown in the preview."""
    notes: list[str] = []
    obs = config.observation
    if obs.kind == "ANOMALY":
        treats = [i for i in config.resources.inventory if obs.anomaly_type in i.treats and i.application_rate_per_acre]
        if not treats:
            notes.append(
                f"No inventory item in this configuration treats {obs.anomaly_type.value}; the Resource system will use the depot's existing stock (or report none)."
            )
    if config.drone.battery_level < DRONE_MIN_BATTERY_HINT:
        notes.append(f"Drone battery {config.drone.battery_level}% is below the usual {DRONE_MIN_BATTERY_HINT}% mission limit (the Drone system decides).")
    return notes


# ---- payloads -------------------------------------------------------------

SYSTEMS = ("drone", "iot", "weather", "resource")


def activation_payloads(config: ScenarioConfig, scenario_id: str, correlation_id: str, started_by: str | None) -> dict[str, dict[str, Any]]:
    base = {
        "scenario_id": scenario_id,
        "scenario_key": config.scenario_key,
        "farm_id": config.farm.farm_id,
        "correlation_id": correlation_id,
        "started_by": started_by,
    }
    resource_state: dict[str, Any] = config.resources.model_dump(mode="json")
    if config.observation.kind == "ANOMALY":
        resource_state["treatment_check"] = {
            "anomaly_type": config.observation.anomaly_type.value,
            "affected_area_acres": config.observation.affected_area_acres,
        }
    return {
        "drone": {**base, "state": {"drones": [config.drone.model_dump(mode="json")]}},
        "iot": {**base, "state": {"sensors": [s.model_dump(mode="json") for s in config.sensors]}},
        "weather": {**base, "state": config.weather.model_dump(mode="json")},
        "resource": {**base, "state": resource_state},
    }


def drone_event(config: ScenarioConfig, scenario_id: str) -> dict[str, Any]:
    obs = config.observation
    if obs.kind == "ANOMALY":
        data = {
            "drone_id": config.drone.drone_id,
            "anomaly_type": obs.anomaly_type.value,
            "confidence": obs.confidence,
            "affected_area_acres": obs.affected_area_acres,
        }
        if config.drone.latitude is not None and config.drone.longitude is not None:
            data["location"] = {"latitude": config.drone.latitude, "longitude": config.drone.longitude}
        event_type = "CROP_ANOMALY_DETECTED"
    else:
        data = {"drone_id": config.drone.drone_id, "surveyed_area_acres": obs.surveyed_area_acres or config.farm.total_area_acres}
        event_type = "CROP_SURVEY_COMPLETED"
    if obs.vegetation_index is not None:
        data["vegetation_index"] = obs.vegetation_index
    if obs.notes:
        data["notes"] = obs.notes
    return {
        "event_id": f"{scenario_id}-drone",
        "event_type": event_type,
        "farm_id": config.farm.farm_id,
        "scenario_id": scenario_id,
        "data": data,
    }


def planned_events(config: ScenarioConfig, scenario_id: str) -> list[dict[str, Any]]:
    """Events the run will send, in order. IoT and weather alerts are conditional on the
    owning system's rules, evaluated after activation."""
    return [
        {"system": "drone", "path": "/api/v1/events", "condition": "always", "payload": drone_event(config, scenario_id)},
        {
            "system": "iot",
            "path": "/api/v1/alerts",
            "condition": "one alert per threshold breach the IoT system reports after activation",
            "payload": {"farm_id": config.farm.farm_id, "reading_type": "<breached reading type>", "scenario_id": scenario_id,
                        "event_id": f"{scenario_id}-iot-<READING_TYPE>"},
        },
        {
            "system": "weather",
            "path": "/api/v1/alerts",
            "condition": "only if the Weather system rates flight MARGINAL or UNSUITABLE after activation",
            "payload": {"farm_id": config.farm.farm_id, "scenario_id": scenario_id, "event_id": f"{scenario_id}-weather"},
        },
    ]
