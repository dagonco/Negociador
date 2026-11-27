"use strict";

/* Market dashboard. Passive: listens to /api/market/events (or replays a recorded demo with ?demo)
   and rebuilds the whole picture from the events, so replays after a reconnection are idempotent. */

const EVENTS_URL = "/api/market/events";
const MAX_RANK_ROWS = 4;
const APP_MAX_WIDTH = 1840;      // the market view uses the width of a full browser tab
const SHEET_W = 1600, SHEET_H = 900;   // "Cómo funciona" is one 16:9 sheet, scaled to the window
const SHEET_PORTRAIT_W = 900, SHEET_PORTRAIT_H = 1600;   // ...or a 9:16 one when the window is as tall as wide or taller (same query as the CSS)
const PORTRAIT = window.matchMedia("(max-aspect-ratio: 1/1)");
const AGENT_PANEL_MS = 300;     // "Tu agente por dentro" opens and closes in about this time (see dashboard.css)
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)");
const HOW_DWELL_MS = 900;        // a live step stays lit at least this long before the next one
const MAX_CALLS_SHOWN = 6;       // "Llamadas del agente"
const MAX_CALLS_KEPT = 60;
const REPLAY_QUIET_MS = 700;

const KIND_BADGE = { catalog: "Tarifa pública", acquisition: "Captación", retention: "Retención", pack: "Pack luz y gas" };
const KIND_SHORT = { catalog: "tarifa pública", acquisition: "captación", retention: "retención", pack: "pack luz y gas" };
const SERVICE_LABEL = { telecom: "Fibra, móvil y TV", electricity: "Electricidad", gas: "Gas natural", energy: "Luz y gas" };
const SUPPLY_LABEL = { electricity: "Luz", gas: "Gas" };
const NOW_LABEL = "Lo que tienes hoy";
const MAX_COMBO_ROWS = 5;

const $ = (id) => document.getElementById(id);
const els = {
  app: $("app"), request: $("request"), ticker: $("ticker"), tickerLabel: $("ticker-label"),
  tickerText: $("ticker-text"), ranking: $("ranking"), colA: $("col-a"), colB: $("col-b"), conn: $("conn"),
  rankTitle: $("rank-title"), rankToday: $("rank-today"), versus: $("versus"), keep: $("keep"),
  how: $("how"), sheet: $("sheet"), howLive: $("how-live"), howLiveText: $("how-live-text"), calls: $("calls"),
  agentBox: $("agent-box"), agentPanel: $("agent-panel"), agentClose: $("agent-close"),
};

/* ---------- formatting ---------- */

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function num(n, decimals) {
  const fixed = Math.abs(n).toFixed(decimals);
  const [int, dec] = fixed.split(".");
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return (n < 0 ? "-" : "") + grouped + (dec ? "," + dec : "");
}
const eur = (n) => num(n, 2) + " €";
const eurMonth = (n) => num(n, 2) + " €/mes";

function scheduleHtml(o) {
  const periods = o.monthly_schedule || [];
  if (!periods.length) return "";
  const last = periods.length - 1;
  const parts = periods.map((p, i) => {
    const price = o.monthly_is_estimate
      ? "<b>unos " + num(Math.round(p.monthly_eur), 0) + " €/mes</b>"
      : "<b>" + eurMonth(p.monthly_eur) + "</b>";
    if (periods.length === 1 && p.to_month === null) return '<span class="p">' + price + "</span>";
    if (i > 0 && i === last) return '<span class="p then">luego ' + price + "</span>";
    const span = p.from_month === p.to_month ? "mes " + p.from_month : "meses " + p.from_month + " a " + p.to_month;
    return '<span class="p">' + price + " " + span + "</span>";
  });
  return parts.join(", ");
}

function permanenceText(o) {
  const m = o.permanence_months || 0;
  return m === 0 ? "Sin permanencia" : "Permanencia de " + m + " meses";
}

function oneOffText(o) {
  if (o.one_off_note) return o.one_off_note;
  if (o.one_off_eur > 0) return "Pago único de " + eur(o.one_off_eur);
  return "Sin costes únicos";
}

/* ---------- state ---------- */

function freshState() {
  return {
    service: null, holder: null, source: null, text: null, summary: null, wishes: null,
    step: null, error: null,
    unclear: null,          // the agent did not negotiate: the message for the holder (see "unclear")
    companies: [],          // names in order of first appearance
    offers: [],             // Offer objects in arrival order (plus stubs for unknown excluded ids)
    noOffers: {},           // company -> reason
    excluded: {},           // offer_id -> reason
    declined: {},           // company -> reason
    combos: null,           // the latest "combinations" event (energy negotiations)
    proposal: null, authorized: null,
    tools: [],              // tool_call events of the agent, in order
    started: false,
  };
}
let state = freshState();

/* Back to the waiting state: after a reset, and when the holder leaves the proposal on screen. */
function clearDashboard() {
  resetDom();
  state = freshState();
  zoom = 1;
}

/* The page shows the market or the "Cómo funciona" explanation. Only the view changes: the market state is kept. */
function setView(view) {
  if (view !== "how") setAgentPanel(false, { instant: true });
  els.app.classList.toggle("how", view === "how");
  fit(true);
}
const isHow = () => els.app.classList.contains("how");

/* ---------- "Tu agente por dentro" ---------- */

/* The "Tu agente" box of the diagram opens a panel over the sheet (an overlay inside it, so it scales with it). It closes with
   its button, a click outside, Esc, a reset or a switch to the market. The live mode keeps updating underneath. */
let agentOpen = false;
let agentTimer = null;
function setAgentPanel(open, opts) {
  if (open === agentOpen) return;
  const o = opts || {};
  const panel = els.agentPanel;
  agentOpen = open;
  clearTimeout(agentTimer);
  els.agentBox.setAttribute("aria-expanded", String(open));
  if (open) {
    panel.hidden = false;
    void panel.offsetWidth;   // the transition starts from the hidden look
    panel.classList.add("open");
    if (o.focus !== false) els.agentClose.focus({ preventScroll: true });
    return;
  }
  panel.classList.remove("open");
  const hide = () => { panel.hidden = true; };
  if (o.instant || REDUCED_MOTION.matches) hide(); else agentTimer = setTimeout(hide, AGENT_PANEL_MS);
  if (o.focus !== false && !o.instant) els.agentBox.focus({ preventScroll: true });
}

els.agentBox.addEventListener("click", () => setAgentPanel(true));
els.agentBox.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setAgentPanel(true); }
});
els.agentClose.addEventListener("click", () => setAgentPanel(false));
// A click anywhere but on the panel's card closes it (the dimmed rest of the sheet and the window around it).
document.addEventListener("click", (e) => {
  if (agentOpen && !e.target.closest(".ap-card") && !e.target.closest("#agent-box")) setAgentPanel(false);
});
document.addEventListener("keydown", (e) => {
  if (agentOpen && e.key === "Escape") setAgentPanel(false);
});

function addCompany(name) {
  if (name && !state.companies.includes(name)) state.companies.push(name);
}

function handle(ev) {
  switch (ev && ev.type) {
    case "reset":
      clearDashboard();
      setView("market");
      break;
    case "screen":
      setView(ev.view === "how" ? "how" : "market");
      break;
    case "discarded":
      if (state.proposal && state.proposal.id === ev.proposal_id) clearDashboard();
      break;
    case "negotiation":
      // The holder opened "Cómo funciona" before asking: stay there, it goes live. Otherwise the market.
      if (!isHow()) setView("market");
      // A new goal after another one that got somewhere (or that ended in "unclear"). In text mode the second
      // "negotiation" (the understood wishes) comes before any offer, so it does not clear its own goal. The first
      // one of a text goal has no service yet: it always opens a goal, so it clears whatever was there.
      if (state.offers.length || state.proposal || state.authorized || state.error || state.unclear || !ev.service) clearDashboard();
      state.started = true;
      state.service = ev.service || state.service;
      state.holder = ev.holder || state.holder;
      state.source = ev.source || state.source;
      state.text = ev.text != null ? ev.text : state.text;
      if (ev.wishes) state.wishes = ev.wishes;
      if (ev.summary) state.summary = ev.summary;
      break;
    case "unclear":
      // The agent did not negotiate (no service named, or two). No offers or proposal follow.
      state.started = true;
      state.unclear = ev.message || "No sé qué servicio quieres negociar.";
      break;
    case "step":
      state.started = true;
      state.step = ev.text;
      break;
    case "offer": {
      state.started = true;
      const o = ev.offer;
      if (!o) break;
      if (!o.id) o.id = o.company + "|" + o.kind + "|" + state.offers.length;
      o.round = ev.round || "first";
      const i = state.offers.findIndex((x) => x.id === o.id);
      if (i >= 0) state.offers[i] = o; else state.offers.push(o);
      addCompany(o.company);
      break;
    }
    case "no_offer":
      state.started = true;
      state.noOffers[ev.company] = ev.reason;
      addCompany(ev.company);
      break;
    case "excluded":
      state.started = true;
      state.excluded[ev.offer_id] = ev.reason;
      addCompany(ev.company);
      if (!state.offers.some((x) => x.id === ev.offer_id)) {
        state.offers.push({
          id: ev.offer_id, company: ev.company, kind: "stub", stub: true, service: ev.service || null, pack: ev.pack || null,
        });
      }
      break;
    case "combinations":
      state.started = true;
      state.combos = ev;
      break;
    case "counter_declined":
      state.started = true;
      state.declined[ev.company] = ev.reason;
      addCompany(ev.company);
      break;
    case "proposal":
      state.started = true;
      state.proposal = ev.proposal;
      changesOf(ev.proposal).forEach((c) => { if (c.after) addCompany(c.after.company); });
      break;
    case "authorized":
      state.started = true;
      state.authorized = ev;
      break;
    case "error":
      state.started = true;
      state.error = ev.message || "Ha habido un error.";
      break;
    case "tool_call":
      // Only the "Cómo funciona" view shows it; it does not start the market view by itself.
      state.tools.push(ev);
      if (state.tools.length > MAX_CALLS_KEPT) state.tools.shift();
      break;
    default:
      return;
  }
  scheduleRender();
}

/* ---------- derived ---------- */

function isValid(o) { return !o.stub && !(o.id in state.excluded); }

function rankedOffers() {
  return state.offers.filter(isValid)
    .map((o, i) => ({ o, i }))
    .sort((a, b) => (a.o.total_12m_eur - b.o.total_12m_eur) || (a.i - b.i))
    .map((x) => x.o);
}

/* A proposal carries one or two changes (v3). Anything still shaped as before/after is read as one change. */
function changesOf(p) {
  if (!p) return [];
  if (Array.isArray(p.changes)) return p.changes;
  return p.after ? [{ service: p.service, before: p.before, after: p.after, difference_12m_eur: p.difference_12m_eur }] : [];
}

/* ids of the offers the proposal puts on the phone (one per change) */
function winnerIds() {
  const ids = new Set();
  changesOf(state.proposal).forEach((c) => {
    const a = c.after;
    if (!a) return;
    if (a.id && state.offers.some((o) => o.id === a.id)) { ids.add(a.id); return; }
    const m = state.offers.find((o) => o.company === a.company && o.kind === a.kind && (!a.service || o.service === a.service));
    if (m) ids.add(m.id);
  });
  return ids;
}

function isEnergy() {
  return state.service === "energy" || !!state.combos || state.offers.some((o) => o.pack);
}

function combosList() { return state.combos && state.combos.combinations ? state.combos.combinations : []; }
const partIds = (c) => (c.parts || []).map((p) => p.offer_id);

/* the combination the proposal is about: by title, then by the offers it contains */
function winnerCombo() {
  const p = state.proposal;
  if (!p) return null;
  const list = combosList();
  const byTitle = p.title && list.find((c) => c.title === p.title);
  if (byTitle) return byTitle;
  const ids = changesOf(p).map((c) => c.after && c.after.id).filter(Boolean);
  if (!ids.length) return null;
  return list.find((c) => ids.every((id) => partIds(c).includes(id))) || null;
}

/* the holder's best option is what they already have: nothing to change, nothing to authorize */
function isKeep() { return !!state.proposal && state.proposal.kind === "keep"; }

function currentCompany() {
  const first = changesOf(state.proposal)[0];
  if (first && first.before) return first.before.company;
  const now = state.offers.find((o) => o.current);
  if (now) return now.company;
  const r = state.offers.find((o) => o.kind === "retention");
  if (r) return r.company;
  const d = Object.keys(state.declined)[0];
  return d || null;
}

/* ---------- rendering ---------- */

const animate = () => !document.body.classList.contains("replay");

let renderQueued = false;
function scheduleRender() {
  if (renderQueued) return;
  renderQueued = true;
  requestAnimationFrame(() => { renderQueued = false; render(); });
}

function setHtml(el, html) {
  if (el.__html !== html) { el.innerHTML = html; el.__html = html; }
}
function setClass(el, cls) {
  if (el.__cls !== cls) { el.className = cls; el.__cls = cls; }
}

function render() {
  els.app.classList.toggle("idle", !state.started);
  els.app.classList.toggle("unclear", !!state.unclear);   // nothing to rank: the message is the whole answer
  renderHow();
  if (!state.started) return;
  renderHeader();
  renderTicker();
  renderKeep();
  renderVersus();
  renderRanking();
  renderCompanies();
  fit();
}

/* Nobody scrolls during the demo: shrink everything if the content is taller than the window.
   The zoom only ever decreases within a negotiation, so the picture does not jump around.
   "Cómo funciona" is a fixed sheet instead (16:9, or 9:16 in a portrait window): it scales up or down to the window. */
const LIVE = $("live");
let zoom = 1;
function fit(reset) {
  els.app.style.zoom = 1;
  if (isHow()) {
    els.app.style.maxWidth = "";
    fitHow();
    return;
  }
  if (reset) zoom = 1;
  els.app.style.maxWidth = APP_MAX_WIDTH + "px";
  const need = LIVE.offsetHeight + 28;
  const z = Math.max(0.6, Math.min(1, window.innerHeight / need));
  if (z < zoom) zoom = z;
  els.app.style.zoom = zoom;
  els.app.style.maxWidth = (APP_MAX_WIDTH / zoom) + "px";
}

function fitHow() {
  const w = PORTRAIT.matches ? SHEET_PORTRAIT_W : SHEET_W;
  const h = PORTRAIT.matches ? SHEET_PORTRAIT_H : SHEET_H;
  els.sheet.style.zoom = Math.min(window.innerWidth / w, window.innerHeight / h);
}
window.addEventListener("resize", () => { fit(true); scheduleRender(); });

function limitChips(w) {
  if (!w) return "";
  const chips = [];
  const perm = w.max_permanence_months;
  if (perm === 0) chips.push("Sin permanencia");
  else if (typeof perm === "number" && perm < 24) chips.push("Permanencia máxima: " + perm + " meses");
  if (typeof w.max_monthly_eur === "number") chips.push("Máximo " + eur(w.max_monthly_eur) + " al mes");
  if (w.renewable_only) chips.push("Solo energía renovable");
  if (w.accept_indexed === true) chips.push("Acepta precio indexado o regulado");
  const body = chips.length
    ? chips.map((c) => '<span class="chip">' + esc(c) + "</span>").join("")
    : '<span class="chip">Sin límites de permanencia ni de precio</span>';
  return '<div class="limits">Límites del titular: ' + body + "</div>";
}

function renderHeader() {
  const s = state;
  // A text goal has no service until the agent asks for offers: the header is just the holder and the sentence.
  const who = [s.holder, SERVICE_LABEL[s.service]].filter(Boolean).map(esc).join(" · ");
  let html = '<span class="who">' + who + "</span>";
  if (s.summary) html += '<span class="summary">Pide: <b>' + esc(s.summary) + "</b></span>";
  else if (!s.unclear) {
    html += s.service
      ? '<span class="summary">Entendiendo lo que pide…</span>'
      : '<span class="summary reading">Tu agente está leyendo lo que pides</span>';
  }
  if (s.source === "text" && s.text) {
    html += '<div class="said"><b>El titular dice:</b> «' + esc(s.text) + "»</div>";
  }
  if (s.unclear) html += '<div class="unclear" role="status"><b>No he negociado nada</b><span>' + esc(s.unclear) + "</span></div>";
  html += limitChips(s.wishes);
  setHtml(els.request, html);
}

function renderTicker() {
  const s = state;
  let cls = "ticker", label = "El agente", text = s.step || "Preparando la negociación…";
  if (s.error) {
    cls += " error"; label = "Error"; text = s.error;
  } else if (s.authorized) {
    cls += " done";
    const co = s.authorized.company || proposalCompanies(s.proposal);
    label = "Contratado"; text = co ? "El titular ha firmado con " + co : "El titular ha firmado";
  } else if (isKeep()) {
    cls += " sent";
    label = "Propuesta enviada al móvil";
    text = "Lo que ya tiene es lo mejor para lo que pide";
  } else if (changesOf(s.proposal).length) {
    cls += " sent";
    const p = s.proposal;
    label = "Propuesta enviada al móvil";
    if (changesOf(p).length > 1) {
      text = (p.title || proposalCompanies(p)) + ": " + monthlyText(p.after_monthly_eur, p.monthly_is_estimate) + " entre luz y gas";
    } else {
      const a = changesOf(p)[0].after;
      text = a.company + ": " + plain(scheduleHtml(a));
    }
  }
  setClass(els.ticker, cls);
  if (els.tickerLabel.textContent !== label) els.tickerLabel.textContent = label;
  if (els.tickerText.textContent !== text) {
    els.tickerText.textContent = text;
    els.tickerText.classList.remove("pop");
    if (animate()) {
      void els.tickerText.offsetWidth;
      els.tickerText.classList.add("pop");
    }
  }
}

function plain(html) { return html.replace(/<[^>]+>/g, ""); }

function monthlyText(n, estimate) {
  return estimate ? "unos " + num(Math.round(n), 0) + " €/mes" : eurMonth(n);
}

function proposalCompanies(p) {
  const names = [];
  changesOf(p).forEach((c) => { if (c.after && !names.includes(c.after.company)) names.push(c.after.company); });
  return names.join(" y ");
}

function nowBadge(current) {
  return current ? '<span class="kbadge now">' + NOW_LABEL + "</span>" : "";
}

function rowHtml(o, i, max) {
  const width = Math.max(30, Math.round((o.total_12m_eur / max) * 100));
  return '<div class="bar" style="width:' + width + '%"></div>' +
    '<span class="pos">' + (i + 1) + "</span>" +
    '<span class="name"><b>' + esc(o.company) + "</b><span>" + esc(KIND_SHORT[o.kind] || o.kind) + "</span>" + nowBadge(o.current) + "</span>" +
    '<span class="tot">' + eur(o.total_12m_eur) + "</span>";
}

const rankRows = new Map();

/* Makes the ranking list show `items` ({key, cls, html}) in order, keeping the elements that stay (no re-animation),
   then an optional "more" line and a placeholder when empty. */
function syncRanking(items, moreText, emptyText) {
  const keep = new Set();
  const order = [];
  let ph = els.ranking.querySelector(".rank-empty");
  if (!items.length) {
    if (!ph) {
      ph = document.createElement("li");
      ph.className = "rank-empty";
      els.ranking.appendChild(ph);
    }
    ph.textContent = emptyText;
  } else if (ph) ph.remove();

  items.forEach((it) => {
    keep.add(it.key);
    let el = rankRows.get(it.key);
    if (!el) {
      el = document.createElement("li");
      el.__anim = animate();
      rankRows.set(it.key, el);
    }
    el.className = it.cls + (el.__anim ? " enter" : "");
    setHtml(el, it.html);
    order.push(el);
  });
  for (const [key, el] of rankRows) {
    if (!keep.has(key)) { el.remove(); rankRows.delete(key); }
  }
  let more = els.ranking.querySelector(".more");
  if (moreText) {
    if (!more) { more = document.createElement("li"); more.className = "rrow more"; }
    more.textContent = moreText;
    order.push(more);
  } else if (more) more.remove();

  // keep DOM order equal to rank order
  ph = els.ranking.querySelector(".rank-empty");
  let ref = ph ? ph.nextSibling : els.ranking.firstChild;
  order.forEach((el) => {
    if (el !== ref) els.ranking.insertBefore(el, ref); else ref = ref.nextSibling;
  });
}

function renderRanking() {
  const energy = isEnergy();
  els.ranking.classList.toggle("combos", energy);
  const title = energy ? "Clasificación de combinaciones por coste el primer año" : "Clasificación por coste el primer año";
  if (els.rankTitle.textContent !== title) els.rankTitle.textContent = title;
  if (energy) renderComboRanking(); else renderOfferRanking();
}

function renderOfferRanking() {
  setHtml(els.rankToday, "");
  const ranked = rankedOffers();
  const shown = ranked.slice(0, MAX_RANK_ROWS);
  const hidden = ranked.length - shown.length;
  const max = ranked.length ? Math.max.apply(null, ranked.map((o) => o.total_12m_eur)) : 1;
  const win = winnerIds();
  const done = !!state.authorized;
  const items = shown.map((o, i) => {
    let cls = "rrow";
    if (win.has(o.id)) cls += done ? " contracted" : " winner";
    else if (i === 0 && !win.size) cls += " leader";
    if (o.current) cls += " current";
    return { key: o.id, cls, html: rowHtml(o, i, max) };
  });
  syncRanking(items, hidden > 0 ? "y " + hidden + (hidden === 1 ? " oferta más" : " ofertas más") : "",
    "Todavía no hay ofertas firmes que comparar.");
}

/* ---------- energy: combinations ---------- */

const SUPPLY_TAG = (service) => '<i class="svc ' + esc(service) + '">' + esc(SUPPLY_LABEL[service] || service) + "</i>";

function gapText(c) {
  return c.behind_best_eur > 0 ? "+" + eur(c.behind_best_eur) + " sobre la mejor" : "La más barata";
}

function savingText(c) {
  const d = c.difference_12m_eur;
  if (d == null) return "";
  if (d === 0) return "Igual que hoy";
  return eur(Math.abs(d)) + (d < 0 ? " menos que hoy" : " más que hoy");
}

function comboHtml(c, est) {
  const parts = (c.parts || []).map((p) =>
    '<span class="part">' + SUPPLY_TAG(p.service) + "<b>" + esc(p.company) + "</b><em>" +
    esc(monthlyText(p.monthly_eur, est)) + "</em></span>").join("");
  return '<span class="pos">' + c.rank + "</span>" +
    '<div class="cmain"><div class="chead"><b class="ctitle">' + esc(c.title) + '</b><span class="kbadge ' + esc(c.kind) + '">' +
    esc(c.kind_label || c.kind) + "</span>" + nowBadge(c.current) + "</div>" +
    '<div class="parts">' + parts + "</div></div>" +
    '<div class="cnum"><b>' + eur(c.total_12m_eur) + "</b><small>" + esc(monthlyText(c.monthly_eur, est)) + " · el primer año</small>" +
    '<small class="gap' + (c.behind_best_eur > 0 ? "" : " best") + '">' + esc(gapText(c)) + "</small></div>";
}

function renderComboRanking() {
  const ev = state.combos;
  const list = combosList().slice().sort((a, b) => a.rank - b.rank);
  const shown = list.slice(0, MAX_COMBO_ROWS);
  const hidden = list.length - shown.length;
  const win = winnerCombo();
  const done = !!state.authorized;
  const items = shown.map((c) => {
    let cls = "rrow crow";
    if (win && win.title === c.title) cls += done ? " contracted" : " winner";
    else if (!win && c.rank === 1) cls += " leader";
    if (c.current) cls += " current";
    return { key: "c|" + c.title, cls, html: comboHtml(c, c.monthly_is_estimate) };
  });
  syncRanking(items, hidden > 0 ? "y " + hidden + (hidden === 1 ? " combinación más" : " combinaciones más") : "",
    "Todavía no hay combinaciones de luz y gas que comparar.");
  setHtml(els.rankToday, ev && ev.today_total_12m_eur != null
    ? "Hoy pagas <b>" + eur(ev.today_total_12m_eur) + "</b> al año" +
      (ev.today_monthly_eur != null ? " (unos " + num(Math.round(ev.today_monthly_eur), 0) + " €/mes)" : "")
    : "");
}

/* banner: what the holder has is already the best (a keep proposal) */
function renderKeep() {
  const p = state.proposal;
  els.keep.hidden = !isKeep();
  if (!isKeep()) { setHtml(els.keep, ""); return; }
  setHtml(els.keep,
    "<b>Lo que ya tiene es lo mejor para lo que pide</b>" +
    "<span>Hoy paga <b>" + eur(p.before_total_12m_eur) + "</b> al año (" +
    esc(monthlyText(p.before_monthly_eur, p.monthly_is_estimate)) + "). No hay nada que cambiar.</span>");
}

/* banner: best pack against best split, with the sentence the market wrote */
function versusSide(c, cls, label, best) {
  if (!c) {
    return '<div class="vs-side ' + cls + ' none"><small>' + label + "</small><b>Ningún pack cumple tus límites</b></div>";
  }
  return '<div class="vs-side ' + cls + (best ? " best" : "") + '"><small>' + label + "</small><b>" + esc(c.title) + "</b>" +
    "<span>" + eur(c.total_12m_eur) + "<small> el primer año</small></span></div>";
}

function renderVersus() {
  const ev = state.combos;
  const show = isEnergy() && !!ev && !!ev.contrast;
  els.versus.hidden = !show;
  if (!show) { setHtml(els.versus, ""); return; }
  const list = combosList();
  const pack = list.find((c) => c.id === ev.best_pack_id) || null;
  const split = list.find((c) => c.id === ev.best_split_id) || null;
  const packWins = !!pack && (!split || pack.rank < split.rank);
  const splitWins = !!split && (!pack || split.rank < pack.rank);
  setHtml(els.versus,
    '<div class="vs-row">' + versusSide(pack, "pack", "Mejor pack", packWins) + '<span class="vs-mid">frente a</span>' +
    versusSide(split, "split", "Mejor por separado", splitWins) + "</div>" +
    '<div class="vs-contrast">' + esc(ev.contrast) + "</div>");
}

/* companies */
const companyEls = new Map();   // name -> { root, head, offers, body, offerEls: Map }

function ensureCompany(name, index) {
  let c = companyEls.get(name);
  if (c) return c;
  const root = document.createElement("article");
  root.className = "co";
  root.__anim = animate();
  root.innerHTML = '<div class="co-head"></div><div class="co-offers"></div><div class="co-extra"></div>';
  c = {
    root, head: root.children[0], offers: root.children[1], extra: root.children[2], offerEls: new Map(),
    groups: new Map(), energy: false,
  };
  companyEls.set(name, c);
  // Energy negotiations have very uneven companies: they are placed once filled (see renderCompanies).
  if (!isEnergy()) (index % 2 === 0 ? els.colA : els.colB).appendChild(root);
  return c;
}

function offerHtml(o, ctx) {
  if (o.stub) {
    return '<div class="row1"><span class="badge">Oferta</span></div>' +
      '<div class="exc">Fuera de tus límites: ' + esc(ctx.excludedReason) + "</div>";
  }
  const flag = ctx.contracted ? '<span class="flag">Contratado</span>'
    : ctx.winner ? '<span class="flag">Propuesta enviada al móvil</span>'
    : o.current ? '<span class="flag now">' + NOW_LABEL + "</span>" : "";
  const badge = KIND_BADGE[o.kind] || o.kind_label || "Oferta";
  const seal = !ctx.excludedReason && o.signature
    ? '<span class="seal" title="Firma: ' + esc(o.signature) + '">Firmada</span>' : "";
  let h = flag +
    '<div class="row1" title="' + esc(o.plan || "") + '"><div class="id"><span class="badge ' + esc(o.kind) + '">' + esc(badge) + "</span>" +
    seal + "</div>" +
    '<div class="total"><b>' + eur(o.total_12m_eur) + "</b><small>el primer año</small></div></div>" +
    (o.plan ? '<div class="plan">' + esc(o.plan) + "</div>" : "") +
    '<div class="sched">' + scheduleHtml(o) + "</div>" +
    '<div class="facts"><b>' + esc(permanenceText(o)) + "</b> · " + esc(oneOffText(o)) + "</div>";
  if (ctx.excludedReason) {
    h += '<div class="exc">Fuera de tus límites: ' + esc(ctx.excludedReason) + "</div>";
  }
  return h;
}

/* energy negotiations: compact rows, grouped by supply (Luz, Gas) and by pack */

function energyRowHtml(o, ctx) {
  if (o.stub) return '<div class="o1"><span class="o-plan">Oferta sin detalle</span></div>' +
    (ctx.showReason ? '<div class="exc">' + esc(ctx.excludedReason) + "</div>" : "");
  const tag = ctx.inPack ? SUPPLY_TAG(o.service) : "";
  const now = o.current ? '<span class="o-now">' + NOW_LABEL + "</span>" : "";
  const perm = o.permanence_months > 0 ? '<span class="o-perm">' + esc(o.permanence_months + " meses") + "</span>" : "";
  const scheduled = (o.monthly_schedule || [])[0];
  const mo = scheduled ? monthlyText(scheduled.monthly_eur, o.monthly_is_estimate) : "";
  return '<div class="o1"><span class="o-name">' + tag + '<span class="o-plan">' + esc(o.plan || "") + "</span>" + now + perm + "</span>" +
    '<span class="o-mo">' + esc(mo) + '</span><b class="o-tot">' + eur(o.total_12m_eur) + "</b></div>" +
    (ctx.showReason ? '<div class="exc">' + esc(ctx.excludedReason) + "</div>" : "");
}

function groupKey(o) {
  if (o.pack && o.pack.id) return "pack:" + o.pack.id;
  return o.service === "electricity" || o.service === "gas" ? o.service : "other";
}
const GROUP_ORDER = { electricity: 0, gas: 1, other: 9 };

function packTotal(offers) {
  const ids = offers.map((o) => o.id);
  const c = combosList().find((x) => partIds(x).length && partIds(x).every((id) => ids.includes(id)));
  return c ? c.total_12m_eur : null;
}

function ensureGroup(c, key) {
  let g = c.groups.get(key);
  if (g) return g;
  const root = document.createElement("div");
  root.innerHTML = '<div class="g-head"></div><div class="g-rows"></div>';
  g = { root, head: root.children[0], rows: root.children[1], rowEls: new Map(), key };
  c.groups.set(key, g);
  c.offers.appendChild(root);
  return g;
}

function renderEnergyOffers(c, offers, ctx) {
  const buckets = new Map();
  offers.forEach((o) => {
    const k = groupKey(o);
    if (!buckets.has(k)) buckets.set(k, []);
    buckets.get(k).push(o);
  });
  const keys = Array.from(buckets.keys()).sort((a, b) => {
    const ra = a.startsWith("pack:") ? 2 : GROUP_ORDER[a];
    const rb = b.startsWith("pack:") ? 2 : GROUP_ORDER[b];
    return ra - rb;
  });
  const order = [];
  keys.forEach((key) => {
    const list = buckets.get(key);
    const g = ensureGroup(c, key);
    const isPack = key.startsWith("pack:");
    const allExcluded = list.every((o) => state.excluded[o.id]);
    const sameReason = allExcluded && list.every((o) => state.excluded[o.id] === state.excluded[list[0].id]);
    const hasWin = list.some((o) => ctx.win.has(o.id));
    let gcls = "grp" + (isPack ? " pack" : "") + (allExcluded && isPack ? " excluded" : "");
    if (isPack && hasWin) gcls += ctx.done ? " contracted" : " winner";
    setClass(g.root, gcls);

    let head;
    if (isPack) {
      const first = list[0];
      const note = (first.highlights || []).find((h) => h.label === "Pack");
      const badge = first.kind === "retention" ? "Retención" : "Pack luz y gas";
      const total = packTotal(list);
      head = '<div class="g-line"><span class="g-title"><span class="g-badge">' + esc(badge) + "</span>" +
        '<span class="g-note">' + esc(note ? note.value : first.pack.name) + "</span></span>" +
        (total != null && !allExcluded ? '<b class="g-tot">' + eur(total) + "<small> el primer año</small></b>" : "") + "</div>";
    } else {
      head = key === "other" ? "" : '<div class="g-line"><span class="g-title">' + SUPPLY_TAG(key) + "</span></div>";
    }
    if (isPack && sameReason) head += '<div class="exc">Fuera de tus límites: ' + esc(state.excluded[list[0].id]) + "</div>";
    setHtml(g.head, head);

    const seen = new Set();
    list.forEach((o) => {
      seen.add(o.id);
      let el = g.rowEls.get(o.id);
      if (!el) {
        el = document.createElement("div");
        g.rowEls.set(o.id, el);
        g.rows.appendChild(el);
        el.__anim = animate();
      }
      const exc = state.excluded[o.id];
      const winner = ctx.win.has(o.id);
      let ocls = "orow";
      if (exc) ocls += " excluded";
      else if (winner) ocls += ctx.done ? " contracted" : " winner";
      else if (ctx.lead.has(o.id)) ocls += " leader";
      if (o.current) ocls += " current";
      setClass(el, ocls + (el.__anim ? " enter" : ""));
      const showReason = !!exc && !(isPack && sameReason);
      setHtml(el, energyRowHtml(o, { inPack: isPack, excludedReason: exc, showReason }));
    });
    for (const [id, el] of g.rowEls) {
      if (!seen.has(id)) { el.remove(); g.rowEls.delete(id); }
    }
    order.push(g);
  });
  for (const [key, g] of c.groups) {
    if (!buckets.has(key)) { g.root.remove(); c.groups.delete(key); }
  }
  let ref = c.offers.firstChild;
  order.forEach((g) => {
    if (g.root !== ref) c.offers.insertBefore(g.root, ref); else ref = ref.nextSibling;
  });
}

function renderCompanies() {
  const win = winnerIds();
  const done = !!state.authorized;
  const ranked = rankedOffers();
  const energy = isEnergy();
  const leaderId = !win.size && !energy && ranked.length ? ranked[0].id : null;
  const top = !win.size && energy ? combosList().find((c) => c.rank === 1) : null;
  const lead = new Set(top ? partIds(top) : []);
  const current = currentCompany();

  state.companies.forEach((name, idx) => {
    const c = ensureCompany(name, idx);
    const offers = state.offers.filter((o) => o.company === name);
    const onlyNo = offers.length === 0 && name in state.noOffers;
    const hasWin = offers.some((o) => win.has(o.id));

    if (c.energy !== energy) {
      c.energy = energy;
      c.offerEls.clear();
      c.groups.clear();
      c.offers.innerHTML = "";
    }

    let cls = "co";
    if (onlyNo) cls += " nooffer";
    if (energy) cls += " energy";
    if (hasWin) cls += done ? " has-contracted" : " has-winner";
    setClass(c.root, cls + (c.root.__anim ? " enter" : ""));

    let tag = "";
    if (hasWin) tag = done ? "Contratado" : "Propuesta enviada al móvil";
    else if (name === current || offers.some((o) => o.current)) tag = "Tu compañía actual";
    setHtml(c.head, '<span class="co-name">' + esc(name) + '</span><span class="co-tag">' + esc(tag) + "</span>");

    if (energy) {
      renderEnergyOffers(c, offers, { win, done, lead });
    } else {
      const seen = new Set();
      offers.forEach((o) => {
        seen.add(o.id);
        let el = c.offerEls.get(o.id);
        if (!el) {
          el = document.createElement("div");
          c.offerEls.set(o.id, el);
          c.offers.appendChild(el);
          el.__anim = animate();
        }
        const exc = state.excluded[o.id];
        const winner = win.has(o.id);
        let ocls = "offer";
        if (exc) ocls += " excluded";
        else if (winner) ocls += done ? " contracted" : " winner";
        else if (o.id === leaderId) ocls += " leader";
        if (o.current) ocls += " current";
        if (el.__anim) ocls += " enter";
        setClass(el, ocls);
        setHtml(el, offerHtml(o, { excludedReason: exc, winner, contracted: winner && done }));
      });
      for (const [id, el] of c.offerEls) {
        if (!seen.has(id)) { el.remove(); c.offerEls.delete(id); }
      }
      // order by arrival (already) so DOM stays stable
    }

    if (!c.root.parentNode) {
      // the shorter column takes it, so both end up about as tall
      (els.colA.offsetHeight <= els.colB.offsetHeight ? els.colA : els.colB).appendChild(c.root);
    }

    let extra = "";
    if (onlyNo) {
      extra += '<div class="why"><b>No puede ofrecer:</b> ' + esc(state.noOffers[name]) + "</div>";
    }
    if (state.declined[name]) {
      extra += '<div class="note"><b>No mejora la oferta.</b> ' + esc(state.declined[name]) + "</div>";
    }
    setHtml(c.extra, extra);
  });
}

function resetDom() {
  howShown = 0;
  rankRows.clear();
  companyEls.clear();
  els.ranking.innerHTML = "";
  els.versus.hidden = true;
  els.versus.__html = null;
  els.keep.hidden = true;
  els.keep.__html = null;
  els.rankToday.__html = null;
  els.colA.innerHTML = "";
  els.colB.innerHTML = "";
}

/* ---------- "Cómo funciona": live mode ---------- */

/* The step of the diagram the negotiation has reached, from what the feed has said so far:
   1 goal posted, 2 request_offers, 3 offers arrived, 4 request_counteroffers, 5 proposal, 6 authorized.
   0 when there is none: nothing started, or the run ended in "unclear" or "error" (no step is current any more). */
function howTarget() {
  if (!state.started || howEnd()) return 0;
  const called = (tool) => state.tools.some((t) => t.tool === tool);
  if (state.authorized) return 6;
  if (state.proposal) return 5;
  if (called("request_counteroffers")) return 4;
  if (state.offers.length || Object.keys(state.noOffers).length || state.combos) return 3;
  if (called("request_offers")) return 2;
  return 1;
}

/* The terminal state of a run that did not get to a proposal, for the chip of "Cómo funciona": null while it is live. */
function howEnd() {
  if (state.unclear) return "Sin negociación";
  if (state.error) return "Error";
  return null;
}

/* The step shown goes up one at a time, each lit for a moment, because the market answers a tool call in the same
   instant (steps 2 and 3 would be one flash). A replay after a reload, or a clear, jumps straight to the target. */
let howShown = 0;
let howTimer = null;
function advanceHow(target) {
  if (target <= howShown || !animate()) { howShown = target; return; }
  if (howTimer) return;
  howShown += 1;
  if (howShown < target) {
    howTimer = setTimeout(() => { howTimer = null; scheduleRender(); }, HOW_DWELL_MS);
  }
}

function toolArgsText(args) {
  const parts = [];
  Object.keys(args || {}).forEach((name) => {
    const v = args[name];
    if (name === "wishes") parts.push((v || []).length + (v.length === 1 ? " deseo" : " deseos"));
    else if (name === "why") parts.push('"' + (v.length > 26 ? v.slice(0, 25).trim() + "…" : v) + '"');
    else parts.push(String(v));
  });
  return parts.join(", ");
}

function callHtml(c) {
  const head = "<b>" + esc(c.tool) + "</b>(" + esc(toolArgsText(c.args)) + ")";
  if (c.error != null) return '<li class="bad" title="' + esc(c.error) + '">' + head + " <i>✕ " + esc(c.error) + "</i></li>";
  return "<li>" + head + " <i>→ " + esc(c.result || "") + "</i></li>";
}

function renderHow() {
  const started = state.started;
  const end = started ? howEnd() : null;
  const live = started && !end;   // after "unclear" or "error" nothing is live: no step is lit or dimmed
  els.how.classList.toggle("live", live);
  els.howLive.hidden = !started;
  els.howLive.classList.toggle("ended", !!end);
  els.howLiveText.textContent = end || "En directo";
  advanceHow(live ? howTarget() : 0);

  els.how.querySelectorAll("[data-step]").forEach((el) => {
    const n = Number(el.dataset.step);
    const cls = !live ? "" : n === howShown ? "cur" : n < howShown ? "done" : "todo";
    if (el.__how !== cls) {
      const rest = (el.getAttribute("class") || "").replace(/\b(cur|done|todo)\b/g, "").trim();
      el.setAttribute("class", (rest + " " + cls).trim());
      el.__how = cls;
    }
  });

  const last = state.tools.length ? state.tools[state.tools.length - 1] : null;
  els.how.querySelectorAll(".tools li").forEach((el) => {
    const hot = !!last && el.dataset.tool === last.tool;
    el.classList.toggle("hot", hot);
    el.classList.toggle("bad", hot && last.error != null);
  });

  // "unclear" ends the log in the warn color; it takes one of the lines.
  const shown = state.tools.slice(-(MAX_CALLS_SHOWN - (state.unclear ? 1 : 0))).map(callHtml);
  if (state.unclear) shown.push('<li class="bad unclear" title="' + esc(state.unclear) + '"><b>sin negociación:</b> ' + esc(state.unclear) + "</li>");
  setHtml(els.calls, shown.length ? shown.join("") : '<li class="empty">Esperando llamadas del agente…</li>');
}

/* ---------- replay mode: no animation while history is being re-sent ---------- */

let replayTimer = null;
function bumpReplay() {
  document.body.classList.add("replay");
  clearTimeout(replayTimer);
  replayTimer = setTimeout(() => document.body.classList.remove("replay"), REPLAY_QUIET_MS);
}

/* ---------- live connection ---------- */

function setConn(status) {
  els.conn.className = "conn " + status;
}

function connect() {
  const es = new EventSource(EVENTS_URL);
  es.onopen = () => {
    setConn("ok");
    // The server replays everything since the last reset: rebuild from scratch, silently.
    clearDashboard();
    bumpReplay();
    scheduleRender();
  };
  es.onmessage = (m) => {
    if (document.body.classList.contains("replay")) bumpReplay();
    let ev;
    try { ev = JSON.parse(m.data); } catch (e) { return; }
    handle(ev);
  };
  es.onerror = () => {
    setConn("bad");
    if (es.readyState === EventSource.CLOSED) {
      setTimeout(connect, 2000);
    }
  };
}

/* ---------- demo replay ---------- */

/* Add &view=how to any demo to see it on "Cómo funciona". ?demo=unclear (a sentence that names no service: the agent answers "unclear"), ?demo=how (telecom A on "Cómo funciona", live: the tool calls are in the recording), ?demo (telecom A), ?demo=b (telecom B), ?demo=energy (luz y gas, row A: split wins), ?demo=energy-d (row D: pack wins), ?demo=energy-keep (row A again after authorizing: what the holder has is the best) */
function demoSource(name) {
  const n = (name || "").toLowerCase();
  if (n === "how") return { file: "demo-events-how.json", row: null };
  if (n === "unclear") return { file: "demo-events-unclear.json", row: null };
  if (n === "b") return { file: "demo-events-b.json", row: null };
  if (n === "energy" || n === "energy-a") return { file: "demo-events-energy.json", row: "a" };
  if (n === "energy-d") return { file: "demo-events-energy.json", row: "d" };
  if (n === "energy-keep") return { file: "demo-events-energy.json", row: "keep" };
  return { file: "demo-events.json", row: null };
}

/* ?view=how with a demo keeps "Cómo funciona" on screen: the recording's own reset would bring the market back. */
function demoHandle(ev) {
  handle(ev);
  if (ev && ev.type === "reset" && params.get("view") === "how") setView("how");
}

function startDemo(params) {
  const src = demoSource(params.get("demo"));
  const speed = parseFloat(params.get("speed")) || 1;
  const at = parseFloat(params.get("at")) || 0;
  const loop = params.has("loop");
  els.conn.style.display = "none";

  fetch(src.file).then((r) => r.json()).then((data) => {
    const events = src.row ? data[src.row] : data;
    const run = () => {
      let last = 0;
      if (at > 0) bumpReplay();
      events.forEach((e) => {
        last = Math.max(last, e.t);
        if (e.t <= at) { demoHandle(e.event); return; }
        setTimeout(() => demoHandle(e.event),((e.t - at) / speed) * 1000);
      });
      if (loop) setTimeout(run, ((last - at) / speed) * 1000 + 6000);
    };
    run();
    openAgentFromUrl();   // after the replay's own reset
  });
}

const params = new URLSearchParams(location.search);
// ?agent=open opens "Tu agente por dentro" on load, for screenshots.
function openAgentFromUrl() {
  if (params.get("agent") === "open") setAgentPanel(true, { focus: false });
}
if (params.has("demo")) startDemo(params); else connect();
scheduleRender();
// ?view=how opens the explanation without the feed (to check or show it offline); the feed's own events still win.
if (params.get("view") === "how") setView("how");
if (!params.has("demo")) openAgentFromUrl();
