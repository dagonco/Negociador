"""A simulated hourly day-ahead (wholesale) electricity price, and the indexed and PVPC prices built on it.

Deterministic on purpose: a fixed shape and a fixed last day, never the clock or a random number.
All prices are in euros per kWh, before taxes.

The curve is cheap at night and at solar noon (deeper in spring and summer), expensive in the evening peak
and higher in winter. Weekends are cheaper because industry stops.
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import NamedTuple

from negotiator.consumption_profile import HourlyReading
from negotiator.tariff_calendar import Period, period_of

DAYS_IN_CURVE = 365

# Seasonal level: the annual mean and the winter excess. Highest in mid January, lowest in mid July.
ANNUAL_MEAN_EUR_PER_KWH = 0.090
SEASONAL_AMPLITUDE_EUR_PER_KWH = 0.028
COLDEST_DAY_OF_YEAR = 15

# Price of each hour of the day relative to the daily level, before the solar dip.
HOUR_SHAPE = (
    0.74, 0.70, 0.68, 0.68, 0.70, 0.76, 0.90, 1.12,
    1.18, 1.05, 0.95, 0.90, 0.88, 0.88, 0.90, 0.95,
    1.02, 1.15, 1.35, 1.55, 1.62, 1.50, 1.22, 0.92,
)  # fmt: skip

# Solar generation empties the midday hours, much more in the sunny half of the year.
SOLAR_HOURS = {10: 0.35, 11: 0.7, 12: 1.0, 13: 1.0, 14: 1.0, 15: 0.8, 16: 0.45}
SOLAR_DIP_IN_SUMMER = 0.55
SOLAR_DIP_IN_WINTER = 0.10

WEEKEND_FACTOR = 0.90

# Wind and weather: a deterministic ripple of up to +-12 % from one day to the next.
WEATHER_AMPLITUDE = 0.12


class HourlyPrice(NamedTuple):
    start: datetime
    eur_per_kwh: float


def _winterness(day: date) -> float:
    """1 in mid January, -1 in mid July."""
    return math.cos(2 * math.pi * (day.timetuple().tm_yday - COLDEST_DAY_OF_YEAR) / 365)


def wholesale_price_eur_per_kwh(moment: datetime) -> float:
    """The simulated day-ahead price of the hour that starts at `moment`."""
    day = moment.date()
    winter = _winterness(day)
    level = ANNUAL_MEAN_EUR_PER_KWH + SEASONAL_AMPLITUDE_EUR_PER_KWH * winter
    shape = HOUR_SHAPE[moment.hour]
    solar_share = SOLAR_HOURS.get(moment.hour, 0.0)
    solar_dip = SOLAR_DIP_IN_WINTER + (SOLAR_DIP_IN_SUMMER - SOLAR_DIP_IN_WINTER) * (1 - winter) / 2
    shape *= 1 - solar_dip * solar_share
    weekend = WEEKEND_FACTOR if day.weekday() >= 5 else 1.0
    weather = 1 + WEATHER_AMPLITUDE * math.sin(day.toordinal() * 1.7) * math.cos(day.toordinal() * 0.37)
    return round(level * shape * weekend * weather, 5)


def simulated_wholesale_prices(last_day: date) -> list[HourlyPrice]:
    """One price per hour for the DAYS_IN_CURVE days ending on `last_day` (included), aligned with the
    hourly consumption profile."""
    starts = (
        datetime.combine(last_day - timedelta(days=offset), time(hour))
        for offset in range(DAYS_IN_CURVE - 1, -1, -1)
        for hour in range(24)
    )
    return [HourlyPrice(start, wholesale_price_eur_per_kwh(start)) for start in starts]


def mean_price_eur_per_kwh(prices: Sequence[HourlyPrice]) -> float:
    return sum(price.eur_per_kwh for price in prices) / len(prices)


@dataclass(frozen=True)
class MeanByPeriod:
    peak: float
    flat: float
    valley: float


def mean_price_by_period(prices: Sequence[HourlyPrice]) -> MeanByPeriod:
    """Mean wholesale price in each 2.0TD period (a quick way to see why night consumption is cheap)."""
    sums: dict[Period, float] = defaultdict(float)
    counts: dict[Period, int] = defaultdict(int)
    for price in prices:
        period = period_of(price.start)
        sums[period] += price.eur_per_kwh
        counts[period] += 1
    return MeanByPeriod(
        peak=sums[Period.PEAK] / counts[Period.PEAK],
        flat=sums[Period.FLAT] / counts[Period.FLAT],
        valley=sums[Period.VALLEY] / counts[Period.VALLEY],
    )


# Regulated tolls and charges (peajes y cargos) of the 2.0TD energy term, per period.
TOLLS_AND_CHARGES_EUR_PER_KWH = {Period.PEAK: 0.0315, Period.FLAT: 0.0105, Period.VALLEY: 0.0016}

# System adjustment services, capacity payments and other costs that ride on every kWh bought on the market.
SYSTEM_ADJUSTMENTS_EUR_PER_KWH = 0.030

# PVPC (precio voluntario para el pequeño consumidor): the regulated reference. It mixes the day-ahead price with
# a forward-market component, so it is less volatile than a fully indexed tariff. In 2026 the day-ahead weight is
# 55 %. The forward component is a fixed yearly figure in this simulation.
PVPC_DAY_AHEAD_WEIGHT = 0.55
PVPC_FORWARD_COMPONENT_EUR_PER_KWH = 0.095


def indexed_price_eur_per_kwh(wholesale_eur_per_kwh: float, period: Period, margin_eur_per_kwh: float) -> float:
    """What an indexed tariff charges for one kWh: wholesale price, the company's margin, system adjustments and
    the regulated tolls and charges of the period."""
    return (
        wholesale_eur_per_kwh
        + margin_eur_per_kwh
        + SYSTEM_ADJUSTMENTS_EUR_PER_KWH
        + TOLLS_AND_CHARGES_EUR_PER_KWH[period]
    )


def pvpc_price_eur_per_kwh(wholesale_eur_per_kwh: float, period: Period) -> float:
    """The regulated PVPC energy price for one kWh (the reference marketer takes its margin on the power term)."""
    energy = (
        PVPC_DAY_AHEAD_WEIGHT * wholesale_eur_per_kwh
        + (1 - PVPC_DAY_AHEAD_WEIGHT) * PVPC_FORWARD_COMPONENT_EUR_PER_KWH
    )
    return energy + SYSTEM_ADJUSTMENTS_EUR_PER_KWH + TOLLS_AND_CHARGES_EUR_PER_KWH[period]


def _check_aligned(profile: Sequence[HourlyReading], prices: Sequence[HourlyPrice]) -> None:
    if len(profile) != len(prices) or any(r.start != p.start for r, p in zip(profile, prices, strict=True)):
        raise ValueError("The consumption profile and the price curve must cover the same hours")


def indexed_energy_cost_eur(
    profile: Sequence[HourlyReading], prices: Sequence[HourlyPrice], margin_eur_per_kwh: float
) -> float:
    """Energy term of an indexed tariff over the profile, hour by hour."""
    _check_aligned(profile, prices)
    return sum(
        reading.kwh * indexed_price_eur_per_kwh(price.eur_per_kwh, period_of(reading.start), margin_eur_per_kwh)
        for reading, price in zip(profile, prices, strict=True)
    )


def pvpc_energy_cost_eur(profile: Sequence[HourlyReading], prices: Sequence[HourlyPrice]) -> float:
    """Energy term of the PVPC over the profile, hour by hour."""
    _check_aligned(profile, prices)
    return sum(
        reading.kwh * pvpc_price_eur_per_kwh(price.eur_per_kwh, period_of(reading.start))
        for reading, price in zip(profile, prices, strict=True)
    )
