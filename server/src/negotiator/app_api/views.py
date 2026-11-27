"""Domain objects and events rendered for the app and the dashboard. Strings arrive ready to
display, in Spanish."""

from negotiator import spanish
from negotiator.events import (
    AgentFailure,
    AgentStep,
    Authorized,
    CombinationsRanked,
    CounterDeclined,
    Discarded,
    Excluded,
    MarketEvent,
    NegotiationStarted,
    NoOffer,
    OfferIssued,
    ProposalMade,
    Reset,
    ScreenChanged,
    ToolCalled,
    Unclear,
)
from negotiator.market import Market
from negotiator.packs import CombinationKind, Ranked
from negotiator.presentation import contract_view, offer_view
from negotiator.protocol import NegotiationKind, OfferKind, Proposal, ServiceKind

SERVICE_ORDER = {service: position for position, service in enumerate(ServiceKind)}  # electricity, gas, telecom


def services_view(market: Market) -> dict:
    """What `GET /api/services` and the authorize response share: the contracts and the energy block."""
    cards = [
        contract_view(contract, market.company(contract.company_id).name)
        | {"wishes": market.current_wishes(contract.service).model_dump()}
        for contract in sorted(market.contracts, key=lambda contract: SERVICE_ORDER[contract.service])
    ]
    wishes = market.current_wishes(NegotiationKind.ENERGY)
    energy = {
        "wishes": wishes.model_dump(),
        "summary": wishes.summary(),
        "together_by_default": any(market.contract(service).pack for service in NegotiationKind.ENERGY.services),
    }
    return {"services": cards, "energy": energy}


def proposal_view(proposal: Proposal) -> dict:
    changes = proposal.changes
    offers = [change.offer for change in changes]
    return {
        "id": proposal.id,
        "service": proposal.service,
        "wishes_summary": proposal.wishes_summary,
        "kind": proposal.kind,
        "title": proposal.title or f"{offers[0].company_name}, {offers[0].plan.name}",
        "changes": [
            {
                "service": change.service,
                "before": contract_view(change.before, change.before_company_name),
                "after": offer_view(change.offer),
                "difference_12m_eur": change.difference_12m_eur,
            }
            for change in changes
        ],
        "before_monthly_eur": proposal.before_monthly_eur,
        "after_monthly_eur": proposal.after_monthly_eur,
        "monthly_is_estimate": any(item.monthly_is_estimate for item in [*offers, *proposal.kept]),
        "before_total_12m_eur": proposal.before_total_12m_eur,
        "after_total_12m_eur": proposal.after_total_12m_eur,
        "difference_12m_eur": proposal.difference_12m_eur,
        "contrast": proposal.contrast,
        "why": proposal.why,
        "negotiation_note": negotiation_note(proposal),
        "seals": seals(list(dict.fromkeys(offer.company_name for offer in offers))),
    }


def negotiation_note(proposal: Proposal) -> str:
    together = proposal.service is NegotiationKind.ENERGY
    single, several = ("combinación de luz y gas", "combinaciones de luz y gas") if together else ("oferta firme", "ofertas firmes")
    if proposal.offers_compared == 1:
        note = f"La única {single} dentro de tus límites."
    else:
        note = f"La mejor de {proposal.offers_compared} {several}."
    if proposal.consumption_months != 12:
        electricity = "Luz con" if together else "Con"
        note += f" {electricity} tu consumo {spanish.of_last_months(proposal.consumption_months)}, proyectado a un año."
    if not proposal.changes:  # a keep: nobody had to improve anything
        return note
    current = proposal.changes[0].before_company_name
    if any(change.offer.kind == OfferKind.RETENTION for change in proposal.changes):
        note += f" {current} ha mejorado la suya para que te quedes."
    elif proposal.current_company_declined:
        note += f" {current} ha intentado retenerte, pero no llega."
    return note


def seals(company_names: list[str]) -> list[dict]:
    """Security is a mockup: these explain how it would work, nothing is verified."""
    several = len(company_names) > 1
    detail = f"{'Firmadas' if several else 'Firmada'} por {' y '.join(company_names)} y {'firmes' if several else 'firme'} durante 24 horas."
    authentic = [{"kind": "authentic_offer", "title": "Oferta auténtica", "detail": detail}] if company_names else []
    return [
        {"kind": "identity", "title": "Eres tú", "detail": "La red confirma que autorizas desde la SIM del titular."},
        *authentic,
        {"kind": "within_limits", "title": "Tu agente no se sale", "detail": "Respeta tus límites y nada se contrata sin tu toque."},
    ]


COMBINATION_LABELS = {
    CombinationKind.PACK: "Pack",
    CombinationKind.SPLIT: "Por separado",
    CombinationKind.RETENTION: "Retención de tu compañía",
}


def combination_view(ranked: Ranked) -> dict:
    combination = ranked.combination
    return {
        "id": ranked.id,
        "rank": ranked.rank,
        "kind": combination.kind,
        "kind_label": COMBINATION_LABELS[combination.kind],
        "title": combination.title,
        "parts": [
            {
                "service": offer.service,
                "offer_id": offer.id,
                "company": offer.company_name,
                "plan": offer.plan.name,
                "monthly_eur": offer.highest_monthly_eur,
                "total_12m_eur": offer.total_12m_eur,
            }
            for offer in ranked.offers
        ],
        "monthly_eur": combination.monthly_eur,
        "monthly_is_estimate": True,
        "permanence_months": combination.permanence_months,
        "total_12m_eur": combination.total_12m_eur,
        "difference_12m_eur": ranked.difference_12m_eur,
        "behind_best_eur": ranked.behind_best_eur,
        "current": ranked.current,
    }


def phone_event_view(event: NegotiationStarted | AgentStep | ProposalMade | AgentFailure | Unclear) -> dict:
    match event:
        case NegotiationStarted(service=service, wishes=wishes, summary=summary):
            # The phone only gets it once the agent chose the service and understood the wishes.
            assert wishes is not None
            return {"type": "wishes", "service": service, "wishes": wishes.model_dump(), "summary": summary}
        case AgentStep(text):
            return {"type": "step", "text": text}
        case ProposalMade(proposal):
            return {"type": "proposal", "proposal": proposal_view(proposal)}
        case ScreenChanged(view):
            return {"type": "screen", "view": view}
        case AgentFailure(message):
            return {"type": "error", "message": message}
        case Unclear(message):
            return {"type": "unclear", "message": message}


def market_event_view(event: MarketEvent) -> dict:
    match event:
        case Reset():
            return {"type": "reset"}
        case NegotiationStarted():
            return {
                "type": "negotiation",
                "service": event.service,
                "holder": event.holder,
                "source": event.source,
                "text": event.text,
                "wishes": event.wishes.model_dump() if event.wishes is not None else None,
                "summary": event.summary,
            }
        case AgentStep(text):
            return {"type": "step", "text": text}
        case OfferIssued(round, offer, current):
            return {"type": "offer", "round": round, "offer": offer_view(offer) | {"current": current}}
        case NoOffer(company, reason):
            return {"type": "no_offer", "company": company, "reason": reason}
        case Excluded(offer, reason):
            return {
                "type": "excluded",
                "company": offer.company_name,
                "offer_id": offer.id,
                "service": offer.service,
                "pack": offer.pack.model_dump() if offer.pack else None,
                "reason": reason,
            }
        case CounterDeclined(company, reason):
            return {"type": "counter_declined", "company": company, "reason": reason}
        case CombinationsRanked():
            return {
                "type": "combinations",
                "round": event.round,
                "today_total_12m_eur": event.today_total_12m_eur,
                "today_monthly_eur": event.today_monthly_eur,
                "combinations": [combination_view(ranked) for ranked in event.combinations],
                "best_pack_id": event.best_pack_id,
                "best_split_id": event.best_split_id,
                "contrast": event.contrast,
            }
        case ProposalMade(proposal):
            return {"type": "proposal", "proposal": proposal_view(proposal)}
        case Authorized(proposal_id, company):
            return {"type": "authorized", "proposal_id": proposal_id, "company": company}
        case Discarded(proposal_id):
            return {"type": "discarded", "proposal_id": proposal_id}
        case ScreenChanged(view):
            return {"type": "screen", "view": view}
        case ToolCalled(tool, args, result, error):
            outcome = {"error": error} if error is not None else {"result": result}
            return {"type": "tool_call", "tool": tool, "args": args} | outcome
        case AgentFailure(message):
            return {"type": "error", "message": message}
        case Unclear(message):
            return {"type": "unclear", "message": message}
