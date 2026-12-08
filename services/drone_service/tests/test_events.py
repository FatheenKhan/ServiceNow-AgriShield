import httpx

from services.drone_service.tests.conftest import (
    EVENTS_PATH,
    OPERATOR,
    anomaly_event,
    connection_error,
    created,
    status,
)


def test_crop_anomaly_is_delivered_to_servicenow(client, fake_servicenow):
    fake_servicenow.queue(created("CINC0001001"))
    response = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["delivery_status"] == "DELIVERED"
    assert body["servicenow"]["status"] == "CREATED"
    assert body["servicenow"]["incident_number"] == "CINC0001001"

    assert len(fake_servicenow.requests) == 1
    sent = fake_servicenow.requests[0]
    assert sent.url.path == EVENTS_PATH
    assert sent.headers["Authorization"].startswith("Basic ")
    assert sent.headers["X-Correlation-ID"] == "corr-10001"
    envelope = fake_servicenow.bodies()[0]
    assert envelope == {
        "event_id": "6f1c2b8e-8f0e-4b8c-9a55-0c8f3c1d2e01",
        "event_type": "CROP_ANOMALY_DETECTED",
        "source_system": "DRONE_MANAGEMENT",
        "event_version": "1.0",
        "occurred_at": "2026-12-01T08:30:00Z",
        "farm_id": "FARM-101",
        "correlation_id": "corr-10001",
        "data": {
            "drone_id": "DRONE-001",
            "anomaly_type": "POSSIBLE_CROP_DISEASE",
            "confidence": 0.94,
            "affected_area_acres": 4.5,
        },
    }


def test_generated_ids_when_omitted(client, fake_servicenow):
    fake_servicenow.queue(created())
    event = anomaly_event()
    for key in ("event_id", "occurred_at", "correlation_id"):
        event.pop(key)
    response = client.post("/api/v1/events", json=event, headers=OPERATOR)
    assert response.status_code == 201
    envelope = fake_servicenow.bodies()[0]
    assert len(envelope["event_id"]) == 36
    assert envelope["occurred_at"].endswith("Z")
    assert envelope["correlation_id"].startswith("corr-")


def test_duplicate_event_is_not_resent(client, fake_servicenow):
    fake_servicenow.queue(created())
    assert client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR).status_code == 201

    again = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    assert again.status_code == 200
    assert again.json()["duplicate_request"] is True
    assert again.json()["servicenow"]["incident_number"] == "CINC0001001"
    assert len(fake_servicenow.requests) == 1


def test_same_event_id_with_different_content_is_409(client, fake_servicenow):
    fake_servicenow.queue(created())
    client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    changed = anomaly_event()
    changed["data"]["confidence"] = 0.5
    response = client.post("/api/v1/events", json=changed, headers=OPERATOR)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EVENT_ID_CONFLICT"


def test_invalid_event_is_400_and_not_sent(client, fake_servicenow):
    event = anomaly_event()
    event["data"]["confidence"] = 1.5
    event["occurred_at"] = "2026-12-08T08:30:00"  # no timezone
    response = client.post("/api/v1/events", json=event, headers=OPERATOR)
    assert response.status_code == 400
    fields = {d["field"] for d in response.json()["error"]["details"]}
    assert {"data.confidence", "occurred_at"} <= fields
    assert fake_servicenow.requests == []


def test_unverified_fields_are_rejected(client):
    response = client.post("/api/v1/events", json=anomaly_event(approval_status="APPROVED"), headers=OPERATOR)
    assert response.status_code == 400


def test_unknown_drone_is_404(client):
    event = anomaly_event()
    event["data"]["drone_id"] = "DRONE-999"
    assert client.post("/api/v1/events", json=event, headers=OPERATOR).status_code == 404


def test_drone_from_another_farm_is_400(client):
    response = client.post("/api/v1/events", json=anomaly_event(farm_id="FARM-202"), headers=OPERATOR)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "DRONE_FARM_MISMATCH"


def test_servicenow_5xx_is_retried_then_reported(client, fake_servicenow):
    fake_servicenow.queue(status(503), status(503), status(503))
    response = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    assert response.status_code == 502
    body = response.json()
    assert body["delivery_status"] == "DELIVERY_FAILED"
    assert body["delivery_attempts"] == 3
    assert "HTTP 503" in body["last_error"]

    logs = client.get("/api/v1/integration-logs", params={"event_id": body["event_id"]}, headers=OPERATOR).json()
    assert [log["request_status"] for log in reversed(logs["logs"])] == ["RETRYING", "RETRYING", "FAILED"]


def test_connection_error_then_redeliver_succeeds(client, fake_servicenow):
    fake_servicenow.queue(connection_error, connection_error, connection_error)
    first = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    assert first.status_code == 502
    assert "Connection failed" in first.json()["last_error"]

    fake_servicenow.queue(created("CINC0001002"))
    redelivered = client.post(f"/api/v1/events/{first.json()['event_id']}/redeliver", headers=OPERATOR)
    assert redelivered.status_code == 200
    assert redelivered.json()["delivery_status"] == "DELIVERED"
    assert redelivered.json()["delivery_attempts"] == 4

    # Redelivering an already delivered event does not call ServiceNow again.
    again = client.post(f"/api/v1/events/{first.json()['event_id']}/redeliver", headers=OPERATOR)
    assert again.status_code == 200
    assert len(fake_servicenow.requests) == 4


def test_servicenow_4xx_is_not_retried(client, fake_servicenow):
    fake_servicenow.queue(status(404, {"status": "REJECTED", "error_code": "FARM_NOT_FOUND", "message": "Farm FARM-101 is not registered."}))
    response = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    assert response.status_code == 502
    body = response.json()
    assert body["delivery_status"] == "REJECTED"
    assert body["servicenow"]["error_code"] == "FARM_NOT_FOUND"
    assert "FARM_NOT_FOUND" in body["last_error"]
    assert len(fake_servicenow.requests) == 1


def test_servicenow_duplicate_response_counts_as_delivered(client, fake_servicenow):
    fake_servicenow.queue(status(200, {"status": "DUPLICATE", "incident_number": "CINC0001001"}))
    response = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    assert response.status_code == 201
    assert response.json()["servicenow"]["status"] == "DUPLICATE"


def test_not_configured_is_503_and_event_kept(make_client, fake_servicenow):
    client = make_client(servicenow_configured=False)
    response = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    assert response.status_code == 503
    assert response.json()["delivery_status"] == "DELIVERY_FAILED"
    assert "not configured" in response.json()["last_error"]
    stored = client.get(f"/api/v1/events/{response.json()['event_id']}", headers=OPERATOR)
    assert stored.status_code == 200
    assert fake_servicenow.requests == []


def test_password_never_appears_in_responses_or_logs(client, fake_servicenow):
    fake_servicenow.queue(status(401), )
    response = client.post("/api/v1/events", json=anomaly_event(), headers=OPERATOR)
    logs = client.get("/api/v1/integration-logs", headers=OPERATOR)
    assert "test-password" not in response.text
    assert "test-password" not in logs.text


def test_future_occurred_at_is_400(client, fake_servicenow):
    response = client.post("/api/v1/events", json=anomaly_event(occurred_at="2099-01-01T00:00:00Z"), headers=OPERATOR)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "OCCURRED_AT_IN_FUTURE"
    assert fake_servicenow.requests == []
