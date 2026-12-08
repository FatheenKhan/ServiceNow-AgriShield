from __future__ import annotations

import pytest

from services.weather_service.app.rules import FlightLimits, assess
from services.weather_service.tests.conftest import OPERATOR, ORCHESTRATOR, SERVICENOW, activation
from shared.testing.servicenow_fake import accepted

LIMITS = FlightLimits(25, 18, 60, 40, 45)


@pytest.mark.parametrize(
    ("condition", "wind", "rain", "temp", "expected"),
    [
        ("CLEAR", 12, 20, 30, "SUITABLE"),
        ("CLEAR", 20, 20, 30, "MARGINAL"),
        ("CLEAR", 12, 45, 30, "MARGINAL"),
        ("LIGHT_RAIN", 5, 10, 30, "MARGINAL"),
        ("CLEAR", 26, 10, 30, "UNSUITABLE"),
        ("CLEAR", 10, 60, 30, "UNSUITABLE"),
        ("THUNDERSTORM", 5, 10, 30, "UNSUITABLE"),
        ("POSSIBLE_HEAVY_RAIN", 28, 75, 36, "UNSUITABLE"),
        ("CLEAR", 10, 10, 46, "UNSUITABLE"),
    ],
)
def test_flight_rules(condition, wind, rain, temp, expected):
    assert assess(LIMITS, condition, wind, rain, temp).suitability.value == expected


def test_health_and_auth(client):
    body = client.get("/health").json()
    assert body["service"] == "weather-monitoring" and body["flight_limits"]["unsuitable_wind_kmph"] == 25
    assert client.get("/api/v1/farms/FARM-101/current").status_code == 401


def test_seeded_weather_is_suitable(client):
    current = client.get("/api/v1/farms/FARM-101/current", headers=SERVICENOW).json()
    assert current["condition"] == "CLEAR" and current["simulated"] is True
    forecast = client.get("/api/v1/farms/FARM-101/forecast", headers=OPERATOR).json()
    assert len(forecast["periods"]) == 2
    suitability = client.get("/api/v1/flight-suitability/FARM-101", headers=SERVICENOW).json()
    assert suitability["flight_suitability"] == "SUITABLE"
    assert suitability["flight_permitted"] is True
    assert suitability["rule_source"] == "DETERMINISTIC_RULES"
    assert client.get("/api/v1/farms/FARM-999/current", headers=OPERATOR).status_code == 404
    assert client.get("/api/v1/flight-suitability/farm-1", headers=OPERATOR).status_code == 400


def test_no_alert_when_suitable(client):
    r = client.post("/api/v1/alerts", headers=OPERATOR, json={"farm_id": "FARM-101"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NO_ADVERSE_WEATHER"


def test_scenario_unsafe_weather_alert_and_reset(client, fake_servicenow):
    r = client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation())
    assert r.status_code == 201, r.text
    assert r.json()["applied"]["flight_suitability"] == "UNSUITABLE"

    suitability = client.get("/api/v1/flight-suitability/FARM-101", headers=SERVICENOW).json()
    assert suitability["flight_suitability"] == "UNSUITABLE" and suitability["flight_permitted"] is False
    assert any("wind 28 km/h" in reason for reason in suitability["reasons"])
    assert any(reason.startswith("Forecast +2h") for reason in suitability["reasons"])

    fake_servicenow.queue(accepted("CORRELATED"))
    r = client.post("/api/v1/alerts", headers=OPERATOR, json={"farm_id": "FARM-101", "scenario_id": "SCN-WX0000000001"})
    assert r.status_code == 201, r.text
    sent = fake_servicenow.bodies()[0]
    assert sent["event_type"] == "WEATHER_ALERT" and sent["source_system"] == "WEATHER_MONITORING"
    assert sent["correlation_id"] == "corr-scn-wx0000000001"
    assert sent["data"]["flight_suitability"] == "UNSUITABLE"
    assert sent["data"]["condition"] == "POSSIBLE_HEAVY_RAIN"

    client.post("/api/v1/scenario-runs/SCN-WX0000000001/reset", headers=ORCHESTRATOR)
    assert client.get("/api/v1/flight-suitability/FARM-101", headers=OPERATOR).json()["flight_suitability"] == "SUITABLE"
    forecast = client.get("/api/v1/farms/FARM-101/forecast", headers=OPERATOR).json()
    assert [p["condition"] for p in forecast["periods"]] == ["PARTLY_CLOUDY", "PARTLY_CLOUDY"]


def test_scenario_for_new_farm_removed_on_reset_and_other_farms_untouched(client):
    before = client.get("/api/v1/farms/FARM-102/current", headers=OPERATOR).json()
    client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation("SCN-WX0000000002", "FARM-150"))
    assert client.get("/api/v1/farms/FARM-150/current", headers=OPERATOR).status_code == 200
    client.post("/api/v1/scenario-runs/SCN-WX0000000002/reset", headers=ORCHESTRATOR)
    assert client.get("/api/v1/farms/FARM-150/current", headers=OPERATOR).status_code == 404
    assert client.get("/api/v1/farms/FARM-102/current", headers=OPERATOR).json() == before


def test_marginal_forecast_outside_window_is_ignored(client):
    state = {
        "current": {"condition": "CLEAR", "temperature_c": 30, "wind_speed_kmph": 10, "rainfall_probability_pct": 10},
        "forecast": [{"starts_in_hours": 12, "condition": "THUNDERSTORM", "temperature_c": 28, "wind_speed_kmph": 40, "rainfall_probability_pct": 90}],
    }
    r = client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation(state=state))
    assert r.json()["applied"]["flight_suitability"] == "SUITABLE"


def test_scenario_validation(client):
    bad = activation(state={"current": {"condition": "SUNNY", "temperature_c": 30, "wind_speed_kmph": 10, "rainfall_probability_pct": 10}})
    assert client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=bad).status_code == 400
    assert client.post("/api/v1/scenario-runs", headers=OPERATOR, json=activation()).status_code == 403
