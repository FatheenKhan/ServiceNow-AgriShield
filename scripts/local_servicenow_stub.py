"""LOCAL STUB - NOT ServiceNow. For rehearsing the Control Centre before the PDI is ready.

It imitates only the shape of the AgriShield events endpoint so the four systems have
somewhere to deliver events: the first event of a correlation ID gets a stub incident
number, later events with that correlation ID are reported as correlated, and
CROP_SURVEY_COMPLETED is recorded without an incident. Nothing is stored on disk.

Numbers use the prefix STUB (never AGRI) and every response carries "stub": true, so
stub results cannot be mistaken for ServiceNow records. It runs no workflows,
approvals or business rules: passing a rehearsal against it proves nothing about
the ServiceNow side.

    python scripts/local_servicenow_stub.py            # http://127.0.0.1:8090
    SERVICENOW_INSTANCE_URL=http://127.0.0.1:8090
    SERVICENOW_EVENTS_PATH=/api/x_stub/agrishield/v1/events
    SERVICENOW_PASSWORD=<anything non-empty>
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

EVENTS_PATH = os.environ.get("STUB_EVENTS_PATH", "/api/x_stub/agrishield/v1/events")


def create_app() -> FastAPI:
    app = FastAPI(title="LOCAL STUB - not ServiceNow")
    incidents: dict[str, str] = {}
    seen: dict[str, dict[str, Any]] = {}

    @app.get("/")
    def about() -> dict[str, Any]:
        return {"stub": True, "message": "Local rehearsal stub. This is NOT ServiceNow.", "events_path": EVENTS_PATH, "incidents": incidents}

    @app.post(EVENTS_PATH)
    async def receive(request: Request) -> JSONResponse:
        if not request.headers.get("authorization", "").startswith("Basic "):
            return JSONResponse(status_code=401, content={"error": {"message": "Basic authentication required"}})
        body = await request.json()
        event_id, corr = body.get("event_id"), body.get("correlation_id")
        if not event_id or not corr:
            return JSONResponse(status_code=400, content={"error": {"message": "event_id and correlation_id are required"}})
        if event_id in seen:
            return JSONResponse(status_code=200, content={"result": {**seen[event_id], "status": "DUPLICATE"}})
        result: dict[str, Any] = {"stub": True, "event_id": event_id, "correlation_id": corr, "external_event_sys_id": uuid.uuid4().hex}
        if body.get("event_type") == "CROP_SURVEY_COMPLETED":
            result["status"] = "RECORDED"
            code = 201
        elif corr in incidents:
            result.update(status="CORRELATED", incident_number=incidents[corr])
            code = 200
        else:
            incidents[corr] = f"STUB{1001 + len(incidents):07d}"
            result.update(status="CREATED", incident_number=incidents[corr], incident_sys_id=uuid.uuid4().hex)
            code = 201
        seen[event_id] = result
        return JSONResponse(status_code=code, content={"result": result})

    return app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ.get("STUB_PORT", "8090")))
