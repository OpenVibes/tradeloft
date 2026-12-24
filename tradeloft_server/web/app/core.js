// Small helpers every screen uses: safe HTML, the API, words and numbers, live prices, messages.

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];

class Raw { constructor(s) { this.s = s; } toString() { return this.s; } }
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
export const raw = (s) => new Raw(s);
const put = (v) => v == null || v === false || v === true ? "" : v instanceof Raw ? v.s : Array.isArray(v) ? v.map(put).join("") : esc(v);
/** html`<b>${text}</b>`: everything put in is escaped, unless it came from html`` or raw(). */
export const html = (s, ...v) => new Raw(s.reduce((a, x, i) => a + x + (i < v.length ? typeof v[i] === "boolean" && x.endsWith('="') ? v[i] : put(v[i]) : ""), ""));
/** "Return on equity" inside a sentence, but P/E, IT and NIFTY stay as they are. */
export const low = (s) => String(s ?? "").replace(/^[A-Z](?=[a-z])/, (w) => w.toLowerCase());
/** A real minus sign in text the server wrote. */
export const minus = (s) => String(s ?? "").replace(/(^|[\s(])-(?=\d)/g, "$1−");
export const show = (el, h) => { el.innerHTML = String(h); return el; };
export const node = (h) => { const t = document.createElement("template"); t.innerHTML = String(h).trim(); return document.importNode(t.content, true).firstElementChild; };

// ---------------------------------------------------------------- the server

export class ApiError extends Error { constructor(status, detail) { super(detail); this.status = status; } }
export async function api(path, body, method) {
  const m = method || (body === undefined ? "GET" : "POST");
  let r;
  try {
    r = await fetch("/api/v1" + path, { method: m, credentials: "same-origin", headers: m === "GET" ? {} : { "X-Tradeloft": "1", "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch { throw new ApiError(0, "Can't reach the server."); }
  const doc = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 && !path.startsWith("/auth")) dispatchEvent(new Event("signedout"));
    throw new ApiError(r.status, doc.detail || `The server answered ${r.status}.`);
  }
  return doc;
}
export const state = { user: null, guide: null, unread: 0, lists: [], picked: new Set() };

// ---------------------------------------------------------------- actions: data-do="name" on anything clickable, or on a form

const acts = {};
export const on = (o) => Object.assign(acts, o);
async function run(name, el, ev) {
  if (!acts[name]) return;
  try { await acts[name](el, ev); } catch (e) { say(e.message, "bad"); if (!(e instanceof ApiError)) console.error(e); }
}
document.addEventListener("click", (ev) => {
  const el = ev.target.closest("[data-do]");
  if (!el || el.tagName === "FORM" || el.disabled) return;
  if (el.tagName === "A" && (ev.metaKey || ev.ctrlKey || ev.shiftKey)) return;
  ev.preventDefault(); run(el.dataset.do, el, ev);
});
document.addEventListener("submit", async (ev) => {
  const f = ev.target.closest("form[data-do]");
  if (!f) return;
  ev.preventDefault();
  const b = $("button:not([type=button])", f);
  if (b?.disabled) return;
  if (b) b.disabled = true;
  await run(f.dataset.do, f, ev);
  if (b) b.disabled = false;
});
export const fields = (f) => Object.fromEntries([...new FormData(f)].map(([k, v]) => [k, typeof v === "string" ? v.trim() : v]));

export function say(text, kind = "", undo) {
  const t = node(html`<div class="toast ${kind}"><span>${text}</span>${undo ? html`<button class="link">Undo</button>` : ""}</div>`);
  if (undo) $("button", t).onclick = async () => { t.remove(); await undo(); };
  const box = $("#toasts"); box.append(t);
  if (box.showPopover) { if (box.matches(":popover-open")) box.hidePopover(); box.showPopover(); }      // above an open dialog, not dimmed behind it
  setTimeout(() => { t.classList.add("bye"); setTimeout(() => t.remove(), 260); }, undo ? 8000 : 4200);
}
/** Say what happened, with an Undo that takes back the newest change of ours. */
export async function done(text, then) {
  const a = (await api("/activity").catch(() => ({ activity: [] }))).activity[0];
  say(text, "", a?.can_undo ? async () => { try { await api(`/activity/${a.id}/undo`, {}); say("Taken back"); then?.(); } catch (e) { say(e.message, "bad"); } } : null);
}

// ---------------------------------------------------------------- numbers and words

const SIGN = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };
export const num = (v, d = 1) => v == null || !isFinite(v) ? "–" : v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−");
export function money(v, cur = "INR", o = {}) {
  if (v == null) return "–";
  const a = Math.abs(v), d = o.d ?? (a && a < 0.01 ? Math.min(12, 3 - Math.floor(Math.log10(a))) : a < 5 ? 3 : a >= 100000 ? 0 : 2);      // a coin can cost 0.0000032
  const s = Math.abs(v).toLocaleString(cur === "INR" ? "en-IN" : "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  return (v < 0 ? "−" : "") + (o.bare ? "" : SIGN[cur] ?? (cur ? `${cur} ` : "")) + s;
}
/** A price as its own kind of thing is written: an index has no currency sign. */
export const price = (v, x) => money(v, x?.currency, { bare: x?.kind === "index" || x?.kind === "rate" });
export function big(v, cur = "INR") {
  if (v == null) return "–";
  if (cur === "INR") return v >= 1e12 ? `₹${num(v / 1e12, 2)} lakh crore` : `₹${num(v / 1e7, v > 1e10 ? 0 : 1)} crore`;
  return v >= 1e12 ? `$${num(v / 1e12, 2)} tn` : v >= 1e9 ? `$${num(v / 1e9, 1)} bn` : `$${num(v / 1e6, 0)} m`;
}
export const pct = (v, d = 1) => v == null || !isFinite(v) ? "–" : (+Math.abs(v).toFixed(d) ? v > 0 ? "+" : "−" : "") + Math.abs(v).toFixed(d) + "%";
export const way = (v, dead = 0.05) => v == null ? "" : v > dead ? "up" : v < -dead ? "down" : "flat";
export const Pct = (v, d = 1) => html`<span class="n ${way(v)}">${pct(v, d)}</span>`;
const DAY = 86400000;
export const day = (d, y = false) => d ? new Date(d.length === 10 ? d + "T12:00:00" : d).toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(y || new Date(d).getFullYear() !== new Date().getFullYear() ? { year: "numeric" } : {}) }) : "";
export function when(iso) {
  if (!iso) return "";
  const t = new Date(iso), s = (Date.now() - t) / 1000, hm = t.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (s < 50) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  const mid = new Date(); mid.setHours(0, 0, 0, 0);
  if (t >= mid) return hm;
  if (t >= mid - DAY) return `yesterday ${hm}`;
  return day(iso);
}
export const ahead = (d) => { const n = Math.round((new Date(d + "T00:00:00") - new Date().setHours(0, 0, 0, 0)) / DAY); return n <= 0 ? "today" : n === 1 ? "tomorrow" : n < 14 ? `in ${n} days` : day(d); };
export const SOURCES = { nse: "NSE", yahoo: "Yahoo", daily: "last close", demo: "demo", upstox: "Upstox", kite: "Kite", finnhub: "Finnhub", tiingo: "Tiingo", twelvedata: "Twelve Data" };
export const srcline = (q) => q ? `${when(q.at)}, ${SOURCES[q.source] || q.source}` : "no price yet";
export const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
export const href = (x) => `#/stock/${encodeURIComponent(x.id || x).replace("%3A", ":")}`;
export const label = (x) => x.market === "WORLD" || x.kind !== "stock" && x.kind !== "etf" && x.kind ? x.name : x.symbol;

// ---------------------------------------------------------------- live prices: anything with data-q="<id>" stays current

export const P = (id, q, x) => html`<span class="n" data-q="${id}" data-f="price" data-cur="${x?.currency || ""}" data-kind="${x?.kind || ""}" data-by="${x?.by || 1}">${price(q && q.price * (x?.by || 1), x)}</span>`;
export const C = (id, q, d = 1) => html`<span class="n ${way(q?.pct)}" data-q="${id}" data-f="pct" data-d="${d}">${pct(q?.pct, d)}</span>`;
let want = new Set(), timer = 0;
export function touchPrices(ids) {
  const here = new Set($$("[data-q]").map((e) => e.dataset.q));
  ids.forEach((i) => here.has(i) && want.add(i));
  if (want.size && !timer) timer = setTimeout(async () => {
    timer = 0;
    const ask = [...want]; want = new Set();
    if (document.hidden) return;
    try { paint((await api(`/quotes?ids=${encodeURIComponent(ask.join(","))}`)).quotes); } catch { /* the next one will do */ }
  }, 700);
}
export function paint(quotes) {
  for (const [id, q] of Object.entries(quotes)) for (const e of $$(`[data-q="${CSS.escape(id)}"]`)) {
    const now = e.dataset.f === "pct" ? pct(q.pct, +e.dataset.d) : price(q.price * (+e.dataset.by || 1), { currency: e.dataset.cur, kind: e.dataset.kind });
    if (now === e.textContent) continue;
    const was = parseFloat(e.dataset.v || "NaN");
    e.textContent = now;
    if (e.dataset.f === "pct") e.className = `n ${way(q.pct)}`;
    else if (!isNaN(was) && was !== q.price) { e.classList.remove("tick-up", "tick-down"); void e.offsetWidth; e.classList.add(q.price > was ? "tick-up" : "tick-down"); }
    e.dataset.v = q.price;
  }
  dispatchEvent(new CustomEvent("quotes", { detail: quotes }));
}

let es, poll;
export function listen(fn) {
  es?.close(); clearInterval(poll);
  es = new EventSource("/api/v1/events");
  es.onmessage = (m) => { try { fn(JSON.parse(m.data)); } catch { /* not ours */ } };
  poll = setInterval(() => es.readyState !== 1 && !document.hidden && touchPrices($$("[data-q]").map((e) => e.dataset.q)), 20000);
}
export const deaf = () => { es?.close(); clearInterval(poll); };

// ---------------------------------------------------------------- dialogs

export function ask(title, body, o = {}) {
  const d = node(html`<dialog class="sheet ${o.cls || ""}"><header><h2>${title}</h2><button class="x" aria-label="Close" data-close>×</button></header><div class="in">${body}</div></dialog>`);
  document.body.append(d);
  d.addEventListener("click", (e) => { if (e.target === d || e.target.closest("[data-close]")) d.close(); });
  d.addEventListener("close", () => { o.closed?.(); setTimeout(() => d.remove(), 200); });
  d.showModal();
  return d;
}
export const sure = (title, text, yes) => new Promise((ok) => {
  let v = false;
  const d = ask(title, html`<p>${text}</p><div class="row end"><button class="btn quiet" data-close>Keep it</button><button class="btn" data-yes>${yes}</button></div>`, { cls: "small", closed: () => ok(v) });
  $("[data-yes]", d).onclick = () => { v = true; d.close(); };
});
/** A small menu under a button: [["Label", fn], …] */
export function menu(el, items) {
  $$(".menu").forEach((m) => m.remove());
  const m = node(html`<div class="menu" role="menu">${items.filter(Boolean).map(([t], i) => html`<button role="menuitem" data-i="${i}">${t}</button>`)}</div>`);
  const its = items.filter(Boolean), r = el.getBoundingClientRect();
  document.body.append(m);
  m.style.left = Math.max(8, Math.min(innerWidth - m.offsetWidth - 8, r.right - m.offsetWidth)) + "px";
  m.style.top = (r.bottom + m.offsetHeight + 8 > innerHeight ? r.top - m.offsetHeight - 6 : r.bottom + 6) + "px";
  const shut = (e) => { if (e.type === "keydown" && e.key !== "Escape") return; m.remove(); removeEventListener("pointerdown", out, true); removeEventListener("keydown", shut); if (e.type === "keydown") el.focus(); };
  const out = (e) => m.contains(e.target) || shut(e);
  m.onclick = (e) => { const b = e.target.closest("button"); if (b) { shut(e); its[+b.dataset.i][1](); } };
  setTimeout(() => { addEventListener("pointerdown", out, true); addEventListener("keydown", shut); });
  $("button", m).focus();
}
/** The plain look the person chose under Settings, Appearance. */
export const simple = () => document.documentElement.dataset.look === "simple";
export const calm = () => simple() || matchMedia("(prefers-reduced-motion: reduce)").matches;
/** A colour of the theme as the browser has it now: tint("up"), or tint("chalk", .1) for a tenth of it. For canvases, which can't read CSS. */
export const tint = (name, a = 1) => {
  const h = getComputedStyle(document.documentElement).getPropertyValue(`--${name.replace(/^var\(--|\)$/g, "")}`).trim(), n = parseInt(h.slice(1), 16);
  return a === 1 ? h : `rgba(${n >> 16},${n >> 8 & 255},${n & 255},${a})`;
};

/** Turn a text box into a stock finder; pick(instrument) is called with the choice. */
export function finder(input, pick, o = {}) {
  let box, items = [], at = 0, t, seq = 0, busy = false, eager = false;
  input.setAttribute("autocomplete", "off"); input.setAttribute("role", "combobox"); input.setAttribute("aria-expanded", "false");
  const shut = () => { box?.remove(); box = null; input.setAttribute("aria-expanded", "false"); };
  const draw = () => {
    if (!box) { box = node(`<ul class="found" role="listbox"></ul>`); (input.closest(".finder") || input.parentNode).append(box); box.onmousedown = (e) => { e.preventDefault(); const li = e.target.closest("li"); if (li) choose(+li.dataset.i); }; }
    show(box, items.length ? items.map((x, i) => String(html`<li role="option" data-i="${i}" aria-selected="${i === at}"><b>${label(x)}</b><span>${x.kind === "crypto" ? x.symbol : x.name}</span><i>${x.kind === "crypto" ? "Crypto" : { IN: "India", US: "US", WORLD: "World" }[x.market]}</i></li>`)).join("") : String(html`<li class="none">${o.none || "No match. Try the company's name."}</li>`));
    input.setAttribute("aria-expanded", "true");
  };
  const choose = (i) => { const x = items[i]; if (!x) return; shut(); input.value = o.keep ? label(x) : ""; pick(x); };
  const look = () => {
    clearTimeout(t); const q = input.value.trim(), me = ++seq; eager = false; busy = false;
    if (!q && !o.find) return shut();
    busy = true;
    t = setTimeout(async () => { const r = await (o.find ? o.find(q) : api(`/search?q=${encodeURIComponent(q)}`).then((x) => x.stocks)).catch(() => null); if (me !== seq) return; busy = false; if (!r) return; items = r.slice(0, 7); at = 0; draw(); if (eager) choose(0); }, q ? 130 : 0);
  };
  input.addEventListener("input", look);
  if (o.find) { input.addEventListener("focus", () => input.value.trim() || look()); if (document.activeElement === input) look(); }
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && busy) { e.preventDefault(); eager = true; return; }      // typed faster than the answer: take the first of the new list, not of the old one
    if (!box) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); at = (at + (e.key === "ArrowDown" ? 1 : -1) + items.length) % Math.max(1, items.length); draw(); }
    else if (e.key === "Enter") { e.preventDefault(); choose(at); }
    else if (e.key === "Escape") { e.stopPropagation(); shut(); }
  });
  input.addEventListener("blur", () => setTimeout(shut, 120));
}
