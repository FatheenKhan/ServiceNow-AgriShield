from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from services.weather_service.app.config import WeatherServiceSettings
from services.weather_service.app.main import create_app
from shared.testing.servicenow_fake import FakeServiceNow, servicenow_settings

REPO_ROOT = Path(__file__).resolve().parents[3]
OPERATOR = {"X-API-Key": "wx-operator-key-0123456789"}
SERVICENOW = {"X-API-Key": "wx-servicenow-key-0123456789"}
ORCHESTRATOR = {"X-API-Key": "wx-orchestrator-key-0123456789"}

UNSAFE = {
    "current": {"condition": "POSSIBLE_HEAVY_RAIN", "temperature_c": 36, "wind_speed_kmph": 28, "rainfall_probability_pct": 75},
    "forecast": [{"starts_in_hours": 2, "condition": "HEAVY_RAIN", "temperature_c": 31, "wind_speed_kmph": 30, "rainfall_probability_pct": 85}],
}


@pytest.fixture
def fake_servicenow() -> FakeServiceNow:
    return FakeServiceNow()


@pytest.fixture
def make_client(tmp_path, fake_servicenow):
    def _make(configured: bool = True, **overrides) -> TestClient:
        settings = WeatherServiceSettings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path / 'weather_test.db'}",
            api_key=OPERATOR["X-API-Key"],
            servicenow_client_api_key=SERVICENOW["X-API-Key"],
            orchestrator_api_key=ORCHESTRATOR["X-API-Key"],
            seed_file=str(REPO_ROOT / "database/seed_data/weather_service.json"),
            **overrides,
        )
        return TestClient(create_app(settings, servicenow_settings(configured), fake_servicenow.transport, sleep=lambda _s: None))

    return _make


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


def activation(scenario_id="SCN-WX0000000001", farm_id="FARM-101", state=None) -> dict:
    return {
        "scenario_id": scenario_id,
        "scenario_key": "DRONE_SAFETY",
        "farm_id": farm_id,
        "correlation_id": f"corr-{scenario_id.lower()}",
        "state": state or UNSAFE,
    }
