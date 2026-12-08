from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from services.drone_service.app.config import SERVICE_NAME
from services.drone_service.app.database import get_db

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Service health (no authentication)")
def health(request: Request, db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    sn = request.app.state.servicenow_client.settings
    return {
        "status": "ok",
        "service": SERVICE_NAME,
        "simulated_system": True,
        "database": "ok",
        "servicenow_events_configured": sn.events_configured,
        "servicenow_mission_authorization_configured": sn.mission_authorization_configured,
    }
