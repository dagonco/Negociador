"""Luz y gas together, from the real pricings: the luz y gas rows A to E. The exclusions are the market's;
here a small helper applies the holder's limits to the quotes, as the market will."""

from dataclasses import dataclass

from negotiator.electricity_catalog import CATALOGUE, CONTRACTED_POWER_KW
from negotiator.electricity_pricing import ElectricityPricing
from negotiator.gas_catalog import GAS_CATALOGUE
from negotiator.gas_pricing import GasPricing
from negotiator.packs import (
    Combination,
    CombinationKind,
    PackPolicy,
    PackPricing,
    behind_best_eur,
    contrast_text,
    rank,
    retention_counter,
    split,
)
from negotiator.protocol import ElectricityPlan, GasPlan, OfferKind, Quote
from negotiator.retention import Declined, RetentionRule

ELECTRICITY = ElectricityPricing()
PRICING = PackPricing(ELECTRICITY, GasPricing())
RULE = RetentionRule(max_discount_pct=10, beat_best_rival_by_eur=5)  # Mockerdrola's, as in seed.py
MOCKERDROLA = PackPolicy("Pack Luz y Gas", 5, 10)
POLICIES = {
    "mockerdrola": MOCKERDROLA,
    "falsesa": PackPolicy("Pack Dúo", 6, 11),
    "fakturgy": PackPolicy("Pack Ahorro Luz y Gas 12", 3, 2, permanence_months=12),
}
TODAY = 1242.71 + 783.45
NEEDS_10_5 = Declined("Para mejorar la mejor oferta necesitaría un 10,5 % y su límite es un 10 %")


@dataclass(frozen=True)
class Wishes:
    renewable_only: bool = False
    accept_indexed: bool = False
    max_permanence_months: int = 24
    adjust_power: bool = True


@dataclass
class Result:
    electricity: list[Quote]
    gas: list[Quote]
    combinations: list[Combination]
    retention: Combination | Declined | None

    @property
    def ranked(self) -> list[Combination]:
        return rank(self.combinations + ([self.retention] if isinstance(self.retention, Combination) else []))


def of_company(quotes: list[Quote], company_id: str) -> list[Quote]:
    return [q for q in quotes if q.plan.tariff.company_id == company_id]


def negotiate(wishes: Wishes) -> Result:
    """What the market will do: valid quotes, a pack per company, the best split, then the retention."""
    power = ELECTRICITY.recommended_power_kw if wishes.adjust_power else CONTRACTED_POWER_KW
    electricity = [
        ELECTRICITY.quote(ElectricityPlan(tariff=t, power_kw=power))
        for t in CATALOGUE
        if not (wishes.renewable_only and not t.renewable)
        and not (t.is_indexed and not wishes.accept_indexed)
        and t.permanence_months <= wishes.max_permanence_months
    ]
    gas = [
        PRICING.gas.quote(GasPlan(tariff=t))
        for t in GAS_CATALOGUE
        if not (t.is_regulated and not wishes.accept_indexed) and t.permanence_months <= wishes.max_permanence_months
    ]
    combinations: list[Combination] = []
    for company_id, policy in POLICIES.items():
        pack = PRICING.pack(policy, of_company(electricity, company_id), of_company(gas, company_id))
        if pack is not None and pack.permanence_months <= wishes.max_permanence_months:
            combinations.append(pack)
    if best := split(electricity, gas):
        combinations.append(best)
    retention = retention_counter(RULE, MOCKERDROLA, "mockerdrola", PRICING, electricity, gas, combinations)
    return Result(electricity, gas, combinations, retention)


def test_row_a_the_split_wins_and_the_best_pack_is_23_57_behind():
    result = negotiate(Wishes())
    ranked = result.ranked

    assert [(c.kind, c.title, c.total_12m_eur) for c in ranked[:2]] == [
        (CombinationKind.SPLIT, "Luz con Repsmock y gas con Fakenosa", 1654.39),
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1677.96),
    ]
    assert [c.total_12m_eur for c in ranked[2:]] == [1690.99, 1799.16]
    assert behind_best_eur(ranked)[:2] == [0.0, 23.57]
    assert round(ranked[0].total_12m_eur - TODAY, 2) == -371.77
    assert ranked[0].monthly_eur == 137.87  # 83.89 + 53.98
    assert ranked[0].permanence_months == 12
    assert result.retention == NEEDS_10_5
    assert contrast_text(ranked) == "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa)."


def test_row_b_mockerdrola_keeps_the_holder_with_9_percent_on_its_pack_8_53_ahead():
    result = negotiate(Wishes(max_permanence_months=0))
    ranked = result.ranked
    retention = result.retention

    assert isinstance(retention, Combination)
    assert (retention.kind, retention.title) == (CombinationKind.RETENTION, "Pack Luz y Gas Fidelidad de Mockerdrola")
    assert [part.plan.tariff.name for part in retention.parts] == ["Tarifa Tres Tramos Fidelidad", "Gas Tarifa Fija Fidelidad"]
    assert [part.kind for part in retention.parts] == [OfferKind.RETENTION] * 2
    assert retention.permanence_months == 0
    assert [(c.title, c.total_12m_eur) for c in ranked] == [
        ("Pack Luz y Gas Fidelidad de Mockerdrola", 1669.43),
        ("Pack Dúo de Falsesa", 1677.96),
        ("Luz con Falsesa y gas con Galmock", 1748.71),
        ("Pack Luz y Gas de Mockerdrola", 1799.16),
    ]
    assert behind_best_eur(ranked)[1] == 8.53
    assert round(retention.total_12m_eur - TODAY, 2) == -356.73
    assert retention.monthly_eur == 139.12  # 83.17 + 55.95
    # 9 % is the smallest half point that reaches Falsesa's pack less 5 euros: 8.5 % does not.
    mockerdrola_pack = next(c for c in result.combinations if c.company_id == "mockerdrola")
    assert PRICING.with_discount(mockerdrola_pack, 8.5, "Fidelidad").total_12m_eur > 1677.96 - 5
    assert PRICING.with_discount(mockerdrola_pack, 9, "Fidelidad") == retention
    assert contrast_text(ranked) == (
        "El Pack Luz y Gas Fidelidad de Mockerdrola ahorra 79,28 € al año frente a la mejor opción por separado."
    )


def test_row_c_two_regulated_contracts_win_and_mockerdrola_would_need_19_percent():
    result = negotiate(Wishes(accept_indexed=True))
    ranked = result.ranked

    assert (ranked[0].kind, ranked[0].title, ranked[0].total_12m_eur) == (
        CombinationKind.SPLIT,
        "Luz y gas con Comercializadora de referencia",
        1532.67,
    )
    assert (ranked[1].title, ranked[1].total_12m_eur) == ("Pack Dúo de Falsesa", 1677.96)
    assert behind_best_eur(ranked)[1] == 145.29
    assert round(ranked[0].total_12m_eur - TODAY, 2) == -493.49
    assert ranked[0].monthly_eur == 127.73  # 81.29 + 46.44
    assert result.retention == Declined("Para mejorar la mejor oferta necesitaría un 19 % y su límite es un 10 %")


def test_row_d_the_pack_on_the_renewable_tariff_wins_by_26_89_and_mockerdrola_stays_silent():
    result = negotiate(Wishes(renewable_only=True))
    ranked = result.ranked

    assert [(c.kind, c.title, c.total_12m_eur) for c in ranked[:3]] == [
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1699.89),
        (CombinationKind.SPLIT, "Luz con Falsesa y gas con Fakenosa", 1726.78),
        (CombinationKind.PACK, "Pack Ahorro Luz y Gas 12 de Fakturgy", 1764.45),
    ]
    assert ranked[0].electricity.plan.tariff.name == "Tarifa Verde"
    assert behind_best_eur(ranked)[1] == 26.89
    assert round(ranked[0].total_12m_eur - TODAY, 2) == -326.27
    assert ranked[0].monthly_eur == 141.66  # 85.42 + 56.24
    assert result.retention is None
    assert contrast_text(ranked) == "El Pack Dúo de Falsesa ahorra 26,89 € al año frente a la mejor opción por separado."


def test_row_e_keeping_4_6_kw_the_split_across_two_companies_wins_by_16_94_and_mockerdrola_would_need_10_5_percent():
    result = negotiate(Wishes(adjust_power=False))
    ranked = result.ranked

    assert [(c.kind, c.title, c.total_12m_eur) for c in ranked[:3]] == [
        (CombinationKind.SPLIT, "Luz con Fakturgy y gas con Fakenosa", 1716.01),
        (CombinationKind.PACK, "Pack Dúo de Falsesa", 1732.95),
        (CombinationKind.PACK, "Pack Ahorro Luz y Gas 12 de Fakturgy", 1735.30),
    ]
    assert behind_best_eur(ranked)[1] == 16.94
    assert round(ranked[0].total_12m_eur - TODAY, 2) == -310.15
    assert ranked[0].monthly_eur == 143.00  # 89.02 + 53.98
    assert result.retention == NEEDS_10_5


def test_a_pack_has_the_discounts_on_the_prices_of_both_supplies_and_the_longest_permanence():
    result = negotiate(Wishes())
    fakturgy = next(c for c in result.combinations if c.company_id == "fakturgy")
    falsesa = next(c for c in result.combinations if c.company_id == "falsesa")

    assert [part.kind for part in fakturgy.parts] == [OfferKind.PACK] * 2
    assert [part.permanence_months for part in fakturgy.parts] == [12, 12]
    assert falsesa.gas.plan.tariff.variable_eur_per_kwh == 0.0534  # 0.0600 less 11 %
    assert falsesa.gas.plan.tariff.fixed_eur_per_month == 8.50
    assert falsesa.electricity.plan.tariff.name == "Tarifa Tres Tramos"  # the tariffs keep their names
    assert (falsesa.kind, falsesa.pack_name) == (CombinationKind.PACK, "Pack Dúo")


def test_the_pack_permanence_applies_to_both_parts_even_when_the_tariffs_have_none():
    quotes = negotiate(Wishes(max_permanence_months=0))

    pack = PRICING.pack(
        PackPolicy("Pack Largo", 6, 11, permanence_months=24),
        of_company(quotes.electricity, "falsesa"),
        of_company(quotes.gas, "falsesa"),
    )

    assert [part.permanence_months for part in pack.parts] == [24, 24]


def test_there_is_no_pack_without_a_fixed_quote_for_each_supply():
    quotes = negotiate(Wishes(accept_indexed=True))
    pvpc, tur = of_company(quotes.electricity, "reference"), of_company(quotes.gas, "reference")
    policy = PackPolicy("Pack X", 5, 5)

    assert pvpc and tur  # valid for this holder, but never in a pack
    assert PRICING.pack(policy, pvpc, tur) is None
    assert PRICING.pack(policy, [], of_company(quotes.gas, "falsesa")) is None


def test_when_its_pack_is_not_valid_mockerdrola_retains_with_its_own_electricity_plus_its_own_gas():
    result = negotiate(Wishes(max_permanence_months=0))
    without_its_pack = [c for c in result.combinations if c.company_id != "mockerdrola"]

    answer = retention_counter(RULE, MOCKERDROLA, "mockerdrola", PRICING, result.electricity, result.gas, without_its_pack)

    # Without the 5 % and 10 % pack discounts underneath it would need 15,5 % (9 % on its pack).
    assert answer == Declined("Para mejorar la mejor oferta necesitaría un 15,5 % y su límite es un 10 %")


def test_the_counter_beats_the_best_rival_by_5_euros_over_the_first_year():
    result = negotiate(Wishes(max_permanence_months=0))
    best_rival = min(c.total_12m_eur for c in result.combinations if c.company_id != "mockerdrola")

    assert result.retention.total_12m_eur <= best_rival - 5


def test_without_a_pack_the_contrast_says_so():
    result = negotiate(Wishes(renewable_only=True, max_permanence_months=0))
    only_splits = [c for c in result.combinations if c.kind is CombinationKind.SPLIT]

    assert contrast_text(only_splits) == "Ningún pack cumple tus límites."
    assert contrast_text([]) == "Ningún pack cumple tus límites."


def test_a_tie_between_the_best_pack_and_the_best_split_is_said_plainly():
    pack = next(c for c in negotiate(Wishes()).combinations if c.company_id == "falsesa")
    tie = Combination(CombinationKind.SPLIT, pack.electricity, pack.gas)

    assert contrast_text([pack, tie]) == "El Pack Dúo de Falsesa cuesta lo mismo que la mejor opción por separado."


def test_ranking_orders_by_first_year_total():
    result = negotiate(Wishes())

    ranked = rank(list(reversed(result.combinations)))

    assert [c.total_12m_eur for c in ranked] == sorted(c.total_12m_eur for c in result.combinations)
    assert behind_best_eur([]) == []
