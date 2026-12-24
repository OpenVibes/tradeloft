// What you own: written down by you or your agents, added up here. Nothing on this page reaches a broker.
import { $, $$, api, ahead, addWatch, ask, askAgent, C, day, done, duck, fields, finder, html, href, label, menu, money, node, num, on, P, pct, plural, raw, say, show, state, stories, sure, trend, way, DOTS } from "../parts.js";
import { drawMoney } from "../chart.js";
import { addCoin, coins, currencies, given } from "./coin.js";

const D = { d: 0 };
/** Whole rupees; dollars keep their cents while there are few of them. */
export const sumOf = (v, cur) => money(v, cur, { d: cur !== "INR" && Math.abs(v) < 100 ? 2 : 0 });
/** Money with its sign, in the colour of its direction. */
export const Gain = (v, cur) => { const none = cur === "INR" ? 0.5 : 0.005; return v == null ? html`<span class="n q">–</span>` : html`<span class="n ${way(v, none)}">${v > none ? "+" : ""}${sumOf(v, cur)}</span>`; };
/** Shares, or a coin's amount. */
export const count = (q, x) => x?.kind === "crypto" ? coins(q) : q.toLocaleString("en-IN", { maximumFractionDigits: 4 });
const PARTS = [["all", "Everything"], ["stocks", "Stocks"], ["crypto", "Crypto"]];
/** When a coin's day begins, on this clock. */
const DAWN = new Date(Date.UTC(2026, 0, 1)).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const PROMPT = "Look through my portfolio. For each holding: what changed this week, and does it matter? Where is my money concentrated? Give the strongest case against the three largest, with sources. No advice to buy or sell.";
const SORT = { size: ["Largest", (a, b) => (b.weight ?? -1) - (a.weight ?? -1)], day: ["Moved most today", (a, b) => Math.abs(b.quote?.pct ?? 0) - Math.abs(a.quote?.pct ?? 0)], best: ["Best gain", (a, b) => (b.gain_pct ?? -1e9) - (a.gain_pct ?? -1e9)], worst: ["Worst gain", (a, b) => (a.gain_pct ?? 1e9) - (b.gain_pct ?? 1e9)], name: ["Name", (a, b) => a.name.localeCompare(b.name)] };
const SPANS = [["1M", 31], ["6M", 183], ["1Y", 366], ["All", 1e5]];

export default async function portfolio(el) {
  let part = localStorage.ownpart || "all";
  const read = async () => { let r = await api(`/portfolio?part=${part}`); if (part !== "all" && !r.has[part]) { part = "all"; r = await api("/portfolio"); } return r; }, course = () => api(`/portfolio/history?part=${part}`);
  let d = await read(), sort = localStorage.ownsort || "size", span = localStorage.ownspan || "All", ch, h = { points: [] }, t, last = Date.now();
  const cur = () => d.total.currency, hold = (b) => d.holdings.find((x) => x.id === b.dataset.id);

  const end = (x) => html`<td class="wide" style="text-align:left">${trend(x.trend)}${x.next ? html`<small class="q small" style="display:block">${{ results: "Results", dividend: "Dividend", split: "Split", bonus: "Bonus" }[x.next.kind] || "Meeting"} ${ahead(x.next.d)}</small>` : ""}</td>
    <td style="width:38px"><button class="icon" data-do="ownMenu" data-id="${x.id}" aria-label="Change ${label(x)}">${raw(DOTS)}</button></td>`;
  const worth = (x) => html`<td><span class="n">${x.value == null ? "–" : sumOf(x.value, x.currency)}</span><small class="q small" style="display:block">${x.weight == null ? "no price yet" : `${num(x.weight)}%`}</small></td>
    <td>${Gain(x.gain, x.currency)}<small style="display:block" class="n ${way(x.gain_pct)}">${pct(x.gain_pct)}</small></td>`;
  const coin = (x) => html`<tr><td><a href="${href(x)}"><b>${x.name}</b></a><small class="q small" style="display:block">${coins(x.quantity)} ${x.symbol} for ${given(x.paid)}</small></td>
    <td class="wide">${P(x.id, x.quote, { currency: x.currency, by: x.fx })}<small style="display:block">${x.currency === x.quoted ? "" : html`<span class="q">${P(x.id, x.quote, { currency: x.quoted })}</span> `}${C(x.id, x.quote)}</small></td>
    <td class="wide"><span class="n">${money(x.average, x.currency)}</span></td>${worth(x)}${end(x)}</tr>`;
  const row = (x) => html`<tr><td><a href="${href(x)}"><b>${label(x)}</b></a><small class="q small" style="display:block">${count(x.quantity)} at ${money(x.average, x.currency)}</small></td>
    <td class="wide">${P(x.id, x.quote, x)}<small style="display:block">${C(x.id, x.quote)}</small></td>
    ${worth(x)}
    <td class="wide">${x.beside ? html`<span class="n">${pct(x.beside.market_pct)}</span><small class="q small" style="display:block">${x.beside.market}</small>` : html`<span class="q">–</span>`}</td>${end(x)}</tr>`;
  const under = (k) => d.parts[k] ? html`<span class="n">${sumOf(d.parts[k].value, cur())}</span> ${Gain(d.parts[k].gain, cur())} <span class="n ${way(d.parts[k].gain_pct)}">${pct(d.parts[k].gain_pct)}</span>` : "";
  const numbers = () => {
    const T = d.total, bar = Math.max(...d.sectors.map((s) => s.weight), 1);
    show($("[data-top]", el), html`<span class="now n">${money(T.value, T.currency, D)}</span><p class="ch" style="margin-top:6px">${T.day == null ? "" : html`${Gain(T.day, T.currency)} <span class="n ${way(T.day_pct)}">${pct(T.day_pct, 2)}</span> <span class="q small">${d.when}</span>`}</p>`);
    show($("[data-figs]", el), html`<div><dt>You paid</dt><dd>${money(T.invested, T.currency, D)}</dd></div><div><dt>${T.gain < 0 ? "Down on that" : "Up on that"}</dt><dd>${Gain(T.gain, T.currency)}<small> ${pct(T.gain_pct)}</small></dd></div>${part === "crypto" ? "" : html`<div><dt>Dividends since you bought</dt><dd>${money(T.dividends, T.currency, D)}</dd></div>`}<div><dt>Made on what you sold</dt><dd>${Gain(T.booked, T.currency)}</dd></div>`);
    show($("[data-facts]", el), d.facts.length ? html`<ul class="lines">${d.facts.map((f) => html`<li><span>${f.text}</span></li>`)}</ul>` : html`<p class="q">Nothing unusual.</p>`);
    const hs = [...d.holdings].sort(SORT[sort][1]);
    for (const [k, of, draw_] of [["stocks", (x) => x.kind !== "crypto", row], ["crypto", (x) => x.kind === "crypto", coin]]) { const b = $(`[data-rows=${k}]`, el); if (b) { show(b, html`${hs.filter(of).map(draw_)}`); show($(`[data-under=${k}]`, el), under(k)); } }
    if ($("[data-sectors]", el)) show($("[data-sectors]", el), html`${d.sectors.map((s) => html`<li><span class="k">${s.name}</span><span class="t"><i style="width:${(s.weight / bar * 100).toFixed(1)}%"></i></span><span class="n">${num(s.weight, 0)}%</span></li>`)}`);
  };
  const chart = () => {
    const box = $(".plot", el), from = new Date(Date.now() - SPANS.find((s) => s[0] === span)[1] * 864e5).toISOString().slice(0, 10), pts = h.points.filter((p) => p[0] >= from);
    ch?.stop(); ch = null; if (!box) return; box.replaceChildren(); $$("[data-do=ownspan]", el).forEach((b) => b.setAttribute("aria-pressed", b.dataset.v === span));
    if (pts.length < 2) return show(box, html`<p class="q" style="padding:36px 20px">The line starts with the first full day after you write something down.</p>`);
    const c = h.currency, line = (p, w) => `${w}: ${money(p[1], c, D)}, paid ${money(p[2], c, D)}. The same money in ${h.market}: ${money(p[3], c, D)}`, read = $("[data-read]", el), rest = line(pts.at(-1), "Now");
    read.textContent = rest; ch = drawMoney(box, pts, c, { h: box.clientHeight, read: (p) => { read.textContent = p ? line(p, day(p[0], true)) : rest; } });
  };
  const draw = () => {
    ch?.stop(); ch = null;
    if (!d.holdings.length && !d.sold.length) return show(el, empty());
    const mine = d.holdings.some((x) => x.kind === "crypto"), own_ = d.holdings.some((x) => x.kind !== "crypto");
    const pickSort = html`<label class="row small" style="color:var(--quiet)">Sort <select data-sort style="width:auto;min-height:36px;padding:4px 10px">${Object.entries(SORT).map(([k, v]) => html`<option value="${k}" ${k === sort ? raw("selected") : ""}>${v[0]}</option>`)}</select></label>`;
    show(el, html`<div class="stock"><div><h1>Your portfolio</h1><p class="sub"><span>${part === "crypto" ? plural(d.holdings.length, "coin") : plural(d.holdings.length, "holding")}</span>${d.rate ? html`<span>dollars at ${money(d.rate)}</span>` : ""}<span>only on your server</span></p></div><div class="right" data-top></div></div>
      <div class="row" style="margin:20px 0 26px"><button class="btn ${part === "crypto" ? "quiet" : ""}" data-do="own">Add a holding</button><button class="btn ${part === "crypto" ? "" : "quiet"}" data-do="ownCoin">Add crypto</button><button class="btn quiet" data-do="bring">Bring in a file</button><button class="btn quiet" data-do="ownAsk">Ask an agent</button><button class="btn quiet" data-do="ownMore" aria-label="More">More</button>${d.has.stocks && d.has.crypto ? html`<div class="seg" role="group" aria-label="What to show" style="margin-left:auto">${PARTS.map(([k, w]) => html`<button data-do="ownPart" data-v="${k}" aria-pressed="${k === part}">${w}</button>`)}</div>` : ""}</div>
      <dl class="figs" data-figs></dl>
      <div class="two" style="gap:36px;margin-top:30px"><div class="chart"><div class="tools"><span class="read" data-read aria-live="off"></span><div class="seg">${SPANS.map(([k]) => html`<button data-do="ownspan" data-v="${k}">${k}</button>`)}</div></div><div class="plot" style="height:300px"></div><div class="cap"><span class="row" style="gap:4px 16px"><span class="key" style="--c:var(--chalk)">Worth</span><span class="key" style="--c:var(--dim)">What you paid</span><span class="key" style="--c:var(--back)">The same money in ${h.market || "the index"} on the same days</span></span></div></div>
        <aside><section><header><h2>What stands out</h2></header><div data-facts></div></section></aside></div>
      ${own_ ? html`<section><header><h2>${mine ? "Stocks and funds" : "Holdings"}</h2><p style="flex:1" data-under="stocks"></p>${pickSort}</header>
        <table class="tb own"><thead><tr><th>Stock</th><th class="wide">Price, today</th><th>Worth</th><th>Gain</th><th class="wide">Same money in the index</th><th class="wide" style="text-align:left">Trend</th><th><span class="sr">Change</span></th></tr></thead><tbody data-rows="stocks"></tbody></table></section>` : ""}
      ${mine ? html`<section><header><h2>Crypto</h2><p style="flex:1" data-under="crypto"></p>${own_ ? "" : pickSort}</header>
        <table class="tb own"><thead><tr><th>Coin</th><th class="wide">Price, today</th><th class="wide">You paid for one</th><th>Worth</th><th>Gain</th><th class="wide" style="text-align:left">Trend</th><th><span class="sr">Change</span></th></tr></thead><tbody data-rows="crypto"></tbody></table>
        <p class="q small" style="margin-top:12px;max-width:760px">Coins are priced in dollars on world markets and turned into your currency at today's rate, so your exchange may show a little more or less. Their day starts at ${DAWN}.</p></section>` : ""}
      <div class="half" style="margin-top:46px">${part === "crypto" ? "" : html`<section style="margin:0"><header><h2>By sector</h2></header><ul class="weights" data-sectors></ul>${d.currencies.length ? html`<p class="q small" style="margin-top:12px">${d.currencies.map((c) => `${num(c.weight, 0)}% in ${{ USD: "dollars", INR: "rupees", crypto: "crypto" }[c.currency] || c.currency}`).join(", ")}</p>` : ""}</section>`}
        ${d.sold.length ? html`<section style="margin:0"><header><h2>What you sold</h2></header><ul class="lines">${d.sold.map((x) => html`<li><a class="grow" href="${href(x)}">${x.kind === "crypto" ? x.name : x.symbol}<small class="q small" style="display:block">${count(x.quantity, x)}${x.kind === "crypto" ? ` ${x.symbol}` : x.all ? "" : " of them"}, last on ${day(x.last, true)}</small></a><span class="right">${Gain(x.gain, x.currency)}<small class="n ${way(x.gain_pct)}" style="display:block">${pct(x.gain_pct)}</small></span></li>`)}</ul></section>` : ""}</div>
      <section><header><h2>News on what you own</h2></header><div data-news style="max-width:820px"></div></section>`);
    if ($("[data-sort]", el)) $("[data-sort]", el).onchange = (e) => { sort = localStorage.ownsort = e.target.value; numbers(); };
    numbers(); chart();
    api(`/news?about=portfolio:${part}&limit=8`).then((r) => $("[data-news]", el) && show($("[data-news]", el), stories(r.news))).catch(() => {});
  };
  const again = async (whole = true) => { last = Date.now(); if (whole) { d = await read(); h = await course(); } else d = await read(); if (!el.isConnected) return; whole || !$("[data-rows]", el) ? draw() : numbers(); };
  on({
    own: () => own(null, again), ownCoin: () => addCoin(null, again), async ownPart(b) { part = localStorage.ownpart = b.dataset.v; await again(); $(`[data-do=ownPart][data-v=${part}]`, el)?.focus(); }, bring: () => bring(again), ownspan(b) { span = localStorage.ownspan = b.dataset.v; chart(); },
    ownAsk: () => askAgent(d.holdings.slice(0, 40), PROMPT),
    ownMore(b) { menu(b, [["Have an agent look every week", () => addWatch(null, null, "agent", { on: "portfolio", prompt: PROMPT, every: 10080 })], ["Watch everything I own", () => addWatch(null, null, "trend", { on: "portfolio" })], ["All trades", () => trades(null, again)], d.holdings.filter((x) => x.kind !== "crypto").length > 1 && ["Compare the largest", () => { location.hash = `#/compare/${d.holdings.filter((x) => x.kind !== "crypto").slice(0, 5).map((x) => x.id).join(",")}`; }]]); },
    ownMenu(b) { const x = hold(b); menu(b, [["I bought more", () => own(x, again, "buy")], ["I sold some", () => own(x, again, "sell")], ["Its trades", () => trades(x, again)], [x.kind === "crypto" ? "Correct amount and cost" : "Correct shares and average", () => own(x, again, "have")], ["Take it off", async () => { if (await sure(`Take ${x.name} off?`, "Its trades go with it. You can undo it.", "Take it off")) { await api(`/portfolio/holdings/${encodeURIComponent(x.id)}`, undefined, "DELETE"); await done("Taken off", again); again(); } }]]); },
  });
  h = await course().catch(() => h);
  draw();
  return { on(e) {
    const mine = e.kind === "portfolio" || e.kind === "close", moved = e.kind === "prices" && e.ids?.some((i) => d.holdings.some((x) => x.id === i));
    if (!mine && !moved) return; clearTimeout(t);
    t = setTimeout(() => !document.hidden && (!$("dialog[open]") || !mine) && again(mine), mine ? 900 : Math.max(900, 6000 - (Date.now() - last)));
  }, stop() { ch?.stop(); clearTimeout(t); } };
}

const empty = () => html`<div class="lead"><h1>Your portfolio</h1><p>Write down what you own. Tradeloft then follows every one of them, adds up what they are worth, and sets them against the same money in NIFTY.</p></div>
  <div class="ways"><div class="panel"><h2>Type it in</h2><p class="q">Stock, number of shares, average price. For a coin: how much, what you paid and in which currency.</p><div class="row"><button class="btn" data-do="own">Add a holding</button><button class="btn quiet" data-do="ownCoin">Add crypto</button></div></div>
    <div class="panel"><h2>Bring in a file</h2><p class="q">The holdings or trade book your broker lets you download, as CSV or Excel. Or paste a few lines.</p><button class="btn quiet" data-do="bring">Choose or paste</button></div>
    <div class="panel"><h2>Tell an agent</h2><p class="q">Any agent with your key can write it down: “I own 25 HAL at 4,200 and bought 10 TCS today at 3,150. Put them in Tradeloft.”</p><a class="btn quiet" href="#/settings/agents">Agents and keys</a></div></div>
  <p class="q small" style="margin-top:22px">It stays on your server. Tradeloft keeps the record; it can't place an order.</p>`;

/** The dialog behind "Add a holding", "I bought more" and "I sold some". x may be null: then it asks which stock. */
export function own(x, then, kind = "have") {
  if (x?.kind === "crypto") return addCoin(x, then, kind);
  const cur = x?.currency || "INR", today = new Date().toLocaleDateString("en-CA"), has = x?.quantity;
  const W = { have: ["Own it already", "Shares you own", "Average price you paid"], buy: ["Bought", "Shares bought", "Price per share"], sell: ["Sold", "Shares sold", "Price per share"] };
  const d = ask(x ? label(x) : "Add a holding", html`<form class="stack" data-do="saveOwn"><input type="hidden" name="stock" value="${x?.id || ""}">
    ${x ? "" : html`<label class="f finder">Which stock, fund or coin<input data-find placeholder="Name or symbol" autofocus required></label>`}
    <div class="seg" role="group" aria-label="What happened" style="justify-self:start">${Object.entries(W).map(([k, w]) => html`<button type="button" data-k="${k}" aria-pressed="${k === kind}">${w[0]}</button>`)}</div>
    <div class="cols"><label class="f"><span data-w1></span><input name="quantity" type="number" step="any" min="0" inputmode="decimal" ${x ? raw("autofocus") : ""} required></label><label class="f"><span data-w2></span><input name="price" type="number" step="any" min="0" inputmode="decimal" required></label></div>
    <div class="cols" data-dated><label class="f">On<input name="date" type="date" max="${today}" value="${today}"></label><label class="f">Charges, all together<input name="charges" type="number" step="any" min="0" inputmode="decimal" placeholder="0"></label></div>
    <label class="f">A note, if you like<input name="note" maxlength="300"></label><p class="hint" data-sum></p>
    <div class="row end"><button class="btn">Write it down</button></div></form>`, { cls: "small" });
  const f = $("form", d), pick = (k) => { kind = k; $$("[data-k]", d).forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k)); $("[data-w1]", d).textContent = W[k][1]; $("[data-w2]", d).textContent = W[k][2]; $("[data-dated]", d).hidden = k === "have"; sum(); };
  const sum = () => {
    const q = +f.quantity.value, p = +f.price.value, c = x?.currency || cur;
    $("[data-sum]", d).textContent = q && p ? `${kind === "sell" ? "You got" : "You paid"} ${money(q * p, c)}.${kind === "have" && has ? " This replaces what is written down about it now." : kind === "sell" && has ? ` ${count(Math.max(0, has - q))} left.` : ""}` : kind === "have" && has ? `Now: ${count(has)} at ${money(x.average, c)}.` : "";
  };
  $$("[data-k]", d).forEach((b) => { b.onclick = () => pick(b.dataset.k); }); f.addEventListener("input", sum); pick(kind);
  if (!x) finder($("[data-find]", d), (s) => { if (s.kind === "crypto") { d.close(); return addCoin(s, then, kind); } x = s; f.stock.value = s.id; sum(); f.quantity.focus(); }, { keep: true });
  on({ async saveOwn() {
    const v = fields(f), stock = v.stock || $("[data-find]", d)?.value;
    if (kind === "have") await api("/portfolio/holdings", { stock, quantity: +v.quantity, average_price: +v.price, note: v.note }, "PUT");
    else await api("/portfolio/trades", { stock, side: kind, quantity: +v.quantity, price: +v.price, date: v.date, charges: +(v.charges || 0), note: v.note });
    d.close(); await done("Written down", then); then?.();
  } });
}

/** Every trade of one stock, or of all, with a way to correct each. */
async function trades(x, then) {
  const list = async () => (await api(`/portfolio/trades${x ? `?stock=${encodeURIComponent(x.id)}` : ""}`)).trades, d = ask(x ? `Trades in ${label(x)}` : "All trades", html`<div data-list></div>`, { cls: "wide" });
  const draw = async () => {
    const ts = await list(); if (!ts.length) { d.close(); return; }
    show($("[data-list]", d), html`<div class="scroll" style="margin:0;padding:0"><table class="tb"><thead><tr>${x ? "" : html`<th>Stock</th>`}<th style="text-align:left">What</th><th style="text-align:left">When</th><th>${x?.kind === "crypto" ? x.symbol : "Shares"}</th><th>Price</th><th>${x?.kind === "crypto" ? "In all" : "Charges"}</th><th style="text-align:left">Note</th><th></th></tr></thead><tbody>${ts.map((t) => html`<tr>${x ? "" : html`<td><b>${t.symbol}</b></td>`}<td style="text-align:left">${t.side === "sell" ? "Sold" : t.date ? "Bought" : "Owned"}</td><td style="text-align:left">${t.date ? day(t.date, true) : html`<span class="q">date not known</span>`}</td><td class="n">${count(t.quantity, t)}${t.split !== 1 ? html`<small class="q small" style="display:block">now ${count(t.quantity * t.split)}</small>` : ""}</td><td class="n">${money(t.price, t.currency)}</td><td class="n q">${x?.kind === "crypto" ? given([{ amount: +t.total.toFixed(8), currency: t.currency }]) : t.charges ? money(t.charges, t.currency) : "–"}</td><td style="text-align:left;white-space:normal" class="q small">${t.note ? html`${t.note}<br>` : ""}by ${t.by}</td><td><button class="link small" data-fix="${t.n}">Correct</button></td></tr>`)}</tbody></table></div>`);
    $$("[data-fix]", d).forEach((b) => { b.onclick = () => fix(ts.find((t) => t.n === +b.dataset.fix)); });
  };
  const fix = async (t) => {
    const c = t.kind === "crypto", list = c ? (await api("/coins")).currencies : [];
    const e = ask(`Correct a trade in ${t.symbol}`, html`<form class="stack" data-do="saveFix">${c ? html`<label class="f">How much ${t.symbol}<input name="quantity" type="number" step="any" min="0" value="${t.quantity.toFixed(12).replace(/\.?0+$/, "")}" required></label><div class="cols"><label class="f">${t.side === "sell" ? "What you got in all" : "What you paid in all"}<input name="total" type="number" step="any" min="0" value="${+t.total.toFixed(8)}" required></label><label class="f">In which currency${currencies(list, t.currency)}</label></div>` : html`<div class="cols"><label class="f">Shares<input name="quantity" type="number" step="any" min="0" value="${t.quantity}" required></label><label class="f">Price<input name="price" type="number" step="any" min="0" value="${t.price}" required></label></div>`}<div class="cols"><label class="f">On<input name="date" type="date" value="${t.date || ""}"></label>${c && !t.charges ? "" : html`<label class="f">Charges<input name="charges" type="number" step="any" min="0" value="${t.charges || ""}"></label>`}</div><label class="f">Note<input name="note" maxlength="300" value="${t.note}"></label><div class="row end"><button type="button" class="btn quiet" data-drop>Remove this trade</button><button class="btn">Save</button></div></form>`, { cls: "small" });
    const after = async (w) => { e.close(); await done(w, () => { then?.(); }); then?.(); draw(); };
    $("[data-drop]", e).onclick = async () => { try { await api(`/portfolio/trades/${t.n}`, undefined, "DELETE"); await after("Removed"); } catch (x_) { say(x_.message, "bad"); } };
    on({ async saveFix(f) { const v = fields(f); await api(`/portfolio/trades/${t.n}`, { quantity: +v.quantity, ...(c ? { total: +v.total, currency: v.currency } : { price: +v.price }), charges: +(v.charges || 0), note: v.note, ...(v.date && v.date !== t.date ? { date: v.date } : {}) }, "PATCH"); await after("Corrected"); } });
  };
  await draw();
}

/** A broker's file or pasted lines: read first, show what was understood, save only on yes. */
export function bring(then) {
  let body = {};
  const d = ask("Bring in your holdings", html`<div class="stack" data-one><p class="q">Choose the holdings or trade book your broker gives you, as CSV or Excel. Nothing is saved before you have seen how it was read.</p>
      <label class="f">A file<input type="file" data-file accept=".csv,.xlsx,.txt,.tsv"></label>
      <label class="f">Or lines, one for each stock: name, shares, average price<textarea data-text rows="5" placeholder="${"HAL 25 4200\nInfosys 40 1512.50\nNVDA 5 180 2025-03-14"}"></textarea><small>A date makes it a purchase on that day.</small></label>
      <div class="row end"><button class="btn" data-read>Read it</button></div></div><div class="stack" data-two hidden></div>`, { cls: "wide" });
  const one = $("[data-one]", d), two = $("[data-two]", d), S = { new: ["up", "new"], same: ["q", "already here"], differs: ["", "differs"], problem: ["down", "not read"] };
  const go = async (b, f) => { b.disabled = true; try { await f(); } catch (e) { say(e.message, "bad"); } b.disabled = false; };
  const read = async () => {
    const file = $("[data-file]", d).files[0], text = $("[data-text]", d).value.trim();
    if (!file && !text) throw new Error("Choose a file or paste some lines.");
    body = file ? { file: await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1] || ""); r.onerror = () => no(new Error("I can't read that file.")); r.readAsDataURL(file); }) } : { text };
    const r = await api("/portfolio/import", body); one.hidden = true; two.hidden = false;
    show(two, html`<p>${[r.new && `${plural(r.new, r.kind === "trades" ? "new trade" : "new holding")}`, r.same && `${r.same} already here`, r.differs && `${r.differs} that ${r.differs === 1 ? "differs" : "differ"} from what is written down`, r.problems && `${plural(r.problems, "line")} I couldn't read`].filter(Boolean).join(", ")}.</p>
      <div class="scroll" style="margin:0;padding:0;max-height:46dvh"><table class="tb"><thead><tr><th>Read as</th>${r.kind === "trades" ? html`<th style="text-align:left">What</th>` : ""}<th>Shares</th><th>Price</th><th style="text-align:left"></th></tr></thead><tbody>${r.rows.map((x) => html`<tr><td>${x.id ? html`<b>${x.symbol}</b> <span class="q small">${x.name}</span>` : html`<span class="q">${x.text}</span>`}</td>${r.kind === "trades" ? html`<td style="text-align:left">${x.side === "sell" ? "Sold" : x.date ? "Bought" : "Owned"}${x.date ? ` ${day(x.date, true)}` : ""}</td>` : ""}<td class="n">${x.quantity == null ? "–" : count(x.quantity)}</td><td class="n">${x.price == null ? "–" : money(x.price, x.currency)}</td><td style="text-align:left;white-space:normal"><span class="${S[x.state][0]}">${S[x.state][1]}</span>${x.note && x.state !== "same" ? html` <span class="q small">${x.note}</span>` : ""}</td></tr>`)}</tbody></table></div>
      ${r.differs ? html`<label class="row"><input type="checkbox" data-rep> Also change the ${r.differs} that ${r.differs === 1 ? "differs" : "differ"} to what is in here</label>` : ""}
      <div class="row end"><button class="btn quiet" data-back>Back</button><button class="btn" data-save>Add ${r.new}</button></div>`);
    const save = $("[data-save]", two), rep = $("[data-rep]", two), n = () => r.new + (rep?.checked ? r.differs : 0), word = () => { save.textContent = n() ? `Add ${n()}` : "Nothing to add"; save.disabled = !n(); };
    word(); if (rep) rep.onchange = word; $("[data-back]", two).onclick = () => { two.hidden = true; one.hidden = false; };
    save.onclick = () => go(save, async () => { const k = await api("/portfolio/import", { ...body, save: true, replace: !!rep?.checked }); d.close(); await done(`${plural(k.saved, k.kind === "trades" ? "trade" : "holding")} written down`, then); then?.(); });
  };
  $("[data-read]", d).onclick = (e) => go(e.target, read);
}
