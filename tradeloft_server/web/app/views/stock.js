import { $, $$, api, addDuck, addWatch, ahead, askAgent, big, C, P, day, decide, decisionRow, done, drawBatten, duck, duckMenu, duckRow, fields, followMenu, html, href, label, loadLists, money, num, on, pct, plural, price, raw, say, show, spark, state, stories, trend, way, when, low, minus } from "../parts.js";
import { simple, srcline, SOURCES, tint } from "../core.js";
import { sides, years } from "../draw.js";
import { given } from "./coin.js";
import { count, Gain, own, sumOf } from "./portfolio.js";
import { drawDay, drawStock, readline } from "../chart.js";

const SPANS = [["1D", "1D"], ["1M", "1M"], ["6M", "6M"], ["1Y", "1Y"], ["5Y", "5Y"], ["10Y", "10Y"]];
const FIG = [["mcap", 0], ["pe", 1], ["pe_median", 1], ["pb", 1], ["roe", 1], ["roce", 1], ["margin", 1], ["op_margin", 1], ["sales_3y", 1], ["profit_3y", 1], ["sales_yoy", 1], ["profit_yoy", 1], ["debt_equity", 2], ["cover", 1], ["yield", 1], ["fcf_yield", 1], ["cash_profit", 0], ["dilution", 1]];
export const fig = (k, m, cur) => k === "mcap" ? big(m.value, cur) : k === "cover" && m.value > 100 ? "100+ x" : html`${num(m.value, (FIG.find((f) => f[0] === k) || [0, 1])[1])}<small>${m.unit.startsWith("%") ? m.unit : " " + m.unit}</small>`;
const TICK = { up: `<svg viewBox="0 0 14 14" width="16" height="16"><path d="M2 10L7 4l5 6" fill="none" stroke="var(--up)" stroke-width="2.400" stroke-linecap="round"/></svg>`, down: `<svg viewBox="0 0 14 14" width="16" height="16"><path d="M2 4l5 6 5-6" fill="none" stroke="var(--down)" stroke-width="2.400" stroke-linecap="round"/></svg>`, flat: `<svg viewBox="0 0 14 14" width="16" height="16"><path d="M2 7h10" stroke="var(--quiet)" stroke-width="2.400" stroke-linecap="round"/></svg>` };

/** Your own shares of it, in one line of figures. */
const holding = (h) => html`<dl class="figs mine"><div><dt>You own</dt><dd>${count(h.quantity, h)}<small> ${h.paid ? `${h.symbol} for ${given(h.paid)}` : `at ${money(h.average, h.currency)}`}</small></dd></div><div><dt>Worth</dt><dd>${h.value == null ? "–" : sumOf(h.value, h.currency)}</dd></div><div><dt>Gain</dt><dd>${Gain(h.gain, h.currency)}<small> ${pct(h.gain_pct)}</small></dd></div>${h.beside ? html`<div><dt>${h.beside.market} since ${day(h.beside.since, true)}</dt><dd><span class="n">${pct(h.beside.market_pct)}</span></dd></div>` : h.dividends ? html`<div><dt>Dividends since you bought</dt><dd>${money(h.dividends, h.currency, { d: 0 })}</dd></div>` : ""}</dl>`;

export default async function stock(el, [id]) {
  const uri = encodeURIComponent(id);
  let s = await api(`/stocks/${uri}`), span = localStorage.span || "1Y", candles = localStorage.candles === "1", ch, bat, plan;
  if (!state.lists.length) await loadLists();
  const x = s.instrument, isStock = x.kind === "stock"; document.title = `${label(x)}, Tradeloft`;

  const chart = async () => {
    ch?.stop(); ch = null;
    const box = $(".plot", el), doc = await api(`/stocks/${uri}/chart?span=${span}`); if (!box.isConnected) return; box.replaceChildren();
    $$("[data-do=span]", el).forEach((b) => b.setAttribute("aria-pressed", b.dataset.v === span));
    const read = $(".read", el), rest = doc.intraday ? `Today, against the last close of ${price(doc.prev, x)}` : doc.bars.length ? `${pct((doc.bars.at(-1)[4] / doc.bars[0][4] - 1) * 100)} from ${day(doc.bars[0][0], true)} to ${day(doc.bars.at(-1)[0])}` : "";
    read.textContent = rest; const o = { h: box.clientHeight, candles, read: (p) => { read.textContent = p ? readline(p, x) : rest; } };
    if (doc.intraday ? doc.points.length < 2 : doc.bars.length < 2) return show(box, html`<p class="q" style="padding:40px">No prices for this span yet.</p>`);
    ch = doc.intraday ? drawDay(box, doc, x, o) : drawStock(box, doc, x, o);
    if (plan && !doc.intraday) levels();
    $("[data-cap]", el).hidden = !!doc.intraday;
  };
  const levels = () => ch?.levels([[plan.trigger, "entry", "chalk"], [plan.stop, "stop", "down"], [plan.target, "target", "up"]]);
  const again = async () => { s = await api(`/stocks/${uri}`); draw(); };

  const draw = () => {
    const t = s.trend, v = s.view, m = s.company.metrics || {}, e = s.explain, five = v?.horizons[4]?.case;
    show(el, html`
      <div class="stock"><div><h1>${x.name}</h1><p class="sub"><span>${x.id}</span>${x.sector ? html`<span>${x.sector}</span>` : x.unit ? html`<span>${x.unit}</span>` : ""}${t.state !== "none" ? html`<span>${trend(t)} since ${day(t.since)}</span>` : ""}</p>${s.notice ? html`<p class="notice ${s.notice.level === "watch" ? "alarm" : ""}">${s.notice.text}</p>` : ""}</div>
        <div class="right"><p class="row end" style="align-items:baseline"><span class="now">${P(x.id, s.quote, x)}</span><span class="ch">${C(x.id, s.quote, 2)}</span></p><p class="q small">${srcline(s.quote)}</p></div></div>
      ${e.text ? html`<p class="why">${minus(e.text)}</p>${e.stories?.length ? html`<p class="q small">Same hours, not proof: ${e.stories.slice(0, 2).map((n, i) => html`${i ? "; " : ""}<a href="${n.url}" target="_blank" rel="noopener noreferrer">${n.title}</a>`)}</p>` : ""}` : ""}
      <div class="row" style="margin:20px 0"><button class="btn" data-do="ask">Ask an agent</button><button class="btn quiet" data-do="follow">${s.on_lists.length ? "Following" : "Follow"}</button>${["stock", "etf", "crypto"].includes(x.kind) ? html`<button class="btn quiet" data-do="owned">${s.holding ? "Bought or sold" : "I own this"}</button>` : ""}<button class="btn quiet" data-do="watch">Watch</button><button class="btn quiet" data-do="cmp">Compare</button><button class="btn quiet" data-do="call">Write a decision</button></div>
      ${s.holding ? holding(s.holding) : ""}
      <div class="two" style="gap:36px"><div class="chart"><div class="tools"><span class="read" aria-live="off"></span><div class="seg">${SPANS.map(([k, w]) => html`<button data-do="span" data-v="${k}" aria-pressed="${k === span}">${w}</button>`)}</div><button class="chip" data-do="candles" aria-pressed="${candles}">Candles</button></div><div class="plot"></div><div class="cap" data-cap><span class="row" style="gap:4px 16px"><span class="key" style="--c:var(--weak)">50-day average</span><span class="key" style="--c:var(--back)">200-day average</span><span>Bottom strip: the trend's state each day</span></span><a class="q" href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">Charts by TradingView</a></div></div>
        <aside>${t.checks?.length ? html`<section><header><h2>Seven checks on the trend</h2></header><p class="q small" style="margin-bottom:8px">${t.for} point up, ${t.against} down. Five for two days turn it.</p><ul class="checks">${t.checks.map((c) => html`<li>${raw(TICK[c.way] || TICK.flat)}<span>${c.name}<small style="display:block">${c.text}</small></span></li>`)}</ul>${t.early ? html`<p class="chip look" style="white-space:normal;margin-top:12px">${t.early.text}</p>` : ""}${t.if_closed_now && t.if_closed_now.state !== t.state ? html`<p class="small" style="margin-top:10px">If today closed at this price it would count as ${low(t.if_closed_now.word)}.</p>` : ""}</section>` : html`<p class="q">${t.note || ""}</p>`}</aside></div>

      ${v ? html`<section><header><h2>${simple() ? "Six horizons" : "Six horizons, one curve"}</h2><p class="q">${simple() ? "How it compares with a typical stock, from a day to ten years." : "A thin strip bent by what is known, and held by your reasons. Higher is better than a typical stock."}</p></header><div data-bat></div><p class="q small" style="margin-top:9px">The first four are odds from signals with small, measured effects. The last two are arithmetic about growth and price, not a forecast. <button class="link" data-do="method">How this is made</button></p></section>` : ""}

      <section><header><h2>${simple() ? "Reasons for and against" : "Reasons that hold it in place"}</h2><p class="q">${s.ducks.length ? "" : "None yet."}</p><button class="btn quiet tiny" data-do="duck">Add a reason</button></header>${s.ducks.length ? html`<div class="half" style="gap:0 48px"><ul class="ev">${s.ducks.filter((d) => d.side === "for").map(duckRow)}</ul><ul class="ev">${s.ducks.filter((d) => d.side !== "for").map(duckRow)}</ul></div>` : html`<div class="empty">${duck()}<p>Write why you'd own it, and why you wouldn't. When Tradeloft can measure a reason, it checks it every day and tells you when it stops being true.</p></div>`}</section>

      ${five ? html`<section><header><h2>What today's price needs</h2></header><div class="what"><div class="ans" data-ans></div><div class="stack"><label class="slide"><span>Profit grows each year by <b data-g></b></span><input type="range" data-w="growth" min="-10" max="45" step="1"></label><label class="slide"><span>In the end the market pays <b data-p></b></span><input type="range" data-w="exit_pe" min="5" max="${Math.max(60, Math.ceil((m.pe?.value || 20) * 1.300))}" step="1"></label><p class="q small">${simple() ? "Move them and the sum changes." : "Move them and the far end of the curve bends."}</p></div></div></section>` : ""}

      ${isStock && s.company.have ? html`<section><header><h2>The business</h2><p class="q">Worked out from reported figures, ${s.company.basis}. Source: ${SOURCES[s.company.source] || s.company.source}. ${s.company.note}</p></header><dl class="figs">${FIG.filter(([k]) => m[k]).map(([k]) => html`<div title="${m[k].about}"><dt>${m[k].label}</dt><dd>${fig(k, m[k], x.currency)}</dd></div>`)}</dl>
        <div class="bars">${[["sales", "Sales"], ["profit", "Profit"], ["cash", "Free cash"]].map(([k, w]) => years(s.company.years.map((r) => ({ ...r, label: r.period.slice(0, 4) })), k, w, (z) => big(z, x.currency)))}${years(s.company.quarters.map((r) => ({ ...r, label: new Date(r.period).toLocaleDateString("en-GB", { month: "short" }) })), "profit", "Profit by quarter", (z) => big(z, x.currency))}</div>
        ${v?.health?.length ? html`<ul class="row" style="margin-top:22px;gap:8px 20px">${v.health.map((h) => html`<li class="mark ${h.ok == null ? "" : h.ok ? "checked" : "differs"}" ${h.ok == null ? raw(`style="--i:none"`) : ""}><span style="color:var(--chalk)">${h.ok === false ? html`<span class="q">Not: </span>` : ""}${h.text}</span></li>`)}</ul>` : ""}</section>` : isStock ? html`<section><header><h2>The business</h2></header><p class="q">${s.company.note}</p></section>` : ""}

      ${x.market === "IN" && isStock ? html`<section><header><h2>If you were to trade it</h2><p class="q">Entry, stop and size by your own rules. Arithmetic, not advice.</p></header><div class="panel" data-plan><button class="btn quiet" data-do="plan">Work out a plan</button></div></section>` : ""}

      <div class="half" style="margin-top:46px"><section style="margin:0"><header><h2>News and filings</h2></header>${stories(s.news.slice(0, 10), { not: x.id })}</section>
        <div>${s.ripple.length || s.why_it_matters.length ? html`<section style="margin:0 0 40px"><header><h2>${s.why_it_matters.length ? "Whom it moves" : "What moves it from outside"}</h2></header>${s.ripple.map((r) => html`<div class="story"><span><a href="${href(r.driver)}">${r.name}</a> moved ${pct(r.week_pct)} this week. That usually means ${html`<b class="n ${way(r.usual_pct)}">${pct(r.usual_pct)}</b>`} here.</span><span class="q small">${r.why || "They move together; no direct link known."}</span></div>`)}${s.why_it_matters.length ? sides(s.why_it_matters.slice(0, 9).map((r) => ({ name: r.name, v: r.usual_pct }))) : ""}</section>` : ""}
          ${s.next.length ? html`<section style="margin:0 0 40px"><header><h2>Dates</h2></header><ul class="lines">${s.next.map((d) => html`<li><span>${d.title}</span><span class="q">${ahead(d.d)}</span></li>`)}</ul></section>` : ""}
          ${s.pages.length ? html`<section style="margin:0 0 40px"><header><h2>Written about it</h2></header><ul class="lines">${s.pages.map((p) => html`<li><a class="grow" href="#/page/${p.slug}">${p.title}<small class="q small" style="display:block">${p.by}, ${day(p.updated_at)}${p.status === "draft" ? ", draft" : ""}</small></a></li>`)}</ul></section>` : ""}
          ${s.decisions.length ? html`<section style="margin:0 0 40px"><header><h2>Your calls on it</h2></header><ul>${s.decisions.map(decisionRow)}</ul></section>` : ""}
          ${s.peers.length ? html`<section style="margin:0"><header><h2>Its neighbours</h2><a class="link small" href="#/compare/${[x, ...s.peers.slice(0, 4)].map((p) => p.id).join(",")}">Compare them</a></header><ul class="lines">${s.peers.map((p) => html`<li><a class="grow" href="${href(p)}">${p.name}</a>${trend(p.trend, { bare: true })}${C(p.id, p.quote)}</li>`)}</ul></section>` : ""}</div></div>`);
    chart(); bat?.stop(); bat = v ? drawBatten($("[data-bat]", el), v, x, s.ducks, (d) => { const r = $(`[data-duck="${d.n}"]`, el); r?.scrollIntoView({ block: "center", behavior: "smooth" }); r?.animate([{ background: tint("chalk", .16) }, { background: "transparent" }], 1400); bat.poke(["1D", "1W", "1M", "1Y", "5Y", "10Y"].indexOf(d.horizon), d.side === "for" ? -.4 : .4); }) : null;
    if (five) whatIf(five);
  };

  const whatIf = (c0) => {
    const mid = c0.cases.middle, g = $("[data-w=growth]", el), p = $("[data-w=exit_pe]", el); let seq = 0, tm;
    g.value = Math.round(mid.growth); p.value = Math.round(mid.exit_pe ?? s.company.metrics.pe_median?.value ?? s.company.metrics.pe?.value ?? 20);
    const words = (hs) => {
      const [a, b] = hs, y = (h) => h.case.cases.middle.a_year;
      show($("[data-ans]", el), html`<p>With that, holding it returns <b class="${way(y(a), 0)}">${pct(y(a))}</b> a year over 5 years and <b class="${way(y(b), 0)}">${pct(y(b))}</b> over 10.</p><p class="q" style="font-size:17px;margin-top:12px">For a fair ${num(a.case.needs.for_return, 0)}% a year over 5 years, profit has to grow ${pct(a.case.needs.growth, 0)} every year.${a.case.needs.had != null ? ` The last three years it was ${pct(a.case.needs.had, 0)}.` : ""}</p>`);
    };
    const lab = () => { $("[data-g]", el).textContent = `${g.value}%`; $("[data-p]", el).textContent = `${p.value} times profit`; };
    lab(); words(s.view.horizons.slice(4));
    g.oninput = p.oninput = () => { lab(); clearTimeout(tm); const me = ++seq; tm = setTimeout(async () => { const r = await api(`/stocks/${uri}/what-if?growth=${g.value}&exit_pe=${p.value}`); if (me !== seq) return; words(r.horizons); bat?.set([...s.view.horizons.slice(0, 4), ...r.horizons]); }, 90); };
  };

  const showPlan = async (q = "") => {
    plan = await api(`/stocks/${uri}/plan${q}`); const o = plan.odds, H = plan.history, cap = plan.capital;
    show($("[data-plan]", el), html`<form class="cols" data-do="replan" style="margin-bottom:18px"><label class="f">Money for it<input name="capital" type="number" value="${cap}"></label><label class="f">Most you'd lose, %<input name="risk_pct" type="number" step=".1" value="${new URLSearchParams(q).get("risk_pct") || 1}"></label><label class="f">Entry<input name="entry" type="number" step="any" value="${plan.trigger}"></label><label class="f">Stop<input name="stop" type="number" step="any" value="${plan.stop}"></label><label class="f">Target<input name="target" type="number" step="any" value="${plan.target}"></label><div class="f" style="align-self:end"><button class="btn quiet">Work it out</button></div></form>
      <p>${plan.setup_today ? `Today's chart shows a ${plan.label}.` : "No setup on today's chart, so these are plain levels two normal days wide."} ${plan.quantity ? html`Buying <b>${plan.quantity}</b> puts in ${price(plan.puts_in, x)}. At the stop you lose ${price(plan.loses_at_stop, x)}, at the target you make ${price(plan.makes_at_target, x)}, less ${num(plan.charges_pct, 2)}% in charges.` : "With this money and risk not even one share fits."}${plan.market_size < 1 ? " Size is cut because the market is weak." : ""}</p>
      ${o.target_first != null ? html`<div class="odds" role="img" aria-label="Out of 100 replays: target first ${o.target_first}, stop first ${o.stop_first}, neither ${o.neither}"><span style="flex:${o.target_first};background:var(--up)">${Math.round(o.target_first)}</span><span style="flex:${o.neither};background:var(--mid)">${Math.round(o.neither)}</span><span style="flex:${o.stop_first};background:var(--down)">${Math.round(o.stop_first)}</span></div><p class="q small">Of 100 replays of its own last year, with the year's rise taken out: target first, neither within ${plan.holding_days} trading days, stop first. With the rise left in, the target comes first ${Math.round(o.with_trend.target_first)} times and the stop ${Math.round(o.with_trend.stop_first)}. To lose nothing the target has to win ${o.break_even} of every 100 that end at either. ${H?.times ? `This setup worked ${H.won} of ${H.times} times on this stock${H.few ? ", too few to mean much" : ""}.` : ""}</p>` : ""}`);
    if (span !== "1D") levels();
  };
  on({
    span(b) { span = localStorage.span = b.dataset.v; chart(); }, candles(b) { candles = !candles; localStorage.candles = candles ? "1" : ""; b.setAttribute("aria-pressed", candles); chart(); },
    ask: () => askAgent([x]), follow: (b) => followMenu(b, x, s.on_lists, again), watch: () => addWatch([x]), owned: () => own(s.holding ? { ...x, ...s.holding } : x, again, s.holding ? "buy" : "have"), call: () => decide(x, again), duck: () => addDuck(x, again), duckMenu: (b) => duckMenu(b, s.ducks.find((d) => d.n === +b.dataset.n), again),
    cmp() { location.hash = `#/compare/${[x, ...s.peers.slice(0, 2)].map((p) => p.id).join(",")}`; }, plan: () => showPlan(), replan(f) { const v = fields(f); return showPlan("?" + new URLSearchParams(Object.entries(v).filter(([, z]) => z !== ""))); }, method: () => { location.hash = "#/settings/method"; },
  });
  draw();
  const keys = (e) => { const i = "123456".indexOf(e.key); if (i >= 0 && !e.target.closest("input,textarea,select,dialog") && !e.metaKey && !e.ctrlKey) { span = localStorage.span = SPANS[i][0]; chart(); } };
  addEventListener("keydown", keys); addEventListener("again", again);
  return { on: async (e) => { if (e.kind === "prices" && e.ids?.includes(x.id)) { const q = (await api(`/quotes?ids=${uri}`)).quotes[x.id]; if (q && q.source !== "daily") ch?.now?.(q); } if (e.kind === "close" || (e.kind === "portfolio" && e.ids?.includes(x.id) && !$("dialog[open]")) || (e.kind === "page" && !$("dialog[open]"))) again(); }, stop: () => { ch?.stop(); bat?.stop(); removeEventListener("keydown", keys); removeEventListener("again", again); } };
}
