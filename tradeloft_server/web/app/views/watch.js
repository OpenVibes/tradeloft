import { $, $$, api, ahead, C, P, day, done, duck, fields, finder, html, href, label, menu, node, num, on, pct, plural, raw, say, show, spark, state, sure, trend, way, when, low, minus } from "../parts.js";
import { addWatch, askAgent, drawBatten, loadLists, newList } from "../parts.js";
import { calm, simple } from "../core.js";
import { drawStock } from "../chart.js";

const ORDER = { up: 3, recovering: 2, weakening: 1, down: 0 };
const SORT = { own: ["My order", () => 0], move: ["Today's move", (a, b) => Math.abs(b.quote?.pct ?? 0) - Math.abs(a.quote?.pct ?? 0)], best: ["Best today", (a, b) => (b.quote?.pct ?? -99) - (a.quote?.pct ?? -99)], trend: ["Trend", (a, b) => (ORDER[b.trend?.state] ?? -1) - (ORDER[a.trend?.state] ?? -1)], month: ["Best month", (a, b) => (b.past?.["1M"] ?? -99) - (a.past?.["1M"] ?? -99)], name: ["Name", (a, b) => a.name.localeCompare(b.name)] };

const tile = (x, i) => html`<button class="tile" data-do="peek" data-id="${x.id}" data-i="${i}" aria-selected="${state.picked.has(x.id)}">
  <span class="top"><span><span class="sym">${label(x)}</span><span class="nm" style="display:block">${label(x) === x.name ? x.unit || (x.market === "IN" ? "India" : "") : x.name}</span></span><span class="pr">${P(x.id, x.quote, x)}${C(x.id, x.quote)}</span></span>
  ${spark(x.spark, { w: 220, h: 44, trend: x.trend?.state, fluid: true })}
  <span class="foot">${trend(x.trend)}<span>${x.note || (x.next ? `${{ results: "Results", dividend: "Dividend", split: "Split", bonus: "Bonus" }[x.next.kind] || "Meeting"} ${ahead(x.next.d)}` : "")}</span></span></button>`;
const table = (xs) => html`<div class="scroll"><table class="tb"><thead><tr><th>Stock</th><th>Price</th><th>Today</th><th>Week</th><th>Month</th><th style="text-align:left">Trend</th><th>Since you added it</th><th>News, 7 days</th><th style="text-align:left">Note</th></tr></thead><tbody>${xs.map((x) => html`<tr><td><a href="${href(x)}"><b>${label(x)}</b></a> <span class="q small">${label(x) === x.name ? "" : x.name}</span></td><td>${P(x.id, x.quote, x)}</td><td>${C(x.id, x.quote)}</td><td class="n ${way(x.past?.["1W"])}">${pct(x.past?.["1W"])}</td><td class="n ${way(x.past?.["1M"])}">${pct(x.past?.["1M"])}</td><td style="text-align:left">${trend(x.trend)}</td><td class="n ${way(x.since_added)}">${pct(x.since_added)}</td><td class="q">${x.news.up || x.news.down ? html`<span class="up">${x.news.up} good</span>, <span class="down">${x.news.down} bad</span>` : x.news.flat || "–"}</td><td style="text-align:left" class="q small">${x.note}</td></tr>`)}</tbody></table></div>`;

export default async function watch(el, [n]) {
  await loadLists();
  const id = +n || state.lists[0].id;
  let doc = await api(`/lists/${id}`), sort = localStorage.sort || "own", look = localStorage.look || (simple() ? "table" : "tiles"), at = -1;
  const items = () => sort === "own" ? doc.items : [...doc.items].sort(SORT[sort][1]);
  const draw = () => {
    const xs = items(), up = xs.filter((x) => x.quote?.pct > 0.05).length, dn = xs.filter((x) => x.quote?.pct < -0.05).length;
    show(el, html`<div class="head"><h1 style="flex:1">${doc.list.name}</h1><label class="finder" style="width:min(300px,100%)"><span class="sr">Add a stock</span><input id="add" placeholder="Add a stock, metal or index"></label></div>
      <div class="row bar2" style="margin-bottom:20px"><div class="seg">${state.lists.map((l) => html`<a href="#/watch/${l.id}" ${l.id === id ? raw(`aria-current="page"`) : ""}>${l.name}</a>`)}<button data-do="addList" aria-label="New list">+</button></div>
        <span class="q grow">${xs.length ? `${up} up, ${dn} down ${doc.when}` : ""}</span>
        <label class="row q small">Sort <select id="sort" style="width:auto;min-height:36px;padding:4px 10px">${Object.entries(SORT).map(([k, v]) => html`<option value="${k}" ${k === sort ? raw("selected") : ""}>${v[0]}</option>`)}</select></label>
        <div class="seg"><button data-do="look" data-v="tiles" aria-pressed="${look === "tiles"}">Tiles</button><button data-do="look" data-v="table" aria-pressed="${look === "table"}">Table</button></div>
        <button class="btn quiet tiny" data-do="listMenu">List</button></div>
      ${!xs.length ? html`<div class="empty">${duck()}<h3>This list is empty</h3><p>Type a name in the box above. Tradeloft then follows its price, news, filings and trend all the time.</p></div>` : look === "table" ? table(xs) : html`<div class="tiles">${xs.map(tile)}</div><p class="q small" style="margin-top:16px">J and K move, Enter opens, C picks for comparing. Click a tile for a quick look.</p>`}`);
    finder($("#add", el), async (x) => { await api("/follow", { stocks: [x.id], list: id }); say(`Following ${label(x)}. Prices and news arrive within a minute.`); await again(); });
    $("#sort", el).onchange = (e) => { sort = localStorage.sort = e.target.value; draw(); };
    tray(el);
  };
  const again = async () => { doc = await api(`/lists/${id}`); draw(); };
  on({
    look(b) { look = localStorage.look = b.dataset.v; draw(); }, addList: () => newList((l) => { location.hash = `#/watch/${l.id}`; }),
    listMenu(b) { menu(b, [["Rename", async () => { const v = prompt("New name", doc.list.name); if (v?.trim()) { await api(`/lists/${id}`, { name: v.trim() }, "PATCH"); await loadLists(); again(); } }], ["Watch everything on it", () => addWatch(null, null)], ["Ask an agent about it", () => askAgent(doc.items.slice(0, 12))], state.lists.length > 1 && ["Remove this list", async () => { if (await sure("Remove this list?", `${plural(doc.items.length, "stock")} on it stop being followed, unless another list has them. You can undo it.`, "Remove the list")) { await api(`/lists/${id}`, undefined, "DELETE"); await loadLists(); location.hash = "#/watch"; done("List removed"); } }]]); },
    peek(b, ev) { if (ev?.shiftKey) pick(b.dataset.id); else quick(b, items().find((x) => x.id === b.dataset.id), again); },
  });
  draw();
  const pick = (i) => { state.picked.has(i) ? state.picked.delete(i) : state.picked.add(i); $$(".tile", el).forEach((t) => t.setAttribute("aria-selected", state.picked.has(t.dataset.id))); tray(el); };
  const keys = (e) => {
    if (e.target.closest("input,textarea,select,dialog") || e.metaKey || e.ctrlKey) return;
    const ts = $$(".tile", el); if (!ts.length) return;
    if (e.key === "j" || e.key === "k") { at = Math.max(0, Math.min(ts.length - 1, at + (e.key === "j" ? 1 : -1))); ts.forEach((t, i) => t.classList.toggle("at", i === at)); ts[at].scrollIntoView({ block: "nearest" }); ts[at].focus({ preventScroll: true }); }
    else if (e.key === "c" && at >= 0) pick(ts[at].dataset.id);
  };
  addEventListener("keydown", keys);
  let t; return { on: (e) => { if (["close", "follow", "news"].includes(e.kind) && !$("dialog[open]")) { clearTimeout(t); t = setTimeout(() => $("#add", el)?.value || again(), 1500); } }, stop: () => { removeEventListener("keydown", keys); $(".tray")?.remove(); } };
}

export function tray(el) {
  $(".tray")?.remove(); const n = state.picked.size; if (!n) return;
  document.body.append(node(html`<div class="tray"><span>${n < 2 ? "Pick one more to compare" : `${n} picked`}</span><button class="q" data-do="unpick">Clear</button><a class="btn tiny" ${n < 2 ? raw(`style="opacity:.45;pointer-events:none"`) : ""} href="#/compare/${[...state.picked].join(",")}">Compare</a></div>`));
}
on({ unpick() { state.picked.clear(); $$(".tile").forEach((t) => t.setAttribute("aria-selected", false)); $(".tray")?.remove(); }, pick(b) { const i = b.dataset.id; state.picked.has(i) ? state.picked.delete(i) : state.picked.add(i); b.textContent = state.picked.has(i) ? "Picked" : "Pick to compare"; tray(); } });

// a tile grows into a quick look from exactly where it sits, and folds back into it
const SPRING = "linear(0, .009, .035 2.1%, .141, .281 6.7%, .723 12.900%, .938 16.700%, 1.017, 1.077, 1.121, 1.149 24.300%, 1.159, 1.163, 1.161, 1.154 29.900%, 1.129 32.800%, 1.051 39.600%, 1.017 43.100%, .991, .977 51%, .974 53.800%, .975 57.100%, .997 69.800%, 1.003 76.900%, 1.004 83.800%, 1)";
async function quick(from, x, again) {
  const d = node(html`<dialog class="peek" aria-label="${x.name}"><div class="card"><div class="stock"><div><h2 style="font-size:28px">${x.name}</h2><p class="sub" style="margin-top:4px">${trend(x.trend)}${x.trend?.since ? html`<span>since ${day(x.trend.since)}</span>` : ""}</p></div><div class="right"><span style="font-size:30px;font-weight:640;font-stretch:78%">${P(x.id, x.quote, x)}</span> ${C(x.id, x.quote)}</div></div><div class="plot"></div><p data-why class="q">Reading…</p><div class="row"><a class="btn" href="${href(x)}">Open ${label(x)}</a><button class="btn quiet" data-do="pick" data-id="${x.id}">${state.picked.has(x.id) ? "Picked" : "Pick to compare"}</button><button class="btn quiet" data-note>${x.note ? "Edit note" : "Add a note"}</button><span class="grow"></span><button class="link small" data-off>Stop following</button></div></div></dialog>`);
  document.body.append(d); d.showModal();
  const card = $(".card", d), w = Math.min(680, innerWidth - 24); card.style.width = w + "px";
  const hgt = card.offsetHeight; Object.assign(card.style, { left: (innerWidth - w) / 2 + "px", top: Math.max(12, (innerHeight - hgt) / 2.200) + "px" });
  const box = () => { const a = card.getBoundingClientRect(), r = from.getBoundingClientRect(); return { transform: `translate(${r.left - a.left}px, ${r.top - a.top}px)`, clipPath: `inset(0 ${Math.max(0, a.width - r.width)}px ${Math.max(0, a.height - r.height)}px 0 round 10px)` }; };
  const full = { transform: "none", clipPath: "inset(0 0 0 0 round 15px)" };
  const ease = CSS.supports("animation-timing-function", "linear(0, 1)") ? SPRING : "cubic-bezier(.2,.9,.2,1)";
  let anim = calm() ? null : card.animate([box(), full], { duration: 620, easing: ease.replace(/1\.1\d+/g, (m) => (1 + (m - 1) * .35).toFixed(3)) });
  from.style.visibility = "hidden"; let ch;
  const close = async () => {
    d.onclick = null;
    if (!calm()) { const now = { transform: getComputedStyle(card).transform, clipPath: getComputedStyle(card).clipPath }; anim?.cancel(); anim = card.animate([now.clipPath === "none" ? full : now, box()], { duration: 260, easing: "cubic-bezier(.3,0,.1,1)", fill: "forwards" }); await anim.finished.catch(() => {}); }
    from.style.visibility = ""; ch?.stop(); d.close(); d.remove(); from.focus({ preventScroll: true });
  };
  d.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  d.onclick = (e) => { if (e.target === d) close(); if (e.target.closest("a.btn")) { from.style.visibility = ""; ch?.stop(); d.remove(); } };
  $("[data-off]", d).onclick = async () => { await api("/unfollow", { stocks: [x.id] }); await close(); await done(`Stopped following ${label(x)}`, again); again(); };
  $("[data-note]", d).onclick = async () => { const v = prompt(`Note on ${label(x)}`, x.note || ""); if (v != null) { await api(`/lists/${location.hash.split("/")[2] || state.lists[0].id}/items/${encodeURIComponent(x.id)}`, { note: v }, "PATCH"); await close(); again(); } };
  const [c, s] = await Promise.all([api(`/stocks/${encodeURIComponent(x.id)}/chart?span=6M`), api(`/stocks/${encodeURIComponent(x.id)}`)]).catch(() => []);
  if (!d.open || !c) return;
  if (c.bars.length) ch = drawStock($(".plot", d), c, x, { h: 210 });
  $("[data-why]", d).textContent = minus(s.explain?.text);
}
