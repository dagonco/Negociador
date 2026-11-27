import pytest

from negotiator.electricity_bill import household_bill, with_taxes


def test_yearly_bill_with_every_tax_checked_by_hand():
    # base 500 + 150 = 650.00; tax 650 * 5.11269632 % = 33.23; meter 12 * 0.81 = 9.72
    # taxable 650.00 + 33.23 + 9.72 = 692.95; VAT 21 % = 145.52; total 838.47
    bill = household_bill(energy_eur=500, power_eur=150)

    assert bill.electricity_tax_eur == 33.23
    assert bill.meter_rental_eur == 9.72
    assert bill.vat_eur == 145.52
    assert bill.total_eur == 838.47
    assert bill.annual_total_eur == 838.47
    assert bill.monthly_estimate_eur == 69.87


def test_one_month_bill():
    # base 52.50; tax 2.68; meter 0.81; taxable 55.99; VAT 11.76; total 67.75
    bill = household_bill(energy_eur=40, power_eur=12.5, months=1)

    assert (bill.electricity_tax_eur, bill.meter_rental_eur, bill.vat_eur, bill.total_eur) == (2.68, 0.81, 11.76, 67.75)
    assert bill.monthly_estimate_eur == 67.75


def test_the_holders_current_year():
    # 4,746.3 kWh at 0.165 = 783.14; 4.6 kW * 0.110 EUR/kW/day * 365 = 184.69; base 967.83
    # tax 49.48; meter 9.72; taxable 1,027.03; VAT 215.68; total 1,242.71
    bill = household_bill(energy_eur=783.14, power_eur=184.69)

    assert (bill.electricity_tax_eur, bill.vat_eur, bill.total_eur) == (49.48, 215.68, 1242.71)


def test_a_two_year_bill_has_two_years_of_meter_rental():
    # base 1,300; tax 66.47; meter 24 * 0.81 = 19.44; taxable 1,385.91; VAT 291.04; total 1,676.95
    bill = household_bill(energy_eur=1000, power_eur=300, months=24)

    assert (bill.electricity_tax_eur, bill.meter_rental_eur, bill.vat_eur, bill.total_eur) == (66.47, 19.44, 291.04, 1676.95)
    assert bill.annual_total_eur == 838.48  # 838.475 rounds half up
    assert bill.monthly_estimate_eur == 69.87


def test_cents_round_half_up():
    # base 0.50; tax 0.0256 -> 0.03; meter 0.81; taxable 1.34; VAT 0.2814 -> 0.28; total 1.62
    bill = household_bill(energy_eur=0.5, power_eur=0, months=1)

    assert (bill.electricity_tax_eur, bill.vat_eur, bill.total_eur) == (0.03, 0.28, 1.62)


def test_no_months_is_an_error():
    with pytest.raises(ValueError):
        household_bill(100, 100, months=0)


def test_with_taxes_adds_the_electricity_tax_and_vat_but_no_meter():
    # 46.17 * 1.0511269632 * 1.21 = 58.72
    assert with_taxes(46.17) == 58.72
    assert with_taxes(0) == 0.0
