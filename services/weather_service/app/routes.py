from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from services.weather_service.app.config import SOURCE_SYSTEM
from services.weather_service.app.logic import current_response, flight_assessment, forecast_periods, get_current, period_response
from services.weather_service.app.models import IntegrationLog, PublishedEvent, ScenarioRun
from services.weather_service.app.schemas import (
    CurrentWeatherResponse,
    FlightSuitabilityResponse,
    ForecastResponse,
    WeatherAlertRequest,
)
from shared.integrations.event_publishing import EventTables, publish_domain_event
from shared.integrations.outbox_routes import publish_response
from shared.integrations.servicenow import ServiceNowClient
from shared.schemas.events import EventType, FlightSuitability, SourceSystem, WeatherAlertData
from shared.schemas.outbox import PublishedEventResponse
from shared.service_app import get_servicenow_client, require_any_client, require_servicenow_or_operator
from shared.utilities.correlation import get_correlation_id
from shared.utilities.database import get_db
from shared.utilities.errors import ApiError
from shared.utilities.ids import FARM_ID_PATTERN

router = APIRouter(prefix="/api/v1")
TABLES = EventTables(PublishedEvent, IntegrationLog, ScenarioRun)
FARM = Path(pattern=FARM_ID_PATTERN)


def limits(request: Request):
    return request.app.state.flight_limits


def window(request: Request) -> int:
    return request.app.state.settings.flight_window_hours


@router.get("/farms/{farm_id}/current", response_model=CurrentWeatherResponse, tags=["Weather"], summary="Current simulated weather")
def current_weather(request: Request, farm_id: str = FARM, db: Session = Depends(get_db), _c=Depends(require_any_client)) -> CurrentWeatherResponse:
    return current_response(limits(request), get_current(db, farm_id))


@router.get("/farms/{farm_id}/forecast", response_model=ForecastResponse, tags=["Weather"], summary="Simulated forecast periods")
def forecast(request: Request, farm_id: str = FARM, db: Session = Depends(get_db), _c=Depends(require_any_client)) -> ForecastResponse:
    get_current(db, farm_id)
    return ForecastResponse(farm_id=farm_id, periods=[period_response(limits(request), p) for p in forecast_periods(db, farm_id)])


@router.get(
    "/flight-suitability/{farm_id}",
    response_model=FlightSuitabilityResponse,
    tags=["Flight suitability"],
    summary="Deterministic drone-flight suitability (current conditions and the near-term forecast)",
)
def flight_suitability(request: Request, farm_id: str = FARM, db: Session = Depends(get_db), _c=Depends(require_any_client)) -> FlightSuitabilityResponse:
    current, result = flight_assessment(db, limits(request), farm_id, window(request))
    return FlightSuitabilityResponse(
        farm_id=farm_id,
        flight_suitability=result.suitability,
        flight_permitted=result.suitability != FlightSuitability.UNSUITABLE,
        reasons=result.reasons,
        evaluated_window_hours=window(request),
        limits=limits(request).as_dict(),
        current=current_response(limits(request), current),
    )


@router.post("/alerts", response_model=PublishedEventResponse, status_code=201, tags=["Alerts"], summary="Send a weather alert to ServiceNow")
def weather_alert(
    body: WeatherAlertRequest,
    request: Request,
    db: Session = Depends(get_db),
    client: ServiceNowClient = Depends(get_servicenow_client),
    _c=Depends(require_servicenow_or_operator),
) -> JSONResponse:
    current, result = flight_assessment(db, limits(request), body.farm_id, window(request))
    if result.suitability == FlightSuitability.SUITABLE:
        raise ApiError(409, "NO_ADVERSE_WEATHER", f"Conditions at {body.farm_id} are suitable for flight; there is nothing to alert.")
    data = WeatherAlertData(
        condition=current.condition,
        temperature_c=current.temperature_c,
        wind_speed_kmph=current.wind_speed_kmph,
        rainfall_probability_pct=current.rainfall_probability_pct,
        flight_suitability=result.suitability,
        reasons=result.reasons[:10],
    )
    outcome = publish_domain_event(
        db,
        client,
        TABLES,
        source_system=SourceSystem(SOURCE_SYSTEM),
        event_type=EventType.WEATHER_ALERT,
        farm_id=body.farm_id,
        data=data.model_dump(mode="json"),
        request_payload=body.model_dump(mode="json", exclude_none=True),
        event_id=body.event_id,
        occurred_at=body.occurred_at,
        scenario_id=body.scenario_id,
        correlation_id=body.correlation_id,
        header_correlation_id=get_correlation_id(),
    )
    return publish_response(outcome, client)
