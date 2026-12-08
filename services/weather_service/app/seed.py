"""Load simulated baseline weather for the demonstration farms."""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from services.weather_service.app.models import CurrentWeather, ForecastPeriod
from shared.utilities.time import utc_now

logger = logging.getLogger(__name__)


def seed_weather(session: Session, seed_file: str) -> int:
    path = Path(seed_file)
    if not path.is_file():
        logger.warning("Seed file %s not found; skipping seed.", seed_file)
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    now = utc_now()
    inserted = 0
    for item in data.get("farms", []):
        if session.get(CurrentWeather, item["farm_id"]) is not None:
            continue
        forecast = item.pop("forecast", [])
        session.add(CurrentWeather(observed_at=now, is_simulated=True, **item))
        for period in forecast:
            starts = now + timedelta(hours=period.pop("starts_in_hours"))
            session.add(ForecastPeriod(farm_id=item["farm_id"], starts_at=starts, **period))
        inserted += 1
    session.commit()
    if inserted:
        logger.info("Seeded simulated weather for %d farm(s) from %s", inserted, seed_file)
    return inserted
