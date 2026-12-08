"""IoT Monitoring tables. All sensors and readings are simulated."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from shared.integrations.outbox import IntegrationLogMixin, PublishedEventMixin
from shared.scenarios.framework import ScenarioRunMixin
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now


class Base(DeclarativeBase):
    pass


class Sensor(Base):
    __tablename__ = "sensors"

    sensor_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(100))
    field_zone: Mapped[str | None] = mapped_column(String(100), nullable=True)
    measures_json: Mapped[str] = mapped_column(Text)  # JSON list of ReadingType values
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class Reading(Base):
    __tablename__ = "readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sensor_id: Mapped[str] = mapped_column(ForeignKey("sensors.sensor_id"), index=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    reading_type: Mapped[str] = mapped_column(String(20))
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(10))
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)


class PublishedEvent(PublishedEventMixin, Base):
    __tablename__ = "published_events"


class IntegrationLog(IntegrationLogMixin, Base):
    __tablename__ = "integration_logs"


class ScenarioRun(ScenarioRunMixin, Base):
    __tablename__ = "scenario_runs"
