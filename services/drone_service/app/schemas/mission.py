from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from services.drone_service.app.models.enums import MissionStatus, MissionType
from shared.schemas.events import validate_utc
from shared.utilities.ids import CORRELATION_ID_PATTERN, DRONE_ID_PATTERN, FARM_ID_PATTERN, SCENARIO_ID_PATTERN
from shared.utilities.time import to_iso_utc

SERVICENOW_NUMBER_PATTERN = r"^[A-Z]{2,8}[0-9]{4,12}$"


class MissionCreateRequest(BaseModel):
    """Mission request from ServiceNow.

    There is deliberately no approval field: approval is verified by asking
    ServiceNow about ``servicenow_mission_number`` (unknown fields such as
    ``approval_status`` are rejected with HTTP 400).
    """

    model_config = ConfigDict(extra="forbid")

    servicenow_mission_number: str = Field(pattern=SERVICENOW_NUMBER_PATTERN, examples=["DMSN0001001"])
    incident_number: str | None = Field(default=None, pattern=SERVICENOW_NUMBER_PATTERN, examples=["CINC0001001"])
    farm_id: str = Field(pattern=FARM_ID_PATTERN)
    drone_id: str = Field(pattern=DRONE_ID_PATTERN)
    mission_type: MissionType = MissionType.CROP_INSPECTION
    target_area_acres: float | None = Field(default=None, gt=0, le=100000)
    scheduled_time: datetime | None = None
    correlation_id: str | None = Field(default=None, pattern=CORRELATION_ID_PATTERN)
    scenario_id: str | None = Field(default=None, pattern=SCENARIO_ID_PATTERN)

    @field_validator("scheduled_time")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return None if value is None else validate_utc(value)


class MissionStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: MissionStatus
    reason: str | None = Field(default=None, max_length=500)


class MissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    mission_id: str
    servicenow_mission_number: str
    incident_number: str | None
    farm_id: str
    drone_id: str
    mission_type: MissionType
    status: MissionStatus
    target_area_acres: float | None
    approved_by: str
    approved_at: str
    correlation_id: str | None
    scenario_id: str | None = None
    scheduled_time: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    status_reason: str | None
    simulated: bool = True
    created_at: datetime
    updated_at: datetime

    @field_serializer("scheduled_time", "started_at", "completed_at", "created_at", "updated_at")
    def _ts(self, value: datetime | None) -> str | None:
        return to_iso_utc(value)
