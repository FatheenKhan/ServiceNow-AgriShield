"""Weather Monitoring service configuration (``WEATHER_SERVICE_*`` environment variables)."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from shared.service_app import BaseServiceSettings

SERVICE_NAME = "weather-monitoring"
SOURCE_SYSTEM = "WEATHER_MONITORING"


class WeatherServiceSettings(BaseServiceSettings):
    model_config = SettingsConfigDict(env_prefix="WEATHER_SERVICE_", env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = "sqlite:///./data/weather_service.db"
    seed_file: str = "database/seed_data/weather_service.json"
    # Demonstration drone-flight limits (deterministic, configurable). Not aviation guidance.
    unsuitable_wind_kmph: float = Field(default=25.0, gt=0)
    marginal_wind_kmph: float = Field(default=18.0, gt=0)
    unsuitable_rain_pct: float = Field(default=60.0, ge=0, le=100)
    marginal_rain_pct: float = Field(default=40.0, ge=0, le=100)
    unsuitable_temperature_c: float = 45.0
    # Forecast periods starting within this window also count for flight suitability.
    flight_window_hours: int = Field(default=3, ge=0, le=48)
