"""Mission creation and status tracking with independent validation."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.drone_service.app.models import Mission
from services.drone_service.app.models.enums import DroneAvailability, MissionStatus
from services.drone_service.app.schemas.mission import MissionCreateRequest, MissionStatusUpdate
from services.drone_service.app.services.approval_verifier import ApprovalVerifier
from services.drone_service.app.services.drone_registry import eligibility_issues, get_drone
from shared.utilities.errors import ApiError
from shared.utilities.ids import new_mission_id
from shared.utilities.time import utc_now

logger = logging.getLogger(__name__)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    MissionStatus.SCHEDULED.value: {MissionStatus.IN_PROGRESS.value, MissionStatus.CANCELLED.value, MissionStatus.FAILED.value},
    MissionStatus.IN_PROGRESS.value: {MissionStatus.COMPLETED.value, MissionStatus.FAILED.value},
    MissionStatus.COMPLETED.value: set(),
    MissionStatus.FAILED.value: set(),
    MissionStatus.CANCELLED.value: set(),
}


def create_mission(
    db: Session,
    request: MissionCreateRequest,
    verifier: ApprovalVerifier,
    min_battery_percent: int,
    correlation_id: str | None,
) -> tuple[Mission, bool]:
    """Returns ``(mission, created)``. Repeating a request is idempotent."""
    existing = db.scalar(
        select(Mission).where(Mission.servicenow_mission_number == request.servicenow_mission_number)
    )
    if existing is not None:
        if existing.drone_id != request.drone_id or existing.farm_id != request.farm_id:
            raise ApiError(
                409,
                "MISSION_CONFLICT",
                f"{request.servicenow_mission_number} already exists with a different drone or farm.",
            )
        return existing, False

    # 1. Independent operational validation (deterministic, no AI involved).
    drone = get_drone(db, request.drone_id)
    if drone.farm_id != request.farm_id:
        raise ApiError(400, "DRONE_FARM_MISMATCH", f"Drone {drone.drone_id} is registered to {drone.farm_id}, not {request.farm_id}.")
    issues = eligibility_issues(drone, min_battery_percent)
    if issues:
        raise ApiError(409, "DRONE_NOT_ELIGIBLE", f"Drone {drone.drone_id} cannot fly this mission.", issues)

    # 2. Trusted approval verification with ServiceNow (fail closed).
    approval = verifier.verify(
        db, request.servicenow_mission_number, request.farm_id, request.drone_id,
        request.correlation_id or correlation_id,
    )

    mission = Mission(
        mission_id=new_mission_id(),
        servicenow_mission_number=request.servicenow_mission_number,
        incident_number=request.incident_number,
        farm_id=request.farm_id,
        drone_id=drone.drone_id,
        mission_type=request.mission_type.value,
        status=MissionStatus.SCHEDULED.value,
        target_area_acres=request.target_area_acres,
        approved_by=approval.approved_by,
        approved_at=approval.approved_at,
        correlation_id=request.correlation_id or correlation_id,
        scenario_id=request.scenario_id,
        scheduled_time=request.scheduled_time or utc_now(),
    )
    drone.availability = DroneAvailability.ASSIGNED.value
    db.add(mission)
    db.commit()
    logger.info("Mission %s created for %s (ServiceNow %s)", mission.mission_id, drone.drone_id, mission.servicenow_mission_number)
    return mission, True


def get_mission(db: Session, mission_id: str) -> Mission:
    mission = db.get(Mission, mission_id)
    if mission is None:
        raise ApiError(404, "MISSION_NOT_FOUND", f"Mission {mission_id} was not found.")
    return mission


def update_status(db: Session, mission_id: str, update: MissionStatusUpdate) -> Mission:
    mission = get_mission(db, mission_id)
    new_status = update.status.value
    if new_status == mission.status:
        return mission
    if new_status not in ALLOWED_TRANSITIONS[mission.status]:
        raise ApiError(409, "INVALID_STATUS_TRANSITION", f"Cannot change mission from {mission.status} to {new_status}.")

    drone = get_drone(db, mission.drone_id)
    now = utc_now()
    if new_status == MissionStatus.IN_PROGRESS.value:
        mission.started_at = now
        drone.availability = DroneAvailability.IN_FLIGHT.value
    else:  # terminal states release the drone
        mission.completed_at = now
        drone.availability = DroneAvailability.AVAILABLE.value
    mission.status = new_status
    mission.status_reason = update.reason
    db.commit()
    return mission
