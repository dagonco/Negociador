"""Regenerate the dashboard demo replays (`?demo=...`) from the real market.

    cd server && uv run python scripts/record_demo_events.py          # rewrite the files
    cd server && uv run python scripts/record_demo_events.py --check  # fail if a file is out of date

Each story is played in process, with no port and no model: the real app, the real market and MCP tools, and a
scripted agent in place of OpenCode (one narration and one tool call after another, with the texts the real agent
uses). What the dashboard would have received is read from the market feed, then given a pace (`t`, in seconds
since the replay started): the events are the market's, the timing is the story's.

The pace is a table of gaps between one kind of event and the next, so a change of prices changes the figures but
not the rhythm; it reproduces the telecom replays, which no market change touches, byte by byte.
"""

import argparse
import asyncio
import json
import sys
import time
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from fractions import Fraction
from functools import partial
from pathlib import Path

from starlette.testclient import TestClient

from negotiator import seed
from negotiator.app import create_app

DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "src" / "negotiator" / "dashboard"

# Offers are valid for 24 hours from the market's clock: a fixed clock keeps the files the same on every run.
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)

REGULATED = "Comercializadora de referencia"

Story = Callable[[object], AsyncIterator[str]]


def line(text: str) -> str:
    return json.dumps({"type": "text", "part": {"type": "text", "text": text}}) + "\n"


def eur(amount: float) -> str:
    """1587.12 -> 1.587,12 (the format of the agent's sentences)."""
    whole, cents = f"{amount:,.2f}".split(".")
    return f"{whole.replace(',', '.')},{cents}"


def lower_first(title: str) -> str:
    return title if title.startswith("Pack") else title[0].lower() + title[1:]


class ScriptedRunner:
    """Plays a story in place of the model: `story(mcp)` yields the narration lines and calls the tools."""

    def __init__(self) -> None:
        self.mcp = None
        self.story: Story | None = None

    async def run(self, prompt: str) -> AsyncIterator[str]:
        async for text in self.story(self.mcp):
            yield text


async def call(mcp, tool: str, arguments: dict | None = None) -> dict | str | None:
    try:
        result = await mcp.call_tool(tool, arguments or {})
    except Exception:  # the tool already told the dashboard; the agent carries on
        return None
    return result.structured_content


# ---------------------------------------------------------------- stories


TELECOM_WISHES = {"fiber_mbps": 1000, "mobile_lines": 3, "mobile_data": "unlimited", "tv": "series"}


def cheapest(offers: list[dict]) -> dict:
    return min(offers, key=lambda offer: offer["total_12m_eur"])


def number(amount: float) -> str:
    """68.0 -> 68, 5.49 -> 5,5 (as the agent writes it)."""
    return f"{amount:g}".replace(".", ",") if amount == round(amount, 1) else eur(amount)


def telecom_why(offers: list[dict], best: dict) -> str:
    """What the agent tells the holder: the price it got and, for a retention, the discount of the company."""
    schedule = best["monthly_schedule"]
    if best["kind"] == "retention":
        catalog = next(o for o in offers if o["company"] == best["company"] and o["kind"] == "catalog")
        discount = round(100 * (1 - schedule[0]["monthly_eur"] / catalog["monthly_schedule"][0]["monthly_eur"]), 1)
        return (f"{best['company']} te retiene con un {number(discount)} % de descuento: "
                f"{number(schedule[0]['monthly_eur'])} € al mes y sin permanencia.")
    return (f"Tienes la tercera línea y las series por {number(schedule[0]['monthly_eur'])} € al mes el primer año y "
            f"{number(schedule[1]['monthly_eur'])} € después; Mockvistar no ha podido igualarlo.")


async def telecom_story(mcp, ack: str, wishes: dict, final: str, *, slip: bool = False, live: bool = False):
    if live:
        await call(mcp, "get_current_services")
    yield line(ack)
    yield line("Pido oferta a las cinco operadoras.")
    first = await call(mcp, "request_offers", {"service": "telecom", "wishes": wishes})
    yield line("Comparo las ofertas por lo que costarían el primer año.")
    yield line("Mockvistar es tu compañía actual: le doy la oportunidad de retenerte.")
    counter = await call(mcp, "request_counteroffers")
    best = cheapest(first["offers"] + counter["counter_offers"])
    yield line(final.format(company=best["company"]))
    if slip:  # a slip of the agent (it forgets the id): the dashboard shows the tool's error
        await call(mcp, "propose", {"why": "Mockvistar es tu compañía actual."})
    await call(mcp, "propose", {"offer_id": best["id"], "why": telecom_why(first["offers"], best)})


def telecom_a(mcp):
    return telecom_story(
        mcp, "Entendido: fibra de 1 Gb, tres líneas ilimitadas y series.", TELECOM_WISHES,
        "La mejor opción es {company}. Te la propongo en el móvil.")


def telecom_b(mcp):
    return telecom_story(
        mcp, "Entendido: fibra de 1 Gb, tres líneas ilimitadas y series. Sin permanencia.",
        TELECOM_WISHES | {"max_permanence_months": 0}, "La mejor opción es {company}. Te la propongo en el móvil.")


def telecom_how(mcp):
    return telecom_story(
        mcp, "Entendido: fibra de 1 Gb, tres líneas ilimitadas y series.", TELECOM_WISHES,
        "La mejor opción es {company}. Te la propongo en el móvil.", slip=True, live=True)


async def unclear_story(mcp):
    await call(mcp, "get_current_services")
    yield line("Miro lo que tienes contratado.")


def energy_why(best: dict, closing: str) -> str:
    """What the agent tells the holder about a combination: the monthly price and what it carries."""
    highlights = {h["label"]: h["value"] for offer in best["offers"] for h in offer["highlights"]}
    details = []
    if highlights.get("Origen") == "Renovable":
        details.append("energía 100 % renovable")
    if "hoy" in highlights.get("Potencia", ""):
        details.append(f"la potencia bajada a {highlights['Potencia'].split(' (')[0]}")
    months = best["permanence_months"]
    details.append("sin permanencia" if months == 0 else f"{months} meses de permanencia en los dos")
    shown = ", ".join(details[:-1]) + (" y " if len(details) > 1 else "") + details[-1]
    price = best["price_text"].split(" al mes")[0]
    return f"Pagas {price} al mes entre luz y gas, con {shown}. {closing}"


async def energy_story(mcp, ack: str, wishes: dict, closing: str):
    yield line(ack)
    yield line("Pido a cada compañía su luz, su gas y su pack de luz y gas.")
    first = await call(mcp, "request_offers", {"service": "energy", "wishes": wishes})
    pack = next(c for c in first["combinations"] if c["kind"] != "split")
    split = next(c for c in first["combinations"] if c["kind"] == "split")
    yield line(
        f"El mejor pack es el {pack['title']} ({eur(pack['total_12m_eur'])} € el primer año); "
        f"por separado, {lower_first(split['title'])} ({eur(split['total_12m_eur'])} €).")
    yield line("Pido a Mockerdrola que mejore su oferta.")
    answer = await call(mcp, "request_counteroffers")
    best = min(answer["combinations"], key=lambda combination: combination["rank"])
    yield line(f"La mejor combinación es {lower_first(best['title'])}. Te la propongo en el móvil.")
    await call(mcp, "propose", {"combination_id": best["combination_id"], "why": energy_why(best, closing)})


def energy_a(mcp):
    return energy_story(
        mcp, "Entendido: luz y gas juntos, precio fijo y potencia ajustable.", {},
        "Por separado sale mejor que cualquier pack, y Mockerdrola no ha podido igualarlo.")


def energy_d(mcp):
    return energy_story(
        mcp, "Entendido: luz y gas juntos, precio fijo, solo renovable y potencia ajustable.", {"renewable_only": True},
        "El pack de Falsesa sale mejor que cualquier otra combinación.")


async def energy_keep_story(mcp):
    yield line("Miro qué compañías hablan el protocolo común.")
    await call(mcp, "discover_companies")
    yield line("Leo tus contratos de luz y gas y tu consumo.")
    await call(mcp, "get_current_services")
    yield line("Pido ofertas firmes de luz, gas y packs con tus preferencias.")
    await call(mcp, "request_offers", {"service": "energy"})
    yield line("Enseño las ofertas válidas a tu compañía por si mejora.")
    answer = await call(mcp, "request_counteroffers")
    best = min(answer["combinations"], key=lambda combination: combination["rank"])
    assert best["current"], "the holder should already have the best"
    saving = answer["contrast_text"].removeprefix("Por separado ahorras ").split(" al año frente al mejor pack")[0]
    yield line("Te preparo la propuesta para que la revises.")
    closing = (f"Lo que ya tienes, por separado, es lo mejor para lo que pides: ahorras {saving} al año frente al "
               "mejor pack y ninguna otra combinación te mejora.")
    await call(mcp, "propose", {"combination_id": best["combination_id"], "why": energy_why(best, closing)})


# ---------------------------------------------------------------- driving the app


class Session:
    """One fresh app (so ids start over) driven over its own HTTP API."""

    def __init__(self) -> None:
        self.runner = ScriptedRunner()
        build_market = seed.build_market
        seed.build_market = partial(build_market, clock=lambda: NOW)  # only while the app builds its market
        try:
            self.app = create_app(runner=self.runner)
        finally:
            seed.build_market = build_market
        self.runner.mcp = self.app.state.mcp
        self.client = TestClient(self.app)

    def __enter__(self) -> "Session":
        self.client.__enter__()
        return self

    def __exit__(self, *exc) -> None:
        self.client.__exit__(*exc)

    def goal(self, story: Story, **body) -> dict:
        """Run a goal to its end; returns the last event the phone saw (the proposal, or `unclear`)."""
        self.runner.story = story
        response = self.client.post("/api/goals", json=body)
        assert response.status_code == 201, response.text
        with self.client.stream("GET", f"/api/goals/{response.json()['goal_id']}/events") as stream:
            events = [json.loads(row.removeprefix("data: ")) for row in stream.iter_lines() if row.startswith("data: ")]
        time.sleep(0.3)  # the tool call that sent the proposal is told to the dashboard just after
        return events[-1]

    def authorize(self, proposal: dict) -> None:
        response = self.client.post(f"/api/proposals/{proposal['proposal']['id']}/authorize")
        assert response.status_code == 200, response.text

    def feed(self) -> list[dict]:
        return self.app.state.feed.snapshot()


def authorized_story(story: Story, *, screen: str | None = None, **body) -> list[dict]:
    with Session() as session:
        if screen:  # the holder opened "Cómo funciona" on the phone first
            assert session.client.post("/api/screen", json={"view": screen}).status_code == 204
        proposal = session.goal(story, **body)
        session.authorize(proposal)
        return session.feed()


def unclear_events() -> list[dict]:
    with Session() as session:
        assert session.goal(unclear_story, text="bájame la factura")["type"] == "unclear"
        return session.feed()


def keep_events() -> list[dict]:
    """Row A contracted, then the same request again (a form): what the holder has is the best."""
    with Session() as session:
        session.authorize(session.goal(energy_a, text="Quiero negociar la luz y el gas juntos"))
        before = len(session.feed())
        session.goal(energy_keep_story, service="energy", wishes={})
        return [{"type": "reset"}, *session.feed()[before:]]


# ---------------------------------------------------------------- pace


def kind_of(event: dict, steps: int) -> str:
    kind = event["type"]
    if kind == "step":
        return f"step{steps}"
    if kind == "offer":
        return "counter_offer" if event["round"] == "counter" else "offer"
    if kind == "combinations":
        return "combinations2" if event["round"] == "counter" else "combinations"
    return kind


TELECOM_GAPS = {
    ("neg2", "step1"): "0.8", ("step1", "step2"): "1.4", ("step2", "offer"): "1.0", ("offer", "no_offer"): "1.0",
    ("no_offer", "step"): "1.2", ("no_offer", "excluded"): "1.2", ("excluded", "excluded"): "0.7",
    ("excluded", "step"): "0.7", ("step", "step"): "1.8", ("step", "counter_declined"): "1.8",
    ("step", "counter_offer"): "1.8", ("counter_declined", "step"): "1.4", ("counter_offer", "step"): "1.4",
    ("step", "proposal"): "1.5", ("proposal", "authorized"): "6.0",
}
ENERGY_GAPS = {
    ("neg2", "step1"): "0.8", ("step1", "step2"): "1.4", ("step2", "offer"): "1.0", ("offer", "excluded"): "1.0",
    ("excluded", "excluded"): "0.3", ("excluded", "combinations"): "1.0", ("offer", "combinations"): "1.0",
    ("combinations", "step"): "1.6", ("step", "step"): "2.0", ("step", "counter_declined"): "1.8",
    ("counter_declined", "combinations2"): "1.0", ("step", "combinations2"): "1.0", ("combinations2", "step"): "1.4",
    ("step", "proposal"): "2.0", ("proposal", "authorized"): "6.0",
}
KEEP_GAPS = {
    ("neg1", "step1"): "1.6", ("step1", "step2"): "1.8", ("step2", "step3"): "1.8", ("step3", "offer"): "1.8",
    ("offer", "offer"): "0.3", ("offer", "excluded"): "0.3", ("excluded", "offer"): "0.3",
    ("excluded", "excluded"): "0.3", ("offer", "combinations"): "0.3", ("excluded", "combinations"): "0.3",
    ("combinations", "step"): "1.2", ("step", "combinations2"): "1.8", ("combinations2", "step"): "1.2",
    ("step", "proposal"): "1.8",
}
# A tool call comes just after the event before it: (tool, failed) -> seconds.
TOOL_OFFSETS = {
    ("get_current_services", False): "0.4", ("request_offers", False): "0.2", ("request_counteroffers", False): "0.1",
    ("propose", True): "0.7", ("propose", False): "0.1",
}


def half_up(seconds: Fraction) -> float:
    return int(seconds * 10 + Fraction(1, 2)) / 10


def pace(events: list[dict], gaps: dict, *, uniform_offers: Fraction | None = None, live: bool) -> list[dict]:
    """Gives every event its `t`. `uniform_offers`: the offers come at a steady beat, otherwise 0.3 s within a company
    and 1.0 s between companies."""
    out: list[dict] = []
    t = Fraction(0)  # of the last event that is not a tool call
    steps = 0
    prev = None
    first_offer: Fraction | None = None
    offers = 0
    last_company = None
    negotiations = 0
    for event in events:
        kind = event["type"]
        if kind == "tool_call":
            offset = Fraction(TOOL_OFFSETS[(event["tool"], "error" in event)])
            out.append({"t": half_up(t + offset), "event": event})
            continue
        if kind == "reset":
            t = Fraction(0)
        elif kind == "screen":
            t = Fraction(2, 10)
        elif kind == "negotiation":
            negotiations += 1
            t = Fraction(6, 10) if negotiations == 1 else Fraction(22, 10)
            label = f"neg{negotiations}"
        else:
            if kind == "step":
                steps += 1
            label = kind_of(event, steps)
            plain = (lambda name: "step" if name.startswith("step") else name)
            gap = next((gaps[pair] for pair in (
                (prev, label), (plain(prev or ""), label), (prev, plain(label)), (plain(prev or ""), plain(label))
            ) if pair in gaps), None)
            if kind == "offer" and event["round"] == "first":
                company = event["offer"]["company"]
                if first_offer is None:
                    first_offer = t + Fraction(gap)
                    t = first_offer
                elif uniform_offers is not None:
                    t = half_up_fraction(first_offer + uniform_offers * offers)
                elif (prev, "offer") in gaps:
                    t += Fraction(gaps[(prev, "offer")])
                else:
                    t += Fraction("0.3") if company == last_company else Fraction("1.0")
                offers += 1
                last_company = company
            else:
                assert gap is not None, (prev, label)
                t += Fraction(gap)
        if kind == "negotiation":
            prev = label
        elif kind not in ("reset", "screen"):
            prev = label
        out.append({"t": half_up(t), "event": event})
    return out


def half_up_fraction(seconds: Fraction) -> Fraction:
    return Fraction(int(seconds * 10 + Fraction(1, 2)), 10)


def compose(
    feed: list[dict], gaps: dict, *, live: bool, text: bool = True, curated: bool = True, **options
) -> list[dict]:
    """The story as the dashboard replays it: the wishes the agent understood come right after the sentence (the
    agent says what it understood before it asks for offers), and the tool calls only in the live replays."""
    events = [event for event in feed if live or event["type"] != "tool_call"]
    if curated:  # the first round's offers company by company, then who did not offer, then what was left out
        excluded = [event for event in events if event["type"] == "excluded"]
        events = [event for event in events if event["type"] != "excluded"]
        slots = [i for i, event in enumerate(events) if event["type"] == "offer" and event["round"] == "first"]
        companies = list(dict.fromkeys(events[i]["offer"]["company"] for i in slots))
        companies.sort(key=lambda name: name == REGULATED)  # the regulated tariffs come last
        grouped = sorted((events[i] for i in slots), key=lambda event: companies.index(event["offer"]["company"]))
        for i, event in zip(slots, grouped, strict=True):
            events[i] = event
        last = max(i for i, event in enumerate(events) if event["type"] == "no_offer"
                   or event["type"] == "offer" and event["round"] == "first")
        events[last + 1:last + 1] = excluded
    if text:
        second = next(i for i, event in enumerate(events) if event["type"] == "negotiation" and event["wishes"])
        events.insert(1 + next(i for i, event in enumerate(events) if event["type"] == "negotiation"), events.pop(second))
    return pace(events, gaps, live=live, **options)


def replays() -> dict[str, object]:
    beat = Fraction(95, 100)
    telecom = {"gaps": TELECOM_GAPS, "uniform_offers": beat}
    return {
        "demo-events.json": compose(
            authorized_story(telecom_a, text="Quiero fibra de un giga, tres líneas con datos ilimitados y las series"),
            live=False, **telecom),
        "demo-events-b.json": compose(
            authorized_story(
                telecom_b,
                text="Quiero fibra de un giga, tres líneas con datos ilimitados y las series, pero sin permanencia"),
            live=False, **telecom),
        "demo-events-how.json": compose(
            authorized_story(telecom_how, screen="how", text="Quiero fibra de un giga, tres líneas con datos ilimitados y las series"),
            live=True, **telecom),
        "demo-events-unclear.json": unclear_replay(),
        "demo-events-energy.json": {
            "a": compose(authorized_story(energy_a, text="Quiero negociar la luz y el gas juntos"),
                         ENERGY_GAPS, live=False),
            "d": compose(
                authorized_story(energy_d, text="Quiero la luz y el gas juntos, que sea energía renovable"),
                ENERGY_GAPS, live=False),
            "keep": compose(keep_events(), KEEP_GAPS, live=False, text=False, curated=False),
        },
    }


def unclear_replay() -> list[dict]:
    """Five events, paced by hand: the sentence, the one look at the contracts, one narration, the answer."""
    feed = unclear_events()
    return [{"t": t, "event": event} for t, event in zip((0, 0.6, 2.0, 2.8, 4.5), feed, strict=True)]


def render(data: object) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="do not write: fail if a file differs")
    parser.add_argument("--out", type=Path, default=DASHBOARD_DIR, help="directory to compare with and write to")
    args = parser.parse_args()
    stale = []
    for name, data in replays().items():
        path = args.out / name
        text = render(data)
        if path.exists() and path.read_text(encoding="utf-8") == text:
            print(f"{name}: unchanged")
            continue
        stale.append(name)
        if not args.check:
            path.write_text(text, encoding="utf-8")
        print(f"{name}: {'out of date' if args.check else 'written'}")
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
