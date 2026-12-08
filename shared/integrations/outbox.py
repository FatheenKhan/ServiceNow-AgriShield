"""Transactional outbox for events published to ServiceNow, shared by all services.

Each service declares its own tables from the mixins::

    class PublishedEvent(PublishedEventMixin, Base):
        __tablename__ = "published_events"

    class IntegrationLog(IntegrationLogMixin, Base):
        __tablename__ = "integration_logs"

and uses :class:`OutboxPublisher` to store an event *before* delivering it, so nothing
is lost when ServiceNow is unavailable. The ``event_id`` primary key is the local
duplicate-event protection; ServiceNow de-duplicates on ``event_id`` as well.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import Integer, String, Text, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from shared.integrations.servicenow import AttemptCallback, AttemptLog, ServiceNowClient
from shared.schemas.events import EventEnvelope
from shared.schemas.outbox import PublishedEventResponse, ServiceNowOutcome
from shared.utilities.errors import ApiError
from shared.utilities.sqlalchemy_types import UTCDateTime
from shared.utilities.time import utc_now

logger = logging.getLogger(__name__)


class DeliveryStatus(str, Enum):
    PENDING = "PENDING"                  # stored, not yet delivered
    DELIVERED = "DELIVERED"              # ServiceNow accepted it (2xx)
    DELIVERY_FAILED = "DELIVERY_FAILED"  # ServiceNow unreachable / 5xx after retries / not configured
    REJECTED = "REJECTED"                # ServiceNow refused it (4xx); fix the cause, then redeliver


class PublishedEventMixin:
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64))
    farm_id: Mapped[str] = mapped_column(String(32), index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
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


class IntegrationLogMixin:
    """One row per outbound HTTP attempt. Never stores credentials or request bodies."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    integration_name: Mapped[str] = mapped_column(String(100))
    endpoint: Mapped[str] = mapped_column(String(255))
    http_method: Mapped[str] = mapped_column(String(8))
    attempt: Mapped[int] = mapped_column(Integer)
    request_status: Mapped[str] = mapped_column(String(16))
    response_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    event_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    duration_ms: Mapped[int] = mapped_column(Integer)
    error_details: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, index=True)


def attempt_logger(db: Session, log_model: type, event_id: str | None = None) -> AttemptCallback:
    def _log(entry: AttemptLog) -> None:
        db.add(
            log_model(
                integration_name=entry.integration_name,
                endpoint=entry.endpoint,
                http_method=entry.http_method,
                attempt=entry.attempt,
                request_status=entry.request_status,
                response_status=entry.response_status,
                correlation_id=entry.correlation_id,
                event_id=event_id,
                duration_ms=entry.duration_ms,
                error_details=entry.error_details[:2000] if entry.error_details else None,
            )
        )

    return _log


def request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def to_response(event: Any, duplicate_request: bool = False) -> PublishedEventResponse:
    servicenow = None
    if event.servicenow_response_json:
        try:
            body = json.loads(event.servicenow_response_json)
        except ValueError:
            body = {}
        result = body.get("result") if isinstance(body, dict) else None
        if isinstance(result, dict):
            servicenow = ServiceNowOutcome.model_validate(
                {k: result.get(k) for k in ServiceNowOutcome.model_fields if result.get(k) is not None}
            )
    return PublishedEventResponse(
        event_id=event.event_id,
        event_type=event.event_type,
        farm_id=event.farm_id,
        correlation_id=event.correlation_id,
        scenario_id=event.scenario_id,
        occurred_at=event.occurred_at,
        delivery_status=event.delivery_status,
        delivery_attempts=event.delivery_attempts,
        duplicate_request=duplicate_request,
        servicenow_http_status=event.servicenow_status_code,
        servicenow=servicenow,
        last_error=event.last_error,
        envelope=json.loads(event.envelope_json),
        created_at=event.created_at,
        delivered_at=event.delivered_at,
    )


@dataclass
class PublishOutcome:
    event: Any
    duplicate_request: bool


HTTP_STATUS_FOR_DELIVERY = {
    DeliveryStatus.DELIVERED.value: 201,
    DeliveryStatus.REJECTED.value: 502,
    DeliveryStatus.DELIVERY_FAILED.value: 502,
    DeliveryStatus.PENDING.value: 202,
}


def http_status_for(event: Any, duplicate: bool, servicenow_configured: bool) -> int:
    """HTTP status a service returns for a publish request (see docs/api-contracts.md)."""
    if duplicate:
        return 200
    if not servicenow_configured and event.delivery_status == DeliveryStatus.DELIVERY_FAILED.value:
        return 503
    return HTTP_STATUS_FOR_DELIVERY[event.delivery_status]


class OutboxPublisher:
    def __init__(self, db: Session, client: ServiceNowClient, event_model: type, log_model: type) -> None:
        self.db = db
        self.client = client
        self.event_model = event_model
        self.log_model = log_model

    def publish(self, envelope: EventEnvelope, request_fingerprint: str) -> PublishOutcome:
        """Store then deliver ``envelope``. ``request_fingerprint`` identifies the
        caller's request content, so a retried request with the same event ID is
        recognised as a duplicate and different content is rejected (409)."""
        existing = self.db.get(self.event_model, envelope.event_id)
        if existing is not None:
            return self._duplicate(existing, request_fingerprint)

        event = self.event_model(
            event_id=envelope.event_id,
            event_type=envelope.event_type.value,
            farm_id=envelope.farm_id,
            correlation_id=envelope.correlation_id,
            scenario_id=envelope.scenario_id,
            occurred_at=envelope.occurred_at,
            envelope_json=envelope.model_dump_json(exclude_none=True),
            request_hash=request_fingerprint,
            delivery_status=DeliveryStatus.PENDING.value,
        )
        self.db.add(event)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()  # a concurrent request stored the same event ID first
            existing = self.db.get(self.event_model, envelope.event_id)
            if existing is None:  # pragma: no cover - defensive
                raise
            return self._duplicate(existing, request_fingerprint)

        logger.info("Stored event %s (%s) for %s", event.event_id, event.event_type, event.farm_id)
        self.deliver(event)
        return PublishOutcome(event=event, duplicate_request=False)

    def _duplicate(self, existing: Any, request_fingerprint: str) -> PublishOutcome:
        if existing.request_hash != request_fingerprint:
            raise ApiError(409, "EVENT_ID_CONFLICT", f"Event {existing.event_id} was already received with different content.")
        logger.info("Duplicate event %s ignored (status %s)", existing.event_id, existing.delivery_status)
        return PublishOutcome(event=existing, duplicate_request=True)

    def deliver(self, event: Any) -> Any:
        result = self.client.send_event(
            json.loads(event.envelope_json),
            correlation_id=event.correlation_id,
            on_attempt=attempt_logger(self.db, self.log_model, event_id=event.event_id),
        )
        event.delivery_attempts += result.attempts
        event.servicenow_status_code = result.status_code
        event.servicenow_response_json = json.dumps(result.body) if result.body is not None else None
        if result.success:
            event.delivery_status = DeliveryStatus.DELIVERED.value
            event.delivered_at = utc_now()
            event.last_error = None
            logger.info("Event %s delivered to ServiceNow: %s", event.event_id, result.result.get("status", "accepted"))
        elif result.status_code is not None and not result.retryable:
            event.delivery_status = DeliveryStatus.REJECTED.value
            event.last_error = result.error
        else:
            event.delivery_status = DeliveryStatus.DELIVERY_FAILED.value
            event.last_error = result.error
        self.db.commit()
        return event

    def get(self, event_id: str) -> Any:
        event = self.db.get(self.event_model, event_id)
        if event is None:
            raise ApiError(404, "EVENT_NOT_FOUND", f"Event {event_id} was not found.")
        return event

    def redeliver(self, event_id: str) -> Any:
        event = self.get(event_id)
        if event.delivery_status == DeliveryStatus.DELIVERED.value:
            return event
        return self.deliver(event)

    def list(self, farm_id: str | None, delivery_status: str | None, limit: int, scenario_id: str | None = None) -> list[Any]:
        model = self.event_model
        query = select(model).order_by(model.created_at.desc()).limit(limit)
        if farm_id:
            query = query.where(model.farm_id == farm_id)
        if delivery_status:
            query = query.where(model.delivery_status == delivery_status)
        if scenario_id:
            query = query.where(model.scenario_id == scenario_id)
        return list(self.db.scalars(query))
