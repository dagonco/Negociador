"""A simulated daily natural gas consumption for a flat with a gas boiler: heating, hot water and cooking.

Deterministic: a fixed last day and fixed formulas, never the clock or a random number. It covers the same days as
the electricity profile (`consumption_profile.DAYS_IN_PROFILE` ending on the same last day).
"""

import math
from datetime import date, timedelta
from typing import NamedTuple

from negotiator.consumption_profile import COLDEST_DAY_OF_YEAR, DAYS_IN_PROFILE

# Hot water and cooking: a base load that grows in winter (colder mains water).
BASE_KWH_IN_SUMMER = 6.5
BASE_KWH_WINTER_EXTRA = 3.5

# Mean outdoor temperature: 6 C in January, 25 C in July, with a cold or mild spell every few days.
MEAN_TEMPERATURE_C = 15.5
SEASONAL_SWING_C = 9.5
SPELL_AMPLITUDE_C = 1.5
SPELL_PERIOD_DAYS = 9

# Heating burns kWh for every degree below the heating threshold, a little more at weekends (people are at home).
HEATING_THRESHOLD_C = 15.5
HEATING_KWH_PER_DEGREE = 4.4
WEEKEND_HEATING_FACTOR = 1.1


class GasDay(NamedTuple):
    day: date
    base_kwh: float  # hot water and cooking
    heating_kwh: float

    @property
    def kwh(self) -> float:
        return self.base_kwh + self.heating_kwh


def _seasonal_cosine(day: date) -> float:
    """1 in mid January, -1 in mid July."""
    return math.cos(2 * math.pi * (day.timetuple().tm_yday - COLDEST_DAY_OF_YEAR) / 365)


def simulated_daily_profile(last_day: date) -> list[GasDay]:
    """One reading per day for the DAYS_IN_PROFILE days ending on `last_day` (included)."""
    readings = []
    for offset in range(DAYS_IN_PROFILE - 1, -1, -1):
        day = last_day - timedelta(days=offset)
        seasonal = _seasonal_cosine(day)
        winter = (1 + seasonal) / 2
        spell = SPELL_AMPLITUDE_C * math.sin(2 * math.pi * day.toordinal() / SPELL_PERIOD_DAYS)
        temperature = MEAN_TEMPERATURE_C - SEASONAL_SWING_C * seasonal + spell
        weekend = WEEKEND_HEATING_FACTOR if day.weekday() >= 5 else 1.0
        heating = HEATING_KWH_PER_DEGREE * max(0.0, HEATING_THRESHOLD_C - temperature) * weekend
        readings.append(GasDay(day, BASE_KWH_IN_SUMMER + BASE_KWH_WINTER_EXTRA * winter, heating))
    return readings


def annual_kwh(profile: list[GasDay]) -> float:
    return round(sum(reading.kwh for reading in profile), 1)


def heating_kwh(profile: list[GasDay]) -> float:
    return round(sum(reading.heating_kwh for reading in profile), 1)
