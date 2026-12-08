"""Scenario adapter: sets a farm's simulated sensors and current readings for a run."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from services.iot_service.app.logic import latest_summary, record_readings
from services.iot_service.app.models import Reading, Sensor
from services.iot_service.app.schemas import IotScenarioState
from shared.utilities.errors import ApiError
from shared.utilities.time import to_iso_utc, utc_now


class IotScenarioAdapter:
    def __init__(self, thresholds) -> None:
        self.thresholds = thresholds

    def snapshot(self, db: Session, farm_id: str) -> dict[str, Any]:
        sensors = db.scalars(select(Sensor).where(Sensor.farm_id == farm_id)).all()
        return {
            "sensors": [
                {"sensor_id": s.sensor_id, "name": s.name, "field_zone": s.field_zone,
                 "measures_json": s.measures_json, "status": s.status, "is_simulated": s.is_simulated}
                for s in sensors
            ],
            "max_reading_id": db.scalar(select(func.max(Reading.id))) or 0,
        }

    def apply(self, db: Session, farm_id: str, state: IotScenarioState, scenario_id: str) -> dict[str, Any]:
        now = utc_now()
        for item in state.sensors:
            sensor = db.get(Sensor, item.sensor_id)
            if sensor is not None and sensor.farm_id != farm_id:
                raise ApiError(409, "SENSOR_FARM_CONFLICT", f"Sensor {item.sensor_id} belongs to {sensor.farm_id}.")
            measures = sorted({t.value for t in item.readings})
            if sensor is None:
                sensor = Sensor(sensor_id=item.sensor_id, farm_id=farm_id, name=item.name or f"Simulated station {item.sensor_id}",
                                field_zone=item.field_zone, measures_json=json.dumps(measures), status="ACTIVE", is_simulated=True)
                db.add(sensor)
            else:
                existing = set(json.loads(sensor.measures_json))
                sensor.measures_json = json.dumps(sorted(existing | set(measures)))
                sensor.status = "ACTIVE"
                if item.name:
                    sensor.name = item.name
                if item.field_zone:
                    sensor.field_zone = item.field_zone
            db.flush()
            record_readings(db, sensor, dict(item.readings), now, scenario_id)
        summary = latest_summary(db, farm_id, self.thresholds)
        return {
            "status": summary["status"],
            "recorded_at": to_iso_utc(now),
            "readings": [r.model_dump(mode="json") for r in summary["readings"]],
            "breaches": [r.model_dump(mode="json") for r in summary["breaches"]],
        }

    def restore(self, db: Session, farm_id: str, snapshot: dict[str, Any], scenario_id: str) -> None:
        # Readings recorded for this farm since activation belong to the run.
        db.execute(delete(Reading).where(Reading.farm_id == farm_id, Reading.id > snapshot["max_reading_id"]))
        before = {s["sensor_id"]: s for s in snapshot["sensors"]}
        for sensor in db.scalars(select(Sensor).where(Sensor.farm_id == farm_id)).all():
            saved = before.pop(sensor.sensor_id, None)
            if saved is None:
                has_history = db.scalar(select(func.count()).select_from(Reading).where(Reading.sensor_id == sensor.sensor_id))
                if has_history:
                    sensor.status = "OFFLINE"
                else:
                    db.delete(sensor)
                continue
            for key in ("name", "field_zone", "measures_json", "status", "is_simulated"):
                setattr(sensor, key, saved[key])
        for saved in before.values():
            db.add(Sensor(farm_id=farm_id, **saved))
        db.flush()
