"""What a company is asked to quote: the holder's wishes plus how to price them. One kind per service."""

from dataclasses import dataclass, replace

from negotiator.electricity_pricing import ElectricityPricing
from negotiator.gas_pricing import GasPricing
from negotiator.packs import PackPricing
from negotiator.pricing import TelecomPricing
from negotiator.protocol import Contract, ElectricityPlan, GasPlan
from negotiator.wishes import ElectricityWishes, EnergyWishes, GasWishes, TelecomWishes, Wishes


@dataclass(frozen=True)
class ElectricityRequest:
    wishes: ElectricityWishes
    pricing: ElectricityPricing
    customer_of: str  # id of the company the holder has today
    power_kw: float  # the power every tariff is priced at
    current_power_kw: float  # the power the holder has contracted today


@dataclass(frozen=True)
class GasRequest:
    wishes: GasWishes
    pricing: GasPricing
    customer_of: str


@dataclass(frozen=True)
class TelecomRequest:
    wishes: TelecomWishes
    pricing: TelecomPricing
    customer_of: str
    leaving_penalty_eur: float  # what leaving the current permanence costs; 0 when there is none


Request = ElectricityRequest | GasRequest | TelecomRequest


@dataclass(frozen=True)
class EnergyRequest:
    """Electricity and gas asked together: one request per supply, plus what combines them."""

    wishes: EnergyWishes
    electricity: ElectricityRequest
    gas: GasRequest
    pricing: PackPricing
    customer_of: str | None  # id of the company that supplies both today, if one does


def electricity_request(contract: Contract, pricing: ElectricityPricing, wishes: ElectricityWishes) -> ElectricityRequest:
    """Every tariff is priced on the last `consumption_months` months of the holder's consumption, projected to a
    year, and the power advice reads the maximeter of the same months."""
    assert isinstance(contract.plan, ElectricityPlan)
    pricing = pricing.over_last(wishes.consumption_months)
    power_kw = pricing.recommended_power_kw if wishes.adjust_power else contract.plan.power_kw
    return ElectricityRequest(wishes, pricing, contract.company_id, power_kw, contract.plan.power_kw)


def build_request(contract: Contract, pricing: ElectricityPricing | GasPricing | TelecomPricing, wishes: Wishes) -> Request:
    if isinstance(contract.plan, ElectricityPlan):
        assert isinstance(pricing, ElectricityPricing) and isinstance(wishes, ElectricityWishes)
        return electricity_request(contract, pricing, wishes)
    if isinstance(contract.plan, GasPlan):
        assert isinstance(pricing, GasPricing) and isinstance(wishes, GasWishes)
        return GasRequest(wishes, pricing, contract.company_id)
    return TelecomRequest(wishes, pricing, contract.company_id, contract.leaving_penalty_eur)


def build_energy_request(
    electricity: Contract, gas: Contract, pricing: PackPricing, wishes: EnergyWishes
) -> EnergyRequest:
    both_with = electricity.company_id if electricity.company_id == gas.company_id else None
    priced_electricity = electricity_request(electricity, pricing.electricity, wishes.electricity)
    # The packs discount the electricity over the same window as its offers.
    pricing = replace(pricing, electricity=priced_electricity.pricing)
    return EnergyRequest(
        wishes,
        priced_electricity,
        GasRequest(wishes.gas, pricing.gas, gas.company_id),
        pricing,
        both_with,
    )
