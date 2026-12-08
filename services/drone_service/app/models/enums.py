"""Domain enumerations for the Drone Management service."""

from __future__ import annotations

from enum import Enum


class DroneAvailability(str, Enum):
    AVAILABLE = "AVAILABLE"
    ASSIGNED = "ASSIGNED"
    IN_FLIGHT = "IN_FLIGHT"
    CHARGING = "CHARGING"
    OFFLINE = "OFFLINE"


class MaintenanceStatus(str, Enum):
    OPERATIONAL = "OPERATIONAL"
    MAINTENANCE_DUE = "MAINTENANCE_DUE"
    IN_MAINTENANCE = "IN_MAINTENANCE"


class MissionType(str, Enum):
    CROP_INSPECTION = "CROP_INSPECTION"
    FIELD_SURVEY = "FIELD_SURVEY"
    RE_INSPECTION = "RE_INSPECTION"


class MissionStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


from shared.integrations.outbox import DeliveryStatus  # noqa: E402,F401  (re-export)
