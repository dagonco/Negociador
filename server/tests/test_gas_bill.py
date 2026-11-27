import pytest

from negotiator.gas_bill import household_gas_bill


def test_the_mockerdrola_bill_lines_of_a_year():
    bill = household_gas_bill(fixed_eur=110.40, variable_eur=511.28, kwh=8051.6)

    assert bill.months == 12
    assert bill.hydrocarbon_tax_eur == 18.84  # 8051.6 kWh x 0.00234
    assert bill.meter_rental_eur == 6.96  # 12 x 0.58
    assert bill.vat_eur == 135.97  # 21 % of 110.40 + 511.28 + 18.84 + 6.96 = 647.48
    assert bill.total_eur == 783.45
    assert bill.monthly_estimate_eur == 65.29


def test_the_bill_of_a_shorter_period_has_the_meter_of_that_period():
    bill = household_gas_bill(fixed_eur=9.20, variable_eur=50.0, kwh=800.0, months=1)

    assert bill.meter_rental_eur == 0.58
    assert bill.monthly_estimate_eur == bill.total_eur


def test_a_bill_covers_at_least_one_month():
    with pytest.raises(ValueError):
        household_gas_bill(0, 0, 0, months=0)
