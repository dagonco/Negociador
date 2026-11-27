"""The retention rule is one algorithm for every service. It is exercised here on telecom, whose prices are plain
numbers; electricity goes through the same code and its pinned figures are in `test_app_api.py`."""

import pytest

from negotiator.pricing import TelecomPricing, flat_schedule
from negotiator.protocol import OfferKind, Quote, TelecomPlan
from negotiator.requests import TelecomRequest
from negotiator.retention import Declined, RetentionRule
from negotiator.telecom_company import TelecomCompany
from negotiator.wishes import TelecomWishes

# The margin is over the first year: this rule needs 5 EUR less than the best rival.
RULE = RetentionRule(max_discount_pct=10, beat_best_rival_by_eur=5)


class Scenario:
    """Quotes that cost `annual_eur` the first year, and a company with a retention rule
    that has the holder as its customer."""

    def __init__(self) -> None:
        self.pricing = TelecomPricing()
        self.request = TelecomRequest(TelecomWishes(), self.pricing, "retainer", 60.0)
        self.retainer = TelecomCompany(
            "retainer", "Retainer", brand="R", fiber_eur={}, line_eur={}, tv_eur={}, retention_rule=RULE
        )
        self.without_rule = TelecomCompany("rival", "Rival", brand="R", fiber_eur={}, line_eur={}, tv_eur={})

    def quote(self, annual_eur: float, name: str = "Plan") -> Quote:
        plan = TelecomPlan(name=name, fiber_mbps=1000, mobile_lines=3, mobile_data="unlimited", tv="none")
        return self.pricing.quote(plan, OfferKind.CATALOG, flat_schedule(annual_eur / 12))


@pytest.fixture
def scenario() -> Scenario:
    return Scenario()


def counter(scenario: Scenario, own: float | None, rival: float | None, company=None):
    own_quotes = [] if own is None else [scenario.quote(own)]
    rival_quotes = [] if rival is None else [scenario.quote(rival)]
    return (company or scenario.retainer).counter(scenario.request, own_quotes, rival_quotes)


def test_the_counter_offer_beats_the_best_rival_by_the_margin_and_is_a_retention_quote(scenario):
    quote = counter(scenario, own=150, rival=145)

    assert quote.kind == OfferKind.RETENTION
    assert quote.total_12m_eur <= 145 - 5


def test_the_discount_is_the_smallest_multiple_of_half_a_point_that_reaches_the_margin(scenario):
    quote = counter(scenario, own=150, rival=145)

    # The target is 145 - 5 = 140 over the first year: 6.5 % is not enough, 7 % is.
    half_a_point_less = scenario.pricing.with_discount(scenario.quote(150), 6.5, "Plan")
    assert half_a_point_less.total_12m_eur > 140
    assert quote.total_12m_eur <= 140


def test_the_counter_plan_says_it_is_a_loyalty_version_of_the_best_own_plan(scenario):
    assert counter(scenario, own=150, rival=145).plan.name == "Plan Fidelidad"


def test_the_maximum_discount_is_allowed(scenario):
    quote = counter(scenario, own=150, rival=140)

    assert quote.total_12m_eur == pytest.approx(135.0)


def test_beyond_the_maximum_discount_it_declines_saying_what_it_would_need(scenario):
    answer = counter(scenario, own=150, rival=139)

    assert answer == Declined("Para mejorar la mejor oferta necesitaría un 11 % y su límite es un 10 %")


def test_half_points_are_written_with_a_decimal_comma(scenario):
    answer = counter(scenario, own=150, rival=138.2)

    assert answer.reason.endswith("necesitaría un 11,5 % y su límite es un 10 %")


def test_no_answer_when_its_own_offer_is_already_the_cheapest(scenario):
    assert counter(scenario, own=140, rival=145) is None


def test_no_answer_without_a_rival_or_without_an_offer_of_its_own(scenario):
    assert counter(scenario, own=150, rival=None) is None
    assert counter(scenario, own=None, rival=145) is None


def test_no_counter_for_someone_who_is_not_its_customer(scenario):
    other_customer = scenario.request.__class__(**{**scenario.request.__dict__, "customer_of": "rival"})

    assert scenario.retainer.counter(other_customer, [scenario.quote(150)], [scenario.quote(145)]) is None


def test_no_counter_without_a_retention_rule(scenario):
    request = scenario.request.__class__(**{**scenario.request.__dict__, "customer_of": "rival"})

    assert scenario.without_rule.counter(request, [scenario.quote(150)], [scenario.quote(145)]) is None


def test_the_discount_lowers_every_monthly_price_rounded_half_up_to_cents():
    scenario = Scenario()

    quote = counter(scenario, own=150, rival=145)

    assert [period.monthly_eur for period in quote.monthly_schedule] == [11.63]  # 12.50 less 7 %: 11.625
    assert quote.total_12m_eur == 139.56


def test_a_valid_counter_has_the_holders_permanence_and_one_off_costs_unchanged():
    scenario = Scenario()
    own = scenario.pricing.quote(scenario.quote(150).plan, OfferKind.CATALOG, flat_schedule(12.5), one_off_eur=5)

    quote = scenario.retainer.counter(scenario.request, [own], [scenario.quote(147)])

    assert quote.one_off_eur == 5
    assert quote.permanence_months == 0
