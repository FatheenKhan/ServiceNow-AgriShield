from services.drone_service.tests.conftest import OPERATOR, ORCHESTRATOR, anomaly_event, created


def activation(scenario_id="SCN-TEST00000001", farm_id="FARM-101", **state_overrides):
    drone = {"drone_id": "DRONE-001", "battery_level": 18, "availability": "AVAILABLE", "maintenance_status": "OPERATIONAL"}
    drone.update(state_overrides)
    return {
        "scenario_id": scenario_id,
        "scenario_key": "DRONE_SAFETY",
        "farm_id": farm_id,
        "correlation_id": f"corr-{scenario_id}",
        "started_by": "presenter",
        "state": {"drones": [drone]},
    }


def drone(client, drone_id="DRONE-001"):
    return client.get(f"/api/v1/drones/{drone_id}", headers=OPERATOR).json()


def test_only_orchestrator_can_activate(client):
    assert client.post("/api/v1/scenario-runs", json=activation(), headers=OPERATOR).status_code == 403


def test_activate_applies_state_and_reports_eligibility(client):
    response = client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "ACTIVE"
    applied = {d["drone_id"]: d for d in body["applied"]["drones"]}
    assert applied["DRONE-001"]["eligible_for_mission"] is False
    assert drone(client)["battery_level"] == 18


def test_activation_is_idempotent_and_conflicts_on_changes(client):
    assert client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR).status_code == 201
    assert client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR).status_code == 200
    changed = client.post("/api/v1/scenario-runs", json=activation(battery_level=50), headers=ORCHESTRATOR)
    assert changed.status_code == 409


def test_reset_restores_previous_state(client):
    client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR)
    reset = client.post("/api/v1/scenario-runs/SCN-TEST00000001/reset", headers=ORCHESTRATOR)
    assert reset.status_code == 200
    assert reset.json()["status"] == "RESET"
    assert drone(client)["battery_level"] == 86
    # Resetting twice is harmless; a reset run cannot be re-activated.
    assert client.post("/api/v1/scenario-runs/SCN-TEST00000001/reset", headers=ORCHESTRATOR).status_code == 200
    assert client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR).status_code == 409


def test_new_run_supersedes_previous_run_from_the_same_baseline(client):
    client.post("/api/v1/scenario-runs", json=activation("SCN-RUN-A"), headers=ORCHESTRATOR)
    second = client.post("/api/v1/scenario-runs", json=activation("SCN-RUN-B", battery_level=55), headers=ORCHESTRATOR)
    assert second.status_code == 201
    first = client.get("/api/v1/scenario-runs/SCN-RUN-A", headers=OPERATOR).json()
    assert first["status"] == "SUPERSEDED"
    client.post("/api/v1/scenario-runs/SCN-RUN-B/reset", headers=ORCHESTRATOR)
    assert drone(client)["battery_level"] == 86  # baseline, not run A's 18%


def test_scenario_drone_is_created_and_removed_on_reset(client):
    client.post("/api/v1/scenario-runs", json=activation(drone_id="DRONE-777"), headers=ORCHESTRATOR)
    assert drone(client, "DRONE-777")["battery_level"] == 18
    client.post("/api/v1/scenario-runs/SCN-TEST00000001/reset", headers=ORCHESTRATOR)
    assert client.get("/api/v1/drones/DRONE-777", headers=OPERATOR).status_code == 404


def test_runs_on_other_farms_are_untouched(client):
    client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR)
    other = activation("SCN-FARM102", farm_id="FARM-102", drone_id="DRONE-201", battery_level=91)
    assert client.post("/api/v1/scenario-runs", json=other, headers=ORCHESTRATOR).status_code == 201
    assert client.get("/api/v1/scenario-runs/SCN-TEST00000001", headers=OPERATOR).json()["status"] == "ACTIVE"
    client.post("/api/v1/scenario-runs/SCN-FARM102/reset", headers=ORCHESTRATOR)
    assert drone(client)["battery_level"] == 18


def test_drone_of_another_farm_is_rejected(client):
    bad = activation(farm_id="FARM-102")  # DRONE-001 belongs to FARM-101
    response = client.post("/api/v1/scenario-runs", json=bad, headers=ORCHESTRATOR)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DRONE_FARM_CONFLICT"


def test_scenario_event_uses_the_runs_correlation_id(client, fake_servicenow):
    client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR)
    fake_servicenow.queue(created())
    event = anomaly_event(scenario_id="SCN-TEST00000001")
    event.pop("correlation_id")
    response = client.post("/api/v1/events", json=event, headers=ORCHESTRATOR)
    assert response.status_code == 201, response.text
    envelope = fake_servicenow.bodies()[0]
    assert envelope["scenario_id"] == "SCN-TEST00000001"
    assert envelope["correlation_id"] == "corr-SCN-TEST00000001"


def test_event_for_inactive_scenario_is_409(client):
    response = client.post("/api/v1/events", json=anomaly_event(scenario_id="SCN-NOT-ACTIVE"), headers=OPERATOR)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SCENARIO_NOT_ACTIVE"


def test_event_with_conflicting_correlation_is_400(client):
    client.post("/api/v1/scenario-runs", json=activation(), headers=ORCHESTRATOR)
    response = client.post("/api/v1/events", json=anomaly_event(scenario_id="SCN-TEST00000001"), headers=OPERATOR)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CORRELATION_MISMATCH"


def test_survey_completed_event(client, fake_servicenow):
    fake_servicenow.queue(lambda r: __import__("httpx").Response(200, json={"result": {"status": "RECORDED"}}))
    event = {
        "event_type": "CROP_SURVEY_COMPLETED",
        "farm_id": "FARM-101",
        "data": {"drone_id": "DRONE-001", "surveyed_area_acres": 50, "vegetation_index": 0.74},
    }
    response = client.post("/api/v1/events", json=event, headers=OPERATOR)
    assert response.status_code == 201
    assert fake_servicenow.bodies()[0]["data"]["result"] == "NO_ANOMALY_DETECTED"
    assert "scenario_id" not in fake_servicenow.bodies()[0]
