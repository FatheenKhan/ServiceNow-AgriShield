from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from services.iot_service.app.config import IotServiceSettings
from services.iot_service.app.main import create_app
from shared.testing.servicenow_fake import FakeServiceNow, servicenow_settings

REPO_ROOT = Path(__file__).resolve().parents[3]
OPERATOR = {"X-API-Key": "iot-operator-key-0123456789"}
SERVICENOW = {"X-API-Key": "iot-servicenow-key-0123456789"}
ORCHESTRATOR = {"X-API-Key": "iot-orchestrator-key-0123456789"}


@pytest.fixture
def fake_servicenow() -> FakeServiceNow:
    return FakeServiceNow()


@pytest.fixture
def make_client(tmp_path, fake_servicenow):
    def _make(configured: bool = True, **overrides) -> TestClient:
        settings = IotServiceSettings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path / 'iot_test.db'}",
            api_key=OPERATOR["X-API-Key"],
            servicenow_client_api_key=SERVICENOW["X-API-Key"],
            orchestrator_api_key=ORCHESTRATOR["X-API-Key"],
            seed_file=str(REPO_ROOT / "database/seed_data/iot_service.json"),
            **overrides,
        )
        app = create_app(settings, servicenow_settings(configured), fake_servicenow.transport, sleep=lambda _s: None)
        return TestClient(app)

    return _make


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


def activation(scenario_id="SCN-IOT000000001", farm_id="FARM-101", readings=None, **extra) -> dict:
    body = {
        "scenario_id": scenario_id,
        "scenario_key": "DRONE_SAFETY",
        "farm_id": farm_id,
        "correlation_id": f"corr-{scenario_id.lower()}",
        "state": {
            "sensors": [
                {"sensor_id": "SENSOR-205", "readings": readings or {"SOIL_MOISTURE": 18, "TEMPERATURE": 36, "HUMIDITY": 55, "WATER_LEVEL": 40}}
            ]
        },
    }
    body.update(extra)
    return body
