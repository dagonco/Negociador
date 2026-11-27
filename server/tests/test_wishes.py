import pytest
from pydantic import ValidationError

from negotiator import seed
from negotiator.protocol import ServiceKind
from negotiator.wishes import ElectricityWishes, GasWishes, TelecomWishes, current_wishes


def test_the_defaults_are_what_the_holder_has_today():
    market = seed.build_market()

    assert current_wishes(market.contract(ServiceKind.TELECOM)) == TelecomWishes(
        fiber_mbps=1000, mobile_lines=2, mobile_data="unlimited", tv="none", max_permanence_months=24, max_monthly_eur=None
    )
    assert current_wishes(market.contract(ServiceKind.ELECTRICITY)) == ElectricityWishes()
    assert current_wishes(market.contract(ServiceKind.GAS)) == GasWishes(accept_indexed=False, max_permanence_months=24)


@pytest.mark.parametrize(
    "wishes",
    [
        {"fiber_mbps": 500},
        {"mobile_lines": 6},
        {"mobile_lines": -1},
        {"mobile_data": "10gb"},
        {"tv": "sports"},
        {"max_permanence_months": 18},
        {"max_monthly_eur": 0},
        {"fiber_mbps": 0, "mobile_lines": 0, "tv": "none"},
    ],
)
def test_telecom_wishes_outside_the_allowed_values_are_invalid(wishes):
    with pytest.raises(ValidationError):
        TelecomWishes(**wishes)


def test_telecom_summary_reads_like_the_form():
    assert TelecomWishes(mobile_lines=3, tv="series").summary() == "1 Gb · 3 líneas ilimitadas · TV con series"
    assert TelecomWishes().summary() == "1 Gb · 2 líneas ilimitadas · sin TV"
    assert TelecomWishes(fiber_mbps=300, mobile_lines=1, mobile_data="20gb", tv="full").summary() == (
        "300 Mb · 1 línea 20 GB · TV con series y fútbol"
    )
    assert TelecomWishes(fiber_mbps=0, mobile_lines=0, tv="football").summary() == "Sin fibra · Sin móvil · TV con fútbol"


def test_the_summary_mentions_the_limits_that_are_set():
    wishes = TelecomWishes(max_permanence_months=0, max_monthly_eur=79.5)

    assert wishes.summary() == "1 Gb · 2 líneas ilimitadas · sin TV · sin permanencia · hasta 79,50 € al mes"
    assert TelecomWishes(max_permanence_months=12).summary().endswith("permanencia máx. 12 meses")


def test_electricity_summary():
    assert ElectricityWishes().summary() == "Precio fijo · potencia ajustable"
    assert ElectricityWishes(renewable_only=True, accept_indexed=True, adjust_power=False, max_permanence_months=0).summary() == (
        "Solo renovable · precio fijo o indexado · sin permanencia"
    )


@pytest.mark.parametrize("wishes", [{"max_permanence_months": 7}, {"max_permanence_months": 36}, {"accept_indexed": "maybe"}])
def test_gas_wishes_outside_the_allowed_values_are_invalid(wishes):
    with pytest.raises(ValidationError):
        GasWishes(**wishes)


def test_gas_summary():
    assert GasWishes().summary() == "Precio fijo"
    assert GasWishes(accept_indexed=True, max_permanence_months=0).summary() == "Precio fijo o regulado · sin permanencia"
    assert GasWishes(max_permanence_months=12).summary() == "Precio fijo · permanencia máx. 12 meses"
