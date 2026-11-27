from negotiator import seed
from negotiator.pricing import TelecomPricing
from negotiator.protocol import OfferKind
from negotiator.requests import TelecomRequest
from negotiator.telecom_company import TelecomCompany
from negotiator.wishes import TelecomWishes

MOCKVISTAR_CUSTOMER = "mockvistar"


def request(customer_of: str = MOCKVISTAR_CUSTOMER, penalty: float = 60.0, **wishes) -> TelecomRequest:
    return TelecomRequest(TelecomWishes(**({"mobile_lines": 3} | wishes)), TelecomPricing(), customer_of, penalty)


def company(company_id: str):
    return next(c for c in seed.telecom_companies() if c.id == company_id)


def monthly(quote) -> list[tuple[int, int | None, float]]:
    return [(p.from_month, p.to_month, p.monthly_eur) for p in quote.monthly_schedule]


def test_a_rival_issues_its_public_price_and_its_acquisition_offer():
    public, acquisition = company("mockafone").quotes(request(tv="series"))

    assert (public.kind, monthly(public), public.permanence_months) == (OfferKind.CATALOG, [(1, None, 85.0)], 0)
    assert (acquisition.kind, monthly(acquisition), acquisition.permanence_months) == (
        OfferKind.ACQUISITION, [(1, 12, 68.0), (13, None, 85.0)], 12,
    )


def test_the_public_price_carries_the_setup_fee_and_both_carry_the_penalty_for_leaving_the_permanence():
    public, acquisition = company("mockafone").quotes(request(tv="series"))

    assert (public.one_off_eur, public.total_12m_eur) == (180.0, 1200.0)
    assert public.one_off_note == "120 € de alta y 60 € por dejar tu permanencia actual"
    assert (acquisition.one_off_eur, acquisition.total_12m_eur) == (60.0, 876.0)
    assert acquisition.one_off_note == "60 € por dejar tu permanencia actual"


def test_without_a_permanence_to_leave_there_is_no_penalty():
    public, acquisition = company("mockafone").quotes(request(penalty=0, tv="series"))

    assert (public.one_off_eur, acquisition.one_off_eur, acquisition.one_off_note) == (120.0, 0.0, None)


def test_the_current_company_issues_only_its_public_price_with_nothing_to_set_up_or_leave():
    [quote] = company("mockvistar").quotes(request(tv="series"))

    assert (quote.kind, monthly(quote), quote.one_off_eur, quote.one_off_note, quote.permanence_months) == (
        OfferKind.CATALOG, [(1, None, 95.0)], 0, None, 0,
    )
    assert quote.total_12m_eur == 1140.0


def test_a_company_without_an_acquisition_offer_only_has_its_public_price():
    [quote] = company("digimock").quotes(request(mobile_lines=1, mobile_data="20gb", fiber_mbps=300, tv="none"))

    assert (monthly(quote), quote.one_off_eur, quote.total_12m_eur) == ([(1, None, 27.0)], 60.0, 384.0)


def test_the_price_is_built_by_parts_and_the_cheapest_speed_at_or_above_the_request_is_used():
    [quote] = company("digimock").quotes(request(fiber_mbps=600, mobile_lines=1, mobile_data="20gb"))

    assert monthly(quote) == [(1, None, 32.0)]  # Digimock has no 600 Mb: 1 Gb (25) + one 20 GB line (7)
    assert quote.plan.fiber_mbps == 600


def test_parts_can_be_left_out():
    [only_lines, _] = company("masmock").quotes(request(fiber_mbps=0, mobile_lines=2, mobile_data="20gb"))
    [only_fiber, _] = company("masmock").quotes(request(fiber_mbps=300, mobile_lines=0))

    assert monthly(only_lines)[0] == (1, None, 16.0)
    assert monthly(only_fiber)[0] == (1, None, 25.0)


def test_the_plan_carries_what_was_asked():
    [quote, _] = company("mockrange").quotes(request(tv="football"))

    assert quote.plan.name == "Love 3 líneas"
    assert (quote.plan.fiber_mbps, quote.plan.mobile_lines, quote.plan.mobile_data, quote.plan.tv) == (
        1000, 3, "unlimited", "football",
    )


def test_no_offer_says_why():
    reasons = {
        (c, tv): company(c).why_no_offer(request(tv=tv))
        for c, tv in [("digimock", "series"), ("mockafone", "football"), ("masmock", "football"), ("masmock", "full")]
    }

    assert reasons == {
        ("digimock", "series"): "No ofrece televisión",
        ("mockafone", "football"): "No tiene fútbol",
        ("masmock", "football"): "No tiene fútbol",
        ("masmock", "full"): "No tiene el paquete completo con fútbol",
    }
    assert company("digimock").quotes(request(tv="series")) == []


def test_a_speed_the_company_cannot_reach_is_no_offer():
    slow = TelecomCompany("slow", "Slow", brand="S", fiber_eur={300: 20}, line_eur={"unlimited": 10}, tv_eur={})

    assert slow.quotes(request(fiber_mbps=1000)) == []
    assert slow.why_no_offer(request(fiber_mbps=1000)) == "No llega a esa velocidad de fibra"
