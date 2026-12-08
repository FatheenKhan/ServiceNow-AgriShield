"""Outbound client for the AgriShield ServiceNow Scripted REST API.

Responsibilities:

* Basic authentication with a dedicated ServiceNow integration user
  (credentials come from environment variables, never from code).
* Request timeouts.
* Controlled retries with exponential backoff for transient failures
  (connection errors, timeouts, HTTP 429 and 5xx). Client errors (4xx) are
  never retried because resending the same request cannot succeed.
* One integration-log callback per attempt, so every call is auditable.
* Correlation ID propagation via the ``X-Correlation-ID`` header.

Nothing here fabricates a response: if ServiceNow cannot be reached the caller
receives a failed :class:`ServiceNowResult` describing why.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote

import httpx
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.utilities.correlation import CORRELATION_HEADER

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
MAX_BACKOFF_SECONDS = 10.0
MAX_STORED_BODY_CHARS = 2000


class ServiceNowSettings(BaseSettings):
    """``SERVICENOW_*`` environment variables (see .env.example)."""

    model_config = SettingsConfigDict(env_prefix="SERVICENOW_", env_file=".env", extra="ignore")

    instance_url: str = ""
    username: str = ""
    password: SecretStr = SecretStr("")
    # Path of the Scripted REST resource, e.g. /api/x_123456_agrishield/agrishield/v1/events
    events_path: str = ""
    # Path template for mission authorization lookups (Phase 4), must contain {mission_number}.
    mission_authorization_path: str = ""
    timeout_seconds: float = 10.0
    max_attempts: int = 3
    retry_backoff_seconds: float = 1.0
    verify_tls: bool = True

    @field_validator("instance_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if value and not value.startswith(("https://", "http://")):
            raise ValueError("SERVICENOW_INSTANCE_URL must start with https://")
        return value

    @field_validator("max_attempts")
    @classmethod
    def _at_least_one(cls, value: int) -> int:
        if value < 1:
            raise ValueError("SERVICENOW_MAX_ATTEMPTS must be at least 1")
        return value

    @property
    def credentials_configured(self) -> bool:
        return bool(self.instance_url and self.username and self.password.get_secret_value())

    @property
    def events_configured(self) -> bool:
        return self.credentials_configured and bool(self.events_path)

    @property
    def mission_authorization_configured(self) -> bool:
        return self.credentials_configured and "{mission_number}" in self.mission_authorization_path


@dataclass(frozen=True)
class AttemptLog:
    """One HTTP attempt, handed to the integration-log callback."""

    integration_name: str
    endpoint: str
    http_method: str
    attempt: int
    request_status: str  # SUCCESS | FAILED | RETRYING
    response_status: int | None
    correlation_id: str | None
    duration_ms: int
    error_details: str | None


@dataclass(frozen=True)
class ServiceNowResult:
    success: bool
    status_code: int | None
    body: Any
    error: str | None
    attempts: int
    retryable: bool
    not_configured: bool = False

    @property
    def result(self) -> dict[str, Any]:
        """The ``result`` object ServiceNow wraps Scripted REST responses in."""
        if isinstance(self.body, dict) and isinstance(self.body.get("result"), dict):
            return self.body["result"]
        return {}


AttemptCallback = Callable[[AttemptLog], None]


def _parse_body(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return {"raw": response.text[:MAX_STORED_BODY_CHARS]}


def _describe_error_body(body: Any) -> str:
    if isinstance(body, dict):
        result = body.get("result")
        if isinstance(result, dict) and result.get("error_code"):
            return f"{result.get('error_code')}: {result.get('message', '')}".strip()
        error = body.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error.get("detail") or error)[:MAX_STORED_BODY_CHARS]
        if "raw" in body:
            return str(body["raw"])[:MAX_STORED_BODY_CHARS]
    return str(body)[:MAX_STORED_BODY_CHARS]


class ServiceNowClient:
    def __init__(
        self,
        settings: ServiceNowSettings,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self._transport = transport
        self._sleep = sleep

    # ------------------------------------------------------------------ API
    def send_event(
        self,
        envelope: dict[str, Any],
        correlation_id: str | None,
        on_attempt: AttemptCallback | None = None,
    ) -> ServiceNowResult:
        if not self.settings.events_configured:
            return self._not_configured("SERVICENOW_INSTANCE_URL, SERVICENOW_USERNAME, SERVICENOW_PASSWORD and SERVICENOW_EVENTS_PATH")
        return self._request(
            "POST",
            self.settings.events_path,
            integration_name="ServiceNow Inbound Events API",
            correlation_id=correlation_id,
            json_body=envelope,
            on_attempt=on_attempt,
        )

    def get_mission_authorization(
        self,
        mission_number: str,
        correlation_id: str | None,
        on_attempt: AttemptCallback | None = None,
    ) -> ServiceNowResult:
        if not self.settings.mission_authorization_configured:
            return self._not_configured("SERVICENOW_MISSION_AUTHORIZATION_PATH")
        path = self.settings.mission_authorization_path.replace("{mission_number}", quote(mission_number, safe=""))
        return self._request(
            "GET",
            path,
            integration_name="ServiceNow Mission Authorization API",
            correlation_id=correlation_id,
            json_body=None,
            on_attempt=on_attempt,
        )

    # ------------------------------------------------------------ internals
    @staticmethod
    def _not_configured(what: str) -> ServiceNowResult:
        return ServiceNowResult(
            success=False,
            status_code=None,
            body=None,
            error=f"ServiceNow integration is not configured: set {what}.",
            attempts=0,
            retryable=True,
            not_configured=True,
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        integration_name: str,
        correlation_id: str | None,
        json_body: dict[str, Any] | None,
        on_attempt: AttemptCallback | None,
    ) -> ServiceNowResult:
        url = f"{self.settings.instance_url}/{path.lstrip('/')}"
        headers = {"Accept": "application/json"}
        if correlation_id:
            headers[CORRELATION_HEADER] = correlation_id
        auth = httpx.BasicAuth(self.settings.username, self.settings.password.get_secret_value())

        last: ServiceNowResult | None = None
        with httpx.Client(
            timeout=self.settings.timeout_seconds,
            verify=self.settings.verify_tls,
            transport=self._transport,
            auth=auth,
        ) as client:
            for attempt in range(1, self.settings.max_attempts + 1):
                started = time.monotonic()
                try:
                    response = client.request(method, url, headers=headers, json=json_body)
                except httpx.TimeoutException as exc:
                    last = ServiceNowResult(False, None, None, f"Timed out after {self.settings.timeout_seconds}s ({type(exc).__name__})", attempt, True)
                except httpx.TransportError as exc:
                    last = ServiceNowResult(False, None, None, f"Connection failed: {type(exc).__name__}: {exc}", attempt, True)
                else:
                    body = _parse_body(response)
                    if response.is_success:
                        last = ServiceNowResult(True, response.status_code, body, None, attempt, False)
                    else:
                        last = ServiceNowResult(
                            False,
                            response.status_code,
                            body,
                            f"HTTP {response.status_code}: {_describe_error_body(body)}",
                            attempt,
                            response.status_code in RETRYABLE_STATUS_CODES,
                        )
                duration_ms = int((time.monotonic() - started) * 1000)
                will_retry = (not last.success) and last.retryable and attempt < self.settings.max_attempts
                status = "SUCCESS" if last.success else ("RETRYING" if will_retry else "FAILED")
                if on_attempt:
                    on_attempt(
                        AttemptLog(
                            integration_name=integration_name,
                            endpoint=path,
                            http_method=method,
                            attempt=attempt,
                            request_status=status,
                            response_status=last.status_code,
                            correlation_id=correlation_id,
                            duration_ms=duration_ms,
                            error_details=last.error,
                        )
                    )
                if last.success or not will_retry:
                    break
                backoff = min(self.settings.retry_backoff_seconds * (2 ** (attempt - 1)), MAX_BACKOFF_SECONDS)
                logger.warning(
                    "%s %s attempt %d/%d failed (%s); retrying in %.1fs",
                    method, path, attempt, self.settings.max_attempts, last.error, backoff,
                )
                self._sleep(backoff)

        assert last is not None
        if not last.success:
            logger.error("%s %s failed after %d attempt(s): %s", method, path, last.attempts, last.error)
        return last


def load_servicenow_settings(service_env_prefix: str) -> ServiceNowSettings:
    """Shared ``SERVICENOW_*`` settings, with this service's own integration user.

    Each external system authenticates to ServiceNow as its own integration user
    (ServiceNow checks that the user matches the event's ``source_system``), set via
    ``<PREFIX>SERVICENOW_USERNAME`` / ``<PREFIX>SERVICENOW_PASSWORD``, for example
    ``IOT_SERVICE_SERVICENOW_USERNAME``. They fall back to ``SERVICENOW_USERNAME`` /
    ``SERVICENOW_PASSWORD``.
    """

    class _ServiceCredentials(BaseSettings):
        model_config = SettingsConfigDict(env_prefix=f"{service_env_prefix}SERVICENOW_", env_file=".env", extra="ignore")

        username: str = ""
        password: SecretStr = SecretStr("")

    base = ServiceNowSettings()
    creds = _ServiceCredentials()
    updates: dict = {}
    if creds.username:
        updates["username"] = creds.username
    if creds.password.get_secret_value():
        updates["password"] = creds.password
    return base.model_copy(update=updates)
