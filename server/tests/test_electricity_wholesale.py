from datetime import date, datetime
from statistics import mean

import pytest

from negotiator.consumption_profile import HourlyReading, simulated_hourly_profile
from negotiator.tariff_calendar import Period
from negotiator.wholesale_prices import (
    indexed_energy_cost_eur,
    indexed_price_eur_per_kwh,
    mean_price_by_period,
    mean_price_eur_per_kwh,
    pvpc_energy_cost_eur,
    pvpc_price_eur_per_kwh,
    simulated_wholesale_prices,
    wholesale_price_eur_per_kwh,
)

LAST_DAY = date(2026, 11, 25)
PRICES = simulated_wholesale_prices(LAST_DAY)
PROFILE = simulated_hourly_profile(LAST_DAY)


def test_the_curve_covers_the_same_hours_as_the_consumption_profile():
    assert len(PRICES) == 365 * 24
    assert [price.start for price in PRICES] == [reading.start for reading in PROFILE]
    assert PRICES[-1].start == datetime(2026, 11, 25, 23)


def test_the_curve_is_deterministic():
    assert simulated_wholesale_prices(LAST_DAY) == PRICES
    assert wholesale_price_eur_per_kwh(datetime(2026, 1, 14, 20)) == wholesale_price_eur_per_kwh(datetime(2026, 1, 14, 20))


def test_the_annual_mean_is_a_credible_spanish_day_ahead_price():
    assert 0.07 <= mean_price_eur_per_kwh(PRICES) <= 0.09
    assert min(price.eur_per_kwh for price in PRICES) > 0


def test_winter_is_dearer_than_summer():
    def monthly(month: int) -> float:
        return mean(price.eur_per_kwh for price in PRICES if price.start.month == month)

    assert monthly(1) > 1.5 * monthly(7)
    assert monthly(12) > monthly(6)


def test_a_working_day_is_cheap_at_night_cheap_at_solar_noon_and_dear_in_the_evening():
    day = {hour: wholesale_price_eur_per_kwh(datetime(2026, 6, 10, hour)) for hour in range(24)}  # Wednesday

    evening = max(day[hour] for hour in (19, 20, 21))
    assert day[3] < 0.6 * evening
    assert day[13] < 0.5 * evening
    assert min(day, key=day.get) in (12, 13, 14)
    assert max(day, key=day.get) == 20


def test_in_winter_the_solar_dip_is_shallow():
    summer = wholesale_price_eur_per_kwh(datetime(2026, 7, 8, 13)) / wholesale_price_eur_per_kwh(datetime(2026, 7, 8, 20))
    winter = wholesale_price_eur_per_kwh(datetime(2026, 1, 14, 13)) / wholesale_price_eur_per_kwh(datetime(2026, 1, 14, 20))

    assert summer < winter


def test_the_valley_period_is_the_cheapest_of_the_three():
    by_period = mean_price_by_period(PRICES)

    assert by_period.valley < by_period.flat < by_period.peak


def test_indexed_price_adds_margin_system_adjustments_and_tolls():
    # 0.080 wholesale + 0.015 margin + 0.030 system adjustments + 0.0315 peak tolls
    assert indexed_price_eur_per_kwh(0.080, Period.PEAK, 0.015) == pytest.approx(0.1565)
    # the valley tolls are tiny
    assert indexed_price_eur_per_kwh(0.050, Period.VALLEY, 0.015) == pytest.approx(0.0966)


def test_pvpc_mixes_day_ahead_and_forward_components():
    # 0.55 * 0.080 + 0.45 * 0.095 = 0.08675; + 0.030 system adjustments + 0.0105 flat tolls
    assert pvpc_price_eur_per_kwh(0.080, Period.FLAT) == pytest.approx(0.12725)


def test_pvpc_is_less_volatile_than_an_indexed_tariff():
    pvpc_swing = pvpc_price_eur_per_kwh(0.15, Period.FLAT) - pvpc_price_eur_per_kwh(0.03, Period.FLAT)
    indexed_swing = indexed_price_eur_per_kwh(0.15, Period.FLAT, 0.015) - indexed_price_eur_per_kwh(0.03, Period.FLAT, 0.015)

    assert pvpc_swing == pytest.approx(0.55 * 0.12)
    assert indexed_swing == pytest.approx(0.12)


def test_energy_cost_is_summed_hour_by_hour():
    profile = [HourlyReading(datetime(2026, 11, 25, 3), 2.0), HourlyReading(datetime(2026, 11, 25, 20), 1.0)]
    prices = [
        PRICES[-21],  # 2026-11-25 03:00
        PRICES[-4],  # 2026-11-25 20:00
    ]
    assert [price.start.hour for price in prices] == [3, 20]

    night = indexed_price_eur_per_kwh(prices[0].eur_per_kwh, Period.VALLEY, 0.01)
    evening = indexed_price_eur_per_kwh(prices[1].eur_per_kwh, Period.PEAK, 0.01)
    assert indexed_energy_cost_eur(profile, prices, 0.01) == pytest.approx(2.0 * night + 1.0 * evening)


def test_misaligned_curves_are_rejected():
    with pytest.raises(ValueError):
        indexed_energy_cost_eur(PROFILE, PRICES[1:], 0.01)
    with pytest.raises(ValueError):
        pvpc_energy_cost_eur(PROFILE[:24], PRICES[24:48])


def test_the_home_pays_a_credible_price_per_kwh_on_the_market():
    kwh = sum(reading.kwh for reading in PROFILE)

    assert 0.12 < indexed_energy_cost_eur(PROFILE, PRICES, 0.015) / kwh < 0.16
    assert 0.11 < pvpc_energy_cost_eur(PROFILE, PRICES) / kwh < 0.15
