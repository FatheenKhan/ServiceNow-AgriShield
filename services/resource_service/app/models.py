"""Resource Management tables. All inventory, officers and requests are simulated.

Inventory items and officers belong to the depot / service area of one farm
(``farm_id``), so a scenario run on one farm never changes another farm's stock.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Float, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from shared.scenarios.framework import ScenarioRunMixin
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now


class Base(DeclarativeBase):
    pass


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    resource_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(30))
    unit: Mapped[str] = mapped_column(String(16))
    quantity_available: Mapped[float] = mapped_column(Float)
    reorder_level: Mapped[float] = mapped_column(Float, default=0)
    treats_json: Mapped[str] = mapped_column(Text, default="[]")
    application_rate_per_acre: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class FieldOfficer(Base):
    __tablename__ = "field_officers"

    officer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(100))
    specialisation: Mapped[str] = mapped_column(String(40))
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    assigned_request_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)


class ResourceRequest(Base):
    __tablename__ = "resource_requests"

    request_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    request_type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(16), index=True)
    lines_json: Mapped[str] = mapped_column(Text, default="[]")
    officer_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    purpose: Mapped[str] = mapped_column(String(500))
    incident_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    requested_by: Mapped[str] = mapped_column(String(100))
    approval_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)
    fulfilled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class ScenarioRun(ScenarioRunMixin, Base):
    __tablename__ = "scenario_runs"
