"""Test fixtures.

ServiceNow is replaced by an in-process ``httpx.MockTransport`` so the
Python-side logic (validation, idempotency, retries, logging) can be tested
without a ServiceNow instance. These tests do NOT prove the ServiceNow side
works; that is verified against the real PDI with Postman.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from services.drone_service.app.config import DroneServiceSettings
from services.drone_service.app.main import create_app
from shared.integrations.servicenow import ServiceNowSettings

REPO_ROOT = Path(__file__).resolve().parents[3]
OPERATOR_KEY = "test-operator-key-0123456789"
SERVICENOW_KEY = "test-servicenow-key-0123456789"
ORCHESTRATOR_KEY = "test-orchestrator-key-0123456789"
EVENTS_PATH = "/api/x_test_agrishield/agrishield/v1/events"
AUTH_PATH = "/api/x_test_agrishield/agrishield/v1/missions/{mission_number}/authorization"


@dataclass
class FakeServiceNow:
    """Scripted responses for the mocked ServiceNow instance."""

    responses: list[Callable[[httpx.Request], httpx.Response]] = field(default_factory=list)
    requests: list[httpx.Request] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.responses:
            raise AssertionError(f"Unexpected ServiceNow call: {request.method} {request.url}")
        return self.responses.pop(0)(request)

    def queue(self, *responders: Callable[[httpx.Request], httpx.Response]) -> None:
        self.responses.extend(responders)

    def bodies(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests]


def created(incident_number: str = "CINC0001001") -> Callable[[httpx.Request], httpx.Response]:
    def _respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        return httpx.Response(
            201,
            json={
                "result": {
                    "status": "CREATED",
                    "event_id": body["event_id"],
                    "incident_number": incident_number,
                    "incident_sys_id": "a" * 32,
                    "external_event_sys_id": "b" * 32,
                    "correlation_id": body["correlation_id"],
                }
            },
        )

    return _respond


def status(code: int, result: dict | None = None) -> Callable[[httpx.Request], httpx.Response]:
    return lambda _request: httpx.Response(code, json={"result": result or {}})


def connection_error(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused")


@pytest.fixture
def fake_servicenow() -> FakeServiceNow:
    return FakeServiceNow()


@pytest.fixture
def make_client(tmp_path, fake_servicenow):
    def _make(servicenow_configured: bool = True, approval_verifier=None, min_battery: int = 40) -> TestClient:
        settings = DroneServiceSettings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path / 'drone_test.db'}",
            api_key=OPERATOR_KEY,
            servicenow_client_api_key=SERVICENOW_KEY,
            orchestrator_api_key=ORCHESTRATOR_KEY,
            seed_file=str(REPO_ROOT / "database/seed_data/drone_service.json"),
            min_mission_battery_percent=min_battery,
        )
        sn_settings = ServiceNowSettings(
            _env_file=None,
            instance_url="https://dev00000.service-now.com" if servicenow_configured else "",
            username="agrishield.drone.integration" if servicenow_configured else "",
            password="test-password" if servicenow_configured else "",
            events_path=EVENTS_PATH if servicenow_configured else "",
            mission_authorization_path=AUTH_PATH if servicenow_configured else "",
            max_attempts=3,
            retry_backoff_seconds=0,
        )
        app = create_app(
            settings=settings,
            servicenow_settings=sn_settings,
            servicenow_transport=httpx.MockTransport(fake_servicenow.handler),
            approval_verifier=approval_verifier,
            sleep=lambda _seconds: None,
        )
        return TestClient(app)

    return _make


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


OPERATOR = {"X-API-Key": OPERATOR_KEY}
SERVICENOW = {"X-API-Key": SERVICENOW_KEY}
ORCHESTRATOR = {"X-API-Key": ORCHESTRATOR_KEY}


def anomaly_event(**overrides) -> dict:
    event = {
        "event_id": "6f1c2b8e-8f0e-4b8c-9a55-0c8f3c1d2e01",
        "event_type": "CROP_ANOMALY_DETECTED",
        "occurred_at": "2026-12-01T08:30:00Z",
        "farm_id": "FARM-101",
        "correlation_id": "corr-10001",
        "data": {
            "drone_id": "DRONE-001",
            "anomaly_type": "POSSIBLE_CROP_DISEASE",
            "confidence": 0.94,
            "affected_area_acres": 4.5,
        },
    }
    event.update(overrides)
    return event
