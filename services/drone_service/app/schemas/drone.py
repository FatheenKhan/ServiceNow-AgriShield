from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from services.drone_service.app.models.enums import DroneAvailability, MaintenanceStatus
from shared.utilities.ids import DRONE_ID_PATTERN, FARM_ID_PATTERN
from shared.utilities.time import to_iso_utc


class DroneRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drone_id: str = Field(pattern=DRONE_ID_PATTERN, examples=["DRONE-004"])
    farm_id: str = Field(pattern=FARM_ID_PATTERN, examples=["FARM-101"])
    model: str = Field(min_length=1, max_length=64, examples=["Simulated quadcopter Q-1"])
    battery_level: int = Field(ge=0, le=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    availability: DroneAvailability = DroneAvailability.AVAILABLE
    maintenance_status: MaintenanceStatus = MaintenanceStatus.OPERATIONAL


class DroneTelemetryUpdate(BaseModel):
    """Simulated telemetry / status update. Only supplied fields change."""

    model_config = ConfigDict(extra="forbid")

    battery_level: int | None = Field(default=None, ge=0, le=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    availability: DroneAvailability | None = None
    maintenance_status: MaintenanceStatus | None = None


class DroneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    drone_id: str
    farm_id: str
    model: str
    battery_level: int
    latitude: float | None
    longitude: float | None
    availability: DroneAvailability
    maintenance_status: MaintenanceStatus
    is_simulated: bool
    eligible_for_mission: bool = False
    eligibility_issues: list[str] = []
    registered_at: datetime
    last_updated: datetime

    @field_serializer("registered_at", "last_updated")
    def _ts(self, value: datetime) -> str | None:
        return to_iso_utc(value)


class DroneListResponse(BaseModel):
    count: int
    simulated_data: bool = True
    drones: list[DroneResponse]
