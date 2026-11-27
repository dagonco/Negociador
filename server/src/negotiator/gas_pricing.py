"""Gas priced for the holder's home, taxes included: the simulated year and how a quote is built from it.

Every tariff of the catalogue is billed over one year from the same daily profile (the TUR day by day at its
quarter's price), so offers are compared like for like. Deterministic: a fixed last day, no clock.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from functools import lru_cache

from negotiator.electricity_pricing import LAST_DAY_OF_CONSUMPTION
from negotiator.gas_bill import household_gas_bill
from negotiator.gas_catalog import GasTariff
from negotiator.gas_consumption import GasDay, annual_kwh, heating_kwh, simulated_daily_profile
from negotiator.pricing import cents, flat_schedule, named
from negotiator.protocol import FIRST_YEAR_MONTHS, GasPlan, OfferKind, Quote


@dataclass(frozen=True)
class GasYear:
    """The year the home is priced on: daily gas consumption."""

    profile: tuple[GasDay, ...] = field(repr=False)
    annual_kwh: float
    heating_kwh: float

    @property
    def heating_share_percent(self) -> int:
        return round(self.heating_kwh / self.annual_kwh * 100)


@lru_cache(maxsize=2)
def gas_year(last_day: date = LAST_DAY_OF_CONSUMPTION) -> GasYear:
    profile = simulated_daily_profile(last_day)
    return GasYear(tuple(profile), annual_kwh(profile), heating_kwh(profile))


def annual_variable_cost_eur(tariff: GasTariff, year: GasYear) -> float:
    """The variable term for one year, before taxes."""
    if tariff.variable_eur_per_kwh is not None:
        return float(cents(Decimal(str(tariff.variable_eur_per_kwh)) * Decimal(str(year.annual_kwh))))
    daily = (Decimal(str(tariff.variable_eur_per_kwh_on(reading.day))) * Decimal(str(reading.kwh)) for reading in year.profile)
    return float(cents(sum(daily)))


@dataclass(frozen=True)
class GasPricing:
    """The yearly bill with taxes is the first-year total; the monthly price is that total over 12, an estimate. The
    retention discount lowers the variable price only."""

    year: GasYear = field(default_factory=gas_year)
    leaving_penalty_eur: float = 0.0

    def quote(self, plan: GasPlan, kind: OfferKind = OfferKind.CATALOG) -> Quote:
        tariff = plan.tariff
        bill = household_gas_bill(
            tariff.fixed_eur_per_month * FIRST_YEAR_MONTHS,
            annual_variable_cost_eur(tariff, self.year),
            self.year.annual_kwh,
            FIRST_YEAR_MONTHS,
        )
        return Quote(
            kind=kind,
            plan=plan,
            monthly_schedule=flat_schedule(bill.monthly_estimate_eur),
            monthly_is_estimate=True,
            permanence_months=tariff.permanence_months,
            total_12m_eur=bill.total_eur,
        )

    def with_discount(
        self, quote: Quote, discount_pct: float, suffix: str, kind: OfferKind = OfferKind.RETENTION
    ) -> Quote:
        assert isinstance(quote.plan, GasPlan)
        tariff = quote.plan.tariff.with_variable_discount(discount_pct, named(quote.plan.tariff.name, suffix))
        discounted = self.quote(quote.plan.model_copy(update={"tariff": tariff}), kind)
        return discounted.model_copy(update={"permanence_months": quote.permanence_months})
