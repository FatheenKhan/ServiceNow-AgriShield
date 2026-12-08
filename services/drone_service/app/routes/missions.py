from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from services.drone_service.app.config import DroneServiceSettings
from services.drone_service.app.database import get_db
from services.drone_service.app.dependencies import get_settings, require_any_client, require_servicenow
from services.drone_service.app.schemas.mission import MissionCreateRequest, MissionResponse, MissionStatusUpdate
from services.drone_service.app.services import mission_service
from shared.utilities.correlation import get_correlation_id

router = APIRouter(prefix="/api/v1/missions", tags=["Missions"])


@router.post(
    "",
    response_model=MissionResponse,
    status_code=201,
    responses={
        200: {"description": "Mission already exists for this ServiceNow mission number (idempotent)."},
        403: {"description": "Caller is not ServiceNow, or ServiceNow has not approved the mission."},
        409: {"description": "Drone is not eligible (availability, maintenance or battery)."},
        503: {"description": "Approval could not be verified with ServiceNow; mission not created."},
    },
    summary="Create a mission requested by ServiceNow (approval verified with ServiceNow)",
)
def create_mission(
    body: MissionCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: DroneServiceSettings = Depends(get_settings),
    _client=Depends(require_servicenow),
) -> JSONResponse:
    mission, created = mission_service.create_mission(
        db, body, request.app.state.approval_verifier, settings.min_mission_battery_percent, get_correlation_id()
    )
    return JSONResponse(
        status_code=201 if created else 200,
        content=MissionResponse.model_validate(mission).model_dump(mode="json"),
    )


@router.get("/{mission_id}", response_model=MissionResponse, summary="Get mission status")
def get_mission(
    mission_id: str,
    db: Session = Depends(get_db),
    _client=Depends(require_any_client),
) -> MissionResponse:
    return MissionResponse.model_validate(mission_service.get_mission(db, mission_id))


@router.patch("/{mission_id}", response_model=MissionResponse, summary="Update simulated mission status")
def update_mission(
    mission_id: str,
    update: MissionStatusUpdate,
    db: Session = Depends(get_db),
    _client=Depends(require_any_client),
) -> MissionResponse:
    return MissionResponse.model_validate(mission_service.update_status(db, mission_id, update))
