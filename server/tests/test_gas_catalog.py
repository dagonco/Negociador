from datetime import date

import pytest

from negotiator.gas_catalog import (
    FAKENOSA_GAS,
    GAS_CATALOGUE,
    MOCKERDROLA_GAS,
    TODAY_GAS_TARIFF,
    TOLL_FIXED_EUR_PER_MONTH,
    TOLL_VARIABLE_EUR_PER_KWH,
    TUR,
    GasTariff,
    QuarterPrice,
)


def test_the_holder_today_is_mockerdrola_gas_tarifa_fija():
    assert TODAY_GAS_TARIFF is MOCKERDROLA_GAS
    assert (MOCKERDROLA_GAS.fixed_eur_per_month, MOCKERDROLA_GAS.variable_eur_per_kwh) == (9.20, 0.0635)
    assert MOCKERDROLA_GAS.permanence_months == 0


def test_the_catalogue_has_five_companies_and_the_tur_reference():
    assert [tariff.full_name for tariff in GAS_CATALOGUE] == [
        "Mockerdrola Gas Tarifa Fija",
        "Falsesa Gas Fijo",
        "Fakturgy Gas Ahorro 12",
        "Galmock Gas Sin Permanencia",
        "Fakenosa Gas Precio Fijo 12",
        "Comercializadora de referencia TUR 2 (tarifa regulada)",
    ]
    assert {t.company_id for t in GAS_CATALOGUE} == {"mockerdrola", "falsesa", "fakturgy", "galmock", "fakenosa", "reference"}


def test_only_fakturgy_and_fakenosa_ask_for_12_months_of_permanence():
    assert {t.name for t in GAS_CATALOGUE if t.permanence_months} == {"Gas Ahorro 12", "Gas Precio Fijo 12"}
    assert FAKENOSA_GAS.permanence_months == 12


def test_no_tariff_is_below_the_tolls_and_charges():
    assert (TOLL_FIXED_EUR_PER_MONTH, TOLL_VARIABLE_EUR_PER_KWH) == (2.50, 0.0113)
    for tariff in GAS_CATALOGUE:
        assert tariff.fixed_eur_per_month >= TOLL_FIXED_EUR_PER_MONTH, tariff.full_name
        prices = [q.eur_per_kwh for q in tariff.regulated_quarters] or [tariff.variable_eur_per_kwh]
        assert min(prices) >= TOLL_VARIABLE_EUR_PER_KWH, tariff.full_name


def test_the_tur_is_the_only_regulated_tariff_and_its_price_follows_the_quarter():
    assert [t for t in GAS_CATALOGUE if t.is_regulated] == [TUR]
    assert TUR.fixed_eur_per_month == 5.66
    assert TUR.variable_eur_per_kwh_on(date(2025, 11, 26)) == 0.0447
    assert TUR.variable_eur_per_kwh_on(date(2026, 1, 1)) == 0.0472
    assert TUR.variable_eur_per_kwh_on(date(2026, 6, 30)) == 0.0361
    assert TUR.variable_eur_per_kwh_on(date(2026, 7, 1)) == 0.0412
    assert TUR.variable_eur_per_kwh_on(date(2026, 11, 25)) == 0.0504
    assert MOCKERDROLA_GAS.variable_eur_per_kwh_on(date(2026, 1, 1)) == 0.0635


def test_a_tariff_has_either_a_fixed_price_or_regulated_quarters():
    with pytest.raises(ValueError):
        GasTariff("x", "X", "Both", 5.0, variable_eur_per_kwh=0.05, regulated_quarters=(QuarterPrice(date(2026, 1, 1), 0.05),))
    with pytest.raises(ValueError):
        GasTariff("x", "X", "Neither", 5.0)


def test_the_discount_lowers_the_variable_price_only_and_the_tur_cannot_be_discounted():
    discounted = MOCKERDROLA_GAS.with_variable_discount(8.5, "Gas Tarifa Fija Fidelidad")

    assert discounted.name == "Gas Tarifa Fija Fidelidad"
    assert discounted.variable_eur_per_kwh == 0.0581  # 4 decimals, as the electricity discount
    assert discounted.fixed_eur_per_month == 9.20
    with pytest.raises(ValueError):
        TUR.with_variable_discount(10, "TUR Fidelidad")
