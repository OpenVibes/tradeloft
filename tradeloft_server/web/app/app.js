// The shell: sign-in, the bar, routes, the ⌘K finder and live updates.
import { $, $$, api, deaf, esc, fields, html, href, label, listen, node, on, raw, say, show, state, tint, touchPrices } from "./core.js";
import { duck, DUCK, spline } from "./draw.js";
import today from "./views/today.js";
import watch from "./views/watch.js";
import stock from "./views/stock.js";
import compare, { saved } from "./views/compare.js";
import market, { news } from "./views/market.js";
import picks from "./views/picks.js";
import research, { page } from "./views/research.js";
import agents, { alerts, oneTask, watches } from "./views/agents.js";
import settings from "./views/settings.js";
import portfolio from "./views/portfolio.js";
import { askAgent, loadLists } from "./parts.js";

const ROUTES = { today: [today, "Today"], watch: [watch, "Watchlist"], portfolio: [portfolio, "Portfolio"], stock: [stock, "Stock"], compare: [compare, "Compare"], comparison: [saved, "Comparison"], market: [market, "Market"], news: [news, "News"], picks: [picks, "Picks"], research: [research, "Research"], page: [page, "Page"], agents: [agents, "Agents"], task: [oneTask, "Question"], watches: [watches, "Watches"], alerts: [alerts, "Alerts"], settings: [settings, "Settings"] };
const NAV = [["today", "Today"], ["watch", "Watchlist"], ["portfolio", "Portfolio"], ["compare", "Compare"], ["market", "Market"], ["picks", "Picks"], ["research", "Research"], ["agents", "Agents"]];
const HOME = { stock: "watch", comparison: "compare", news: "market", page: "research", task: "agents", watches: "agents", alerts: "agents" };
const I = {
  find: `<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="8.500" cy="8.500" r="5.500"/><path d="M13 13l4.500 4.500"/></svg>`,
  bell: `<svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.700" stroke-linejoin="round" stroke-linecap="round"><path d="M10 2.500c-3 0-5 2.200-5 5.200 0 3.800-1.700 5.300-1.700 5.300h13.400S15 11.500 15 7.700c0-3-2-5.200-5-5.200zM8.200 16.200c.4.800 1 1.200 1.800 1.200s1.400-.4 1.800-1.200"/></svg>`,
  today: `<path d="M3 10.500C6 10 8 4 12 4s5 9 8 8.500"/><circle cx="12" cy="4" r="1.600"/>`, watch: `<path d="M4 5h6v6H4zM13 5h6v6h-6zM4 14h6v5H4zM13 14h6v5h-6z"/>`, portfolio: `<path d="M20.500 14.500A9 9 0 1 1 9.500 3.500V14.500z"/><path d="M14 3.200A9 9 0 0 1 20.800 10H14z"/>`, picks: `<path d="M12 3l2.600 5.700 6 .7-4.400 4.200 1.200 6-5.400-3-5.400 3 1.200-6L3.400 9.400l6-.7z"/>`, research: `<path d="M5 3h10l4 4v14H5zM8.500 11h7M8.500 15h7"/>`, more: `<path d="M4 7h16M4 12h16M4 17h16"/>`,
};
let cur = null, seq = 0;

async function go() {
  const [, name = "today", ...rest] = (location.hash || "#/today").split("/"), r = ROUTES[name] || ROUTES.today, me = ++seq, main = $("#main");
  cur?.stop?.(); cur = null; document.title = `${r[1]}, Tradeloft`;
  const on_ = HOME[name] || name; $$("[data-nav]").forEach((a) => a.dataset.nav === on_ ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  $$("dialog[open]").forEach((d) => d.close()); $$(".tray").forEach((t) => t.remove());
  const box = document.createElement("div"), slow = setTimeout(() => me === seq && show(main, html`<p class="wait">Reading…</p>`), 350);
  // the screen is built off to the side, then swapped in whole, so nothing jumps while it loads
  try {
    main.replaceChildren(box); scrollTo(0, 0);
    const v = await r[0](box, rest.map((s) => { try { return decodeURIComponent(s); } catch { return s; } }));
    if (me !== seq) return v?.stop?.(); clearTimeout(slow); if (!box.isConnected) main.replaceChildren(box); cur = v || {};
  } catch (e) {
    clearTimeout(slow); if (me !== seq || e.status === 401) return;
    main.replaceChildren(box); show(box, html`<div class="empty">${duck()}<h3>${e.status === 404 ? "There's nothing here" : "That didn't work"}</h3><p>${e.message}</p><button class="btn quiet" data-do="retry">Try again</button></div>`); if (!e.status) console.error(e);
  }
}
function bar() {
  show($("#bar"), html`<div class="bar"><a class="brand" href="#/today" aria-label="Tradeloft, today">${duck()}<span>Tradeloft</span></a><nav aria-label="Main">${NAV.map(([k, w]) => html`<a href="#/${k}" data-nav="${k}">${w}</a>`)}</nav><div class="end"><button class="jump" data-do="jump" aria-label="Find anything">${raw(I.find)}<span>Find a stock</span><kbd>${/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K"}</kbd></button><a class="icon" href="#/alerts" aria-label="Alerts" data-bell>${raw(I.bell)}</a><button class="me" data-do="me" aria-label="Your account">${(state.user.name || state.user.email)[0].toUpperCase()}</button></div></div>`);
  $("#tabs")?.remove();
  document.body.append(node(html`<nav id="tabs" aria-label="Main, on a phone">${["today", "watch", "portfolio", "picks"].map((k) => html`<a href="#/${k}" data-nav="${k}"><svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.800" stroke-linecap="round" stroke-linejoin="round">${raw(I[k])}</svg>${NAV.find((n) => n[0] === k)[1]}</a>`)}<button data-do="more"><svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.800" stroke-linecap="round">${raw(I.more)}</svg>More</button></nav>`));
  unread();
}
async function unread() { const n = (await api("/alerts?limit=1").catch(() => ({ unread: 0 }))).unread; const b = $("[data-bell]"); if (b) { $("b", b)?.remove(); if (n) b.append(node(html`<b>${n > 99 ? "99+" : n}</b>`)); b.setAttribute("aria-label", n ? `Alerts, ${n} new` : "Alerts"); } }

function palette() {
  const d = node(html`<dialog class="sheet pal" aria-label="Find anything"><input placeholder="A stock, page, collection or place" autocomplete="off" spellcheck="false" aria-label="Find anything"><ul role="listbox"></ul></dialog>`), inp = $("input", d), ul = $("ul", d);
  document.body.append(d); d.addEventListener("close", () => setTimeout(() => d.remove(), 200)); d.addEventListener("click", (e) => { const li = e.target.closest("li"); if (e.target === d) d.close(); else if (li) pick(+li.dataset.i); });
  let items = [], at = 0, s = 0, t;
  const places = [...NAV, ["news", "News"], ["watches", "Watches"], ["alerts", "Alerts"], ["settings", "Settings"], ["settings/look", "Appearance"], ["picks/screen", "Screener"], ["research/decisions", "Decisions"]].map(([k, w]) => ({ go: `#/${k}`, a: w, b: "", c: "Go to" }));
  const draw = () => { show(ul, html`${items.map((x, i) => html`<li role="option" data-i="${i}" aria-selected="${i === at}"><b>${x.a}</b><span>${x.b}</span><i>${x.c}</i></li>`)}`); $("[aria-selected=true]", ul)?.scrollIntoView({ block: "nearest" }); };
  const pick = (i) => { const x = items[i]; if (!x) return; d.close(); x.run ? x.run() : location.hash = x.go; };
  const look = async () => {
    const q = inp.value.trim(), me = ++s; if (!q) { items = places; at = 0; return draw(); }
    const r = await api(`/search?q=${encodeURIComponent(q)}`).catch(() => null); if (me !== s || !r) return;
    items = [...r.stocks.slice(0, 7).map((x) => ({ go: href(x), a: label(x), b: label(x) === x.name ? "" : x.name, c: x.kind === "stock" ? "Stock" : { index: "Index", commodity: "Commodity", fx: "Currency", etf: "Fund", rate: "Rate", crypto: "Crypto" }[x.kind] || "" })), ...r.pages.slice(0, 4).map((p) => ({ go: `#/page/${p.slug}`, a: p.title, b: "", c: "Page" })), ...r.collections.slice(0, 3).map((c) => ({ go: `#/research/c/${c.slug}`, a: c.name, b: "", c: "Collection" })), ...r.comparisons.slice(0, 3).map((c) => ({ go: `#/comparison/${c.id}`, a: c.name, b: "", c: "Comparison" })), ...places.filter((p) => p.a.toLowerCase().startsWith(q.toLowerCase())), { a: "Ask an agent", b: `“${q}”`, c: "", run: () => askAgent([], q) }];
    at = 0; draw();
  };
  inp.oninput = () => { clearTimeout(t); t = setTimeout(look, 90); };
  inp.onkeydown = (e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); at = (at + (e.key === "ArrowDown" ? 1 : -1) + items.length) % Math.max(1, items.length); draw(); } else if (e.key === "Enter") { e.preventDefault(); pick(at); } };
  d.showModal(); look();
}
on({
  jump: palette, retry: go, me: () => { location.hash = "#/settings/account"; },
  async more(b) { const { menu } = await import("./core.js"); menu(b, [["Research", "research"], ["Compare", "compare"], ["Market", "market"], ["News", "news"], ["Agents", "agents"], ["Watches", "watches"], ["Settings", "settings"]].map(([w, k]) => [w, () => { location.hash = `#/${k}`; }])); },
});

// ---------------------------------------------------------------- the door

function door(st) {
  deaf(); show($("#bar"), ""); $("#tabs")?.remove(); document.title = "Tradeloft"; const first = st.needs_owner;
  show($("#main"), html`<div class="door"><div class="art" aria-hidden="true"><canvas></canvas></div><form data-do="enter"><h1>${first ? "Open the loft" : "Tradeloft"}</h1><p class="q" style="font-size:19px">${first ? "The first account owns this server. After that, sign-up closes." : "Get your ducks in a row."}</p>${first ? html`<label class="f">Name<input name="name" autocomplete="name"></label>` : ""}<label class="f">Email<input name="email" type="email" autocomplete="username" required></label><label class="f">Password<input name="password" type="password" autocomplete="${first ? "new-password" : "current-password"}" required ${first ? raw(`minlength="10"`) : ""}>${first ? html`<small>At least 10 characters</small>` : ""}</label><p class="err" data-err hidden></p><button class="btn">${first ? "Create the account" : "Sign in"}</button></form></div>`);
  on({ async enter(f) { try { await api(first ? "/auth/register" : "/auth/login", { ...fields(f), ...(first ? {} : { device: "Browser" }) }); boot(); } catch (e) { const p = $("[data-err]"); p.textContent = e.message; p.hidden = false; } } });
  loftArt($("canvas"));
}
/** A strip on the loft floor that bends to the pointer, with ducks holding it. */
function loftArt(c) {
  const g = c.getContext("2d"), bird = [...DUCK.matchAll(/<path (class="beak" )?d="([^"]+)"/g)].map((m) => [new Path2D(m[2]), m[1] ? "#ff9a6b" : tint("duck")]), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const X = [.04, .24, .44, .64, .84, 1.020], G = [.78, .7, .6, .52, .34, .16]; let y = X.map(() => .6), v = X.map(() => 0), mx = -1, my = 0, w, h, raf, last = 0;
  const size = () => { const r = c.getBoundingClientRect(), k = Math.min(2, devicePixelRatio); w = r.width; h = r.height; c.width = w * k; c.height = h * k; g.setTransform(k, 0, 0, k, 0, 0); };
  c.onpointermove = (e) => { const r = c.getBoundingClientRect(); mx = (e.clientX - r.left) / w; my = (e.clientY - r.top) / h; }; c.onpointerleave = () => { mx = -1; };
  const frame = (t) => {
    if (!c.isConnected) return; const dt = Math.min(.03, (t - last) / 1000 || .016); last = t;
    X.forEach((x, i) => { const pull = mx < 0 ? 0 : Math.exp(-(((x - mx) / .16) ** 2)) * .55, goal = G[i] + (my - G[i]) * pull; v[i] += ((goal - y[i]) * 70 - v[i] * 11) * dt; y[i] += v[i] * dt; });
    if (still) y = [...G];
    g.clearRect(0, 0, w, h); g.lineWidth = 1; g.strokeStyle = tint("line", .8); g.beginPath(); for (let x = 60.500; x < w; x += 90) { g.moveTo(x, 0); g.lineTo(x, h); } for (let q = 50.500; q < h; q += 90) { g.moveTo(0, q); g.lineTo(w, q); } g.stroke();
    const f = spline(X.map((x) => x * w), y.map((q) => q * h)), line = (off) => { g.beginPath(); for (let x = -20; x <= w + 20; x += 7) g.lineTo(x, f(x) + off); g.stroke(); };
    g.lineCap = "round"; g.lineWidth = 15; g.strokeStyle = tint("line", .6); line(10); g.lineWidth = 11; g.strokeStyle = tint("chalk"); line(0);
    const k = Math.max(1.900, Math.min(3.200, w / 250)); X.slice(0, 5).forEach((x, i) => { g.save(); g.translate(x * w, f(x * w) - 5); g.rotate(Math.atan2(f(x * w + 12) - f(x * w - 12), 24)); g.scale(k, k); g.translate(-14, -19); for (const [p, col] of bird) { g.fillStyle = col; g.fill(p); } g.fillStyle = tint("on-duck"); g.beginPath(); g.arc(20.500, 5, 1.200, 0, 7); g.fill(); g.restore(); });
    if (!still && !document.hidden) raf = requestAnimationFrame(frame); else if (!still) setTimeout(() => { raf = requestAnimationFrame(frame); }, 500);
  };
  size(); new ResizeObserver(() => { size(); if (still) frame(0); }).observe(c); raf = requestAnimationFrame(frame);
}

async function boot() {
  try { state.user = (await api("/auth/me")).user; } catch (e) { if (e.status === 401) return door(await api("/auth/state")); return show($("#main"), html`<div class="empty">${duck()}<h3>Can't reach the server</h3><p>${e.message}</p><button class="btn quiet" data-do="reload">Try again</button></div>`); }
  [state.guide] = await Promise.all([api("/guide"), loadLists()]);
  bar(); await go();
  listen((e) => { if (e.kind === "prices") touchPrices(e.ids); else if (e.kind === "market") touchPrices($$("[data-q]").map((x) => x.dataset.q)); if (e.kind === "alert" || e.kind === "read") unread(); if (e.kind === "alert" && e.level === "now") say(e.title); cur?.on?.(e); });
}
on({ reload: boot });
addEventListener("hashchange", () => state.user && go());
addEventListener("unread", unread);
addEventListener("theme", () => state.user && !location.hash.startsWith("#/settings") && go());
addEventListener("signedout", () => { if (state.user) { state.user = null; cur?.stop?.(); cur = null; boot(); } });
addEventListener("keydown", (e) => { if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !e.target.closest("input,textarea,select"))) { e.preventDefault(); if (state.user && !$(".pal")) palette(); } });
boot();
