from negotiator.gas_catalog import GAS_CATALOGUE, MOCKERDROLA_GAS
from negotiator.gas_pricing import GasPricing, gas_year
from negotiator.protocol import GasPlan, OfferKind, ServiceKind

PRICING = GasPricing()


def plan(tariff) -> GasPlan:
    return GasPlan(tariff=tariff)


def test_today_costs_65_29_a_month_with_taxes_over_the_first_year():
    today = PRICING.quote(plan(MOCKERDROLA_GAS))

    assert today.total_12m_eur == 783.45
    assert [(p.from_month, p.to_month, p.monthly_eur) for p in today.monthly_schedule] == [(1, None, 65.29)]
    assert today.monthly_is_estimate
    assert (today.kind, today.permanence_months, today.service) == (OfferKind.CATALOG, 0, ServiceKind.GAS)


def test_the_year_is_the_demo_home_with_winter_heating():
    year = PRICING.year

    assert (year.annual_kwh, year.heating_kwh, year.heating_share_percent) == (8051.6, 5040.4, 63)
    assert year is gas_year()


def test_every_tariff_of_the_catalogue_is_priced_over_the_same_year():
    quotes = {tariff.full_name: PRICING.quote(plan(tariff)) for tariff in GAS_CATALOGUE}

    assert {name: (q.total_12m_eur, q.monthly_schedule[0].monthly_eur) for name, q in quotes.items()} == {
        "Mockerdrola Gas Tarifa Fija": (783.45, 65.29),
        "Falsesa Gas Fijo": (739.19, 61.60),
        "Fakturgy Gas Ahorro 12": (704.17, 58.68),
        "Galmock Gas Sin Permanencia": (692.95, 57.75),
        "Fakenosa Gas Precio Fijo 12": (647.75, 53.98),
        "Comercializadora de referencia TUR 2 (tarifa regulada)": (557.24, 46.44),
    }
    assert [q.permanence_months for q in quotes.values()] == [0, 0, 12, 0, 12, 0]


def test_the_discount_lowers_the_variable_price_and_the_total_and_is_a_retention_quote():
    quote = PRICING.quote(plan(MOCKERDROLA_GAS))

    counter = PRICING.with_discount(quote, 8.5, "Fidelidad")

    assert counter.kind == OfferKind.RETENTION
    assert counter.plan.name == "Gas Tarifa Fija Fidelidad"
    assert counter.plan.tariff.variable_eur_per_kwh == 0.0581
    assert counter.plan.tariff.fixed_eur_per_month == 9.20
    assert counter.total_12m_eur < quote.total_12m_eur
