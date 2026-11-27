"""Everything that happens in the market, as plain data, and the small interface that listens to it.

The domain and the agent report here; the app API turns it into the phone and dashboard streams.
"""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from negotiator.packs import CombinationKind, Ranked
from negotiator.protocol import NegotiationKind, Offer, Proposal
from negotiator.wishes import Wishes

Round = Literal["first", "counter"]
Source = Literal["form", "text"]


@dataclass(frozen=True)
class Reset:
    pass


@dataclass(frozen=True)
class NegotiationStarted:
    """What is being negotiated. In text mode it is sent twice: with the sentence alone (no service, no wishes yet),
    then with the service the agent chose and the wishes it understood."""

    service: NegotiationKind | None  # None while a text goal has not been understood: the agent chooses it
    holder: str
    source: Source
    text: str | None
    wishes: Wishes | None
    summary: str | None


@dataclass(frozen=True)
class AgentStep:
    text: str


@dataclass(frozen=True)
class OfferIssued:
    round: Round
    offer: Offer
    current: bool = False  # it is exactly what the holder has today


@dataclass(frozen=True)
class NoOffer:
    """A company that could not quote what was asked, and why (a sentence for the holder)."""

    company: str
    reason: str


@dataclass(frozen=True)
class Excluded:
    """An offer that was issued but is outside the holder's limits."""

    offer: Offer
    reason: str


@dataclass(frozen=True)
class CounterDeclined:
    company: str
    reason: str


@dataclass(frozen=True)
class CombinationsRanked:
    """The combinations of an energy negotiation, ranked by first-year total: after the first round and again after
    the counter round. Everything the holder compares is ready: the model and the dashboard never compute."""

    round: Round
    today_total_12m_eur: float  # what the holder pays today for both supplies
    today_monthly_eur: float
    combinations: list[Ranked]
    contrast: str  # the best pack against the best split, one sentence

    @property
    def best_pack_id(self) -> str | None:
        """The best pack (a retention pack counts), None when no pack is valid."""
        return next((r.id for r in self.combinations if r.combination.kind is not CombinationKind.SPLIT), None)

    @property
    def best_split_id(self) -> str | None:
        return next((r.id for r in self.combinations if r.combination.kind is CombinationKind.SPLIT), None)


@dataclass(frozen=True)
class ProposalMade:
    proposal: Proposal


@dataclass(frozen=True)
class Authorized:
    proposal_id: str
    company: str


@dataclass(frozen=True)
class Discarded:
    """The holder left a proposal without contracting it."""

    proposal_id: str


@dataclass(frozen=True)
class ScreenChanged:
    """What the dashboard shows: the market, or the explanation of how El negociador works."""

    view: Literal["how", "market"]


@dataclass(frozen=True)
class ToolCalled:
    """The agent called one of the MCP tools: which one, with short arguments, and a Spanish summary of what it got
    back (or the ToolError message). Only for the dashboard: the tool still answers the agent as before."""

    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    result: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class AgentFailure:
    message: str = "El agente no ha podido terminar. Vuelve a intentarlo."


@dataclass(frozen=True)
class Unclear:
    """The agent finished without asking for offers: the sentence names no service, or two different ones."""

    message: str = "No sé qué servicio quieres negociar. Dime uno cada vez, por ejemplo «bájame la luz»."


MarketEvent = (
    Reset
    | NegotiationStarted
    | AgentStep
    | OfferIssued
    | NoOffer
    | Excluded
    | CounterDeclined
    | CombinationsRanked
    | ProposalMade
    | Authorized
    | Discarded
    | ScreenChanged
    | ToolCalled
    | AgentFailure
    | Unclear
)


class Listener(Protocol):
    def on_event(self, event: MarketEvent) -> None: ...


class NoListener:
    def on_event(self, event: MarketEvent) -> None:
        pass
