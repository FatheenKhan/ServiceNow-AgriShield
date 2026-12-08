"""Persist outbound integration attempts to the integration_logs table."""

from __future__ import annotations

from sqlalchemy.orm import Session

from services.drone_service.app.models import IntegrationLog
from shared.integrations.outbox import attempt_logger as _shared_attempt_logger
from shared.integrations.servicenow import AttemptCallback


def attempt_logger(db: Session, event_id: str | None = None) -> AttemptCallback:
    return _shared_attempt_logger(db, IntegrationLog, event_id)
