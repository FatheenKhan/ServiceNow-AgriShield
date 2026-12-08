"""Resource Management service configuration (``RESOURCE_SERVICE_*`` environment variables)."""

from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from shared.service_app import BaseServiceSettings

SERVICE_NAME = "resource-management"
SOURCE_SYSTEM = "RESOURCE_MANAGEMENT"


class ResourceServiceSettings(BaseServiceSettings):
    model_config = SettingsConfigDict(env_prefix="RESOURCE_SERVICE_", env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = "sqlite:///./data/resource_service.db"
    seed_file: str = "database/seed_data/resource_service.json"
