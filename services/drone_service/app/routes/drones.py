from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from services.drone_service.app.config import DroneServiceSettings
from services.drone_service.app.database import get_db
from services.drone_service.app.dependencies import get_settings, require_any_client, require_operator
from services.drone_service.app.schemas.drone import (
    DroneListResponse,
    DroneRegisterRequest,
    DroneResponse,
    DroneTelemetryUpdate,
)
from services.drone_service.app.services import drone_registry
from shared.utilities.ids import FARM_ID_PATTERN

router = APIRouter(prefix="/api/v1/drones", tags=["Drones"])


@router.get("", response_model=DroneListResponse, summary="List registered drones")
def list_drones(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    db: Session = Depends(get_db),
    settings: DroneServiceSettings = Depends(get_settings),
    _client=Depends(require_any_client),
) -> DroneListResponse:
    drones = drone_registry.list_drones(db, farm_id)
    items = [drone_registry.to_response(d, settings.min_mission_battery_percent) for d in drones]
    return DroneListResponse(count=len(items), drones=items)


@router.get(
    "/available",
    response_model=DroneListResponse,
    summary="Drones eligible for a mission (available, operational, enough battery)",
)
def list_available(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    db: Session = Depends(get_db),
    settings: DroneServiceSettings = Depends(get_settings),
    _client=Depends(require_any_client),
) -> DroneListResponse:
    drones = drone_registry.list_available(db, settings.min_mission_battery_percent, farm_id)
    items = [drone_registry.to_response(d, settings.min_mission_battery_percent) for d in drones]
    return DroneListResponse(count=len(items), drones=items)


@router.get("/{drone_id}", response_model=DroneResponse, summary="Get one drone")
def get_drone(
    drone_id: str,
    db: Session = Depends(get_db),
    settings: DroneServiceSettings = Depends(get_settings),
    _client=Depends(require_any_client),
) -> DroneResponse:
    return drone_registry.to_response(drone_registry.get_drone(db, drone_id), settings.min_mission_battery_percent)


@router.post("", response_model=DroneResponse, status_code=status.HTTP_201_CREATED, summary="Register a simulated drone")
def register_drone(
    request: DroneRegisterRequest,
    db: Session = Depends(get_db),
    settings: DroneServiceSettings = Depends(get_settings),
    _client=Depends(require_operator),
) -> DroneResponse:
    drone = drone_registry.register_drone(db, request)
    return drone_registry.to_response(drone, settings.min_mission_battery_percent)


@router.patch("/{drone_id}", response_model=DroneResponse, summary="Update simulated telemetry / status")
def update_drone(
    drone_id: str,
    update: DroneTelemetryUpdate,
    db: Session = Depends(get_db),
    settings: DroneServiceSettings = Depends(get_settings),
    _client=Depends(require_operator),
) -> DroneResponse:
    drone = drone_registry.update_telemetry(db, drone_id, update)
    return drone_registry.to_response(drone, settings.min_mission_battery_percent)
