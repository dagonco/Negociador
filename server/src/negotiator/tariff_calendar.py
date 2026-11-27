"""The 2.0TD calendar of the Spanish peninsula: which energy period an hour belongs to.

Pure function of the local date and time. Weekends and national holidays are all valley.
"""

from datetime import datetime
from enum import StrEnum


class Period(StrEnum):
    PEAK = "peak"
    FLAT = "flat"
    VALLEY = "valley"


# Fixed national holidays (month, day).
NATIONAL_HOLIDAYS = frozenset({(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)})

PEAK_HOURS = frozenset({10, 11, 12, 13, 18, 19, 20, 21})
VALLEY_HOURS = frozenset(range(0, 8))


def period_of(moment: datetime) -> Period:
    is_weekend = moment.weekday() >= 5
    if is_weekend or (moment.month, moment.day) in NATIONAL_HOLIDAYS or moment.hour in VALLEY_HOURS:
        return Period.VALLEY
    return Period.PEAK if moment.hour in PEAK_HOURS else Period.FLAT
