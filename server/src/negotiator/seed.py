"""Demo data. All simulated and chosen to be credible for a Spanish home.

Electricity (catalogue in `electricity_catalog.py`) and gas (`gas_catalog.py`) are billed with taxes from the
simulated year of consumption; telecom prices include VAT, as consumers see them.
"""

from collections.abc import Callable
from datetime import datetime

from negotiator.electricity_catalog import CATALOGUE, CONTRACTED_POWER_KW, TODAY_TARIFF
from negotiator.electricity_pricing import ElectricityPricing
from negotiator.energy_company import EnergyCompany
from negotiator.events import Listener
from negotiator.gas_catalog import GAS_CATALOGUE, TODAY_GAS_TARIFF
from negotiator.gas_pricing import GasPricing
from negotiator.market import Market
from negotiator.packs import PackPolicy
from negotiator.pricing import LEAVING_PENALTY_EUR, TelecomPricing, flat_schedule
from negotiator.protocol import Contract, ElectricityPlan, GasPlan, OfferKind, TelecomPlan
from negotiator.retention import RetentionRule
from negotiator.telecom_company import AcquisitionPromo, TelecomCompany

HOLDER = "David"

MOCKERDROLA_RETENTION = RetentionRule(max_discount_pct=10, beat_best_rival_by_eur=5)

# Luz y gas packs: discounts on the electricity and gas €/kWh prices, and the permanence.
PACKS = {
    "mockerdrola": PackPolicy("Pack Luz y Gas", electricity_discount_pct=5, gas_discount_pct=10),
    "falsesa": PackPolicy("Pack Dúo", electricity_discount_pct=6, gas_discount_pct=11),
    "fakturgy": PackPolicy("Pack Ahorro Luz y Gas 12", electricity_discount_pct=3, gas_discount_pct=2, permanence_months=12),
}


def energy_companies() -> list[EnergyCompany]:
    """Each company sells the electricity and gas tariffs of the catalogues that carry its id; the reference retailer
    sells the PVPC and the TUR. Mockerdrola's retention rule serves both of its services."""
    names = {tariff.company_id: tariff.company_name for tariff in (*CATALOGUE, *GAS_CATALOGUE)}
    return [
        EnergyCompany(
            company_id,
            name,
            tuple(tariff for tariff in CATALOGUE if tariff.company_id == company_id),
            tuple(tariff for tariff in GAS_CATALOGUE if tariff.company_id == company_id),
            PACKS.get(company_id),
            retention_rule=MOCKERDROLA_RETENTION if company_id == TODAY_TARIFF.company_id else None,
        )
        for company_id, name in names.items()
    ]


# Telecom: prices by parts in EUR per month with VAT. Each company wins one scenario.
MOCKVISTAR_CURRENT = TelecomPlan(
    name="Fusión 2 líneas", fiber_mbps=1000, mobile_lines=2, mobile_data="unlimited", tv="none"
)
MOCKVISTAR_CURRENT_MONTHLY_EUR = 68.00
MOCKVISTAR_PERMANENCE_LEFT_MONTHS = 6
MOCKVISTAR_RETENTION = RetentionRule(max_discount_pct=15, beat_best_rival_by_eur=5)


def telecom_companies() -> list[TelecomCompany]:
    return [
        TelecomCompany(
            "mockvistar", "Mockvistar", brand="Fusión",
            fiber_eur={300: 30, 600: 34, 1000: 38}, line_eur={"20gb": 10, "unlimited": 15},
            tv_eur={"series": 12, "football": 28, "full": 36},
            retention_rule=MOCKVISTAR_RETENTION,
        ),
        TelecomCompany(
            "mockafone", "Mockafone", brand="One",
            fiber_eur={300: 29, 600: 32, 1000: 36}, line_eur={"20gb": 9, "unlimited": 14},
            tv_eur={"series": 7, "full": 40},
            promo=AcquisitionPromo(discount_pct=20, months=12, permanence_months=12), setup_fee_eur=120,
        ),
        TelecomCompany(
            "mockrange", "Mockrange", brand="Love",
            fiber_eur={300: 28, 600: 31, 1000: 35}, line_eur={"20gb": 9, "unlimited": 13},
            tv_eur={"series": 11, "football": 22, "full": 31},
            promo=AcquisitionPromo(discount_pct=15, months=12, permanence_months=12), setup_fee_eur=120,
        ),
        TelecomCompany(
            "masmock", "MásMock", brand="Total",
            fiber_eur={300: 25, 600: 28, 1000: 31}, line_eur={"20gb": 8, "unlimited": 12},
            tv_eur={"series": 10},
            promo=AcquisitionPromo(discount_pct=20, months=6, permanence_months=12), setup_fee_eur=100,
        ),
        TelecomCompany(
            "digimock", "Digimock", brand="Digi",
            fiber_eur={300: 20, 1000: 25}, line_eur={"20gb": 7, "unlimited": 15}, tv_eur={},
        ),
    ]


def build_market(clock: Callable[[], datetime] | None = None, listener: Listener | None = None) -> Market:
    electricity_pricing, gas_pricing = ElectricityPricing(), GasPricing()
    electricity_quote = electricity_pricing.quote(ElectricityPlan(tariff=TODAY_TARIFF, power_kw=CONTRACTED_POWER_KW))
    gas_quote = gas_pricing.quote(GasPlan(tariff=TODAY_GAS_TARIFF))
    telecom_quote = TelecomPricing().quote(
        MOCKVISTAR_CURRENT, OfferKind.CATALOG, flat_schedule(MOCKVISTAR_CURRENT_MONTHLY_EUR)
    )
    contracts = [
        Contract.from_quote(TODAY_TARIFF.company_id, electricity_quote, permanence_left_months=0, leaving_penalty_eur=0),
        Contract.from_quote(TODAY_GAS_TARIFF.company_id, gas_quote, permanence_left_months=0, leaving_penalty_eur=0),
        Contract.from_quote(
            "mockvistar", telecom_quote, MOCKVISTAR_PERMANENCE_LEFT_MONTHS, leaving_penalty_eur=LEAVING_PENALTY_EUR
        ),
    ]
    companies = [
        *energy_companies(),
        *telecom_companies(),
    ]
    return Market(HOLDER, contracts, electricity_pricing, gas_pricing, companies, clock, listener)
