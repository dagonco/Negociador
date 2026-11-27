from datetime import datetime

import pytest

from negotiator.tariff_calendar import Period, period_of


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (datetime(2026, 11, 25, 10, 0), Period.PEAK),  # Wednesday
        (datetime(2026, 11, 25, 9, 59), Period.FLAT),
        (datetime(2026, 11, 25, 13, 59), Period.PEAK),
        (datetime(2026, 11, 25, 14, 0), Period.FLAT),
        (datetime(2026, 11, 25, 18, 0), Period.PEAK),
        (datetime(2026, 11, 25, 21, 59), Period.PEAK),
        (datetime(2026, 11, 25, 22, 30), Period.FLAT),
        (datetime(2026, 11, 25, 7, 59), Period.VALLEY),
        (datetime(2026, 11, 25, 8, 0), Period.FLAT),
        (datetime(2026, 11, 25, 0, 0), Period.VALLEY),
        (datetime(2026, 11, 21, 12, 0), Period.VALLEY),  # Saturday noon
        (datetime(2026, 11, 22, 19, 0), Period.VALLEY),  # Sunday evening
        (datetime(2025, 12, 25, 12, 0), Period.VALLEY),  # Thursday, Christmas
        (datetime(2026, 1, 6, 19, 0), Period.VALLEY),  # Tuesday, Epiphany
    ],
)
def test_period_of_an_hour(moment, expected):
    assert period_of(moment) == expected
