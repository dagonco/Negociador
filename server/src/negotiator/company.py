"""What every simulated company is, whatever its service. Each one is data (catalogue and optional
retention rule) plus fixed logic, never a model."""

from dataclasses import dataclass, field
from typing import Protocol

from negotiator.protocol import CompanyInfo, Quote, ServiceKind
from negotiator.requests import Request
from negotiator.retention import Declined, RetentionRule


class Company(Protocol):
    id: str
    name: str
    services: tuple[ServiceKind, ...]

    @property
    def info(self) -> CompanyInfo: ...

    def quotes(self, request: Request) -> list[Quote]:
        """What it offers for what is asked (empty when nothing in its catalogue fits)."""
        ...

    def why_no_offer(self, request: Request) -> str:
        """A short sentence in Spanish for the holder, for when `quotes` is empty."""
        ...

    def counter(self, request: Request, own: list[Quote], rivals: list[Quote]) -> Quote | Declined | None:
        """Its answer to the valid offers issued so far. Only retention rules produce one."""
        ...

    def sign(self, offer_id: str) -> str: ...


@dataclass(frozen=True)
class BaseCompany:
    id: str
    name: str
    retention_rule: RetentionRule | None = field(default=None, kw_only=True)

    @property
    def services(self) -> tuple[ServiceKind, ...]:
        """The services it sells."""
        raise NotImplementedError

    @property
    def info(self) -> CompanyInfo:
        return CompanyInfo(id=self.id, name=self.name, services=list(self.services))

    def why_no_offer(self, request: Request) -> str:
        return "No tiene una oferta para ti"

    def counter(self, request: Request, own: list[Quote], rivals: list[Quote]) -> Quote | Declined | None:
        """Retention only applies to its own customer."""
        if self.retention_rule is None or request.customer_of != self.id:
            return None
        return self.retention_rule.counter(own, rivals, request.pricing)

    def sign(self, offer_id: str) -> str:
        """Mockup of the company's signature over an offer."""
        return f"signed-by:{self.id}:{offer_id}"
