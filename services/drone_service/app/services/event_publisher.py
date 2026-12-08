"""Publishes drone events to ServiceNow through the shared outbox.

Business checks before anything is stored or sent:

* the drone exists and is registered to the reported farm;
* ``occurred_at`` is not in the future;
* a ``scenario_id`` must be the farm's active scenario run in this system, and its
  correlation ID is used so every system in the run shares it.

Storage, idempotency, delivery and redelivery: see shared/integrations/outbox.py.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from services.drone_service.app.config import SOURCE_SYSTEM
from services.drone_service.app.models import IntegrationLog, PublishedEvent, ScenarioRun
from services.drone_service.app.services.drone_registry import get_drone
from shared.integrations.event_publishing import MAX_FUTURE_SKEW
from shared.integrations.outbox import OutboxPublisher, PublishOutcome, request_hash
from shared.integrations.servicenow import ServiceNowClient
from shared.scenarios.framework import resolve_scenario_correlation as shared_resolve
from shared.schemas.events import EventEnvelope
from shared.utilities.errors import ApiError
from shared.utilities.ids import new_correlation_id, new_event_id
from shared.utilities.time import utc_now



def resolve_scenario_correlation(db: Session, farm_id: str, scenario_id: str | None, correlation_id: str | None) -> str | None:
    """Validate a scenario reference; return the correlation ID to use."""
    return shared_resolve(db, ScenarioRun, farm_id, scenario_id, correlation_id)


class EventPublisher(OutboxPublisher):
    def __init__(self, db: Session, servicenow: ServiceNowClient) -> None:
        super().__init__(db, servicenow, PublishedEvent, IntegrationLog)

    def publish_request(self, request, header_correlation_id: str | None) -> PublishOutcome:
        if request.occurred_at and request.occurred_at > utc_now() + MAX_FUTURE_SKEW:
            raise ApiError(400, "OCCURRED_AT_IN_FUTURE", "occurred_at is too far in the future.")
        drone = get_drone(self.db, request.data.drone_id)
        if drone.farm_id != request.farm_id:
            raise ApiError(
                400,
                "DRONE_FARM_MISMATCH",
                f"Drone {drone.drone_id} is registered to {drone.farm_id}, not {request.farm_id}.",
            )
        fingerprint = request_hash(request.model_dump(mode="json", exclude_none=True))
        if request.event_id:
            existing = self.db.get(PublishedEvent, request.event_id)
            if existing is not None:
                return self._duplicate(existing, fingerprint)

        correlation_id = resolve_scenario_correlation(self.db, request.farm_id, request.scenario_id, request.correlation_id)
        envelope = EventEnvelope(
            event_id=request.event_id or new_event_id(),
            event_type=request.event_type,
            source_system=SOURCE_SYSTEM,
            occurred_at=request.occurred_at or utc_now(),
            farm_id=request.farm_id,
            correlation_id=correlation_id or header_correlation_id or new_correlation_id(),
            scenario_id=request.scenario_id,
            data=request.data.model_dump(mode="json", exclude_none=True),
        )
        return self.publish(envelope, fingerprint)
