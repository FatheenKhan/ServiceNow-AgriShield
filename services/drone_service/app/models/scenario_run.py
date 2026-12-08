from __future__ import annotations

from services.drone_service.app.database import Base
from shared.scenarios.framework import ScenarioRunMixin


class ScenarioRun(ScenarioRunMixin, Base):
    __tablename__ = "scenario_runs"
