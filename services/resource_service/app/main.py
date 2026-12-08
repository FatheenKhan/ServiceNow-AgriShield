"""Agricultural Resource Management System (simulated) — FastAPI application factory.

Run from the repository root::

    uvicorn services.resource_service.app.main:create_app --factory --port 8004
"""

from __future__ import annotations

import time
from typing import Callable

import httpx
from fastapi import FastAPI

from services.resource_service.app.config import SERVICE_NAME, ResourceServiceSettings
from services.resource_service.app.models import Base, ScenarioRun
from services.resource_service.app.routes import router
from services.resource_service.app.scenario import ResourceScenarioAdapter
from services.resource_service.app.schemas import ResourceScenarioActivation
from services.resource_service.app.seed import seed_resources
from shared.integrations.servicenow import ServiceNowSettings, load_servicenow_settings
from shared.scenarios.framework import build_scenario_router
from shared.service_app import ServiceSpec, create_service_app, require_any_client, require_orchestrator

DESCRIPTION = """
**Simulated** Agricultural Resource Management System for the AgriShield demonstration.

All inventory, officers and requests are simulated. Treatment application rates are
demonstration values, not agronomic advice. Resource requests are approved only by
ServiceNow (human approval), never by this service or by AI.

Authenticate with the `X-API-Key` header.
"""


def create_app(
    settings: ResourceServiceSettings | None = None,
    servicenow_settings: ServiceNowSettings | None = None,
    servicenow_transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FastAPI:
    settings = settings or ResourceServiceSettings()
    spec = ServiceSpec(
        name=SERVICE_NAME,
        title="AgriShield Resource Management API (simulated)",
        description=DESCRIPTION,
        base=Base,
        seed=seed_resources,
    )
    app = create_service_app(spec, settings, servicenow_settings or load_servicenow_settings("RESOURCE_SERVICE_"), servicenow_transport, sleep)
    app.include_router(router)
    app.include_router(
        build_scenario_router(ResourceScenarioAdapter(), ResourceScenarioActivation, ScenarioRun, require_orchestrator, require_any_client)
    )
    return app
