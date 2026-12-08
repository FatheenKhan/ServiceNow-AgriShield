"""IoT Monitoring service configuration (``IOT_SERVICE_*`` environment variables)."""

from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from shared.service_app import BaseServiceSettings

SERVICE_NAME = "iot-monitoring"
SOURCE_SYSTEM = "IOT_MONITORING"


class IotServiceSettings(BaseServiceSettings):
    model_config = SettingsConfigDict(env_prefix="IOT_SERVICE_", env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = "sqlite:///./data/iot_service.db"
    seed_file: str = "database/seed_data/iot_service.json"
    # Demonstration thresholds only (CLAUDE.md 5.2) — not agronomic recommendations.
    soil_moisture_min_pct: float = 25.0
    temperature_max_c: float = 38.0
    humidity_min_pct: float = 30.0
    water_level_min_pct: float = 20.0
