from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now


class Base(DeclarativeBase):
    pass


class RunRecord(Base):
    """One scenario run as coordinated by the orchestrator, with its step timeline."""

    __tablename__ = "scenario_runs"

    scenario_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scenario_key: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(16))
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    correlation_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), index=True)
    started_by: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    config_json: Mapped[str] = mapped_column(Text)
    steps_json: Mapped[str] = mapped_column(Text, default="[]")
    results_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)
    reset_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
