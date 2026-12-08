"""API key authentication for the local prototype.

Each service is configured (through environment variables, never source code)
with one key per client. A client has a name and a set of roles; endpoints
declare which roles they accept:

* missing or unknown key  -> HTTP 401
* valid key, wrong role   -> HTTP 403

Keys are compared in constant time and are never logged or returned.
"""

from __future__ import annotations

import hmac
import logging
from dataclasses import dataclass, field
from typing import Callable

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

from shared.utilities.errors import ApiError

logger = logging.getLogger(__name__)

API_KEY_HEADER = "X-API-Key"
MIN_KEY_LENGTH = 16

api_key_header = APIKeyHeader(
    name=API_KEY_HEADER,
    auto_error=False,
    description="AgriShield API key for this service (configured via environment variables).",
)


@dataclass(frozen=True)
class ApiClient:
    name: str
    roles: frozenset[str] = field(default_factory=frozenset)


class ApiKeyAuthenticator:
    def __init__(self) -> None:
        self._clients: list[tuple[bytes, ApiClient]] = []

    def register(self, key: str | None, client: ApiClient) -> None:
        """Register a key. Empty keys are skipped so a client can be disabled."""
        if not key:
            logger.warning("No API key configured for client '%s'; it cannot authenticate.", client.name)
            return
        if len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"API key for client '{client.name}' must be at least {MIN_KEY_LENGTH} characters.")
        self._clients.append((key.encode("utf-8"), client))

    def authenticate(self, presented: str | None) -> ApiClient:
        if not presented:
            raise ApiError(401, "AUTHENTICATION_REQUIRED", f"Missing {API_KEY_HEADER} header.")
        presented_bytes = presented.encode("utf-8")
        match: ApiClient | None = None
        # Compare against every key so timing does not reveal which one matched.
        for key, client in self._clients:
            if hmac.compare_digest(key, presented_bytes):
                match = client
        if match is None:
            raise ApiError(401, "INVALID_API_KEY", "The API key is not valid.")
        return match


def require_roles(*roles: str) -> Callable[..., ApiClient]:
    """FastAPI dependency factory: authenticate and require one of ``roles``.

    The authenticator is read from ``request.app.state.authenticator``.
    """
    allowed = frozenset(roles)

    def dependency(request: Request, presented: str | None = Depends(api_key_header)) -> ApiClient:
        authenticator: ApiKeyAuthenticator = request.app.state.authenticator
        client = authenticator.authenticate(presented)
        if allowed and not (client.roles & allowed):
            raise ApiError(
                403,
                "FORBIDDEN",
                f"Client '{client.name}' is not allowed to perform this action.",
            )
        return client

    return dependency
