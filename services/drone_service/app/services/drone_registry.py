"""Drone registry: registration, telemetry and mission eligibility rules."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.drone_service.app.models import Drone
from services.drone_service.app.models.enums import DroneAvailability, MaintenanceStatus
from services.drone_service.app.schemas.drone import DroneRegisterRequest, DroneResponse, DroneTelemetryUpdate
from shared.utilities.errors import ApiError


def eligibility_issues(drone: Drone, min_battery_percent: int) -> list[str]:
    """Deterministic operational checks a drone must pass before a mission."""
    issues: list[str] = []
    if drone.availability != DroneAvailability.AVAILABLE.value:
        issues.append(f"Drone availability is {drone.availability}, expected AVAILABLE.")
    if drone.maintenance_status != MaintenanceStatus.OPERATIONAL.value:
        issues.append(f"Maintenance status is {drone.maintenance_status}, expected OPERATIONAL.")
    if drone.battery_level < min_battery_percent:
        issues.append(f"Battery level {drone.battery_level}% is below the minimum of {min_battery_percent}%.")
    return issues


def to_response(drone: Drone, min_battery_percent: int) -> DroneResponse:
    response = DroneResponse.model_validate(drone)
    issues = eligibility_issues(drone, min_battery_percent)
    response.eligible_for_mission = not issues
    response.eligibility_issues = issues
    return response


def list_drones(db: Session, farm_id: str | None = None) -> list[Drone]:
    query = select(Drone).order_by(Drone.drone_id)
    if farm_id:
        query = query.where(Drone.farm_id == farm_id)
    return list(db.scalars(query))


def list_available(db: Session, min_battery_percent: int, farm_id: str | None = None) -> list[Drone]:
    return [d for d in list_drones(db, farm_id) if not eligibility_issues(d, min_battery_percent)]


def get_drone(db: Session, drone_id: str) -> Drone:
    drone = db.get(Drone, drone_id)
    if drone is None:
        raise ApiError(404, "DRONE_NOT_FOUND", f"Drone {drone_id} is not registered.")
    return drone


def register_drone(db: Session, request: DroneRegisterRequest) -> Drone:
    if db.get(Drone, request.drone_id) is not None:
        raise ApiError(409, "DRONE_ALREADY_REGISTERED", f"Drone {request.drone_id} is already registered.")
    drone = Drone(
        drone_id=request.drone_id,
        farm_id=request.farm_id,
        model=request.model,
        battery_level=request.battery_level,
        latitude=request.latitude,
        longitude=request.longitude,
        availability=request.availability.value,
        maintenance_status=request.maintenance_status.value,
        is_simulated=True,
    )
    db.add(drone)
    db.commit()
    return drone


def update_telemetry(db: Session, drone_id: str, update: DroneTelemetryUpdate) -> Drone:
    drone = get_drone(db, drone_id)
    changes = update.model_dump(exclude_unset=True)
    if not changes:
        raise ApiError(400, "INVALID_REQUEST", "Provide at least one field to update.")
    for name, value in changes.items():
        if value is None:
            raise ApiError(400, "INVALID_REQUEST", f"{name} cannot be null.")
        setattr(drone, name, value.value if hasattr(value, "value") else value)
    db.commit()
    return drone
