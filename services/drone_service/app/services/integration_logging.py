"""Persist outbound integration attempts to the integration_logs table."""

from __future__ import annotations

from sqlalchemy.orm import Session

from services.drone_service.app.models import IntegrationLog
from shared.integrations.servicenow import AttemptCallback, AttemptLog


def attempt_logger(db: Session, event_id: str | None = None) -> AttemptCallback:
    def _log(entry: AttemptLog) -> None:
        db.add(
            IntegrationLog(
                integration_name=entry.integration_name,
                endpoint=entry.endpoint,
                http_method=entry.http_method,
                attempt=entry.attempt,
                request_status=entry.request_status,
                response_status=entry.response_status,
                correlation_id=entry.correlation_id,
                event_id=event_id,
                duration_ms=entry.duration_ms,
                error_details=(entry.error_details or None) and entry.error_details[:2000],
            )
        )

    return _log
