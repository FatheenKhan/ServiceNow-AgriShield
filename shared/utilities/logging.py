"""Logging configuration that stamps every record with service and correlation ID."""

from __future__ import annotations

import logging

from shared.utilities.correlation import get_correlation_id


class _ContextFilter(logging.Filter):
    def __init__(self, service_name: str) -> None:
        super().__init__()
        self.service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        record.service = self.service_name
        record.correlation_id = get_correlation_id() or "-"
        return True


def configure_logging(service_name: str, level: str = "INFO") -> None:
    """Configure root logging once per process. Never log secrets."""
    root = logging.getLogger()
    if getattr(root, "_agrishield_configured", False):
        root.setLevel(level.upper())
        return
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s [%(service)s] [corr=%(correlation_id)s] %(name)s: %(message)s"
        )
    )
    handler.addFilter(_ContextFilter(service_name))
    root.addHandler(handler)
    root.setLevel(level.upper())
    root._agrishield_configured = True  # type: ignore[attr-defined]
