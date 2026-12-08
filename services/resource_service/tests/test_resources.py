from __future__ import annotations

from services.resource_service.tests.conftest import OPERATOR, ORCHESTRATOR, SERVICENOW, activation, treatment_request


def test_health_auth_and_inventory(client):
    assert client.get("/health").json()["service"] == "resource-management"
    assert client.get("/api/v1/inventory").status_code == 401
    inventory = client.get("/api/v1/inventory", headers=SERVICENOW, params={"farm_id": "FARM-102"}).json()
    assert {i["resource_id"] for i in inventory["items"]} == {"RES-NEEM-102", "RES-FUNGICIDE-102", "RES-SPRAYER-102"}
    item = client.get("/api/v1/inventory/RES-NEEM-102", headers=OPERATOR).json()
    assert item["quantity_available"] == 12 and item["is_simulated"] is True
    assert client.get("/api/v1/inventory/RES-NOPE", headers=OPERATOR).status_code == 404
    officers = client.get("/api/v1/officers/available", headers=SERVICENOW, params={"farm_id": "FARM-101"}).json()
    assert officers["count"] == 2


def test_treatment_plan_is_rate_times_area(client):
    plan = client.get(
        "/api/v1/treatment-plan",
        headers=SERVICENOW,
        params={"farm_id": "FARM-102", "anomaly_type": "POSSIBLE_INSECT_INFESTATION", "affected_area_acres": 4.5},
    ).json()
    assert plan["recommended"]["resource_id"] == "RES-NEEM-102"
    assert plan["recommended"]["required_quantity"] == 9.0
    assert plan["stock_status"] == "SUFFICIENT"
    plan = client.get(
        "/api/v1/treatment-plan",
        headers=SERVICENOW,
        params={"farm_id": "FARM-102", "anomaly_type": "POSSIBLE_WEED_INFESTATION", "affected_area_acres": 2},
    ).json()
    assert plan["stock_status"] == "NO_TREATMENT_IN_STOCK" and plan["recommended"] is None


def test_insect_scenario_insufficient_stock_and_reset(client):
    r = client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation())
    assert r.status_code == 201, r.text
    plan = r.json()["applied"]["treatment_plan"]
    assert plan["stock_status"] == "INSUFFICIENT"
    assert plan["recommended"]["required_quantity"] == 9.0
    assert plan["recommended"]["available_quantity"] == 3.0
    assert plan["recommended"]["shortfall"] == 6.0

    req = client.post("/api/v1/resource-requests", headers=SERVICENOW, json=treatment_request(scenario_id="SCN-RES000000001")).json()
    assert req["status"] == "SUBMITTED"
    assert req["procurement_required"] is True and req["lines"][0]["shortfall"] == 6.0
    assert req["correlation_id"] == "corr-scn-res000000001"
    assert req["requested_by"] == "servicenow"

    r = client.post("/api/v1/scenario-runs/SCN-RES000000001/reset", headers=ORCHESTRATOR)
    assert r.json()["status"] == "RESET"
    assert client.get("/api/v1/inventory/RES-NEEM-102", headers=OPERATOR).json()["quantity_available"] == 12
    after = client.get(f"/api/v1/resource-requests/{req['request_id']}", headers=OPERATOR).json()
    assert after["status"] == "CANCELLED"  # kept for audit, not deleted
    assert "SCN-RES000000001" in after["notes"]
    # Other farms untouched.
    assert client.get("/api/v1/inventory/RES-NEEM-101", headers=OPERATOR).json()["quantity_available"] == 30


def test_approval_only_by_servicenow_with_reference(client):
    req = client.post("/api/v1/resource-requests", headers=OPERATOR, json=treatment_request()).json()
    url = f"/api/v1/resource-requests/{req['request_id']}"
    r = client.patch(url, headers=OPERATOR, json={"status": "APPROVED", "approval_reference": "sysapproval-1"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "APPROVAL_REQUIRES_SERVICENOW"
    r = client.patch(url, headers=SERVICENOW, json={"status": "APPROVED"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "APPROVAL_REFERENCE_REQUIRED"
    r = client.patch(url, headers=SERVICENOW, json={"status": "APPROVED", "approval_reference": "sysapproval-1"})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    r = client.patch(url, headers=OPERATOR, json={"status": "FULFILLED"})
    assert r.status_code == 200 and r.json()["fulfilled_at"]
    assert client.get("/api/v1/inventory/RES-NEEM-102", headers=OPERATOR).json()["quantity_available"] == 3
    r = client.patch(url, headers=OPERATOR, json={"status": "CANCELLED"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"


def test_procurement_then_fulfil_when_stock_short(client):
    client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation())
    treat = client.post("/api/v1/resource-requests", headers=SERVICENOW, json=treatment_request()).json()
    t_url = f"/api/v1/resource-requests/{treat['request_id']}"
    client.patch(t_url, headers=SERVICENOW, json={"status": "APPROVED", "approval_reference": "sysapproval-2"})
    r = client.patch(t_url, headers=OPERATOR, json={"status": "FULFILLED"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "INSUFFICIENT_STOCK"

    proc = client.post(
        "/api/v1/resource-requests",
        headers=SERVICENOW,
        json=treatment_request(request_type="PROCUREMENT", lines=[{"resource_id": "RES-NEEM-102", "quantity": 6}], purpose="Buy shortfall"),
    ).json()
    assert proc["procurement_required"] is False
    p_url = f"/api/v1/resource-requests/{proc['request_id']}"
    client.patch(p_url, headers=SERVICENOW, json={"status": "APPROVED", "approval_reference": "sysapproval-3"})
    client.patch(p_url, headers=OPERATOR, json={"status": "FULFILLED"})
    assert client.get("/api/v1/inventory/RES-NEEM-102", headers=OPERATOR).json()["quantity_available"] == 9
    assert client.patch(t_url, headers=OPERATOR, json={"status": "FULFILLED"}).status_code == 200
    assert client.get("/api/v1/inventory/RES-NEEM-102", headers=OPERATOR).json()["quantity_available"] == 0


def test_idempotency_key(client):
    body = treatment_request(idempotency_key="AGRI0001002-treatment")
    first = client.post("/api/v1/resource-requests", headers=SERVICENOW, json=body)
    again = client.post("/api/v1/resource-requests", headers=SERVICENOW, json=body)
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["request_id"] == first.json()["request_id"] and again.json()["duplicate_request"] is True
    body["lines"][0]["quantity"] = 5
    r = client.post("/api/v1/resource-requests", headers=SERVICENOW, json=body)
    assert r.status_code == 409


def test_field_officer_assignment(client):
    body = {"farm_id": "FARM-102", "request_type": "FIELD_OFFICER", "officer_id": "OFF-201", "purpose": "Field inspection"}
    req = client.post("/api/v1/resource-requests", headers=SERVICENOW, json=body).json()
    url = f"/api/v1/resource-requests/{req['request_id']}"
    client.patch(url, headers=SERVICENOW, json={"status": "APPROVED", "approval_reference": "sysapproval-4"})
    assert client.get("/api/v1/officers/available", headers=OPERATOR, params={"farm_id": "FARM-102"}).json()["count"] == 0
    r = client.post("/api/v1/resource-requests", headers=SERVICENOW, json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "OFFICER_UNAVAILABLE"
    client.patch(url, headers=OPERATOR, json={"status": "FULFILLED"})
    assert client.get("/api/v1/officers/available", headers=OPERATOR, params={"farm_id": "FARM-102"}).json()["count"] == 1


def test_request_validation(client):
    r = client.post("/api/v1/resource-requests", headers=OPERATOR, json=treatment_request(farm_id="FARM-101"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "RESOURCE_FARM_MISMATCH"
    r = client.post("/api/v1/resource-requests", headers=OPERATOR, json=treatment_request(lines=[]))
    assert r.status_code == 400
    r = client.post("/api/v1/resource-requests", headers=OPERATOR, json=treatment_request(scenario_id="SCN-NOT-ACTIVE"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "SCENARIO_NOT_ACTIVE"
    assert client.post("/api/v1/resource-requests", headers=ORCHESTRATOR, json=treatment_request()).status_code == 201


def test_scenario_conflict_with_other_farm_stock(client):
    state = {"inventory": [{"resource_id": "RES-NEEM-101", "name": "Neem", "category": "TREATMENT_SUPPLY", "unit": "L", "quantity_available": 1}]}
    r = client.post("/api/v1/scenario-runs", headers=ORCHESTRATOR, json=activation(state=state))
    assert r.status_code == 409 and r.json()["error"]["code"] == "RESOURCE_FARM_CONFLICT"
