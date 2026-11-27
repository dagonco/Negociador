"""The agent's instructions, according to the mode of the goal.

A form (final wishes) has one template per service. Free text has one general template: the agent chooses the
service from the sentence, so it carries the service-specific parts (the fields of the wishes, how to write the
`why`) of every service, which the per-service templates share.
"""

import json
from pathlib import Path
from typing import Protocol

from negotiator.protocol import NegotiationKind
from negotiator.wishes import Wishes

PROMPTS_DIR = Path(__file__).parent / "prompts"
PARTS_DIR = PROMPTS_DIR / "parts"


class PromptSource(Protocol):
    service: NegotiationKind | None
    wishes: Wishes | None
    text: str | None


def read_part(service: NegotiationKind, part: str) -> str:
    return (PARTS_DIR / f"{service}_{part}.md").read_text().rstrip("\n")


def build_prompt(run: PromptSource) -> str:
    if run.text is not None:
        request = (PROMPTS_DIR / "request_text.md").read_text().replace("{text}", run.text)
        template = (PROMPTS_DIR / "text.md").read_text()
        for part in ("wishes", "why"):
            guides = "\n\n".join(f"For `{service}`:\n\n{read_part(service, part)}" for service in NegotiationKind)
            template = template.replace(f"{{{part}_guides}}", guides)
        return template.replace("{request}", request)
    assert run.service is not None and run.wishes is not None
    request = (PROMPTS_DIR / "request_form.md").read_text()
    request = request.replace("{summary}", run.wishes.summary())
    request = request.replace("{wishes}", json.dumps(run.wishes.model_dump()))
    template = (PROMPTS_DIR / f"{run.service}.md").read_text()
    template = template.replace("{wishes_fields}", read_part(run.service, "wishes"))
    template = template.replace("{why_rule}", read_part(run.service, "why"))
    return template.replace("{request}", request)
