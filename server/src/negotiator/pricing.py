"""How a plan is priced and discounted, per service (telecom here, electricity in `electricity_pricing.py`).
Deterministic on purpose: the model never does the maths.

Money is rounded half up to cents.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from negotiator.protocol import OfferKind, Quote, SchedulePeriod, TelecomPlan

LEAVING_PENALTY_EUR = 60.0  # for leaving a telecom permanence


def cents(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class Pricing(Protocol):
    leaving_penalty_eur: float

    def with_discount(
        self, quote: Quote, discount_pct: float, suffix: str, kind: OfferKind = OfferKind.RETENTION
    ) -> Quote:
        """The same quote with its price lowered by `discount_pct` percent, as an offer of `kind` whose plan name
        is the current one followed by `suffix` ("Fidelidad"; an empty suffix keeps the name)."""
        ...


def named(name: str, suffix: str) -> str:
    """"Tarifa Tres Tramos" + "Fidelidad" -> "Tarifa Tres Tramos Fidelidad"; no suffix, the same name."""
    return f"{name} {suffix}".strip()


def flat_schedule(monthly_eur: float | Decimal) -> list[SchedulePeriod]:
    return [SchedulePeriod(from_month=1, to_month=None, monthly_eur=float(cents(monthly_eur)))]


def promo_schedule(promo_eur: Decimal, promo_months: int, regular_eur: Decimal) -> list[SchedulePeriod]:
    return [
        SchedulePeriod(from_month=1, to_month=promo_months, monthly_eur=float(cents(promo_eur))),
        SchedulePeriod(from_month=promo_months + 1, to_month=None, monthly_eur=float(cents(regular_eur))),
    ]


@dataclass(frozen=True)
class TelecomPricing:
    """A telecom quote is its monthly schedule plus one-off costs. The discount applies to every monthly price."""

    leaving_penalty_eur: float = LEAVING_PENALTY_EUR

    def quote(
        self,
        plan: TelecomPlan,
        kind: OfferKind,
        schedule: list[SchedulePeriod],
        permanence_months: int = 0,
        one_off_eur: float = 0.0,
        one_off_note: str | None = None,
    ) -> Quote:
        months_cost = sum(cents(p.monthly_eur) * p.months_in_first_year() for p in schedule)
        return Quote(
            kind=kind,
            plan=plan,
            monthly_schedule=schedule,
            permanence_months=permanence_months,
            one_off_eur=one_off_eur,
            one_off_note=one_off_note,
            total_12m_eur=float(months_cost + cents(one_off_eur)),
        )

    def with_discount(
        self, quote: Quote, discount_pct: float, suffix: str, kind: OfferKind = OfferKind.RETENTION
    ) -> Quote:
        assert isinstance(quote.plan, TelecomPlan)
        factor = 1 - Decimal(str(discount_pct)) / 100
        schedule = [
            period.model_copy(update={"monthly_eur": float(cents(Decimal(str(period.monthly_eur)) * factor))})
            for period in quote.monthly_schedule
        ]
        plan = quote.plan.model_copy(update={"name": named(quote.plan.name, suffix)})
        return self.quote(plan, kind, schedule, quote.permanence_months, quote.one_off_eur, quote.one_off_note)
