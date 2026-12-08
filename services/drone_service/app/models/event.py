from __future__ import annotations

from services.drone_service.app.database import Base
from shared.integrations.outbox import PublishedEventMixin


class PublishedEvent(PublishedEventMixin, Base):
    """Outbox of events this service publishes to ServiceNow."""

    __tablename__ = "published_events"
