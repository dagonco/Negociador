"""The consumption window: the market prices the holder's last N months of consumption, projected to a first year."""

from datetime import date, datetime

import pytest
from pydantic import ValidationError

from negotiator import seed
from negotiator.consumption_profile import (
    DAYS_IN_PROFILE,
    SECOND_CAR_MONTHS,
    HourlyReading,
    last_months,
    projection_factor,
    simulated_hourly_profile,
    window_start,
)
from negotiator.electricity_bill import household_bill
from negotiator.electricity_catalog import (
    CONTRACTED_POWER_KW,
    FALSESA_MARKET,
    MOCKERDROLA_SINGLE,
    REPSMOCK_CHEAP_ENERGY,
)
from negotiator.electricity_pricing import ElectricityPricing, annual_energy_cost_eur, demo_year
from negotiator.power_advice import power_term_eur, recommended_power_kw, simulated_maximeter, yearly_max_kw
from negotiator.protocol import ElectricityPlan, NegotiationKind, OfferKind, ServiceKind
from negotiator.tariff_calendar import Period, period_of
from negotiator.wholesale_prices import indexed_energy_cost_eur
from negotiator.wishes import ElectricityWishes, EnergyWishes

LAST_DAY = date(2026, 11, 25)
PROFILE = simulated_hourly_profile(LAST_DAY)
ELECTRICITY = ServiceKind.ELECTRICITY


def plan(tariff, power_kw=3.45) -> ElectricityPlan:
    return ElectricityPlan(tariff=tariff, power_kw=power_kw)


def kwh(readings, *periods) -> float:
    return sum(r.kwh for r in readings if not periods or period_of(r.start) in periods)


# --- the window of the hourly profile --------------------------------------------------------------------------------


def test_a_window_is_the_last_n_calendar_months_ending_on_the_last_day():
    assert window_start(LAST_DAY, 3) == date(2026, 8, 26)
    assert window_start(LAST_DAY, 1) == date(2026, 10, 26)
    assert window_start(LAST_DAY, 6) == date(2026, 5, 26)
    assert window_start(LAST_DAY, 12) == date(2025, 11, 26)  # the first day of the profile
    assert window_start(date(2026, 5, 31), 3) == date(2026, 3, 1)  # no 31st of February: the month ends earlier


def test_the_last_three_months_of_the_profile_are_92_days_ending_on_the_last_hour():
    window = last_months(PROFILE, 3)

    assert (window[0].start, window[-1].start) == (datetime(2026, 8, 26, 0), datetime(2026, 11, 25, 23))
    assert len(window) == 92 * 24
    assert window == PROFILE[-92 * 24 :]


def test_twelve_months_is_the_whole_profile_and_one_month_is_31_days():
    assert last_months(PROFILE, 12) == PROFILE
    assert len(PROFILE) == DAYS_IN_PROFILE * 24
    assert len(last_months(PROFILE, 1)) == 31 * 24


def test_any_hourly_series_can_be_windowed_the_same_way():
    prices = demo_year().prices

    assert [p.start for p in last_months(prices, 3)] == [r.start for r in last_months(PROFILE, 3)]


@pytest.mark.parametrize(("months", "factor"), [(12, 1.0), (6, 2.0), (3, 4.0), (1, 12.0), (5, 2.4)])
def test_the_projection_to_a_year_scales_by_twelve_over_the_months(months, factor):
    assert projection_factor(months) == factor


# --- the profile: since three months ago two cars charge at night ------------------------------------------------------


def test_the_last_three_months_roughly_double_the_consumption_and_most_of_it_is_at_night():
    window = last_months(PROFILE, SECOND_CAR_MONTHS)
    before = PROFILE[: -len(window)]
    daily_before, daily_window = kwh(before) / (len(before) / 24), kwh(window) / (len(window) / 24)

    assert SECOND_CAR_MONTHS == 3
    assert 1.6 <= daily_window / daily_before <= 2.1
    extra_valley = kwh(window, Period.VALLEY) / (len(window) / 24) - kwh(before, Period.VALLEY) / (len(before) / 24)
    extra_all = daily_window - daily_before
    assert extra_valley / extra_all >= 0.70


def test_the_second_car_charges_on_every_night_of_the_window_and_not_before():
    def night_kwh(day: date) -> float:
        return sum(r.kwh for r in PROFILE if r.start.date() == day and r.start.hour in range(0, 7))

    assert night_kwh(date(2026, 10, 14)) > night_kwh(date(2026, 6, 10)) + 5  # about 7 kWh more a night
    assert night_kwh(date(2026, 8, 25)) < 4  # the day before the window starts


def test_the_demo_year_has_the_new_profile_and_a_higher_valley_share():
    kwh_year = demo_year().consumption.annual_kwh

    assert 4600 <= kwh_year.total() <= 4900  # 4,219.6 kWh before the second car
    assert kwh_year.shares_percent() == {"peak": 33, "flat": 19, "valley": 48}


# --- the window of the priced year -----------------------------------------------------------------------------------


def test_a_twelve_month_window_is_the_year_of_today():
    assert demo_year(months=12) is demo_year()
    assert ElectricityPricing().over_last(12) == ElectricityPricing()


def test_the_energy_of_a_window_is_projected_to_a_year_by_period():
    window = demo_year(months=3)
    raw = last_months(PROFILE, 3)

    assert window.months == 3
    assert window.consumption.annual_kwh.valley == round(kwh(raw, Period.VALLEY) * 4, 1)
    assert window.consumption.annual_kwh.peak == round(kwh(raw, Period.PEAK) * 4, 1)
    assert window.consumption.annual_kwh.total() > 1.35 * demo_year().consumption.annual_kwh.total()  # the new pace


def test_a_fixed_tariff_over_three_months_is_the_window_energy_times_four_plus_the_annual_power_term():
    pricing = ElectricityPricing().over_last(3)
    window_kwh = kwh(last_months(PROFILE, 3))

    quote = pricing.quote(plan(REPSMOCK_CHEAP_ENERGY))

    energy = round(REPSMOCK_CHEAP_ENERGY.energy_eur_per_kwh.peak * window_kwh * 4, 2)
    power = power_term_eur(3.45, REPSMOCK_CHEAP_ENERGY.power_eur_per_kw_day)  # annual: the power is not projected
    assert quote.total_12m_eur == household_bill(energy, power, 12).total_eur


def test_an_indexed_tariff_projects_the_hourly_sum_of_the_window():
    year = demo_year(months=3)
    raw = last_months(PROFILE, 3)
    prices = last_months(demo_year().prices, 3)

    expected = round(indexed_energy_cost_eur(raw, prices, FALSESA_MARKET.indexed_margin_eur_per_kwh) * 4, 2)

    assert annual_energy_cost_eur(FALSESA_MARKET, year) == expected


def test_a_longer_window_is_closer_to_the_year():
    totals = {n: ElectricityPricing().over_last(n).quote(plan(MOCKERDROLA_SINGLE)).total_12m_eur for n in (12, 6, 3)}

    assert totals[12] < totals[6] < totals[3]


# --- power advice over the window ------------------------------------------------------------------------------------


def test_the_maximeter_of_a_window_has_only_its_months():
    assert [m.month for m in demo_year().maximeter] == list(range(1, 13))
    assert [m.month for m in demo_year(months=3).maximeter] == [8, 9, 10, 11]


def test_the_maximeter_of_a_window_is_the_maximeter_of_its_hours():
    window_max = simulated_maximeter(last_months(PROFILE, 1))

    assert demo_year(months=1).maximeter == tuple(window_max)
    assert yearly_max_kw(window_max) < yearly_max_kw(simulated_maximeter(PROFILE))  # no winter evening in the last month


def test_the_recommended_power_follows_the_maximeter_of_the_window():
    pricing = ElectricityPricing()

    for months in (12, 6, 3, 1):
        window_max = yearly_max_kw(simulated_maximeter(last_months(PROFILE, months)))
        assert pricing.over_last(months).recommended_power_kw == recommended_power_kw(window_max)


# --- the wish -------------------------------------------------------------------------------------------------------


def test_the_window_is_a_wish_of_electricity_and_of_the_electricity_part_of_energy_and_defaults_to_a_year():
    assert ElectricityWishes().consumption_months == 12
    assert EnergyWishes().consumption_months == 12
    assert EnergyWishes(consumption_months=3).electricity.consumption_months == 3
    assert not hasattr(EnergyWishes(consumption_months=3).gas, "consumption_months")  # gas always uses 12 months


@pytest.mark.parametrize("months", [0, -1, 13, 24])
def test_a_window_outside_one_to_twelve_months_is_invalid(months):
    with pytest.raises(ValidationError):
        ElectricityWishes(consumption_months=months)
    with pytest.raises(ValidationError):
        EnergyWishes(consumption_months=months)


def test_the_summary_mentions_the_window_only_when_it_is_not_a_year():
    assert ElectricityWishes().summary() == "Precio fijo · potencia ajustable"
    assert ElectricityWishes(consumption_months=3).summary() == "Precio fijo · potencia ajustable · consumo de los últimos 3 meses"
    assert ElectricityWishes(consumption_months=1).summary().endswith("consumo del último mes")
    assert EnergyWishes().summary() == "Luz y gas · precio fijo · potencia ajustable"
    assert EnergyWishes(consumption_months=6).summary() == (
        "Luz y gas · precio fijo · potencia ajustable · consumo de luz de los últimos 6 meses"
    )


def test_the_current_wishes_are_a_year_and_wishes_given_by_the_agent_can_set_the_window():
    market = seed.build_market()

    assert market.current_wishes(NegotiationKind.ELECTRICITY).consumption_months == 12
    assert market.resolve_wishes(NegotiationKind.ELECTRICITY, {"consumption_months": 3}).consumption_months == 3
    assert market.resolve_wishes(NegotiationKind.ENERGY, {"consumption_months": 6}).consumption_months == 6


# --- the market: the same window for every offer and for what the holder has today --------------------------------------


def test_the_current_contract_is_priced_over_the_same_window_as_the_offers():
    market = seed.build_market()
    stored = market.contract(ELECTRICITY).total_12m_eur
    today_plan = plan(MOCKERDROLA_SINGLE, CONTRACTED_POWER_KW)

    market.request_offers(NegotiationKind.ELECTRICITY, ElectricityWishes(consumption_months=3))

    assert market.today(ELECTRICITY).total_12m_eur == ElectricityPricing().over_last(3).quote(today_plan).total_12m_eur
    assert market.today(ELECTRICITY).total_12m_eur > stored + 100
    assert market.contract(ELECTRICITY).total_12m_eur == stored  # the contract itself does not change


def test_a_proposal_compares_with_today_over_the_same_window():
    market = seed.build_market()
    wishes = ElectricityWishes(consumption_months=3)
    result = market.request_offers(NegotiationKind.ELECTRICITY, wishes)
    best = min(result.offers, key=lambda offer: offer.total_12m_eur)

    proposal = market.propose(best.id, "porque sí")

    before = ElectricityPricing().over_last(3).quote(plan(MOCKERDROLA_SINGLE, CONTRACTED_POWER_KW)).total_12m_eur
    assert proposal.before_total_12m_eur == before
    assert proposal.difference_12m_eur == round(best.total_12m_eur - before, 2)


def test_in_a_year_window_today_is_the_stored_contract():
    market = seed.build_market()

    market.request_offers(NegotiationKind.ELECTRICITY, ElectricityWishes())

    assert market.today(ELECTRICITY) == market.contract(ELECTRICITY)


def best_of_a_three_month_negotiation(market, service=NegotiationKind.ELECTRICITY, **wishes):
    result = market.request_offers(service, market.resolve_wishes(service, {"consumption_months": 3} | wishes))
    counters = market.request_counteroffers()
    return min([*result.offers, *counters.offers], key=lambda offer: offer.total_12m_eur)


def test_authorizing_a_windowed_proposal_stores_the_twelve_month_figures():
    market = seed.build_market()
    before = market.contract(ELECTRICITY)
    best = best_of_a_three_month_negotiation(market)
    assert best.company_name == "Mockerdrola" and best.kind is OfferKind.RETENTION  # the retention discount stays
    proposal = market.propose(best.id, "porque sí")

    (stored,) = market.authorize(proposal.id)

    year = ElectricityPricing().quote(best.plan, best.kind)
    assert best.total_12m_eur == ElectricityPricing().over_last(3).quote(best.plan).total_12m_eur > year.total_12m_eur
    assert stored.total_12m_eur == year.total_12m_eur
    assert stored.monthly_eur == year.monthly_schedule[0].monthly_eur < 100
    assert market.contract(ELECTRICITY) == stored
    assert stored.total_12m_eur < before.total_12m_eur  # a real saving over a year, not the 3-month projection
    assert market.today(ELECTRICITY) == stored  # no windowed "today" is left behind


def test_the_services_view_and_the_next_negotiation_use_the_twelve_month_figures_after_a_windowed_authorize():
    from negotiator.app_api.views import services_view

    market = seed.build_market()
    proposal = market.propose(best_of_a_three_month_negotiation(market).id, "porque sí")
    (stored,) = market.authorize(proposal.id)

    card = services_view(market)["services"][0]
    market.request_offers(NegotiationKind.ELECTRICITY, ElectricityWishes())

    assert card["monthly_eur"] == stored.monthly_eur < 100
    assert market.today(ELECTRICITY).total_12m_eur == stored.total_12m_eur
    assert market.contract(ELECTRICITY).total_12m_eur == stored.total_12m_eur


def test_authorizing_the_electricity_of_a_windowed_energy_proposal_stores_twelve_months():
    market = seed.build_market()
    result = market.request_offers(NegotiationKind.ENERGY, market.resolve_wishes("energy", {"consumption_months": 3}))
    ranked = next(item for item in result.combinations if not item.current and item.offers[0].service is ELECTRICITY)
    proposal = market.propose(ranked.id, "porque sí")

    stored = market.authorize(proposal.id)

    electricity = next(c for c in stored if c.service is ELECTRICITY)
    offer = next(o for o in ranked.offers if o.service is ELECTRICITY)
    assert electricity.total_12m_eur == ElectricityPricing().quote(offer.plan, offer.kind).total_12m_eur
    assert electricity.total_12m_eur < offer.total_12m_eur  # the offer is the 3-month projection
    assert electricity.pack == offer.pack  # the pack discount lives in the tariff and stays
    for contract in stored:  # gas is never windowed: its figures are the offer's
        if contract.service is ServiceKind.GAS:
            gas_offer = next(o for o in ranked.offers if o.service is ServiceKind.GAS)
            assert contract.total_12m_eur == gas_offer.total_12m_eur


def test_every_offer_of_a_negotiation_is_priced_over_its_window_and_its_power_follows_the_window():
    market = seed.build_market()
    result = market.request_offers(NegotiationKind.ELECTRICITY, ElectricityWishes(consumption_months=3))
    pricing = ElectricityPricing().over_last(3)

    assert result.offers
    for offer in result.offers:
        assert offer.total_12m_eur == pricing.quote(offer.plan).total_12m_eur
        assert offer.plan.power_kw == pricing.recommended_power_kw


def test_the_energy_negotiation_applies_the_window_to_electricity_and_not_to_gas():
    twelve, three = seed.build_market(), seed.build_market()

    year = twelve.request_offers(NegotiationKind.ENERGY, EnergyWishes())
    window = three.request_offers(NegotiationKind.ENERGY, EnergyWishes(consumption_months=3))

    def gas_totals(result):
        return sorted(o.total_12m_eur for o in result.offers if o.service is ServiceKind.GAS and o.pack is None)

    def electricity_totals(result):
        return sorted(o.total_12m_eur for o in result.offers if o.service is ServiceKind.ELECTRICITY and o.pack is None)

    assert gas_totals(year) == gas_totals(window)
    assert electricity_totals(year) != electricity_totals(window)
    assert three.today(ServiceKind.GAS) == three.contract(ServiceKind.GAS)
    assert three.today(ELECTRICITY).total_12m_eur > twelve.today(ELECTRICITY).total_12m_eur + 100


# --- the requirement: another winner when the last three months are the ones that count ------------------------------


def best_electricity(wishes: ElectricityWishes):
    market = seed.build_market()
    result = market.request_offers(NegotiationKind.ELECTRICITY, wishes)
    counters = market.request_counteroffers()
    return min([*result.offers, *counters.offers], key=lambda offer: offer.total_12m_eur)


def test_the_default_request_has_another_winner_over_the_last_three_months():
    year, quarter = best_electricity(ElectricityWishes()), best_electricity(ElectricityWishes(consumption_months=3))

    assert (year.company_name, year.plan.name) == ("Repsmock", "Tarifa Energía Barata 12")  # a single price
    assert year.total_12m_eur == 1006.64
    # Three periods, which reward the night: Mockerdrola keeps the holder with its retention discount (it declines on
    # the year, where it would need 13.5 %).
    assert (quarter.company_name, quarter.plan.name) == ("Mockerdrola", "Tarifa Tres Tramos Fidelidad")
    assert quarter.kind == OfferKind.RETENTION and quarter.plan.tariff.periods == 3
    assert quarter.total_12m_eur == 1430.97


def test_the_energy_negotiation_also_changes_its_electricity_with_the_window():
    def winner(wishes):
        market = seed.build_market()
        market.request_offers(NegotiationKind.ENERGY, wishes)
        counters = market.request_counteroffers()
        return counters.combinations[0].combination.title

    assert winner(EnergyWishes()) != winner(EnergyWishes(consumption_months=3))


def test_a_half_year_window_is_in_between_and_every_window_gives_an_answer():
    for months in (12, 9, 6, 3, 1):
        assert best_electricity(ElectricityWishes(consumption_months=months)).total_12m_eur > 0


# --- the electricity and luz y gas scenarios over the last three months -----------------------------------------------

SCENARIO_WISHES = {
    "A": {},
    "B": {"max_permanence_months": 0},
    "C": {"accept_indexed": True},
    "D": {"renewable_only": True},
    "E": {"adjust_power": False},
}
# letter -> (winner company, plan, first year), runner-up (company, plan, first year); today is 1,779.55 over the window
ELECTRICITY_OVER_THREE_MONTHS = {
    "A": (("Mockerdrola", "Tarifa Tres Tramos Fidelidad", 1430.97), ("Fakturgy", "Tarifa Ahorro 12", 1437.98)),
    "B": (("Mockerdrola", "Tarifa Tres Tramos Fidelidad", 1465.71), ("Falsesa", "Tarifa Tres Tramos", 1472.24)),
    "C": (("Comercializadora de referencia", "PVPC (tarifa regulada)", 1340.44), ("Falsesa", "Tarifa Mercado", 1411.38)),
    "D": (("Falsesa", "Tarifa Verde", 1507.72), ("Fakturgy", "Tarifa Ahorro Verde 12", 1553.41)),
    "E": (("Fakturgy", "Tarifa Ahorro 12", 1482.29), ("Repsmock", "Tarifa Energía Barata 12", 1503.99)),
}
# letter -> winner (title, first year), runner-up (title, first year); today is 2,563.00 over the window
ENERGY_OVER_THREE_MONTHS = {
    "A": (("Pack Luz y Gas Fidelidad de Mockerdrola", 2061.99), ("Pack Dúo de Falsesa", 2069.45)),
    "B": (("Pack Luz y Gas Fidelidad de Mockerdrola", 2061.99), ("Pack Dúo de Falsesa", 2069.45)),
    "C": (("Luz y gas con Comercializadora de referencia", 1897.68), ("Pack Dúo de Falsesa", 2069.45)),
    "D": (("Pack Dúo de Falsesa", 2102.96), ("Luz con Falsesa y gas con Fakenosa", 2155.47)),
    "E": (("Pack Luz y Gas Fidelidad de Mockerdrola", 2112.21), ("Pack Dúo de Falsesa", 2124.45)),
}


@pytest.mark.parametrize("name", SCENARIO_WISHES)
def test_electricity_scenarios_over_the_last_three_months(name):
    market = seed.build_market()
    result = market.request_offers(
        NegotiationKind.ELECTRICITY, ElectricityWishes(**SCENARIO_WISHES[name], consumption_months=3)
    )
    offers = sorted([*result.offers, *market.request_counteroffers().offers], key=lambda o: o.total_12m_eur)

    winner, runner_up = ELECTRICITY_OVER_THREE_MONTHS[name]
    assert [(o.company_name, o.plan.name, o.total_12m_eur) for o in offers[:2]] == [winner, runner_up]
    assert market.today(ELECTRICITY).total_12m_eur == 1779.55


@pytest.mark.parametrize("name", SCENARIO_WISHES)
def test_energy_scenarios_over_the_last_three_months(name):
    market = seed.build_market()
    market.request_offers(NegotiationKind.ENERGY, EnergyWishes(**SCENARIO_WISHES[name], consumption_months=3))
    ranked = market.request_counteroffers().combinations

    winner, runner_up = ENERGY_OVER_THREE_MONTHS[name]
    assert [(r.combination.title, r.combination.total_12m_eur) for r in ranked[:2]] == [winner, runner_up]
    assert market.today(ELECTRICITY).total_12m_eur + market.today(ServiceKind.GAS).total_12m_eur == 2563.00
