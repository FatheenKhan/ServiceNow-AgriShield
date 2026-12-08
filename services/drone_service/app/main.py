"""Drone Management System (simulated) — FastAPI application factory.

Run from the repository root::

    uvicorn services.drone_service.app.main:create_app --factory --port 8001
"""

from __future__ import annotations

import time
from typing import Callable

import httpx
from fastapi import FastAPI

from services.drone_service.app import models  # noqa: F401  (register tables)
from services.drone_service.app.config import SERVICE_NAME, DroneServiceSettings
from services.drone_service.app.database import Base, build_engine, build_session_factory
from services.drone_service.app.dependencies import (
    ROLE_OPERATOR,
    ROLE_ORCHESTRATOR,
    ROLE_SERVICENOW,
    require_any_client,
    require_orchestrator,
)
from services.drone_service.app.models import ScenarioRun
from services.drone_service.app.routes import drones, events, health, integration_logs, missions
from services.drone_service.app.seed import seed_drones
from services.drone_service.app.services.approval_verifier import ApprovalVerifier, ServiceNowApprovalVerifier
from services.drone_service.app.services.scenario_adapter import DroneScenarioActivation, DroneScenarioAdapter
from shared.authentication import ApiClient, ApiKeyAuthenticator
from shared.integrations.servicenow import ServiceNowClient, ServiceNowSettings, load_servicenow_settings
from shared.scenarios.framework import build_scenario_router
from shared.utilities.correlation import CorrelationIdMiddleware
from shared.utilities.errors import register_exception_handlers
from shared.utilities.logging import configure_logging

DESCRIPTION = """
**Simulated** Drone Management System for the AgriShield demonstration.

All drones, telemetry and missions are simulated. No physical drone is
controlled by this service.

Authenticate with the `X-API-Key` header.
"""


def create_app(
    settings: DroneServiceSettings | None = None,
    servicenow_settings: ServiceNowSettings | None = None,
    servicenow_transport: httpx.BaseTransport | None = None,
    approval_verifier: ApprovalVerifier | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FastAPI:
    settings = settings or DroneServiceSettings()
    servicenow_settings = servicenow_settings or load_servicenow_settings("DRONE_SERVICE_")
    configure_logging(SERVICE_NAME, settings.log_level)

    app = FastAPI(
        title="AgriShield Drone Management API (simulated)",
        version="1.0.0",
        description=DESCRIPTION,
    )
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)

    engine = build_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    if settings.seed_on_startup:
        with session_factory() as session:
            seed_drones(session, settings.seed_file)

    authenticator = ApiKeyAuthenticator()
    authenticator.register(settings.api_key.get_secret_value(), ApiClient("operator", frozenset({ROLE_OPERATOR})))
    authenticator.register(
        settings.servicenow_client_api_key.get_secret_value(),
        ApiClient("servicenow", frozenset({ROLE_SERVICENOW})),
    )
    authenticator.register(
        settings.orchestrator_api_key.get_secret_value(),
        ApiClient("orchestrator", frozenset({ROLE_ORCHESTRATOR})),
    )

    servicenow_client = ServiceNowClient(servicenow_settings, transport=servicenow_transport, sleep=sleep)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.authenticator = authenticator
    app.state.servicenow_client = servicenow_client
    app.state.approval_verifier = approval_verifier or ServiceNowApprovalVerifier(servicenow_client)

    app.include_router(health.router)
    app.include_router(drones.router)
    app.include_router(events.router)
    app.include_router(missions.router)
    app.include_router(integration_logs.router)
    app.include_router(
        build_scenario_router(
            DroneScenarioAdapter(settings.min_mission_battery_percent),
            DroneScenarioActivation,
            ScenarioRun,
            require_orchestrator,
            require_any_client,
        )
    )
    return app
