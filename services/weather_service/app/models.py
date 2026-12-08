"""Weather Monitoring tables. All weather data is simulated."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from shared.integrations.outbox import IntegrationLogMixin, PublishedEventMixin
from shared.scenarios.framework import ScenarioRunMixin
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now


class Base(DeclarativeBase):
    pass


class CurrentWeather(Base):
    __tablename__ = "current_weather"

    farm_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    location_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    condition: Mapped[str] = mapped_column(String(40))
    temperature_c: Mapped[float] = mapped_column(Float)
    humidity_pct: Mapped[float] = mapped_column(Float)
    wind_speed_kmph: Mapped[float] = mapped_column(Float)
    rainfall_probability_pct: Mapped[float] = mapped_column(Float)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)


class ForecastPeriod(Base):
    __tablename__ = "forecast_periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime)
    duration_hours: Mapped[int] = mapped_column(Integer)
    condition: Mapped[str] = mapped_column(String(40))
    temperature_c: Mapped[float] = mapped_column(Float)
    wind_speed_kmph: Mapped[float] = mapped_column(Float)
    rainfall_probability_pct: Mapped[float] = mapped_column(Float)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PublishedEvent(PublishedEventMixin, Base):
    __tablename__ = "published_events"


class IntegrationLog(IntegrationLogMixin, Base):
    __tablename__ = "integration_logs"


class ScenarioRun(ScenarioRunMixin, Base):
    __tablename__ = "scenario_runs"
