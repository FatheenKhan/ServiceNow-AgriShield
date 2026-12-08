from __future__ import annotations

from services.iot_service.tests.conftest import ORCHESTRATOR, OPERATOR, SERVICENOW, activation
from shared.testing.servicenow_fake import accepted, connection_error, status


def test_health_is_public_and_reports_thresholds(client):
    body = client.get("/health").json()
    assert body["service"] == "iot-monitoring"
    assert body["simulated_system"] is True
    assert body["thresholds"]["SOIL_MOISTURE"] == "BELOW 25%"


def test_auth_required_and_roles(client):
    assert client.get("/api/v1/sensors").status_code == 401
    assert client.get("/api/v1/sensors", headers={"X-API-Key": "wrong"}).status_code == 401
    # ServiceNow can read but not post device readings.
    assert client.get("/api/v1/sensors", headers=SERVICENOW).status_code == 200
    r = client.post("/api/v1/readings", headers=SERVICENOW, json={"sensor_id": "SENSOR-205", "readings": [{"reading_type": "TEMPERATURE", "value": 30}]})
    assert r.status_code == 403


def test_sensors_and_seeded_latest_readings_are_normal(client):
    sensors = client.get("/api/v1/sensors", headers=OPERATOR, params={"farm_id": "FARM-101"}).json()
    assert {s["sensor_id"] for s in sensors["sensors"]} == {"SENSOR-205", "SENSOR-206"}
    latest = client.get("/api/v1/farms/FARM-101/readings/latest", headers=SERVICENOW).json()
    assert latest["status"] == "NORMAL"
    assert latest["breaches"] == []
    assert all(r["simulated"] for r in latest["readings"])
    assert client.get("/api/v1/sensors/SENSOR-999", headers=OPERATOR).status_code == 404
    assert client.get("/api/v1/farms/BAD/readings/latest", headers=OPERATOR).status_code == 400


def test_readings_flag_threshold_breaches(client):
    r = client.post(
        "/api/v1/readings",
        headers=OPERATOR,
        json={"sensor_id": "SENSOR-205", "readings": [{"reading_type": "SOIL_MOISTURE", "value": 18}, {"reading_type": "TEMPERATURE", "value": 39.5}]},
    )
    assert r.status_code == 201
    breached = {b["reading_type"]: b for b in r.json()["breaches"]}
    assert set(breached) == {"SOIL_MOISTURE", "TEMPERATURE"}
    assert breached["SOIL_MOISTURE"]["comparison"] == "BELOW" and breached["SOIL_MOISTURE"]["threshold"] == 25
    latest = client.get("/api/v1/farms/FARM-101/readings/latest", headers=OPERATOR).json()
    assert latest["status"] == "THRESHOLD_BREACHED"


def test_reading_validation(client):
    bad_range = {"sensor_id": "SENSOR-205", "readings": [{"reading_type": "HUMIDITY", "value": 140}]}
    assert client.post("/api/v1/readings", headers=OPERATOR, json=bad_range).status_code == 400
    unsupported = {"sensor_id": "SENSOR-206", "readings": [{"reading_type": "WATER_LEVEL", "value": 40}]}
    r = client.post("/api/v1/readings", headers=OPERATOR, json=unsupported)
    assert r.status_code == 400 and r.json()["error"]["code"] == "READING_TYPE_NOT_SUPPORTED"
    dup = {"sensor_id": "SENSOR-205", "readings": [{"reading_type": "HUMIDITY", "value": 40}, {"reading_type": "HUMIDITY", "value": 41}]}
    assert client.post("/api/v1/readings", headers=OPERATOR, json=dup).status_code == 400


def test_thresholds_are_configurable(make_client):
    client = make_client(soil_moisture_min_pct=40)
    latest = client.get("/api/v1/farms/FARM-101/readings/latest", headers=OPERATOR).json()
    assert {b["sensor_id"] for b in latest["breaches"]} == {"SENSOR-205", "SENSOR-206"}


def test_alert_requires_a_breach(client):
    r = client.post("/api/v1/alerts", headers=OPERATOR, json={"farm_id": "FARM-101", "reading_type": "SOIL_MOISTURE"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "NO_THRESHOLD_BREACH"
    r = client.post("/api/v1/alerts", headers=OPERATOR, json={"farm_id": "FARM-101"})
    assert r.status_code == 400


def test_scenario_activation_alert_and_reset(client, fake_servicenow):
    r = client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation())
    assert r.status_code == 201, r.text
    applied = r.json()["applied"]
    assert applied["status"] == "THRESHOLD_BREACHED"
    assert {b["reading_type"] for b in applied["breaches"]} == {"SOIL_MOISTURE"}
    assert r.json()["simulated"] is True

    fake_servicenow.queue(accepted("CORRELATED", incident_number="AGRI0001002"))
    alert = {"farm_id": "FARM-101", "reading_type": "SOIL_MOISTURE", "scenario_id": "SCN-IOT000000001", "event_id": "evt-iot-1"}
    r = client.post("/api/v1/alerts", headers=OPERATOR, json=alert)
    assert r.status_code == 201, r.text
    sent = fake_servicenow.bodies()[0]
    assert sent["event_type"] == "SENSOR_THRESHOLD_BREACHED"
    assert sent["source_system"] == "IOT_MONITORING"
    assert sent["scenario_id"] == "SCN-IOT000000001"
    assert sent["correlation_id"] == "corr-scn-iot000000001"
    assert sent["data"] == {
        "sensor_id": "SENSOR-205", "reading_type": "SOIL_MOISTURE", "value": 18.0, "unit": "%",
        "threshold": 25.0, "comparison": "BELOW", "recorded_at": sent["data"]["recorded_at"],
    }
    assert r.json()["servicenow"]["incident_number"] == "AGRI0001002"

    # Same request again is a duplicate: no second delivery.
    r = client.post("/api/v1/alerts", headers=OPERATOR, json=alert)
    assert r.status_code == 200 and r.json()["duplicate_request"] is True
    assert len(fake_servicenow.requests) == 1

    r = client.post("/api/v1/scenario-runs/SCN-IOT000000001/reset", headers=ORCHESTRATOR)
    assert r.json()["status"] == "RESET"
    latest = client.get("/api/v1/farms/FARM-101/readings/latest", headers=OPERATOR).json()
    assert latest["status"] == "NORMAL"
    soil = [x for x in latest["readings"] if x["sensor_id"] == "SENSOR-205" and x["reading_type"] == "SOIL_MOISTURE"][0]
    assert soil["value"] == 38

    # Events of a reset run are rejected.
    alert["event_id"] = "evt-iot-2"
    r = client.post("/api/v1/alerts", headers=OPERATOR, json=alert)
    assert r.status_code in (404, 409)


def test_scenario_creates_sensor_and_removes_it_on_reset_without_touching_other_farms(client):
    body = activation(scenario_id="SCN-IOT000000002", farm_id="FARM-103")
    body["state"]["sensors"][0]["sensor_id"] = "SENSOR-401"
    assert client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=body).status_code == 201
    assert client.get("/api/v1/sensors/SENSOR-401", headers=OPERATOR).json()["farm_id"] == "FARM-103"
    before = client.get("/api/v1/farms/FARM-101/readings/latest", headers=OPERATOR).json()
    client.post("/api/v1/scenario-runs/SCN-IOT000000002/reset", headers=ORCHESTRATOR)
    assert client.get("/api/v1/sensors/SENSOR-401", headers=OPERATOR).status_code == 404
    assert client.get("/api/v1/farms/FARM-101/readings/latest", headers=OPERATOR).json() == before


def test_scenario_sensor_of_another_farm_conflicts(client):
    r = client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation(farm_id="FARM-102"))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "SENSOR_FARM_CONFLICT"
    # Nothing was left behind by the failed activation.
    assert client.get("/api/v1/scenario-runs", headers=ORCHESTRATOR).json() == []


def test_new_run_supersedes_previous_from_baseline(client):
    client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation())
    second = activation(scenario_id="SCN-IOT000000003", readings={"TEMPERATURE": 33})
    r = client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=second)
    assert r.status_code == 201
    # First run's low soil moisture was restored before the second run applied.
    assert r.json()["applied"]["status"] == "NORMAL"
    runs = {x["scenario_id"]: x["status"] for x in client.get("/api/v1/scenario-runs", headers=ORCHESTRATOR).json()}
    assert runs == {"SCN-IOT000000001": "SUPERSEDED", "SCN-IOT000000003": "ACTIVE"}


def test_alert_outage_then_redeliver(client, fake_servicenow):
    client.post("/api/v1/readings", headers=OPERATOR, json={"sensor_id": "SENSOR-301", "readings": [{"reading_type": "WATER_LEVEL", "value": 12}]})
    fake_servicenow.queue(connection_error, connection_error, connection_error)
    r = client.post("/api/v1/alerts", headers=OPERATOR, json={"farm_id": "FARM-102", "reading_type": "WATER_LEVEL", "event_id": "evt-iot-9"})
    assert r.status_code == 502
    assert r.json()["delivery_status"] == "DELIVERY_FAILED"
    logs = client.get("/api/v1/integration-logs", headers=OPERATOR, params={"event_id": "evt-iot-9"}).json()
    assert logs["count"] == 3
    fake_servicenow.queue(accepted())
    r = client.post("/api/v1/events/evt-iot-9/redeliver", headers=OPERATOR)
    assert r.status_code == 200 and r.json()["delivery_status"] == "DELIVERED"


def test_alert_when_servicenow_not_configured(make_client):
    client = make_client(configured=False)
    client.post("/api/v1/readings", headers=OPERATOR, json={"sensor_id": "SENSOR-301", "readings": [{"reading_type": "WATER_LEVEL", "value": 12}]})
    r = client.post("/api/v1/alerts", headers=OPERATOR, json={"farm_id": "FARM-102", "reading_type": "WATER_LEVEL"})
    assert r.status_code == 503
    assert r.json()["delivery_status"] == "DELIVERY_FAILED"


def test_servicenow_rejection_is_not_retried(client, fake_servicenow):
    client.post("/api/v1/readings", headers=OPERATOR, json={"sensor_id": "SENSOR-301", "readings": [{"reading_type": "WATER_LEVEL", "value": 12}]})
    fake_servicenow.queue(status(400, {"error_code": "UNKNOWN_FARM"}))
    r = client.post("/api/v1/alerts", headers=OPERATOR, json={"farm_id": "FARM-102", "reading_type": "WATER_LEVEL"})
    assert r.status_code == 502 and r.json()["delivery_status"] == "REJECTED"
    assert len(fake_servicenow.requests) == 1
