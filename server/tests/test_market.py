from datetime import UTC, datetime, timedelta

import pytest

from negotiator import seed
from negotiator.events import Authorized, CounterDeclined, Discarded, Excluded, NoOffer, OfferIssued, ProposalMade
from negotiator.market import (
    AlreadyAuthorized,
    Market,
    OfferExcluded,
    ProposalDiscarded,
    ProposalExpired,
    UnknownOffer,
    UnknownProposal,
)
from negotiator.protocol import OfferKind, ServiceKind
from negotiator.wishes import ElectricityWishes, GasWishes, TelecomWishes

ELECTRICITY = ServiceKind.ELECTRICITY
GAS = ServiceKind.GAS
TELECOM = ServiceKind.TELECOM
ANY_ELECTRICITY = ElectricityWishes()
NO_PERMANENCE = ElectricityWishes(max_permanence_months=0)
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


class Recorder:
    def __init__(self) -> None:
        self.events = []

    def on_event(self, event) -> None:
        self.events.append(event)

    def of(self, kind: type) -> list:
        return [event for event in self.events if isinstance(event, kind)]


def build(clock: Clock | None = None, listener=None) -> Market:
    return seed.build_market(clock or Clock(), listener)


def telecom(**wishes) -> TelecomWishes:
    return TelecomWishes(**({"mobile_lines": 3, "tv": "series"} | wishes))


def by_company(offers) -> dict:
    return {offer.company_id: offer for offer in offers}


def falsesa_three_periods(offers):
    return next(o for o in offers if o.company_id == "falsesa" and o.plan.name == "Tarifa Tres Tramos")


# --- electricity on the v2 shapes ----------------------------------------------------------------------------------


def test_every_electricity_company_offers_each_tariff_as_one_estimated_period():
    offers = build().request_offers(ELECTRICITY, ANY_ELECTRICITY).offers

    assert {(offer.company_id, offer.plan.name): offer.total_12m_eur for offer in offers} == {
        ("mockerdrola", "Tarifa Precio Único"): 1183.99,
        ("mockerdrola", "Tarifa Tres Tramos"): 1124.92,
        ("falsesa", "Tarifa Fija"): 1094.30,
        ("falsesa", "Tarifa Tres Tramos"): 1055.76,
        ("falsesa", "Tarifa Verde"): 1079.03,
        ("fakturgy", "Tarifa Ahorro 12"): 1023.95,
        ("fakturgy", "Tarifa Ahorro Verde 12"): 1099.53,
        ("repsmock", "Tarifa Energía Barata 12"): 1006.64,
    }
    falsesa = next(offer for offer in offers if offer.plan.name == "Tarifa Tres Tramos" and offer.company_id == "falsesa")
    assert falsesa.kind == OfferKind.CATALOG
    assert falsesa.monthly_is_estimate
    assert [(p.from_month, p.to_month, p.monthly_eur) for p in falsesa.monthly_schedule] == [(1, None, 87.98)]
    assert {o.permanence_months for o in offers if o.company_id == "fakturgy"} == {12}


def test_the_holders_contracts_are_priced_per_month_and_over_the_first_year():
    market = build()

    electricity, telecom_contract = market.contract(ELECTRICITY), market.contract(TELECOM)

    assert (electricity.monthly_eur, electricity.monthly_is_estimate, electricity.total_12m_eur) == (103.56, True, 1242.71)
    assert (electricity.plan.tariff.name, electricity.plan.power_kw) == ("Tarifa Precio Único", 4.6)
    assert (telecom_contract.monthly_eur, telecom_contract.total_12m_eur) == (68.0, 816.0)
    assert (telecom_contract.permanence_left_months, telecom_contract.leaving_penalty_eur) == (6, 60.0)


def test_offers_are_signed_and_firm_for_24_hours():
    offer = build().request_offers(ELECTRICITY, ANY_ELECTRICITY).offers[0]

    assert offer.signature == f"signed-by:{offer.company_id}:{offer.id}"
    assert offer.valid_until == NOW + timedelta(hours=24)


def test_only_the_companies_of_the_service_answer():
    market = build()

    electricity = {offer.company_id for offer in market.request_offers(ELECTRICITY, ANY_ELECTRICITY).offers}
    telecom_companies = {offer.company_id for offer in market.request_offers(TELECOM, telecom()).offers}

    assert electricity == {"mockerdrola", "falsesa", "fakturgy", "repsmock"}  # the PVPC is excluded by default
    assert telecom_companies == {"mockvistar", "mockafone", "mockrange", "masmock"}


# --- limits ------------------------------------------------------------------------------------------------------


def test_offers_outside_the_limits_are_issued_then_excluded_with_a_reason():
    recorder = Recorder()
    result = build(listener=recorder).request_offers(ELECTRICITY, ElectricityWishes(max_permanence_months=0))

    assert {offer.company_id for offer in result.offers} == {"mockerdrola", "falsesa"}
    assert {(e.offer.company_id, e.reason) for e in result.excluded} == {
        ("fakturgy", "Exige 12 meses de permanencia y tu límite es sin permanencia"),
        ("repsmock", "Exige 12 meses de permanencia y tu límite es sin permanencia"),
        ("falsesa", "El precio sigue al mercado mayorista y no has aceptado tarifas indexadas"),
        ("reference", "El precio sigue al mercado mayorista y no has aceptado tarifas indexadas"),
    }
    excluded = recorder.of(Excluded)[0]
    issued = [e.offer.id for e in recorder.of(OfferIssued)]
    assert recorder.events.index(excluded) > recorder.events.index(recorder.of(OfferIssued)[issued.index(excluded.offer.id)])


def test_renewable_only_excludes_every_tariff_without_the_certificate():
    result = build().request_offers(ELECTRICITY, ElectricityWishes(renewable_only=True))

    assert [(o.company_id, o.plan.name) for o in result.offers] == [
        ("falsesa", "Tarifa Verde"),
        ("fakturgy", "Tarifa Ahorro Verde 12"),
    ]
    assert len(result.excluded) == 8
    assert {e.reason for e in result.excluded} == {"No tiene certificado de origen 100 % renovable"}


def test_an_excluded_offer_cannot_be_proposed():
    market = build()
    excluded = market.request_offers(ELECTRICITY, ElectricityWishes(max_permanence_months=0)).excluded[0]

    with pytest.raises(OfferExcluded, match=excluded.reason):
        market.propose(excluded.offer.id, "why")


def test_the_monthly_limit_applies_to_every_month_of_the_offer():
    market = build()

    result = market.request_offers(TELECOM, telecom(max_monthly_eur=80))

    # Mockafone's acquisition offer is 59.50 for a year, but 85 from month 13: it is excluded.
    assert {e.offer.kind for e in result.excluded if e.offer.company_id == "mockafone"} == {
        OfferKind.CATALOG, OfferKind.ACQUISITION,
    }
    assert {e.offer.company_id for e in result.excluded} == {"mockvistar", "mockafone", "mockrange"}
    assert result.excluded[0].reason == "Llega a 95 € al mes y tu límite es 80 €"
    assert {o.company_id for o in result.offers} == {"masmock"}


def test_companies_without_what_is_asked_say_why():
    result = build().request_offers(TELECOM, telecom())

    assert result.no_offer == [NoOffer("Digimock", "No ofrece televisión")]


# --- counter-offers ----------------------------------------------------------------------------------------------


def test_the_electricity_counter_offer_is_a_firm_signed_retention_offer():
    market = build(Clock())
    offers = market.request_offers(ELECTRICITY, NO_PERMANENCE).offers
    best_rival = min((o for o in offers if o.company_id != "mockerdrola"), key=lambda o: o.total_12m_eur)

    [counter] = market.request_counteroffers().offers

    assert (counter.company_id, counter.kind) == ("mockerdrola", OfferKind.RETENTION)
    assert counter.plan.name == "Tarifa Tres Tramos Fidelidad"
    assert counter.total_12m_eur == 1050.05
    assert counter.signature == f"signed-by:mockerdrola:{counter.id}"
    assert counter.valid_until == NOW + timedelta(hours=24)
    assert best_rival.plan.name == "Tarifa Tres Tramos" and best_rival.company_id == "falsesa"
    assert best_rival.total_12m_eur - counter.total_12m_eur == pytest.approx(5.71)


def test_the_electricity_company_of_the_holder_declines_when_even_ten_percent_does_not_reach():
    recorder = Recorder()
    market = build(listener=recorder)
    market.request_offers(ELECTRICITY, ANY_ELECTRICITY)

    result = market.request_counteroffers()

    assert result.offers == []
    assert result.declined == [
        CounterDeclined("Mockerdrola", "Para mejorar la mejor oferta necesitaría un 13,5 % y su límite es un 10 %")
    ]
    assert recorder.of(CounterDeclined) == result.declined


def test_with_no_valid_tariff_of_its_own_the_holders_company_stays_silent():
    market = build()
    market.request_offers(ELECTRICITY, ElectricityWishes(renewable_only=True))

    result = market.request_counteroffers()

    assert (result.offers, result.declined) == ([], [])


def test_a_company_that_cannot_reach_declines_and_the_dashboard_hears_it():
    recorder = Recorder()
    market = build(listener=recorder)
    market.request_offers(TELECOM, telecom())

    result = market.request_counteroffers()

    assert result.offers == []
    assert result.declined == [
        CounterDeclined("Mockvistar", "Para mejorar la mejor oferta necesitaría un 24 % y su límite es un 15 %")
    ]
    assert recorder.of(CounterDeclined) == result.declined


def test_asking_again_does_not_counter_again():
    market = build()
    market.request_offers(ELECTRICITY, NO_PERMANENCE)
    market.request_counteroffers()

    assert market.request_counteroffers().offers == []


def test_no_counter_offers_before_asking_for_offers():
    result = build().request_counteroffers()

    assert (result.offers, result.declined) == ([], [])


def test_counter_offers_are_reported_as_such():
    recorder = Recorder()
    market = build(listener=recorder)
    market.request_offers(ELECTRICITY, NO_PERMANENCE)
    market.request_counteroffers()

    assert [e.round for e in recorder.of(OfferIssued)] == ["first"] * 10 + ["counter"]


# --- proposals and authorization ---------------------------------------------------------------------------------


def test_proposal_compares_the_offer_with_the_current_contract_over_the_first_year():
    market = build()
    falsesa = falsesa_three_periods(market.request_offers(ELECTRICITY, ANY_ELECTRICITY).offers)

    proposal = market.propose(falsesa.id, "why")

    assert proposal.before.total_12m_eur == 1242.71
    assert proposal.difference_12m_eur == -186.95
    assert proposal.before_company_name == "Mockerdrola"
    assert proposal.wishes_summary == "Precio fijo · potencia ajustable"


def test_the_proposal_counts_only_valid_offers_and_knows_who_gave_up():
    market = build()
    market.request_offers(TELECOM, telecom(max_permanence_months=0))
    retained = market.propose(market.request_counteroffers().offers[0].id, "why")

    market = build()
    result = market.request_offers(TELECOM, telecom())
    market.request_counteroffers()
    gave_up = market.propose(min(result.offers, key=lambda o: o.total_12m_eur).id, "why")

    assert (retained.offers_compared, retained.current_company_declined) == (5, False)
    assert (gave_up.offers_compared, gave_up.current_company_declined) == (7, True)


def test_the_agent_cannot_propose_an_offer_no_company_made():
    with pytest.raises(UnknownOffer):
        build().propose("o-invented", "why")


def test_a_new_request_for_offers_starts_a_new_negotiation():
    market = build()
    electricity = market.request_offers(ELECTRICITY, ANY_ELECTRICITY).offers[0]
    market.request_offers(TELECOM, telecom())

    with pytest.raises(UnknownOffer):
        market.propose(electricity.id, "why")


def test_proposing_changes_nothing_until_the_holder_authorizes():
    recorder = Recorder()
    market = build(listener=recorder)
    falsesa = falsesa_three_periods(market.request_offers(ELECTRICITY, ANY_ELECTRICITY).offers)
    proposal = market.propose(falsesa.id, "why")

    assert market.contract(ELECTRICITY).company_id == "mockerdrola"
    assert recorder.of(ProposalMade) == [ProposalMade(proposal)]
    market.authorize(proposal.id)
    assert market.contract(ELECTRICITY).company_id == "falsesa"
    assert market.contract(ELECTRICITY).total_12m_eur == 1055.76
    assert market.contract(ELECTRICITY).plan.power_kw == 3.45
    assert recorder.of(Authorized) == [Authorized(proposal.id, "Falsesa")]


def test_unknown_and_expired_proposals_cannot_be_authorized():
    clock = Clock()
    market = build(clock)
    proposal = market.propose(market.request_offers(ELECTRICITY, ANY_ELECTRICITY).offers[0].id, "why")
    clock.now = NOW + timedelta(hours=25)

    with pytest.raises(UnknownProposal):
        market.authorize("p-unknown")
    with pytest.raises(ProposalExpired):
        market.authorize(proposal.id)


def test_a_discarded_proposal_cannot_be_authorized_and_an_authorized_one_cannot_be_discarded():
    recorder = Recorder()
    market = build(listener=recorder)
    offers = market.request_offers(ELECTRICITY, ANY_ELECTRICITY).offers
    discarded, authorized = market.propose(offers[0].id, "why"), market.propose(offers[1].id, "why")

    market.discard(discarded.id)
    market.discard(discarded.id)
    market.authorize(authorized.id)

    assert recorder.of(Discarded) == [Discarded(discarded.id)]
    with pytest.raises(ProposalDiscarded):
        market.authorize(discarded.id)
    with pytest.raises(AlreadyAuthorized):
        market.discard(authorized.id)
    with pytest.raises(UnknownProposal):
        market.discard("p-unknown")


def test_after_porting_the_new_company_is_the_current_one_and_leaving_it_costs_the_penalty():
    market = build()
    acquisition = next(o for o in market.request_offers(TELECOM, telecom()).offers if o.kind == OfferKind.ACQUISITION)
    market.authorize(market.propose(acquisition.id, "why").id)

    contract = market.contract(TELECOM)
    assert (contract.company_id, contract.permanence_left_months, contract.leaving_penalty_eur) == ("mockafone", 12, 60.0)
    assert market.contract(ELECTRICITY).company_id == "mockerdrola"
    assert market.current_wishes(TELECOM) == TelecomWishes(mobile_lines=3, tv="series")

    offers = by_company(market.request_offers(TELECOM, telecom()).offers)
    assert offers["mockafone"].one_off_eur == 0  # its own customer: public price, no setup
    assert offers["mockvistar"].one_off_eur == 60 + 0  # now a rival: it asks for the penalty again


def test_resolving_wishes_keeps_the_current_values_for_what_is_not_given():
    wishes = build().resolve_wishes(TELECOM, {"tv": "football"})

    assert wishes == TelecomWishes(tv="football")
    with pytest.raises(ValueError):
        build().resolve_wishes(TELECOM, {"mobile_lines": 9})


def test_after_changing_company_keeping_the_power_means_keeping_the_new_power():
    market = build()
    falsesa = falsesa_three_periods(market.request_offers(ELECTRICITY, ANY_ELECTRICITY).offers)
    market.authorize(market.propose(falsesa.id, "why").id)

    offers = market.request_offers(ELECTRICITY, ElectricityWishes(adjust_power=False)).offers

    assert {offer.plan.power_kw for offer in offers} == {3.45}
    assert {offer.plan.changes_power_from_kw for offer in offers} == {None}


# --- gas ---------------------------------------------------------------------------------------------------------


def test_the_holder_has_a_gas_contract_with_mockerdrola_and_no_permanence():
    contract = build().contract(GAS)

    assert (contract.company_id, contract.plan.name) == ("mockerdrola", "Gas Tarifa Fija")
    assert (contract.monthly_eur, contract.monthly_is_estimate, contract.total_12m_eur) == (65.29, True, 783.45)
    assert (contract.permanence_left_months, contract.leaving_penalty_eur) == (0, 0.0)


def test_each_company_is_discovered_with_the_services_it_sells():
    services = {info.id: info.services for info in build().discover()}

    assert services["mockerdrola"] == [ELECTRICITY, GAS]
    assert services["repsmock"] == [ELECTRICITY]
    assert services["galmock"] == services["fakenosa"] == [GAS]
    assert services["reference"] == [ELECTRICITY, GAS]  # the PVPC and the TUR
    assert services["mockvistar"] == [TELECOM]


def test_only_the_companies_that_sell_gas_answer_a_gas_request():
    offers = build().request_offers(GAS, GasWishes(accept_indexed=True)).offers

    assert {offer.company_id for offer in offers} == {"mockerdrola", "falsesa", "fakturgy", "galmock", "fakenosa", "reference"}
    assert {offer.service for offer in offers} == {GAS}


def test_the_tur_is_excluded_unless_the_holder_accepts_the_regulated_price():
    result = build().request_offers(GAS, GasWishes())

    [excluded] = result.excluded
    assert excluded.offer.company_id == "reference"
    assert excluded.reason == "El precio regulado se revisa cada trimestre y no has aceptado tarifas indexadas o reguladas"
    assert len(result.offers) == 5


def test_gas_permanence_limits_exclude_the_12_month_tariffs():
    result = build().request_offers(GAS, GasWishes(max_permanence_months=0))

    assert {offer.company_id for offer in result.offers} == {"mockerdrola", "falsesa", "galmock"}
    assert {e.offer.company_id for e in result.excluded if e.offer.permanence_months} == {"fakturgy", "fakenosa"}


def test_mockerdrola_declines_to_retain_the_gas_with_the_discount_it_would_need():
    market = build()
    market.request_offers(GAS, GasWishes())

    result = market.request_counteroffers()

    assert result.offers == []
    assert result.declined == [
        CounterDeclined("Mockerdrola", "Para mejorar la mejor oferta necesitaría un 23 % y su límite es un 10 %")
    ]


def test_authorizing_a_gas_offer_changes_only_the_gas_contract():
    market = build()
    fakenosa = next(o for o in market.request_offers(GAS, GasWishes()).offers if o.company_id == "fakenosa")

    market.authorize(market.propose(fakenosa.id, "why").id)

    contract = market.contract(GAS)
    assert (contract.company_id, contract.total_12m_eur, contract.permanence_left_months) == ("fakenosa", 647.75, 12)
    assert market.contract(ELECTRICITY).company_id == "mockerdrola"
    assert market.current_wishes(GAS) == GasWishes()
