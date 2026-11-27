"""The holder iterates: negotiate, authorize (the new contract is "today"), negotiate again, without resetting.
Over HTTP, with the scripted agent that uses the real MCP tools."""

import asyncio

import pytest
from starlette.testclient import TestClient

from negotiator.app import create_app

from conftest import market_events_of_type, only_change, proposal_of, run_goal, text_line

KEEP_TITLE = "Lo que ya tienes es lo mejor para lo que pides"
ROW_A_TOTAL, ROW_A_MONTHLY = 1654.39, 137.87
NO_PERMANENCE_KEEP_POWER = {"max_permanence_months": 0, "adjust_power": False}


def authorize(client, proposal: dict) -> dict:
    response = client.post(f"/api/proposals/{proposal['id']}/authorize")
    assert response.status_code == 200, response.text
    return response.json()


def assert_keep(proposal: dict, service: str, total: float, monthly: float) -> None:
    assert (proposal["service"], proposal["kind"], proposal["title"], proposal["changes"]) == (
        service, "keep", KEEP_TITLE, [],
    )
    assert (proposal["before_total_12m_eur"], proposal["after_total_12m_eur"], proposal["difference_12m_eur"]) == (
        total, total, 0,
    )
    assert (proposal["before_monthly_eur"], proposal["after_monthly_eur"]) == (monthly, monthly)
    assert proposal["why"] == "Pagas poco."
    assert proposal["negotiation_note"].startswith("La ")
    assert {"seals", "monthly_is_estimate", "wishes_summary", "contrast", "id"} <= set(proposal)


def assert_nothing_to_change(client, proposal: dict) -> None:
    before = client.get("/api/services").json()
    authorized = len(market_events_of_type(client, "authorized"))

    response = client.post(f"/api/proposals/{proposal['id']}/authorize")

    assert (response.status_code, response.json()) == (409, {"error": "nothing to change"})
    assert client.get("/api/services").json() == before
    assert len(market_events_of_type(client, "authorized")) == authorized


# --- energy: the same row again is "ya tienes lo mejor" --------------------------------------------------------------


def test_repeating_row_a_after_authorizing_is_a_keep_proposal_and_authorize_answers_409(client):
    authorize(client, proposal_of(run_goal(client, "energy", wishes={})))

    proposal = proposal_of(run_goal(client, "energy", wishes={}))

    assert_keep(proposal, "energy", ROW_A_TOTAL, ROW_A_MONTHLY)
    assert proposal["contrast"] == "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa)."
    assert_nothing_to_change(client, proposal)


def test_repeating_the_retention_pack_with_the_power_kept_is_a_keep_proposal(client):
    authorize(client, proposal_of(run_goal(client, "energy", wishes=NO_PERMANENCE_KEEP_POWER)))

    events = run_goal(client, "energy", wishes=NO_PERMANENCE_KEEP_POWER)

    assert events[-1]["type"] == "proposal", events[-1]  # the agent's propose must not fail
    proposal = proposal_of(events)
    assert (proposal["kind"], proposal["changes"]) == ("keep", [])
    assert proposal["title"] == KEEP_TITLE
    assert market_events_of_type(client, "proposal")[-1]["proposal"] == proposal  # and the dashboard gets it too
    assert_nothing_to_change(client, proposal)


def test_a_second_round_with_other_wishes_proposes_only_the_supply_that_changes(client):
    authorize(client, proposal_of(run_goal(client, "energy", wishes={"adjust_power": False})))  # Fakturgy + Fakenosa

    proposal = proposal_of(run_goal(client, "energy", wishes={}))

    change = only_change(proposal)
    assert (proposal["kind"], proposal["title"]) == ("split", "Luz con Repsmock y gas con Fakenosa")
    assert (change["service"], change["before"]["company"], change["after"]["company"]) == (
        "electricity", "Fakturgy", "Repsmock",
    )
    assert (proposal["before_total_12m_eur"], proposal["after_total_12m_eur"], proposal["difference_12m_eur"]) == (
        1068.26, 1006.64, -61.62,
    )
    authorize(client, proposal)
    gas = client.get("/api/services").json()["services"][1]
    assert (gas["company"], gas["plan"]) == ("Fakenosa", "Gas Precio Fijo 12")


def test_the_power_card_after_authorizing_shows_no_pending_change(client):
    authorize(client, proposal_of(run_goal(client, "energy", wishes={})))

    electricity = client.get("/api/services").json()["services"][0]

    assert {"label": "Potencia", "value": "3,45 kW"} in electricity["highlights"]


def test_the_market_marks_what_the_holder_already_has_for_the_agent(client):
    authorize(client, proposal_of(run_goal(client, "energy", wishes={})))

    answer = asyncio.run(client.app.state.mcp.call_tool("request_offers", {"service": "energy", "wishes": {}}))

    combinations = answer.structured_content["combinations"]
    assert [c["current"] for c in combinations] == [True, False, False, False]
    assert [o["current"] for o in combinations[0]["offers"]] == [True, True]
    assert not any(o["current"] for c in combinations[1:] for o in c["offers"] if o["service"] == "electricity")
    feed = [e for e in market_events_of_type(client, "combinations") if e["round"] == "first"][-1]
    assert [c["current"] for c in feed["combinations"]] == [True, False, False, False]
    offers = [e["offer"] for e in market_events_of_type(client, "offer")]
    assert any(offer["current"] for offer in offers) and not all(offer["current"] for offer in offers)


# --- one service: the same, with a single supply --------------------------------------------------------------------


def test_electricity_alone_repeated_after_authorizing_is_a_keep_proposal(client):
    authorize(client, proposal_of(run_goal(client, "electricity", wishes={})))

    proposal = proposal_of(run_goal(client, "electricity", wishes={}))

    assert_keep(proposal, "electricity", 1006.64, 83.89)
    assert proposal["contrast"] is None
    assert_nothing_to_change(client, proposal)


def test_telecom_repeated_after_authorizing_is_a_keep_proposal(client):
    wishes = {"fiber_mbps": 300, "mobile_lines": 1, "mobile_data": "20gb"}  # row D: Digimock, a plain catalog price
    authorize(client, proposal_of(run_goal(client, "telecom", wishes=wishes)))

    proposal = proposal_of(run_goal(client, "telecom", wishes=wishes))

    assert (proposal["service"], proposal["kind"], proposal["title"], proposal["changes"]) == (
        "telecom", "keep", KEEP_TITLE, [],
    )
    assert proposal["difference_12m_eur"] == 0
    assert proposal["before_total_12m_eur"] == proposal["after_total_12m_eur"]
    assert_nothing_to_change(client, proposal)


# --- the agent can only negotiate the service of the holder's form -------------------------------------------------


class WrongServiceAgent:
    """Asks for offers for a service other than the goal's and keeps the error it gets."""

    def __init__(self, service: str) -> None:
        self.mcp = None
        self.service = service
        self.error: str | None = None

    async def run(self, prompt: str):
        try:
            await self.mcp.call_tool("request_offers", {"service": self.service, "wishes": {}})
        except Exception as error:
            self.error = str(error)
        yield text_line("Pido oferta.")


@pytest.mark.parametrize(
    ("goal", "asked"),
    [("energy", "electricity"), ("energy", "gas"), ("electricity", "gas"), ("telecom", "energy"), ("gas", "telecom")],
)
def test_with_a_form_the_agent_can_only_ask_for_the_service_of_the_goal(goal, asked):
    agent = WrongServiceAgent(asked)
    app = create_app(runner=agent)
    agent.mcp = app.state.mcp
    with TestClient(app) as client:
        events = run_goal(client, goal, wishes={})

        assert events[-1]["type"] == "error"
        assert market_events_of_type(client, "offer") == []
    assert agent.error is not None and goal in agent.error and asked in agent.error


def test_without_a_form_any_service_can_be_asked(client):
    result = asyncio.run(client.app.state.mcp.call_tool("request_offers", {"service": "gas", "wishes": {}}))

    assert result.structured_content["offers"]
