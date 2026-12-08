from __future__ import annotations

from datetime import datetime

from sqlalchemy import Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from services.drone_service.app.database import Base
from services.drone_service.app.models.enums import MissionStatus
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now


class Mission(Base):
    __tablename__ = "missions"

    mission_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    servicenow_mission_number: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    incident_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    drone_id: Mapped[str] = mapped_column(ForeignKey("drones.drone_id"))
    mission_type: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default=MissionStatus.SCHEDULED.value)
    target_area_acres: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Evidence of the ServiceNow approval that was verified before creation.
    approved_by: Mapped[str] = mapped_column(String(100))
    approved_at: Mapped[str] = mapped_column(String(32))
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    scheduled_time: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    status_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)
