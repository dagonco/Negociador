import pytest

from negotiator.electricity_catalog import (
    CATALOGUE,
    CONTRACTED_POWER_KW,
    MOCKERDROLA_SINGLE,
    PVPC,
    TODAY_TARIFF,
    PeriodRates,
    PriceKind,
    Tariff,
)
from negotiator.power_advice import PowerRates


def by_name(company_id: str) -> list[Tariff]:
    return [tariff for tariff in CATALOGUE if tariff.company_id == company_id]


def test_the_holder_today_is_mockerdrola_with_a_single_price_and_4_6_kw():
    assert TODAY_TARIFF is MOCKERDROLA_SINGLE
    assert TODAY_TARIFF.company_id == "mockerdrola"
    assert TODAY_TARIFF.single_price
    assert TODAY_TARIFF.periods == 1
    assert TODAY_TARIFF.energy_eur_per_kwh == PeriodRates.same(0.165)
    assert CONTRACTED_POWER_KW == 4.6


def test_the_catalogue_has_the_four_companies_and_the_pvpc_reference():
    assert {tariff.company_id for tariff in CATALOGUE} == {"mockerdrola", "falsesa", "fakturgy", "repsmock", "reference"}
    assert len({tariff.full_name for tariff in CATALOGUE}) == len(CATALOGUE)
    assert PVPC.kind is PriceKind.PVPC
    assert PVPC in CATALOGUE


def test_only_fixed_tariffs_have_energy_prices():
    for tariff in CATALOGUE:
        assert (tariff.energy_eur_per_kwh is not None) == (tariff.kind is PriceKind.FIXED)
        assert tariff.is_indexed == (tariff.kind is not PriceKind.FIXED)
    with pytest.raises(ValueError):
        Tariff("x", "X", "Mal", PriceKind.INDEXED, PowerRates(0.1, 0.01), energy_eur_per_kwh=PeriodRates.same(0.1))
    with pytest.raises(ValueError):
        Tariff("x", "X", "Mal", PriceKind.FIXED, PowerRates(0.1, 0.01))


def test_the_catalogue_mixes_single_and_three_period_fixed_indexed_and_renewable_tariffs():
    assert any(tariff.periods == 1 and not tariff.is_indexed for tariff in CATALOGUE)
    assert any(tariff.periods == 3 and not tariff.is_indexed for tariff in CATALOGUE)
    assert {tariff.kind for tariff in CATALOGUE} == set(PriceKind)
    assert {tariff.permanence_months for tariff in CATALOGUE} == {0, 12}
    assert any(tariff.renewable for tariff in CATALOGUE) and any(not tariff.renewable for tariff in CATALOGUE)


def test_prices_are_credible_for_a_spanish_home():
    for tariff in CATALOGUE:
        assert 25 <= tariff.power_eur_per_kw_day.per_kw_year() <= 45  # EUR per kW and year
        if tariff.energy_eur_per_kwh:
            energy = tariff.energy_eur_per_kwh
            assert 0.09 <= energy.valley <= energy.flat <= energy.peak <= 0.25


def test_mockerdrola_has_no_renewable_tariff_and_no_permanence():
    own = by_name("mockerdrola")
    assert len(own) == 2
    assert not any(tariff.renewable or tariff.permanence_months for tariff in own)


def test_energy_discount_lowers_every_energy_price_and_keeps_the_power():
    three_periods = by_name("mockerdrola")[1]
    discounted = three_periods.with_energy_discount(10, "Tarifa Tres Tramos Fidelidad")

    assert discounted.name == "Tarifa Tres Tramos Fidelidad"
    assert discounted.energy_eur_per_kwh == PeriodRates(peak=0.1998, flat=0.1422, valley=0.0972)
    assert discounted.power_eur_per_kw_day == three_periods.power_eur_per_kw_day
    with pytest.raises(ValueError):
        PVPC.with_energy_discount(5, "No")


def test_the_pvpc_is_sold_by_the_reference_retailer():
    assert (PVPC.company_name, PVPC.name) == ("Comercializadora de referencia", "PVPC (tarifa regulada)")
