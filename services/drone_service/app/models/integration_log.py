from __future__ import annotations

from services.drone_service.app.database import Base
from shared.integrations.outbox import IntegrationLogMixin


class IntegrationLog(IntegrationLogMixin, Base):
    __tablename__ = "integration_logs"
