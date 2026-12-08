"""IoT Monitoring business logic: sensors, readings, threshold evaluation, alerts."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.iot_service.app.models import Reading, Sensor
from services.iot_service.app.rules import UNITS, Threshold
from services.iot_service.app.schemas import ReadingResponse, SensorResponse
from shared.schemas.events import ReadingType
from shared.utilities.errors import ApiError


def sensor_response(sensor: Sensor) -> SensorResponse:
    return SensorResponse(
        sensor_id=sensor.sensor_id,
        farm_id=sensor.farm_id,
        name=sensor.name,
        field_zone=sensor.field_zone,
        measures=[ReadingType(m) for m in json.loads(sensor.measures_json)],
        status=sensor.status,
        is_simulated=sensor.is_simulated,
    )


def get_sensor(db: Session, sensor_id: str) -> Sensor:
    sensor = db.get(Sensor, sensor_id)
    if sensor is None:
        raise ApiError(404, "SENSOR_NOT_FOUND", f"Sensor {sensor_id} was not found.")
    return sensor


def reading_response(reading: Reading, thresholds: dict[ReadingType, Threshold]) -> ReadingResponse:
    threshold = thresholds[ReadingType(reading.reading_type)]
    return ReadingResponse(
        reading_id=reading.id,
        sensor_id=reading.sensor_id,
        farm_id=reading.farm_id,
        reading_type=ReadingType(reading.reading_type),
        value=reading.value,
        unit=reading.unit,
        recorded_at=reading.recorded_at,
        scenario_id=reading.scenario_id,
        threshold=threshold.value,
        comparison=threshold.comparison,
        threshold_breached=threshold.breached(reading.value),
    )


def record_readings(
    db: Session, sensor: Sensor, values: dict[ReadingType, float], recorded_at: datetime, scenario_id: str | None
) -> list[Reading]:
    if sensor.status != "ACTIVE":
        raise ApiError(409, "SENSOR_INACTIVE", f"Sensor {sensor.sensor_id} is {sensor.status}.")
    measures = set(json.loads(sensor.measures_json))
    unsupported = [t.value for t in values if t.value not in measures]
    if unsupported:
        raise ApiError(400, "READING_TYPE_NOT_SUPPORTED", f"Sensor {sensor.sensor_id} does not measure {', '.join(unsupported)}.")
    rows = []
    for reading_type, value in values.items():
        row = Reading(
            sensor_id=sensor.sensor_id,
            farm_id=sensor.farm_id,
            reading_type=reading_type.value,
            value=float(value),
            unit=UNITS[reading_type],
            recorded_at=recorded_at,
            scenario_id=scenario_id,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def latest_readings(db: Session, farm_id: str) -> list[Reading]:
    """Latest reading per (sensor, reading type) for the farm's active sensors."""
    newest = (
        select(func.max(Reading.id))
        .join(Sensor, Sensor.sensor_id == Reading.sensor_id)
        .where(Reading.farm_id == farm_id, Sensor.farm_id == farm_id)
        .group_by(Reading.sensor_id, Reading.reading_type)
    )
    rows = db.scalars(select(Reading).where(Reading.id.in_(newest)).order_by(Reading.sensor_id, Reading.reading_type))
    return list(rows)


def latest_summary(db: Session, farm_id: str, thresholds: dict[ReadingType, Threshold]) -> dict[str, Any]:
    readings = [reading_response(r, thresholds) for r in latest_readings(db, farm_id)]
    breaches = [r for r in readings if r.threshold_breached]
    sensor_count = db.scalar(select(func.count()).select_from(Sensor).where(Sensor.farm_id == farm_id)) or 0
    status = "NO_DATA" if not readings else ("THRESHOLD_BREACHED" if breaches else "NORMAL")
    return {"farm_id": farm_id, "sensor_count": sensor_count, "readings": readings, "breaches": breaches, "status": status}


def find_alert_reading(db: Session, farm_id: str, reading_id: int | None, reading_type: ReadingType | None) -> Reading:
    if reading_id is not None:
        reading = db.get(Reading, reading_id)
        if reading is None or reading.farm_id != farm_id:
            raise ApiError(404, "READING_NOT_FOUND", f"Reading {reading_id} was not found for {farm_id}.")
        return reading
    candidates = [r for r in latest_readings(db, farm_id) if r.reading_type == reading_type.value]
    if not candidates:
        raise ApiError(404, "READING_NOT_FOUND", f"No {reading_type.value} reading for {farm_id}.")
    return max(candidates, key=lambda r: r.id)
