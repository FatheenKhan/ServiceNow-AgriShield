"""Common FastAPI application scaffolding for the simulated external systems.

Every simulated system gets the same: correlation IDs, uniform errors, API-key
clients (operator / servicenow / orchestrator), SQLite, an outbound ServiceNow
client, a /health endpoint and the scenario-run, event-outbox and integration-log
routes.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx
from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import text
from sqlalchemy.orm import DeclarativeBase, Session

from shared.authentication import ApiClient, ApiKeyAuthenticator, require_roles
from shared.integrations.servicenow import ServiceNowClient, ServiceNowSettings
from shared.utilities.correlation import CorrelationIdMiddleware
from shared.utilities.database import build_engine, build_session_factory, get_db
from shared.utilities.errors import register_exception_handlers
from shared.utilities.logging import configure_logging

ROLE_OPERATOR = "operator"          # Postman, operators, the simulated devices
ROLE_SERVICENOW = "servicenow"      # the ServiceNow instance
ROLE_ORCHESTRATOR = "orchestrator"  # the Scenario Orchestrator

require_operator = require_roles(ROLE_OPERATOR, ROLE_ORCHESTRATOR)
require_servicenow = require_roles(ROLE_SERVICENOW)
require_orchestrator = require_roles(ROLE_ORCHESTRATOR)
require_servicenow_or_operator = require_roles(ROLE_SERVICENOW, ROLE_OPERATOR, ROLE_ORCHESTRATOR)
require_any_client = require_roles(ROLE_OPERATOR, ROLE_SERVICENOW, ROLE_ORCHESTRATOR)


class BaseServiceSettings(BaseSettings):
    """Fields every simulated system has. Subclasses set ``env_prefix``."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = ""
    api_key: SecretStr = SecretStr("")
    servicenow_client_api_key: SecretStr = SecretStr("")
    orchestrator_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="AGRISHIELD_ORCHESTRATOR_API_KEY")
    seed_on_startup: bool = True
    seed_file: str = ""
    log_level: str = "INFO"


@dataclass
class ServiceSpec:
    name: str            # e.g. "iot-monitoring"
    title: str
    description: str
    base: type[DeclarativeBase]
    seed: Callable[[Session, str], int] | None = None
    health_details: Callable[[FastAPI], dict[str, Any]] | None = None


def create_service_app(
    spec: ServiceSpec,
    settings: BaseServiceSettings,
    servicenow_settings: ServiceNowSettings,
    servicenow_transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FastAPI:
    configure_logging(spec.name, settings.log_level)
    app = FastAPI(title=spec.title, version="1.0.0", description=spec.description)
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)

    engine = build_engine(settings.database_url)
    spec.base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    if settings.seed_on_startup and spec.seed and settings.seed_file:
        with session_factory() as session:
            spec.seed(session, settings.seed_file)

    authenticator = ApiKeyAuthenticator()
    authenticator.register(settings.api_key.get_secret_value(), ApiClient("operator", frozenset({ROLE_OPERATOR})))
    authenticator.register(
        settings.servicenow_client_api_key.get_secret_value(), ApiClient("servicenow", frozenset({ROLE_SERVICENOW}))
    )
    authenticator.register(
        settings.orchestrator_api_key.get_secret_value(), ApiClient("orchestrator", frozenset({ROLE_ORCHESTRATOR}))
    )

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.authenticator = authenticator
    app.state.servicenow_client = ServiceNowClient(servicenow_settings, transport=servicenow_transport, sleep=sleep)

    health = APIRouter(tags=["Health"])

    @health.get("/health", summary="Service health (no authentication)")
    def _health(request: Request, db: Session = Depends(get_db)) -> dict:
        db.execute(text("SELECT 1"))
        sn = request.app.state.servicenow_client.settings
        body = {
            "status": "ok",
            "service": spec.name,
            "simulated_system": True,
            "database": "ok",
            "servicenow_events_configured": sn.events_configured,
        }
        if spec.health_details:
            body.update(spec.health_details(request.app))
        return body

    app.include_router(health)
    return app


def get_servicenow_client(request: Request) -> ServiceNowClient:
    return request.app.state.servicenow_client
