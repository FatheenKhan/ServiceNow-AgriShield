"""Drone Management service configuration (``DRONE_SERVICE_*`` environment variables)."""

from __future__ import annotations

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_NAME = "drone-management"
SOURCE_SYSTEM = "DRONE_MANAGEMENT"


class DroneServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DRONE_SERVICE_", env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = "sqlite:///./data/drone_service.db"
    # Key used by operators / Postman / the simulated drone fleet.
    api_key: SecretStr = SecretStr("")
    # Key used by ServiceNow when it calls this service (for example to request missions).
    servicenow_client_api_key: SecretStr = SecretStr("")
    # Key the Scenario Orchestrator uses for every simulated system (shared variable).
    orchestrator_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="AGRISHIELD_ORCHESTRATOR_API_KEY")
    # Demonstration operating limit: drones below this battery level are not eligible for missions.
    min_mission_battery_percent: int = Field(default=40, ge=0, le=100)
    seed_on_startup: bool = True
    seed_file: str = "database/seed_data/drone_service.json"
    log_level: str = "INFO"
