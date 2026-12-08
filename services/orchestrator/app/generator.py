"""Claude scenario generation (optional).

Claude turns a plain-language description into a *draft* scenario configuration of
simulated input data. The draft must pass exactly the same validation as the presets
and is only shown for review: nothing is activated until a person runs it. Claude
never approves, never launches missions and never computes derived values — the
systems' deterministic rules do.

Disabled until ``ANTHROPIC_API_KEY`` is set.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from services.orchestrator.app.scenario_config import ScenarioConfig
from shared.utilities.errors import ApiError

logger = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = """You design SIMULATED test scenarios for AgriShield, an agricultural operations demo.
Four simulated systems take part: Drone Management, IoT Monitoring, Weather Monitoring and
Resource Management. You produce INPUT DATA ONLY (farm, drone state, drone observation, sensor
readings, weather, inventory, officers). You never decide outcomes: threshold breaches, flight
suitability, stock shortfalls and mission eligibility are computed afterwards by each system's
deterministic rules, and every approval is made by a human in ServiceNow.

Return exactly one JSON object and nothing else, matching the shape of this example:

{example}

Rules:
- scenario_key: UPPER_SNAKE_CASE, 3-40 characters. source must be "CLAUDE".
- IDs: farm_id FARM-<3-6 digits>, drone_id DRONE-<3-6 digits>, sensor_id SENSOR-<3-6 digits>,
  resource_id RES-<A-Z/0-9/->, officer_id OFF-<3-6 digits>. To reuse demo assets keep FARM-101
  (DRONE-001, SENSOR-205/206, RES-*-101, OFF-101/102) or FARM-102 (DRONE-201, SENSOR-301,
  RES-*-102, OFF-201) together; for a new farm use new IDs for everything.
- observation.kind is "SURVEY" (no anomaly fields) or "ANOMALY" (anomaly_type, confidence 0-1,
  affected_area_acres <= farm total_area_acres). anomaly_type is one of POSSIBLE_CROP_DISEASE,
  POSSIBLE_INSECT_INFESTATION, POSSIBLE_PEST_DAMAGE, POSSIBLE_NUTRIENT_DEFICIENCY,
  POSSIBLE_WATER_STRESS, POSSIBLE_WEED_INFESTATION, UNKNOWN.
- Sensor readings: SOIL_MOISTURE % (0-100), TEMPERATURE C (-20-60), HUMIDITY % (0-100),
  WATER_LEVEL % (0-100).
- Weather condition is one of CLEAR, PARTLY_CLOUDY, CLOUDY, LIGHT_RAIN, POSSIBLE_HEAVY_RAIN,
  HEAVY_RAIN, THUNDERSTORM, STRONG_WIND, FOG.
- Drone availability: AVAILABLE, ASSIGNED, IN_FLIGHT, CHARGING, OFFLINE; maintenance_status:
  OPERATIONAL, MAINTENANCE_DUE, IN_MAINTENANCE.
- Inventory category: TREATMENT_SUPPLY, EQUIPMENT or FERTILIZER. Treatments list the anomaly
  types they treat and an application_rate_per_acre.
- Mark people's names "(simulated)". Keep values realistic for South Indian paddy farming unless
  the description says otherwise. expected_outcome lists what the scenario is meant to show.
"""


@dataclass
class GenerationResult:
    config: dict[str, Any] | None
    valid: bool
    errors: list[dict[str, str]] = field(default_factory=list)
    model: str | None = None
    attempts: int = 0
    notes: list[str] = field(default_factory=list)


def _extract_json(text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in the response")
    return json.loads(match.group(0))


def validation_errors(exc: ValidationError) -> list[dict[str, str]]:
    return [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]


class ClaudeScenarioGenerator:
    def __init__(self, api_key: str, model: str, example: dict[str, Any], client: Any = None) -> None:
        self.model = model
        self.example = example
        self._api_key = api_key
        self._client = client

    def _anthropic(self):
        if self._client is None:
            import anthropic  # imported lazily: only needed when generation is configured

            self._client = anthropic.Anthropic(api_key=self._api_key)
        return self._client

    def _ask(self, messages: list[dict[str, Any]]) -> str:
        import anthropic

        try:
            response = self._anthropic().beta.messages.create(
                model=self.model,
                max_tokens=16000,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                output_config={"effort": "medium"},
                system=SYSTEM_PROMPT.format(example=json.dumps(self.example, indent=2)),
                messages=messages,
            )
        except anthropic.AuthenticationError:
            raise ApiError(502, "CLAUDE_AUTH_FAILED", "Claude rejected the API key.")
        except anthropic.RateLimitError:
            raise ApiError(503, "CLAUDE_RATE_LIMITED", "Claude is rate limited; try again shortly.")
        except anthropic.APIStatusError as exc:
            raise ApiError(502, "CLAUDE_ERROR", f"Claude API error {exc.status_code}.")
        except anthropic.APIConnectionError:
            raise ApiError(503, "CLAUDE_UNREACHABLE", "Cannot reach the Claude API.")
        if response.stop_reason == "refusal":
            raise ApiError(422, "CLAUDE_REFUSED", "Claude declined to generate this scenario.")
        if response.stop_reason == "max_tokens":
            raise ApiError(502, "CLAUDE_TRUNCATED", "Claude's answer was cut off.")
        return "".join(b.text for b in response.content if b.type == "text")

    def generate(self, description: str) -> GenerationResult:
        messages: list[dict[str, Any]] = [{"role": "user", "content": f"Design a scenario for: {description}"}]
        result = GenerationResult(config=None, valid=False, model=self.model)
        for attempt in (1, 2):  # one repair attempt with the validation errors
            result.attempts = attempt
            text = self._ask(messages)
            try:
                draft = _extract_json(text)
            except ValueError as exc:
                result.errors = [{"field": "", "message": f"Claude did not return valid JSON: {exc}"}]
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": "Return only the JSON object."}]
                continue
            draft["source"] = "CLAUDE"
            result.config = draft
            try:
                ScenarioConfig.model_validate(draft)
            except ValidationError as exc:
                result.errors = validation_errors(exc)
                messages += [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": "That configuration failed validation:\n" + json.dumps(result.errors, indent=2)
                     + "\nReturn the corrected JSON object only."},
                ]
                continue
            result.valid, result.errors = True, []
            return result
        result.notes.append("The draft still fails validation; edit it before running.")
        return result
