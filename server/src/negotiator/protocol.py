"""The common format every company speaks: plans, prices, contracts and offers.

Pure data. Nothing here knows about HTTP, MCP or the agent.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from negotiator.electricity_catalog import Tariff
from negotiator.gas_catalog import GasTariff

FIRST_YEAR_MONTHS = 12  # offers are compared by the cost of the first year
KEEP = "keep"  # the kind of a proposal that changes nothing


class ServiceKind(StrEnum):
    ELECTRICITY = "electricity"
    GAS = "gas"
    TELECOM = "telecom"


class NegotiationKind(StrEnum):
    """What the holder negotiates: one service, or electricity and gas together (energy)."""

    ELECTRICITY = "electricity"
    GAS = "gas"
    TELECOM = "telecom"
    ENERGY = "energy"

    @property
    def services(self) -> tuple[ServiceKind, ...]:
        """The services it covers: the contracts it can change."""
        if self is NegotiationKind.ENERGY:
            return (ServiceKind.ELECTRICITY, ServiceKind.GAS)
        return (ServiceKind(self.value),)


class OfferKind(StrEnum):
    CATALOG = "catalog"  # the public price
    ACQUISITION = "acquisition"  # to win a customer who ports
    RETENTION = "retention"  # the current company's counter-offer
    PACK = "pack"  # one of the two offers of a luz y gas pack


class PeriodValues(BaseModel):
    """One value per 2.0TD energy period: peak (punta), flat (llano) and valley (valle)."""

    peak: float
    flat: float
    valley: float

    def total(self) -> float:
        return self.peak + self.flat + self.valley

    def shares_percent(self) -> dict[str, int]:
        """Each period's share of the total, in whole percent."""
        total = self.total()
        return {period: round(value / total * 100) for period, value in self.model_dump().items()}


class ElectricityPlan(BaseModel):
    """What an electricity customer has or is offered: a tariff of the catalogue for a contracted power."""

    kind: Literal["electricity"] = "electricity"
    tariff: Tariff
    power_kw: float
    changes_power_from_kw: float | None = None  # the power the holder has today, when this plan changes it

    @property
    def name(self) -> str:
        return self.tariff.name


class GasPlan(BaseModel):
    """What a gas customer has or is offered: a tariff of the gas catalogue."""

    kind: Literal["gas"] = "gas"
    tariff: GasTariff

    @property
    def name(self) -> str:
        return self.tariff.name


class TelecomPlan(BaseModel):
    """A telecom bundle: fiber, mobile lines (all alike) and TV. The price lives in the offer or contract."""

    kind: Literal["telecom"] = "telecom"
    name: str
    fiber_mbps: int
    mobile_lines: int
    mobile_data: Literal["20gb", "unlimited"]
    tv: Literal["none", "series", "football", "full"]


Plan = Annotated[ElectricityPlan | GasPlan | TelecomPlan, Field(discriminator="kind")]


def same_supply(plan: Plan, other: Plan) -> bool:
    """The same tariff (and, for electricity, the same power). A pending power change is not part of the supply."""
    return plan.model_dump(exclude={"changes_power_from_kw"}) == other.model_dump(exclude={"changes_power_from_kw"})


class SchedulePeriod(BaseModel):
    """The monthly price from month `from_month` to month `to_month`, both included. The last period of a schedule
    is open (`to_month` None): it is the price that stays after any promotion."""

    from_month: int
    to_month: int | None
    monthly_eur: float

    def months_in_first_year(self) -> int:
        end = FIRST_YEAR_MONTHS if self.to_month is None else min(self.to_month, FIRST_YEAR_MONTHS)
        return max(0, end - self.from_month + 1)


class Quote(BaseModel):
    """What a company would charge for a plan, before it is signed. Prices are shown month by month."""

    kind: OfferKind
    plan: Plan
    monthly_schedule: list[SchedulePeriod]
    monthly_is_estimate: bool = False
    permanence_months: int = 0
    one_off_eur: float = 0.0
    one_off_note: str | None = None
    total_12m_eur: float  # the first year plus one-off costs: what offers are compared by

    @property
    def service(self) -> ServiceKind:
        return ServiceKind(self.plan.kind)

    @property
    def highest_monthly_eur(self) -> float:
        return max(period.monthly_eur for period in self.monthly_schedule)


class PackRef(BaseModel):
    """The pack an offer or a contract belongs to: two linked offers, contracted together or not at all."""

    id: str
    name: str


class Offer(Quote):
    """A quote that is firm: signed by the company and valid until a deadline."""

    id: str
    company_id: str
    company_name: str
    valid_until: datetime
    signature: str
    pack: PackRef | None = None


class Contract(BaseModel):
    """What the holder has with a company, priced as if it started today."""

    company_id: str
    plan: Plan
    monthly_schedule: list[SchedulePeriod]
    monthly_is_estimate: bool = False
    total_12m_eur: float
    permanence_left_months: int = 0
    leaving_penalty_eur: float = 0.0
    pack: PackRef | None = None

    @classmethod
    def from_quote(
        cls,
        company_id: str,
        quote: Quote,
        permanence_left_months: int,
        leaving_penalty_eur: float,
        pack: PackRef | None = None,
    ) -> "Contract":
        plan = quote.plan
        if isinstance(plan, ElectricityPlan):  # once signed, the power is the contract's: nothing is pending
            plan = plan.model_copy(update={"changes_power_from_kw": None})
        return cls(
            company_id=company_id,
            plan=plan,
            monthly_schedule=quote.monthly_schedule,
            monthly_is_estimate=quote.monthly_is_estimate,
            total_12m_eur=round(quote.total_12m_eur - quote.one_off_eur, 2),
            permanence_left_months=permanence_left_months,
            leaving_penalty_eur=leaving_penalty_eur if permanence_left_months else 0.0,
            pack=pack,
        )

    @property
    def service(self) -> ServiceKind:
        return ServiceKind(self.plan.kind)

    @property
    def monthly_eur(self) -> float:
        return self.monthly_schedule[0].monthly_eur


class Change(BaseModel):
    """One supply that changes: the contract it has today and the offer that replaces it."""

    service: ServiceKind
    before: Contract
    before_company_name: str
    offer: Offer

    @property
    def difference_12m_eur(self) -> float:
        """Positive: the holder pays more the first year."""
        return round(self.offer.total_12m_eur - self.before.total_12m_eur, 2)


class Proposal(BaseModel):
    """The agent's recommendation: one change (a service alone) or one or two (electricity and gas together).
    Only the holder can authorize it. Totals are sums over the changes."""

    id: str
    service: NegotiationKind
    wishes_summary: str
    consumption_months: int = 12  # electricity: the last months of consumption the offers were priced on
    changes: list[Change]
    why: str
    offers_compared: int  # firm offers (or, in an energy negotiation, combinations) within the holder's limits
    current_company_declined: bool  # the current company could not retain the holder
    kind: str = "single"  # single, the kind of combination (pack, split or retention), or keep
    title: str | None = None  # the combination's, in an energy negotiation; the keep proposal's
    contrast: str | None = None  # the best pack against the best split, in an energy negotiation
    kept: list[Contract] = Field(default_factory=list)  # keep: what the holder has and keeps, instead of `changes`

    @property
    def is_keep(self) -> bool:
        """What the holder has is already the best: nothing changes, so nothing can be authorized."""
        return self.kind == KEEP

    @property
    def only_change(self) -> Change:
        """The change of a single-service proposal."""
        assert len(self.changes) == 1
        return self.changes[0]

    @property
    def before(self) -> Contract:
        return self.only_change.before

    @property
    def before_company_name(self) -> str:
        return self.only_change.before_company_name

    @property
    def offer(self) -> Offer:
        return self.only_change.offer

    @property
    def before_total_12m_eur(self) -> float:
        return round(sum(contract.total_12m_eur for contract in self.contracts_before), 2)

    @property
    def after_total_12m_eur(self) -> float:
        if self.is_keep:
            return self.before_total_12m_eur
        return round(sum(change.offer.total_12m_eur for change in self.changes), 2)

    @property
    def difference_12m_eur(self) -> float:
        """Positive: the holder pays more the first year."""
        return round(self.after_total_12m_eur - self.before_total_12m_eur, 2)

    @property
    def before_monthly_eur(self) -> float:
        return round(sum(contract.monthly_eur for contract in self.contracts_before), 2)

    @property
    def after_monthly_eur(self) -> float:
        if self.is_keep:
            return self.before_monthly_eur
        return round(sum(change.offer.monthly_schedule[0].monthly_eur for change in self.changes), 2)

    @property
    def contracts_before(self) -> list[Contract]:
        """The contracts the proposal is about: the ones it changes, or the ones it keeps."""
        return self.kept if self.is_keep else [change.before for change in self.changes]


class Consumption(BaseModel):
    """The holder's consumption over the last year, per period."""

    annual_kwh: PeriodValues


class CompanyInfo(BaseModel):
    id: str
    name: str
    services: list[ServiceKind]
