"""The one retention algorithm, shared by every service: keep your own customer with the smallest discount
that beats the best valid rival by a margin over the first year. Only "discount this" differs per service
(`pricing.py`) and for a whole combination of services (`packs.py`): the rule works on anything with a first-year
total that its pricing can discount."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from negotiator import spanish

MAX_DISCOUNT_PCT = 100


class Priced(Protocol):
    """What the rule compares: a quote, or a combination of quotes."""

    @property
    def total_12m_eur(self) -> float: ...


class Discounter[T: Priced](Protocol):
    def with_discount(self, item: T, discount_pct: float, suffix: str) -> T:
        """`item` with its prices lowered by `discount_pct` percent, its name followed by `suffix`."""
        ...


@dataclass(frozen=True)
class Declined:
    """The company cannot retain the holder within its limit. `reason` is a sentence for the holder."""

    reason: str


@dataclass(frozen=True)
class RetentionRule:
    max_discount_pct: float
    beat_best_rival_by_eur: float  # over the first year
    discount_step_pct: float = 0.5
    plan_suffix: str = "Fidelidad"

    def counter[T: Priced](self, own: Sequence[T], rivals: Sequence[T], pricing: Discounter[T]) -> T | Declined | None:
        """Having seen the valid offers, a better one to keep the holder.

        None when there is nothing to answer (it has no offer, nobody competes, or it already has the best one).
        Declined, with the discount it would need, when its limit does not reach.
        """
        if not own or not rivals:
            return None
        best_own = min(own, key=lambda item: item.total_12m_eur)
        best_rival = min(rivals, key=lambda item: item.total_12m_eur)
        if best_own.total_12m_eur <= best_rival.total_12m_eur:
            return None
        target = best_rival.total_12m_eur - self.beat_best_rival_by_eur
        steps = int(MAX_DISCOUNT_PCT / self.discount_step_pct)
        for step in range(1, steps + 1):
            discount_pct = step * self.discount_step_pct
            counter = pricing.with_discount(best_own, discount_pct, self.plan_suffix)
            if counter.total_12m_eur <= target:
                if discount_pct <= self.max_discount_pct:
                    return counter
                needed = spanish.number(discount_pct)
                return Declined(
                    f"Para mejorar la mejor oferta necesitaría un {needed} % "
                    f"y su límite es un {spanish.number(self.max_discount_pct)} %"
                )
        return Declined("No puede mejorar la mejor oferta")
