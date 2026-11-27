"""What the holder and the agent read when the consumption window is not a year."""

import asyncio

from conftest import proposal_of, run_goal


def test_the_proposal_note_and_the_phone_wishes_mention_the_window_only_when_it_is_not_a_year(client):
    year = run_goal(client, "electricity", wishes={"renewable_only": False})
    client.post("/api/reset")
    quarter = run_goal(client, "electricity", wishes={"consumption_months": 3})

    assert year[0]["wishes"]["consumption_months"] == 12 and "últimos" not in year[0]["summary"]
    assert quarter[0]["wishes"]["consumption_months"] == 3
    assert quarter[0]["summary"].endswith("consumo de los últimos 3 meses")
    assert "meses" not in proposal_of(year)["negotiation_note"]
    note = proposal_of(quarter)["negotiation_note"]
    assert "Con tu consumo de los últimos 3 meses, proyectado a un año." in note
    assert proposal_of(quarter)["wishes_summary"].endswith("consumo de los últimos 3 meses")


def test_the_energy_note_says_the_window_is_the_electricity_one(client):
    note = proposal_of(run_goal(client, "energy", wishes={"consumption_months": 6}))["negotiation_note"]

    assert "Luz con tu consumo de los últimos 6 meses, proyectado a un año." in note


def test_the_agent_reads_the_window_in_the_current_wishes_and_its_differences_follow_it(client):
    mcp = client.app.state.mcp
    services = asyncio.run(mcp.call_tool("get_current_services", {})).structured_content
    assert services["electricity"]["wishes"]["consumption_months"] == 12
    assert services["energy"]["wishes"]["consumption_months"] == 12
    assert "consumption_months" not in services["gas"]["wishes"]

    answer = asyncio.run(
        mcp.call_tool("request_offers", {"service": "electricity", "wishes": {"consumption_months": 3}})
    ).structured_content

    today = services["electricity"]["total_12m_eur"]
    offer = answer["offers"][0]
    assert answer["wishes"]["consumption_months"] == 3
    assert offer["difference_12m_eur"] != round(offer["total_12m_eur"] - today, 2)  # against today over the same window


def test_the_agent_can_read_since_when_the_consumption_changed(client):
    services = asyncio.run(client.app.state.mcp.call_tool("get_current_services", {})).structured_content

    change = services["electricity"]["consumption_recent_change"]
    assert change["since_months"] == 3 and 1.7 <= change["times_more_per_day"] <= 2.1
    assert "consumption_recent_change" not in services["gas"]
