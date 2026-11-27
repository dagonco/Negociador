"""The protocol as MCP tools: what the agent can do. There is no tool to sign or contract.

Every tool is async so the market reports to the dashboard from the event loop.
"""

import functools
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

from negotiator.agent.goals import GoalService
from negotiator.demo_state import DemoState
from negotiator.events import Listener, NoListener, ToolCalled
from negotiator.market import OfferExcluded, UnknownOffer
from negotiator.packs import CombinationKind, Ranked
from negotiator.presentation import combination_price_text, energy_price_text, offer_view, price_text
from negotiator.protocol import CompanyInfo, NegotiationKind, Offer, ServiceKind
from negotiator.wishes import Wishes

log = logging.getLogger(__name__)

WHY_SHOWN_CHARS = 80
ERROR_SHOWN_CHARS = 120


def count_text(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def short_text(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def short_args(arguments: dict[str, Any]) -> dict[str, Any]:
    """What the dashboard shows of a call: the service and the ids as they are, the wishes as the names of the fields
    the agent sent, and the explanation cut short. A call that failed validation can carry any type: those values
    are shown as text, cut short."""
    shown: dict[str, Any] = {}
    for name, value in arguments.items():
        if value is None or value == {}:
            continue
        if name == "wishes" and isinstance(value, dict):
            shown[name] = sorted(map(str, value))
        elif name == "why" and isinstance(value, str):
            shown[name] = short_text(value, WHY_SHOWN_CHARS)
        else:
            value = getattr(value, "value", value)
            shown[name] = value if isinstance(value, bool | int | float) else short_text(str(value), WHY_SHOWN_CHARS)
    return shown


def validation_message(error: ValidationError) -> str:
    """The first problems of a rejected call, as `field: message`, short."""
    problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
    return short_text(problems, ERROR_SHOWN_CHARS)


class NegotiatorServer(MCPServer):
    """The MCP server of the protocol. It also tells the dashboard about the calls whose arguments the MCP layer
    rejects before the tool runs (the `reported` wrapper of the tools never sees those); it still raises the same
    ToolError for the agent."""

    def __init__(self, listener: Listener, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._listener = listener

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        try:
            return await super().call_tool(name, arguments, context)
        except ToolError as error:
            if isinstance(error.__cause__, ValidationError):
                self._listener.on_event(ToolCalled(name, short_args(arguments), error=validation_message(error.__cause__)))
            raise


def build_mcp_server(state: DemoState, goals: GoalService, listener: Listener = NoListener()) -> MCPServer:
    mcp = NegotiatorServer(
        listener, "negotiator", instructions="Common protocol to negotiate a holder's services with every company."
    )

    def reported(summarize: Callable[[Any], str]):
        """Tells the dashboard about each call of the tool, with `summarize(result)` in Spanish or the ToolError.
        It does not change what the tool answers or raises."""

        def decorate(tool: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
            @functools.wraps(tool)
            async def call(**arguments: Any) -> Any:
                args = short_args(arguments)
                try:
                    result = await tool(**arguments)
                except Exception as error:
                    listener.on_event(ToolCalled(tool.__name__, args, error=str(error)))
                    raise
                listener.on_event(ToolCalled(tool.__name__, args, result=summarize(result)))
                return result

            return call

        return decorate

    @mcp.tool()
    @reported(lambda companies: count_text(len(companies), "compañía", "compañías"))
    async def discover_companies() -> list[CompanyInfo]:
        """Companies that speak the protocol and the services they offer."""
        return state.market.discover()

    @mcp.tool()
    @reported(lambda services: count_text(len(state.market.contracts), "contrato", "contratos"))
    async def get_current_services() -> dict[str, Any]:
        """With the holder's permission, each current company hands over the contract it has with the holder.

        Each service has the current plan, its monthly price, the permanence left and `wishes`: what the holder
        has today, in the shape `request_offers` takes. Electricity and gas also include last year's consumption;
        electricity adds `consumption_recent_change`: since how many months ago the home consumes
        `times_more_per_day` times more.
        `energy` adds both supplies together: their total over the first year, the price in words and the `wishes`
        of an energy negotiation (service `energy`).
        """
        market = state.market
        annual_kwh, gas_year = market.consumption.annual_kwh, market.gas_year
        services: dict[str, Any] = {"holder": market.holder}
        for contract in market.contracts:
            services[contract.service] = {
                "company_name": market.company(contract.company_id).name,
                "plan": contract.plan.model_dump(),
                "wishes": market.current_wishes(contract.service).model_dump(),
                "monthly_eur": contract.monthly_eur,
                "monthly_is_estimate": contract.monthly_is_estimate,
                "price_text": price_text(contract),
                "total_12m_eur": contract.total_12m_eur,
                "permanence_left_months": contract.permanence_left_months,
                "leaving_penalty_eur": contract.leaving_penalty_eur,
            }
        services[ServiceKind.ELECTRICITY] |= {
            "consumption_kwh": annual_kwh.model_dump(),
            "consumption_share_percent": annual_kwh.shares_percent(),
            "consumption_recent_change": {
                "since_months": market.recent_change.since_months,
                "times_more_per_day": market.recent_change.times_more_per_day,
            },
        }
        services[ServiceKind.GAS] |= {
            "consumption_kwh_year": gas_year.annual_kwh,
            "heating_share_percent": gas_year.heating_share_percent,
        }
        electricity, gas = market.contract(ServiceKind.ELECTRICITY), market.contract(ServiceKind.GAS)
        services["energy"] = {
            "wishes": market.current_wishes(NegotiationKind.ENERGY).model_dump(),
            "total_12m_eur": round(electricity.total_12m_eur + gas.total_12m_eur, 2),
            "price_text": energy_price_text(electricity.monthly_eur, gas.monthly_eur),
        }
        return services

    def offer_for_agent(offer: Offer) -> dict[str, Any]:
        """The offer plus its price in words, how it differs from the current contract over the first year
        (positive is a higher cost) so the agent never subtracts, and `current`: it is what the holder already has."""
        current = state.market.today(offer.service)
        return offer_view(offer) | {
            "price_text": price_text(offer),
            "difference_12m_eur": round(offer.total_12m_eur - current.total_12m_eur, 2),
            "current": state.market.is_current(offer),
        }

    def ranking_for_agent(ranked: list[Ranked], contrast: str) -> dict[str, Any]:
        """The combinations of an energy negotiation as the market ranked them, with the sentence that contrasts the
        best pack with the best split: nothing for the agent to add or compare. `current` marks the combination
        that is exactly what the holder has."""
        return {
            "combinations": [
                {
                    "combination_id": item.id,
                    "rank": item.rank,
                    "kind": item.combination.kind,
                    "title": item.combination.title,
                    "price_text": combination_price_text(item.combination),
                    "permanence_months": item.combination.permanence_months,
                    "total_12m_eur": item.combination.total_12m_eur,
                    "difference_12m_eur": item.difference_12m_eur,
                    "behind_best_eur": item.behind_best_eur,
                    "current": item.current,
                    "offers": [offer_for_agent(offer) for offer in item.offers],
                }
                for item in ranked
            ],
            "contrast_text": contrast,
        }

    def offers_summary(answer: dict[str, Any]) -> str:
        if "combinations" in answer:
            summary = count_text(len(answer["combinations"]), "combinación", "combinaciones")
        else:
            summary = count_text(len(answer["offers"]), "oferta", "ofertas")
        summary += ", " + count_text(len(answer["excluded"]), "excluida", "excluidas")
        if answer["no_offer"]:
            summary += ", " + count_text(len(answer["no_offer"]), "sin oferta", "sin oferta")
        return summary

    def counteroffers_summary(answer: dict[str, Any]) -> str:
        if "combinations" in answer:  # the retention counter is a combination
            improved = sum(item["kind"] == CombinationKind.RETENTION for item in answer["combinations"])
        else:
            improved = len(answer["counter_offers"])
        summary = count_text(improved, "contraoferta", "contraofertas") if improved else "sin contraofertas"
        if answer["declined"]:
            summary += ", " + count_text(len(answer["declined"]), "no llega", "no llegan")
        return summary

    def parse_wishes(service: NegotiationKind, given: dict[str, Any] | None) -> Wishes:
        try:
            return state.market.resolve_wishes(service, given or {})
        except ValidationError as error:
            problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
            raise ToolError(f"Invalid wishes ({problems}). Use the shape of `wishes` in get_current_services.")

    @mcp.tool()
    @reported(offers_summary)
    async def request_offers(service: NegotiationKind, wishes: dict[str, Any] | None = None) -> dict[str, Any]:
        """Every company of the service (electricity, gas, telecom, or energy: electricity and gas together) answers
        with its firm offers (signed, valid for 24 hours).

        `wishes` is what the holder wants, in the shape of `wishes` in get_current_services; fields you leave out
        keep the current value. Starts a new negotiation. If the holder filled in a form their wishes are final
        and yours are ignored; so is the service, which must be the one of the holder's goal. If the holder wrote a
        sentence, your first call fixes the service of the goal: you may call again with other wishes for that
        service, not for another one.
        Returns `offers` (inside the holder's limits, to choose from), `excluded` (outside the limits, never to be
        proposed) and `no_offer` (companies that cannot give what is asked, with the reason). For `energy` it
        returns `combinations` instead of `offers`: packs and the best split, already ranked (rank 1 is the
        cheapest), each with its two offers, plus `contrast_text`. An offer or a combination with `current` true is
        exactly what the holder already has.
        """
        log.info("request_offers service=%s wishes=%s", service, wishes)
        mandate = goals.mandate
        if mandate is None:
            fixed = goals.fixed_service
            if fixed is not None and fixed is not service:
                raise ToolError(
                    f"This goal is about `{fixed}`; the holder must ask for `{service}` in a new request. "
                    f"Negotiate one service per goal."
                )
            used = parse_wishes(service, wishes)
            goals.wishes_understood(service, used)
        elif service is not mandate.service:
            raise ToolError(
                f"The holder's goal is `{mandate.service}`: call request_offers with service `{mandate.service}`, "
                f"not `{service}`."
            )
        else:
            used = mandate.wishes
        result = state.market.request_offers(service, used)
        answer = {
            "wishes": used.model_dump(),
            "wishes_summary": used.summary(),
            "excluded": [
                {
                    "company": item.offer.company_name,
                    "service": item.offer.service,
                    "plan": item.offer.plan.name,
                    "price_text": price_text(item.offer),
                    "reason": item.reason,
                }
                for item in result.excluded
            ],
            "no_offer": [{"company": item.company, "reason": item.reason} for item in result.no_offer],
        }
        if service is NegotiationKind.ENERGY:
            return answer | ranking_for_agent(result.combinations, result.contrast or "")
        return answer | {"offers": [offer_for_agent(offer) for offer in result.offers]}

    @mcp.tool()
    @reported(counteroffers_summary)
    async def request_counteroffers() -> dict[str, Any]:
        """Show every company the valid offers issued so far; the current company may lower its price by its
        fixed rules to keep the holder.

        Returns `counter_offers` (firm and signed like any offer, empty if nobody improved) and `declined`
        (a company that tried and could not reach, with the reason). In an energy negotiation the counter-offer
        is a combination (kind `retention`): it returns `declined` and the `combinations` ranked again, with
        `contrast_text`, instead of `counter_offers`.
        """
        result = state.market.request_counteroffers()
        declined = [{"company": item.company, "reason": item.reason} for item in result.declined]
        if result.contrast is not None:  # an energy negotiation
            return {"declined": declined} | ranking_for_agent(result.combinations, result.contrast)
        return {"counter_offers": [offer_for_agent(offer) for offer in result.offers], "declined": declined}

    @mcp.tool()
    @reported(lambda sent: "Propuesta enviada al móvil")
    async def propose(why: str, offer_id: str | None = None, combination_id: str | None = None) -> str:
        """Send the chosen offer (`offer_id`, one service) or combination (`combination_id`, an energy negotiation)
        and your explanation to the holder's phone. Send exactly one of the two ids. Only the holder can authorize it.
        If the one you choose is `current` (what the holder already has), propose it anyway: the holder is told that
        what they have is the best.
        """
        if (offer_id is None) == (combination_id is None):
            raise ToolError("Send exactly one of offer_id (one service) or combination_id (energy).")
        try:
            proposal = state.market.propose(offer_id or combination_id or "", why)
        except UnknownOffer:
            raise ToolError(
                "Unknown id. Use an offer_id (one service) or a combination_id (energy) returned by request_offers "
                "or request_counteroffers. An offer of a pack cannot be proposed alone."
            )
        except OfferExcluded as excluded:
            raise ToolError(f"That offer is outside the holder's limits ({excluded.reason}). Choose one from `offers`.")
        goals.publish_proposal(proposal)
        return "Proposal sent to the holder. Stop here."

    return mcp
