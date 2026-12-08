from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from services.drone_service.app.database import Base
from services.drone_service.app.models.enums import DroneAvailability, MaintenanceStatus
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now


class Drone(Base):
    __tablename__ = "drones"

    drone_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    model: Mapped[str] = mapped_column(String(64))
    battery_level: Mapped[int] = mapped_column(Integer)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    availability: Mapped[str] = mapped_column(String(16), default=DroneAvailability.AVAILABLE.value)
    maintenance_status: Mapped[str] = mapped_column(String(24), default=MaintenanceStatus.OPERATIONAL.value)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    registered_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    last_updated: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)
