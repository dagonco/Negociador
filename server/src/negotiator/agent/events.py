"""How the agent's steps are read from OpenCode's JSON output.

OpenCode (`run --format json`) prints one JSON event per line. The agent is told to write one short
sentence before each action; those `text` events are the live steps.
"""

import json
import logging

from negotiator.events import AgentFailure, AgentStep

log = logging.getLogger(__name__)


def parse_opencode_line(line: str) -> AgentStep | AgentFailure | None:
    """Translate one line of OpenCode output. Lines that are not for the holder give None."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None
    match event.get("type"):
        case "text":
            text = event.get("part", {}).get("text", "").strip()
            return AgentStep(text) if text else None
        case "error":
            log.warning("OpenCode error: %s", event.get("error"))
            return AgentFailure()
        case _:
            return None
