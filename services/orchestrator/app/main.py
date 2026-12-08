"""AgriShield Scenario Orchestrator — FastAPI application factory.

Serves the Scenario Control Centre UI (``ui/dist``) and its API on one port.
Run from the repository root::

    uvicorn services.orchestrator.app.main:create_app --factory --host 127.0.0.1 --port 8000

Keep it on 127.0.0.1: only the four simulated systems are exposed through the tunnel.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from services.orchestrator.app.config import SERVICE_NAME, OrchestratorSettings
from services.orchestrator.app.generator import ClaudeScenarioGenerator
from services.orchestrator.app.models import Base, RunRecord
from services.orchestrator.app.routes import router
from services.orchestrator.app.runner import execute_run, reset_run
from services.orchestrator.app.scenario_config import ScenarioConfig
from services.orchestrator.app.systems import SystemsClient
from shared.utilities.correlation import CorrelationIdMiddleware
from shared.utilities.database import build_engine, build_session_factory
from shared.utilities.errors import register_exception_handlers
from shared.utilities.logging import configure_logging

logger = logging.getLogger(__name__)


def load_presets(directory: str) -> list[dict]:
    presets = []
    for path in sorted(Path(directory).glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        ScenarioConfig.model_validate(data)  # a broken preset must fail loudly at startup
        presets.append(data)
    return presets


def create_app(
    settings: OrchestratorSettings | None = None,
    systems_transport: httpx.BaseTransport | None = None,
    generator=None,
) -> FastAPI:
    settings = settings or OrchestratorSettings()
    configure_logging(SERVICE_NAME, settings.log_level)
    app = FastAPI(title="AgriShield Scenario Orchestrator", version="1.0.0",
                  description="Coordinates simulated scenario runs across the four AgriShield systems.")
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)

    engine = build_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    presets = load_presets(settings.presets_dir)
    if not settings.systems_api_key.get_secret_value():
        logger.warning("AGRISHIELD_ORCHESTRATOR_API_KEY is not set; the four systems will reject scenario activation.")

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.presets = presets
    app.state.systems = SystemsClient(
        settings.system_urls(), settings.systems_api_key.get_secret_value(), settings.request_timeout_seconds, systems_transport
    )
    if generator is None and settings.claude_configured:
        generator = ClaudeScenarioGenerator(settings.anthropic_api_key.get_secret_value(), settings.claude_model, presets[1] if len(presets) > 1 else presets[0])
    app.state.generator = generator

    def execute(scenario_id: str) -> None:
        with session_factory() as db:
            run = db.get(RunRecord, scenario_id)
            if run is not None:
                execute_run(db, app.state.systems, run)

    def reset(scenario_id: str) -> None:
        with session_factory() as db:
            run = db.get(RunRecord, scenario_id)
            if run is not None:
                reset_run(db, app.state.systems, run)

    app.state.execute = execute
    app.state.reset = reset
    app.include_router(router)

    dist = Path(settings.ui_dist_dir)
    if (dist / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")
    else:
        logger.info("UI build not found at %s; serving the API only (run: cd ui && npm run build).", dist)
    return app
