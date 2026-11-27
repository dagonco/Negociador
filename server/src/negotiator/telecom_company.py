"""A telecom company prices a bundle by parts (fiber + lines + TV) from its catalogue and issues up to two
offers: its public price, and, if it has one, its acquisition offer for customers who port."""

from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from negotiator import spanish
from negotiator.company import BaseCompany
from negotiator.pricing import cents, flat_schedule, promo_schedule
from negotiator.protocol import OfferKind, Quote, ServiceKind, TelecomPlan
from negotiator.requests import TelecomRequest
from negotiator.wishes import TelecomWishes

NO_TV_AT_ALL = "No ofrece televisión"
MISSING_TV = {
    "series": "No tiene series y cine",
    "football": "No tiene fútbol",
    "full": "No tiene el paquete completo con fútbol",
}
NO_FIBER_SPEED = "No llega a esa velocidad de fibra"


@dataclass(frozen=True)
class AcquisitionPromo:
    """A discount for `months` months, then the public price, in exchange for a permanence."""

    discount_pct: int
    months: int
    permanence_months: int


@dataclass(frozen=True)
class TelecomCompany(BaseCompany):
    """Prices are euros per month with VAT. A part that is missing from a table is not offered."""

    brand: str
    fiber_eur: dict[int, float]  # by speed in Mb
    line_eur: dict[str, float]  # by data: "20gb" or "unlimited"
    tv_eur: dict[str, float]  # by package: "series", "football" or "full"
    promo: AcquisitionPromo | None = None
    setup_fee_eur: float = 0.0  # for the public price, which has no permanence
    services: ClassVar[tuple[ServiceKind, ...]] = (ServiceKind.TELECOM,)

    def quotes(self, request: TelecomRequest) -> list[Quote]:
        monthly = self._monthly_price(request.wishes)
        if isinstance(monthly, str):
            return []
        plan = self._plan(request.wishes)
        pricing = request.pricing
        if request.customer_of == self.id:
            # Its own customer gets the public price: nothing to set up, nothing to leave.
            return [pricing.quote(plan, OfferKind.CATALOG, flat_schedule(monthly))]
        penalty = request.leaving_penalty_eur
        public_one_off = self.setup_fee_eur + penalty
        quotes = [
            pricing.quote(
                plan, OfferKind.CATALOG, flat_schedule(monthly),
                one_off_eur=public_one_off, one_off_note=self._one_off_note(self.setup_fee_eur, penalty),
            )
        ]
        if self.promo is not None:
            promo_price = monthly * (1 - Decimal(self.promo.discount_pct) / 100)
            quotes.append(
                pricing.quote(
                    plan, OfferKind.ACQUISITION, promo_schedule(promo_price, self.promo.months, monthly),
                    permanence_months=self.promo.permanence_months,
                    one_off_eur=penalty, one_off_note=self._one_off_note(0, penalty),
                )
            )
        return quotes

    def why_no_offer(self, request: TelecomRequest) -> str:
        reason = self._monthly_price(request.wishes)
        return reason if isinstance(reason, str) else super().why_no_offer(request)

    def _monthly_price(self, wishes: TelecomWishes) -> Decimal | str:
        """The public monthly price of the bundle, or why this company cannot offer it."""
        total = Decimal(0)
        if wishes.fiber_mbps:
            speeds = sorted(speed for speed in self.fiber_eur if speed >= wishes.fiber_mbps)
            if not speeds:
                return NO_FIBER_SPEED
            total += cents(self.fiber_eur[speeds[0]])
        total += cents(self.line_eur[wishes.mobile_data]) * wishes.mobile_lines
        if wishes.tv != "none":
            if not self.tv_eur:
                return NO_TV_AT_ALL
            if wishes.tv not in self.tv_eur:
                return MISSING_TV[wishes.tv]
            total += cents(self.tv_eur[wishes.tv])
        return total

    def _plan(self, wishes: TelecomWishes) -> TelecomPlan:
        if wishes.mobile_lines:
            lines = f"{wishes.mobile_lines} línea" if wishes.mobile_lines == 1 else f"{wishes.mobile_lines} líneas"
            name = f"{self.brand} {lines}"
        else:
            name = f"{self.brand} {'Fibra' if wishes.fiber_mbps else 'TV'}"
        return TelecomPlan(
            name=name,
            fiber_mbps=wishes.fiber_mbps,
            mobile_lines=wishes.mobile_lines,
            mobile_data=wishes.mobile_data,
            tv=wishes.tv,
        )

    @staticmethod
    def _one_off_note(setup_fee_eur: float, penalty_eur: float) -> str | None:
        parts = []
        if setup_fee_eur:
            parts.append(f"{spanish.euros(setup_fee_eur)} de alta")
        if penalty_eur:
            parts.append(f"{spanish.euros(penalty_eur)} por dejar tu permanencia actual")
        return " y ".join(parts) or None
