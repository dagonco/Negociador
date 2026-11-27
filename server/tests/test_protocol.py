from negotiator.protocol import SchedulePeriod


def test_only_the_months_of_the_first_year_count():
    assert SchedulePeriod(from_month=1, to_month=6, monthly_eur=1).months_in_first_year() == 6
    assert SchedulePeriod(from_month=7, to_month=None, monthly_eur=1).months_in_first_year() == 6
    assert SchedulePeriod(from_month=1, to_month=None, monthly_eur=1).months_in_first_year() == 12
    assert SchedulePeriod(from_month=1, to_month=18, monthly_eur=1).months_in_first_year() == 12
    assert SchedulePeriod(from_month=13, to_month=None, monthly_eur=1).months_in_first_year() == 0
