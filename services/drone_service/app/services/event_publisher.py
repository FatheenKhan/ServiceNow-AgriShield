"""Publishes drone events to ServiceNow through a local outbox.

Flow for ``POST /api/v1/events``:

1. Validate the request (schema) and the business rules (the drone exists
   and is registered to the reported farm).
2. Idempotency: if the event ID was already received with the same content,
   return the stored record without sending it again; with different content,
   reject with HTTP 409.
3. Store the event in the outbox (``PENDING``) before calling ServiceNow, so
   nothing is lost if ServiceNow is unavailable.
4. Deliver to the ServiceNow Scripted REST API (timeouts + controlled retries,
   every attempt logged), then record the outcome.

Failed deliveries can be retried with ``POST /api/v1/events/{event_id}/redeliver``.
ServiceNow de-duplicates on ``event_id`` too, so redelivery never creates a
second incident.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from services.drone_service.app.config import SOURCE_SYSTEM
from services.drone_service.app.models import PublishedEvent
from services.drone_service.app.models.enums import DeliveryStatus
from services.drone_service.app.schemas.event import PublishedEventResponse, PublishEventRequest, ServiceNowOutcome
from services.drone_service.app.services.drone_registry import get_drone
from services.drone_service.app.services.integration_logging import attempt_logger
from shared.integrations.servicenow import ServiceNowClient
from shared.schemas.events import EventEnvelope
from shared.utilities.errors import ApiError
from shared.utilities.ids import new_correlation_id, new_event_id
from shared.utilities.time import utc_now

logger = logging.getLogger(__name__)

# Same limit ServiceNow applies (<scope>.events.max_future_skew_minutes).
MAX_FUTURE_SKEW = timedelta(minutes=10)


@dataclass
class PublishOutcome:
    event: PublishedEvent
    duplicate_request: bool


def _request_hash(request: PublishEventRequest) -> str:
    canonical = json.dumps(request.model_dump(mode="json", exclude_none=True), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def to_response(event: PublishedEvent, duplicate_request: bool = False) -> PublishedEventResponse:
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
        occurred_at=event.occurred_at,
        delivery_status=DeliveryStatus(event.delivery_status),
        delivery_attempts=event.delivery_attempts,
        duplicate_request=duplicate_request,
        servicenow_http_status=event.servicenow_status_code,
        servicenow=servicenow,
        last_error=event.last_error,
        envelope=json.loads(event.envelope_json),
        created_at=event.created_at,
        delivered_at=event.delivered_at,
    )


class EventPublisher:
    def __init__(self, db: Session, servicenow: ServiceNowClient) -> None:
        self.db = db
        self.servicenow = servicenow

    def publish(self, request: PublishEventRequest, header_correlation_id: str | None) -> PublishOutcome:
        if request.occurred_at and request.occurred_at > utc_now() + MAX_FUTURE_SKEW:
            raise ApiError(400, "OCCURRED_AT_IN_FUTURE", "occurred_at is too far in the future.")
        drone = get_drone(self.db, request.data.drone_id)
        if drone.farm_id != request.farm_id:
            raise ApiError(
                400,
                "DRONE_FARM_MISMATCH",
                f"Drone {drone.drone_id} is registered to {drone.farm_id}, not {request.farm_id}.",
            )

        request_hash = _request_hash(request)
        if request.event_id:
            existing = self.db.get(PublishedEvent, request.event_id)
            if existing is not None:
                return self._duplicate(existing, request_hash)

        envelope = EventEnvelope(
            event_id=request.event_id or new_event_id(),
            event_type=request.event_type,
            source_system=SOURCE_SYSTEM,
            occurred_at=request.occurred_at or utc_now(),
            farm_id=request.farm_id,
            correlation_id=request.correlation_id or header_correlation_id or new_correlation_id(),
            data=request.data.model_dump(mode="json", exclude_none=True),
        )
        event = PublishedEvent(
            event_id=envelope.event_id,
            event_type=envelope.event_type.value,
            farm_id=envelope.farm_id,
            correlation_id=envelope.correlation_id,
            occurred_at=envelope.occurred_at,
            envelope_json=envelope.model_dump_json(),
            request_hash=request_hash,
            delivery_status=DeliveryStatus.PENDING.value,
        )
        self.db.add(event)
        try:
            self.db.commit()
        except IntegrityError:
            # A concurrent request stored the same event ID first.
            self.db.rollback()
            existing = self.db.get(PublishedEvent, envelope.event_id)
            if existing is None:  # pragma: no cover - defensive
                raise
            return self._duplicate(existing, request_hash)

        logger.info("Stored event %s (%s) for %s", event.event_id, event.event_type, event.farm_id)
        self.deliver(event)
        return PublishOutcome(event=event, duplicate_request=False)

    def _duplicate(self, existing: PublishedEvent, request_hash: str) -> PublishOutcome:
        if existing.request_hash != request_hash:
            raise ApiError(
                409,
                "EVENT_ID_CONFLICT",
                f"Event {existing.event_id} was already received with different content.",
            )
        logger.info("Duplicate event %s ignored (status %s)", existing.event_id, existing.delivery_status)
        return PublishOutcome(event=existing, duplicate_request=True)

    def deliver(self, event: PublishedEvent) -> PublishedEvent:
        """Send a stored event to ServiceNow and record the outcome."""
        result = self.servicenow.send_event(
            json.loads(event.envelope_json),
            correlation_id=event.correlation_id,
            on_attempt=attempt_logger(self.db, event_id=event.event_id),
        )
        event.delivery_attempts += result.attempts
        event.servicenow_status_code = result.status_code
        event.servicenow_response_json = json.dumps(result.body) if result.body is not None else None
        if result.success:
            event.delivery_status = DeliveryStatus.DELIVERED.value
            event.delivered_at = utc_now()
            event.last_error = None
            logger.info(
                "Event %s delivered to ServiceNow: %s", event.event_id, result.result.get("status", "accepted")
            )
        elif result.status_code is not None and not result.retryable:
            event.delivery_status = DeliveryStatus.REJECTED.value
            event.last_error = result.error
        else:
            event.delivery_status = DeliveryStatus.DELIVERY_FAILED.value
            event.last_error = result.error
        self.db.commit()
        return event

    def redeliver(self, event_id: str) -> PublishedEvent:
        event = self.db.get(PublishedEvent, event_id)
        if event is None:
            raise ApiError(404, "EVENT_NOT_FOUND", f"Event {event_id} was not found.")
        if event.delivery_status == DeliveryStatus.DELIVERED.value:
            return event
        return self.deliver(event)

    def get(self, event_id: str) -> PublishedEvent:
        event = self.db.get(PublishedEvent, event_id)
        if event is None:
            raise ApiError(404, "EVENT_NOT_FOUND", f"Event {event_id} was not found.")
        return event

    def list(self, farm_id: str | None, delivery_status: DeliveryStatus | None, limit: int) -> list[PublishedEvent]:
        query = select(PublishedEvent).order_by(PublishedEvent.created_at.desc()).limit(limit)
        if farm_id:
            query = query.where(PublishedEvent.farm_id == farm_id)
        if delivery_status:
            query = query.where(PublishedEvent.delivery_status == delivery_status.value)
        return list(self.db.scalars(query))
