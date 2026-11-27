"""Composition root: one process, one port. `/mcp` for the agent, `/api` for the app and the dashboard."""

from pathlib import Path

from starlette.applications import Starlette

from negotiator import seed
from negotiator.agent.goals import GoalService
from negotiator.agent.runner import AgentRunner, OpenCodeRunner
from negotiator.app_api.market_feed import MarketFeed
from negotiator.app_api.routes import DASHBOARD_DIR, api_routes
from negotiator.demo_state import DemoState
from negotiator.mcp_tools import build_mcp_server


def create_app(runner: AgentRunner | None = None, dashboard_dir: Path = DASHBOARD_DIR) -> Starlette:
    feed = MarketFeed()
    state = DemoState(lambda: seed.build_market(listener=feed), feed)
    goals = GoalService(runner or OpenCodeRunner(), feed, state.market.holder)
    mcp = build_mcp_server(state, goals, feed)
    app = mcp.streamable_http_app(stateless_http=True, json_response=True)
    app.router.routes.extend(api_routes(state, goals, feed, dashboard_dir))
    app.state.mcp = mcp
    app.state.feed = feed
    return app
