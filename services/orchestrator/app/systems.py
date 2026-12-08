"""HTTP client for the four simulated systems.

Every call is recorded as it really happened (status code and response body); nothing
is fabricated when a system is down — the caller gets ``ok=False`` with the error.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from shared.utilities.correlation import CORRELATION_HEADER

SYSTEM_LABELS = {
    "drone": "Drone Management",
    "iot": "IoT Monitoring",
    "weather": "Weather Monitoring",
    "resource": "Resource Management",
}


@dataclass
class CallResult:
    system: str
    method: str
    path: str
    ok: bool
    status_code: int | None
    body: Any
    duration_ms: int
    error: str | None = None
    request: Any = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def error_code(self) -> str | None:
        if isinstance(self.body, dict) and isinstance(self.body.get("error"), dict):
            return self.body["error"].get("code")
        return None


class SystemsClient:
    def __init__(self, urls: dict[str, str], api_key: str, timeout: float, transport: httpx.BaseTransport | None = None) -> None:
        self.urls = urls
        self.api_key = api_key
        self.timeout = timeout
        self.transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.timeout, transport=self.transport)

    def call(self, system: str, method: str, path: str, json: Any = None, params: dict | None = None,
             correlation_id: str | None = None, auth: bool = True) -> CallResult:
        headers = {"Accept": "application/json"}
        if auth:
            headers["X-API-Key"] = self.api_key
        if correlation_id:
            headers[CORRELATION_HEADER] = correlation_id
        started = time.perf_counter()
        try:
            with self._client() as client:
                response = client.request(method, self.urls[system] + path, json=json, params=params, headers=headers)
        except httpx.HTTPError as exc:
            return CallResult(system, method, path, False, None, None, int((time.perf_counter() - started) * 1000),
                              error=f"{type(exc).__name__}: cannot reach {SYSTEM_LABELS[system]} at {self.urls[system]}", request=json)
        duration = int((time.perf_counter() - started) * 1000)
        try:
            body = response.json()
        except ValueError:
            body = response.text[:2000]
        ok = 200 <= response.status_code < 300
        error = None
        if not ok:
            error = body.get("error", {}).get("message") if isinstance(body, dict) and isinstance(body.get("error"), dict) else f"HTTP {response.status_code}"
        return CallResult(system, method, path, ok, response.status_code, body, duration, error=error, request=json)

    def health(self, system: str) -> CallResult:
        return self.call(system, "GET", "/health", auth=False)
