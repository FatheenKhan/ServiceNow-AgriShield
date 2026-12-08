"""Weather Monitoring System (simulated) — FastAPI application factory.

Run from the repository root::

    uvicorn services.weather_service.app.main:create_app --factory --port 8003
"""

from __future__ import annotations

import time
from typing import Callable

import httpx
from fastapi import FastAPI

from services.weather_service.app.config import SERVICE_NAME, WeatherServiceSettings
from services.weather_service.app.models import Base, IntegrationLog, PublishedEvent, ScenarioRun
from services.weather_service.app.routes import router
from services.weather_service.app.rules import FlightLimits
from services.weather_service.app.scenario import WeatherScenarioAdapter
from services.weather_service.app.schemas import WeatherScenarioActivation
from services.weather_service.app.seed import seed_weather
from shared.integrations.outbox_routes import build_outbox_routers
from shared.integrations.servicenow import ServiceNowSettings, load_servicenow_settings
from shared.scenarios.framework import build_scenario_router
from shared.service_app import ServiceSpec, create_service_app, require_any_client, require_operator, require_orchestrator

DESCRIPTION = """
**Simulated** Weather Monitoring System for the AgriShield demonstration.

All weather data is simulated. Drone-flight suitability is decided by deterministic,
configurable rules; AI recommendations never override an unsuitable result.

Authenticate with the `X-API-Key` header.
"""


def create_app(
    settings: WeatherServiceSettings | None = None,
    servicenow_settings: ServiceNowSettings | None = None,
    servicenow_transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FastAPI:
    settings = settings or WeatherServiceSettings()
    limits = FlightLimits.from_settings(settings)
    spec = ServiceSpec(
        name=SERVICE_NAME,
        title="AgriShield Weather Monitoring API (simulated)",
        description=DESCRIPTION,
        base=Base,
        seed=seed_weather,
        health_details=lambda _app: {"flight_limits": limits.as_dict(), "flight_window_hours": settings.flight_window_hours},
    )
    app = create_service_app(spec, settings, servicenow_settings or load_servicenow_settings("WEATHER_SERVICE_"), servicenow_transport, sleep)
    app.state.flight_limits = limits
    app.include_router(router)
    for r in build_outbox_routers(PublishedEvent, IntegrationLog, require_operator, require_any_client):
        app.include_router(r)
    app.include_router(
        build_scenario_router(
            WeatherScenarioAdapter(limits, settings.flight_window_hours),
            WeatherScenarioActivation,
            ScenarioRun,
            require_orchestrator,
            require_any_client,
        )
    )
    return app
