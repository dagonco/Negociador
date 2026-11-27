"""Luz y gas together, as pure functions: a company's pack, the best split, the ranking of combinations, the retention
of the whole combination and the sentence that contrasts the best pack with the best split.

A combination is one electricity quote plus one gas quote, whoever sells them. It is priced like any quote, by its
first-year total, so the shared `RetentionRule` works on it unchanged. The market decides which quotes are valid
(the holder's limits); everything here takes valid quotes and never excludes. The model never computes: the totals,
the gaps and the sentence come from here.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from negotiator import spanish
from negotiator.electricity_pricing import ElectricityPricing
from negotiator.gas_pricing import GasPricing
from negotiator.pricing import cents, named
from negotiator.protocol import ElectricityPlan, GasPlan, Offer, OfferKind, Quote
from negotiator.retention import Declined, RetentionRule

NO_PACK_TEXT = "Ningún pack cumple tus límites."


class CombinationKind(StrEnum):
    PACK = "pack"  # one company's pack
    SPLIT = "split"  # the best electricity plus the best gas, from any companies
    RETENTION = "retention"  # the current company's counter-offer on a whole combination


@dataclass(frozen=True)
class PackPolicy:
    """A company's pack: a discount on the €/kWh prices of each supply and the pack's own permanence."""

    name: str
    electricity_discount_pct: float
    gas_discount_pct: float
    permanence_months: int = 0


@dataclass(frozen=True)
class Combination:
    """Two quotes (or offers: an `Offer` is a `Quote`) priced together. `pack_name` is the pack the combination is
    or, for the split a company would retain with, would be."""

    kind: CombinationKind
    electricity: Quote
    gas: Quote
    pack_name: str | None = None

    @property
    def parts(self) -> tuple[Quote, Quote]:
        return (self.electricity, self.gas)

    @property
    def total_12m_eur(self) -> float:
        return float(sum((cents(part.total_12m_eur) for part in self.parts), Decimal(0)))

    @property
    def monthly_eur(self) -> float:
        """The sum of the two monthly estimates: two bills."""
        return float(sum((cents(part.highest_monthly_eur) for part in self.parts), Decimal(0)))

    @property
    def permanence_months(self) -> int:
        return max(part.permanence_months for part in self.parts)

    @property
    def company_id(self) -> str | None:
        """The company that sells both parts, or None when they come from different companies."""
        ids = {_tariff_of(part).company_id for part in self.parts}
        return ids.pop() if len(ids) == 1 else None

    @property
    def title(self) -> str:
        """"Pack Dúo de Falsesa", "Luz con Repsmock y gas con Fakenosa"."""
        electricity_company = _tariff_of(self.electricity).company_name
        gas_company = _tariff_of(self.gas).company_name
        if self.kind is CombinationKind.SPLIT:
            if electricity_company == gas_company:
                return f"Luz y gas con {electricity_company}"
            return f"Luz con {electricity_company} y gas con {gas_company}"
        return f"{self.pack_name} de {electricity_company}"


@dataclass(frozen=True)
class Ranked:
    """A combination in a ranking: its id, its place, and the figures the holder compares, ready. The parts are the
    offers the companies issued (`electricity`, `gas`)."""

    id: str
    rank: int
    combination: Combination
    difference_12m_eur: float  # against what the holder pays today for both supplies; positive: pays more
    behind_best_eur: float  # how far it is from the best
    current: bool = False  # it is exactly what the holder has today: choosing it changes nothing

    @property
    def offers(self) -> tuple[Offer, Offer]:
        """The electricity offer and the gas offer, as issued."""
        return issued_offers(self.combination)


def issued_offers(combination: Combination) -> tuple[Offer, Offer]:
    """The parts of a combination the market has issued: its electricity offer and its gas offer."""
    electricity, gas = combination.parts
    assert isinstance(electricity, Offer) and isinstance(gas, Offer)
    return electricity, gas


def _tariff_of(quote: Quote):
    assert isinstance(quote.plan, ElectricityPlan | GasPlan)
    return quote.plan.tariff


def _cheapest(quotes: Sequence[Quote]) -> Quote | None:
    return min(quotes, key=lambda quote: quote.total_12m_eur, default=None)


def _is_fixed(quote: Quote) -> bool:
    """Indexed tariffs, the PVPC and the TUR are never in a pack and cannot be discounted."""
    match quote.plan:
        case ElectricityPlan(tariff=tariff):
            return not tariff.is_indexed
        case GasPlan(tariff=tariff):
            return not tariff.is_regulated
    return False


@dataclass(frozen=True)
class PackPricing:
    """Discounts a combination by delegating to the pricing of each supply. Works as the `pricing` of the shared
    retention rule on combinations."""

    electricity: ElectricityPricing
    gas: GasPricing

    def pack(self, policy: PackPolicy, electricity: Sequence[Quote], gas: Sequence[Quote]) -> Combination | None:
        """A company's pack from its valid quotes: its cheapest fixed electricity quote plus its cheapest fixed gas
        quote, each with the pack's discount on the €/kWh price. The permanence is the longest of the pack's and its
        tariffs', on both parts. None when it has no fixed quote for one of the supplies."""
        cheapest_electricity = _cheapest([quote for quote in electricity if _is_fixed(quote)])
        cheapest_gas = _cheapest([quote for quote in gas if _is_fixed(quote)])
        if cheapest_electricity is None or cheapest_gas is None:
            return None
        parts = (
            self.electricity.with_discount(cheapest_electricity, policy.electricity_discount_pct, "", OfferKind.PACK),
            self.gas.with_discount(cheapest_gas, policy.gas_discount_pct, "", OfferKind.PACK),
        )
        permanence = max(policy.permanence_months, *(part.permanence_months for part in parts))
        electricity_part, gas_part = (part.model_copy(update={"permanence_months": permanence}) for part in parts)
        return Combination(CombinationKind.PACK, electricity_part, gas_part, policy.name)

    def with_discount(self, combination: Combination, discount_pct: float, suffix: str) -> Combination:
        """The same combination with the €/kWh prices of both parts lowered by `discount_pct` percent more, on top of
        any pack discount, as a retention pack ("Pack Luz y Gas Fidelidad"). No new permanence."""
        assert combination.pack_name is not None
        return Combination(
            CombinationKind.RETENTION,
            self.electricity.with_discount(combination.electricity, discount_pct, suffix),
            self.gas.with_discount(combination.gas, discount_pct, suffix),
            named(combination.pack_name, suffix),
        )


def split(electricity: Sequence[Quote], gas: Sequence[Quote], pack_name: str | None = None) -> Combination | None:
    """The cheapest electricity quote plus the cheapest gas quote, whoever sells them. None when one is missing."""
    cheapest_electricity, cheapest_gas = _cheapest(electricity), _cheapest(gas)
    if cheapest_electricity is None or cheapest_gas is None:
        return None
    return Combination(CombinationKind.SPLIT, cheapest_electricity, cheapest_gas, pack_name)


def rank(combinations: Sequence[Combination]) -> list[Combination]:
    """By first-year total, the cheapest first; ties keep their order."""
    return sorted(combinations, key=lambda combination: combination.total_12m_eur)


def behind_best_eur(ranked: Sequence[Combination]) -> list[float]:
    """How far each ranked combination is from the first, in euros."""
    if not ranked:
        return []
    best = cents(ranked[0].total_12m_eur)
    return [float(cents(combination.total_12m_eur) - best) for combination in ranked]


def retention_counter(
    rule: RetentionRule,
    policy: PackPolicy,
    company_id: str,
    pricing: PackPricing,
    electricity: Sequence[Quote],
    gas: Sequence[Quote],
    combinations: Sequence[Combination],
) -> Combination | Declined | None:
    """The current company's answer on the whole combination, with the shared rule.

    `electricity` and `gas` are every valid quote, `combinations` every valid pack plus the best split. Its best own
    combination is its pack, or its own electricity plus its own gas when the pack is not valid; it is discounted
    against the best combination that is not entirely its own. None when it lacks a valid fixed quote for a supply.
    """
    own = [c for c in combinations if c.kind is CombinationKind.PACK and c.company_id == company_id]
    own_split = split(
        [q for q in electricity if _is_fixed(q) and _tariff_of(q).company_id == company_id],
        [q for q in gas if _is_fixed(q) and _tariff_of(q).company_id == company_id],
        policy.name,
    )
    if own_split is not None:
        own.append(own_split)
    rivals = [c for c in combinations if c.company_id != company_id]
    return rule.counter(own, rivals, pricing)


def contrast_text(combinations: Sequence[Combination]) -> str:
    """One sentence for the holder: the best pack (a retention pack counts) against the best split."""
    packs = [c for c in combinations if c.kind is not CombinationKind.SPLIT]
    splits = [c for c in combinations if c.kind is CombinationKind.SPLIT]
    if not packs or not splits:
        return NO_PACK_TEXT
    best_pack = min(packs, key=lambda c: c.total_12m_eur)
    best_split = min(splits, key=lambda c: c.total_12m_eur)
    margin = float(cents(best_pack.total_12m_eur) - cents(best_split.total_12m_eur))
    if margin > 0:
        return f"Por separado ahorras {spanish.euros(margin)} al año frente al mejor pack ({best_pack.title})."
    if margin < 0:
        return f"El {best_pack.title} ahorra {spanish.euros(-margin)} al año frente a la mejor opción por separado."
    return f"El {best_pack.title} cuesta lo mismo que la mejor opción por separado."
