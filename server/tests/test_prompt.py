"""The agent's instructions: a text goal has one general prompt, a form keeps the one of its service."""

import json
import re
from types import SimpleNamespace

import pytest

from negotiator import seed
from negotiator.agent.prompt import build_prompt
from negotiator.protocol import NegotiationKind

SENTENCE = "bájame la luz y quítame la tele"
PLACEHOLDER = re.compile(r"\{(request|text|summary|wishes|[a-z_]+_(fields|rule|guides))\}")


def text_prompt() -> str:
    return build_prompt(SimpleNamespace(service=None, wishes=None, text=SENTENCE))


def form_prompt(service: NegotiationKind) -> str:
    wishes = seed.build_market().current_wishes(service)
    return build_prompt(SimpleNamespace(service=service, wishes=wishes, text=None))


def test_the_text_prompt_has_the_sentence_and_no_service_of_its_own():
    prompt = text_prompt()

    assert f'"{SENTENCE}"' in prompt
    for intro in ("a telecom customer", "a natural gas customer", "an electricity customer", "an electricity and natural gas customer"):
        assert intro not in prompt
    assert not PLACEHOLDER.search(prompt)


def test_the_text_prompt_tells_the_agent_to_choose_one_service_from_the_current_services():
    prompt = text_prompt()

    assert "`get_current_services`" in prompt
    for word in ("móvil", "fibra", "luz", "potencia", "gas", "calefacción"):
        assert word in prompt
    for service in ("telecom", "electricity", "gas", "energy"):
        assert f"`{service}`" in prompt


def test_the_text_prompt_forbids_asking_for_offers_when_no_service_or_two_are_named():
    prompt = text_prompt()

    assert "must NOT call `request_offers`" in prompt
    assert "two different services" in prompt
    assert "electricity and gas together" in prompt


def test_the_text_prompt_keeps_the_phone_steps_and_the_per_service_rules():
    prompt = text_prompt()

    assert "write exactly one sentence in Spanish" in prompt
    assert "`combination_id`" in prompt  # energy proposes a combination
    assert "`max_monthly_eur`" in prompt  # telecom wishes
    assert "`adjust_power`" in prompt  # electricity wishes
    assert "TUR" in prompt  # gas wishes


@pytest.mark.parametrize(
    ("service", "intro"),
    [
        (NegotiationKind.TELECOM, "a telecom customer"),
        (NegotiationKind.ELECTRICITY, "an electricity customer"),
        (NegotiationKind.GAS, "a natural gas customer"),
        (NegotiationKind.ENERGY, "an electricity and natural gas customer"),
    ],
)
def test_a_form_prompt_is_the_one_of_its_service_with_the_final_wishes(service, intro):
    prompt = form_prompt(service)
    wishes = seed.build_market().current_wishes(service)

    assert intro in prompt
    assert json.dumps(wishes.model_dump()) in prompt
    assert wishes.summary() in prompt
    assert "must NOT call `request_offers`" not in prompt
    assert not PLACEHOLDER.search(prompt)


def test_every_prompt_that_reads_electricity_wishes_explains_the_consumption_window():
    prompts = [text_prompt(), form_prompt(NegotiationKind.ELECTRICITY), form_prompt(NegotiationKind.ENERGY)]

    for prompt in prompts:
        assert "`consumption_months`" in prompt and "1 to 12" in prompt
    assert "evalúa los tres últimos meses" in text_prompt()
    assert "desde que compré el segundo coche" in text_prompt()
    assert "`consumption_months`" not in form_prompt(NegotiationKind.GAS)  # gas always uses 12 months


def test_a_number_of_months_the_holder_says_wins_over_the_recent_change():
    # "me he comprado un par de coches hace 2 meses, ... esos dos meses" was sent as 3 (the recent change).
    for prompt in (text_prompt(), form_prompt(NegotiationKind.ELECTRICITY), form_prompt(NegotiationKind.ENERGY)):
        assert "A number of months the holder says always wins" in prompt
        assert '"hace 2 meses" is 2' in prompt
        assert "only when the holder mentions the change without saying how many months" in prompt


def test_the_why_rule_mentions_the_window_when_it_is_not_twelve_months():
    for prompt in (text_prompt(), form_prompt(NegotiationKind.ELECTRICITY), form_prompt(NegotiationKind.ENERGY)):
        assert "con tu consumo de los últimos 3 meses, proyectado a un año" in prompt
