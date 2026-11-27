"""Electricity priced for the demo home, taxes included: the holder today, power advice and the retention discount."""

from negotiator.electricity_catalog import (
    CATALOGUE,
    CONTRACTED_POWER_KW,
    FALSESA_MARKET,
    FALSESA_THREE_PERIODS,
    MOCKERDROLA_SINGLE,
    MOCKERDROLA_THREE_PERIODS,
    REPSMOCK_CHEAP_ENERGY,
    PeriodRates,
)
from negotiator.energy_company import EnergyCompany
from negotiator.electricity_pricing import ElectricityPricing, demo_year
from negotiator.protocol import ElectricityPlan, OfferKind
from negotiator.requests import ElectricityRequest
from negotiator.wishes import ElectricityWishes

PRICING = ElectricityPricing()


def plan(tariff, power_kw=CONTRACTED_POWER_KW) -> ElectricityPlan:
    return ElectricityPlan(tariff=tariff, power_kw=power_kw)


def test_today_costs_103_56_a_month_with_taxes_over_the_first_year():
    today = PRICING.quote(plan(MOCKERDROLA_SINGLE))

    assert today.total_12m_eur == 1242.71
    assert [(p.from_month, p.to_month, p.monthly_eur) for p in today.monthly_schedule] == [(1, None, 103.56)]
    assert today.monthly_is_estimate
    assert (today.kind, today.permanence_months) == (OfferKind.CATALOG, 0)


def test_the_year_is_the_demo_home_with_the_cars_charging_at_night():
    kwh = PRICING.consumption.annual_kwh

    assert 4700 <= kwh.total() <= 4800
    assert kwh.shares_percent() == {"peak": 33, "flat": 19, "valley": 48}
    assert PRICING.year is demo_year()


def test_the_recommended_power_comes_from_the_maximeter():
    assert PRICING.recommended_power_kw == 3.45


def test_a_lower_power_is_cheaper_for_the_same_tariff():
    assert PRICING.quote(plan(MOCKERDROLA_SINGLE, 3.45)).total_12m_eur == 1183.99


def test_every_kind_of_tariff_is_priced_from_the_same_hourly_profile():
    totals = {tariff.full_name: PRICING.quote(plan(tariff, 3.45)).total_12m_eur for tariff in CATALOGUE}

    assert totals["Comercializadora de referencia PVPC (tarifa regulada)"] == 975.43
    assert totals["Falsesa Tarifa Mercado"] == 1055.80  # indexed
    assert totals["Mockerdrola Tarifa Tres Tramos"] == 1124.92  # fixed, three periods
    assert totals["Repsmock Tarifa Energía Barata 12"] == 1006.64  # fixed, single price


def test_the_discount_lowers_the_energy_prices_and_the_total_and_is_a_retention_quote():
    quote = PRICING.quote(plan(MOCKERDROLA_THREE_PERIODS, 3.45))

    counter = PRICING.with_discount(quote, 8.5, "Fidelidad")

    assert counter.kind == OfferKind.RETENTION
    assert counter.plan.name == "Tarifa Tres Tramos Fidelidad"
    assert counter.plan.tariff.energy_eur_per_kwh == PeriodRates(peak=0.2031, flat=0.1446, valley=0.0988)
    assert counter.plan.tariff.power_eur_per_kw_day == MOCKERDROLA_THREE_PERIODS.power_eur_per_kw_day
    assert counter.total_12m_eur == 1045.19


def test_a_company_quotes_every_tariff_it_sells():
    falsesa = EnergyCompany(
        "falsesa", "Falsesa", tuple(t for t in CATALOGUE if t.company_id == "falsesa")
    )
    request = ElectricityRequest(ElectricityWishes(), PRICING, "mockerdrola", 3.45, 4.6)

    quotes = falsesa.quotes(request)

    assert [q.plan.name for q in quotes] == ["Tarifa Fija", "Tarifa Tres Tramos", "Tarifa Verde", "Tarifa Mercado"]
    assert all(q.plan.power_kw == 3.45 and q.plan.changes_power_from_kw == 4.6 for q in quotes)
    assert quotes[1].plan.tariff == FALSESA_THREE_PERIODS and quotes[3].plan.tariff == FALSESA_MARKET


def test_a_plan_that_keeps_the_power_does_not_say_it_changes_it():
    company = EnergyCompany("repsmock", "Repsmock", (REPSMOCK_CHEAP_ENERGY,))
    request = ElectricityRequest(ElectricityWishes(adjust_power=False), PRICING, "mockerdrola", 4.6, 4.6)

    [quote] = company.quotes(request)

    assert quote.plan.changes_power_from_kw is None
    assert quote.total_12m_eur == 1069.63

