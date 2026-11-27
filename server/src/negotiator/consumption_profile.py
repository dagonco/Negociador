"""A simulated hourly consumption for a household that charges electric cars at night, and its time windows.

The year is a household with a base load that follows the day, the week and the season, and an electric car
(a plug-in hybrid) that charges every night from 01:00 to 04:00. The last SECOND_CAR_MONTHS months are different:
since then a second, bigger electric car charges every night from 00:00 to 07:00 (1 kW more) and the holder works
from home on weekday mornings (0.8 kW more from 10:00 to 14:00, peak hours). The household nearly doubles its daily
consumption in that stretch (about 1.9 times) and three quarters of the extra kWh are at night, in the valley
period. So the last 3 months do not look
like the year: a tariff that rewards night consumption pays off on them, and not on the whole year.

A consumption window is the last N calendar months of the profile (`window_start`, `last_months`), ending on its last
day. A window is projected to a year by scaling its energy by 12 / N (`projection_factor`).

Deterministic: a fixed last day and fixed patterns, never the clock or a random number.
"""

import calendar
import math
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import NamedTuple, Protocol

DAYS_IN_PROFILE = 365
MONTHS_PER_YEAR = 12

# Household base load in kW for each hour of the day.
WEEKDAY_KW = (
    0.11, 0.11, 0.11, 0.11, 0.11, 0.11, 0.18, 0.36,
    0.41, 0.36, 0.41, 0.41, 0.50, 0.59, 0.54, 0.45,
    0.41, 0.54, 0.77, 0.90, 0.95, 0.85, 0.50, 0.27,
)  # fmt: skip
WEEKEND_KW = (
    0.11, 0.11, 0.11, 0.11, 0.11, 0.11, 0.11, 0.14,
    0.23, 0.32, 0.41, 0.45, 0.50, 0.45, 0.36, 0.32,
    0.32, 0.36, 0.50, 0.59, 0.63, 0.54, 0.36, 0.18,
)  # fmt: skip

# More lighting and heating in winter: +-15 % around the year, highest in mid January.
SEASONAL_AMPLITUDE = 0.15
COLDEST_DAY_OF_YEAR = 15

# The car charges every night from 01:00 to 04:00.
CAR_CHARGING_HOURS = frozenset({1, 2, 3})
CAR_CHARGING_KW = 0.45

# The last SECOND_CAR_MONTHS months (the calendar window of `last_months(profile, 3)`): a second car charging every
# night from 00:00 to 07:00, and the holder working from home on weekday mornings.
SECOND_CAR_MONTHS = 3
SECOND_CAR_HOURS = frozenset(range(0, 7))
SECOND_CAR_KW = 1.0
HOME_OFFICE_HOURS = frozenset({10, 11, 12, 13})
HOME_OFFICE_KW = 0.8


class HourlyReading(NamedTuple):
    start: datetime
    kwh: float


class Timed(Protocol):
    """Anything hourly: a consumption reading or a wholesale price."""

    @property
    def start(self) -> datetime: ...


def window_start(last_day: date, months: int) -> date:
    """The first day of the last `months` calendar months ending on `last_day` (included): 3 months ending on
    2026-11-25 start on 2026-08-26, and 12 months start on 2025-11-26, the first day of the profile; 3 months ending
    on 2026-05-31 start on 2026-03-01. It is the day after `last_day`, `months` months earlier."""
    after = last_day + timedelta(days=1)
    year, month_index = divmod(after.year * MONTHS_PER_YEAR + after.month - 1 - months, MONTHS_PER_YEAR)
    month = month_index + 1
    return date(year, month, min(after.day, calendar.monthrange(year, month)[1]))


def last_months[T: Timed](readings: Sequence[T], months: int) -> list[T]:
    """The readings of the last `months` months of an hourly series (consumption or prices), ending on its last day.
    A window of 12 months is the whole profile."""
    if not readings:
        return []
    start = window_start(readings[-1].start.date(), months)
    first = next((i for i, reading in enumerate(readings) if reading.start.date() >= start), len(readings))
    return list(readings[first:])


def projection_factor(months: int) -> float:
    """What the energy of a window of `months` months is scaled by to make it a year: 12 / months. Power and fixed
    terms are annual already and are never scaled."""
    return MONTHS_PER_YEAR / months


def simulated_hourly_profile(last_day: date) -> list[HourlyReading]:
    """One reading per hour for the DAYS_IN_PROFILE days ending on `last_day` (included)."""
    second_car_from = window_start(last_day, SECOND_CAR_MONTHS)
    readings = []
    for offset in range(DAYS_IN_PROFILE - 1, -1, -1):
        day = last_day - timedelta(days=offset)
        pattern = WEEKEND_KW if day.weekday() >= 5 else WEEKDAY_KW
        season = 1 + SEASONAL_AMPLITUDE * math.cos(2 * math.pi * (day.timetuple().tm_yday - COLDEST_DAY_OF_YEAR) / 365)
        for hour in range(24):
            car = CAR_CHARGING_KW if hour in CAR_CHARGING_HOURS else 0.0
            if day >= second_car_from:
                car += SECOND_CAR_KW if hour in SECOND_CAR_HOURS else 0.0
                car += HOME_OFFICE_KW if hour in HOME_OFFICE_HOURS and day.weekday() < 5 else 0.0
            readings.append(HourlyReading(datetime.combine(day, time(hour)), pattern[hour] * season + car))
    return readings
