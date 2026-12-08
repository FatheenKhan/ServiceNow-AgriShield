from services.drone_service.tests.conftest import OPERATOR, SERVICENOW


def test_health_needs_no_key(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["simulated_system"] is True
    assert response.headers["X-Correlation-ID"]


def test_missing_api_key_is_401(client):
    response = client.get("/api/v1/drones")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


def test_invalid_api_key_is_401(client):
    response = client.get("/api/v1/drones", headers={"X-API-Key": "not-a-valid-key-123456"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_API_KEY"


def test_wrong_role_is_403(client):
    response = client.post("/api/v1/events", json={}, headers=SERVICENOW)
    assert response.status_code == 403


def test_seeded_drones_are_listed(client):
    body = client.get("/api/v1/drones", headers=OPERATOR).json()
    assert body["simulated_data"] is True
    assert [d["drone_id"] for d in body["drones"]] == ["DRONE-001", "DRONE-002", "DRONE-003", "DRONE-201"]


def test_available_applies_battery_availability_and_maintenance(client):
    body = client.get("/api/v1/drones/available", params={"farm_id": "FARM-101"}, headers=OPERATOR).json()
    # DRONE-002 is charging at 22%, DRONE-003 is due for maintenance.
    assert [d["drone_id"] for d in body["drones"]] == ["DRONE-001"]


def test_get_unknown_drone_is_404(client):
    response = client.get("/api/v1/drones/DRONE-999", headers=OPERATOR)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DRONE_NOT_FOUND"


def test_get_drone_reports_eligibility(client):
    body = client.get("/api/v1/drones/DRONE-002", headers=SERVICENOW).json()
    assert body["eligible_for_mission"] is False
    assert any("Battery level 22%" in issue for issue in body["eligibility_issues"])


def test_register_drone_and_reject_duplicate(client):
    payload = {"drone_id": "DRONE-004", "farm_id": "FARM-101", "model": "Simulated Q-1", "battery_level": 70}
    first = client.post("/api/v1/drones", json=payload, headers=OPERATOR)
    assert first.status_code == 201
    assert first.json()["eligible_for_mission"] is True
    second = client.post("/api/v1/drones", json=payload, headers=OPERATOR)
    assert second.status_code == 409


def test_register_invalid_drone_is_400(client):
    payload = {"drone_id": "drone1", "farm_id": "FARM-101", "model": "x", "battery_level": 170}
    response = client.post("/api/v1/drones", json=payload, headers=OPERATOR)
    assert response.status_code == 400
    fields = {d["field"] for d in response.json()["error"]["details"]}
    assert {"drone_id", "battery_level"} <= fields


def test_telemetry_update(client):
    response = client.patch("/api/v1/drones/DRONE-002", json={"battery_level": 90, "availability": "AVAILABLE"}, headers=OPERATOR)
    assert response.status_code == 200
    assert response.json()["eligible_for_mission"] is True
