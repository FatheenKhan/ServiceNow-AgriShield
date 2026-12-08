from __future__ import annotations

from datetime import datetime

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from services.drone_service.app.database import Base
from services.drone_service.app.models.enums import DeliveryStatus
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now


class PublishedEvent(Base):
    """Outbox of events this service publishes to ServiceNow.

    The primary key on ``event_id`` is the duplicate-event protection: an
    event ID can only ever be stored once.
    """

    __tablename__ = "published_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64))
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime)
    envelope_json: Mapped[str] = mapped_column(Text)
    request_hash: Mapped[str] = mapped_column(String(64))
    delivery_status: Mapped[str] = mapped_column(String(20), default=DeliveryStatus.PENDING.value, index=True)
    delivery_attempts: Mapped[int] = mapped_column(Integer, default=0)
    servicenow_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    servicenow_response_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    delivered_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)
