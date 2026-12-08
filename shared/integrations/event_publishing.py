"""Build a domain event envelope and publish it through the outbox.

Used by every simulated system that raises events. The caller supplies the event
``data`` computed by its own deterministic rules; this helper adds the common checks:

* ``occurred_at`` may not be more than 10 minutes in the future (ServiceNow applies the
  same limit);
* a repeated ``event_id`` with the same request is a duplicate (no second delivery),
  with different content a 409;
* a ``scenario_id`` must be the farm's active run and fixes the correlation ID.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from shared.integrations.outbox import OutboxPublisher, PublishOutcome, request_hash
from shared.integrations.servicenow import ServiceNowClient
from shared.scenarios.framework import resolve_scenario_correlation
from shared.schemas.events import EventEnvelope, EventType, SourceSystem
from shared.utilities.errors import ApiError
from shared.utilities.ids import new_correlation_id, new_event_id
from shared.utilities.time import utc_now

MAX_FUTURE_SKEW = timedelta(minutes=10)


@dataclass
class EventTables:
    event_model: type
    log_model: type
    run_model: type


def check_not_future(occurred_at: datetime | None) -> None:
    if occurred_at and occurred_at > utc_now() + MAX_FUTURE_SKEW:
        raise ApiError(400, "OCCURRED_AT_IN_FUTURE", "occurred_at is too far in the future.")


def existing_duplicate(db: Session, client: ServiceNowClient, tables: EventTables, event_id: str | None, request_payload: dict[str, Any]) -> PublishOutcome | None:
    """If ``event_id`` was already stored, return the duplicate outcome (or raise 409)."""
    if not event_id:
        return None
    existing = db.get(tables.event_model, event_id)
    if existing is None:
        return None
    publisher = OutboxPublisher(db, client, tables.event_model, tables.log_model)
    return publisher._duplicate(existing, request_hash(request_payload))


def publish_domain_event(
    db: Session,
    client: ServiceNowClient,
    tables: EventTables,
    *,
    source_system: SourceSystem,
    event_type: EventType,
    farm_id: str,
    data: dict[str, Any],
    request_payload: dict[str, Any],
    event_id: str | None = None,
    occurred_at: datetime | None = None,
    scenario_id: str | None = None,
    correlation_id: str | None = None,
    header_correlation_id: str | None = None,
) -> PublishOutcome:
    check_not_future(occurred_at)
    duplicate = existing_duplicate(db, client, tables, event_id, request_payload)
    if duplicate is not None:
        return duplicate
    resolved = resolve_scenario_correlation(db, tables.run_model, farm_id, scenario_id, correlation_id)
    envelope = EventEnvelope(
        event_id=event_id or new_event_id(),
        event_type=event_type,
        source_system=source_system,
        occurred_at=occurred_at or utc_now(),
        farm_id=farm_id,
        correlation_id=resolved or header_correlation_id or new_correlation_id(),
        scenario_id=scenario_id,
        data=data,
    )
    publisher = OutboxPublisher(db, client, tables.event_model, tables.log_model)
    return publisher.publish(envelope, request_hash(request_payload))
