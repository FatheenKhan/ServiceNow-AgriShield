"""All three demonstration scenarios end to end (ServiceNow simulated in-process)."""

from __future__ import annotations

from services.orchestrator.tests.conftest import preset

OP = {"X-API-Key": "op-key-0123456789"}


def run(client, key, started_by="presenter"):
    r = client.post("/api/runs", json={"config": preset(client, key), "started_by": started_by})
    assert r.status_code == 202, r.text
    # TestClient runs background tasks before returning; fetch the finished run.
    return client.get(f"/api/runs/{r.json()['scenario_id']}").json()


def test_health_systems_and_presets(orchestrator):
    assert orchestrator.get("/api/health").json()["presets"] == 3
    systems = orchestrator.get("/api/systems").json()["systems"]
    assert [s["reachable"] for s in systems] == [True] * 4
    assert all(s["servicenow_events_configured"] for s in systems)
    gen = orchestrator.get("/api/generator").json()
    assert gen["configured"] is False and "ANTHROPIC_API_KEY" in gen["message"]
    r = orchestrator.post("/api/scenarios/generate", json={"description": "A farm with locust damage after a dry spell"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "CLAUDE_NOT_CONFIGURED"


def test_preview_shows_four_payloads_with_shared_ids(orchestrator):
    body = orchestrator.post("/api/scenarios/preview", json={"config": preset(orchestrator, "INSECT_INFESTATION")}).json()
    assert body["valid"] is True
    payloads = body["payloads"]
    assert set(payloads) == {"drone", "iot", "weather", "resource"}
    assert {p["farm_id"] for p in payloads.values()} == {"FARM-102"}
    assert len({p["scenario_id"] for p in payloads.values()}) == 1
    assert len({p["correlation_id"] for p in payloads.values()}) == 1
    assert payloads["resource"]["state"]["treatment_check"] == {"anomaly_type": "POSSIBLE_INSECT_INFESTATION", "affected_area_acres": 4.5}
    assert body["events"][0]["payload"]["event_type"] == "CROP_ANOMALY_DETECTED"


def test_preview_reports_cross_system_errors(orchestrator):
    config = preset(orchestrator, "INSECT_INFESTATION")
    config["observation"]["affected_area_acres"] = 20  # farm is 15 acres
    body = orchestrator.post("/api/scenarios/preview", json={"config": config}).json()
    assert body["valid"] is False
    assert "exceeds farm area" in body["errors"][0]["message"]
    r = orchestrator.post("/api/runs", json={"config": config})
    assert r.status_code == 400


def test_scenario_1_normal_conditions(orchestrator, servicenow):
    result = run(orchestrator, "NORMAL_CONDITIONS")
    assert result["status"] == "ACTIVE", result["steps"]
    derived = result["results"]["derived"]
    assert derived["iot"]["status"] == "NORMAL"
    assert derived["weather"]["flight_suitability"] == "SUITABLE"
    assert [e["event_type"] for e in servicenow.received] == ["CROP_SURVEY_COMPLETED"]
    assert result["results"]["servicenow"]["incident_numbers"] == []
    assert {s["status"] for s in result["steps"] if s["phase"] == "ACTIVATE"} == {"OK"}


def test_scenario_2_insect_infestation(orchestrator, servicenow, systems):
    result = run(orchestrator, "INSECT_INFESTATION")
    assert result["status"] == "ACTIVE", result["steps"]
    derived = result["results"]["derived"]
    assert derived["resource"]["stock_status"] == "INSUFFICIENT"
    assert (derived["resource"]["required_quantity"], derived["resource"]["available_quantity"], derived["resource"]["shortfall"]) == (9.0, 3.0, 6.0)
    assert derived["weather"]["flight_suitability"] == "SUITABLE"
    assert derived["drone"]["eligible_drones"] == 1
    assert [e["event_type"] for e in servicenow.received] == ["CROP_ANOMALY_DETECTED"]
    sent = servicenow.received[0]
    assert sent["farm_id"] == "FARM-102" and sent["scenario_id"] == result["scenario_id"]
    assert sent["correlation_id"] == result["correlation_id"]
    assert result["results"]["servicenow"]["incident_numbers"] == ["AGRI0001001"]
    # The systems really changed:
    assert systems["resource"].get("/api/v1/inventory/RES-NEEM-102", headers=OP).json()["quantity_available"] == 3


def test_scenario_3_drone_safety_all_events_share_one_incident(orchestrator, servicenow):
    result = run(orchestrator, "DRONE_SAFETY")
    assert result["status"] == "ACTIVE", result["steps"]
    derived = result["results"]["derived"]
    assert derived["weather"]["flight_suitability"] == "UNSUITABLE"
    assert [b["reading_type"] for b in derived["iot"]["breaches"]] == ["SOIL_MOISTURE"]
    assert derived["resource"]["stock_status"] == "INSUFFICIENT"
    assert [e["event_type"] for e in servicenow.received] == ["CROP_ANOMALY_DETECTED", "SENSOR_THRESHOLD_BREACHED", "WEATHER_ALERT"]
    assert {e["correlation_id"] for e in servicenow.received} == {result["correlation_id"]}
    assert {e["source_system"] for e in servicenow.received} == {"DRONE_MANAGEMENT", "IOT_MONITORING", "WEATHER_MONITORING"}
    assert result["results"]["servicenow"]["incident_numbers"] == ["AGRI0001001"]


def test_reset_restores_all_four_systems(orchestrator, systems):
    baseline = orchestrator.get("/api/farms/FARM-101/state").json()
    result = run(orchestrator, "DRONE_SAFETY")
    during = orchestrator.get("/api/farms/FARM-101/state").json()
    assert during["weather"]["data"]["flight_suitability"] == "UNSUITABLE"
    r = orchestrator.post(f"/api/runs/{result['scenario_id']}/reset")
    assert r.status_code == 202
    after = orchestrator.get(f"/api/runs/{result['scenario_id']}").json()
    assert after["status"] == "RESET"
    state = orchestrator.get("/api/farms/FARM-101/state").json()
    assert state["weather"]["data"]["flight_suitability"] == "SUITABLE"
    assert state["iot"]["data"]["status"] == baseline["iot"]["data"]["status"] == "NORMAL"
    assert [i["quantity_available"] for i in state["resource_inventory"]["data"]["items"]] == \
           [i["quantity_available"] for i in baseline["resource_inventory"]["data"]["items"]]
    assert orchestrator.post(f"/api/runs/{result['scenario_id']}/reset").status_code == 409


def test_new_run_on_same_farm_supersedes_previous(orchestrator, servicenow):
    first = run(orchestrator, "DRONE_SAFETY")
    second = run(orchestrator, "NORMAL_CONDITIONS")
    assert orchestrator.get(f"/api/runs/{first['scenario_id']}").json()["status"] == "SUPERSEDED"
    assert second["status"] == "ACTIVE"
    # Second run started from the baseline, not from the first run's state.
    assert second["results"]["derived"]["iot"]["status"] == "NORMAL"
    assert second["results"]["derived"]["weather"]["flight_suitability"] == "SUITABLE"
    # Runs on different farms are independent.
    third = run(orchestrator, "INSECT_INFESTATION")
    assert orchestrator.get(f"/api/runs/{second['scenario_id']}").json()["status"] == "ACTIVE"
    assert third["status"] == "ACTIVE"
    assert len(servicenow.incidents) == 2  # one per run that raised an anomaly


def test_activation_failure_rolls_back(make_orchestrator, systems):
    client = make_orchestrator(unreachable=("weather",))
    result = run(client, "DRONE_SAFETY")
    assert result["status"] == "FAILED"
    assert result["results"]["failure"]["system"] == "weather"
    phases = [(s["phase"], s.get("system"), s["status"]) for s in result["steps"]]
    assert ("ROLLBACK", "drone", "OK") in phases and ("ROLLBACK", "iot", "OK") in phases
    # Drone and IoT are back to baseline.
    runs = systems["iot"].get("/api/v1/scenario-runs", headers=OP).json()
    assert [r["status"] for r in runs] == ["RESET"]


def test_servicenow_down_is_reported_not_hidden(orchestrator, servicenow):
    servicenow.down = True
    result = run(orchestrator, "INSECT_INFESTATION")
    assert result["status"] == "ACTIVE_WITH_ERRORS"
    event = result["results"]["events"][0]
    assert event["delivery_status"] == "DELIVERY_FAILED" and event["incident_number"] is None
    step = next(s for s in result["steps"] if s["phase"] == "EVENTS")
    assert step["status"] == "WARNING" and "not delivered" in step["message"]


def test_missing_orchestrator_key_fails_activation(make_orchestrator):
    result = run(make_orchestrator(with_key=False), "NORMAL_CONDITIONS")
    assert result["status"] == "FAILED"
    assert result["steps"][0]["http_status"] == 401


def test_runs_list_filters_by_user(orchestrator):
    run(orchestrator, "NORMAL_CONDITIONS", started_by="alice")
    run(orchestrator, "INSECT_INFESTATION", started_by="bob")
    assert [r["started_by"] for r in orchestrator.get("/api/runs", params={"started_by": "bob"}).json()["runs"]] == ["bob"]


def test_claude_generator_draft_is_validated(make_orchestrator):
    class FakeGenerator:
        def generate(self, description):
            from services.orchestrator.app.generator import GenerationResult
            return GenerationResult(config={"scenario_key": "X"}, valid=False, errors=[{"field": "title", "message": "Field required"}], model="test", attempts=2)

    client = make_orchestrator(generator=FakeGenerator())
    body = client.post("/api/scenarios/generate", json={"description": "Locust swarm approaching from the west"}).json()
    assert body["valid"] is False and body["errors"][0]["field"] == "title"
