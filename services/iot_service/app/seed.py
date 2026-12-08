"""Load simulated sensors and baseline readings into an empty database."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from services.iot_service.app.logic import record_readings
from services.iot_service.app.models import Sensor
from shared.schemas.events import ReadingType
from shared.utilities.time import utc_now

logger = logging.getLogger(__name__)


def seed_sensors(session: Session, seed_file: str) -> int:
    path = Path(seed_file)
    if not path.is_file():
        logger.warning("Seed file %s not found; skipping seed.", seed_file)
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    inserted = 0
    for item in data.get("sensors", []):
        if session.get(Sensor, item["sensor_id"]) is not None:
            continue
        baseline = item.pop("baseline_readings", {})
        sensor = Sensor(measures_json=json.dumps(item.pop("measures")), is_simulated=True, **item)
        session.add(sensor)
        session.flush()
        if baseline:
            record_readings(session, sensor, {ReadingType(k): v for k, v in baseline.items()}, utc_now(), None)
        inserted += 1
    session.commit()
    if inserted:
        logger.info("Seeded %d simulated sensor(s) from %s", inserted, seed_file)
    return inserted
