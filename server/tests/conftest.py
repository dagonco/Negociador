"""A scripted agent in place of OpenCode, and helpers to read the phone and market streams over HTTP."""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator

import pytest
from starlette.testclient import TestClient

from negotiator.app import create_app


def text_line(text: str) -> str:
    return json.dumps({"type": "text", "part": {"type": "text", "text": text}}) + "\n"


SERVICE_OF_PROMPT = {
    "an electricity and natural gas customer": "energy",
    "a telecom customer": "telecom",
    "a natural gas customer": "gas",
}


TEXT_PROMPT_MARKER = "The holder wrote what they want in their own words"


class ScriptedAgent:
    """Narrates like the real agent, asks for offers and counter-offers with the wishes it was given, and
    proposes the offer with the lowest first-year total. With a form it picks the service from the prompt, as the
    real agent does; with free text it negotiates `service`, or, when that is None (the sentence names no service,
    or two), says so in one sentence and stops without asking for offers."""

    def __init__(self) -> None:
        self.mcp = None
        self.propose = True
        self.wishes: dict | None = None  # what the agent sends to request_offers (its own translation in text mode)
        self.service: str | None = None  # text goals: what the agent decides the sentence is about
        self.prompts: list[str] = []
        self.results: list[dict] = []

    async def run(self, prompt: str) -> AsyncIterator[str]:
        self.prompts.append(prompt)
        if TEXT_PROMPT_MARKER in prompt:
            service = self.service
            if service is None:
                yield text_line("No sé qué servicio quieres negociar.")
                return
        else:
            service = next((name for marker, name in SERVICE_OF_PROMPT.items() if marker in prompt), "electricity")
        yield text_line("Leo tus contratos.")
        yield text_line("Pido oferta a todas las compañías.")
        result = await self.mcp.call_tool("request_offers", {"service": service, "wishes": self.wishes})
        self.results.append(result.structured_content)
        yield text_line("Enseño las ofertas a tu compañía por si quiere retenerte.")
        answer = (await self.mcp.call_tool("request_counteroffers", {})).structured_content
        self.results.append(answer)
        if service == "energy":  # the market ranked the combinations: take rank 1 of the last ranking
            best = min(answer["combinations"], key=lambda combination: combination["rank"])
            chosen = {"combination_id": best["combination_id"]}
        else:
            offers = result.structured_content["offers"] + answer["counter_offers"]
            chosen = {"offer_id": min(offers, key=lambda offer: offer["total_12m_eur"])["id"]}
        if self.propose:
            await self.mcp.call_tool("propose", chosen | {"why": "Pagas poco."})
        yield text_line("This line arrives after the proposal and must not be shown.")


@pytest.fixture
def agent() -> ScriptedAgent:
    return ScriptedAgent()


@pytest.fixture
def client(agent: ScriptedAgent):
    app = create_app(runner=agent)
    agent.mcp = app.state.mcp
    with TestClient(app) as client:
        yield client


def phone_events(client: TestClient, goal_id: str) -> list[dict]:
    with client.stream("GET", f"/api/goals/{goal_id}/events") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        return [json.loads(line.removeprefix("data: ")) for line in response.iter_lines() if line.startswith("data: ")]


def start_goal(client: TestClient, service: str, **body) -> str:
    response = client.post("/api/goals", json={"service": service, **body})
    assert response.status_code == 201, response.text
    return response.json()["goal_id"]


def start_text(client: TestClient, text: str, **body) -> str:
    """A free-text goal: it carries no service, the agent chooses it."""
    response = client.post("/api/goals", json={"text": text, **body})
    assert response.status_code == 201, response.text
    return response.json()["goal_id"]


def run_text(client: TestClient, text: str, **body) -> list[dict]:
    return phone_events(client, start_text(client, text, **body))


def run_goal(client: TestClient, service: str, **body) -> list[dict]:
    """Start a goal and return what the phone saw, up to the proposal or the error."""
    return phone_events(client, start_goal(client, service, **body))


def market_events(client: TestClient, count: int | None = None) -> list[dict]:
    """The market feed as the dashboard reads it. It never closes, so read `count` events, or what is there now."""
    app = client.app

    async def read() -> list[dict]:
        enough = asyncio.Event()
        body = b""

        async def receive():
            await asyncio.sleep(3600)

        async def send(message):
            nonlocal body
            body += message.get("body", b"")
            if count is not None and body.count(b"\n\n") >= count:
                enough.set()

        scope = {
            "type": "http", "method": "GET", "path": "/api/market/events", "query_string": b"", "headers": [],
            "scheme": "http", "http_version": "1.1", "root_path": "", "server": ("test", 80), "client": ("test", 1),
        }
        task = asyncio.create_task(app(scope, receive, send))
        if count is None:
            await asyncio.sleep(0.05)
        else:
            await asyncio.wait_for(enough.wait(), timeout=5)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        text = body.decode()
        return [json.loads(line.removeprefix("data: ")) for line in text.splitlines() if line.startswith("data: ")]

    return client.portal.call(read)


def market_events_of_type(client: TestClient, kind: str) -> list[dict]:
    return [event for event in market_events(client) if event["type"] == kind]


def proposal_of(events: list[dict]) -> dict:
    assert events[-1]["type"] == "proposal", events[-1]
    return events[-1]["proposal"]


def only_change(proposal: dict) -> dict:
    """The change of a proposal about one service."""
    (change,) = proposal["changes"]
    return change


def after_of(proposal: dict) -> dict:
    return only_change(proposal)["after"]


def before_of(proposal: dict) -> dict:
    return only_change(proposal)["before"]
