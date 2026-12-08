from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.iot_service.app.config import SOURCE_SYSTEM
from services.iot_service.app.logic import (
    find_alert_reading,
    get_sensor,
    latest_summary,
    reading_response,
    record_readings,
    sensor_response,
)
from services.iot_service.app.models import IntegrationLog, PublishedEvent, ScenarioRun, Sensor
from services.iot_service.app.schemas import (
    AlertRequest,
    LatestReadingsResponse,
    ReadingBatchRequest,
    ReadingBatchResponse,
    SensorListResponse,
    SensorResponse,
    ThresholdResponse,
)
from shared.integrations.event_publishing import EventTables, publish_domain_event
from shared.integrations.outbox_routes import publish_response
from shared.integrations.servicenow import ServiceNowClient
from shared.schemas.events import EventType, SensorThresholdData, SourceSystem
from shared.schemas.outbox import PublishedEventResponse
from shared.service_app import get_servicenow_client, require_any_client, require_operator, require_servicenow_or_operator
from shared.utilities.correlation import get_correlation_id
from shared.utilities.database import get_db
from shared.utilities.errors import ApiError
from shared.utilities.ids import FARM_ID_PATTERN
from shared.utilities.time import to_iso_utc, utc_now

router = APIRouter(prefix="/api/v1")
TABLES = EventTables(PublishedEvent, IntegrationLog, ScenarioRun)


def thresholds(request: Request):
    return request.app.state.thresholds


@router.get("/sensors", response_model=SensorListResponse, tags=["Sensors"], summary="List simulated sensors")
def list_sensors(
    farm_id: str | None = Query(default=None, pattern=FARM_ID_PATTERN),
    db: Session = Depends(get_db),
    _client=Depends(require_any_client),
) -> SensorListResponse:
    query = select(Sensor).order_by(Sensor.sensor_id)
    if farm_id:
        query = query.where(Sensor.farm_id == farm_id)
    sensors = [sensor_response(s) for s in db.scalars(query)]
    return SensorListResponse(count=len(sensors), sensors=sensors)


@router.get("/sensors/{sensor_id}", response_model=SensorResponse, tags=["Sensors"], summary="One sensor")
def get_one_sensor(sensor_id: str, db: Session = Depends(get_db), _client=Depends(require_any_client)) -> SensorResponse:
    return sensor_response(get_sensor(db, sensor_id))


@router.get("/thresholds", response_model=list[ThresholdResponse], tags=["Readings"], summary="Configured demonstration thresholds")
def list_thresholds(request: Request, _client=Depends(require_any_client)) -> list[ThresholdResponse]:
    return [ThresholdResponse(reading_type=t.reading_type, comparison=t.comparison, value=t.value, unit=t.unit) for t in thresholds(request).values()]


@router.post("/readings", response_model=ReadingBatchResponse, status_code=201, tags=["Readings"], summary="Record sensor readings (simulated device)")
def post_readings(
    body: ReadingBatchRequest,
    request: Request,
    db: Session = Depends(get_db),
    _client=Depends(require_operator),
) -> ReadingBatchResponse:
    sensor = get_sensor(db, body.sensor_id)
    rows = record_readings(db, sensor, {r.reading_type: r.value for r in body.readings}, body.recorded_at or utc_now(), None)
    db.commit()
    readings = [reading_response(r, thresholds(request)) for r in rows]
    return ReadingBatchResponse(
        sensor_id=sensor.sensor_id,
        farm_id=sensor.farm_id,
        readings=readings,
        breaches=[r for r in readings if r.threshold_breached],
    )


@router.get("/farms/{farm_id}/readings/latest", response_model=LatestReadingsResponse, tags=["Readings"], summary="Latest reading of each sensor and type for a farm")
def farm_latest_readings(
    request: Request,
    farm_id: str = Path(pattern=FARM_ID_PATTERN),
    db: Session = Depends(get_db),
    _client=Depends(require_any_client),
) -> LatestReadingsResponse:
    return LatestReadingsResponse(**latest_summary(db, farm_id, thresholds(request)))


@router.post("/alerts", response_model=PublishedEventResponse, status_code=201, tags=["Alerts"], summary="Send a threshold-breach alert to ServiceNow")
def raise_alert(
    body: AlertRequest,
    request: Request,
    db: Session = Depends(get_db),
    client: ServiceNowClient = Depends(get_servicenow_client),
    _client=Depends(require_servicenow_or_operator),
) -> JSONResponse:
    reading = find_alert_reading(db, body.farm_id, body.reading_id, body.reading_type)
    evaluated = reading_response(reading, thresholds(request))
    if not evaluated.threshold_breached:
        raise ApiError(
            409,
            "NO_THRESHOLD_BREACH",
            f"{reading.reading_type} reading {reading.value:g}{reading.unit} on {reading.sensor_id} is within the configured threshold.",
        )
    data = SensorThresholdData(
        sensor_id=reading.sensor_id,
        reading_type=evaluated.reading_type,
        value=reading.value,
        unit=reading.unit,
        threshold=evaluated.threshold,
        comparison=evaluated.comparison,
        recorded_at=to_iso_utc(reading.recorded_at),
    )
    outcome = publish_domain_event(
        db,
        client,
        TABLES,
        source_system=SourceSystem(SOURCE_SYSTEM),
        event_type=EventType.SENSOR_THRESHOLD_BREACHED,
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
