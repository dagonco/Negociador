"""The holder's situation and the protocol steps: discover, read what you have, ask for offers,
ask for counter-offers, propose and authorize.

The holder has one contract per service and one negotiation at a time (a service, or electricity and gas
together: the energy negotiation, which compares packs with the best split). The agent can only ask and
propose. Only `authorize`, triggered by the holder, changes a contract. The holder's limits are enforced
here: an offer outside them is issued, reported as excluded, and can never be proposed.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import count
from typing import Any

from negotiator.company import Company
from negotiator.energy_company import EnergyCompany
from negotiator.events import (
    Authorized,
    CombinationsRanked,
    CounterDeclined,
    Discarded,
    Excluded,
    Listener,
    NoListener,
    NoOffer,
    OfferIssued,
    ProposalMade,
    Round,
)
from negotiator.electricity_pricing import ElectricityPricing, RecentChange
from negotiator.gas_pricing import GasPricing, GasYear
from negotiator.pricing import TelecomPricing
from negotiator.packs import (
    Combination,
    PackPricing,
    Ranked,
    behind_best_eur,
    contrast_text,
    issued_offers,
    rank,
    split,
)
from negotiator.pricing import cents
from negotiator.protocol import (
    Change,
    CompanyInfo,
    Consumption,
    Contract,
    ElectricityPlan,
    KEEP,
    NegotiationKind,
    Offer,
    PackRef,
    Proposal,
    Quote,
    ServiceKind,
    same_supply,
)
from negotiator.requests import ElectricityRequest, EnergyRequest, Request, build_energy_request, build_request
from negotiator.retention import Declined
from negotiator.wishes import WISHES_BY_SERVICE, EnergyWishes, Wishes, current_wishes

OFFER_VALIDITY = timedelta(hours=24)
KEEP_TITLE = "Lo que ya tienes es lo mejor para lo que pides"


class UnknownOffer(Exception):
    pass


class OfferExcluded(Exception):
    """The offer is outside the holder's limits; `reason` says why."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class NothingToChange(Exception):
    """The proposal is a keep: what the holder has is already the best, so there is nothing to authorize."""


class UnknownProposal(Exception):
    pass


class ProposalExpired(Exception):
    pass


class ProposalDiscarded(Exception):
    """The holder left the proposal without contracting it."""


class AlreadyAuthorized(Exception):
    pass


@dataclass(frozen=True)
class Offers:
    offers: list[Offer]  # valid: within the holder's limits
    excluded: list[Excluded]
    no_offer: list[NoOffer]
    combinations: list[Ranked] = field(default_factory=list)  # energy negotiation only
    contrast: str | None = None  # energy negotiation only


@dataclass(frozen=True)
class Counters:
    offers: list[Offer]
    declined: list[CounterDeclined]
    combinations: list[Ranked] = field(default_factory=list)  # energy negotiation only: ranked again
    contrast: str | None = None  # energy negotiation only


@dataclass
class Negotiation:
    service: NegotiationKind
    wishes: Wishes
    request: Request | EnergyRequest
    today: dict[ServiceKind, Contract] = field(default_factory=dict)  # what the holder has, priced like the offers
    offers: dict[str, Offer] = field(default_factory=dict)  # every offer issued, valid or not
    excluded: dict[str, str] = field(default_factory=dict)  # offer id -> reason
    declined: set[str] = field(default_factory=set)  # ids of the companies that could not retain the holder
    packs: list[Combination] = field(default_factory=list)  # energy: the valid packs, made of issued offers
    retention: Combination | None = None  # energy: the current company's counter, made of issued offers
    ranking: list[Ranked] = field(default_factory=list)  # energy: the combinations, as last ranked
    combination_ids: dict[tuple[str, str], str] = field(default_factory=dict)  # (electricity, gas offer ids) -> id

    @property
    def valid(self) -> list[Offer]:
        return [offer for offer in self.offers.values() if offer.id not in self.excluded]

    @property
    def singles(self) -> list[Offer]:
        """The valid offers that are not part of a pack."""
        return [offer for offer in self.valid if offer.pack is None]


class Market:
    def __init__(
        self,
        holder: str,
        contracts: list[Contract],
        electricity_pricing: ElectricityPricing,
        gas_pricing: GasPricing,
        companies: list[Company],
        clock: Callable[[], datetime] | None = None,
        listener: Listener | None = None,
    ) -> None:
        self.holder = holder
        self._contracts = {contract.service: contract for contract in contracts}
        self._electricity_pricing = electricity_pricing
        self._gas_pricing = gas_pricing
        self._pack_pricing = PackPricing(electricity_pricing, gas_pricing)
        self._pricing: dict[ServiceKind, ElectricityPricing | GasPricing | TelecomPricing] = {
            ServiceKind.ELECTRICITY: electricity_pricing,
            ServiceKind.GAS: gas_pricing,
            ServiceKind.TELECOM: TelecomPricing(),
        }
        self._companies = {company.id: company for company in companies}
        self._clock = clock or (lambda: datetime.now(UTC))
        self._listener = listener or NoListener()
        self._negotiation: Negotiation | None = None
        self._proposals: dict[str, Proposal] = {}
        self._authorized: set[str] = set()
        self._discarded: set[str] = set()
        self._ids = count(1)

    @property
    def consumption(self) -> Consumption:
        return self._electricity_pricing.consumption

    @property
    def recent_change(self) -> RecentChange:
        return self._electricity_pricing.recent_change

    @property
    def gas_year(self) -> GasYear:
        return self._gas_pricing.year

    @property
    def contracts(self) -> list[Contract]:
        return list(self._contracts.values())

    def contract(self, service: ServiceKind) -> Contract:
        return self._contracts[service]

    def today(self, service: ServiceKind) -> Contract:
        """What the holder has, as the current negotiation compares it with the offers. An electricity contract is
        priced on the same window of consumption as the offers (`consumption_months`, projected to a year) so the
        differences are like for like; otherwise it is the contract as it is."""
        negotiation = self._negotiation
        if negotiation is not None and service in negotiation.today:
            return negotiation.today[service]
        return self._contracts[service]

    def company(self, company_id: str) -> Company:
        return self._companies[company_id]

    def discover(self) -> list[CompanyInfo]:
        return [company.info for company in self._companies.values()]

    def current_wishes(self, service: NegotiationKind | ServiceKind) -> Wishes:
        """The defaults of the form: what the holder has today (an energy negotiation starts from the defaults)."""
        kind = NegotiationKind(service)
        if kind is NegotiationKind.ENERGY:
            return EnergyWishes()
        return current_wishes(self.contract(kind.services[0]))

    def resolve_wishes(self, service: NegotiationKind | ServiceKind, given: dict[str, Any]) -> Wishes:
        """The wishes in `given` over the current ones. Raises pydantic's ValidationError when they are invalid."""
        merged = self.current_wishes(service).model_dump() | given
        return WISHES_BY_SERVICE[NegotiationKind(service)].model_validate(merged)

    def request_offers(self, service: NegotiationKind | ServiceKind, wishes: Wishes) -> Offers:
        """Every company of the service answers with its offers, or says why it has none.

        Starts a new negotiation. Offers outside the holder's limits are issued and then excluded. In an energy
        negotiation every company quotes each supply it sells, then the pack sellers quote their packs, and the
        combinations come ranked.
        """
        kind = NegotiationKind(service)
        if kind is NegotiationKind.ENERGY:
            assert isinstance(wishes, EnergyWishes)
            return self._request_energy(wishes)
        (single,) = kind.services
        request = build_request(self.contract(single), self._pricing[single], wishes)
        self._negotiation = Negotiation(kind, wishes, request, self._today(request))
        return self._quote_round(single, request, wishes)

    def request_counteroffers(self) -> Counters:
        """Every company sees the valid offers issued so far and may improve its own by its fixed rules.

        A counter-offer only lowers the price of an offer that was already valid, so it respects the limits. In an
        energy negotiation the current company answers on the whole combination.
        """
        negotiation = self._negotiation
        if negotiation is None:
            return Counters([], [])
        if negotiation.service is NegotiationKind.ENERGY:
            return self._counter_energy(negotiation)
        valid = negotiation.valid
        offers, declined = [], []
        for company in self._companies_of(negotiation.service.services[0]):
            own = [offer for offer in valid if offer.company_id == company.id]
            rivals = [offer for offer in valid if offer.company_id != company.id]
            answer = company.counter(negotiation.request, own, rivals)
            if isinstance(answer, Quote):
                offers.append(self._issue_offer(company, answer, "counter"))
            elif isinstance(answer, Declined):
                negotiation.declined.add(company.id)
                declined.append(CounterDeclined(company.name, answer.reason))
                self._listener.on_event(declined[-1])
        return Counters(offers, declined)

    def propose(self, target_id: str, why: str) -> Proposal:
        """Propose an offer id (one service) or a combination id (an energy negotiation: one or two changes). When
        nothing would change, the proposal is a keep: "what you have is the best"."""
        negotiation = self._negotiation
        if negotiation is None:
            raise UnknownOffer(target_id)
        if target_id in negotiation.excluded:
            raise OfferExcluded(negotiation.excluded[target_id])
        if negotiation.service is NegotiationKind.ENERGY:
            ranked = next((item for item in negotiation.ranking if item.id == target_id), None)
            if ranked is None:  # an offer of a pack cannot be proposed alone either
                raise UnknownOffer(target_id)
            changes = [self._change(offer) for offer in ranked.offers if not self.is_current(offer)]
            details = {
                "kind": ranked.combination.kind.value,
                "title": ranked.combination.title,
                "contrast": contrast_text([item.combination for item in negotiation.ranking]),
            }
            offers_compared = len(negotiation.ranking)
        else:
            offer = negotiation.offers.get(target_id)
            if offer is None:
                raise UnknownOffer(target_id)
            changes = [] if self.is_current(offer) else [self._change(offer)]
            details, offers_compared = {}, len(negotiation.valid)
        if not changes:  # what the holder has is the best: say so instead of proposing a change
            kept = [self.today(service) for service in negotiation.service.services]
            details |= {"kind": KEEP, "title": KEEP_TITLE, "kept": kept}
        proposal = Proposal(
            id=f"p-{next(self._ids)}",
            service=negotiation.service,
            wishes_summary=negotiation.wishes.summary(),
            consumption_months=getattr(negotiation.wishes, "consumption_months", 12),
            changes=changes,
            why=why,
            offers_compared=offers_compared,
            current_company_declined=any(change.before.company_id in negotiation.declined for change in changes),
            **details,
        )
        self._proposals[proposal.id] = proposal
        self._listener.on_event(ProposalMade(proposal))
        return proposal

    def authorize(self, proposal_id: str) -> list[Contract]:
        """Every change of the proposal becomes the contract of its supply, all or none. Returns the new contracts."""
        proposal = self._proposals.get(proposal_id)
        if proposal is None:
            raise UnknownProposal(proposal_id)
        if proposal_id in self._discarded:
            raise ProposalDiscarded(proposal_id)
        if proposal.is_keep:
            raise NothingToChange(proposal_id)
        if any(self._clock() > change.offer.valid_until for change in proposal.changes):
            raise ProposalExpired(proposal_id)
        contracts = []
        for change in proposal.changes:
            offer = change.offer
            penalty = self._pricing[change.service].leaving_penalty_eur
            contract = Contract.from_quote(
                offer.company_id, self._twelve_months(offer), offer.permanence_months, penalty, offer.pack
            )
            self._contracts[contract.service] = contract
            if self._negotiation is not None:  # a windowed "today" of a service that just changed is stale
                self._negotiation.today.pop(contract.service, None)
            self._share_pack(contract)
            contracts.append(contract)
        self._authorized.add(proposal.id)
        companies = dict.fromkeys(change.offer.company_name for change in proposal.changes)
        self._listener.on_event(Authorized(proposal.id, " y ".join(companies)))
        return contracts

    def discard(self, proposal_id: str) -> None:
        """The holder left the proposal without contracting it; it can no longer be authorized. Discarding again
        changes nothing."""
        if proposal_id not in self._proposals:
            raise UnknownProposal(proposal_id)
        if proposal_id in self._authorized:
            raise AlreadyAuthorized(proposal_id)
        if proposal_id not in self._discarded:
            self._discarded.add(proposal_id)
            self._listener.on_event(Discarded(proposal_id))

    def _today(self, request: Request | EnergyRequest) -> dict[ServiceKind, Contract]:
        """The current electricity contract priced like the offers of this request (over its consumption window)."""
        electricity = request.electricity if isinstance(request, EnergyRequest) else request
        if not isinstance(electricity, ElectricityRequest):
            return {}
        contract = self.contract(ServiceKind.ELECTRICITY)
        quote = electricity.pricing.quote(contract.plan)
        return {
            ServiceKind.ELECTRICITY: Contract.from_quote(
                contract.company_id, quote, contract.permanence_left_months, contract.leaving_penalty_eur, contract.pack
            )
        }

    def _twelve_months(self, offer: Offer) -> Quote:
        """What is stored when the offer is signed. An electricity offer may be a projection of the last N months
        (`consumption_months`): the contract keeps twelve-month figures, so the same plan, with its retention or pack
        discount (they live in the tariff), is priced again over the whole year."""
        if isinstance(offer.plan, ElectricityPlan):
            return self._electricity_pricing.quote(offer.plan, offer.kind)
        return offer

    def _change(self, offer: Offer) -> Change:
        before = self.today(offer.service)
        return Change(
            service=offer.service,
            before=before,
            before_company_name=self.company(before.company_id).name,
            offer=offer,
        )

    def is_current(self, offer: Offer) -> bool:
        """The offer is what the holder already has: a supply whose company and tariff (and power) do not change."""
        before = self.contract(offer.service)
        return offer.company_id == before.company_id and same_supply(offer.plan, before.plan)

    def _share_pack(self, new: Contract) -> None:
        """The contracts of one company's pack carry the same pack, also when only one of them was renewed."""
        if new.pack is None:
            return
        for service, other in self._contracts.items():
            if other.pack and other.pack.name == new.pack.name and other.company_id == new.company_id:
                self._contracts[service] = other.model_copy(update={"pack": new.pack})

    # --- the energy negotiation ----------------------------------------------------------------------------------

    def _request_energy(self, wishes: EnergyWishes) -> Offers:
        request = build_energy_request(
            self.contract(ServiceKind.ELECTRICITY), self.contract(ServiceKind.GAS), self._pack_pricing, wishes
        )
        negotiation = self._negotiation = Negotiation(NegotiationKind.ENERGY, wishes, request, self._today(request))
        rounds = [
            self._quote_round(ServiceKind.ELECTRICITY, request.electricity, wishes),
            self._quote_round(ServiceKind.GAS, request.gas, wishes),
            self._pack_round(negotiation, request, wishes),
        ]
        ranked, contrast = self._rank(negotiation, "first")
        return Offers(
            [offer for result in rounds for offer in result.offers],
            [item for result in rounds for item in result.excluded],
            [item for result in rounds for item in result.no_offer],
            ranked,
            contrast,
        )

    def _pack_round(self, negotiation: Negotiation, request: EnergyRequest, wishes: EnergyWishes) -> Offers:
        """Each pack seller builds its pack on its own valid offers. A pack that breaks a limit is excluded whole, with
        the reason of its first offer that breaks it."""
        singles = negotiation.singles
        offers, excluded = [], []
        for company in self._energy_companies():
            own = [offer for offer in singles if offer.company_id == company.id]
            pack = company.pack_quote(
                request.pricing,
                [offer for offer in own if offer.service is ServiceKind.ELECTRICITY],
                [offer for offer in own if offer.service is ServiceKind.GAS],
            )
            if pack is None:
                continue
            assert pack.pack_name is not None
            ref = PackRef(id=f"k-{next(self._ids)}", name=pack.pack_name)
            issued = [self._issue_offer(company, quote, "first", ref) for quote in pack.parts]
            reason = next((r for r in map(wishes.exclusion_reason, issued) if r is not None), None)
            if reason is None:
                offers += issued
                negotiation.packs.append(replace(pack, electricity=issued[0], gas=issued[1]))
                continue
            for offer in issued:
                negotiation.excluded[offer.id] = reason
                excluded.append(Excluded(offer, reason))
                self._listener.on_event(excluded[-1])
        return Offers(offers, excluded, [])

    def _counter_energy(self, negotiation: Negotiation) -> Counters:
        request = negotiation.request
        assert isinstance(request, EnergyRequest)
        electricity, gas, candidates = self._candidates(negotiation)
        offers, declined = [], []
        for company in self._energy_companies():
            answer = company.counter_combination(request, electricity, gas, candidates)
            if isinstance(answer, Combination):
                assert answer.pack_name is not None
                ref = PackRef(id=f"k-{next(self._ids)}", name=answer.pack_name)
                issued = [self._issue_offer(company, quote, "counter", ref) for quote in answer.parts]
                negotiation.retention = replace(answer, electricity=issued[0], gas=issued[1])
                offers += issued
            elif isinstance(answer, Declined):
                negotiation.declined.add(company.id)
                declined.append(CounterDeclined(company.name, answer.reason))
                self._listener.on_event(declined[-1])
        ranked, contrast = self._rank(negotiation, "counter")
        return Counters(offers, declined, ranked, contrast)

    def _candidates(self, negotiation: Negotiation) -> tuple[list[Offer], list[Offer], list[Combination]]:
        """The valid electricity offers, the valid gas offers (without pack prices) and the combinations the market
        builds from them: every valid pack plus the best split."""
        singles = negotiation.singles
        electricity = [offer for offer in singles if offer.service is ServiceKind.ELECTRICITY]
        gas = [offer for offer in singles if offer.service is ServiceKind.GAS]
        best_split = split(electricity, gas)
        return electricity, gas, [*negotiation.packs, *([best_split] if best_split else [])]

    def _rank(self, negotiation: Negotiation, round: Round) -> tuple[list[Ranked], str]:
        """Rank the combinations (and the retention pack, if there is one), tell the listener, and return them with
        the sentence that contrasts the best pack with the best split."""
        *_, candidates = self._candidates(negotiation)
        combinations = rank([*candidates, *([negotiation.retention] if negotiation.retention else [])])
        today = [self.today(service) for service in NegotiationKind.ENERGY.services]
        today_total = sum((cents(contract.total_12m_eur) for contract in today), Decimal(0))
        today_monthly = sum((cents(contract.monthly_eur) for contract in today), Decimal(0))
        behind = behind_best_eur(combinations)
        ranked = []
        for position, combination in enumerate(combinations):
            key = tuple(offer.id for offer in issued_offers(combination))
            combination_id = negotiation.combination_ids.setdefault(key, f"c-{next(self._ids)}")
            difference = float(cents(combination.total_12m_eur) - today_total)
            offers = issued_offers(combination)
            current = all(self.is_current(offer) for offer in offers)
            ranked.append(Ranked(combination_id, position + 1, combination, difference, behind[position], current))
        negotiation.ranking = ranked
        contrast = contrast_text(combinations)
        self._listener.on_event(CombinationsRanked(round, float(today_total), float(today_monthly), ranked, contrast))
        return ranked, contrast

    def _energy_companies(self) -> list[EnergyCompany]:
        return [company for company in self._companies.values() if isinstance(company, EnergyCompany)]

    # --- every negotiation ---------------------------------------------------------------------------------------

    def _quote_round(self, service: ServiceKind, request: Request, wishes: Wishes) -> Offers:
        """Every company of the service quotes; what breaks the holder's limits is issued and then excluded."""
        negotiation = self._negotiation
        assert negotiation is not None
        offers, excluded, no_offer = [], [], []
        for company in self._companies_of(service):
            quotes = company.quotes(request)
            if not quotes:
                no_offer.append(NoOffer(company.name, company.why_no_offer(request)))
                self._listener.on_event(no_offer[-1])
            for quote in quotes:
                offer = self._issue_offer(company, quote, "first")
                reason = wishes.exclusion_reason(offer)
                if reason is None:
                    offers.append(offer)
                else:
                    negotiation.excluded[offer.id] = reason
                    excluded.append(Excluded(offer, reason))
                    self._listener.on_event(excluded[-1])
        return Offers(offers, excluded, no_offer)

    def _companies_of(self, service: ServiceKind) -> list[Company]:
        return [company for company in self._companies.values() if service in company.services]

    def _issue_offer(self, company: Company, quote: Quote, round: Round, pack: PackRef | None = None) -> Offer:
        assert self._negotiation is not None
        offer_id = f"o-{next(self._ids)}"
        offer = Offer(
            **dict(quote),
            id=offer_id,
            company_id=company.id,
            company_name=company.name,
            valid_until=self._clock() + OFFER_VALIDITY,
            signature=company.sign(offer_id),
            pack=pack,
        )
        self._negotiation.offers[offer.id] = offer
        self._listener.on_event(OfferIssued(round, offer, self.is_current(offer)))
        return offer
