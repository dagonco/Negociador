"""End to end over HTTP, with a scripted agent in place of OpenCode that uses the real MCP tools."""

import asyncio

import pytest

from negotiator.events import AgentStep

from conftest import (
    after_of,
    before_of,
    market_events,
    market_events_of_type,
    only_change,
    phone_events,
    proposal_of,
    run_goal,
    run_text,
    start_goal,
)

TELECOM_TODAY = {
    "fiber_mbps": 1000, "mobile_lines": 2, "mobile_data": "unlimited", "tv": "none",
    "max_permanence_months": 24, "max_monthly_eur": None,
}
ELECTRICITY_TODAY = {
    "renewable_only": False, "accept_indexed": False, "max_permanence_months": 24, "adjust_power": True,
    "consumption_months": 12,
}
GAS_TODAY = {"accept_indexed": False, "max_permanence_months": 24}


def telecom_wishes(**changes) -> dict:
    return TELECOM_TODAY | changes


# --- the holder's services -------------------------------------------------------------------------------------


def test_services_list_electricity_gas_then_telecom_with_the_current_wishes(client):
    body = client.get("/api/services").json()

    assert body["holder"] == "David"
    electricity, gas, telecom = body["services"]
    assert electricity["kind"] == "electricity"
    assert electricity["company"] == "Mockerdrola"
    assert electricity["plan"] == "Tarifa Precio Único"
    assert electricity["monthly_eur"] == 103.56
    assert electricity["monthly_schedule"] == [{"from_month": 1, "to_month": None, "monthly_eur": 103.56}]
    assert electricity["monthly_is_estimate"] is True
    assert electricity["permanence_note"] is None
    assert electricity["wishes"] == ELECTRICITY_TODAY
    assert electricity["highlights"] == [
        {"label": "Precio", "value": "Fijo 0,165 €/kWh"},
        {"label": "Potencia", "value": "4,6 kW"},
        {"label": "Origen", "value": "No renovable"},
    ]
    assert gas == {
        "kind": "gas",
        "company": "Mockerdrola",
        "plan": "Gas Tarifa Fija",
        "highlights": [
            {"label": "Precio", "value": "Fijo 0,0635 €/kWh"},
            {"label": "Término fijo", "value": "9,20 €/mes"},
            {"label": "Consumo", "value": "8.052 kWh al año, 63 % calefacción"},
        ],
        "monthly_eur": 65.29,
        "monthly_schedule": [{"from_month": 1, "to_month": None, "monthly_eur": 65.29}],
        "monthly_is_estimate": True,
        "permanence_note": None,
        "pack_note": None,
        "wishes": GAS_TODAY,
    }
    assert telecom == {
        "kind": "telecom",
        "company": "Mockvistar",
        "plan": "Fusión 2 líneas",
        "highlights": [
            {"label": "Fibra", "value": "1 Gb"},
            {"label": "Móvil", "value": "2 líneas ilimitadas"},
            {"label": "TV", "value": "Sin TV"},
        ],
        "monthly_eur": 68.00,
        "monthly_schedule": [{"from_month": 1, "to_month": None, "monthly_eur": 68.00}],
        "monthly_is_estimate": False,
        "permanence_note": "Te quedan 6 meses de permanencia",
        "pack_note": None,
        "wishes": TELECOM_TODAY,
    }
    assert electricity["pack_note"] is None
    assert body["energy"] == {
        "wishes": ELECTRICITY_TODAY,
        "summary": "Luz y gas · precio fijo · potencia ajustable",
        "together_by_default": False,
    }


def test_agent_reads_every_service_with_prices_and_permanence_ready(client):
    result = asyncio.run(client.app.state.mcp.call_tool("get_current_services", {}))

    telecom = result.structured_content["telecom"]
    assert telecom["company_name"] == "Mockvistar"
    assert telecom["wishes"] == TELECOM_TODAY
    assert telecom["price_text"] == "68 € al mes"
    assert (telecom["permanence_left_months"], telecom["leaving_penalty_eur"], telecom["total_12m_eur"]) == (6, 60.0, 816.0)
    electricity = result.structured_content["electricity"]
    assert electricity["price_text"] == "unos 104 € al mes"
    assert electricity["consumption_share_percent"] == {"peak": 33, "flat": 19, "valley": 48}
    gas = result.structured_content["gas"]
    assert (gas["company_name"], gas["plan"]["tariff"]["name"]) == ("Mockerdrola", "Gas Tarifa Fija")
    assert gas["wishes"] == GAS_TODAY
    assert (gas["price_text"], gas["total_12m_eur"], gas["permanence_left_months"]) == ("unos 65 € al mes", 783.45, 0)
    assert (gas["consumption_kwh_year"], gas["heating_share_percent"]) == (8051.6, 63)


# --- the five telecom scenarios, as a holder starts them from the form ---------------------------------------------

SCENARIOS = {
    "A": (
        telecom_wishes(mobile_lines=3, tv="series"),
        ("Mockafone", "acquisition", [(1, 12, 68.00), (13, None, 85.00)], 876.00, 60.00),
    ),
    "B": (
        telecom_wishes(mobile_lines=3, tv="series", max_permanence_months=0),
        ("Mockvistar", "retention", [(1, None, 89.78)], 1077.36, 261.36),
    ),
    "C": (
        telecom_wishes(mobile_lines=3, tv="football"),
        ("Mockrange", "acquisition", [(1, 12, 81.60), (13, None, 96.00)], 1039.20, 223.20),
    ),
    "D": (
        telecom_wishes(fiber_mbps=300, mobile_lines=1, mobile_data="20gb"),
        ("Digimock", "catalog", [(1, None, 27.00)], 384.00, -432.00),
    ),
    "E": (
        telecom_wishes(mobile_lines=3),
        ("MásMock", "acquisition", [(1, 6, 53.60), (7, None, 67.00)], 783.60, -32.40),
    ),
}
RUNNER_UP = {
    "A": ("MásMock", "acquisition", 891.60),
    "B": ("MásMock", "catalog", 1084.00),
    "C": ("Mockvistar", "catalog", 1332.00),
    "D": ("MásMock", "acquisition", 416.40),
    "E": ("Mockafone", "acquisition", 808.80),
}
DISCOUNT_MOCKVISTAR_WOULD_NEED = {"A": "24", "C": "22,5", "D": "21,5", "E": "22"}


@pytest.mark.parametrize("name", SCENARIOS)
def test_telecom_scenario_has_its_winner(client, agent, name):
    wishes, (company, kind, schedule, total, difference) = SCENARIOS[name]
    agent.wishes = telecom_wishes(tv="none")  # whatever the agent sends, the holder's form wins

    proposal = proposal_of(run_goal(client, "telecom", wishes=wishes))

    after = after_of(proposal)
    assert (after["company"], after["kind"]) == (company, kind)
    assert [(p["from_month"], p["to_month"], p["monthly_eur"]) for p in after["monthly_schedule"]] == schedule
    assert after["total_12m_eur"] == total
    assert proposal["before_total_12m_eur"] == 816.00
    assert proposal["difference_12m_eur"] == difference
    assert before_of(proposal)["monthly_eur"] == 68.00
    assert before_of(proposal)["monthly_schedule"] == [{"from_month": 1, "to_month": None, "monthly_eur": 68.00}]
    assert proposal["service"] == "telecom"


def valid_offers_cheapest_first(client) -> list[dict]:
    """Every offer the holder could choose (first round and counter-offers, not excluded), by first-year total."""
    excluded = {e["offer_id"] for e in market_events_of_type(client, "excluded")}
    offers = [e["offer"] for e in market_events_of_type(client, "offer") if e["offer"]["id"] not in excluded]
    return sorted(offers, key=lambda offer: offer["total_12m_eur"])


@pytest.mark.parametrize("name", RUNNER_UP)
def test_telecom_scenario_runner_up(client, name):
    run_goal(client, "telecom", wishes=SCENARIOS[name][0])

    winner, runner_up = valid_offers_cheapest_first(client)[:2]

    assert winner["company"] == SCENARIOS[name][1][0]
    assert (runner_up["company"], runner_up["kind"], runner_up["total_12m_eur"]) == RUNNER_UP[name]


@pytest.mark.parametrize("name", DISCOUNT_MOCKVISTAR_WOULD_NEED)
def test_mockvistar_declines_with_the_discount_it_would_need(client, name):
    run_goal(client, "telecom", wishes=SCENARIOS[name][0])

    [declined] = market_events_of_type(client, "counter_declined")

    assert declined == {
        "type": "counter_declined",
        "company": "Mockvistar",
        "reason": f"Para mejorar la mejor oferta necesitaría un {DISCOUNT_MOCKVISTAR_WOULD_NEED[name]} % y su límite es un 15 %",
    }


def test_mockvistar_retains_the_holder_who_wants_no_permanence(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["B"][0]))

    assert after_of(proposal)["plan"] == "Fusión 3 líneas Fidelidad"
    assert proposal["negotiation_note"] == "La mejor de 5 ofertas firmes. Mockvistar ha mejorado la suya para que te quedes."
    assert market_events_of_type(client, "counter_declined") == []


def test_an_offer_that_wins_after_mockvistar_gave_up_says_so(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["A"][0]))

    assert proposal["negotiation_note"] == "La mejor de 7 ofertas firmes. Mockvistar ha intentado retenerte, pero no llega."
    assert proposal["wishes_summary"] == "1 Gb · 3 líneas ilimitadas · TV con series"


def test_the_proposal_has_the_shape_of_the_contract(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["A"][0]))

    assert set(proposal) == {
        "id", "service", "wishes_summary", "kind", "title", "changes", "before_monthly_eur", "after_monthly_eur",
        "monthly_is_estimate", "before_total_12m_eur", "after_total_12m_eur", "difference_12m_eur", "contrast", "why",
        "negotiation_note", "seals",
    }
    assert (proposal["kind"], proposal["title"], proposal["contrast"]) == ("single", "Mockafone, One 3 líneas", None)
    assert (proposal["before_monthly_eur"], proposal["after_monthly_eur"], proposal["monthly_is_estimate"]) == (68.0, 68.0, False)
    assert (proposal["before_total_12m_eur"], proposal["after_total_12m_eur"]) == (816.0, 876.0)
    assert set(only_change(proposal)) == {"service", "before", "after", "difference_12m_eur"}
    assert only_change(proposal)["difference_12m_eur"] == proposal["difference_12m_eur"] == 60.0
    assert (after_of(proposal)["service"], after_of(proposal)["pack"]) == ("telecom", None)
    assert before_of(proposal)["pack_note"] is None
    assert before_of(proposal)["permanence_note"] == "Te quedan 6 meses de permanencia"
    after = after_of(proposal)
    assert after["kind_label"] == "Captación por portabilidad"
    assert after["permanence_months"] == 12
    assert (after["one_off_eur"], after["one_off_note"]) == (60.0, "60 € por dejar tu permanencia actual")
    assert after["monthly_is_estimate"] is False
    assert after["signature"] == f"signed-by:mockafone:{after['id']}"
    assert after["valid_until"].endswith("Z")
    assert after["highlights"] == [
        {"label": "Fibra", "value": "1 Gb"},
        {"label": "Móvil", "value": "3 líneas ilimitadas"},
        {"label": "TV", "value": "Series y cine"},
    ]
    assert proposal["seals"] == [
        {"kind": "identity", "title": "Eres tú", "detail": "La red confirma que autorizas desde la SIM del titular."},
        {"kind": "authentic_offer", "title": "Oferta auténtica", "detail": "Firmada por Mockafone y firme durante 24 horas."},
        {"kind": "within_limits", "title": "Tu agente no se sale", "detail": "Respeta tus límites y nada se contrata sin tu toque."},
    ]


# --- form mode and text mode --------------------------------------------------------------------------------------


def test_form_mode_starts_with_the_holders_wishes_and_the_agent_cannot_change_them(client, agent):
    agent.wishes = telecom_wishes(tv="football", mobile_lines=5, max_permanence_months=0)

    events = run_goal(client, "telecom", wishes=telecom_wishes(mobile_lines=3, tv="series"))

    assert [e["type"] for e in events] == ["wishes", "step", "step", "step", "proposal"]
    assert events[0] == {
        "type": "wishes",
        "service": "telecom",
        "wishes": telecom_wishes(mobile_lines=3, tv="series"),
        "summary": "1 Gb · 3 líneas ilimitadas · TV con series",
    }
    assert agent.results[0]["wishes"] == telecom_wishes(mobile_lines=3, tv="series")
    assert "TV con series" in agent.prompts[0]
    assert market_events_of_type(client, "negotiation") == [
        {
            "type": "negotiation", "service": "telecom", "holder": "David", "source": "form", "text": None,
            "wishes": telecom_wishes(mobile_lines=3, tv="series"), "summary": "1 Gb · 3 líneas ilimitadas · TV con series",
        }
    ]


def test_missing_wishes_in_the_form_keep_the_current_contract(client):
    events = run_goal(client, "telecom", wishes={"tv": "series"})

    assert events[0]["wishes"] == telecom_wishes(tv="series")


def test_text_mode_the_phone_gets_the_understood_wishes_and_the_dashboard_sees_both(client, agent):
    agent.service = "telecom"
    agent.wishes = {"mobile_lines": 1, "tv": "football"}  # "quita una línea y quiero el fútbol"

    events = run_text(client, "quita una línea y quiero el fútbol")

    understood = telecom_wishes(mobile_lines=1, tv="football")
    assert [e["type"] for e in events] == ["step", "step", "wishes", "step", "proposal"]
    assert events[2] == {
        "type": "wishes", "service": "telecom", "wishes": understood,
        "summary": "1 Gb · 1 línea ilimitada · TV con fútbol",
    }
    assert "quita una línea y quiero el fútbol" in agent.prompts[0]
    negotiations = market_events_of_type(client, "negotiation")
    assert [(n["service"], n["source"], n["text"], n["wishes"]) for n in negotiations] == [
        (None, "text", "quita una línea y quiero el fútbol", None),
        ("telecom", "text", "quita una línea y quiero el fútbol", understood),
    ]
    assert proposal_of(events)["wishes_summary"] == "1 Gb · 1 línea ilimitada · TV con fútbol"


def test_text_mode_the_service_prices_what_the_agent_understood(client, agent):
    agent.service = "telecom"
    agent.wishes = {"mobile_lines": 1, "fiber_mbps": 300, "mobile_data": "20gb"}

    proposal = proposal_of(run_text(client, "solo lo básico"))

    assert after_of(proposal)["company"] == "Digimock"
    assert after_of(proposal)["total_12m_eur"] == 384.00


def test_text_mode_invalid_wishes_are_explained_to_the_agent(client, agent):
    agent.wishes = {"mobile_lines": 9}

    with pytest.raises(Exception, match="mobile_lines"):
        asyncio.run(client.app.state.mcp.call_tool("request_offers", {"service": "telecom", "wishes": agent.wishes}))


# --- the holder's limits -------------------------------------------------------------------------------------------


def test_limits_are_enforced_by_the_market_with_a_reason(client):
    run_goal(client, "telecom", wishes=telecom_wishes(mobile_lines=3, tv="series", max_monthly_eur=70))

    excluded = market_events_of_type(client, "excluded")

    assert {e["company"] for e in excluded} == {"Mockvistar", "Mockafone", "Mockrange", "MásMock"}
    reasons = {e["reason"] for e in excluded}
    assert "Llega a 95 € al mes y tu límite es 70 €" in reasons
    assert "Llega a 85 € al mes y tu límite es 70 €" in reasons
    assert all(event["offer_id"].startswith("o-") for event in excluded)


def test_every_issued_offer_is_shown_even_when_it_is_excluded(client):
    run_goal(client, "telecom", wishes=SCENARIOS["B"][0])

    events = market_events(client)

    offers = [e for e in events if e["type"] == "offer"]
    excluded = [e for e in events if e["type"] == "excluded"]
    assert len(offers) == 8  # Mockvistar's and 3 rivals x 2 offers, then the counter-offer
    assert [o["round"] for o in offers].count("counter") == 1
    assert {e["offer_id"] for e in excluded} <= {o["offer"]["id"] for o in offers}
    assert [e["reason"] for e in excluded].count("Exige 12 meses de permanencia y tu límite es sin permanencia") == 3


def test_the_agent_cannot_propose_an_excluded_offer(client):
    mcp = client.app.state.mcp
    result = asyncio.run(mcp.call_tool("request_offers", {"service": "telecom", "wishes": SCENARIOS["B"][0]}))
    excluded_reason = market_events_of_type(client, "excluded")[0]["reason"]
    excluded_id = market_events_of_type(client, "excluded")[0]["offer_id"]

    assert result.structured_content["excluded"][0]["reason"] == excluded_reason
    with pytest.raises(Exception, match="outside the holder's limits"):
        asyncio.run(mcp.call_tool("propose", {"offer_id": excluded_id, "why": "x"}))


# --- the five electricity scenarios, as a holder starts them from the form -----------------------------------------

INDEXED = "El precio sigue al mercado mayorista y no has aceptado tarifas indexadas"
NOT_RENEWABLE = "No tiene certificado de origen 100 % renovable"
NO_PERMANENCE = "Exige 12 meses de permanencia y tu límite es sin permanencia"
REFERENCE = "Comercializadora de referencia"
ELECTRICITY_SCENARIOS = {
    "A": dict(  # the defaults: fixed prices, any permanence, power adjusted
        wishes={},
        winner=("Repsmock", "catalog", "Tarifa Energía Barata 12", 83.89, 1006.64),
        excluded={("Falsesa", INDEXED), (REFERENCE, INDEXED)},
        declined="13,5",
        note="La mejor de 8 ofertas firmes. Mockerdrola ha intentado retenerte, pero no llega.",
        power="3,45 kW (hoy 4,6 kW)",
    ),
    "B": dict(  # no permanence: Mockerdrola retains the holder
        wishes={"max_permanence_months": 0},
        winner=("Mockerdrola", "retention", "Tarifa Tres Tramos Fidelidad", 87.50, 1050.05),
        excluded={("Falsesa", INDEXED), (REFERENCE, INDEXED), ("Fakturgy", NO_PERMANENCE), ("Repsmock", NO_PERMANENCE)},
        declined=None,
        note="La mejor de 6 ofertas firmes. Mockerdrola ha mejorado la suya para que te quedes.",
        power="3,45 kW (hoy 4,6 kW)",
    ),
    "C": dict(  # indexed prices accepted: the regulated PVPC wins
        wishes={"accept_indexed": True},
        winner=(REFERENCE, "catalog", "PVPC (tarifa regulada)", 81.29, 975.43),
        excluded=set(),
        declined="16,5",
        note="La mejor de 10 ofertas firmes. Mockerdrola ha intentado retenerte, pero no llega.",
        power="3,45 kW (hoy 4,6 kW)",
    ),
    "D": dict(  # renewable only: Mockerdrola has nothing valid and says nothing
        wishes={"renewable_only": True},
        winner=("Falsesa", "catalog", "Tarifa Verde", 89.92, 1079.03),
        excluded={(company, NOT_RENEWABLE) for company in ("Mockerdrola", "Falsesa", "Fakturgy", "Repsmock", REFERENCE)},
        declined=None,
        note="La mejor de 2 ofertas firmes.",
        power="3,45 kW (hoy 4,6 kW)",
    ),
    "E": dict(  # the holder keeps the 4.6 kW
        wishes={"adjust_power": False},
        winner=("Fakturgy", "catalog", "Tarifa Ahorro 12", 89.02, 1068.26),
        excluded={("Falsesa", INDEXED), (REFERENCE, INDEXED)},
        declined="13",
        note="La mejor de 8 ofertas firmes. Mockerdrola ha intentado retenerte, pero no llega.",
        power="4,6 kW",
    ),
}


@pytest.mark.parametrize("name", ELECTRICITY_SCENARIOS)
def test_electricity_scenario_has_its_winner(client, agent, name):
    scenario = ELECTRICITY_SCENARIOS[name]
    company, kind, plan, monthly, total = scenario["winner"]
    agent.wishes = ELECTRICITY_TODAY | {"renewable_only": True}  # whatever the agent sends, the holder's form wins

    events = run_goal(client, "electricity", wishes=scenario["wishes"])

    assert events[0]["wishes"] == ELECTRICITY_TODAY | scenario["wishes"]
    proposal = proposal_of(events)
    after = after_of(proposal)
    assert (after["company"], after["kind"], after["plan"]) == (company, kind, plan)
    assert after["monthly_is_estimate"] is True
    assert after["monthly_schedule"] == [{"from_month": 1, "to_month": None, "monthly_eur": monthly}]
    assert after["total_12m_eur"] == total
    assert proposal["before_total_12m_eur"] == 1242.71
    assert proposal["difference_12m_eur"] == round(total - 1242.71, 2)
    assert before_of(proposal)["monthly_eur"] == 103.56
    assert proposal["negotiation_note"] == scenario["note"]
    assert {"label": "Potencia", "value": scenario["power"]} in after["highlights"]


ELECTRICITY_RUNNER_UP = {
    "A": ("Fakturgy", "Tarifa Ahorro 12", 1023.95),
    "B": ("Falsesa", "Tarifa Tres Tramos", 1055.76),
    "C": ("Repsmock", "Tarifa Energía Barata 12", 1006.64),
    "D": ("Fakturgy", "Tarifa Ahorro Verde 12", 1099.53),
    "E": ("Repsmock", "Tarifa Energía Barata 12", 1069.63),
}


@pytest.mark.parametrize("name", ELECTRICITY_RUNNER_UP)
def test_electricity_scenario_runner_up(client, name):
    run_goal(client, "electricity", wishes=ELECTRICITY_SCENARIOS[name]["wishes"])

    _, runner_up = valid_offers_cheapest_first(client)[:2]

    assert (runner_up["company"], runner_up["plan"], runner_up["total_12m_eur"]) == ELECTRICITY_RUNNER_UP[name]


@pytest.mark.parametrize("name", ELECTRICITY_SCENARIOS)
def test_electricity_scenario_excludes_what_breaks_the_mandate_with_a_reason(client, name):
    run_goal(client, "electricity", wishes=ELECTRICITY_SCENARIOS[name]["wishes"])

    excluded = market_events_of_type(client, "excluded")

    assert {(e["company"], e["reason"]) for e in excluded} == ELECTRICITY_SCENARIOS[name]["excluded"]
    offers = {e["offer"]["id"] for e in market_events_of_type(client, "offer")}
    assert {e["offer_id"] for e in excluded} <= offers


@pytest.mark.parametrize("name", ELECTRICITY_SCENARIOS)
def test_mockerdrola_declines_with_the_discount_it_would_need_or_stays_silent(client, name):
    run_goal(client, "electricity", wishes=ELECTRICITY_SCENARIOS[name]["wishes"])

    declined = market_events_of_type(client, "counter_declined")

    needed = ELECTRICITY_SCENARIOS[name]["declined"]
    expected = [] if needed is None else [{
        "type": "counter_declined",
        "company": "Mockerdrola",
        "reason": f"Para mejorar la mejor oferta necesitaría un {needed} % y su límite es un 10 %",
    }]
    assert declined == expected


def test_mockerdrola_retention_beats_the_best_rival_by_5_euros_over_the_first_year(client):
    run_goal(client, "electricity", wishes=ELECTRICITY_SCENARIOS["B"]["wishes"])

    offers = market_events_of_type(client, "offer")

    [counter] = [e["offer"] for e in offers if e["round"] == "counter"]
    falsesa = next(e["offer"] for e in offers if e["offer"]["company"] == "Falsesa" and e["offer"]["plan"] == "Tarifa Tres Tramos")
    assert counter["total_12m_eur"] == 1050.05
    assert falsesa["total_12m_eur"] - counter["total_12m_eur"] >= 5
    assert {"label": "Precio", "value": "Tres tramos 0,2042 / 0,1454 / 0,0994 €/kWh"} in counter["highlights"]


def test_every_electricity_company_issues_one_offer_per_tariff_of_its_catalogue(client):
    run_goal(client, "electricity", wishes=ELECTRICITY_SCENARIOS["C"]["wishes"])

    offers = [e["offer"] for e in market_events_of_type(client, "offer") if e["round"] == "first"]

    assert sorted((o["company"], o["plan"]) for o in offers) == sorted([
        ("Mockerdrola", "Tarifa Precio Único"), ("Mockerdrola", "Tarifa Tres Tramos"),
        ("Falsesa", "Tarifa Fija"), ("Falsesa", "Tarifa Tres Tramos"), ("Falsesa", "Tarifa Verde"), ("Falsesa", "Tarifa Mercado"),
        ("Fakturgy", "Tarifa Ahorro 12"), ("Fakturgy", "Tarifa Ahorro Verde 12"),
        ("Repsmock", "Tarifa Energía Barata 12"),
        (REFERENCE, "PVPC (tarifa regulada)"),
    ])


def test_text_mode_the_agent_translates_the_sentence_into_electricity_wishes(client, agent):
    agent.service = "electricity"
    agent.wishes = {"renewable_only": True, "max_permanence_months": 0}  # "quiero que sea renovable y sin permanencia"

    events = run_text(client, "quiero que sea renovable y sin permanencia")

    assert events[2] == {
        "type": "wishes",
        "service": "electricity",
        "wishes": ELECTRICITY_TODAY | agent.wishes,
        "summary": "Solo renovable · precio fijo · potencia ajustable · sin permanencia",
    }
    assert "quiero que sea renovable y sin permanencia" in agent.prompts[0]
    proposal = proposal_of(events)
    after = after_of(proposal)
    assert (after["company"], after["plan"], after["permanence_months"]) == ("Falsesa", "Tarifa Verde", 0)
    assert proposal["negotiation_note"] == "La única oferta firme dentro de tus límites."


# --- the gas scenarios, as a holder starts them from the form --------------------------------------------------------

TUR_NOT_ACCEPTED = "El precio regulado se revisa cada trimestre y no has aceptado tarifas indexadas o reguladas"
GAS_SCENARIOS = {
    "defaults": dict(  # fixed price, any permanence: the cheapest fixed gas has a permanence
        wishes={},
        winner=("Fakenosa", "catalog", "Gas Precio Fijo 12", 53.98, 647.75, 12),
        runner_up=("Galmock", "Gas Sin Permanencia", 692.95),
        excluded={(REFERENCE, TUR_NOT_ACCEPTED)},
        declined="23",
        note="La mejor de 5 ofertas firmes. Mockerdrola ha intentado retenerte, pero no llega.",
        summary="Precio fijo",
    ),
    "no_permanence": dict(
        wishes={"max_permanence_months": 0},
        winner=("Galmock", "catalog", "Gas Sin Permanencia", 57.75, 692.95, 0),
        runner_up=("Falsesa", "Gas Fijo", 739.19),
        excluded={("Fakenosa", NO_PERMANENCE), ("Fakturgy", NO_PERMANENCE), (REFERENCE, TUR_NOT_ACCEPTED)},
        declined="16",
        note="La mejor de 3 ofertas firmes. Mockerdrola ha intentado retenerte, pero no llega.",
        summary="Precio fijo · sin permanencia",
    ),
    "regulated": dict(  # the TUR is accepted: the regulated price wins
        wishes={"accept_indexed": True},
        winner=(REFERENCE, "catalog", "TUR 2 (tarifa regulada)", 46.44, 557.24, 0),
        runner_up=("Fakenosa", "Gas Precio Fijo 12", 647.75),
        excluded=set(),
        declined="37,5",
        note="La mejor de 6 ofertas firmes. Mockerdrola ha intentado retenerte, pero no llega.",
        summary="Precio fijo o regulado",
    ),
}


@pytest.mark.parametrize("name", GAS_SCENARIOS)
def test_gas_scenario_has_its_winner(client, agent, name):
    scenario = GAS_SCENARIOS[name]
    company, kind, plan, monthly, total, permanence = scenario["winner"]
    agent.wishes = GAS_TODAY | {"accept_indexed": True}  # whatever the agent sends, the holder's form wins

    events = run_goal(client, "gas", wishes=scenario["wishes"])

    assert events[0]["wishes"] == GAS_TODAY | scenario["wishes"]
    assert events[0]["summary"] == scenario["summary"]
    proposal = proposal_of(events)
    after = after_of(proposal)
    assert proposal["service"] == "gas"
    assert (after["company"], after["kind"], after["plan"], after["permanence_months"]) == (company, kind, plan, permanence)
    assert after["monthly_is_estimate"] is True
    assert after["monthly_schedule"] == [{"from_month": 1, "to_month": None, "monthly_eur": monthly}]
    assert after["total_12m_eur"] == total
    assert proposal["before_total_12m_eur"] == 783.45
    assert proposal["difference_12m_eur"] == round(total - 783.45, 2)
    assert (before_of(proposal)["kind"], before_of(proposal)["monthly_eur"]) == ("gas", 65.29)
    assert proposal["negotiation_note"] == scenario["note"]
    assert [h["label"] for h in after["highlights"]] == ["Precio", "Término fijo", "Consumo"]


@pytest.mark.parametrize("name", GAS_SCENARIOS)
def test_gas_scenario_runner_up(client, name):
    run_goal(client, "gas", wishes=GAS_SCENARIOS[name]["wishes"])

    _, runner_up = valid_offers_cheapest_first(client)[:2]

    assert (runner_up["company"], runner_up["plan"], runner_up["total_12m_eur"]) == GAS_SCENARIOS[name]["runner_up"]


@pytest.mark.parametrize("name", GAS_SCENARIOS)
def test_gas_scenario_excludes_what_breaks_the_mandate_with_a_reason(client, name):
    run_goal(client, "gas", wishes=GAS_SCENARIOS[name]["wishes"])

    excluded = market_events_of_type(client, "excluded")

    assert {(e["company"], e["reason"]) for e in excluded} == GAS_SCENARIOS[name]["excluded"]


@pytest.mark.parametrize("name", GAS_SCENARIOS)
def test_mockerdrola_declines_its_gas_with_the_discount_it_would_need(client, name):
    run_goal(client, "gas", wishes=GAS_SCENARIOS[name]["wishes"])

    assert market_events_of_type(client, "counter_declined") == [{
        "type": "counter_declined",
        "company": "Mockerdrola",
        "reason": f"Para mejorar la mejor oferta necesitaría un {GAS_SCENARIOS[name]['declined']} % y su límite es un 10 %",
    }]
    assert [e for e in market_events_of_type(client, "offer") if e["round"] == "counter"] == []


def test_only_the_companies_that_sell_gas_answer_with_one_offer_per_tariff(client):
    run_goal(client, "gas", wishes=GAS_SCENARIOS["regulated"]["wishes"])

    offers = [e["offer"] for e in market_events_of_type(client, "offer") if e["round"] == "first"]

    assert sorted((o["company"], o["plan"]) for o in offers) == sorted([
        ("Mockerdrola", "Gas Tarifa Fija"), ("Falsesa", "Gas Fijo"), ("Fakturgy", "Gas Ahorro 12"),
        ("Galmock", "Gas Sin Permanencia"), ("Fakenosa", "Gas Precio Fijo 12"), (REFERENCE, "TUR 2 (tarifa regulada)"),
    ])


def test_a_gas_offer_says_its_price_type_its_fixed_term_and_the_consumption(client):
    run_goal(client, "gas", wishes=GAS_SCENARIOS["regulated"]["wishes"])

    offers = {e["offer"]["plan"]: e["offer"] for e in market_events_of_type(client, "offer")}

    assert offers["TUR 2 (tarifa regulada)"]["highlights"] == [
        {"label": "Precio", "value": "TUR (regulada, se revisa cada trimestre)"},
        {"label": "Término fijo", "value": "5,66 €/mes"},
        {"label": "Consumo", "value": "8.052 kWh al año, 63 % calefacción"},
    ]
    assert offers["Gas Precio Fijo 12"]["highlights"][:2] == [
        {"label": "Precio", "value": "Fijo 0,053 €/kWh"},
        {"label": "Término fijo", "value": "6,90 €/mes"},
    ]
    assert offers["Gas Fijo"]["highlights"][0] == {"label": "Precio", "value": "Fijo 0,060 €/kWh"}


def test_text_mode_the_agent_translates_the_sentence_into_gas_wishes(client, agent):
    agent.service = "gas"
    agent.wishes = GAS_TODAY | {"max_permanence_months": 0}

    events = run_text(client, "gas sin permanencia")

    [understood] = [e for e in events if e["type"] == "wishes"]
    assert understood == {
        "type": "wishes", "service": "gas", "wishes": GAS_TODAY | {"max_permanence_months": 0},
        "summary": "Precio fijo · sin permanencia",
    }
    assert "gas sin permanencia" in agent.prompts[0]
    assert after_of(proposal_of(events))["company"] == "Galmock"


def test_authorizing_a_gas_proposal_changes_only_the_gas_contract(client):
    proposal = proposal_of(run_goal(client, "gas", wishes=GAS_SCENARIOS["no_permanence"]["wishes"]))

    response = client.post(f"/api/proposals/{proposal['id']}/authorize")

    electricity, gas, telecom = response.json()["services"]
    assert (electricity["company"], telecom["company"]) == ("Mockerdrola", "Mockvistar")
    assert (gas["company"], gas["plan"], gas["monthly_eur"], gas["permanence_note"]) == (
        "Galmock", "Gas Sin Permanencia", 57.75, None,
    )
    assert gas["wishes"] == GAS_TODAY
    assert market_events_of_type(client, "authorized") == [
        {"type": "authorized", "proposal_id": proposal["id"], "company": "Galmock"}
    ]


# --- authorizing and the stream of the market -----------------------------------------------------------------------


def test_authorizing_changes_only_that_contract_and_the_defaults_of_the_form(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["A"][0]))

    response = client.post(f"/api/proposals/{proposal['id']}/authorize")

    assert response.json()["status"] == "executed"
    electricity, gas, telecom = response.json()["services"]
    assert (electricity["company"], electricity["plan"]) == ("Mockerdrola", "Tarifa Precio Único")
    assert (gas["company"], gas["plan"]) == ("Mockerdrola", "Gas Tarifa Fija")
    assert (telecom["company"], telecom["monthly_eur"], telecom["permanence_note"]) == (
        "Mockafone", 68.00, "Te quedan 12 meses de permanencia",
    )
    assert telecom["monthly_schedule"] == [
        {"from_month": 1, "to_month": 12, "monthly_eur": 68.00},
        {"from_month": 13, "to_month": None, "monthly_eur": 85.00},
    ]
    assert client.get("/api/services").json()["services"][2] == telecom
    assert telecom["wishes"] == telecom_wishes(mobile_lines=3, tv="series")
    assert market_events_of_type(client, "authorized") == [
        {"type": "authorized", "proposal_id": proposal["id"], "company": "Mockafone"}
    ]


def test_discarding_a_proposal_answers_204_and_tells_the_feed_once(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["A"][0]))

    first = client.post(f"/api/proposals/{proposal['id']}/discard")
    again = client.post(f"/api/proposals/{proposal['id']}/discard")

    assert (first.status_code, first.content) == (204, b"")
    assert again.status_code == 204
    assert market_events_of_type(client, "discarded") == [{"type": "discarded", "proposal_id": proposal["id"]}]
    assert market_events(client)[-1] == {"type": "discarded", "proposal_id": proposal["id"]}


def test_a_discarded_proposal_cannot_be_authorized_and_nothing_changes(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["A"][0]))
    today = client.get("/api/services").json()

    client.post(f"/api/proposals/{proposal['id']}/discard")
    response = client.post(f"/api/proposals/{proposal['id']}/authorize")

    assert (response.status_code, response.json()) == (410, {"error": "proposal discarded"})
    assert client.get("/api/services").json() == today
    assert market_events_of_type(client, "authorized") == []


def test_an_authorized_proposal_cannot_be_discarded(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["A"][0]))
    client.post(f"/api/proposals/{proposal['id']}/authorize")

    response = client.post(f"/api/proposals/{proposal['id']}/discard")

    assert (response.status_code, response.json()) == (409, {"error": "already authorized"})
    assert market_events_of_type(client, "discarded") == []


def test_discarding_an_unknown_proposal_is_a_404(client):
    response = client.post("/api/proposals/p-404/discard")

    assert (response.status_code, response.json()) == (404, {"error": "unknown proposal"})


def test_the_screen_endpoint_answers_204_and_tells_the_feed_in_order(client):
    assert client.post("/api/screen", json={"view": "how"}).status_code == 204
    assert client.post("/api/screen", json={"view": "market"}).status_code == 204

    assert market_events(client) == [
        {"type": "reset"}, {"type": "screen", "view": "how"}, {"type": "screen", "view": "market"}]


def test_the_screen_endpoint_rejects_anything_else_and_publishes_nothing(client):
    for body in ({"view": "other"}, {"view": None}, {}, [], "how"):
        assert client.post("/api/screen", json=body).status_code == 400, body
    assert client.post("/api/screen", content=b"not json").status_code == 400

    assert market_events(client) == [{"type": "reset"}]


def test_a_reset_clears_the_screen_event_from_the_replay(client):
    client.post("/api/screen", json={"view": "how"})
    client.post("/api/reset")

    assert market_events(client) == [{"type": "reset"}]


def test_market_feed_tells_the_whole_story_in_order(client):
    run_goal(client, "telecom", wishes=SCENARIOS["A"][0])

    types = [event["type"] for event in market_events(client) if event["type"] != "tool_call"]  # see test_tool_calls

    assert types[:2] == ["reset", "negotiation"]
    assert types[2:5] == ["step", "step", "offer"]
    assert types.index("no_offer") < types.index("step", 5) < types.index("counter_declined") < types.index("proposal")
    assert types[-1] == "proposal"
    assert "This line arrives after the proposal and must not be shown." not in str(market_events(client))


def test_market_feed_replays_for_a_late_dashboard_and_restarts_on_reset(client):
    run_goal(client, "telecom", wishes=SCENARIOS["A"][0])

    assert market_events(client) == market_events(client)
    assert len(market_events(client)) > 10
    assert client.post("/api/reset").status_code == 204
    assert market_events(client) == [{"type": "reset"}]


def test_market_feed_never_closes_and_delivers_what_happens_next(client):
    async def watch_then_act() -> list[dict]:
        feed = client.app.state.feed
        stream = feed.stream()
        assert await anext(stream) == {"type": "reset"}
        waiting = asyncio.create_task(anext(stream))
        await asyncio.sleep(0.05)
        assert not waiting.done()
        feed.on_event(AgentStep("Hola"))
        return [await asyncio.wait_for(waiting, timeout=2)]

    assert client.portal.call(watch_then_act) == [{"type": "step", "text": "Hola"}]


def test_a_goal_that_never_proposes_ends_in_a_friendly_error_on_both_streams(client, agent):
    agent.propose = False

    events = run_goal(client, "telecom", wishes=SCENARIOS["A"][0])

    error = {"type": "error", "message": "El agente no ha podido terminar. Vuelve a intentarlo."}
    assert events[-1] == error
    assert market_events(client)[-1] == error


def test_reconnecting_to_a_goal_replays_its_events(client):
    goal_id = start_goal(client, "telecom", wishes=SCENARIOS["D"][0])

    assert phone_events(client, goal_id) == phone_events(client, goal_id)


def test_reset_restores_the_initial_contracts(client):
    proposal = proposal_of(run_goal(client, "telecom", wishes=SCENARIOS["A"][0]))
    client.post(f"/api/proposals/{proposal['id']}/authorize")

    assert client.post("/api/reset").status_code == 204

    assert client.get("/api/services").json()["services"][2]["company"] == "Mockvistar"


# --- requests the service refuses -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"service": "make_coffee", "wishes": {}},
        {"wishes": {}},
        {"service": "telecom"},
        {"service": "telecom", "wishes": {}, "text": "hola"},
        {"service": "telecom", "text": "  "},
        {"text": ""},
        {"text": 7},
        {"text": "hola", "wishes": {}},
        {"text": None},
        {"service": "telecom", "wishes": {"mobile_lines": 9}},
        {"service": "telecom", "wishes": {"fiber_mbps": 0, "mobile_lines": 0, "tv": "none"}},
        {"service": "telecom", "wishes": {"max_permanence_months": 7}},
        {"service": "telecom", "wishes": "much"},
        {"service": "gas", "wishes": {"max_permanence_months": 7}},
        ["not", "an", "object"],
    ],
)
def test_invalid_goals_are_rejected(client, body):
    assert client.post("/api/goals", json=body).status_code == 400


def test_a_second_goal_while_one_runs_is_rejected(client, agent):
    agent.propose = False

    async def never_ends(prompt):
        await asyncio.sleep(3600)
        yield ""

    agent.run = never_ends
    start_goal(client, "telecom", wishes={})

    assert client.post("/api/goals", json={"service": "telecom", "wishes": {}}).status_code == 409


def test_unknown_goal_and_unknown_proposal(client):
    assert client.get("/api/goals/g-404/events").status_code == 404
    assert client.post("/api/proposals/p-404/authorize").status_code == 404
