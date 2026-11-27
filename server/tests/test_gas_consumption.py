from datetime import date

from negotiator.consumption_profile import DAYS_IN_PROFILE
from negotiator.electricity_pricing import LAST_DAY_OF_CONSUMPTION
from negotiator.gas_consumption import annual_kwh, heating_kwh, simulated_daily_profile

PROFILE = simulated_daily_profile(LAST_DAY_OF_CONSUMPTION)


def kwh_between(start: date, end: date) -> float:
    return round(sum(reading.kwh for reading in PROFILE if start <= reading.day <= end), 1)


def test_the_profile_covers_the_same_365_days_as_the_electricity_profile():
    assert len(PROFILE) == DAYS_IN_PROFILE
    assert (PROFILE[0].day, PROFILE[-1].day) == (date(2025, 11, 26), date(2026, 11, 25))


def test_the_year_is_8051_kwh_and_63_percent_is_heating():
    assert annual_kwh(PROFILE) == 8051.6
    assert heating_kwh(PROFILE) == 5040.4
    assert round(heating_kwh(PROFILE) / annual_kwh(PROFILE) * 100) == 63


def test_winter_months_use_far_more_than_summer_months():
    assert kwh_between(date(2026, 1, 1), date(2026, 1, 31)) == 1643.7
    assert kwh_between(date(2026, 7, 1), date(2026, 7, 31)) == 202.1


def test_each_tur_quarter_of_the_year():
    assert [
        kwh_between(date(2025, 10, 1), date(2025, 12, 31)),
        kwh_between(date(2026, 1, 1), date(2026, 3, 31)),
        kwh_between(date(2026, 4, 1), date(2026, 6, 30)),
        kwh_between(date(2026, 7, 1), date(2026, 9, 30)),
        kwh_between(date(2026, 10, 1), date(2026, 12, 31)),
    ] == [1639.1, 3890.1, 795.7, 633.2, 1093.5]


def test_the_profile_is_deterministic():
    assert simulated_daily_profile(LAST_DAY_OF_CONSUMPTION) == PROFILE
