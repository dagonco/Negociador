"""Contracted power advice: a simulated maximeter and the smallest standard power that covers it.

The maximeter records the highest power the home drew in each month. The power term of the bill is paid per
contracted kW every day, so a power far above the real maximum is money wasted. Deterministic: derived from the
hourly consumption profile with fixed patterns, never the clock or a random number.
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from negotiator.consumption_profile import HourlyReading
from negotiator.electricity_bill import with_taxes

DAYS_PER_YEAR = 365

# The standard contractable powers of a 2.0TD supply (multiples of the 5 A / 230 V step), in kW.
STANDARD_POWERS_KW = (1.15, 2.3, 3.45, 4.6, 5.75, 6.9, 8.05, 9.2, 10.35, 11.5, 12.65, 13.8)

# The recommended power leaves this margin above the highest power ever drawn, so the breaker does not trip.
SAFETY_MARGIN = 0.05

# The maximeter sees spikes the hourly average hides: the oven, the induction hob and the heating switching on
# together. Extra kW added to the hourly average, by hour of the day, in the coldest part of the year.
SPIKE_KW = {8: 0.7, 13: 1.0, 14: 0.9, 19: 1.4, 20: 2.0, 21: 1.6, 22: 0.9}
# The spikes are smaller in summer: no heating. Their size goes from this share (July) to 1 (January).
SUMMER_SPIKE_SHARE = 0.75
COLDEST_DAY_OF_YEAR = 15
# A deterministic day-to-day ripple of +-5 %.
RIPPLE = 0.05


@dataclass(frozen=True)
class PowerRates:
    """Price of the power term, in euros per contracted kW and day, for the peak and valley power periods."""

    peak: float
    valley: float

    def per_kw_year(self) -> float:
        return (self.peak + self.valley) * DAYS_PER_YEAR


@dataclass(frozen=True)
class MonthlyMaximum:
    month: int  # 1 to 12
    max_kw: float


@dataclass(frozen=True)
class PowerAdvice:
    yearly_max_kw: float
    current_kw: float
    recommended_kw: float
    safety_margin: float
    current_power_term_eur: float  # per year, before taxes
    recommended_power_term_eur: float  # per year, before taxes
    yearly_saving_eur: float  # before taxes
    yearly_saving_with_taxes_eur: float  # with the electricity tax and VAT


def _spike_kw(reading: HourlyReading) -> float:
    day = reading.start.timetuple().tm_yday
    winter = (1 + math.cos(2 * math.pi * (day - COLDEST_DAY_OF_YEAR) / 365)) / 2  # 1 in January, 0 in July
    season = SUMMER_SPIKE_SHARE + (1 - SUMMER_SPIKE_SHARE) * winter
    ripple = 1 + RIPPLE * math.sin(reading.start.toordinal() * 2.3)
    return SPIKE_KW.get(reading.start.hour, 0.0) * season * ripple


def simulated_maximeter(profile: Sequence[HourlyReading]) -> list[MonthlyMaximum]:
    """The highest power drawn in each month of the year (January to December), in kW."""
    highest: dict[int, float] = defaultdict(float)
    for reading in profile:
        highest[reading.start.month] = max(highest[reading.start.month], reading.kwh + _spike_kw(reading))
    return [MonthlyMaximum(month, round(highest[month], 2)) for month in sorted(highest)]


def yearly_max_kw(maximeter: Sequence[MonthlyMaximum]) -> float:
    return max(month.max_kw for month in maximeter)


def recommended_power_kw(max_kw: float, safety_margin: float = SAFETY_MARGIN) -> float:
    """The smallest standard power that covers `max_kw` plus the safety margin."""
    needed = max_kw * (1 + safety_margin)
    for power in STANDARD_POWERS_KW:
        if power >= needed:
            return power
    raise ValueError(f"No standard power covers {needed:.2f} kW")


def power_term_eur(power_kw: float, rates: PowerRates, days: int = DAYS_PER_YEAR) -> float:
    """The power term of the bill (before taxes): contracted kW times the daily price of both periods."""
    return round(power_kw * (rates.peak + rates.valley) * days, 2)


def advise_power(
    maximeter: Sequence[MonthlyMaximum],
    current_kw: float,
    rates: PowerRates,
    safety_margin: float = SAFETY_MARGIN,
) -> PowerAdvice:
    """The recommended power for this maximeter and what it saves a year at the given power prices.

    The saving is negative when the home draws more than it contracted and the advice is to raise the power.
    """
    max_kw = yearly_max_kw(maximeter)
    recommended = recommended_power_kw(max_kw, safety_margin)
    current_term = power_term_eur(current_kw, rates)
    recommended_term = power_term_eur(recommended, rates)
    saving = round(current_term - recommended_term, 2)
    return PowerAdvice(
        yearly_max_kw=max_kw,
        current_kw=current_kw,
        recommended_kw=recommended,
        safety_margin=safety_margin,
        current_power_term_eur=current_term,
        recommended_power_term_eur=recommended_term,
        yearly_saving_eur=saving,
        yearly_saving_with_taxes_eur=with_taxes(saving),
    )
