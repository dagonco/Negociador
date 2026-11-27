"""A free-text goal carries no service: the agent chooses it, and says so when the sentence names none or two."""

import asyncio
import os
import stat

import pytest

from negotiator import seed
from negotiator.agent.goals import GoalService, ServiceAlreadyFixed
from negotiator.agent.runner import OpenCodeRunner
from negotiator.events import AgentFailure, AgentStep, NegotiationStarted, Unclear
from negotiator.protocol import NegotiationKind

from conftest import market_events, market_events_of_type, phone_events, proposal_of, run_goal, run_text, start_text, text_line

UNCLEAR = {
    "type": "unclear",
    "message": "No sé qué servicio quieres negociar. Dime uno cada vez, por ejemplo «bájame la luz».",
}
ERROR = {"type": "error", "message": "El agente no ha podido terminar. Vuelve a intentarlo."}


@pytest.mark.parametrize("service", ["electricity", "gas", "telecom", "energy"])
def test_the_agent_chooses_the_service_of_a_text_goal(client, agent, service):
    agent.service = service

    events = run_text(client, "lo que sea")

    [understood] = [e for e in events if e["type"] == "wishes"]
    assert understood["service"] == service
    assert proposal_of(events)["service"] == service


def test_a_service_sent_along_with_the_text_is_ignored(client, agent):
    agent.service = "gas"

    events = run_text(client, "quiero más gas", service="telecom")

    [understood] = [e for e in events if e["type"] == "wishes"]
    assert understood["service"] == "gas"
    assert [n["service"] for n in market_events_of_type(client, "negotiation")] == [None, "gas"]


def test_a_service_that_makes_no_sense_sent_along_with_the_text_is_ignored_too(client, agent):
    agent.service = "electricity"

    assert client.post("/api/goals", json={"text": "bájame la luz", "service": "make_coffee"}).status_code == 201


def test_the_dashboard_sees_the_sentence_without_a_service_and_then_the_chosen_service(client, agent):
    agent.service = "gas"
    agent.wishes = {"max_permanence_months": 0}

    run_text(client, "quiero más gas")

    first, second = market_events_of_type(client, "negotiation")
    assert first == {
        "type": "negotiation", "service": None, "holder": "David", "source": "text", "text": "quiero más gas",
        "wishes": None, "summary": None,
    }
    assert (second["service"], second["source"], second["text"]) == ("gas", "text", "quiero más gas")
    assert second["wishes"] == {"accept_indexed": False, "max_permanence_months": 0}
    types = [e["type"] for e in market_events(client)]
    assert types.index("negotiation") < types.index("step") < types.index("negotiation", types.index("negotiation") + 1)


def test_the_phone_gets_no_event_before_the_agent_chose(client, agent):
    agent.service = "gas"

    events = run_text(client, "quiero más gas")

    assert [e["type"] for e in events] == ["step", "step", "wishes", "step", "proposal"]


def test_the_first_request_offers_fixes_the_service_of_a_text_goal(client, agent):
    answers = {}

    async def asks_for_two_services(prompt):
        yield text_line("Pido luz.")
        first = await agent.mcp.call_tool("request_offers", {"service": "electricity", "wishes": {}})
        try:
            await agent.mcp.call_tool("request_offers", {"service": "telecom", "wishes": {}})
        except Exception as error:
            answers["error"] = str(error)
        adjusted = await agent.mcp.call_tool("request_offers", {"service": "electricity", "wishes": {"renewable_only": True}})
        answers["adjusted"] = adjusted.structured_content["wishes"]
        offer = min(adjusted.structured_content["offers"], key=lambda item: item["total_12m_eur"])
        await agent.mcp.call_tool("propose", {"offer_id": offer["id"], "why": "Pagas poco."})
        yield text_line("Hecho.")

    agent.run = asks_for_two_services

    events = run_text(client, "bájame la luz y quítame la tele")

    assert "`electricity`" in answers["error"] and "`telecom`" in answers["error"] and "new request" in answers["error"]
    assert answers["adjusted"]["renewable_only"] is True
    assert [e["service"] for e in events if e["type"] == "wishes"] == ["electricity", "electricity"]
    assert proposal_of(events)["service"] == "electricity"
    assert [n["service"] for n in market_events_of_type(client, "negotiation")] == [None, "electricity", "electricity"]
    rejected = [c for c in market_events_of_type(client, "tool_call") if c.get("error")]
    assert [c["args"]["service"] for c in rejected] == ["telecom"]


def test_a_sentence_without_one_service_ends_in_unclear_on_both_streams(client, agent):
    events = run_text(client, "bájame la factura")

    assert events == [{"type": "step", "text": "No sé qué servicio quieres negociar."}, UNCLEAR]
    feed = market_events(client)
    assert feed[-1] == UNCLEAR
    assert [e["service"] for e in feed if e["type"] == "negotiation"] == [None]
    assert not [e for e in feed if e["type"] in ("offer", "proposal", "error")]


def test_unclear_is_replayed_and_the_next_goal_can_start(client, agent):
    goal_id = start_text(client, "bájame la factura")

    assert phone_events(client, goal_id) == phone_events(client, goal_id)
    agent.service = "gas"
    assert proposal_of(run_text(client, "quiero más gas"))["service"] == "gas"


def test_reset_after_unclear_clears_the_feed(client, agent):
    run_text(client, "bájame la factura")

    assert client.post("/api/reset").status_code == 204

    assert market_events(client) == [{"type": "reset"}]


def test_a_form_goal_that_never_asks_for_offers_is_an_error_not_unclear(client, agent):
    async def says_nothing(prompt):
        yield text_line("Hola.")

    agent.run = says_nothing

    events = run_goal(client, "gas", wishes={})

    assert events[-1] == ERROR


def test_a_text_goal_that_asks_for_offers_but_never_proposes_is_an_error(client, agent):
    agent.service = "gas"
    agent.propose = False

    events = run_text(client, "quiero más gas")

    assert events[-1] == ERROR
    assert market_events(client)[-1] == ERROR


def test_reset_while_a_text_goal_has_no_service_yet_lets_the_next_goal_start(client, agent):
    scripted = agent.run

    async def never_ends(prompt):
        await asyncio.sleep(3600)
        yield ""

    agent.run = never_ends
    start_text(client, "bájame la luz")

    assert client.post("/api/reset").status_code == 204
    agent.run = scripted
    agent.service = "electricity"

    assert proposal_of(run_text(client, "bájame la luz"))["service"] == "electricity"


# --- how a text run ends, with the service alone (no HTTP) ---------------------------------------------------------


class Recorder:
    def __init__(self) -> None:
        self.events: list = []

    def on_event(self, event) -> None:
        self.events.append(event)


class Lines:
    """A runner that prints these lines, then fails with `then` if given."""

    def __init__(self, *lines: str, then: Exception | None = None) -> None:
        self.lines, self.then = lines, then

    async def run(self, prompt):
        for line in self.lines:
            yield line
        if self.then is not None:
            raise self.then


class Stalls:
    async def run(self, prompt):
        yield text_line("Hola.")
        await asyncio.sleep(3600)


def drive(runner, text="bájame la factura", timeout=5):
    """Run a text goal to its end; return the run and what the dashboard was told."""

    async def go():
        listener = Recorder()
        goals = GoalService(runner, listener, "David", timeout_seconds=timeout)
        run = goals.start_text(text)
        await goals._task
        return run, listener.events

    return asyncio.run(go())


def test_a_text_run_that_ends_normally_without_offers_is_unclear():
    run, told = drive(Lines(text_line("No sé de qué hablas.")))

    assert run.events.snapshot() == [AgentStep("No sé de qué hablas."), Unclear()]
    assert run.service is None
    assert isinstance(told[0], NegotiationStarted) and told[0].service is None and told[0].wishes is None
    assert told[0].summary is None and told[0].source == "text"
    assert told[-1] == Unclear() and AgentFailure() not in told


def test_a_crash_is_an_error_not_unclear():
    run, told = drive(Lines(text_line("Hola."), then=RuntimeError("boom")))

    assert run.events.snapshot()[-1] == AgentFailure()
    assert told[-1] == AgentFailure()


def test_a_timeout_is_an_error_not_unclear():
    run, told = drive(Stalls(), timeout=0.05)

    assert run.events.snapshot()[-1] == AgentFailure()


def test_an_opencode_error_is_an_error_not_unclear():
    run, told = drive(Lines('{"type": "error", "error": {"message": "Model unavailable"}}\n'))

    assert run.events.snapshot() == [AgentFailure()]


def test_a_text_run_starts_with_no_service_and_no_wishes():
    async def go():
        goals = GoalService(Lines(), Recorder(), "David")
        run = goals.start_text("quiero más gas")
        assert (run.service, run.wishes, run.is_form) == (None, None, False)
        await goals._task

    asyncio.run(go())


def test_wishes_understood_keeps_the_first_service_of_a_text_run():
    async def go():
        listener = Recorder()
        goals = GoalService(Stalls(), listener, "David")
        run = goals.start_text("bájame la luz y quítame la tele")
        market = seed.build_market()
        electricity = market.current_wishes(NegotiationKind.ELECTRICITY)
        goals.wishes_understood(NegotiationKind.ELECTRICITY, electricity)

        assert goals.fixed_service is NegotiationKind.ELECTRICITY
        with pytest.raises(ServiceAlreadyFixed):
            goals.wishes_understood(NegotiationKind.TELECOM, market.current_wishes(NegotiationKind.TELECOM))

        assert run.service is NegotiationKind.ELECTRICITY and run.wishes == electricity
        started = [e for e in listener.events if isinstance(e, NegotiationStarted)]
        assert [e.service for e in started] == [None, NegotiationKind.ELECTRICITY]
        goals.reset()

    asyncio.run(go())


def test_wishes_understood_gives_the_run_its_service():
    async def go():
        listener = Recorder()
        goals = GoalService(Stalls(), listener, "David")
        run = goals.start_text("quiero más gas")
        wishes = seed.build_market().current_wishes(NegotiationKind.GAS)

        goals.wishes_understood(NegotiationKind.GAS, wishes)

        assert run.service is NegotiationKind.GAS and run.wishes == wishes
        started = [e for e in listener.events if isinstance(e, NegotiationStarted)]
        assert [e.service for e in started] == [None, NegotiationKind.GAS]
        goals.reset()

    asyncio.run(go())


# --- the runner: an exit with an error is not a normal end -----------------------------------------------------------


def fake_opencode(tmp_path, monkeypatch, exit_code: int) -> None:
    script = tmp_path / "opencode"
    script.write_text(f'#!/bin/sh\necho \'{{"type": "text", "part": {{"text": "hola"}}}}\'\nexit {exit_code}\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")


def test_opencode_exiting_with_an_error_is_a_crash_not_a_normal_end(tmp_path, monkeypatch):
    fake_opencode(tmp_path, monkeypatch, 3)

    run, told = drive(OpenCodeRunner(model="m"))

    assert run.events.snapshot()[-1] == AgentFailure()


def test_opencode_exiting_normally_without_offers_is_unclear(tmp_path, monkeypatch):
    fake_opencode(tmp_path, monkeypatch, 0)

    run, told = drive(OpenCodeRunner(model="m"))

    assert run.events.snapshot()[-1] == Unclear()
