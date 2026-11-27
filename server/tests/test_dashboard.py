"""`GET /market` serves the dashboard page that another module provides. These tests use temporary files."""

import asyncio
import importlib.util
import json
import re
from pathlib import Path

from starlette.testclient import TestClient

from negotiator.app import create_app
from negotiator.app_api.routes import DASHBOARD_DIR


def test_market_serves_the_dashboard_page_and_its_files(tmp_path):
    (tmp_path / "index.html").write_text("<h1>Mercado</h1>")
    (tmp_path / "style.css").write_text("body {}")

    with TestClient(create_app(dashboard_dir=tmp_path)) as client:
        page = client.get("/market")
        asset = client.get("/market/style.css")

    # The page links its files relatively, so it must load from /market/ for them to resolve under /market/.
    assert page.url.path == "/market/"

    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert page.text == "<h1>Mercado</h1>"
    assert (asset.status_code, asset.text) == (200, "body {}")


def test_dashboard_files_are_revalidated_so_a_changed_look_shows_on_a_plain_reload(tmp_path):
    (tmp_path / "index.html").write_text("<h1>Mercado</h1>")
    (tmp_path / "style.css").write_text("body {}")

    with TestClient(create_app(dashboard_dir=tmp_path)) as client:
        page = client.get("/market/")
        asset = client.get("/market/style.css")

    assert page.headers.get("cache-control") == "no-cache"
    assert asset.headers.get("cache-control") == "no-cache"


def test_market_is_a_404_until_the_dashboard_exists(tmp_path):
    with TestClient(create_app(dashboard_dir=tmp_path / "not-built-yet")) as client:
        assert client.get("/market").status_code == 404
        assert client.get("/market/index.html").status_code == 404


def test_files_outside_the_dashboard_folder_are_not_served(tmp_path):
    folder = tmp_path / "dashboard"
    folder.mkdir()
    (folder / "index.html").write_text("page")
    (tmp_path / "secret.txt").write_text("secret")

    with TestClient(create_app(dashboard_dir=folder)) as client:
        assert client.get("/market/../secret.txt").status_code == 404
        assert client.get("/market/%2e%2e/secret.txt").status_code == 404


# The page itself and its demo replays (`index.html?demo=energy`), checked as data: the real files, no browser.

TODAY_ENERGY_EUR = 2026.16


def _replay(name: str, row: str | None = None) -> list[dict]:
    data = json.loads((DASHBOARD_DIR / name).read_text(encoding="utf-8"))
    return data[row] if row else data


def _events(replay: list[dict], kind: str) -> list[dict]:
    return [item["event"] for item in replay if item["event"]["type"] == kind]


def test_every_demo_replay_starts_with_a_reset_and_runs_forward_in_time():
    replays = [("demo-events.json", None), ("demo-events-b.json", None),
               ("demo-events-energy.json", "a"), ("demo-events-energy.json", "d"), ("demo-events-how.json", None)]
    for name, row in replays:
        replay = _replay(name, row)
        times = [item["t"] for item in replay]
        assert replay[0]["event"] == {"type": "reset"}, (name, row)
        assert times == sorted(times), (name, row)
        assert _events(replay, "authorized"), (name, row)


def test_the_page_has_the_elements_the_energy_mode_draws_into():
    page = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")

    for element_id in ("versus", "keep", "rank-title", "rank-today", "ranking", "col-a", "col-b"):
        assert f'id="{element_id}"' in page
        assert f'$("{element_id}")' in script
    assert "demo-events-energy.json" in script


def test_telecom_replays_send_the_v3_proposal_with_changes():
    for name in ("demo-events.json", "demo-events-b.json"):
        (proposal,) = [event["proposal"] for event in _events(_replay(name), "proposal")]

        assert "before" not in proposal and "after" not in proposal
        assert proposal["kind"] == "single" and proposal["contrast"] is None
        (change,) = proposal["changes"]
        assert change["service"] == "telecom"
        assert proposal["after_total_12m_eur"] == change["after"]["total_12m_eur"]


def test_energy_row_a_shows_the_split_beating_the_best_pack():
    replay = _replay("demo-events-energy.json", "a")
    first, counter = _events(replay, "combinations")
    (proposal,) = [event["proposal"] for event in _events(replay, "proposal")]

    assert (first["round"], counter["round"]) == ("first", "counter")
    assert first["today_total_12m_eur"] == TODAY_ENERGY_EUR
    ranking = [(c["kind"], c["title"], c["total_12m_eur"], c["behind_best_eur"]) for c in first["combinations"]]
    assert ranking == [
        ("split", "Luz con Repsmock y gas con Fakenosa", 1654.39, 0.0),
        ("pack", "Pack Dúo de Falsesa", 1677.96, 23.57),
        ("pack", "Pack Ahorro Luz y Gas 12 de Fakturgy", 1690.99, 36.6),
        ("pack", "Pack Luz y Gas de Mockerdrola", 1799.16, 144.77),
    ]
    by_id = {c["id"]: c for c in first["combinations"]}
    assert by_id[first["best_split_id"]]["rank"] == 1
    assert by_id[first["best_pack_id"]]["title"] == "Pack Dúo de Falsesa"
    assert first["contrast"] == "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa)."
    assert _events(replay, "counter_declined")[0]["company"] == "Mockerdrola"

    assert (proposal["kind"], proposal["after_total_12m_eur"], proposal["difference_12m_eur"]) == (
        "split", 1654.39, -371.77)
    assert [(c["service"], c["after"]["company"]) for c in proposal["changes"]] == [
        ("electricity", "Repsmock"), ("gas", "Fakenosa")]
    assert (proposal["before_monthly_eur"], proposal["after_monthly_eur"]) == (168.85, 137.87)


def test_energy_row_d_shows_falsesa_pack_beating_the_split():
    replay = _replay("demo-events-energy.json", "d")
    first, _ = _events(replay, "combinations")
    (proposal,) = [event["proposal"] for event in _events(replay, "proposal")]

    ranking = [(c["kind"], c["title"], c["total_12m_eur"], c["behind_best_eur"]) for c in first["combinations"]]
    assert ranking == [
        ("pack", "Pack Dúo de Falsesa", 1699.89, 0.0),
        ("split", "Luz con Falsesa y gas con Fakenosa", 1726.78, 26.89),
        ("pack", "Pack Ahorro Luz y Gas 12 de Fakturgy", 1764.45, 64.56),
    ]
    assert first["contrast"] == "El Pack Dúo de Falsesa ahorra 26,89 € al año frente a la mejor opción por separado."
    assert (proposal["kind"], proposal["title"]) == ("pack", "Pack Dúo de Falsesa")
    assert {change["after"]["pack"]["name"] for change in proposal["changes"]} == {"Pack Dúo"}


def test_energy_offers_carry_their_service_and_the_packs_come_in_pairs():
    for row in ("a", "d"):
        offers = [event["offer"] for event in _events(_replay("demo-events-energy.json", row), "offer")]

        assert {offer["service"] for offer in offers} == {"electricity", "gas"}
        packs: dict[str, list[dict]] = {}
        for offer in offers:
            if offer["pack"]:
                assert offer["kind"] == "pack" and offer["kind_label"] == "Pack luz y gas"
                packs.setdefault(offer["pack"]["id"], []).append(offer)
        assert packs
        for pair in packs.values():
            assert sorted(offer["service"] for offer in pair) == ["electricity", "gas"]


def test_energy_keep_replay_shows_that_what_the_holder_has_is_the_best():
    replay = _replay("demo-events-energy.json", "keep")
    first, counter = _events(replay, "combinations")
    (proposal,) = [event["proposal"] for event in _events(replay, "proposal")]
    times = [item["t"] for item in replay]

    assert replay[0]["event"] == {"type": "reset"} and times == sorted(times)
    assert not _events(replay, "authorized")
    for ranking in (first, counter):
        assert [c["current"] for c in ranking["combinations"]] == [True, False, False, False]
    assert any(offer["current"] for offer in (e["offer"] for e in _events(replay, "offer")))
    assert (proposal["kind"], proposal["changes"], proposal["title"]) == (
        "keep", [], "Lo que ya tienes es lo mejor para lo que pides")
    assert proposal["before_total_12m_eur"] == proposal["after_total_12m_eur"] == 1654.39
    assert proposal["difference_12m_eur"] == 0
    assert {seal["kind"] for seal in proposal["seals"]} == {"identity", "within_limits"}
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    assert "energy-keep" in script and "Lo que ya tiene es lo mejor para lo que pide" in script


def test_the_dashboard_goes_back_to_waiting_when_the_proposal_it_shows_is_discarded():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    handler = script.split('case "discarded":')[1].split("break;")[0]

    assert "state.proposal.id === ev.proposal_id" in handler
    assert "clearDashboard()" in handler
    # The same clean state as a reset, and as a page reload (the replay rebuilds from scratch).
    assert script.count("clearDashboard();") >= 3
    assert "Esperando a que el titular pida algo en su móvil" in (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")


def test_a_new_negotiation_clears_the_previous_one_but_not_its_own_understood_wishes():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    handler = script.split('case "negotiation":')[1].split("break;")[0]

    # Only once the previous goal got somewhere: the second "negotiation" of a text goal comes before any offer.
    assert "if (state.offers.length || state.proposal || state.authorized || state.error || state.unclear || !ev.service) clearDashboard();" in handler


def test_a_text_goal_starts_without_a_service_and_nothing_service_specific_breaks():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    handler = script.split('case "negotiation":')[1].split("break;")[0]
    header = script.split("function renderHeader")[1].split("\n}")[0]
    ids = script.split("function freshState")[1].split("\n}")[0]

    # A null service never overwrites the one already known, and a goal without service always opens a goal.
    assert "state.service = ev.service || state.service;" in handler and "!ev.service" in handler
    assert "service: null" in ids
    # The header is just the holder and the sentence, with a waiting line, until the service arrives.
    assert "Tu agente está leyendo lo que pides" in header and "SERVICE_LABEL[s.service]" in header
    assert "filter(Boolean)" in header and "El titular dice:" in header
    # Nothing keys off the service without a guard: the lookups tolerate null and the energy check is a plain comparison.
    assert 'state.service === "energy"' in script.split("function isEnergy")[1].split("\n}")[0]
    assert "limitChips(s.wishes)" in header and "if (!w) return \"\";" in script


def test_an_unclear_event_shows_the_message_in_the_request_and_the_how_log_in_the_warn_color():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")
    handler = script.split('case "unclear":')[1].split("break;")[0]
    header = script.split("function renderHeader")[1].split("\n}")[0]
    how = script.split("function renderHow")[1].split("\n}")[0]

    assert "state.started = true" in handler and "state.unclear = ev.message" in handler
    assert "unclear: null" in script.split("function freshState")[1].split("\n}")[0]   # a reset or a clear drops it
    assert 'class="unclear"' in header and "esc(s.unclear)" in header
    assert "sin negociación:" in how and "state.unclear" in how
    assert "var(--warn-c)" in style.split(".request .unclear")[1].split("}")[0]
    assert "li.bad" in style and "li.unclear" in style
    assert '"unclear", !!state.unclear' in script and "#app.unclear .rank { display: none; }" in style   # nothing to rank
    # The next negotiation clears it (see the clearing rule above).
    assert "state.unclear" in script.split('case "negotiation":')[1].split("break;")[0]


def test_the_unclear_demo_replays_a_text_goal_without_service_that_ends_in_unclear():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    replay = _replay("demo-events-unclear.json")
    events = [item["event"] for item in replay]
    times = [item["t"] for item in replay]

    assert 'n === "unclear"' in script and "demo-events-unclear.json" in script
    assert times == sorted(times) and events[0] == {"type": "reset"}
    assert [event["type"] for event in events] == ["reset", "negotiation", "tool_call", "step", "unclear"]
    negotiation = events[1]
    assert negotiation["service"] is None and negotiation["source"] == "text" and negotiation["text"] == "bájame la factura"
    assert negotiation["wishes"] is None and negotiation["summary"] is None
    assert events[2]["tool"] == "get_current_services"
    assert events[-1]["message"].startswith("No sé qué servicio quieres negociar.")
    assert not _events(replay, "offer") and not _events(replay, "proposal")


def _how_section() -> str:
    page = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
    return page.split('<section id="how"')[1].split("</section>")[0]


def test_the_how_it_works_section_exists_and_the_screen_events_switch_it():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")

    how = _how_section()
    assert "Cómo funciona" in how and "<svg" in how and "<script" not in how and "http" not in how
    assert "Tu agente negocia por ti con todas las compañías. Tú decides." in how
    for text in ("Tu móvil", "Tu agente", "El protocolo común", "El mercado", "Telefonía", "Luz", "Gas",
                 "Fuera de tus límites se excluye", "lo aplica el código del mercado, no el modelo",
                 "directo, sin tu agente"):
        assert text in how
    # The three principle cards are gone: the sheet is about what the model sees.
    for text in ("Tus límites son un mandato", "El modelo no hace cuentas", "Nada se contrata sin tu toque", "how-rules"):
        assert text not in how and text not in style
    assert "#app.how #how" in style

    screen = script.split('case "screen":')[1].split("break;")[0]
    assert 'ev.view === "how"' in screen and "setView(" in screen
    # The market state is kept: only a class changes; a reset brings the market back.
    assert 'classList.toggle("how"' in script.split("function setView")[1].split("\n}")[0]
    assert 'setView("market")' in script.split('case "reset":')[1].split("break;")[0]


def test_a_negotiation_keeps_the_how_view_when_it_is_showing_and_the_market_otherwise():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    handler = script.split('case "negotiation":')[1].split("break;")[0]

    assert 'if (!isHow()) setView("market");' in handler


def test_the_diagram_keeps_its_six_arrows_with_labels_and_technical_lines():
    how = _how_section()

    for number in range(1, 7):
        assert f'class="ar ar{number}" data-step="{number}"' in how
        assert f'class="lab lab{number}" data-step="{number}"' in how
    for technical in ("POST /api/goals", "propose · SSE al móvil", "POST /api/proposals/{id}/authorize",
                      "request_offers · MCP", "firmada · 24 h", "request_counteroffers"):
        assert technical in how


def test_the_sheet_is_just_the_diagram_and_what_the_model_sees():
    how = _how_section()
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")

    # The six-step list and the two boxes under the tools are gone, with their styles and their live highlight.
    for removed in ("how-steps", 'class="tc"', "<li data-step=", "Lo que le corrige", "Lo que no tiene", "m-cols", "m-box",
                    "Pedir un servicio distinto al de tu objetivo", "Ninguna herramienta para contratar ni firmar"):
        assert removed not in how and removed not in style, removed
    assert "how-steps" not in script
    # What stays: the diagram with its labels, the model's side with its live log, the live chip and the expandable agent.
    assert how.count('class="lab lab') == 6 and 'id="calls"' in how and 'id="how-live"' in how and 'id="agent-box"' in how


def test_what_the_model_sees_lists_the_five_tools_of_the_mcp_server():
    how = _how_section()
    model = how.split('id="model"')[1]

    assert "Lo que ve el modelo" in model
    assert "Solo estas cinco herramientas, por MCP. <b>Ninguna contrata ni firma.</b>" in model
    for signature in ("discover_companies()", "get_current_services()", "request_offers(service, wishes)",
                      "request_counteroffers()", "propose(why, offer_id | combination_id)"):
        assert f'<code class="sig">{signature}</code>' in model
    assert "Llamadas del agente" in model

    # The list in the page is the list of tools the server really has.
    listed = set(re.findall(r'<li data-tool="(\w+)">', model))
    with TestClient(create_app()) as client:
        registered = {tool.name for tool in asyncio.run(client.app.state.mcp.list_tools())}
    assert listed == registered and len(listed) == 5


def test_the_live_chip_of_how_it_works_shows_the_end_of_a_run_that_did_not_negotiate():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    page = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")

    end = script.split("function howEnd")[1].split("\n}")[0]
    assert '"Sin negociación"' in end.split("state.unclear")[1].split("\n")[0]
    assert '"Error"' in end.split("state.error")[1].split("\n")[0]
    # No step is current after the end, and the sheet is not "live" (nothing is dimmed or lit).
    assert "howEnd()" in script.split("function howTarget")[1].split("\n}")[0]
    how = script.split("function renderHow")[1].split("\n}")[0]
    assert "const live = started && !end" in how and 'toggle("live", live)' in how
    assert "advanceHow(live ? howTarget() : 0)" in how
    assert 'textContent = end || "En directo"' in how and 'toggle("ended", !!end)' in how
    assert '<span id="how-live-text">En directo</span>' in page
    assert "var(--warn-c)" in style.split(".live-chip.ended")[1].split("}")[0]
    # A reset or a new negotiation drops `unclear` and `error` with the rest of the state, so the chip is live again.
    fresh = script.split("function freshState")[1].split("\n}")[0]
    assert "unclear: null" in fresh and "error: null" in fresh
    # A demo can be seen on this view too: its own reset does not bring the market back (`?demo=unclear&view=how`).
    assert 'params.get("view") === "how"' in script.split("function demoHandle")[1].split("\n}")[0]
    assert script.count("demoHandle(e.event)") == 2


def test_the_dashboard_goes_live_from_the_tool_calls_and_the_feed():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    page = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")

    handler = script.split('case "tool_call":')[1].split("break;")[0]
    assert "state.tools.push(ev)" in handler and "started" not in handler  # it does not open the market view
    # The log clears with everything else: it lives in the state that a reset, a discard and a new negotiation replace.
    assert "tools: []" in script.split("function freshState")[1].split("\n}")[0]
    assert 'id="calls"' in page and 'id="how-live"' in page and "En directo" in page
    assert "Esperando llamadas del agente" in script
    for step, trigger in (("1", "state.started"), ("2", 'called("request_offers")'), ("3", "state.offers.length"),
                          ("4", 'called("request_counteroffers")'), ("5", "state.proposal"), ("6", "state.authorized")):
        assert trigger in script.split("function howTarget")[1].split("\n}")[0], step
    for state_class in (".todo", ".cur", ".tools li.hot", ".call-log li.bad", ".live-chip"):
        assert state_class in style
    # An error is shown in the warn color.
    assert "var(--warn-c)" in style.split(".call-log li.bad")[1].split("}")[0]


def test_the_how_demo_plays_a_live_negotiation_with_every_tool_and_one_error():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    replay = _replay("demo-events-how.json")
    calls = _events(replay, "tool_call")

    assert 'n === "how"' in script and "demo-events-how.json" in script
    assert replay[0]["event"] == {"type": "reset"} and replay[1]["event"] == {"type": "screen", "view": "how"}
    assert {call["tool"] for call in calls} == {
        "get_current_services", "request_offers", "request_counteroffers", "propose"}
    assert all(set(call) == {"type", "tool", "args", "result"} or set(call) == {"type", "tool", "args", "error"}
               for call in calls)
    assert any("error" in call for call in calls)
    assert [event["type"] for event in (item["event"] for item in replay) if event["type"] in ("negotiation", "proposal", "authorized")][-1] == "authorized"


def test_the_look_is_the_apps_material_3_azul_telefonica_palette():
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")
    page = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
    tokens = style.split(":root {")[1].split("}")[0]

    for color in ("#EEF1F8", "#FFFFFF", "#F5F6FB", "#EFF1F8", "#E8EBF4", "#0066FF", "#D9E4FF", "#001B44", "#DDE3F6",
                  "#131A2E", "#1A1C22", "#454853", "#757885", "#C6C9D6", "#1B7A3E", "#D6F2DD", "#04361A", "#FFE9C7",
                  "#4A2F00"):
        assert color in tokens, color
    assert "0 1px 2px rgb(20 30 60 / .10), 0 1px 4px 1px rgb(20 30 60 / .06)" in tokens
    assert '"Roboto Flex", Roboto, system-ui, sans-serif' in tokens
    assert '"Roboto Mono", Menlo, monospace' in tokens
    assert "fonts.googleapis.com" in page and "Roboto+Flex" in page and "Roboto+Mono" in page
    # The old Mística / On Air look and the ivory and terracotta one are gone.
    for old in ("On Air", "on_air", "#019DF4", "#0B2739", "#FAF9F5", "#C4623F", "Iowan"):
        assert old not in style
    assert not (DASHBOARD_DIR / "fonts").exists()


def test_the_how_it_works_look_is_scoped_and_fades_in_with_reduced_motion_respected():
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")
    how_style = style.split("/* ---------- how it works ----------")[1]

    # Every rule of the section is under #how (or #app.how / a keyframe / a media query), so the market keeps its look.
    for line in how_style.splitlines():
        if line and not line[0].isspace() and line.endswith("{"):
            assert line.startswith(("#how", "#app.how", "@keyframes", "@media")), line
    # One quick fade of about a second instead of the ordered animation of the six steps.
    assert "animation: how-fade 1s ease-out both" in how_style
    assert "--t" not in how_style and "how-draw" not in how_style and "how-rise" not in how_style
    assert "prefers-reduced-motion" in how_style
    # One 16:9 sheet, scaled to the window.
    assert "width: 1600px; height: 900px" in how_style
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    assert "SHEET_W = 1600, SHEET_H = 900" in script and "function fitHow" in script


def test_the_how_it_works_sheet_has_a_9_16_portrait_layout_that_the_scaling_code_picks_live():
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")
    how_style = style.split("/* ---------- how it works ----------")[1]
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")

    # The landscape sheet stays as it was; a media query on the window aspect ratio turns it into a 900 x 1600 sheet.
    assert "width: 1600px; height: 900px" in how_style
    portrait = how_style.split("@media (max-aspect-ratio: 1/1) {")[1].split("\n}\n")[0]
    assert "#how .sheet { width: 900px; height: 1600px;" in portrait
    # The pieces stack: one column for the diagram and the model. Both sides stay under #how.
    assert "#how .how-main { grid-template-columns: minmax(0, 1fr)" in portrait
    for line in portrait.splitlines():
        if line.strip():
            assert line.lstrip().startswith("#how"), line
    # The scaling code picks the design size with the same query, so the switch happens live on resize.
    assert 'matchMedia("(max-aspect-ratio: 1/1)")' in script
    assert "SHEET_W = 1600, SHEET_H = 900" in script and "SHEET_PORTRAIT_W = 900, SHEET_PORTRAIT_H = 1600" in script
    fit_how = script.split("function fitHow")[1].split("\n}")[0]
    assert "PORTRAIT.matches" in fit_how and "SHEET_PORTRAIT_W" in fit_how and "SHEET_W" in fit_how
    assert 'addEventListener("resize"' in script


def test_the_agent_box_opens_a_panel_with_what_the_agent_is_made_of():
    how = _how_section()
    box_start = how.split('id="agent-box"')[1]
    panel = how.split('id="agent-panel"')[1]

    # The box carries the affordance and is a real button for the keyboard.
    assert "Ver por dentro" in box_start.split("</g>")[0] + box_start.split("</g>")[1]
    assert 'role="button"' in box_start[:300] and 'aria-expanded="false"' in box_start[:400]
    # The panel is an overlay inside the sheet, closed at first, with a close control.
    assert how.index('id="sheet"') < how.index('id="agent-panel"')
    assert "hidden" in panel.split(">")[0]
    assert 'id="agent-close"' in panel and "Tu agente por dentro" in panel
    # The cards, in order, with the arrows between them.
    texts = ("Orquestador", "Python, dentro del servidor", "Un objetivo a la vez, con un tope de 150 s", "Guarda el mandato:",
             "los deseos del formulario son definitivos", "Reenvía cada paso al móvil (SSE) y cierra al llegar la propuesta",
             "Instrucciones", "la plantilla de su servicio, con tus deseos definitivos",
             "unas instrucciones generales; el agente elige el servicio y traduce la frase a deseos",
             "escribe una frase corta antes de cada acción",
             "OpenCode sin pantalla", "opencode run", "--standalone", "--format json", "--auto", "--archived",
             "Carpeta temporal vacía", "opencode.json", "Herramientas propias: todas apagadas", "shell", "ficheros",
             "búsqueda", "web", "subagentes", "MCP <code>negotiator</code>", "Modelo de IA", "cdo-ai/",
             "claude-cdo-gp-t-6-luna", "gateway del trabajo (plugin corporativo)", "NEGOTIATOR_MODEL",
             "Lector de salida", "un paso en el móvil (vuelve por el orquestador)", "fallo: el móvil lo muestra",
             "El modelo solo puede llamar a las herramientas MCP", "HTTP a 127.0.0.1:8080/mcp, el mismo proceso que el mercado",
             "El protocolo", "5 herramientas", "El mercado", "Excluye, firma, calcula y contrata solo con tu toque",
             "Lo que importa", "El mandato lo guarda el código, no el modelo")
    positions = [panel.index(text) for text in texts]
    assert positions == sorted(positions)
    assert "Una plantilla por servicio" not in panel  # free text has one general prompt
    for arrow in ("construye", "lanza", "una línea JSON por evento"):
        assert f'<span class="fl-t">{arrow}</span>' in panel
    for tool in ("discover_companies", "get_current_services", "request_offers", "request_counteroffers", "propose"):
        assert f"<code>{tool}</code>" in panel
    assert "\u2014" not in panel


def test_the_agent_panel_closes_with_its_button_a_click_outside_esc_a_reset_and_the_market_and_opens_from_the_url():
    script = (DASHBOARD_DIR / "dashboard.js").read_text(encoding="utf-8")
    style = (DASHBOARD_DIR / "dashboard.css").read_text(encoding="utf-8")

    assert 'els.agentClose.addEventListener("click", () => setAgentPanel(false))' in script
    assert 'els.agentBox.addEventListener("click", () => setAgentPanel(true))' in script
    assert 'e.key === "Escape"' in script and 'document.addEventListener("keydown"' in script
    outside = script.split('document.addEventListener("click"')[1].split("});")[0]
    assert '!e.target.closest(".ap-card")' in outside and "setAgentPanel(false)" in outside
    # A switch to the market (which a reset also does) closes it at once; the live mode is not touched by opening it.
    assert 'if (view !== "how") setAgentPanel(false, { instant: true });' in script.split("function setView")[1].split("\n}")[0]
    assert 'params.get("agent") === "open"' in script and "setAgentPanel(true" in script.split("function openAgentFromUrl")[1].split("\n}")[0]
    # About 300 ms, transform and opacity only, and no motion when the viewer asks for none.
    assert "AGENT_PANEL_MS = 300" in script and "transform .3s cubic-bezier" in style
    assert "prefers-reduced-motion" in script and "#how *, #how *::before { animation: none !important; transition: none !important; }" in style
    # It works in the portrait sheet too, and scales with the sheet because it lives inside it.
    portrait = style.split("@media (max-aspect-ratio: 1/1) {")[1].split("\n}\n")[0]
    assert "#how .ap-agent, #how .ap-out { grid-template-columns: minmax(0, 1fr); }" in portrait
    assert "#how .sheet { position: relative; }" in style


def test_the_demo_replays_are_what_the_market_records_today():
    """The replays are not edited by hand: `scripts/record_demo_events.py` plays each story on the real market with a
    scripted agent. A change to the market that moves a figure fails here until the replays are recorded again
    (`uv run python scripts/record_demo_events.py`), and then the pinned figures above show what moved."""
    script = Path(__file__).parent.parent / "scripts" / "record_demo_events.py"
    spec = importlib.util.spec_from_file_location("record_demo_events", script)
    recorder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recorder)

    for name, data in recorder.replays().items():
        assert (DASHBOARD_DIR / name).read_text(encoding="utf-8") == recorder.render(data), name
