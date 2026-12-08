"""End-to-end fixtures: the orchestrator talks to the four REAL simulated system apps
(in-process), and those systems talk to a mocked ServiceNow. Only ServiceNow is fake."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from services.drone_service.app.config import DroneServiceSettings
from services.drone_service.app.main import create_app as drone_app
from services.iot_service.app.config import IotServiceSettings
from services.iot_service.app.main import create_app as iot_app
from services.orchestrator.app.config import OrchestratorSettings
from services.orchestrator.app.main import create_app as orchestrator_app
from services.resource_service.app.config import ResourceServiceSettings
from services.resource_service.app.main import create_app as resource_app
from services.weather_service.app.config import WeatherServiceSettings
from services.weather_service.app.main import create_app as weather_app
from shared.testing.servicenow_fake import servicenow_settings

REPO_ROOT = Path(__file__).resolve().parents[3]
KEY = "orchestrator-e2e-key-0123456789"
HOSTS = {"drone": "drone.local", "iot": "iot.local", "weather": "weather.local", "resource": "resource.local"}


class SimulatedServiceNow:
    """Accepts events like the AgriShield Scripted REST API: the first event of a
    correlation ID creates an incident (AGRI prefix), later ones correlate to it;
    CROP_SURVEY_COMPLETED is recorded without an incident."""

    def __init__(self) -> None:
        self.received: list[dict] = []
        self.incidents: dict[str, str] = {}
        self.down = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("ServiceNow unreachable")
        body = json.loads(request.content)
        self.received.append(body)
        result = {"event_id": body["event_id"], "correlation_id": body["correlation_id"], "external_event_sys_id": "e" * 32}
        if body["event_type"] == "CROP_SURVEY_COMPLETED":
            result["status"] = "RECORDED"
            return httpx.Response(201, json={"result": result})
        corr = body["correlation_id"]
        if corr in self.incidents:
            result.update(status="CORRELATED", incident_number=self.incidents[corr])
            return httpx.Response(200, json={"result": result})
        number = f"AGRI{1001 + len(self.incidents):07d}"
        self.incidents[corr] = number
        result.update(status="CREATED", incident_number=number, incident_sys_id="a" * 32)
        return httpx.Response(201, json={"result": result})


class AppRouter(httpx.BaseTransport):
    def __init__(self, apps: dict[str, TestClient]) -> None:
        self.apps = {HOSTS[k]: v for k, v in apps.items()}

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        client = self.apps.get(request.url.host)
        if client is None:
            raise httpx.ConnectError(f"no route to {request.url.host}")
        path = request.url.raw_path.decode()
        r = client.request(request.method, path, content=request.content, headers=dict(request.headers))
        return httpx.Response(r.status_code, headers=r.headers, content=r.content)


@pytest.fixture
def servicenow() -> SimulatedServiceNow:
    return SimulatedServiceNow()


@pytest.fixture
def systems(tmp_path, servicenow) -> dict[str, TestClient]:
    seed = REPO_ROOT / "database/seed_data"
    sn = servicenow_settings()
    transport = httpx.MockTransport(servicenow.handler)
    common = dict(_env_file=None, api_key="op-key-0123456789", servicenow_client_api_key="sn-key-0123456789", orchestrator_api_key=KEY)
    no_sleep = lambda _s: None  # noqa: E731
    return {
        "drone": TestClient(drone_app(DroneServiceSettings(database_url=f"sqlite:///{tmp_path/'d.db'}", seed_file=str(seed/'drone_service.json'), **common), sn, transport, sleep=no_sleep)),
        "iot": TestClient(iot_app(IotServiceSettings(database_url=f"sqlite:///{tmp_path/'i.db'}", seed_file=str(seed/'iot_service.json'), **common), sn, transport, no_sleep)),
        "weather": TestClient(weather_app(WeatherServiceSettings(database_url=f"sqlite:///{tmp_path/'w.db'}", seed_file=str(seed/'weather_service.json'), **common), sn, transport, no_sleep)),
        "resource": TestClient(resource_app(ResourceServiceSettings(database_url=f"sqlite:///{tmp_path/'r.db'}", seed_file=str(seed/'resource_service.json'), **common), sn, transport, no_sleep)),
    }


@pytest.fixture
def make_orchestrator(tmp_path, systems):
    def _make(generator=None, with_key: bool = True, unreachable: tuple[str, ...] = ()) -> TestClient:
        apps = {k: v for k, v in systems.items() if k not in unreachable}
        settings = OrchestratorSettings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path/'orch.db'}",
            presets_dir=str(REPO_ROOT / "services/orchestrator/presets"),
            ui_dist_dir=str(tmp_path / "no-ui"),
            systems_api_key=KEY if with_key else "",
            anthropic_api_key="",
            **{f"{k}_url": f"http://{h}" for k, h in HOSTS.items()},
        )
        return TestClient(orchestrator_app(settings, AppRouter(apps), generator=generator))

    return _make


@pytest.fixture
def orchestrator(make_orchestrator) -> TestClient:
    return make_orchestrator()


def preset(client: TestClient, key: str) -> dict:
    return next(s for s in client.get("/api/scenarios").json()["scenarios"] if s["scenario_key"] == key)
