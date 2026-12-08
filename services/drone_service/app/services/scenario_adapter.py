"""Scenario activation for the Drone Management service.

Snapshot / restore covers the farm's drones. Missions created during a run (tagged
with its scenario_id) are cancelled on reset, never deleted.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.drone_service.app.models import Drone, Mission
from services.drone_service.app.models.enums import DroneAvailability, MaintenanceStatus, MissionStatus
from services.drone_service.app.services.drone_registry import eligibility_issues
from shared.scenarios.framework import ScenarioActivationBase
from shared.utilities.errors import ApiError
from shared.utilities.ids import DRONE_ID_PATTERN
from shared.utilities.time import utc_now

_DRONE_FIELDS = ("drone_id", "farm_id", "model", "battery_level", "latitude", "longitude", "availability", "maintenance_status", "is_simulated")
_TERMINAL = {MissionStatus.COMPLETED.value, MissionStatus.FAILED.value, MissionStatus.CANCELLED.value}


class ScenarioDrone(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drone_id: str = Field(pattern=DRONE_ID_PATTERN)
    model: str = Field(default="Simulated survey quadcopter Q-1", min_length=1, max_length=64)
    battery_level: int = Field(ge=0, le=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    availability: DroneAvailability = DroneAvailability.AVAILABLE
    maintenance_status: MaintenanceStatus = MaintenanceStatus.OPERATIONAL


class DroneScenarioState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drones: list[ScenarioDrone] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def _unique(self) -> "DroneScenarioState":
        ids = [d.drone_id for d in self.drones]
        if len(ids) != len(set(ids)):
            raise ValueError("drone_id values must be unique")
        return self


class DroneScenarioActivation(ScenarioActivationBase):
    state: DroneScenarioState


class DroneScenarioAdapter:
    def __init__(self, min_battery_percent: int) -> None:
        self.min_battery_percent = min_battery_percent

    def snapshot(self, db: Session, farm_id: str) -> dict[str, Any]:
        drones = db.scalars(select(Drone).where(Drone.farm_id == farm_id).order_by(Drone.drone_id))
        return {"drones": [{f: getattr(d, f) for f in _DRONE_FIELDS} for d in drones]}

    def apply(self, db: Session, farm_id: str, state: DroneScenarioState, scenario_id: str) -> dict[str, Any]:
        for item in state.drones:
            drone = db.get(Drone, item.drone_id)
            if drone is not None and drone.farm_id != farm_id:
                raise ApiError(409, "DRONE_FARM_CONFLICT", f"Drone {item.drone_id} is registered to {drone.farm_id}, not {farm_id}.")
            if drone is None:
                drone = Drone(drone_id=item.drone_id, farm_id=farm_id, is_simulated=True)
                db.add(drone)
            drone.model = item.model
            drone.battery_level = item.battery_level
            drone.latitude = item.latitude
            drone.longitude = item.longitude
            drone.availability = item.availability.value
            drone.maintenance_status = item.maintenance_status.value
            drone.last_updated = utc_now()
        db.flush()
        drones = list(db.scalars(select(Drone).where(Drone.farm_id == farm_id).order_by(Drone.drone_id)))
        return {
            "drones": [
                {
                    "drone_id": d.drone_id,
                    "battery_level": d.battery_level,
                    "availability": d.availability,
                    "maintenance_status": d.maintenance_status,
                    "eligible_for_mission": not eligibility_issues(d, self.min_battery_percent),
                    "eligibility_issues": eligibility_issues(d, self.min_battery_percent),
                }
                for d in drones
            ],
            "eligible_drones": sum(1 for d in drones if not eligibility_issues(d, self.min_battery_percent)),
            "min_mission_battery_percent": self.min_battery_percent,
        }

    def restore(self, db: Session, farm_id: str, snapshot: dict[str, Any], scenario_id: str) -> None:
        for mission in db.scalars(select(Mission).where(Mission.scenario_id == scenario_id)):
            if mission.status not in _TERMINAL:
                mission.status = MissionStatus.CANCELLED.value
                mission.status_reason = f"Scenario run {scenario_id} was reset."
                mission.completed_at = utc_now()

        saved = {d["drone_id"]: d for d in snapshot.get("drones", [])}
        for drone in list(db.scalars(select(Drone).where(Drone.farm_id == farm_id))):
            if drone.drone_id in saved:
                for field, value in saved.pop(drone.drone_id).items():
                    setattr(drone, field, value)
                drone.last_updated = utc_now()
            elif db.scalar(select(Mission.mission_id).where(Mission.drone_id == drone.drone_id).limit(1)):
                drone.availability = DroneAvailability.OFFLINE.value  # keep mission history intact
            else:
                db.delete(drone)
        for values in saved.values():  # drones removed during the run
            db.add(Drone(**values))
        db.flush()
