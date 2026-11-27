"""HTTP endpoints for the app and the dashboard."""

import json
from collections.abc import AsyncIterator, Callable, Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import BaseRoute, Route

from negotiator.agent.goals import GoalAlreadyRunning, GoalRun, GoalService, is_final
from negotiator.app_api.market_feed import MarketFeed
from negotiator.app_api.views import phone_event_view, services_view
from negotiator.demo_state import DemoState
from negotiator.events import ScreenChanged
from negotiator.market import AlreadyAuthorized, NothingToChange, ProposalDiscarded, ProposalExpired, UnknownProposal
from negotiator.protocol import NegotiationKind

DASHBOARD_DIR = Path(__file__).parent.parent / "dashboard"
SSE_HEADERS = {"Cache-Control": "no-cache"}


def sse(event: Mapping[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def bad_request(message: str) -> Response:
    return JSONResponse({"error": message}, status_code=400)


def api_routes(
    state: DemoState, goals: GoalService, feed: MarketFeed, dashboard_dir: Path = DASHBOARD_DIR
) -> list[BaseRoute]:
    async def get_services(request: Request) -> Response:
        return JSONResponse({"holder": state.market.holder, **services_view(state.market)})

    async def start_goal(request: Request) -> Response:
        try:
            body = await request.json()
            text, given = body.get("text"), body.get("wishes")
        except (ValueError, AttributeError):
            return bad_request("invalid body")
        if text is not None:
            # Free text carries no service (the agent chooses it): one sent along is ignored.
            if given is not None:
                return bad_request("send either `wishes` (form) or `text`")
            if not isinstance(text, str) or not text.strip():
                return bad_request("`text` is empty")
            return started(lambda: goals.start_text(text.strip()))
        try:
            service = NegotiationKind(body["service"])
        except (ValueError, KeyError, TypeError):
            return bad_request("unknown service")
        if not set(service.services) <= {contract.service for contract in state.market.contracts}:
            return bad_request("unknown service")  # a kind the holder has no contract for
        if given is None:
            return bad_request("send either `wishes` (form) or `text`")
        try:
            wishes = state.market.resolve_wishes(service, given)
        except (ValidationError, TypeError):
            return bad_request("invalid wishes")
        return started(lambda: goals.start_form(service, wishes))

    def started(start: Callable[[], GoalRun]) -> Response:
        try:
            run = start()
        except GoalAlreadyRunning:
            return JSONResponse({"error": "a goal is already running"}, status_code=409)
        return JSONResponse({"goal_id": run.id}, status_code=201)

    async def goal_events(request: Request) -> Response:
        run = goals.get(request.path_params["goal_id"])
        if run is None:
            return JSONResponse({"error": "unknown goal"}, status_code=404)

        async def body() -> AsyncIterator[str]:
            async for event in run.events.stream(is_final):
                yield sse(phone_event_view(event))

        return StreamingResponse(body(), media_type="text/event-stream", headers=SSE_HEADERS)

    async def market_events(request: Request) -> Response:
        async def body() -> AsyncIterator[str]:
            async for event in feed.stream():
                yield sse(event)

        return StreamingResponse(body(), media_type="text/event-stream", headers=SSE_HEADERS)

    async def authorize(request: Request) -> Response:
        try:
            state.market.authorize(request.path_params["proposal_id"])
        except UnknownProposal:
            return JSONResponse({"error": "unknown proposal"}, status_code=404)
        except NothingToChange:
            return JSONResponse({"error": "nothing to change"}, status_code=409)
        except ProposalExpired:
            return JSONResponse({"error": "proposal expired"}, status_code=410)
        except ProposalDiscarded:
            return JSONResponse({"error": "proposal discarded"}, status_code=410)
        return JSONResponse({"status": "executed", **services_view(state.market)})

    async def discard(request: Request) -> Response:
        try:
            state.market.discard(request.path_params["proposal_id"])
        except UnknownProposal:
            return JSONResponse({"error": "unknown proposal"}, status_code=404)
        except AlreadyAuthorized:
            return JSONResponse({"error": "already authorized"}, status_code=409)
        return Response(status_code=204)

    async def reset(request: Request) -> Response:
        goals.reset()
        state.reset()
        return Response(status_code=204)

    async def screen(request: Request) -> Response:
        try:
            view = (await request.json())["view"]
        except (ValueError, KeyError, TypeError):
            return bad_request("unknown view")
        if view not in ("how", "market"):
            return bad_request("unknown view")
        feed.on_event(ScreenChanged(view))
        return Response(status_code=204)

    async def dashboard(request: Request) -> Response:
        # The page links its files relatively: from /market they would resolve at the root.
        return RedirectResponse("/market/")

    async def dashboard_file(request: Request) -> Response:
        root = dashboard_dir.resolve()
        path = (root / (request.path_params["path"] or "index.html")).resolve()
        if not path.is_file() or not path.is_relative_to(root):
            return JSONResponse({"error": "not found"}, status_code=404)
        # The browser asks again every time (a 304 when nothing changed), so a new look shows on a plain reload.
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    return [
        Route("/api/services", get_services, methods=["GET"]),
        Route("/api/goals", start_goal, methods=["POST"]),
        Route("/api/goals/{goal_id}/events", goal_events, methods=["GET"]),
        Route("/api/market/events", market_events, methods=["GET"]),
        Route("/api/proposals/{proposal_id}/authorize", authorize, methods=["POST"]),
        Route("/api/proposals/{proposal_id}/discard", discard, methods=["POST"]),
        Route("/api/reset", reset, methods=["POST"]),
        Route("/api/screen", screen, methods=["POST"]),
        Route("/market", dashboard, methods=["GET"]),
        Route("/market/{path:path}", dashboard_file, methods=["GET"]),
    ]
