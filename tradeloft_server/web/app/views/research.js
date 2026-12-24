import { $, $$, api, C, P, day, decisionRow, done, drawBatten, duck, duckRow, fields, finder, html, href, label, num, on, pct, plural, raw, say, show, spark, state, sure, trend, when, menu, askAgent } from "../parts.js";
import { ask, esc } from "../core.js";
import { SERIES } from "../draw.js";
import { drawLines, drawStock, readline } from "../chart.js";
import { marked } from "../vendor/marked.js";
import DOMPurify from "../vendor/purify.js";
import { cmpList, horizonTable } from "./compare.js";

const KIND = { note: "Note", thesis: "Thesis", report: "Report", brief: "Daily note" };
export const pageList = (ps) => html`<ul class="pages">${ps.map((p) => html`<li><h3><a href="#/page/${p.slug}">${p.title}</a></h3><p>${p.excerpt}</p><div class="m">${p.status === "draft" ? html`<span class="chip look">Draft by ${p.by}</span>` : html`<span>${KIND[p.kind]} by ${p.by}</span>`}<span>${when(p.updated_at)}</span>${p.stocks.length ? html`<span>${p.stocks.slice(0, 4).map((s, i) => html`${i ? ", " : ""}<a href="${href(s)}">${s.symbol}</a>`)}</span>` : ""}${marks(p.marks)}</div></li>`)}</ul>`;
const marks = (m) => ["checked", "cited", "differs", "unproven"].filter((k) => m?.[k]).map((k) => html`<span class="mark ${k}">${m[k]} ${k}</span>`);

export default async function research(el, [part = "pages", slug]) {
  const cols = (await api("/collections")).collections;
  const nav = (now) => html`<nav class="index" aria-label="Research">${[["pages", "All pages"], ["briefs", "Daily notes"], ["comparisons", "Comparisons"], ["decisions", "Decisions"]].map(([k, w]) => html`<a href="#/research/${k}" ${k === now ? raw(`aria-current="page"`) : ""}>${w}</a>`)}<hr>${cols.map((c) => html`<a href="#/research/c/${c.slug}" ${c.slug === now ? raw(`aria-current="page"`) : ""}><span>${c.name}</span><span>${c.pages + c.comparisons + c.stocks}</span></a>`)}<a href="#" data-do="newCol">New collection</a></nav>`;
  const frame = (now, title, body, tools = "", about = "") => show(el, html`<div class="shelf">${nav(now)}<div><div class="head"><h1 style="flex:1">${title}</h1>${tools}</div>${about ? html`<p class="q" style="font-size:19px;margin:-4px 0 24px">${about}</p>` : ""}${body}</div></div>`);
  on({ newCol() { const d = ask("New collection", html`<form class="stack" data-do="saveCol"><label class="f">Name<input name="name" required maxlength="80" placeholder="Defence and shipbuilding"></label><label class="f">What belongs in it<input name="about" maxlength="300"></label><div class="row end"><button class="btn">Make it</button></div></form>`, { cls: "small" }); on({ async saveCol(f) { const r = await api("/collections", fields(f)); d.close(); location.hash = `#/research/c/${r.collection.slug}`; } }); } });
  if (part === "comparisons") { const cs = (await api("/comparisons")).comparisons; return void frame(part, "Comparisons", cs.length ? cmpList(cs) : html`<div class="empty">${duck()}<p>Compare two stocks and save it, or ask an agent to.</p></div>`, html`<a class="btn" href="#/compare">Compare stocks</a>`); }
  if (part === "decisions") { const ds = (await api("/decisions")).decisions; const again = () => research(el, ["decisions"]); addEventListener("again", again, { once: true }); return void frame(part, "Decisions", ds.length ? html`<ul style="max-width:820px">${ds.map(decisionRow)}</ul>` : html`<div class="empty">${duck()}<p>On a stock's page, press “Write a decision”. Later you see the price, the market and what you were thinking.</p></div>`, "", "What you decided, why, how sure you were, and what happened."); }
  if (part === "c") {
    const c = (await api(`/collections/${slug}`)).collection, again = () => research(el, ["c", slug]);
    frame(c.slug, c.name, html`${c.stocks.length ? html`<div class="tiles" style="margin-bottom:34px">${c.stocks.map((x) => html`<a class="tile" href="${href(x)}" style="text-decoration:none"><span class="top"><span class="sym">${label(x)}</span><span class="pr">${P(x.id, x.quote, x)}${C(x.id, x.quote)}</span></span>${spark(x.spark, { w: 220, h: 38, trend: x.trend?.state, fluid: true })}<span class="foot">${trend(x.trend)}</span></a>`)}</div>` : ""}${pageList(c.pages)}${c.comparisons.length ? html`<h2 style="margin:26px 0 14px">Side by side</h2>${cmpList(c.comparisons)}` : ""}${!c.pages.length && !c.comparisons.length && !c.stocks.length ? html`<div class="empty">${duck()}<p>Nothing in it yet. Add stocks here, or choose this collection when you save a page or comparison. Agents can use it by name.</p></div>` : ""}`,
      html`<button class="btn" data-do="newPage" data-col="${c.name}">Write a page</button><button class="btn quiet" data-do="colMenu">More</button>`, c.about);
    on({ colMenu(b) { menu(b, [["Add a stock", () => { const d = ask("Add a stock", html`<div class="finder"><input id="cst" placeholder="Name or symbol"></div><p class="hint" style="height:180px"></p>`, { cls: "small" }); finder($("#cst", d), async (x) => { await api(`/collections/${c.slug}/items`, { kind: "stock", ref: x.id }); d.close(); again(); }); $("#cst", d).focus(); }], ["Rename or describe", () => { const d = ask("Edit the collection", html`<form class="stack" data-do="editCol"><label class="f">Name<input name="name" required value="${c.name}"></label><label class="f">What belongs in it<input name="about" value="${c.about}"></label><div class="row end"><button class="btn">Save</button></div></form>`, { cls: "small" }); on({ async editCol(f) { await api(`/collections/${c.slug}`, fields(f), "PATCH"); d.close(); again(); } }); }], ["Compare its stocks", () => { location.hash = `#/compare/${c.stocks.slice(0, 8).map((s) => s.id).join(",")}`; }], ["Remove the collection", async () => { if (await sure("Remove this collection?", "Its pages, comparisons and stocks stay. You can undo it.", "Remove it")) { await api(`/collections/${c.id}`, undefined, "DELETE"); location.hash = "#/research"; done("Collection removed"); } }]]); } });
    return;
  }
  const briefs = part === "briefs"; let q = "";
  const load = async () => { const ps = (await api(`/pages?kind=${briefs ? "brief" : ""}&q=${encodeURIComponent(q)}`)).pages.filter((p) => briefs || p.kind !== "brief"); show($("[data-ps]", el), ps.length ? pageList(ps) : html`<div class="empty">${duck()}<h3>${q ? "Nothing found" : briefs ? "No daily notes yet" : "Nothing written yet"}</h3><p>${briefs ? "Tradeloft writes one at 8:45 and one at 16:15 on trading days." : "Write a page, or ask an agent a question. What it finds lands here as a draft."}</p></div>`); };
  frame(part, briefs ? "Daily notes" : "Research", html`<div data-ps></div>`, html`<input id="pq" placeholder="Words in a page" style="width:min(220px,100%)"><button class="btn" data-do="newPage">Write a page</button>`);
  let t; $("#pq", el).oninput = (e) => { clearTimeout(t); q = e.target.value; t = setTimeout(load, 220); };
  await load(); return { on: (e) => { if (e.kind === "page") load(); } };
}
on({ newPage(b) { editor({ title: "", body: "", kind: "note", collection: b.dataset.col || "" }, async (v) => { const r = await api("/pages", v); location.hash = `#/page/${r.page.slug}`; }); } });

function editor(p, save) {
  const d = ask(p.id ? "Edit the page" : "A new page", html`<form class="stack" data-do="savePage"><label class="f">Title<input name="title" required maxlength="160" value="${p.title}"></label>${p.id ? "" : html`<div class="cols"><label class="f">Kind<select name="kind"><option value="note">Note</option><option value="thesis">Thesis: why I'd own it</option><option value="report">Report</option></select></label><label class="f">Collection <small>optional</small><input name="collection" value="${p.collection}"></label></div>`}
    <label class="f">Text <small>Markdown. A block on its own line stays live: {{chart HAL 1Y}}, {{compare HAL, BEL}}, {{horizons HAL}}, {{evidence HAL}}, {{stock HAL}}</small><textarea name="body" rows="17" style="font-size:17px">${p.body}</textarea></label>${p.id ? html`<label class="f">What changed <small>optional</small><input name="note" maxlength="200"></label>` : html`<label class="f">Stocks it is about, with commas between <small>optional</small><input name="stocks"></label>`}<div class="row end"><button class="btn">Save</button></div></form>`, { cls: "wide" });
  on({ async savePage(f) { const v = fields(f); if (v.stocks != null) v.stocks = v.stocks.split(",").map((s) => s.trim()).filter(Boolean); await save(v); d.close(); } });
}

/** Markdown with live blocks; returns what has to be stopped later. */
export async function paper(el, body) {
  const blocks = [], src = body.replace(/^[ \t]*\{\{\s*(\w+)\s+([^}]+?)\s*\}\}[ \t]*$/gm, (_, k, a) => { blocks.push([k.toLowerCase(), a.trim()]); return `\n\n<div data-live="${blocks.length - 1}"></div>\n\n`; });
  el.innerHTML = DOMPurify.sanitize(marked.parse(src), { FORBID_TAGS: ["style", "form", "input", "iframe", "svg"], FORBID_ATTR: ["style", "id", "class", "data-do"], ADD_ATTR: ["data-live"] });
  $$("a[href^=http]", el).forEach((a) => { a.target = "_blank"; a.rel = "noopener noreferrer"; });
  const stops = [];
  for (const b of $$("[data-live]", el)) {
    const got = blocks[+b.dataset.live]; if (!got) continue; const [k, a] = got; b.className = "live";
    try {
      if (k === "chart") {
        const [, who, sp] = a.match(/^(.*?)(?:\s+(1D|1M|3M|6M|1Y|3Y|5Y|10Y))?$/i), doc = await api(`/stocks/${encodeURIComponent(who)}/chart?span=${(sp || "1Y").toUpperCase()}`), x = (await api(`/search?q=${encodeURIComponent(doc.id)}`)).stocks[0] || { id: doc.id, symbol: who, kind: "stock", currency: doc.currency };
        show(b, html`<div class="chart"><div class="tools"><a href="${href(doc.id)}"><b>${label(x)}</b></a><span class="read"></span></div><div class="plot" style="height:270px"></div></div>`);
        const rest = doc.bars ? `${pct((doc.bars.at(-1)[4] / doc.bars[0][4] - 1) * 100)} since ${day(doc.bars[0][0], true)}` : "", rd = $(".read", b); rd.textContent = rest; stops.push(drawStock($(".plot", b), doc, x, { h: 270, read: (p) => { rd.textContent = p ? readline(p, x) : rest; } }));
      } else if (k === "compare") { const d = await api(`/compare?stocks=${encodeURIComponent(/^\d+$/.test(a) ? (await api(`/comparisons/${a}`)).comparison.stocks.map((s) => s.id).join(",") : a)}`); show(b, horizonTable(d)); }
      else {
        const s = await api(`/stocks/${encodeURIComponent(a)}`), x = s.instrument;
        if (k === "horizons" && s.view) { b.innerHTML = "<div></div>"; stops.push(drawBatten(b.firstChild, s.view, x, s.ducks, () => { location.hash = href(x); })); }
        else if (k === "evidence" || k === "ducks") show(b, s.ducks.length ? html`<ul class="ev">${s.ducks.map(duckRow)}</ul>` : html`<p class="q">No reasons written for ${x.symbol} yet.</p>`), $$("[data-do]", b).forEach((z) => z.remove());
        else show(b, html`<a class="tile" href="${href(x)}" style="text-decoration:none;max-width:340px"><span class="top"><span><span class="sym">${label(x)}</span><span class="nm" style="display:block">${x.name}</span></span><span class="pr">${P(x.id, s.quote, x)}${C(x.id, s.quote)}</span></span><span class="foot">${trend(s.trend)}</span></a>`);
      }
    } catch (e) { show(b, html`<p class="q small">{{${k} ${a}}}: ${e.message}</p>`); }
  }
  return () => stops.forEach((s) => s.stop());
}

export async function page(el, [slug]) {
  let p = (await api(`/pages/${slug}`)).page, stop; document.title = `${p.title}, Tradeloft`;
  const draw = async () => {
    stop?.();
    show(el, html`<div class="paper"><article><p class="q" style="margin-bottom:10px">${p.collections.map((c) => html`<a href="#/research/c/${c.slug}">${c.name}</a> `)}</p><h1>${p.title}</h1><p class="q" style="margin:12px 0 22px">${KIND[p.kind]} by ${p.by}, ${when(p.updated_at)}</p>
      ${p.status === "draft" ? html`<div class="panel row" style="margin-bottom:28px;padding:13px 17px">${duck()}<span class="grow">${p.by} wrote this. It is a draft until you keep it.</span><button class="btn tiny" data-do="keepPage">Keep it</button></div>` : ""}<div class="md"></div></article>
      <aside>${p.kind === "brief" && !p.facts.length ? "" : html`<section><header><h2>Numbers in it</h2></header>${p.facts.length ? html`<ul class="facts">${p.facts.map((f) => html`<li>${f.text}<br><span class="mark ${f.mark}">${f.mark === "checked" ? "Matches Tradeloft's own" : f.mark === "differs" ? `Tradeloft has ${num(f.ours, 1)}` : f.mark === "cited" ? html`<a href="${f.url}" target="_blank" rel="noopener noreferrer">From a source</a>` : "Nothing backs it up"}</span></li>`)}</ul>` : html`<p class="q small">None listed separately.</p>`}</section>`}
        ${p.sources.length ? html`<section><header><h2>Sources</h2></header><ul class="lines">${p.sources.map((s) => html`<li><a class="grow" href="${s.url}" target="_blank" rel="noopener noreferrer">${s.title || s.url}</a></li>`)}</ul></section>` : ""}
        ${p.stocks.length ? html`<section><header><h2>About</h2></header><ul class="lines">${p.stocks.map((s) => html`<li><a href="${href(s)}">${s.name}</a></li>`)}</ul></section>` : ""}
        <section class="row"><button class="btn quiet tiny" data-do="editPage">Edit</button><button class="btn quiet tiny" data-do="fileIt">Put in a collection</button><button class="btn quiet tiny" data-do="askPage">Ask about it</button><button class="btn quiet tiny" data-do="dropPage">Remove</button></section>
        ${p.versions?.length > 1 ? html`<section><header><h2>Earlier versions</h2></header><ul class="lines">${p.versions.map((v) => html`<li><button class="link" data-do="version" data-v="${v.version}">Version ${v.version}</button><span class="q small">${v.by}, ${when(v.at)}${v.note ? `. ${v.note}` : ""}</span></li>`)}</ul></section>` : ""}</aside></div>`);
    stop = await paper($(".md", el), p.body);
  };
  const again = async () => { p = (await api(`/pages/${p.id}`)).page; await draw(); };
  on({
    async keepPage() { await api(`/pages/${p.id}`, { status: "kept" }, "PATCH"); await again(); say("Kept"); },
    editPage: () => editor(p, async (v) => { await api(`/pages/${p.id}`, { ...v, base_version: p.version }, "PATCH"); await again(); }),
    askPage: () => askAgent(p.stocks, `Read the page “${p.title}” (${p.slug}) and `),
    async dropPage() { if (await sure("Remove this page?", "You can undo it.", "Remove it")) { await api(`/pages/${p.id}`, undefined, "DELETE"); location.hash = "#/research"; done("Page removed"); } },
    async fileIt(b) { const cs = (await api("/collections")).collections; menu(b, cs.map((c) => [p.collections.some((x) => x.id === c.id) ? `Take out of ${c.name}` : c.name, async () => { p.collections.some((x) => x.id === c.id) ? await api(`/collections/${c.slug}/items/page/${p.id}`, undefined, "DELETE") : await api(`/collections/${c.slug}/items`, { kind: "page", ref: String(p.id) }); again(); }])); },
    async version(b) { const v = await api(`/pages/${p.id}/versions/${b.dataset.v}`), d = ask(`Version ${b.dataset.v}`, html`<h3>${v.version?.title || v.title || ""}</h3><div class="md"></div>`, { cls: "wide" }); paper($(".md", d), (v.version?.body ?? v.body) || ""); },
  });
  await draw(); return { on: (e) => { if (e.kind === "page" && e.id === p.id && !$("dialog[open]")) again(); }, stop: () => stop?.() };
}
