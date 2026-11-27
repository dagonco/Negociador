from collections.abc import Sequence
from dataclasses import dataclass

from negotiator.company import BaseCompany
from negotiator.electricity_catalog import Tariff
from negotiator.gas_catalog import GasTariff
from negotiator.packs import Combination, PackPolicy, PackPricing, retention_counter
from negotiator.protocol import ElectricityPlan, GasPlan, Quote, ServiceKind
from negotiator.requests import ElectricityRequest, EnergyRequest, GasRequest
from negotiator.retention import Declined


@dataclass(frozen=True)
class EnergyCompany(BaseCompany):
    """Sells electricity, gas or both: it answers a request with the tariffs of that service. With a `pack` policy
    it also sells a luz y gas pack."""

    electricity_tariffs: tuple[Tariff, ...] = ()
    gas_tariffs: tuple[GasTariff, ...] = ()
    pack: PackPolicy | None = None

    @property
    def services(self) -> tuple[ServiceKind, ...]:
        sold = {ServiceKind.ELECTRICITY: self.electricity_tariffs, ServiceKind.GAS: self.gas_tariffs}
        return tuple(service for service, tariffs in sold.items() if tariffs)

    def quotes(self, request: ElectricityRequest | GasRequest) -> list[Quote]:
        """One quote per tariff of the catalogue of the requested service.

        Renewable origin, indexed or regulated prices and permanence are the holder's limits: the market excludes the
        quotes that break them, so the company always answers with everything it sells. Electricity is priced at the
        power the request asks for.
        """
        if isinstance(request, GasRequest):
            return [request.pricing.quote(GasPlan(tariff=tariff)) for tariff in self.gas_tariffs]
        changes_power_from = request.current_power_kw if request.power_kw != request.current_power_kw else None
        return [
            request.pricing.quote(
                ElectricityPlan(tariff=tariff, power_kw=request.power_kw, changes_power_from_kw=changes_power_from)
            )
            for tariff in self.electricity_tariffs
        ]

    def pack_quote(self, pricing: PackPricing, electricity: Sequence[Quote], gas: Sequence[Quote]) -> Combination | None:
        """Its pack, built on its own valid quotes. None when it sells no pack or lacks a fixed quote for a supply."""
        if self.pack is None:
            return None
        return pricing.pack(self.pack, electricity, gas)

    def counter_combination(
        self,
        request: EnergyRequest,
        electricity: Sequence[Quote],
        gas: Sequence[Quote],
        combinations: Sequence[Combination],
    ) -> Combination | Declined | None:
        """Retention on the whole combination, only for a holder that has both supplies with it today. `electricity`
        and `gas` are the valid quotes (without pack prices); `combinations` the valid packs plus the best split."""
        if self.retention_rule is None or self.pack is None or request.customer_of != self.id:
            return None
        return retention_counter(self.retention_rule, self.pack, self.id, request.pricing, electricity, gas, combinations)
