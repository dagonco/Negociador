"""What the holder is looking for, per service. The limits are a mandate: the market enforces them, never the agent."""

from typing import ClassVar, Literal

from pydantic import BaseModel, Field, model_validator

from negotiator import spanish
from negotiator.protocol import Contract, ElectricityPlan, GasPlan, NegotiationKind, Quote, TelecomPlan

PermanenceLimit = Literal[0, 12, 24]  # 24 means any


def exclusion_reason(quote: Quote, max_permanence_months: int, max_monthly_eur: float | None) -> str | None:
    """Why the holder's limits rule this quote out, in Spanish; None when it respects them."""
    if quote.permanence_months > max_permanence_months:
        limit = "sin permanencia" if max_permanence_months == 0 else spanish.months(max_permanence_months)
        return f"Exige {spanish.months(quote.permanence_months)} de permanencia y tu límite es {limit}"
    if max_monthly_eur is not None and quote.highest_monthly_eur > max_monthly_eur:
        highest, limit = spanish.euros(quote.highest_monthly_eur), spanish.euros(max_monthly_eur)
        return f"Llega a {highest} al mes y tu límite es {limit}"
    return None


def permanence_summary(max_permanence_months: int) -> str | None:
    if max_permanence_months == 0:
        return "sin permanencia"
    if max_permanence_months < 24:
        return f"permanencia máx. {spanish.months(max_permanence_months)}"
    return None


def consumption_summary(consumption_months: int, noun: str) -> str | None:
    """"consumo de los últimos 3 meses"; None for the default window, a year."""
    if consumption_months == 12:
        return None
    return f"{noun} {spanish.of_last_months(consumption_months)}"


class TelecomWishes(BaseModel):
    service: ClassVar[NegotiationKind] = NegotiationKind.TELECOM

    fiber_mbps: Literal[0, 300, 600, 1000] = 1000
    mobile_lines: int = Field(default=2, ge=0, le=5)
    mobile_data: Literal["20gb", "unlimited"] = "unlimited"
    tv: Literal["none", "series", "football", "full"] = "none"
    max_permanence_months: PermanenceLimit = 24
    max_monthly_eur: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _asks_for_something(self) -> "TelecomWishes":
        if self.fiber_mbps == 0 and self.mobile_lines == 0 and self.tv == "none":
            raise ValueError("Ask for fiber, mobile lines or TV: all three are empty")
        return self

    @classmethod
    def of_plan(cls, plan: TelecomPlan) -> "TelecomWishes":
        """What the holder has today: the defaults of the form."""
        return cls(fiber_mbps=plan.fiber_mbps, mobile_lines=plan.mobile_lines, mobile_data=plan.mobile_data, tv=plan.tv)

    def summary(self) -> str:
        parts = [
            spanish.fiber_label(self.fiber_mbps),
            spanish.lines_label(self.mobile_lines, self.mobile_data),
            spanish.TV_SUMMARIES[self.tv],
            permanence_summary(self.max_permanence_months),
            f"hasta {spanish.euros(self.max_monthly_eur)} al mes" if self.max_monthly_eur is not None else None,
        ]
        return " · ".join(part for part in parts if part)

    def exclusion_reason(self, quote: Quote) -> str | None:
        return exclusion_reason(quote, self.max_permanence_months, self.max_monthly_eur)


class ElectricityWishes(BaseModel):
    service: ClassVar[NegotiationKind] = NegotiationKind.ELECTRICITY

    renewable_only: bool = False
    accept_indexed: bool = False
    max_permanence_months: PermanenceLimit = 24
    adjust_power: bool = True
    consumption_months: int = Field(default=12, ge=1, le=12)  # the last N months of consumption the market looks at

    @classmethod
    def of_plan(cls, plan: ElectricityPlan) -> "ElectricityWishes":
        return cls()

    def summary(self) -> str:
        parts = [
            "Solo renovable" if self.renewable_only else None,
            "precio fijo o indexado" if self.accept_indexed else "precio fijo",
            "potencia ajustable" if self.adjust_power else None,
            consumption_summary(self.consumption_months, "consumo"),
            permanence_summary(self.max_permanence_months),
        ]
        text = " · ".join(part for part in parts if part)
        return text[0].upper() + text[1:]

    def exclusion_reason(self, quote: Quote) -> str | None:
        assert isinstance(quote.plan, ElectricityPlan)
        tariff = quote.plan.tariff
        if self.renewable_only and not tariff.renewable:
            return "No tiene certificado de origen 100 % renovable"
        if tariff.is_indexed and not self.accept_indexed:
            return "El precio sigue al mercado mayorista y no has aceptado tarifas indexadas"
        return exclusion_reason(quote, self.max_permanence_months, None)


class GasWishes(BaseModel):
    service: ClassVar[NegotiationKind] = NegotiationKind.GAS

    accept_indexed: bool = False  # false excludes the TUR: its price is revised every quarter
    max_permanence_months: PermanenceLimit = 24

    @classmethod
    def of_plan(cls, plan: GasPlan) -> "GasWishes":
        return cls()

    def summary(self) -> str:
        parts = [
            "precio fijo o regulado" if self.accept_indexed else "precio fijo",
            permanence_summary(self.max_permanence_months),
        ]
        text = " · ".join(part for part in parts if part)
        return text[0].upper() + text[1:]

    def exclusion_reason(self, quote: Quote) -> str | None:
        assert isinstance(quote.plan, GasPlan)
        if quote.plan.tariff.is_regulated and not self.accept_indexed:
            return "El precio regulado se revisa cada trimestre y no has aceptado tarifas indexadas o reguladas"
        return exclusion_reason(quote, self.max_permanence_months, None)


class EnergyWishes(ElectricityWishes):
    """Electricity and gas negotiated together, with one set of limits for both supplies: the electricity wishes.
    `accept_indexed` false excludes indexed electricity, the PVPC and the TUR;
    `max_permanence_months` applies to both supplies and to packs; `renewable_only` and `adjust_power` concern
    electricity only (no gas tariff has a renewable certificate), and so does `consumption_months`: gas always uses
    its last twelve months."""

    service: ClassVar[NegotiationKind] = NegotiationKind.ENERGY

    @classmethod
    def of_plan(cls, plan: ElectricityPlan) -> "EnergyWishes":
        return cls()

    @property
    def electricity(self) -> ElectricityWishes:
        return ElectricityWishes.model_validate(self.model_dump())

    @property
    def gas(self) -> GasWishes:
        return GasWishes(accept_indexed=self.accept_indexed, max_permanence_months=self.max_permanence_months)

    def summary(self) -> str:
        parts = [
            "Luz y gas",
            "solo renovable" if self.renewable_only else None,
            "precio fijo, indexado o regulado" if self.accept_indexed else "precio fijo",
            "potencia ajustable" if self.adjust_power else None,
            consumption_summary(self.consumption_months, "consumo de luz"),
            permanence_summary(self.max_permanence_months),
        ]
        return " · ".join(part for part in parts if part)

    def exclusion_reason(self, quote: Quote) -> str | None:
        if isinstance(quote.plan, GasPlan):
            return self.gas.exclusion_reason(quote)
        return super().exclusion_reason(quote)


Wishes = TelecomWishes | ElectricityWishes | GasWishes | EnergyWishes

WISHES_BY_SERVICE: dict[NegotiationKind, type[Wishes]] = {
    NegotiationKind.ELECTRICITY: ElectricityWishes,
    NegotiationKind.GAS: GasWishes,
    NegotiationKind.TELECOM: TelecomWishes,
    NegotiationKind.ENERGY: EnergyWishes,
}


def current_wishes(contract: Contract) -> Wishes:
    return WISHES_BY_SERVICE[NegotiationKind(contract.service)].of_plan(contract.plan)
