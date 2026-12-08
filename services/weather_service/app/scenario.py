"""Scenario adapter: sets a farm's simulated current weather and forecast for a run."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from services.weather_service.app.logic import flight_assessment, forecast_periods
from services.weather_service.app.models import CurrentWeather, ForecastPeriod
from services.weather_service.app.rules import FlightLimits
from services.weather_service.app.schemas import WeatherScenarioState
from shared.utilities.time import ensure_utc, to_iso_utc, utc_now

CURRENT_FIELDS = ("location_name", "condition", "temperature_c", "humidity_pct", "wind_speed_kmph", "rainfall_probability_pct", "scenario_id", "is_simulated")
PERIOD_FIELDS = ("duration_hours", "condition", "temperature_c", "wind_speed_kmph", "rainfall_probability_pct", "scenario_id")


class WeatherScenarioAdapter:
    def __init__(self, limits: FlightLimits, window_hours: int) -> None:
        self.limits = limits
        self.window_hours = window_hours

    def snapshot(self, db: Session, farm_id: str) -> dict[str, Any]:
        current = db.get(CurrentWeather, farm_id)
        return {
            "current": None if current is None else {
                **{k: getattr(current, k) for k in CURRENT_FIELDS}, "observed_at": to_iso_utc(current.observed_at)
            },
            "forecast": [
                {**{k: getattr(p, k) for k in PERIOD_FIELDS}, "starts_at": to_iso_utc(p.starts_at)}
                for p in forecast_periods(db, farm_id)
            ],
        }

    def apply(self, db: Session, farm_id: str, state: WeatherScenarioState, scenario_id: str) -> dict[str, Any]:
        now = utc_now()
        values = state.current.model_dump(mode="json")
        current = db.get(CurrentWeather, farm_id)
        if current is None:
            current = CurrentWeather(farm_id=farm_id)
            db.add(current)
        for key, value in values.items():
            if key == "location_name" and value is None:
                continue
            setattr(current, key, value)
        current.observed_at = now
        current.scenario_id = scenario_id
        current.is_simulated = True
        db.execute(delete(ForecastPeriod).where(ForecastPeriod.farm_id == farm_id))
        for period in state.forecast:
            data = period.model_dump(mode="json")
            starts = now + timedelta(hours=data.pop("starts_in_hours"))
            db.add(ForecastPeriod(farm_id=farm_id, starts_at=starts, scenario_id=scenario_id, **data))
        db.flush()
        _, result = flight_assessment(db, self.limits, farm_id, self.window_hours)
        return {
            "condition": current.condition,
            "temperature_c": current.temperature_c,
            "wind_speed_kmph": current.wind_speed_kmph,
            "rainfall_probability_pct": current.rainfall_probability_pct,
            "forecast_periods": len(state.forecast),
            "flight_suitability": result.suitability.value,
            "reasons": result.reasons,
        }

    def restore(self, db: Session, farm_id: str, snapshot: dict[str, Any], scenario_id: str) -> None:
        from datetime import datetime

        current = db.get(CurrentWeather, farm_id)
        saved = snapshot["current"]
        if saved is None:
            if current is not None:
                db.delete(current)
        else:
            if current is None:
                current = CurrentWeather(farm_id=farm_id)
                db.add(current)
            for key in CURRENT_FIELDS:
                setattr(current, key, saved[key])
            current.observed_at = ensure_utc(datetime.fromisoformat(saved["observed_at"].replace("Z", "+00:00")))
        db.execute(delete(ForecastPeriod).where(ForecastPeriod.farm_id == farm_id))
        for p in snapshot["forecast"]:
            starts = ensure_utc(datetime.fromisoformat(p["starts_at"].replace("Z", "+00:00")))
            db.add(ForecastPeriod(farm_id=farm_id, starts_at=starts, **{k: p[k] for k in PERIOD_FIELDS}))
        db.flush()
