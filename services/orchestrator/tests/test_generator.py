"""Claude generator logic with a fake client (no API key or network needed)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from services.orchestrator.app.generator import FALLBACK_BETA, ClaudeScenarioGenerator
from shared.utilities.errors import ApiError

PRESET = json.loads((Path(__file__).resolve().parents[1] / "presets/02_insect_infestation.json").read_text())


class FakeMessages:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text, stop = self.replies.pop(0)
        return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])


def generator(replies):
    messages = FakeMessages(replies)
    client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return ClaudeScenarioGenerator("unused", "claude-opus-5-5", PRESET, client=client), messages


def test_valid_draft_first_time():
    gen, messages = generator([(json.dumps(PRESET), "end_turn")])
    result = gen.generate("insect damage on a small paddy farm")
    assert result.valid and result.config["source"] == "CLAUDE" and result.attempts == 1
    call = messages.calls[0]
    assert call["model"] == "claude-opus-5-5" and call["betas"] == [FALLBACK_BETA] and call["fallbacks"] == "default"
    assert "INPUT DATA ONLY" in call["system"]


def test_invalid_draft_is_repaired_once():
    bad = dict(PRESET, observation={**PRESET["observation"], "affected_area_acres": 99})
    gen, messages = generator([(json.dumps(bad), "end_turn"), ("Here you go:\n" + json.dumps(PRESET), "end_turn")])
    result = gen.generate("insect damage")
    assert result.valid and result.attempts == 2
    assert "failed validation" in messages.calls[1]["messages"][-1]["content"]


def test_still_invalid_after_repair_is_returned_for_editing():
    bad = dict(PRESET, observation={**PRESET["observation"], "affected_area_acres": 99})
    gen, _ = generator([(json.dumps(bad), "end_turn"), (json.dumps(bad), "end_turn")])
    result = gen.generate("insect damage")
    assert not result.valid and result.errors and result.config is not None


def test_refusal_is_an_error_not_a_scenario():
    gen, _ = generator([("", "refusal")])
    with pytest.raises(ApiError) as exc:
        gen.generate("something")
    assert exc.value.code == "CLAUDE_REFUSED"
