import json

from negotiator.agent.events import parse_opencode_line
from negotiator.events import AgentFailure, AgentStep


def line(event: dict) -> str:
    return json.dumps(event) + "\n"


def test_agent_text_becomes_a_step():
    event = {"type": "text", "part": {"type": "text", "text": " Leo tu contrato de luz. "}}

    assert parse_opencode_line(line(event)) == AgentStep("Leo tu contrato de luz.")


def test_tool_calls_and_bookkeeping_are_not_steps():
    for event_type in ("step_start", "tool_use", "step_finish"):
        assert parse_opencode_line(line({"type": event_type, "part": {}})) is None


def test_empty_text_is_not_a_step():
    assert parse_opencode_line(line({"type": "text", "part": {"text": "  "}})) is None


def test_opencode_error_becomes_a_friendly_failure():
    event = {"type": "error", "error": {"type": "provider.no-route", "message": "Model unavailable"}}

    assert parse_opencode_line(line(event)) == AgentFailure()


def test_garbage_is_ignored():
    assert parse_opencode_line("not json\n") is None
