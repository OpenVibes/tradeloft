// Pieces used on more than one screen: stories, the six horizons, evidence, and the dialogs that add things.
import { $, $$, api, ask, day, done, fields, finder, html, href, label, money, node, num, on, pct, plural, price, raw, say, show, state, way, when, ahead, C, P, Pct, big, sure, menu, low, minus } from "./core.js";
import { TREND, WORD, batten, duck, spark, trend } from "./draw.js";

export const LEAN = (n) => n == null ? ["", "not read yet"] : n >= 2 ? ["up", "very good"] : n === 1 ? ["up", "good"] : n === 0 ? ["flat", "neutral"] : n === -1 ? ["down", "bad"] : ["down", "very bad"];
export const story = (n, o = {}) => {
  const [c, w] = LEAN(n.lean), who = n.about.filter((a) => a.id !== o.not).slice(0, 3);
  return html`<li class="story"><a class="t" href="${n.url}" target="_blank" rel="noopener noreferrer">${n.title}</a>
    <span class="m"><span>${n.source}${n.copies > 1 ? ` and ${plural(n.copies - 1, "other")}` : ""}, ${when(n.at)}</span>${n.lean == null ? "" : html`<span class="lean ${c}" title="${n.why || ""}">${w}</span>`}${who.map((a) => html`<a href="${href(a)}">${a.id.startsWith("NSE:") || a.id.startsWith("US:") ? a.symbol : a.name}</a>`)}</span>
    ${n.why && !o.short ? html`<span class="q small">${n.why}</span>` : ""}</li>`;
};
export const stories = (list, o) => list.length ? html`<ul>${list.map((n) => story(n, o))}</ul>` : html`<p class="q">Nothing stored about it yet.</p>`;

// ---------------------------------------------------------------- the six horizons under the batten

const SURE = { low: "", medium: "", high: "" };
export const horizonCols = (hs, x) => html`<div class="hz">${hs.map((h) => html`<div data-h="${h.h}"><h3>${{ "1D": "A day", "1W": "A week", "1M": "A month", "1Y": "A year", "5Y": "5 years", "10Y": "10 years" }[h.h]}</h3>
  <p class="say">${h.word}</p>${h.chance != null ? html`<p class="small"><b class="n">${Math.round(h.chance)}</b> in 100 to beat a typical stock</p>` : ""}
  ${h.range ? h.case ? html`<p class="small"><b class="n">${pct(h.case.cases.bad.a_year, 0)} to ${pct(h.case.cases.good.a_year, 0)}</b> a year in the weak and strong case</p>` : html`<p class="small q">8 in 10 times between <span class="n">${pct(h.range.low_pct, 0)}</span> and <span class="n">${pct(h.range.high_pct, 0)}</span></p>` : ""}
  <ul>${h.why.slice(0, 3).map((w) => html`<li class="${w.way || ""}">${w.text}</li>`)}</ul>${SURE[h.sure] || ""}</div>`)}</div><div class="zones"><span>Mostly noise</span><span>Trend</span><span>The business</span></div>`;

export function drawBatten(el, view, x, ducks, onDuck) {
  show(el, html`${horizonCols(view.horizons, x)}`);
  el.classList.add("bat");
  return batten(el, { horizons: view.horizons, market: x.market, ducks, onDuck });
}

// ---------------------------------------------------------------- evidence

const STAT = { holding: "Holding", slipping: "Slipping", lifted: "No longer true", open: "Not measured" };
export const duckRow = (d) => html`<li class="${d.side} ${d.status}" data-duck="${d.n}">${duck()}<div><span>${d.text}</span><small class="q small" style="display:block">${d.side === "for" ? "For" : "Against"}, ${{ "1D": "a day", "1W": "a week", "1M": "a month", "1Y": "a year", "5Y": "5 years", "10Y": "10 years" }[d.horizon]}. ${d.metric ? html`${STAT[d.status]}: ${low(d.metric_name)} is <b class="n">${num(d.reading)}${d.unit?.startsWith("%") ? "%" : ""}</b>, needs ${d.op === ">" ? "more" : "less"} than ${num(d.value, d.value % 1 ? 1 : 0)}` : STAT[d.status]}${d.by_date ? `. Due ${day(d.by_date)}` : ""}. ${d.by}${d.url ? html`, <a href="${d.url}" target="_blank" rel="noopener noreferrer">source</a>` : ""}</small></div><button class="icon" data-do="duckMenu" data-n="${d.n}" aria-label="Change this reason">${raw(DOTS)}</button></li>`;
export const DOTS = `<svg viewBox="0 0 20 20" width="20" height="20" fill="currentColor"><circle cx="4" cy="10" r="1.700"/><circle cx="10" cy="10" r="1.700"/><circle cx="16" cy="10" r="1.700"/></svg>`;
export const METRICS = [["", "Something I'll judge myself"], ["pe", "P/E"], ["pb", "P/B"], ["roe", "Return on equity, %"], ["roce", "Return on capital, %"], ["margin", "Net margin, %"], ["debt_equity", "Debt to equity"], ["sales_3y", "Sales growth over 3 years, %"], ["profit_3y", "Profit growth over 3 years, %"], ["sales_yoy", "Sales on last year, latest quarter, %"], ["profit_yoy", "Profit on last year, latest quarter, %"], ["yield", "Dividend yield, %"], ["price", "Price"], ["return_1M", "Return over a month, %"], ["return_1Y", "Return over a year, %"], ["fall_from_high", "How far below its 52-week high, %"], ["volatility", "Yearly volatility, %"], ["checks_up", "Trend checks pointing up, of 7"]];
export function addDuck(x, then) {
  const d = ask(`A reason for or against ${x.symbol}`, html`<form class="stack" data-do="saveDuck"><input type="hidden" name="stock" value="${x.id}">
    <label class="f">The reason, in one line<input name="text" required maxlength="200" placeholder="Earns more than 20% on its owners' money"></label>
    <div class="cols"><label class="f">It is<select name="side"><option value="for">for the stock</option><option value="against">against it</option></select></label><label class="f">It matters over<select name="horizon">${[["1M", "a month"], ["1Y", "a year"], ["5Y", "5 years"], ["10Y", "10 years"], ["1W", "a week"]].map(([v, t]) => html`<option value="${v}" ${v === "1Y" ? raw("selected") : ""}>${t}</option>`)}</select></label><label class="f">Weight<select name="weight"><option value="1">light</option><option value="2" selected>normal</option><option value="3">heavy</option></select></label></div>
    <label class="f">Can Tradeloft measure it?<select name="metric">${METRICS.map(([v, t]) => html`<option value="${v}">${t}</option>`)}</select><small>Then it checks every day, and tells you when the reason stops being true.</small></label>
    <div class="cols" data-m hidden><label class="f">Must stay<select name="op"><option value=">">above</option><option value="<">below</option></select></label><label class="f">Value<input name="value" type="number" step="any"></label></div>
    <label class="f">Link to the source <small>optional</small><input name="url" type="url" placeholder="https://"></label>
    <div class="row end"><button class="btn">Add the reason</button></div></form>`);
  $("[name=metric]", d).onchange = (e) => { $("[data-m]", d).hidden = !e.target.value; };
  on({ async saveDuck(f) { const v = fields(f); await api("/ducks", { ...v, weight: +v.weight, op: v.metric ? v.op : "", value: v.metric && v.value !== "" ? +v.value : null }); d.close(); await done("Reason added", then); then?.(); } });
}
export function duckMenu(el, d, then) {
  menu(el, [!d.metric && d.status !== "holding" && ["Still true", async () => { await api(`/ducks/${d.n}`, { status: "holding" }, "PATCH"); then(); }], !d.metric && d.status !== "slipping" && ["Slipping", async () => { await api(`/ducks/${d.n}`, { status: "slipping" }, "PATCH"); then(); }], !d.metric && d.status !== "lifted" && ["No longer true", async () => { await api(`/ducks/${d.n}`, { status: "lifted" }, "PATCH"); then(); }],
    ["Remove", async () => { await api(`/ducks/${d.n}`, undefined, "DELETE"); await done("Reason removed", then); then(); }]]);
}

// ---------------------------------------------------------------- following, asking, watching, deciding

export async function loadLists() { state.lists = (await api("/lists")).lists; return state.lists; }
export function followMenu(el, x, on_, then) {
  menu(el, [...state.lists.map((l) => [on_.includes(l.id) ? `Take off ${l.name}` : `Add to ${l.name}`, async () => { await api(on_.includes(l.id) ? "/unfollow" : "/follow", { stocks: [x.id], list: l.id }); await done(on_.includes(l.id) ? `Off ${l.name}` : `On ${l.name}`, then); then(); }]), ["New list…", () => newList(async (l) => { await api("/follow", { stocks: [x.id], list: l.id }); then(); })]]);
}
export function newList(then) {
  const d = ask("New list", html`<form class="stack" data-do="saveList"><label class="f">Name<input name="name" required maxlength="60" placeholder="Dividend payers"></label><div class="row end"><button class="btn">Make the list</button></div></form>`, { cls: "small" });
  on({ async saveList(f) { const l = (await api("/lists", fields(f))); d.close(); await loadLists(); then?.(l.list || l); } });
}
export function askAgent(stocks = [], text = "") {
  const d = ask("Ask an agent", html`<form class="stack" data-do="sendAsk"><label class="f">What should it find out?<textarea name="prompt" required rows="4" placeholder="Read the last two results calls. What did management promise, and did it happen?">${text}</textarea></label>
    ${stocks.length ? html`<p class="hint">About ${stocks.map((s) => s.symbol).join(", ")}</p>` : ""}<label class="f">Who<select name="agent"><option value="">Whoever is free</option><option value="claude">Claude</option><option value="codex">Codex</option></select></label>
    <div class="row end"><button class="btn">Send it</button></div></form>`);
  on({ async sendAsk(f) { const r = await api("/tasks", { ...fields(f), stocks: stocks.map((s) => s.id) }); d.close(); location.hash = `#/task/${r.task.id}`; } });
}
const EVERY = [[1, "every minute"], [5, "every 5 minutes"], [15, "every 15 minutes"], [60, "every hour"], [240, "every 4 hours"], [1440, "every day"], [10080, "every week"]];
export const every = (m) => (EVERY.find((e) => e[0] === m) || [0, m % 1440 === 0 ? `every ${m / 1440} days` : m % 60 === 0 ? `every ${m / 60} hours` : `every ${m} minutes`])[1];
const RULE = {
  trend: html`<fieldset><legend>Tell me when it turns</legend><label><input type="checkbox" name="to" value="down" checked> into a downtrend</label><label><input type="checkbox" name="to" value="weakening" checked> weaker, still up</label><label><input type="checkbox" name="to" value="up"> into an uptrend</label><label><input type="checkbox" name="to" value="recovering"> better, still down</label></fieldset><label class="row"><input type="checkbox" name="early" checked> Early signs too <span class="hint">sooner, and wrong about half the time</span></label>`,
  price: html`<div class="cols"><label class="f">When the price is<select name="op"><option value="below">below</option><option value="above">above</option></select></label><label class="f">Price<input name="value" type="number" step="any" required></label></div>`,
  move: html`<label class="f">When it moves this much in a day, %<input name="pct" type="number" step="any" value="4"></label>`,
  odd_move: html`<label class="f">When it moves this many times its normal day<input name="times" type="number" step=".1" value="2.2"></label>`,
  volume: html`<label class="f">When it trades this many times its usual volume<input name="times" type="number" step=".1" value="3"></label>`,
  high_low: html`<p class="hint">Tells you at a new 52-week high or low.</p>`,
  news: html`<label class="row"><input type="checkbox" name="bad_only"> Only bad news</label>`, filing: html`<p class="hint">Every filing the company makes with the exchange.</p>`,
  results: html`<label class="f">Days before the results<input name="days" type="number" value="3"></label>`,
  driver: html`<div class="cols"><label class="f">When it moves, %<input name="pct" type="number" step="any" value="4"></label><label class="f">Within days<input name="days" type="number" value="5"></label></div>`,
  agent: html`<label class="f">What should the agent look for each time?<textarea name="prompt" required placeholder="What changed since last time? Orders, results, prices of raw materials. Only what is new."></textarea></label><label class="f">Who<select name="agent"><option value="claude">Claude</option><option value="codex">Codex</option></select></label>`,
};
export function addWatch(stocks, then, kind = "trend", o = {}) {
  const G = state.guide.watch_kinds;
  const d = ask(stocks?.length ? `Watch ${stocks.map((s) => s.symbol).join(", ")}` : "New watch", html`<form class="stack" data-do="saveWatch"><label class="f">Watch for<select name="kind">${Object.entries(G).map(([k, v]) => html`<option value="${k}" ${k === kind ? raw("selected") : ""}>${v.name}</option>`)}</select><small data-about></small></label>
    <div class="stack" data-rule></div>${stocks?.length ? "" : html`<label class="f">Of<select name="on"><option value="all">everything I follow</option><option value="portfolio">everything I own</option>${state.lists.map((l) => html`<option value="list:${l.id}">${l.name}</option>`)}<option value="pick">stocks I name</option></select></label><label class="f" data-pick hidden>Stocks, with commas between<input name="names" placeholder="HAL, BEL, NVDA"></label>`}
    <div class="cols"><label class="f">Look<select name="every">${EVERY.map(([v, t]) => html`<option value="${v}">${t}</option>`)}</select></label><label class="f">How loud<select name="loud"><option value="2">ring my phone</option><option value="1" selected>in the list of alerts</option><option value="0">only in the daily note</option></select></label></div>
    <label class="f">Name <small>optional</small><input name="name" maxlength="80"></label><label class="row"><input type="checkbox" name="once"> Only once</label><div class="row end"><button class="btn">Start watching</button></div></form>`);
  const sel = $("[name=kind]", d), pick = () => { show($("[data-rule]", d), RULE[sel.value] || ""); $("[data-about]", d).textContent = G[sel.value].about || ""; const ev = G[sel.value].every || 15; $("[name=every]", d).value = EVERY.reduce((a, b) => Math.abs(b[0] - ev) < Math.abs(a - ev) ? b[0] : a, 1); };
  sel.onchange = pick; pick();
  if (o.on) $("[name=on]", d).value = o.on; if (o.prompt) $("[name=prompt]", d).value = o.prompt; if (o.every) $("[name=every]", d).value = o.every;
  $("[name=on]", d)?.addEventListener("change", (e) => { $("[data-pick]", d).hidden = e.target.value !== "pick"; });
  on({ async saveWatch(f) {
    const v = fields(f), rule = {};
    for (const k of ["op", "prompt", "agent"]) if (v[k]) rule[k] = v[k];
    for (const k of ["value", "pct", "times", "days"]) if (v[k]) rule[k] = +v[k];
    if (v.kind === "trend") { rule.to = $$("[name=to]:checked", f).map((o) => o.value); rule.early = $("[name=early]", f).checked; }
    if (v.kind === "news") rule.bad_only = $("[name=bad_only]", f).checked;
    const targets = stocks?.length ? stocks.map((s) => s.id) : v.on === "pick" ? v.names.split(",").map((s) => s.trim()).filter(Boolean) : [v.on];
    await api("/watches", { kind: v.kind, targets, rule, name: v.name, every_minutes: +v.every, loud: +v.loud, once: $("[name=once]", f).checked });
    d.close(); await done("Watching", then); then?.();
  } });
}
export const CALL = { buy: "Buy", wait: "Wait", skip: "Skip", hold: "Hold", sell: "Sell" };
export function decide(x, then) {
  const d = ask(`Write down a decision on ${x.symbol}`, html`<form class="stack" data-do="saveCall"><p class="hint">For yourself, later. Tradeloft keeps today's price beside it and shows what happened since.</p>
    <div class="cols"><label class="f">I will<select name="call">${Object.entries(CALL).map(([k, v]) => html`<option value="${k}">${low(v)}</option>`)}</select></label><label class="f">Looking at<select name="horizon">${[["1W", "a week"], ["1M", "a month"], ["1Y", "a year"], ["5Y", "5 years"]].map(([k, v]) => html`<option value="${k}" ${k === "1M" ? raw("selected") : ""}>${v}</option>`)}</select></label></div>
    <label class="f">Because<textarea name="reason" required rows="3"></textarea></label><label class="f">I'd be wrong if<input name="wrong_if" placeholder="Orders fall for two quarters"></label>
    <label class="f slide"><span>How sure <b data-out>60 in 100</b></span><input type="range" name="sure" min="50" max="99" value="60"></label><div class="row end"><button class="btn">Write it down</button></div></form>`);
  $("[name=sure]", d).oninput = (e) => { $("[data-out]", d).textContent = `${e.target.value} in 100`; };
  on({ async saveCall(f) { const v = fields(f); await api("/decisions", { ...v, sure: +v.sure, stock: x.id }); d.close(); await done("Written down", then); then?.(); } });
}
export const decisionRow = (c) => html`<li class="story"><span><b>${CALL[c.call]}</b> <a href="${href(c)}">${c.name}</a> at <span class="n">${num(c.price, 2)}</span>, ${day(c.at)}. ${c.reason}</span><span class="m"><span>${c.sure} in 100 sure</span><span>since then ${Pct(c.since_pct)}, the market ${Pct(c.market_pct)}</span>${c.wrong_if ? html`<span>Wrong if: ${c.wrong_if}</span>` : ""}</span>${c.lesson ? html`<span class="small">Lesson: ${c.lesson}</span>` : html`<button class="link small" data-do="lesson" data-n="${c.n}" style="justify-self:start">${c.due ? "Time to look back" : "Add what I learned"}</button>`}</li>`;
on({ lesson(el) {
  const d = ask("What did you learn?", html`<form class="stack" data-do="saveLesson"><textarea name="text" required placeholder="Cheap against its own past isn't a reason."></textarea><div class="row end"><button class="btn">Save</button></div></form>`, { cls: "small" });
  on({ async saveLesson(f) { await api(`/decisions/${el.dataset.n}/lesson`, fields(f)); d.close(); say("Saved"); dispatchEvent(new Event("again")); } });
} });
export { $, $$, api, ahead, ask, big, money, C, P, Pct, day, done, duck, fields, finder, html, href, label, menu, node, num, on, pct, plural, price, raw, say, show, spark, state, sure, trend, TREND, way, when, WORD, low, minus };
