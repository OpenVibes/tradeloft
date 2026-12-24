import { $, $$, api, ahead, askAgent, C, P, day, done, duck, fields, finder, html, href, label, num, on, pct, plural, raw, say, show, state, sure, trend, way, when, big, low, minus } from "../parts.js";
import { SERIES, triangle } from "../draw.js";
import { drawLines } from "../chart.js";
import { fig } from "./stock.js";

const H = ["1D", "1W", "1M", "1Y", "5Y", "10Y"], HW = { "1D": "A day", "1W": "A week", "1M": "A month", "1Y": "A year", "5Y": "5 years", "10Y": "10 years" };
const cell = (h, win) => html`<td class="z ${win ? "win" : ""}" style="text-align:left"><span class="say">${h.word}</span><br><span class="q small n">${h.chance != null ? `${Math.round(h.chance)} in 100` : h.case ? `${pct(h.case.cases.middle.a_year, 0)} a year` : "–"}</span></td>`;

/** The side-by-side table of horizons, also used inside pages. */
export const horizonTable = (d, o = {}) => html`<div class="scroll"><table class="tb cmp"><thead><tr><th></th><th></th><th colspan="3" class="z">Mostly noise</th><th class="z">Trend</th><th colspan="2" class="z">The business</th></tr><tr><th>Stock</th><th style="text-align:left">Trend now</th>${H.map((h) => html`<th class="z" style="text-align:left">${HW[h]}</th>`)}</tr></thead>
  <tbody>${d.items.map((x, i) => html`<tr><td><span class="dot" style="--c:${SERIES[i]}"></span><a href="${href(x)}"><b>${label(x)}</b></a> ${C(x.id, x.quote)}<br><span class="q small">${P(x.id, x.quote, x)}</span></td><td style="text-align:left">${trend(x.trend)}</td>${x.horizons.map((h) => cell(h, d.best[h.h]?.id === x.id))}</tr>`)}</tbody>
  ${o.bare ? "" : html`<tfoot><tr><th style="text-align:left">Clearly ahead</th><td></td>${H.map((h) => { const b = d.best[h], x = d.items.find((z) => z.id === b?.id); return html`<td class="z small" style="text-align:left" title="${b?.why || ""}">${x ? html`<b>${label(x)}</b>` : html`<span class="q">Too close to call</span>`}</td>`; })}</tr></tfoot>`}</table></div>`;

export default async function compare(el, [arg], o = {}) {
  const saved = o.saved ? (await api(`/comparisons/${arg}`)).comparison : null;
  let ids = saved ? saved.stocks.map((s) => s.id) : (arg || "").split(",").map(decodeURIComponent).filter(Boolean), span = "1Y", d = saved?.live, ch, cells = saved?.cells || [], sym = {};
  const load = async () => { if (ids.length > 1) d = await api(`/compare?stocks=${encodeURIComponent(ids.join(","))}&span=${span}`); };
  const go = () => { const h = "#/compare/" + ids.join(","); if (!saved && location.hash !== h) history.replaceState(null, "", h); };
  if (!saved) await load();
  const picker = () => html`<div class="row" style="margin:0 0 24px">${ids.map((i, k) => html`<span class="chip" style="padding-right:4px"><span class="dot" style="--c:${SERIES[k]};margin:0"></span>${sym[i] || i.split(":").pop()}<button data-do="cmpDrop" data-id="${i}" aria-label="Take ${i} out" style="padding:0 6px;font-size:18px;line-height:1">×</button></span>`)}${ids.length < 8 ? html`<label class="finder" style="width:230px"><span class="sr">Add a stock</span><input id="cadd" placeholder="${ids.length ? "Add another" : "First stock"}"></label>` : ""}</div>`;
  const plot = () => {
    ch?.stop(); const read = $("[data-read]", el), rest = d.lines.shortened ? `From ${day(d.lines.start, true)}, the first day all of them traded` : `Total return from ${day(d.lines.start, true)}, dividends included`;
    read.textContent = rest;
    ch = drawLines($(".plot", el), d.lines, sym, { h: 330, colors: Object.fromEntries(ids.map((i, k) => [i, SERIES[k]])), read: (p) => { read.textContent = p ? `${day(p.d, true)}: ${ids.filter((i) => p.v[i] != null).map((i) => `${sym[i]} ${pct(p.v[i], 0)}`).join(", ")}` : rest; } });
    $$("[data-only]", el).forEach((k) => { k.onpointerenter = () => ch.only(k.dataset.only); k.onpointerleave = () => ch.only(null); });
  };
  const draw = () => {
    if (d) { sym = Object.fromEntries(d.items.map((x) => [x.id, label(x)])); ids = d.items.map((x) => x.id); }
    if (ids.length < 2 || !d) {
      show(el, html`<h1>Compare</h1><p class="q" style="margin:10px 0 24px;font-size:19px;max-width:640px">Put two to eight stocks side by side over a day, a week, a month, a year, five years and ten.</p>${picker()}<div class="empty">${duck()}<h3>${ids.length ? "Add one more" : "Pick at least two"}</h3><p>Or press C on tiles in your watchlist.</p></div><section data-saved></section>`);
      savedList($("[data-saved]", el));
    } else {
      const qs = [...new Set(cells.map((c) => c.q))], splits = d.items.filter((x) => x.split), top = Math.max(1, ...splits.flatMap((x) => [Math.abs(x.split.profit), Math.abs(x.split.price_paid), Math.abs(x.split.dividends)]));
      show(el, html`<div class="head"><h1 style="flex:1">${saved ? saved.name : d.items.map(label).slice(0, 3).join(", ") + (d.items.length > 3 ? ` and ${d.items.length - 3} more` : "")}</h1>${saved?.status === "draft" ? html`<button class="btn" data-do="keep">Keep it</button>` : ""}<button class="btn ${saved ? "quiet" : ""}" data-do="saveCmp">${saved ? "Edit" : "Save"}</button><button class="btn quiet" data-do="askCmp">Ask an agent</button>${saved ? html`<button class="btn quiet" data-do="dropCmp">Remove</button>` : ""}</div>
        ${saved ? html`<p class="q" style="font-size:19px;margin-bottom:18px;max-width:760px">${saved.question}</p>${saved.verdict ? html`<div class="panel" style="margin-bottom:26px"><p class="verdict">${saved.verdict}</p><p class="q small" style="margin-top:10px">${saved.verdict_by}, ${day(saved.updated_at)}. ${Object.entries(saved.picks).map(([h, i]) => `For ${low(HW[h])}: ${sym[i] || i}. `).join("")}Since then: ${saved.stocks.map((s, i) => html`${i ? ", " : ""}${s.symbol} ${html`<span class="n ${way(s.since_pct)}">${pct(s.since_pct)}</span>`}`)}</p></div>` : ""}` : picker()}
        ${horizonTable(d)}
        <section><header><h2>From the same day</h2><p class="q" data-read></p><div class="seg">${["6M", "1Y", "3Y", "5Y", "10Y"].map((s) => html`<button data-do="cspan" data-v="${s}" aria-pressed="${s === span}">${s}</button>`)}</div></header><div class="chart"><div class="plot" style="height:330px"></div><div class="cap"><span class="row" style="gap:4px 16px">${d.items.map((x, i) => html`<span class="key" data-only="${x.id}" style="--c:${SERIES[i]}">${label(x)}</span>`)}</span><a class="q" href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">Charts by TradingView</a></div></div></section>
        ${d.table.length ? html`<section><header><h2>Figures</h2><p class="q">${d.same_currency ? "" : "Market values are in each stock's own currency."}</p></header><div class="scroll"><table class="tb"><thead><tr><th></th>${d.items.map((x) => html`<th>${label(x)}</th>`)}</tr></thead><tbody>${d.table.map((r) => html`<tr title="${r.about}"><th scope="row">${r.label}</th>${d.items.map((x) => html`<td class="n">${r.values[x.id] == null ? html`<span class="q">–</span>` : fig(r.key, { value: r.values[x.id], unit: r.unit }, x.currency)}</td>`)}</tr>`)}
          <tr><th scope="row">Business checks passed</th>${d.items.map((x) => { const k = x.health.filter((h) => h.ok != null); return html`<td class="n">${k.length ? `${k.filter((h) => h.ok).length} of ${k.length}` : "–"}</td>`; })}</tr><tr><th scope="row">Worst fall in the data</th>${d.items.map((x) => html`<td class="n">${pct(x.worst_fall.pct, 0)}</td>`)}</tr><tr><th scope="row">A normal year swings</th>${d.items.map((x) => html`<td class="n">±${num(x.swing.year_pct, 0)}%</td>`)}</tr></tbody></table></div></section>` : ""}
        <div class="half" style="margin-top:46px">${splits.length ? html`<section style="margin:0"><header><h2>Where three years of return came from</h2></header><table class="tb"><thead><tr><th>A year</th><th>Profit grew</th><th>Price paid for it</th><th>Dividends</th><th>Total</th></tr></thead><tbody>${splits.map((x) => html`<tr><th scope="row">${label(x)}</th>${["profit", "price_paid", "dividends"].map((k) => html`<td class="n ${way(x.split[k])}">${pct(x.split[k], 0)}<span style="display:block;height:4px;border-radius:2px;margin:3px 0 0 auto;background:currentColor;opacity:.6;width:${(Math.abs(x.split[k]) / top * 100).toFixed(0)}%"></span></td>`)}<td class="n"><b>${pct(x.split.total, 0)}</b></td></tr>`)}</tbody></table><p class="q small" style="margin-top:9px">Profit growth times the change in what a buyer pays for it, plus dividends. Growth can repeat; paying more for the same profit usually can't.</p></section>` : html`<div></div>`}
          ${d.correlation.pairs.length ? html`<section style="margin:0"><header><h2>Do they move together?</h2></header>${triangle({ ids, pairs: d.correlation.pairs }, sym)}<p class="q small" style="margin-top:9px">${d.correlation.note}</p></section>` : ""}</div>
        <section><header><h2>Same questions for each</h2><p class="q">${qs.length ? "" : "Ask one thing of all of them. You or an agent fills it in."}</p><button class="btn quiet tiny" data-do="addQ">Add a question</button></header>${qs.length ? html`<div class="scroll"><table class="tb qa"><thead><tr><th></th>${d.items.map((x) => html`<th style="text-align:left">${label(x)}</th>`)}</tr></thead><tbody>${qs.map((q) => html`<tr><th scope="row">${q}</th>${d.items.map((x) => { const c = cells.find((z) => z.q === q && z.id === x.id); return html`<td>${c ? html`${c.text} <span class="q small">${c.by}${c.url ? html`, <a href="${c.url}" target="_blank" rel="noopener noreferrer">source</a>` : ""}</span>` : html`<span class="q">–</span>`}</td>`; })}</tr>`)}</tbody></table></div>` : ""}</section>`);
      plot();
    }
    const add = $("#cadd", el); if (add) finder(add, async (x) => { if (ids.includes(x.id)) return; ids.push(x.id); sym[x.id] = label(x); go(); await load(); draw(); });
  };
  on({
    async cmpDrop(b) { ids = ids.filter((i) => i !== b.dataset.id); go(); d = null; await load(); draw(); }, async cspan(b) { span = b.dataset.v; await load(); const t = scrollY; draw(); scrollTo(0, t); },
    askCmp: () => askAgent(d.items, `Compare ${d.items.map(label).join(", ")}. Which is worth its price for the next five years, and what would prove that wrong? Fill in the same questions for each and save the comparison.`),
    async keep() { await api(`/comparisons/${saved.id}/keep`, {}); saved.status = "kept"; draw(); say("Kept"); },
    async dropCmp() { if (await sure("Remove this comparison?", "You can undo it.", "Remove it")) { await api(`/comparisons/${saved.id}`, undefined, "DELETE"); location.hash = "#/research/comparisons"; done("Comparison removed"); } },
    async saveCmp() {
      const cols = (await api("/collections")).collections, m = await import("../core.js");
      const q = m.ask(saved ? "Edit the comparison" : "Save this comparison", html`<form class="stack" data-do="storeCmp"><label class="f">Name<input name="name" required maxlength="120" value="${saved?.name || d.items.map(label).join(", ")}"></label><label class="f">The question it answers<input name="question" maxlength="300" value="${saved?.question || ""}" placeholder="Which is worth its price for five years?"></label><label class="f">What you make of it<textarea name="verdict" rows="4">${saved?.verdict || ""}</textarea></label>${saved ? "" : html`<label class="f">Collection <small>optional</small><input name="collection" list="cols"><datalist id="cols">${cols.map((c) => html`<option value="${c.name}">`)}</datalist></label>`}<div class="row end"><button class="btn">Save</button></div></form>`);
      on({ async storeCmp(f) { const v = fields(f); const r = saved ? await api(`/comparisons/${saved.id}`, v, "PATCH") : await api("/comparisons", { ...v, stocks: ids, cells }); q.close(); say("Saved"); if (saved) { Object.assign(saved, { name: v.name, question: v.question, verdict: v.verdict, verdict_by: state.user.name || "You" }); draw(); } else location.hash = `#/comparison/${r.comparison.id}`; } });
    },
    async addQ() {
      const m = await import("../core.js");
      const q = m.ask("Ask the same of each", html`<form class="stack" data-do="storeQ"><label class="f">Question<input name="q" required maxlength="160" placeholder="Who pays them?"></label>${d.items.map((x) => html`<label class="f">${x.name}<input name="${x.id}" maxlength="600"></label>`)}<div class="row end"><button class="btn quiet" type="button" data-agent>Let an agent fill it in</button><button class="btn">Add</button></div></form>`);
      $("[data-agent]", q).onclick = () => { const t = $("[name=q]", q).value; q.close(); askAgent(d.items, `Answer the same question for each of ${d.items.map(label).join(", ")}: ${t || "…"} Save it as a comparison with a source for each answer.`); };
      on({ async storeQ(f) { const v = fields(f); for (const x of d.items) if (v[x.id]) cells.push({ q: v.q, question: v.q, id: x.id, stock: x.id, text: v[x.id], url: "", by: state.user.name || "You" }); q.close(); if (saved) await api(`/comparisons/${saved.id}`, { cells: cells.map((c) => ({ ...c, question: c.q, stock: c.id })) }, "PATCH"); else say("Added. Save the comparison to keep it."); draw(); } });
    },
  });
  draw();
  return { stop: () => ch?.stop() };
}
export const saved = (el, [n]) => compare(el, [n], { saved: true });
export async function savedList(el) {
  const cs = (await api("/comparisons")).comparisons; if (!cs.length) return;
  show(el, html`<header><h2>Saved</h2></header>${cmpList(cs)}`);
}
export const cmpList = (cs) => html`<ul class="pages">${cs.map((c) => html`<li><h3><a href="#/comparison/${c.id}">${c.name}</a></h3><p>${c.question}</p><div class="m">${c.status === "draft" ? html`<span class="chip look">Draft by ${c.by}</span>` : html`<span>${c.by}</span>`}<span>${day(c.updated_at)}</span><span>${c.stocks.map((s, i) => html`${i ? ", " : ""}${s.symbol} ${html`<span class="n ${way(s.since_pct)}">${pct(s.since_pct)}</span>`}`)} since</span></div></li>`)}</ul>`;
