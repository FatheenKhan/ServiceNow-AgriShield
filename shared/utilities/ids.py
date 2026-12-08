"""Identifier generators and the identifier formats shared across systems."""

from __future__ import annotations

import uuid

# Identifier formats. ServiceNow validates the same patterns
# (see servicenow/script_includes/AgriShieldUtils.js).
EVENT_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$"
CORRELATION_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$"
FARM_ID_PATTERN = r"^FARM-[0-9]{3,6}$"
DRONE_ID_PATTERN = r"^DRONE-[0-9]{3,6}$"
SENSOR_ID_PATTERN = r"^SENSOR-[0-9]{3,6}$"
SCENARIO_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$"
RESOURCE_ID_PATTERN = r"^RES-[A-Z0-9-]{2,30}$"
OFFICER_ID_PATTERN = r"^OFF-[0-9]{3,6}$"


def new_event_id() -> str:
    """A new globally unique event ID (UUID4)."""
    return str(uuid.uuid4())


def new_correlation_id() -> str:
    """A new correlation ID used to trace related operations across systems."""
    return f"corr-{uuid.uuid4()}"


def new_mission_id() -> str:
    """A new Drone Management mission ID."""
    return f"MSN-{uuid.uuid4().hex[:12].upper()}"


def new_scenario_id() -> str:
    """A new scenario run ID: one per run, shared by all systems and events."""
    return f"SCN-{uuid.uuid4().hex[:12].upper()}"
