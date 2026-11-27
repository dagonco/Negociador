from datetime import date, datetime

from negotiator.consumption_profile import HourlyReading, simulated_hourly_profile
from negotiator.electricity_pricing import aggregate_by_period, demo_year
from negotiator.protocol import PeriodValues


def test_aggregation_adds_each_hour_to_its_period():
    profile = [
        HourlyReading(datetime(2026, 11, 25, 10), 1.0),  # peak
        HourlyReading(datetime(2026, 11, 25, 11), 0.5),  # peak
        HourlyReading(datetime(2026, 11, 25, 15), 2.0),  # flat
        HourlyReading(datetime(2026, 11, 25, 2), 3.0),  # valley
        HourlyReading(datetime(2026, 11, 28, 12), 4.0),  # Saturday: valley
    ]

    assert aggregate_by_period(profile).annual_kwh == PeriodValues(peak=1.5, flat=2.0, valley=7.0)


def test_profile_covers_the_365_days_ending_on_the_last_day():
    profile = simulated_hourly_profile(date(2026, 11, 25))

    assert len(profile) == 365 * 24
    assert profile[0].start == datetime(2025, 11, 26, 0)
    assert profile[-1].start == datetime(2026, 11, 25, 23)


def test_profile_is_deterministic():
    assert simulated_hourly_profile(date(2026, 11, 25)) == simulated_hourly_profile(date(2026, 11, 25))


def test_the_car_charges_every_night_between_one_and_four():
    profile = simulated_hourly_profile(date(2026, 11, 25))
    night = {reading.start.hour: reading.kwh for reading in profile if reading.start.date() == date(2026, 6, 10)}

    assert min(night[1], night[2], night[3]) > 2 * max(night[0], night[4])


def test_demo_consumption_is_a_home_with_cars_charging_at_night():
    kwh = demo_year().consumption.annual_kwh

    assert 4700 <= kwh.total() <= 4800
    assert 0.45 <= kwh.valley / kwh.total() <= 0.50
    assert kwh.shares_percent() == {"peak": 33, "flat": 19, "valley": 48}
    assert kwh == PeriodValues(peak=1577.3, flat=885.7, valley=2283.3)
