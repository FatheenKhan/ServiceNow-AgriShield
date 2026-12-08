from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.weather_service.app.models import CurrentWeather, ForecastPeriod
from services.weather_service.app.rules import Assessment, FlightLimits, WeatherCondition, assess, combine
from services.weather_service.app.schemas import CurrentWeatherResponse, ForecastPeriodResponse
from shared.utilities.errors import ApiError
from shared.utilities.time import ensure_utc, utc_now


def get_current(db: Session, farm_id: str) -> CurrentWeather:
    current = db.get(CurrentWeather, farm_id)
    if current is None:
        raise ApiError(404, "FARM_WEATHER_NOT_FOUND", f"No simulated weather station data for {farm_id}.")
    return current


def forecast_periods(db: Session, farm_id: str) -> list[ForecastPeriod]:
    return list(db.scalars(select(ForecastPeriod).where(ForecastPeriod.farm_id == farm_id).order_by(ForecastPeriod.starts_at)))


def assess_current(limits: FlightLimits, c: CurrentWeather) -> Assessment:
    return assess(limits, c.condition, c.wind_speed_kmph, c.rainfall_probability_pct, c.temperature_c, "Current")


def assess_period(limits: FlightLimits, p: ForecastPeriod) -> Assessment:
    hours = max(0, round((ensure_utc(p.starts_at) - utc_now()).total_seconds() / 3600))
    label = f"Forecast +{hours}h"
    return assess(limits, p.condition, p.wind_speed_kmph, p.rainfall_probability_pct, p.temperature_c, label)


def flight_assessment(db: Session, limits: FlightLimits, farm_id: str, window_hours: int) -> tuple[CurrentWeather, Assessment]:
    current = get_current(db, farm_id)
    now = utc_now().timestamp()
    horizon = now + window_hours * 3600
    within = [
        p for p in forecast_periods(db, farm_id)
        if ensure_utc(p.starts_at).timestamp() <= horizon and ensure_utc(p.starts_at).timestamp() + p.duration_hours * 3600 > now
    ]
    return current, combine([assess_current(limits, current)] + [assess_period(limits, p) for p in within])


def current_response(limits: FlightLimits, c: CurrentWeather, suitability=None) -> CurrentWeatherResponse:
    return CurrentWeatherResponse(
        farm_id=c.farm_id,
        location_name=c.location_name,
        condition=WeatherCondition(c.condition),
        temperature_c=c.temperature_c,
        humidity_pct=c.humidity_pct,
        wind_speed_kmph=c.wind_speed_kmph,
        rainfall_probability_pct=c.rainfall_probability_pct,
        observed_at=c.observed_at,
        flight_suitability=suitability or assess_current(limits, c).suitability,
        scenario_id=c.scenario_id,
    )


def period_response(limits: FlightLimits, p: ForecastPeriod) -> ForecastPeriodResponse:
    return ForecastPeriodResponse(
        starts_at=p.starts_at,
        duration_hours=p.duration_hours,
        condition=WeatherCondition(p.condition),
        temperature_c=p.temperature_c,
        wind_speed_kmph=p.wind_speed_kmph,
        rainfall_probability_pct=p.rainfall_probability_pct,
        flight_suitability=assess_period(limits, p).suitability,
    )
