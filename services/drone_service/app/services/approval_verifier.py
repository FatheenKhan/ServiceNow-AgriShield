"""Verifies that ServiceNow really approved a drone mission.

The Drone Management System never trusts an approval flag in a request body.
Before creating a mission it asks ServiceNow (with its own credentials) for the
authorization record of the ServiceNow mission number, and checks that:

* the approval status is APPROVED,
* the weather safety check passed,
* the farm and drone match the mission request.

Any failure, including ServiceNow being unreachable or the integration not
being configured, refuses the mission (fail closed).

The ServiceNow side of this contract (``GET .../missions/{number}/authorization``)
is delivered in Phase 4; until then mission requests are refused with 503.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from services.drone_service.app.services.integration_logging import attempt_logger
from shared.integrations.servicenow import ServiceNowClient
from shared.utilities.errors import ApiError


@dataclass(frozen=True)
class VerifiedApproval:
    mission_number: str
    approved_by: str
    approved_at: str


class ApprovalVerifier(Protocol):
    def verify(
        self, db: Session, mission_number: str, farm_id: str, drone_id: str, correlation_id: str | None
    ) -> VerifiedApproval: ...


class ServiceNowApprovalVerifier:
    def __init__(self, client: ServiceNowClient) -> None:
        self.client = client

    def verify(
        self, db: Session, mission_number: str, farm_id: str, drone_id: str, correlation_id: str | None
    ) -> VerifiedApproval:
        result = self.client.get_mission_authorization(
            mission_number, correlation_id, on_attempt=attempt_logger(db)
        )
        db.commit()  # persist the integration log entries
        if result.not_configured:
            raise ApiError(
                503,
                "APPROVAL_VERIFICATION_UNAVAILABLE",
                "Mission approval cannot be verified because the ServiceNow mission authorization "
                "integration is not configured. The mission was not created.",
            )
        if not result.success:
            if result.status_code == 404:
                raise ApiError(403, "MISSION_NOT_AUTHORIZED", f"ServiceNow has no authorization record for {mission_number}.")
            raise ApiError(
                503,
                "APPROVAL_VERIFICATION_UNAVAILABLE",
                f"Mission approval could not be verified with ServiceNow ({result.error}). The mission was not created.",
            )

        auth = result.result
        problems = []
        if str(auth.get("approval_status", "")).upper() != "APPROVED":
            problems.append(f"approval status is {auth.get('approval_status') or 'missing'}")
        if str(auth.get("weather_check", "")).upper() != "PASSED":
            problems.append(f"weather safety check is {auth.get('weather_check') or 'missing'}")
        if auth.get("farm_id") != farm_id:
            problems.append("farm does not match the approved mission")
        if auth.get("drone_id") != drone_id:
            problems.append("drone does not match the approved mission")
        if not auth.get("approved_by") or not auth.get("approved_at"):
            problems.append("approver or approval time is missing")
        if problems:
            raise ApiError(403, "MISSION_NOT_AUTHORIZED", f"Mission {mission_number} is not authorized: " + "; ".join(problems) + ".")
        return VerifiedApproval(
            mission_number=mission_number,
            approved_by=str(auth["approved_by"]),
            approved_at=str(auth["approved_at"]),
        )
