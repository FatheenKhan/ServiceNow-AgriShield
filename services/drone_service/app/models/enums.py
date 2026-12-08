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


class DeliveryStatus(str, Enum):
    PENDING = "PENDING"                  # stored, not yet delivered
    DELIVERED = "DELIVERED"              # ServiceNow accepted it (2xx)
    DELIVERY_FAILED = "DELIVERY_FAILED"  # ServiceNow unreachable / 5xx after retries / not configured
    REJECTED = "REJECTED"                # ServiceNow refused it (4xx); fix the cause, then redeliver
