"""IoT Monitoring System (simulated) — FastAPI application factory.

Run from the repository root::

    uvicorn services.iot_service.app.main:create_app --factory --port 8002
"""

from __future__ import annotations

import time
from typing import Callable

import httpx
from fastapi import FastAPI

from services.iot_service.app.config import SERVICE_NAME, IotServiceSettings
from services.iot_service.app.models import Base, IntegrationLog, PublishedEvent, ScenarioRun
from services.iot_service.app.routes import router
from services.iot_service.app.rules import thresholds_from
from services.iot_service.app.scenario import IotScenarioAdapter
from services.iot_service.app.schemas import IotScenarioActivation
from services.iot_service.app.seed import seed_sensors
from shared.integrations.outbox_routes import build_outbox_routers
from shared.integrations.servicenow import ServiceNowSettings, load_servicenow_settings
from shared.scenarios.framework import build_scenario_router
from shared.service_app import ServiceSpec, create_service_app, require_any_client, require_operator, require_orchestrator

DESCRIPTION = """
**Simulated** IoT Monitoring System for the AgriShield demonstration.

All sensors and readings are simulated. Thresholds are configurable demonstration
values, not agronomic recommendations.

Authenticate with the `X-API-Key` header.
"""


def create_app(
    settings: IotServiceSettings | None = None,
    servicenow_settings: ServiceNowSettings | None = None,
    servicenow_transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FastAPI:
    settings = settings or IotServiceSettings()
    thresholds = thresholds_from(settings)
    spec = ServiceSpec(
        name=SERVICE_NAME,
        title="AgriShield IoT Monitoring API (simulated)",
        description=DESCRIPTION,
        base=Base,
        seed=seed_sensors,
        health_details=lambda _app: {"thresholds": {k.value: f"{t.comparison} {t.value:g}{t.unit}" for k, t in thresholds.items()}},
    )
    app = create_service_app(
        spec,
        settings,
        servicenow_settings or load_servicenow_settings("IOT_SERVICE_"),
        servicenow_transport,
        sleep,
    )
    app.state.thresholds = thresholds
    app.include_router(router)
    for r in build_outbox_routers(PublishedEvent, IntegrationLog, require_operator, require_any_client):
        app.include_router(r)
    app.include_router(
        build_scenario_router(IotScenarioAdapter(thresholds), IotScenarioActivation, ScenarioRun, require_orchestrator, require_any_client)
    )
    return app
