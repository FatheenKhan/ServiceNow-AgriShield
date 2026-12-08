"""Uniform error responses for all AgriShield services.

Every error body has the same shape::

    {
      "error": {"code": "INVALID_REQUEST", "message": "...", "details": [...]},
      "correlation_id": "corr-..."
    }

FastAPI's default 422 for schema validation failures is replaced by HTTP 400,
as required by the integration contract.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from shared.utilities.correlation import get_correlation_id

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """An error with a stable machine-readable code and an HTTP status."""

    def __init__(self, status_code: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error, "correlation_id": get_correlation_id()}


_UNION_TAG = re.compile(r"^[A-Z][A-Z0-9_]+$")


def _field_path(loc: tuple) -> str:
    # Drop the "body" prefix and discriminated-union tags (e.g. CROP_ANOMALY_DETECTED);
    # field names are lower-case, so upper-case parts are always tags.
    parts = [str(p) for p in loc if p != "body" and not (isinstance(p, str) and _UNION_TAG.match(p))]
    return ".".join(parts)


def _validation_details(exc: RequestValidationError) -> list[dict[str, Any]]:
    details = []
    for err in exc.errors():
        # Deliberately omit the rejected input value: it may contain secrets.
        details.append({"field": _field_path(err.get("loc", ())), "message": err.get("msg", "Invalid value")})
    return details


_HTTP_CODES = {
    400: "INVALID_REQUEST",
    401: "AUTHENTICATION_REQUIRED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("%s: %s", exc.code, exc.message)
        else:
            logger.info("Request rejected with %s %s: %s", exc.status_code, exc.code, exc.message)
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.details))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = _validation_details(exc)
        logger.info("Request validation failed: %s", details)
        return JSONResponse(
            status_code=400,
            content=error_body("INVALID_REQUEST", "The request failed validation.", details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(status_code=exc.status_code, content=error_body(code, str(exc.detail)))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error")
        return JSONResponse(
            status_code=500,
            content=error_body("INTERNAL_ERROR", "An unexpected server error occurred."),
        )
