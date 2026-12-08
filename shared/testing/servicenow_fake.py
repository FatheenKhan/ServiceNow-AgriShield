"""Test doubles for the ServiceNow REST API (used by the service test suites).

These replace ServiceNow with an in-process ``httpx.MockTransport``. They test the
Python side only; they do not prove the ServiceNow side works.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

import httpx

from shared.integrations.servicenow import ServiceNowSettings

EVENTS_PATH = "/api/x_test_agrishield/agrishield/v1/events"


@dataclass
class FakeServiceNow:
    responses: list[Callable[[httpx.Request], httpx.Response]] = field(default_factory=list)
    requests: list[httpx.Request] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.responses:
            raise AssertionError(f"Unexpected ServiceNow call: {request.method} {request.url}")
        return self.responses.pop(0)(request)

    def queue(self, *responders: Callable[[httpx.Request], httpx.Response]) -> None:
        self.responses.extend(responders)

    def bodies(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests]

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def accepted(status_text: str = "CREATED", incident_number: str | None = "AGRI0001001") -> Callable[[httpx.Request], httpx.Response]:
    def _respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        result = {
            "status": status_text,
            "event_id": body["event_id"],
            "external_event_sys_id": "b" * 32,
            "correlation_id": body["correlation_id"],
        }
        if incident_number:
            result.update(incident_number=incident_number, incident_sys_id="a" * 32)
        return httpx.Response(201 if status_text == "CREATED" else 200, json={"result": result})

    return _respond


def status(code: int, result: dict | None = None) -> Callable[[httpx.Request], httpx.Response]:
    return lambda _request: httpx.Response(code, json={"result": result or {}})


def connection_error(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused")


def servicenow_settings(configured: bool = True, username: str = "agrishield.test.integration") -> ServiceNowSettings:
    return ServiceNowSettings(
        _env_file=None,
        instance_url="https://dev00000.service-now.com" if configured else "",
        username=username if configured else "",
        password="test-password" if configured else "",
        events_path=EVENTS_PATH if configured else "",
        max_attempts=3,
        retry_backoff_seconds=0,
    )
