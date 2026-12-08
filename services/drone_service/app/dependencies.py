"""Shared FastAPI dependencies for the Drone Management service."""

from __future__ import annotations

from fastapi import Request

from services.drone_service.app.config import DroneServiceSettings
from shared.authentication import require_roles
from shared.integrations.servicenow import ServiceNowClient

ROLE_OPERATOR = "operator"      # Postman, operators, the simulated drone fleet
ROLE_SERVICENOW = "servicenow"  # the ServiceNow instance calling this service

require_operator = require_roles(ROLE_OPERATOR)
require_servicenow = require_roles(ROLE_SERVICENOW)
require_any_client = require_roles(ROLE_OPERATOR, ROLE_SERVICENOW)


def get_settings(request: Request) -> DroneServiceSettings:
    return request.app.state.settings


def get_servicenow_client(request: Request) -> ServiceNowClient:
    return request.app.state.servicenow_client
