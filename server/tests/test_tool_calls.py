"""Every MCP tool call is told to the dashboard as a `tool_call` event; the tools answer the agent as before."""

import asyncio
import json

import pytest

from conftest import market_events, market_events_of_type, run_goal, text_line


def call(client, tool: str, arguments: dict | None = None):
    return asyncio.run(client.app.state.mcp.call_tool(tool, arguments or {}))


def tool_calls(client) -> list[dict]:
    return market_events_of_type(client, "tool_call")


def test_a_scripted_negotiation_publishes_one_event_per_tool_call_in_order(client):
    run_goal(client, "telecom", wishes={})

    calls = tool_calls(client)

    assert [item["tool"] for item in calls] == ["request_offers", "request_counteroffers", "propose"]
    assert all(set(item) == {"type", "tool", "args", "result"} for item in calls)
    assert calls[0]["args"] == {"service": "telecom"}
    assert calls[1]["args"] == {}
    assert set(calls[2]["args"]) == {"offer_id", "why"} and calls[2]["args"]["why"] == "Pagas poco."
    assert calls[2]["result"] == "Propuesta enviada al móvil"


def test_each_tool_has_a_short_spanish_summary_of_its_result(client):
    call(client, "discover_companies")
    call(client, "get_current_services")
    wishes = {"renewable_only": True, "max_permanence_months": 0}
    call(client, "request_offers", {"service": "electricity", "wishes": wishes})
    call(client, "request_counteroffers")

    discover, services, offers, counters = tool_calls(client)

    assert (discover["tool"], discover["result"]) == ("discover_companies", "12 compañías")
    assert (services["tool"], services["result"]) == ("get_current_services", "3 contratos")
    assert offers["tool"] == "request_offers"
    # The wishes are shown as the names of the fields the agent sent, not as a dict.
    assert offers["args"] == {"service": "electricity", "wishes": ["max_permanence_months", "renewable_only"]}
    assert counters["tool"] == "request_counteroffers"
    assert "contraoferta" in counters["result"]


def test_the_offers_summary_counts_what_the_agent_got(client):
    answer = call(client, "request_offers", {"service": "telecom", "wishes": {"max_permanence_months": 0}})

    (event,) = tool_calls(client)

    content = answer.structured_content
    expected = f"{len(content['offers'])} ofertas, {len(content['excluded'])} excluidas"
    assert expected in event["result"]
    assert content["excluded"], "the example must exclude something"


def test_an_energy_negotiation_counts_combinations(client):
    answer = call(client, "request_offers", {"service": "energy", "wishes": {}})
    counter = call(client, "request_counteroffers")

    offers, counters = tool_calls(client)

    assert offers["result"].startswith(f"{len(answer.structured_content['combinations'])} combinaciones, ")
    assert counters["tool"] == "request_counteroffers" and "contraoferta" in counters["result"]
    assert counter.structured_content["combinations"]


def test_propose_shows_the_combination_id_and_a_shortened_why(client):
    ranking = call(client, "request_offers", {"service": "energy", "wishes": {}}).structured_content["combinations"]
    best = min(ranking, key=lambda combination: combination["rank"])["combination_id"]

    call(client, "propose", {"combination_id": best, "why": "x" * 200})

    event = tool_calls(client)[-1]
    assert event["args"]["combination_id"] == best
    assert len(event["args"]["why"]) == 80 and event["args"]["why"].endswith("…")


def test_a_tool_error_is_published_with_its_message_and_still_raised(client):
    with pytest.raises(Exception, match="Send exactly one of offer_id"):
        call(client, "propose", {"why": "No id."})
    with pytest.raises(Exception, match="Unknown id"):
        call(client, "propose", {"why": "Made up.", "offer_id": "o-99"})
    with pytest.raises(Exception, match="Invalid wishes"):
        call(client, "request_offers", {"service": "telecom", "wishes": {"fiber_mbps": "fast"}})

    no_id, unknown, invalid = tool_calls(client)

    assert set(no_id) == {"type", "tool", "args", "error"}
    assert no_id["tool"] == "propose" and no_id["error"].startswith("Send exactly one of offer_id")
    assert unknown["args"] == {"offer_id": "o-99", "why": "Made up."} and unknown["error"].startswith("Unknown id")
    assert invalid["tool"] == "request_offers" and invalid["error"].startswith("Invalid wishes")
    assert "result" not in invalid


def test_calls_rejected_by_argument_validation_are_published_too_and_still_raised(client):
    with pytest.raises(Exception, match="validation error"):
        call(client, "request_offers", {"service": "luz"})
    with pytest.raises(Exception, match="validation error"):
        call(client, "request_offers", {"service": "electricity", "wishes": "x"})
    with pytest.raises(Exception, match="validation error"):
        call(client, "propose", {})

    luz, text, no_why = tool_calls(client)

    assert set(luz) == {"type", "tool", "args", "error"} and "result" not in luz
    assert luz["tool"] == "request_offers" and luz["args"] == {"service": "luz"}
    assert luz["error"].startswith("service: Input should be") and len(luz["error"]) <= 160
    assert text["args"] == {"service": "electricity", "wishes": "x"}
    assert text["error"].startswith("wishes: Input should be a valid dictionary")
    assert (no_why["tool"], no_why["args"]) == ("propose", {}) and no_why["error"].startswith("why: Field required")


def test_a_call_to_an_unknown_tool_is_not_a_tool_call(client):
    with pytest.raises(Exception, match="Unknown tool"):
        call(client, "sign_contract", {})

    assert tool_calls(client) == []


class WrongServiceAgent:
    def __init__(self) -> None:
        self.mcp = None

    async def run(self, prompt: str):
        try:
            await self.mcp.call_tool("request_offers", {"service": "gas", "wishes": {}})
        except Exception:
            pass
        yield text_line("Pido oferta.")


def test_asking_for_another_service_than_the_goals_is_an_error_event():
    from starlette.testclient import TestClient

    from negotiator.app import create_app

    agent = WrongServiceAgent()
    app = create_app(runner=agent)
    agent.mcp = app.state.mcp
    with TestClient(app) as client:
        run_goal(client, "energy", wishes={})

        (event,) = tool_calls(client)

    assert event["tool"] == "request_offers" and event["args"] == {"service": "gas"}
    assert "goal is `energy`" in event["error"] and "result" not in event


def test_tool_calls_replay_until_the_next_reset(client):
    call(client, "discover_companies")
    call(client, "request_offers", {"service": "gas", "wishes": {}})

    first_reader, second_reader = market_events(client), market_events(client)  # a reconnecting dashboard

    assert first_reader[0] == {"type": "reset"}
    assert [e["tool"] for e in first_reader if e["type"] == "tool_call"] == ["discover_companies", "request_offers"]
    assert first_reader == second_reader
    json.dumps(first_reader)

    assert client.post("/api/reset").status_code == 204

    assert market_events(client) == [{"type": "reset"}]


def test_tool_calls_do_not_reach_the_phone(client):
    events = run_goal(client, "gas", wishes={})

    assert {event["type"] for event in events} <= {"wishes", "step", "proposal"}


def test_the_tools_keep_the_signatures_the_agent_sees(client):
    tools = asyncio.run(client.app.state.mcp.list_tools())

    schema = {tool.name: tool.input_schema for tool in tools}
    assert sorted(schema) == [
        "discover_companies", "get_current_services", "propose", "request_counteroffers", "request_offers",
    ]
    assert set(schema["propose"]["properties"]) == {"why", "offer_id", "combination_id"}
    assert schema["propose"]["required"] == ["why"]
    assert set(schema["request_offers"]["properties"]) == {"service", "wishes"}
    assert schema["request_offers"]["required"] == ["service"]
    assert schema["request_counteroffers"]["properties"] == {}
