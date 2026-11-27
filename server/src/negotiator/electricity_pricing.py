"""Electricity priced for the holder's home, taxes included: the simulated year and how a quote is built from it.

Every tariff of the catalogue is billed over one year from the same hourly profile (fixed tariffs by period, indexed
tariffs and the PVPC hour by hour), so offers are compared like for like. Deterministic: a fixed last day, no clock.

The holder can ask the market to look only at the last N months of consumption (`consumption_months`, 1 to 12). Then
the home is priced on that window of the hourly profile (`DemoYear.months`) and the projection to a first year is:
the energy term (kWh by period, or the hour by hour sum of an indexed tariff or the PVPC) is scaled by 12 / N; the
power term and the fixed lines of the bill (meter rental) are annual already and stay as they are. The contracted
power advice uses the maximeter of the same N months. N = 12 is the whole profile, scaled by 1.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from functools import lru_cache

from negotiator.consumption_profile import (
    MONTHS_PER_YEAR,
    SECOND_CAR_MONTHS,
    HourlyReading,
    last_months,
    projection_factor,
    simulated_hourly_profile,
)
from negotiator.electricity_bill import household_bill
from negotiator.electricity_catalog import PriceKind, Tariff
from negotiator.power_advice import (
    MonthlyMaximum,
    power_term_eur,
    recommended_power_kw,
    simulated_maximeter,
    yearly_max_kw,
)
from negotiator.pricing import flat_schedule, named
from negotiator.protocol import FIRST_YEAR_MONTHS, Consumption, ElectricityPlan, OfferKind, PeriodValues, Quote
from negotiator.tariff_calendar import Period, period_of
from negotiator.wholesale_prices import HourlyPrice, indexed_energy_cost_eur, pvpc_energy_cost_eur, simulated_wholesale_prices

LAST_DAY_OF_CONSUMPTION = date(2026, 11, 25)


def aggregate_by_period(profile: Sequence[HourlyReading], projection: float = 1.0) -> Consumption:
    """Total kWh of the profile in each 2.0TD energy period, multiplied by `projection` (12 / N for a window of N
    months, to make it a year)."""
    totals: dict[Period, float] = defaultdict(float)
    for reading in profile:
        totals[period_of(reading.start)] += reading.kwh
    return Consumption(
        annual_kwh=PeriodValues(
            peak=round(totals[Period.PEAK] * projection, 1),
            flat=round(totals[Period.FLAT] * projection, 1),
            valley=round(totals[Period.VALLEY] * projection, 1),
        )
    )


@dataclass(frozen=True)
class DemoYear:
    """The consumption the home is priced on: the last `months` months of the simulated year (12: all of it), with
    the hourly wholesale prices of the same hours and the maximeter of those months. `consumption` is projected to a
    year (scaled by 12 / months); `projection` is that factor."""

    last_day: date
    months: int
    profile: tuple[HourlyReading, ...] = field(repr=False)
    prices: tuple[HourlyPrice, ...] = field(repr=False)
    consumption: Consumption
    maximeter: tuple[MonthlyMaximum, ...] = field(repr=False)

    @property
    def projection(self) -> float:
        return projection_factor(self.months)


def demo_year(last_day: date = LAST_DAY_OF_CONSUMPTION, months: int = MONTHS_PER_YEAR) -> DemoYear:
    """The year the home is priced on, or its last `months` months (cached: it is the same object every time)."""
    return _demo_year(last_day, months)


@lru_cache(maxsize=16)
def _demo_year(last_day: date, months: int) -> DemoYear:
    if months == MONTHS_PER_YEAR:
        profile, prices = simulated_hourly_profile(last_day), simulated_wholesale_prices(last_day)
    else:
        whole = _demo_year(last_day, MONTHS_PER_YEAR)
        profile, prices = last_months(whole.profile, months), last_months(whole.prices, months)
    return DemoYear(
        last_day=last_day,
        months=months,
        profile=tuple(profile),
        prices=tuple(prices),
        consumption=aggregate_by_period(profile, projection_factor(months)),
        maximeter=tuple(simulated_maximeter(profile)),
    )


def annual_energy_cost_eur(tariff: Tariff, year: DemoYear) -> float:
    """The energy term for one year, before taxes: the window of the home projected to a year."""
    match tariff.kind:
        case PriceKind.FIXED:
            assert tariff.energy_eur_per_kwh is not None
            return round(tariff.energy_eur_per_kwh.dot(year.consumption.annual_kwh), 2)
        case PriceKind.INDEXED:
            cost = indexed_energy_cost_eur(year.profile, year.prices, tariff.indexed_margin_eur_per_kwh)
        case PriceKind.PVPC:
            cost = pvpc_energy_cost_eur(year.profile, year.prices)
    return round(cost * year.projection, 2)


@dataclass(frozen=True)
class RecentChange:
    """The home's consumption changed `since_months` months ago: it is now `times_more_per_day` times what it was."""

    since_months: int
    times_more_per_day: float


def recent_change(year: DemoYear) -> RecentChange:
    """How much more the home consumes a day in the last SECOND_CAR_MONTHS months than before them."""
    recent = last_months(year.profile, SECOND_CAR_MONTHS)
    before = year.profile[: len(year.profile) - len(recent)]

    def per_day(readings: Sequence[HourlyReading]) -> float:
        return sum(reading.kwh for reading in readings) / (len(readings) / 24)

    return RecentChange(SECOND_CAR_MONTHS, round(per_day(recent) / per_day(before), 1))


@dataclass(frozen=True)
class ElectricityPricing:
    """The yearly bill with taxes is the first-year total; the monthly price is that total over 12, an estimate. The
    retention discount lowers the energy prices only."""

    year: DemoYear = field(default_factory=demo_year)
    leaving_penalty_eur: float = 0.0

    @property
    def recent_change(self) -> RecentChange:
        return recent_change(demo_year(self.year.last_day))

    def over_last(self, months: int) -> "ElectricityPricing":
        """The same pricing over the last `months` months of consumption, projected to a year."""
        return replace(self, year=demo_year(self.year.last_day, months))

    @property
    def consumption(self) -> Consumption:
        return self.year.consumption

    @property
    def recommended_power_kw(self) -> float:
        """The smallest standard power that covers the highest power the maximeter recorded in the window, plus a
        margin."""
        return recommended_power_kw(yearly_max_kw(self.year.maximeter))

    def quote(self, plan: ElectricityPlan, kind: OfferKind = OfferKind.CATALOG) -> Quote:
        tariff = plan.tariff
        bill = household_bill(
            annual_energy_cost_eur(tariff, self.year),
            power_term_eur(plan.power_kw, tariff.power_eur_per_kw_day),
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
        assert isinstance(quote.plan, ElectricityPlan)
        tariff = quote.plan.tariff.with_energy_discount(discount_pct, named(quote.plan.tariff.name, suffix))
        discounted = self.quote(quote.plan.model_copy(update={"tariff": tariff}), kind)
        return discounted.model_copy(update={"permanence_months": quote.permanence_months})
