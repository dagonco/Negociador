from datetime import date

import pytest

from negotiator.consumption_profile import simulated_hourly_profile
from negotiator.power_advice import (
    STANDARD_POWERS_KW,
    MonthlyMaximum,
    PowerRates,
    advise_power,
    power_term_eur,
    recommended_power_kw,
    simulated_maximeter,
    yearly_max_kw,
)

PROFILE = simulated_hourly_profile(date(2026, 11, 25))
MAXIMETER = simulated_maximeter(PROFILE)
MOCKERDROLA_POWER = PowerRates(peak=0.098, valley=0.012)


def test_the_maximeter_has_one_maximum_per_month():
    assert [month.month for month in MAXIMETER] == list(range(1, 13))


def test_the_yearly_maximum_peaks_in_a_winter_evening_around_3_2_kw():
    assert 3.1 <= yearly_max_kw(MAXIMETER) <= 3.3
    highest = max(MAXIMETER, key=lambda month: month.max_kw)
    assert highest.month in (12, 1, 2)
    july = next(month for month in MAXIMETER if month.month == 7)
    assert july.max_kw < highest.max_kw - 0.5


def test_the_maximeter_is_deterministic():
    assert simulated_maximeter(PROFILE) == MAXIMETER
    assert yearly_max_kw(MAXIMETER) == 3.19


def test_recommendation_is_the_smallest_standard_power_with_margin():
    assert recommended_power_kw(3.19) == 3.45  # 3.19 * 1.05 = 3.35
    assert recommended_power_kw(3.28) == 3.45  # 3.444 still fits
    assert recommended_power_kw(3.29) == 4.6  # 3.4545 does not
    assert recommended_power_kw(0.5) == 1.15
    assert recommended_power_kw(3.19, safety_margin=0.10) == 4.6  # 3.509 does not fit in 3.45


def test_standard_powers_are_the_multiples_of_the_breaker_step():
    assert STANDARD_POWERS_KW[:5] == (1.15, 2.3, 3.45, 4.6, 5.75)
    assert list(STANDARD_POWERS_KW) == sorted(STANDARD_POWERS_KW)


def test_a_power_above_the_largest_standard_is_an_error():
    with pytest.raises(ValueError):
        recommended_power_kw(14.0)


def test_power_term_by_hand():
    # 4.6 kW * (0.098 + 0.012) EUR/kW/day * 365 days = 184.69
    assert power_term_eur(4.6, MOCKERDROLA_POWER) == 184.69
    # 3.45 kW: 138.5175 -> 138.52
    assert power_term_eur(3.45, MOCKERDROLA_POWER) == 138.52


def test_going_from_4_6_to_3_45_kw_is_a_visible_saving():
    advice = advise_power(MAXIMETER, current_kw=4.6, rates=MOCKERDROLA_POWER)

    assert advice.recommended_kw == 3.45
    assert advice.yearly_max_kw == 3.19
    assert advice.current_power_term_eur == 184.69
    assert advice.recommended_power_term_eur == 138.52
    assert advice.yearly_saving_eur == 46.17
    assert advice.yearly_saving_with_taxes_eur == 58.72  # 46.17 * 1.0511269632 * 1.21


def test_no_saving_when_the_power_is_already_right_and_a_negative_one_when_it_is_too_low():
    right = advise_power(MAXIMETER, current_kw=3.45, rates=MOCKERDROLA_POWER)
    too_low = advise_power([MonthlyMaximum(1, 3.9)], current_kw=3.45, rates=MOCKERDROLA_POWER)

    assert right.yearly_saving_eur == 0
    assert too_low.recommended_kw == 4.6
    assert too_low.yearly_saving_eur < 0
