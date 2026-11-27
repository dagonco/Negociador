"""Electricity and gas negotiated together, through the market: the luz y gas rows A to E."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from negotiator import seed
from negotiator.events import Authorized, CombinationsRanked, CounterDeclined, Excluded, OfferIssued
from negotiator.market import Market, NothingToChange, OfferExcluded, ProposalExpired, UnknownOffer
from negotiator.packs import CombinationKind, PackPolicy
from negotiator.protocol import NegotiationKind, OfferKind, ServiceKind
from negotiator.wishes import ElectricityWishes, EnergyWishes, GasWishes

ELECTRICITY, GAS = ServiceKind.ELECTRICITY, ServiceKind.GAS
ENERGY = NegotiationKind.ENERGY
TODAY_TOTAL = 2026.16
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)


class Recorder:
    def __init__(self) -> None:
        self.events = []

    def on_event(self, event) -> None:
        self.events.append(event)

    def of(self, kind: type) -> list:
        return [event for event in self.events if isinstance(event, kind)]


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


def build(listener=None, clock=None) -> Market:
    return seed.build_market(clock or Clock(), listener)


def negotiate(wishes: EnergyWishes, listener=None):
    """What the agent does: ask for offers, then for counter-offers. Returns the market and both results."""
    market = build(listener)
    first = market.request_offers(ENERGY, wishes)
    counters = market.request_counteroffers()
    return market, first, counters


def summary(ranked):
    return [(item.combination.kind, item.combination.title, item.combination.total_12m_eur) for item in ranked]


def declined_reason(counters) -> str:
    assert len(counters.declined) == 1 and not counters.offers
    return counters.declined[0].reason


# --- the first round -----------------------------------------------------------------------------------------------


def test_every_company_quotes_each_supply_it_sells_and_the_pack_sellers_add_their_packs():
    result = build().request_offers(ENERGY, EnergyWishes())

    singles = {(o.service, o.company_id) for o in result.offers if o.pack is None}
    packs = [o for o in result.offers if o.pack is not None]
    assert (ELECTRICITY, "repsmock") in singles and (GAS, "galmock") in singles and (GAS, "fakenosa") in singles
    assert (GAS, "repsmock") not in singles and (ELECTRICITY, "galmock") not in singles
    assert {(o.company_id, o.pack.name) for o in packs} == {
        ("mockerdrola", "Pack Luz y Gas"),
        ("falsesa", "Pack Dúo"),
        ("fakturgy", "Pack Ahorro Luz y Gas 12"),
    }
    assert {o.kind for o in packs} == {OfferKind.PACK}
    assert all(sum(1 for p in packs if p.pack.id == o.pack.id) == 2 for o in packs)  # two offers per pack


def test_the_offers_of_a_pack_carry_the_pack_discount_and_the_longest_permanence():
    result = build().request_offers(ENERGY, EnergyWishes())
    falsesa = [o for o in result.offers if o.pack and o.company_id == "falsesa"]
    fakturgy = [o for o in result.offers if o.pack and o.company_id == "fakturgy"]

    assert {o.service for o in falsesa} == {ELECTRICITY, GAS}
    assert next(o for o in falsesa if o.service is GAS).plan.tariff.variable_eur_per_kwh == 0.0534  # 0.0600 less 11 %
    assert [o.permanence_months for o in fakturgy] == [12, 12]


def test_the_limits_apply_to_both_supplies_and_to_packs_with_spanish_reasons():
    result = build().request_offers(ENERGY, EnergyWishes(max_permanence_months=0))

    reasons = {(e.offer.service, e.offer.company_id, bool(e.offer.pack)): e.reason for e in result.excluded}
    permanence = "Exige 12 meses de permanencia y tu límite es sin permanencia"
    assert reasons[(GAS, "fakenosa", False)] == permanence
    assert reasons[(ELECTRICITY, "repsmock", False)] == permanence
    assert reasons[(GAS, "reference", False)] == (
        "El precio regulado se revisa cada trimestre y no has aceptado tarifas indexadas o reguladas"
    )
    assert reasons[(ELECTRICITY, "falsesa", False)] == (
        "El precio sigue al mercado mayorista y no has aceptado tarifas indexadas"
    )


def test_a_pack_that_breaks_a_limit_is_excluded_whole_with_one_event_per_offer():
    recorder = Recorder()
    market = build(recorder)
    falsesa = market.company("falsesa")
    market._companies["falsesa"] = replace(falsesa, pack=PackPolicy("Pack Largo", 6, 11, permanence_months=12))

    result = market.request_offers(ENERGY, EnergyWishes(max_permanence_months=0))

    long_pack = [e for e in result.excluded if e.offer.pack]
    assert [(e.offer.company_id, e.offer.service) for e in long_pack] == [("falsesa", ELECTRICITY), ("falsesa", GAS)]
    assert {e.reason for e in long_pack} == {"Exige 12 meses de permanencia y tu límite es sin permanencia"}
    assert long_pack[0].offer.pack == long_pack[1].offer.pack
    assert [e for e in recorder.of(Excluded) if e.offer.pack] == long_pack
    assert "Pack Largo" not in {item.combination.pack_name for item in result.combinations}
    with pytest.raises(OfferExcluded):
        market.propose(long_pack[0].offer.id, "why")


def test_the_combinations_are_ranked_and_announced_after_each_round():
    recorder = Recorder()
    market = build(recorder)

    first = market.request_offers(ENERGY, EnergyWishes())
    market.request_counteroffers()

    announced = recorder.of(CombinationsRanked)
    assert [(event.round, event.today_total_12m_eur, event.today_monthly_eur) for event in announced] == [
        ("first", TODAY_TOTAL, 168.85),
        ("counter", TODAY_TOTAL, 168.85),
    ]
    event = announced[0]
    assert event.combinations == first.combinations
    assert [item.rank for item in event.combinations] == [1, 2, 3, 4]
    assert event.contrast == first.contrast
    best_pack = next(i for i in event.combinations if i.combination.kind is CombinationKind.PACK)
    best_split = next(i for i in event.combinations if i.combination.kind is CombinationKind.SPLIT)
    assert (event.best_pack_id, event.best_split_id) == (best_pack.id, best_split.id)
    assert recorder.events.index(event) > max(recorder.events.index(e) for e in recorder.of(OfferIssued)[:-3])


def test_a_combination_keeps_its_id_between_rounds():
    market = build()
    first = market.request_offers(ENERGY, EnergyWishes())

    counter = market.request_counteroffers()

    assert {item.id for item in first.combinations} <= {item.id for item in counter.combinations}
    assert len({item.id for item in counter.combinations}) == len(counter.combinations)


# --- rows A to E ---------------------------------------------------------------------------------------------------


def test_row_a_the_split_wins_by_23_57_and_mockerdrola_would_need_10_5_percent():
    _, first, counters = negotiate(EnergyWishes())

    ranked = counters.combinations
    assert summary(ranked[:2]) == [
        (CombinationKind.SPLIT, "Luz con Repsmock y gas con Fakenosa", 1654.39),
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1677.96),
    ]
    assert [item.behind_best_eur for item in ranked[:2]] == [0.0, 23.57]
    assert ranked[0].difference_12m_eur == -371.77
    assert (ranked[0].combination.monthly_eur, ranked[0].combination.permanence_months) == (137.87, 12)
    assert [o.plan.tariff.name for o in ranked[0].offers] == ["Tarifa Energía Barata 12", "Gas Precio Fijo 12"]
    assert ranked[0].offers[0].plan.power_kw == 3.45
    assert counters.contrast == "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa)."
    assert declined_reason(counters) == "Para mejorar la mejor oferta necesitaría un 10,5 % y su límite es un 10 %"
    assert first.combinations == ranked  # nothing changed: Mockerdrola declined


def test_row_b_mockerdrola_retains_with_a_pack_at_9_percent_and_wins_by_8_53():
    market, first, counters = negotiate(EnergyWishes(max_permanence_months=0))

    assert summary(first.combinations)[0] == (CombinationKind.PACK, "Pack Dúo de Falsesa", 1677.96)
    ranked = counters.combinations
    assert summary(ranked[:2]) == [
        (CombinationKind.RETENTION, "Pack Luz y Gas Fidelidad de Mockerdrola", 1669.43),
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1677.96),
    ]
    assert ranked[1].behind_best_eur == 8.53
    assert ranked[0].difference_12m_eur == -356.73
    assert ranked[0].combination.monthly_eur == 139.12
    retention = counters.offers
    assert [o.kind for o in retention] == [OfferKind.RETENTION] * 2
    assert [o.plan.tariff.name for o in retention] == ["Tarifa Tres Tramos Fidelidad", "Gas Tarifa Fija Fidelidad"]
    assert retention[0].pack == retention[1].pack and retention[0].pack.name == "Pack Luz y Gas Fidelidad"
    assert {o.permanence_months for o in retention} == {0}
    assert counters.declined == []


def test_row_c_the_two_regulated_contracts_win_by_145_29_and_mockerdrola_would_need_19_percent():
    _, _, counters = negotiate(EnergyWishes(accept_indexed=True))

    ranked = counters.combinations
    assert summary(ranked[:2]) == [
        (CombinationKind.SPLIT, "Luz y gas con Comercializadora de referencia", 1532.67),
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1677.96),
    ]
    assert ranked[1].behind_best_eur == 145.29
    assert ranked[0].difference_12m_eur == -493.49
    assert ranked[0].combination.monthly_eur == 127.73
    assert declined_reason(counters) == "Para mejorar la mejor oferta necesitaría un 19 % y su límite es un 10 %"


def test_row_d_the_pack_wins_by_26_89_and_mockerdrola_says_nothing():
    _, _, counters = negotiate(EnergyWishes(renewable_only=True))

    ranked = counters.combinations
    assert summary(ranked[:2]) == [
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1699.89),
        (CombinationKind.SPLIT, "Luz con Falsesa y gas con Fakenosa", 1726.78),
    ]
    assert ranked[0].offers[0].plan.tariff.name == "Tarifa Verde"
    assert ranked[1].behind_best_eur == 26.89
    assert ranked[0].difference_12m_eur == -326.27
    assert ranked[0].combination.monthly_eur == 141.66
    assert counters.contrast == "El Pack Dúo de Falsesa ahorra 26,89 € al año frente a la mejor opción por separado."
    assert counters.offers == [] and counters.declined == []


def test_row_e_keeping_4_6_kw_the_split_across_two_companies_wins_by_16_94_and_mockerdrola_would_need_10_5_percent():
    _, _, counters = negotiate(EnergyWishes(adjust_power=False))

    ranked = counters.combinations
    assert summary(ranked[:2]) == [
        (CombinationKind.SPLIT, "Luz con Fakturgy y gas con Fakenosa", 1716.01),
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1732.95),
    ]
    assert ranked[1].behind_best_eur == 16.94
    assert ranked[0].difference_12m_eur == -310.15
    assert ranked[0].combination.monthly_eur == 143.00
    assert declined_reason(counters) == "Para mejorar la mejor oferta necesitaría un 10,5 % y su límite es un 10 %"


def test_the_declined_company_is_reported_to_the_listener():
    recorder = Recorder()
    negotiate(EnergyWishes(), recorder)

    assert recorder.of(CounterDeclined) == [
        CounterDeclined("Mockerdrola", "Para mejorar la mejor oferta necesitaría un 10,5 % y su límite es un 10 %")
    ]


# --- proposals and authorization -----------------------------------------------------------------------------------


def ranked_first(counters):
    return counters.combinations[0]


def test_proposing_a_split_carries_two_changes_with_combined_totals():
    market, _, counters = negotiate(EnergyWishes())
    best = ranked_first(counters)

    proposal = market.propose(best.id, "Pagas unos 138 € al mes.")

    assert (proposal.service, proposal.kind, proposal.title) == (ENERGY, "split", "Luz con Repsmock y gas con Fakenosa")
    assert [(c.service, c.offer.company_id, c.before.company_id) for c in proposal.changes] == [
        (ELECTRICITY, "repsmock", "mockerdrola"),
        (GAS, "fakenosa", "mockerdrola"),
    ]
    assert [c.difference_12m_eur for c in proposal.changes] == [-236.07, -135.70]
    assert (proposal.before_total_12m_eur, proposal.after_total_12m_eur, proposal.difference_12m_eur) == (
        TODAY_TOTAL,
        1654.39,
        -371.77,
    )
    assert (proposal.before_monthly_eur, proposal.after_monthly_eur) == (168.85, 137.87)
    assert proposal.contrast == "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa)."
    assert (proposal.offers_compared, proposal.current_company_declined) == (4, True)
    assert proposal.wishes_summary == "Luz y gas · precio fijo · potencia ajustable"


def test_authorizing_a_split_changes_both_contracts_at_once():
    recorder = Recorder()
    market, _, counters = negotiate(EnergyWishes(), recorder)
    proposal = market.propose(ranked_first(counters).id, "why")
    assert market.contract(ELECTRICITY).company_id == "mockerdrola"  # nothing changes until the holder authorizes

    contracts = market.authorize(proposal.id)

    assert [c.service for c in contracts] == [ELECTRICITY, GAS]
    electricity, gas = market.contract(ELECTRICITY), market.contract(GAS)
    assert (electricity.company_id, electricity.total_12m_eur, electricity.plan.power_kw) == ("repsmock", 1006.64, 3.45)
    assert (gas.company_id, gas.total_12m_eur, gas.permanence_left_months) == ("fakenosa", 647.75, 12)
    assert (electricity.pack, gas.pack) == (None, None)
    assert recorder.of(Authorized) == [Authorized(proposal.id, "Repsmock y Fakenosa")]


def test_authorizing_a_pack_gives_both_contracts_the_pack():
    market = build()
    market.request_offers(ENERGY, EnergyWishes(renewable_only=True))
    ranked = market.request_counteroffers().combinations[0]

    market.authorize(market.propose(ranked.id, "why").id)

    electricity, gas = market.contract(ELECTRICITY), market.contract(GAS)
    assert electricity.company_id == gas.company_id == "falsesa"
    assert electricity.pack == gas.pack and electricity.pack.name == "Pack Dúo"
    assert (electricity.total_12m_eur + gas.total_12m_eur) == pytest.approx(1699.89)


def test_the_retention_pack_replaces_both_contracts_with_the_loyalty_prices():
    recorder = Recorder()
    market, _, counters = negotiate(EnergyWishes(max_permanence_months=0), recorder)
    ranked = ranked_first(counters)

    proposal = market.propose(ranked.id, "why")
    market.authorize(proposal.id)

    assert (proposal.kind, proposal.current_company_declined) == ("retention", False)
    assert [c.before_company_name for c in proposal.changes] == ["Mockerdrola", "Mockerdrola"]
    assert market.contract(ELECTRICITY).plan.tariff.name == "Tarifa Tres Tramos Fidelidad"
    assert market.contract(GAS).plan.tariff.name == "Gas Tarifa Fija Fidelidad"
    assert market.contract(GAS).pack.name == "Pack Luz y Gas Fidelidad"
    assert recorder.of(Authorized) == [Authorized(proposal.id, "Mockerdrola")]


def test_a_supply_that_keeps_its_company_and_plan_exactly_is_not_a_change():
    market = build()
    market.request_offers(ENERGY, EnergyWishes(adjust_power=False))
    mockerdrola = [o for o in market._negotiation.singles if o.company_id == "mockerdrola"]
    today = {o.service: o for o in mockerdrola if o.plan == market.contract(o.service).plan}

    assert set(today) == {ELECTRICITY, GAS}  # at 4.6 kW its own tariffs are the holder's contracts
    assert all(market.is_current(offer) for offer in today.values())
    assert not any(market.is_current(o) for o in mockerdrola if o not in today.values())


def test_an_excluded_combination_part_cannot_be_proposed_and_an_offer_of_a_pack_cannot_be_proposed_alone():
    market = build()
    result = market.request_offers(ENERGY, EnergyWishes(max_permanence_months=0))
    market.request_counteroffers()
    excluded = result.excluded[0]
    pack_offer = next(o for o in result.offers if o.pack)

    with pytest.raises(OfferExcluded, match=excluded.reason):
        market.propose(excluded.offer.id, "why")
    with pytest.raises(UnknownOffer):
        market.propose(pack_offer.id, "why")
    with pytest.raises(UnknownOffer):
        market.propose("c-invented", "why")


def test_an_expired_energy_proposal_changes_nothing():
    clock = Clock()
    market = build(clock=clock)
    market.request_offers(ENERGY, EnergyWishes())
    proposal = market.propose(market.request_counteroffers().combinations[0].id, "why")

    clock.now += timedelta(hours=25)

    with pytest.raises(ProposalExpired):
        market.authorize(proposal.id)
    assert market.contract(ELECTRICITY).company_id == market.contract(GAS).company_id == "mockerdrola"


# --- wishes --------------------------------------------------------------------------------------------------------


def test_energy_wishes_are_one_set_of_limits_for_both_supplies():
    wishes = EnergyWishes(accept_indexed=True, max_permanence_months=12, renewable_only=True)

    assert wishes.electricity == ElectricityWishes(accept_indexed=True, max_permanence_months=12, renewable_only=True)
    assert (wishes.gas.accept_indexed, wishes.gas.max_permanence_months) == (True, 12)
    assert EnergyWishes().summary() == "Luz y gas · precio fijo · potencia ajustable"
    assert EnergyWishes(max_permanence_months=0, adjust_power=False, renewable_only=True).summary() == (
        "Luz y gas · solo renovable · precio fijo · sin permanencia"
    )


def test_the_market_resolves_energy_wishes_over_the_defaults():
    market = build()

    assert market.current_wishes(ENERGY) == EnergyWishes()
    assert market.resolve_wishes(ENERGY, {"max_permanence_months": 0}) == EnergyWishes(max_permanence_months=0)


def test_single_service_negotiations_keep_a_single_change():
    market = build()
    offer = next(o for o in market.request_offers(GAS, GasWishes()).offers if o.company_id == "fakenosa")

    proposal = market.propose(offer.id, "why")

    assert (proposal.service, proposal.kind, proposal.title, proposal.contrast) == (GAS, "single", None, None)
    assert [(c.service, c.offer.id) for c in proposal.changes] == [(GAS, offer.id)]
    assert proposal.difference_12m_eur == -135.70



# --- rounds that repeat ---------------------------------------------------------------------------------------------


def best_proposal(market: Market, wishes: EnergyWishes):
    market.request_offers(ENERGY, wishes)
    return market.propose(market.request_counteroffers().combinations[0].id, "why")


def test_a_power_change_that_was_authorized_is_not_pending_any_more():
    market = build()

    market.authorize(best_proposal(market, EnergyWishes()).id)

    electricity = market.contract(ELECTRICITY)
    assert (electricity.plan.power_kw, electricity.plan.changes_power_from_kw) == (3.45, None)


def test_repeating_the_best_combination_is_a_keep_proposal_that_cannot_be_authorized():
    recorder = Recorder()
    market = build(recorder)
    market.authorize(best_proposal(market, EnergyWishes()).id)

    proposal = best_proposal(market, EnergyWishes())

    assert (proposal.kind, proposal.changes, proposal.title) == (
        "keep", [], "Lo que ya tienes es lo mejor para lo que pides",
    )
    assert (proposal.before_total_12m_eur, proposal.after_total_12m_eur, proposal.difference_12m_eur) == (
        1654.39, 1654.39, 0,
    )
    assert (proposal.before_monthly_eur, proposal.after_monthly_eur) == (137.87, 137.87)
    with pytest.raises(NothingToChange):
        market.authorize(proposal.id)
    assert len(recorder.of(Authorized)) == 1


def test_the_two_contracts_of_a_pack_share_its_id_when_only_one_supply_changes():
    market = build()
    market.authorize(best_proposal(market, EnergyWishes(max_permanence_months=0)).id)
    electricity = market.contract(ELECTRICITY)  # the home goes back to 4.6 kW, so only the electricity changes
    market._contracts[ELECTRICITY] = electricity.model_copy(update={"plan": electricity.plan.model_copy(update={"power_kw": 4.6})})
    second = best_proposal(market, EnergyWishes(max_permanence_months=0))
    assert [c.service for c in second.changes] == [ELECTRICITY]

    market.authorize(second.id)

    electricity, gas = market.contract(ELECTRICITY), market.contract(GAS)
    assert electricity.pack is not None and electricity.pack == gas.pack


def test_what_the_holder_already_has_is_current_by_company_tariff_and_power_only():
    market = build()
    market.authorize(best_proposal(market, EnergyWishes()).id)
    market.request_offers(ENERGY, EnergyWishes())

    current = [(o.service, o.company_id) for o in market._negotiation.offers.values() if market.is_current(o)]

    assert current == [(ELECTRICITY, "repsmock"), (GAS, "fakenosa")]
