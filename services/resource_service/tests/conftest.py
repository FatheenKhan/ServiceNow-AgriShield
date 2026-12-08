from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from services.resource_service.app.config import ResourceServiceSettings
from services.resource_service.app.main import create_app
from shared.testing.servicenow_fake import FakeServiceNow, servicenow_settings

REPO_ROOT = Path(__file__).resolve().parents[3]
OPERATOR = {"X-API-Key": "res-operator-key-0123456789"}
SERVICENOW = {"X-API-Key": "res-servicenow-key-0123456789"}
ORCHESTRATOR = {"X-API-Key": "res-orchestrator-key-0123456789"}

INSECT_STATE = {
    "inventory": [
        {"resource_id": "RES-NEEM-102", "name": "Neem-based insecticide", "category": "TREATMENT_SUPPLY", "unit": "L",
         "quantity_available": 3, "reorder_level": 5, "treats": ["POSSIBLE_INSECT_INFESTATION"], "application_rate_per_acre": 2.0}
    ],
    "officers": [{"officer_id": "OFF-201", "name": "Meena K. (simulated)", "specialisation": "PLANT_PROTECTION", "available": True}],
    "treatment_check": {"anomaly_type": "POSSIBLE_INSECT_INFESTATION", "affected_area_acres": 4.5},
}


@pytest.fixture
def client(tmp_path) -> TestClient:
    settings = ResourceServiceSettings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'resource_test.db'}",
        api_key=OPERATOR["X-API-Key"],
        servicenow_client_api_key=SERVICENOW["X-API-Key"],
        orchestrator_api_key=ORCHESTRATOR["X-API-Key"],
        seed_file=str(REPO_ROOT / "database/seed_data/resource_service.json"),
    )
    return TestClient(create_app(settings, servicenow_settings(), FakeServiceNow().transport, sleep=lambda _s: None))


def activation(scenario_id="SCN-RES000000001", farm_id="FARM-102", state=None) -> dict:
    return {
        "scenario_id": scenario_id,
        "scenario_key": "INSECT_INFESTATION",
        "farm_id": farm_id,
        "correlation_id": f"corr-{scenario_id.lower()}",
        "state": state or INSECT_STATE,
    }


def treatment_request(**overrides) -> dict:
    body = {
        "farm_id": "FARM-102",
        "request_type": "TREATMENT_SUPPLY",
        "lines": [{"resource_id": "RES-NEEM-102", "quantity": 9}],
        "purpose": "Treat possible insect infestation on 4.5 acres",
        "incident_number": "AGRI0001002",
    }
    body.update(overrides)
    return body
