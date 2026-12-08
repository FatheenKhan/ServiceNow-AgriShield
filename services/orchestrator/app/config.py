"""Scenario Orchestrator configuration (``ORCHESTRATOR_*`` environment variables)."""

from __future__ import annotations

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_NAME = "scenario-orchestrator"


class OrchestratorSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORCHESTRATOR_", env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = "sqlite:///./data/orchestrator.db"
    presets_dir: str = "services/orchestrator/presets"
    ui_dist_dir: str = "ui/dist"
    # Key the orchestrator presents to all four simulated systems (same variable they read).
    systems_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="AGRISHIELD_ORCHESTRATOR_API_KEY")
    drone_url: str = "http://127.0.0.1:8001"
    iot_url: str = "http://127.0.0.1:8002"
    weather_url: str = "http://127.0.0.1:8003"
    resource_url: str = "http://127.0.0.1:8004"
    # Event delivery to ServiceNow happens inside these calls (with retries), so allow time.
    request_timeout_seconds: float = 60.0
    # Claude scenario generation: disabled until a key is configured.
    anthropic_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="ANTHROPIC_API_KEY")
    claude_model: str = "claude-opus-5-5"
    log_level: str = "INFO"

    def system_urls(self) -> dict[str, str]:
        return {
            "drone": self.drone_url.rstrip("/"),
            "iot": self.iot_url.rstrip("/"),
            "weather": self.weather_url.rstrip("/"),
            "resource": self.resource_url.rstrip("/"),
        }

    @property
    def claude_configured(self) -> bool:
        return bool(self.anthropic_api_key.get_secret_value())
