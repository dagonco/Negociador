"""The energy negotiation (electricity and gas together) over HTTP, with the scripted agent that uses the real MCP tools:
the market's luz y gas rows A to F as the holder starts them, what the phone and the dashboard see, and what the
agent reads."""

import asyncio

import pytest

from conftest import market_events, market_events_of_type, only_change, proposal_of, run_goal, run_text

ENERGY_TODAY = {
    "renewable_only": False, "accept_indexed": False, "max_permanence_months": 24, "adjust_power": True,
    "consumption_months": 12,
}
GAS_TODAY = {"accept_indexed": False, "max_permanence_months": 24}
TODAY_ELECTRICITY, TODAY_GAS = 1242.71, 783.45
PERMANENCE_12 = "Exige 12 meses de permanencia y tu límite es sin permanencia"
SPLIT, PACK, RETENTION = "split", "pack", "retention"
REFERENCE = "Comercializadora de referencia"

# Each row: what the holder asks, the winning combination (kind, title, its two offers as (company, plan, first year),
# the monthly estimate and the first year) and the runner-up (title, first year, gap to the best), as the market
# feed ranks them.
ROWS = {
    "A": dict(  # defaults: splitting across two companies beats every pack
        wishes={},
        kind=SPLIT,
        title="Luz con Repsmock y gas con Fakenosa",
        offers=[("Repsmock", "Tarifa Energía Barata 12", 1006.64), ("Fakenosa", "Gas Precio Fijo 12", 647.75)],
        monthly=137.87,
        total=1654.39,
        versus_today=-371.77,
        runner_up=("Pack Dúo de Falsesa", 1677.96, 23.57),
        contrast="Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa).",
        declined="10,5",
        note="La mejor de 4 combinaciones de luz y gas. Mockerdrola ha intentado retenerte, pero no llega.",
    ),
    "B": dict(  # no permanence: Mockerdrola retains the holder with a pack
        wishes={"max_permanence_months": 0},
        kind=RETENTION,
        title="Pack Luz y Gas Fidelidad de Mockerdrola",
        offers=[("Mockerdrola", "Tarifa Tres Tramos Fidelidad", None), ("Mockerdrola", "Gas Tarifa Fija Fidelidad", None)],
        monthly=139.12,
        total=1669.43,
        versus_today=-356.73,
        runner_up=("Pack Dúo de Falsesa", 1677.96, 8.53),
        contrast="El Pack Luz y Gas Fidelidad de Mockerdrola ahorra 79,28 € al año frente a la mejor opción por separado.",
        declined=None,
        note="La mejor de 4 combinaciones de luz y gas. Mockerdrola ha mejorado la suya para que te quedes.",
    ),
    "C": dict(  # indexed and regulated accepted: two regulated contracts from the reference retailer
        wishes={"accept_indexed": True},
        kind=SPLIT,
        title=f"Luz y gas con {REFERENCE}",
        offers=[(REFERENCE, "PVPC (tarifa regulada)", 975.43), (REFERENCE, "TUR 2 (tarifa regulada)", 557.24)],
        monthly=127.73,
        total=1532.67,
        versus_today=-493.49,
        runner_up=("Pack Dúo de Falsesa", 1677.96, 145.29),
        contrast="Por separado ahorras 145,29 € al año frente al mejor pack (Pack Dúo de Falsesa).",
        declined="19",
        note="La mejor de 4 combinaciones de luz y gas. Mockerdrola ha intentado retenerte, pero no llega.",
    ),
    "D": dict(  # renewable only: Falsesa's pack beats splitting
        wishes={"renewable_only": True},
        kind=PACK,
        title="Pack Dúo de Falsesa",
        offers=[("Falsesa", "Tarifa Verde", None), ("Falsesa", "Gas Fijo", None)],
        monthly=141.66,
        total=1699.89,
        versus_today=-326.27,
        runner_up=("Luz con Falsesa y gas con Fakenosa", 1726.78, 26.89),
        contrast="El Pack Dúo de Falsesa ahorra 26,89 € al año frente a la mejor opción por separado.",
        declined=None,
        note="La mejor de 3 combinaciones de luz y gas.",
    ),
    "E": dict(  # the holder keeps the 4.6 kW: Fakturgy electricity with Fakenosa gas
        wishes={"adjust_power": False},
        kind=SPLIT,
        title="Luz con Fakturgy y gas con Fakenosa",
        offers=[("Fakturgy", "Tarifa Ahorro 12", 1068.26), ("Fakenosa", "Gas Precio Fijo 12", 647.75)],
        monthly=143.00,
        total=1716.01,
        versus_today=-310.15,
        runner_up=("Pack Dúo de Falsesa", 1732.95, 16.94),
        contrast="Por separado ahorras 16,94 € al año frente al mejor pack (Pack Dúo de Falsesa).",
        declined="10,5",
        note="La mejor de 4 combinaciones de luz y gas. Mockerdrola ha intentado retenerte, pero no llega.",
    ),
}


def ranking_of(client, round: str = "first") -> dict:
    return next(e for e in market_events_of_type(client, "combinations") if e["round"] == round)


@pytest.mark.parametrize("name", ROWS)
def test_energy_row_has_its_winner(client, agent, name):
    row = ROWS[name]
    agent.wishes = ENERGY_TODAY | {"renewable_only": True}  # whatever the agent sends, the holder's form wins

    events = run_goal(client, "energy", wishes=row["wishes"])

    assert [e["type"] for e in events] == ["wishes", "step", "step", "step", "proposal"]
    assert events[0]["wishes"] == ENERGY_TODAY | row["wishes"]
    proposal = proposal_of(events)
    assert (proposal["service"], proposal["kind"], proposal["title"]) == ("energy", row["kind"], row["title"])
    assert [(c["service"], c["after"]["company"], c["after"]["plan"]) for c in proposal["changes"]] == [
        ("electricity", *row["offers"][0][:2]),
        ("gas", *row["offers"][1][:2]),
    ]
    for change, (_, _, total) in zip(proposal["changes"], row["offers"]):
        if total is not None:
            assert change["after"]["total_12m_eur"] == total
        assert change["after"]["service"] == change["service"]
        assert change["before"]["kind"] == change["service"]
    assert proposal["after_monthly_eur"] == row["monthly"]
    assert proposal["after_total_12m_eur"] == row["total"]
    assert proposal["before_total_12m_eur"] == round(TODAY_ELECTRICITY + TODAY_GAS, 2) == 2026.16
    assert proposal["before_monthly_eur"] == 168.85
    assert proposal["difference_12m_eur"] == row["versus_today"]
    today = {"electricity": TODAY_ELECTRICITY, "gas": TODAY_GAS}
    assert [c["difference_12m_eur"] for c in proposal["changes"]] == [
        round(c["after"]["total_12m_eur"] - today[c["service"]], 2) for c in proposal["changes"]
    ]
    assert proposal["monthly_is_estimate"] is True
    assert proposal["contrast"] == row["contrast"]
    assert proposal["negotiation_note"] == row["note"]
    assert proposal["wishes_summary"] == events[0]["summary"]


@pytest.mark.parametrize("name", ROWS)
def test_energy_row_runner_up_and_the_ranking_the_dashboard_draws(client, name):
    row = ROWS[name]
    run_goal(client, "energy", wishes=row["wishes"])

    ranking = ranking_of(client, "counter")
    winner, runner_up = ranking["combinations"][:2]

    assert (winner["rank"], winner["kind"], winner["title"], winner["total_12m_eur"], winner["behind_best_eur"]) == (
        1, row["kind"], row["title"], row["total"], 0.0,
    )
    assert (runner_up["rank"], runner_up["title"], runner_up["total_12m_eur"], runner_up["behind_best_eur"]) == (
        2, *row["runner_up"],
    )
    assert winner["monthly_eur"] == row["monthly"]
    assert winner["difference_12m_eur"] == row["versus_today"]
    assert winner["monthly_is_estimate"] is True
    assert [(p["service"], p["company"], p["plan"]) for p in winner["parts"]] == [
        ("electricity", *row["offers"][0][:2]),
        ("gas", *row["offers"][1][:2]),
    ]
    assert ranking["today_total_12m_eur"] == 2026.16
    assert ranking["today_monthly_eur"] == 168.85
    assert ranking["best_split_id"] in {c["id"] for c in ranking["combinations"] if c["kind"] == "split"}


@pytest.mark.parametrize("name", ROWS)
def test_mockerdrola_declines_with_the_discount_it_would_need_or_retains(client, name):
    run_goal(client, "energy", wishes=ROWS[name]["wishes"])

    declined = market_events_of_type(client, "counter_declined")

    needed = ROWS[name]["declined"]
    assert declined == ([] if needed is None else [{
        "type": "counter_declined",
        "company": "Mockerdrola",
        "reason": f"Para mejorar la mejor oferta necesitaría un {needed} % y su límite es un 10 %",
    }])


def test_the_market_feed_sends_the_combinations_after_each_round_in_order(client):
    run_goal(client, "energy", wishes=ROWS["A"]["wishes"])

    events = [e for e in market_events(client) if e["type"] != "tool_call"]  # see test_tool_calls

    types = [e["type"] for e in events]
    assert types[:2] == ["reset", "negotiation"]
    assert events[1]["service"] == "energy"
    assert events[1]["summary"] == "Luz y gas · precio fijo · potencia ajustable"
    first, counter = [i for i, t in enumerate(types) if t == "combinations"]
    assert [e["round"] for e in events if e["type"] == "combinations"] == ["first", "counter"]
    assert max(i for i, e in enumerate(events) if e["type"] == "offer" and e["round"] == "first") < first
    assert first < types.index("counter_declined") < counter < types.index("proposal") == len(types) - 1
    ranking = ranking_of(client)
    assert (ranking["best_split_id"], ranking["best_pack_id"]) == (
        ranking["combinations"][0]["id"], ranking["combinations"][1]["id"],
    )
    assert ranking["contrast"] == ROWS["A"]["contrast"]
    assert [c["kind_label"] for c in ranking["combinations"][:2]] == ["Por separado", "Pack"]
    proposal = market_events_of_type(client, "proposal")[0]["proposal"]
    assert proposal["title"] in {c["title"] for c in ranking["combinations"]}  # the dashboard matches them by title


def test_the_retention_pack_is_ranked_in_the_counter_round_and_is_labelled(client):
    run_goal(client, "energy", wishes=ROWS["B"]["wishes"])

    first, counter = ranking_of(client), ranking_of(client, "counter")

    assert "retention" not in {c["kind"] for c in first["combinations"]}
    retention = next(c for c in counter["combinations"] if c["kind"] == "retention")
    assert (retention["kind_label"], retention["rank"], retention["title"]) == (
        "Retención de tu compañía", 1, "Pack Luz y Gas Fidelidad de Mockerdrola",
    )
    assert counter["best_pack_id"] == retention["id"]


def test_offers_and_exclusions_carry_their_service_and_their_pack(client):
    run_goal(client, "energy", wishes=ROWS["B"]["wishes"])

    offers = {e["offer"]["id"]: e["offer"] for e in market_events_of_type(client, "offer")}
    excluded = market_events_of_type(client, "excluded")

    assert {o["service"] for o in offers.values()} == {"electricity", "gas"}
    assert {o["kind"] for o in offers.values() if o["pack"]} == {"pack", "retention"}
    packs: dict[str, list[dict]] = {}
    for offer in offers.values():
        if offer["pack"]:
            packs.setdefault(offer["pack"]["id"], []).append(offer)
    assert all(sorted(o["service"] for o in pair) == ["electricity", "gas"] for pair in packs.values())
    assert all({"service", "pack"} <= set(e) for e in excluded)
    assert {(e["company"], e["service"], e["pack"], e["reason"]) for e in excluded if e["company"] == "Fakturgy"} == {
        ("Fakturgy", "electricity", None, PERMANENCE_12), ("Fakturgy", "gas", None, PERMANENCE_12),
    }
    assert {e["offer_id"] for e in excluded} <= set(offers)


def test_a_pack_proposal_lists_both_changes_of_one_company_and_a_singular_seal_per_company(client):
    proposal = proposal_of(run_goal(client, "energy", wishes=ROWS["D"]["wishes"]))

    assert [c["after"]["pack"] for c in proposal["changes"]] == [proposal["changes"][0]["after"]["pack"]] * 2
    assert proposal["changes"][0]["after"]["pack"]["name"] == "Pack Dúo"
    seal = next(s for s in proposal["seals"] if s["kind"] == "authentic_offer")
    assert seal["detail"] == "Firmada por Falsesa y firme durante 24 horas."


def test_a_split_proposal_names_both_companies_in_the_seal(client):
    proposal = proposal_of(run_goal(client, "energy", wishes={}))

    seal = next(s for s in proposal["seals"] if s["kind"] == "authentic_offer")
    assert seal["detail"] == "Firmadas por Repsmock y Fakenosa y firmes durante 24 horas."


def test_energy_proposal_has_the_shape_of_the_contract(client):
    proposal = proposal_of(run_goal(client, "energy", wishes={}))

    assert set(proposal) == {
        "id", "service", "wishes_summary", "kind", "title", "changes", "before_monthly_eur", "after_monthly_eur",
        "monthly_is_estimate", "before_total_12m_eur", "after_total_12m_eur", "difference_12m_eur", "contrast", "why",
        "negotiation_note", "seals",
    }
    assert proposal["why"] == "Pagas poco."
    assert all(set(change) == {"service", "before", "after", "difference_12m_eur"} for change in proposal["changes"])
    electricity, gas = proposal["changes"]
    assert (electricity["before"]["company"], electricity["before"]["plan"]) == ("Mockerdrola", "Tarifa Precio Único")
    assert (gas["before"]["company"], gas["before"]["plan"]) == ("Mockerdrola", "Gas Tarifa Fija")
    assert {"label": "Potencia", "value": "3,45 kW (hoy 4,6 kW)"} in electricity["after"]["highlights"]


# --- row F: gas alone is one service with the same proposal ---------------------------------------------------------


def test_energy_row_f_gas_alone_is_a_proposal_with_one_change(client, agent):
    agent.wishes = GAS_TODAY | {"accept_indexed": True}

    events = run_goal(client, "gas", wishes={"max_permanence_months": 0})

    proposal = proposal_of(events)
    change = only_change(proposal)
    assert (proposal["service"], proposal["kind"], proposal["title"], proposal["contrast"]) == (
        "gas", "single", "Galmock, Gas Sin Permanencia", None,
    )
    assert (change["service"], change["after"]["company"], change["after"]["total_12m_eur"]) == ("gas", "Galmock", 692.95)
    assert (proposal["before_monthly_eur"], proposal["after_monthly_eur"]) == (65.29, 57.75)
    assert (proposal["before_total_12m_eur"], proposal["after_total_12m_eur"], proposal["difference_12m_eur"]) == (
        TODAY_GAS, 692.95, -90.50,
    )
    assert market_events_of_type(client, "combinations") == []
    assert market_events_of_type(client, "counter_declined")[0]["reason"].startswith("Para mejorar la mejor oferta necesitaría un 16 %")
    [excluded_tur] = [e for e in market_events_of_type(client, "excluded") if e["company"] == REFERENCE]
    assert (excluded_tur["service"], excluded_tur["pack"]) == ("gas", None)


# --- text mode, limits and refused requests -------------------------------------------------------------------------


def test_text_mode_the_agent_translates_the_sentence_into_energy_wishes(client, agent):
    agent.service = "energy"
    agent.wishes = ENERGY_TODAY | {"max_permanence_months": 0}  # "luz y gas, sin permanencia"

    events = run_text(client, "luz y gas, sin permanencia")

    [understood] = [e for e in events if e["type"] == "wishes"]
    assert understood == {
        "type": "wishes",
        "service": "energy",
        "wishes": ENERGY_TODAY | {"max_permanence_months": 0},
        "summary": "Luz y gas · precio fijo · potencia ajustable · sin permanencia",
    }
    assert "luz y gas, sin permanencia" in agent.prompts[0]
    assert proposal_of(events)["title"] == ROWS["B"]["title"]
    negotiations = market_events_of_type(client, "negotiation")
    assert [(n["service"], n["source"]) for n in negotiations] == [(None, "text"), ("energy", "text")]


def test_the_form_prompt_for_energy_carries_the_final_wishes(client, agent):
    run_goal(client, "energy", wishes={"renewable_only": True})

    assert "Luz y gas · solo renovable · precio fijo · potencia ajustable" in agent.prompts[0]
    assert '"renewable_only": true' in agent.prompts[0]


@pytest.mark.parametrize(
    "body",
    [
        {"service": "energy", "wishes": {"max_permanence_months": 7}},
        {"service": "energy", "wishes": {"max_monthly_eur": 100, "renewable_only": "maybe"}},
        {"service": "energy"},
        {"service": "energy", "wishes": {}, "text": "hola"},
        {"service": "energy", "text": " "},
        {"service": "electricity and gas", "wishes": {}},
    ],
)
def test_invalid_energy_goals_are_rejected(client, body):
    assert client.post("/api/goals", json=body).status_code == 400


# --- authorizing: one tap changes both contracts -------------------------------------------------------------------


def test_authorizing_a_split_changes_both_contracts_and_leaves_telecom(client):
    proposal = proposal_of(run_goal(client, "energy", wishes={}))

    response = client.post(f"/api/proposals/{proposal['id']}/authorize")

    body = response.json()
    assert body["status"] == "executed"
    electricity, gas, telecom = body["services"]
    assert (electricity["company"], electricity["plan"], electricity["monthly_eur"]) == (
        "Repsmock", "Tarifa Energía Barata 12", 83.89,
    )
    assert (gas["company"], gas["plan"], gas["monthly_eur"]) == ("Fakenosa", "Gas Precio Fijo 12", 53.98)
    assert (gas["permanence_note"], electricity["permanence_note"]) == ("Te quedan 12 meses de permanencia",) * 2
    assert (telecom["company"], telecom["plan"]) == ("Mockvistar", "Fusión 2 líneas")
    assert [s["pack_note"] for s in body["services"]] == [None, None, None]
    assert body["energy"]["together_by_default"] is False
    current = client.get("/api/services").json()
    assert (current["services"], current["energy"]) == (body["services"], body["energy"])
    assert market_events_of_type(client, "authorized") == [
        {"type": "authorized", "proposal_id": proposal["id"], "company": "Repsmock y Fakenosa"}
    ]


def test_authorizing_a_pack_shows_the_pack_on_both_cards_and_defaults_the_form_to_energy(client):
    proposal = proposal_of(run_goal(client, "energy", wishes=ROWS["D"]["wishes"]))

    body = client.post(f"/api/proposals/{proposal['id']}/authorize").json()

    electricity, gas, telecom = body["services"]
    assert (electricity["company"], gas["company"]) == ("Falsesa", "Falsesa")
    assert electricity["pack_note"] == gas["pack_note"] == "Pack Dúo: luz y gas con Falsesa"
    assert telecom["pack_note"] is None
    assert body["energy"]["together_by_default"] is True
    assert body["energy"]["wishes"] == ENERGY_TODAY
    assert client.get("/api/services").json()["energy"]["together_by_default"] is True
    assert market_events_of_type(client, "authorized")[0]["company"] == "Falsesa"


def test_reset_forgets_the_pack(client):
    proposal = proposal_of(run_goal(client, "energy", wishes=ROWS["D"]["wishes"]))
    client.post(f"/api/proposals/{proposal['id']}/authorize")

    client.post("/api/reset")

    body = client.get("/api/services").json()
    assert body["energy"]["together_by_default"] is False
    assert [s["pack_note"] for s in body["services"]] == [None, None, None]


# --- what the agent reads -----------------------------------------------------------------------------------------


def call(client, tool: str, **arguments) -> dict:
    return asyncio.run(client.app.state.mcp.call_tool(tool, arguments)).structured_content


def test_the_agent_reads_the_energy_block_with_the_total_and_the_price_in_words(client):
    services = call(client, "get_current_services")

    assert services["energy"] == {
        "wishes": ENERGY_TODAY,
        "total_12m_eur": 2026.16,
        "price_text": "unos 169 € al mes (luz unos 104 €, gas unos 65 €)",
    }
    assert services["gas"]["price_text"] == "unos 65 € al mes"


def test_request_offers_for_energy_returns_the_ranked_combinations_ready_to_read(client):
    answer = call(client, "request_offers", service="energy", wishes={})

    assert "offers" not in answer
    first, second, *_ = answer["combinations"]
    assert [first["rank"], second["rank"]] == [1, 2]
    assert (first["kind"], first["title"], first["total_12m_eur"], first["behind_best_eur"]) == (
        "split", "Luz con Repsmock y gas con Fakenosa", 1654.39, 0.0,
    )
    assert first["price_text"] == "unos 138 € al mes (luz unos 84 €, gas unos 54 €)"
    assert (first["permanence_months"], first["difference_12m_eur"]) == (12, -371.77)
    assert second["behind_best_eur"] == 23.57
    electricity, gas = first["offers"]
    assert (electricity["service"], gas["service"]) == ("electricity", "gas")
    assert {"label": "Potencia", "value": "3,45 kW (hoy 4,6 kW)"} in electricity["highlights"]
    assert electricity["difference_12m_eur"] == -236.07 and gas["difference_12m_eur"] == -135.7
    assert answer["contrast_text"] == ROWS["A"]["contrast"]
    assert {(e["company"], e["service"]) for e in answer["excluded"]} == {
        ("Falsesa", "electricity"), (REFERENCE, "electricity"), (REFERENCE, "gas"),
    }
    assert answer["no_offer"] == []
    assert answer["wishes_summary"] == "Luz y gas · precio fijo · potencia ajustable"


def test_request_counteroffers_for_energy_returns_the_ranking_again_and_what_was_declined(client):
    call(client, "request_offers", service="energy", wishes={})

    answer = call(client, "request_counteroffers")

    assert "counter_offers" not in answer
    assert answer["declined"][0]["company"] == "Mockerdrola"
    assert answer["combinations"][0]["title"] == "Luz con Repsmock y gas con Fakenosa"
    assert answer["contrast_text"] == ROWS["A"]["contrast"]


def test_request_counteroffers_in_row_b_adds_the_retention_combination_at_rank_one(client):
    call(client, "request_offers", service="energy", wishes={"max_permanence_months": 0})

    answer = call(client, "request_counteroffers")

    assert answer["declined"] == []
    best = answer["combinations"][0]
    assert (best["rank"], best["kind"], best["total_12m_eur"]) == (1, "retention", 1669.43)
    assert [o["kind"] for o in best["offers"]] == ["retention", "retention"]


def test_propose_takes_exactly_one_id_and_a_combination_only_in_an_energy_negotiation(client):
    ranking = call(client, "request_offers", service="energy", wishes={})["combinations"]
    pack_offer_id = next(c for c in ranking if c["kind"] == "pack")["offers"][0]["id"]

    for arguments in (
        {"why": "x"},
        {"why": "x", "offer_id": pack_offer_id, "combination_id": ranking[0]["combination_id"]},
        {"why": "x", "offer_id": pack_offer_id},  # an offer of a pack cannot be proposed alone
        {"why": "x", "combination_id": "c-404"},
    ):
        with pytest.raises(Exception, match="offer_id|Unknown id"):
            call(client, "propose", **arguments)
    assert market_events_of_type(client, "proposal") == []

    call(client, "propose", why="Pagas poco.", combination_id=ranking[1]["combination_id"])
    assert market_events_of_type(client, "proposal")[0]["proposal"]["title"] == "Pack Dúo de Falsesa"


def test_a_combination_id_means_nothing_for_one_service(client):
    call(client, "request_offers", service="gas", wishes={})

    with pytest.raises(Exception, match="Unknown id"):
        call(client, "propose", why="x", combination_id="c-1")


def test_the_agent_cannot_propose_an_excluded_offer_of_an_energy_negotiation(client):
    call(client, "request_offers", service="energy", wishes={"max_permanence_months": 0})
    excluded = market_events_of_type(client, "excluded")[0]["offer_id"]

    with pytest.raises(Exception, match="outside the holder's limits"):
        call(client, "propose", why="x", offer_id=excluded)


def test_a_goal_that_never_proposes_ends_with_an_error_in_an_energy_negotiation(client, agent):
    agent.propose = False

    events = run_goal(client, "energy", wishes={})

    assert events[-1] == {"type": "error", "message": "El agente no ha podido terminar. Vuelve a intentarlo."}
