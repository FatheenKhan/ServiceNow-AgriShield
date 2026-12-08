"""Correlation ID propagation.

Each inbound HTTP request gets a correlation ID, taken from the
``X-Correlation-ID`` header when it is well formed, otherwise generated. It is
available to application code through :func:`get_correlation_id`, attached to
log records, and echoed in the response header.
"""

from __future__ import annotations

import re
from contextvars import ContextVar

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from shared.utilities.ids import CORRELATION_ID_PATTERN, new_correlation_id

CORRELATION_HEADER = "X-Correlation-ID"
_PATTERN = re.compile(CORRELATION_ID_PATTERN)
_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def get_correlation_id() -> str | None:
    """Correlation ID of the request currently being handled, if any."""
    return _correlation_id.get()


def is_valid_correlation_id(value: str | None) -> bool:
    return bool(value) and bool(_PATTERN.match(value))


class CorrelationIdMiddleware:
    """Pure ASGI middleware that sets and echoes the correlation ID."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        header_value = None
        for name, value in scope.get("headers", []):
            if name.decode("latin-1").lower() == CORRELATION_HEADER.lower():
                header_value = value.decode("latin-1").strip()
                break
        correlation_id = header_value if is_valid_correlation_id(header_value) else new_correlation_id()
        token = _correlation_id.set(correlation_id)

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((CORRELATION_HEADER.encode("latin-1"), correlation_id.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            _correlation_id.reset(token)
