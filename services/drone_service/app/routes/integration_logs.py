from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.drone_service.app.database import get_db
from services.drone_service.app.dependencies import require_any_client
from services.drone_service.app.models import IntegrationLog
from services.drone_service.app.schemas.integration_log import IntegrationLogListResponse, IntegrationLogResponse

router = APIRouter(prefix="/api/v1/integration-logs", tags=["Integration monitoring"])


@router.get("", response_model=IntegrationLogListResponse, summary="Outbound integration attempts (newest first)")
def list_logs(
    event_id: str | None = None,
    correlation_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    _client=Depends(require_any_client),
) -> IntegrationLogListResponse:
    query = select(IntegrationLog).order_by(IntegrationLog.id.desc()).limit(limit)
    if event_id:
        query = query.where(IntegrationLog.event_id == event_id)
    if correlation_id:
        query = query.where(IntegrationLog.correlation_id == correlation_id)
    logs = [IntegrationLogResponse.model_validate(row) for row in db.scalars(query)]
    return IntegrationLogListResponse(count=len(logs), logs=logs)
