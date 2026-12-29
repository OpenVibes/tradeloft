// The page works without this file. With it: the 3D loft, tiles that open where they stand, words that fill, copy buttons.
const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)], root = document.documentElement;
const calm = matchMedia("(prefers-reduced-motion: reduce)"), story = $(".story"), top_ = $(".top");
const webgl = () => { try { return !!document.createElement("canvas").getContext("webgl2"); } catch { return false; } };

let loft = null;
if (!calm.matches && webgl() && !/[?&]still/.test(location.search)) {
  root.classList.add("live");
  const tag = $(".tag"), [name, word] = [$("b", tag), $("span", tag)];
  const set = { show(x, y, a, b) { tag.hidden = false; tag.style.transform = `translate(${x}px, ${y}px)`; if (name.textContent !== a) name.textContent = a; if (word.textContent !== b) word.textContent = b; }, hide() { if (!tag.hidden) tag.hidden = true; } };
  import("./scene.js").then((m) => m.start($(".stage canvas"), { tag: set, onFirst: () => root.classList.add("shown") })).then((l) => { loft = l; l.jump(where()); window.loft = l; }).catch((e) => { console.error(e); root.classList.remove("live"); });
}
const where = () => (scrollY - story.offsetTop) / innerHeight;

// Words arrive when their picture is in place and leave before the next one comes, so they never cross a duck.
const says = $$(".say", story), hint = $(".hint"), soft = (a, b, x) => { const k = Math.max(0, Math.min(1, (x - a) / (b - a))); return k * k * (3 - 2 * k); };
function voices() {
  const s = where(), live = root.classList.contains("live"), set = (el, o) => { el.style.opacity = live ? o.toFixed(3) : ""; el.style.visibility = live && o < .02 ? "hidden" : ""; };
  says.forEach((el, i) => { const d = s - i * 1.4; set(el, (i ? soft(-.5, -.2, d) : 1) * (i < says.length - 1 ? 1 - soft(.42, .74, d) : 1)); }); set(hint, 1 - soft(.03, .22, s));
}

const fill = $(".fill"); fill.innerHTML = fill.textContent.trim().split(/\s+/).map((w) => `<i>${w}</i>`).join(" "); const words = $$("i", fill);
let tick = 0;
function onScroll() {
  if (tick) return; tick = requestAnimationFrame(() => {
    tick = 0; loft?.scroll(where()); voices(); top_.classList.toggle("on", scrollY > 60 && !!(root.classList.contains("live") ? where() > 7.2 : true));
    const r = fill.getBoundingClientRect(), k = (innerHeight * .82 - r.top) / (r.height + innerHeight * .28);
    if (!calm.matches && r.top < innerHeight && r.bottom > 0) words.forEach((w, i) => { w.style.opacity = Math.max(.2, Math.min(1, (k * words.length - i) / 5 + .2)); });
  });
}
addEventListener("scroll", onScroll, { passive: true }); addEventListener("resize", onScroll); onScroll();
$("[data-quack]").onclick = () => { if (loft) { scrollTo({ top: 0 }); loft.quackAll(); } };

// ---------------------------------------------------------------- tiles that grow into their picture

const TEXT = [["Today", "The first page answers one question: what changed since you last looked? Trends that turned, moves bigger than usual with the market's part taken out, news on what you follow. It ends with how many of your stocks did nothing."],
  ["Watchlist", "Each stock carries its trend as a small bent stroke and the next date that matters. Click a tile for a quick look, press C to pick it for comparing."],
  ["A stock", "The six horizons as one strip, held by your reasons for and against. Two sliders change profit growth and the price at the end, and the far end bends as you move them."],
  ["Compare", "An agent put three companies next to each other and wrote its conclusion. It's a draft, so there's a button to keep it. Below: total return from the same day, 17 figures, and your own questions with answers."],
  ["Ripples", "What moved abroad this week, on the left. What a week like that usually did to Indian sectors, on the right. Thicker bands mean a bigger usual effect."],
  ["Picks", "At most three, from different sectors, after hard gates. Each says what would prove it wrong and how often replays of its own past hit the stop first. The record of past picks can't be edited."],
  ["Research", "Pages keep their charts live. The numbers in them are checked: this one matches Tradeloft's own, that one comes from a source, this one differs, that one has nothing behind it."],
  ["Agents", "Ask in plain words. An agent on your computer picks the question up, notes what it's doing as it goes, and leaves a page behind."]];
let shown = null;
function open(n, from) {
  const t = $$(".t")[n], img = $("img", t); from ||= img.getBoundingClientRect();
  if (!shown) {
    const box = document.createElement("div"); box.className = "open"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.innerHTML = `<div class="card"><img alt=""><div class="txt"><h3></h3><p></p><div class="go"><button type="button" aria-label="Previous">‹</button><button type="button" aria-label="Next">›</button><button type="button" aria-label="Close">×</button></div></div></div>`;
    document.body.append(box); shown = { box, back: document.activeElement }; const [a, b, c] = $$(".go button", box); a.onclick = () => turn(-1); b.onclick = () => turn(1); c.onclick = close; box.onclick = (e) => { if (e.target === box) close(); };
    requestAnimationFrame(() => box.style.setProperty("--o", 1)); c.focus({ preventScroll: true }); root.style.overflow = "hidden";
  }
  shown.n = n; const card = $(".card", shown.box), big = $("img", card); big.src = img.currentSrc || img.src; big.alt = `${TEXT[n][0]}, a picture from the demo`; $("h3", card).textContent = TEXT[n][0]; $("p", card).textContent = TEXT[n][1]; shown.box.setAttribute("aria-label", TEXT[n][0]);
  if (from !== true && !calm.matches) { const r = card.getBoundingClientRect(), k = from.width / r.width; card.animate([{ transform: `translate(${from.left - r.left}px, ${from.top - r.top}px) scale(${k})`, clipPath: `inset(0 0 ${100 - Math.min(100, from.height / k / r.height * 100)}% 0 round 18px)` }, { transform: "none", clipPath: "inset(0 0 0% 0 round 18px)" }], { duration: 640, easing: "cubic-bezier(.22, 1.12, .36, 1)" }); }
}
const turn = (d) => { const n = (shown.n + d + TEXT.length) % TEXT.length; open(n, true); if (!calm.matches) $(".card img", shown.box).animate([{ transform: `translateX(${d * 34}px)`, opacity: .3 }, { transform: "none", opacity: 1 }], { duration: 280, easing: "cubic-bezier(.2, .8, .2, 1)" }); };
function close() {
  if (!shown) return; const { box, n, back } = shown, card = $(".card", box), to = $("img", $$(".t")[n]).getBoundingClientRect(), r = card.getBoundingClientRect(), k = to.width / r.width; shown = null; root.style.overflow = ""; box.style.setProperty("--o", 0); box.style.pointerEvents = "none"; back?.focus({ preventScroll: true });
  if (calm.matches) return box.remove();
  card.animate([{ transform: "none", clipPath: "inset(0 0 0% 0 round 18px)" }, { transform: `translate(${to.left - r.left}px, ${to.top - r.top}px) scale(${k})`, clipPath: `inset(0 0 ${100 - Math.min(100, to.height / k / r.height * 100)}% 0 round 18px)` }], { duration: 400, easing: "cubic-bezier(.4, 0, .2, 1)", fill: "forwards" }).onfinish = () => box.remove();
}
$$(".t").forEach((t) => { t.onclick = () => open(+t.dataset.n); });
addEventListener("keydown", (e) => { if (!shown) return; if (e.key === "Escape") close(); else if (e.key === "ArrowRight") turn(1); else if (e.key === "ArrowLeft") turn(-1); });

// Copy buttons. A page on plain http has no clipboard API, so a hidden text field does it there.
$$(".copy").forEach((b) => { b.onclick = async () => {
  const text = $("pre", b.parentElement).textContent; let ok = true;
  try { await navigator.clipboard.writeText(text); } catch { const f = document.createElement("textarea"); f.value = text; f.style.cssText = "position:fixed;opacity:0"; document.body.append(f); f.select(); ok = document.execCommand("copy"); f.remove(); b.focus({ preventScroll: true }); }
  b.textContent = ok ? "Copied" : "Select it"; setTimeout(() => { b.textContent = "Copy"; }, 1600);
}; });

// Served by a running Tradeloft, the buttons open it. The public page has no server behind it.
if (!/\.(vercel\.app|servewell\.site)$/.test(location.hostname)) fetch("/api/v1/health").then((r) => r.ok ? r.json() : null).then((h) => { if (h?.app === "tradeloft") $$("[data-app]").forEach((a) => { a.href = "/app/"; a.textContent = "Open the app"; }); }).catch(() => {});
