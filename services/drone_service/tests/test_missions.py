import httpx
import pytest

from services.drone_service.tests.conftest import AUTH_PATH, OPERATOR, SERVICENOW, status

MISSION = {
    "servicenow_mission_number": "DMSN0001001",
    "incident_number": "CINC0001001",
    "farm_id": "FARM-101",
    "drone_id": "DRONE-001",
    "mission_type": "CROP_INSPECTION",
    "target_area_acres": 4.5,
}

APPROVED = {
    "mission_number": "DMSN0001001",
    "farm_id": "FARM-101",
    "drone_id": "DRONE-001",
    "approval_status": "APPROVED",
    "weather_check": "PASSED",
    "approved_by": "farm.supervisor",
    "approved_at": "2026-12-08T09:05:00Z",
}


def test_only_servicenow_can_create_missions(client):
    response = client.post("/api/v1/missions", json=MISSION, headers=OPERATOR)
    assert response.status_code == 403


def test_approval_flag_in_body_is_rejected(client):
    response = client.post("/api/v1/missions", json={**MISSION, "approval_status": "APPROVED"}, headers=SERVICENOW)
    assert response.status_code == 400


def test_mission_created_only_after_servicenow_confirms_approval(client, fake_servicenow):
    fake_servicenow.queue(status(200, APPROVED))
    response = client.post("/api/v1/missions", json=MISSION, headers=SERVICENOW)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "SCHEDULED"
    assert body["approved_by"] == "farm.supervisor"
    assert fake_servicenow.requests[0].url.path == AUTH_PATH.replace("{mission_number}", "DMSN0001001")

    drone = client.get("/api/v1/drones/DRONE-001", headers=OPERATOR).json()
    assert drone["availability"] == "ASSIGNED"

    # Idempotent: same ServiceNow mission number returns the same mission without re-verifying.
    again = client.post("/api/v1/missions", json=MISSION, headers=SERVICENOW)
    assert again.status_code == 200
    assert again.json()["mission_id"] == body["mission_id"]
    assert len(fake_servicenow.requests) == 1


@pytest.mark.parametrize(
    "override, reason",
    [
        ({"approval_status": "REJECTED"}, "approval status is REJECTED"),
        ({"approval_status": "REQUESTED"}, "approval status is REQUESTED"),
        ({"weather_check": "FAILED"}, "weather safety check is FAILED"),
        ({"drone_id": "DRONE-003"}, "drone does not match"),
    ],
)
def test_mission_refused_when_not_authorized(client, fake_servicenow, override, reason):
    fake_servicenow.queue(status(200, {**APPROVED, **override}))
    response = client.post("/api/v1/missions", json=MISSION, headers=SERVICENOW)
    assert response.status_code == 403
    assert reason in response.json()["error"]["message"]
    drone = client.get("/api/v1/drones/DRONE-001", headers=OPERATOR).json()
    assert drone["availability"] == "AVAILABLE"


def test_mission_refused_when_servicenow_unreachable(client, fake_servicenow):
    def boom(_request):
        raise httpx.ConnectError("refused")

    fake_servicenow.queue(boom, boom, boom)
    response = client.post("/api/v1/missions", json=MISSION, headers=SERVICENOW)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "APPROVAL_VERIFICATION_UNAVAILABLE"


def test_mission_refused_when_verification_not_configured(make_client):
    client = make_client(servicenow_configured=False)
    response = client.post("/api/v1/missions", json=MISSION, headers=SERVICENOW)
    assert response.status_code == 503


def test_low_battery_drone_refused_before_asking_servicenow(client, fake_servicenow):
    response = client.post("/api/v1/missions", json={**MISSION, "drone_id": "DRONE-002"}, headers=SERVICENOW)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DRONE_NOT_ELIGIBLE"
    assert any("Battery level 22%" in d for d in response.json()["error"]["details"])
    assert fake_servicenow.requests == []


def test_mission_status_lifecycle(client, fake_servicenow):
    fake_servicenow.queue(status(200, APPROVED))
    mission_id = client.post("/api/v1/missions", json=MISSION, headers=SERVICENOW).json()["mission_id"]

    started = client.patch(f"/api/v1/missions/{mission_id}", json={"status": "IN_PROGRESS"}, headers=OPERATOR)
    assert started.status_code == 200
    assert client.get("/api/v1/drones/DRONE-001", headers=OPERATOR).json()["availability"] == "IN_FLIGHT"

    done = client.patch(f"/api/v1/missions/{mission_id}", json={"status": "COMPLETED", "reason": "Simulated inspection finished"}, headers=OPERATOR)
    assert done.json()["status"] == "COMPLETED"
    assert done.json()["completed_at"]
    assert client.get("/api/v1/drones/DRONE-001", headers=OPERATOR).json()["availability"] == "AVAILABLE"

    invalid = client.patch(f"/api/v1/missions/{mission_id}", json={"status": "IN_PROGRESS"}, headers=OPERATOR)
    assert invalid.status_code == 409


def test_unknown_mission_is_404(client):
    assert client.get("/api/v1/missions/MSN-UNKNOWN", headers=OPERATOR).status_code == 404
