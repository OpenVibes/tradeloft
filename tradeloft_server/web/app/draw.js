// Everything drawn by hand: small price lines, the trend words, the batten with its ducks, bars and triangles.
import { html, raw, node, $, $$, pct, num, calm } from "./core.js";

export const SERIES = ["#3f97f0", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#c9785a"];
export const TREND = { up: "#6fe3b0", weakening: "#d8bd7f", recovering: "#8cc4dc", down: "#ff7f6b", none: "#5d8087" };
export const WORD = { up: "Uptrend", weakening: "Uptrend weakening", recovering: "Recovering", down: "Downtrend", none: "No clear trend" };
const CURVE = { up: "M2 11C8 10.500 14 8 22 2", weakening: "M2 11C8 4 14 1 22 6", recovering: "M2 3C8 11 14 12.500 22 7", down: "M2 2C10 2.500 16 5 22 11", none: "M2 7C8 5 16 9 22 7" };

/** The state as a tiny bent strip and its word. */
export const trend = (t, o = {}) => {
  const s = t?.state || (typeof t === "string" ? t : "none"), w = t?.word || WORD[s];
  return html`<span class="tr ${s}" title="${t?.since ? `${w} since ${t.since}` : w}"><svg viewBox="0 0 24 13" width="24" height="13" aria-hidden="true"><path d="${CURVE[s]}" fill="none" stroke="currentColor" stroke-width="2.500" stroke-linecap="round"/></svg>${o.bare ? html`<span class="sr">${w}</span>` : w}</span>`;
};

export const DUCK = `<path d="M3 15.500C1.700 13 1 10.500.800 8.200 3.300 8.600 5.400 9.700 7.200 11.200 9 9.900 11.300 9.400 13.500 9.800 13.900 9 14.200 8.400 14.600 7.900 13.300 4.500 15.800 1.100 19.500 1.200 22.800 1.400 24.900 4 24.400 7 24.200 8.500 23.500 9.600 22.700 10.500 23.500 13.500 22.300 17.300 19.600 19H8.100C5.700 18.500 4.100 17.100 3 15.500Z"/><path class="beak" d="M24.500 4.700C26.500 4.300 28.200 4.900 29.300 6 28.200 7.200 26.300 7.600 24.700 7.200Z"/><circle class="eye" cx="20.500" cy="5" r="1.100"/>`;
export const duck = (cls = "") => raw(`<svg class="duck ${cls}" viewBox="0 0 30 20" width="30" height="20" aria-hidden="true">${DUCK}</svg>`);

export function spark(pts, o = {}) {
  const w = o.w || 120, h = o.h || 36, a = (pts || []).filter((x) => x != null);
  if (a.length < 2) return html`<svg class="spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"></svg>`;
  const lo = Math.min(...a), hi = Math.max(...a), k = (hi - lo) || 1, pad = 3;
  const xy = a.map((v, i) => [pad + (i / (a.length - 1)) * (w - pad * 2 - 2), pad + (1 - (v - lo) / k) * (h - pad * 2)]);
  const end = xy.at(-1), c = o.color || TREND[o.trend] || "#f3ecdc";
  return html`<svg class="spark" viewBox="0 0 ${w} ${h}" width="${o.fluid ? "100%" : w}" height="${h}" preserveAspectRatio="none" aria-hidden="true"><path d="M${raw(xy.map((p) => p[0].toFixed(1) + " " + p[1].toFixed(1)).join("L"))}" fill="none" stroke="${c}" stroke-width="1.800" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>${o.fluid ? "" : html`<circle cx="${end[0].toFixed(1)}" cy="${end[1].toFixed(1)}" r="2.600" fill="${c}"/>`}</svg>`;
}

// ---------------------------------------------------------------- the batten
// A thin strip of wood held at a few points takes the shape that bends least: the natural cubic spline. That is what is drawn.

export function spline(xs, ys) {
  const n = xs.length - 1, a = [], b = [], c = [], d = [], m = new Array(n + 1).fill(0);
  if (n < 1) return () => ys[0] ?? 0;
  for (let i = 1; i < n; i++) {
    const h0 = xs[i] - xs[i - 1], h1 = xs[i + 1] - xs[i];
    a[i] = h0; b[i] = 2 * (h0 + h1); c[i] = h1; d[i] = 6 * ((ys[i + 1] - ys[i]) / h1 - (ys[i] - ys[i - 1]) / h0);
  }
  for (let i = 2; i < n; i++) { const w = a[i] / b[i - 1]; b[i] -= w * c[i - 1]; d[i] -= w * d[i - 1]; }
  for (let i = n - 1; i > 0; i--) m[i] = (d[i] - (i < n - 1 ? c[i] * m[i + 1] : 0)) / b[i];
  const slope0 = (ys[1] - ys[0]) / (xs[1] - xs[0]) - (xs[1] - xs[0]) * (2 * m[0] + m[1]) / 6, hn = xs[n] - xs[n - 1];
  const slopeN = (ys[n] - ys[n - 1]) / hn + hn * (m[n - 1] + 2 * m[n]) / 6;
  return (x) => {
    if (x <= xs[0]) return ys[0] + slope0 * (x - xs[0]);
    if (x >= xs[n]) return ys[n] + slopeN * (x - xs[n]);
    let i = 0; while (x > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i], A = (xs[i + 1] - x) / h, B = (x - xs[i]) / h;
    return A * ys[i] + B * ys[i + 1] + ((A ** 3 - A) * m[i] + (B ** 3 - B) * m[i + 1]) * h * h / 6;
  };
}
const FAIR = { IN: 11, US: 8.5, WORLD: 7 };
/** How far a horizon leans, -1 to 1: odds against a coin toss, or the middle case against a fair yearly return. */
export const lean = (h, market = "IN") => h.chance != null ? Math.max(-1, Math.min(1, (h.chance - 50) / 7)) : h.case ? Math.max(-1, Math.min(1, ((h.case.cases.middle.a_year) - (FAIR[market] || 9)) / 13)) : 0;

/** Draws the six horizons as one bent strip. Returns {set(horizons), ducks(list)} to bend it later. */
export function batten(box, { horizons, market, ducks = [], onDuck, onPick }) {
  const HN = horizons.map((h) => h.h), W = () => box.clientWidth, H = 210, svg = node(`<svg class="batten" role="img"><g class="g"></g><path class="shade" fill="none"/><path class="wood" fill="none"/><g class="knots"></g><g class="flock"></g></svg>`);
  box.prepend(svg);
  let cur = HN.map(() => 0), vel = HN.map(() => 0), goal = horizons.map((h) => lean(h, market)), raf = 0, last = 0, birds = ducks;
  const X = (i) => (i + .5) * W() / HN.length, Y = (v) => H / 2 - v * (H / 2 - 44);
  const grid = () => {
    const w = W();
    svg.setAttribute("viewBox", `0 0 ${w} ${H}`); svg.setAttribute("width", w); svg.setAttribute("height", H);
    $(".g", svg).innerHTML = HN.map((_, i) => `<line x1="${X(i)}" x2="${X(i)}" y1="16" y2="${H - 10}"/>`).join("") + `<line class="mid" x1="0" x2="${w}" y1="${H / 2}" y2="${H / 2}"/><text class="ty" x="8" y="0">a typical stock</text><text x="8" y="22">better</text><text x="8" y="${H - 12}">worse</text>`;
    flock();
  };
  const flock = () => {
    const at = {}, many = {};
    for (const d of birds) many[d.horizon + d.side] = (many[d.horizon + d.side] || 0) + 1;
    $(".flock", svg).innerHTML = birds.filter((d) => HN.includes(d.horizon)).map((d) => {
      const i = HN.indexOf(d.horizon), side = d.side === "for" ? -1 : 1, k = `${i}${side}`; at[k] = (at[k] ?? -1) + 1;
      return `<g class="d ${d.status} ${d.side}" data-n="${d.n}" data-i="${i}" data-side="${side}" data-k="${at[k]}" data-of="${many[d.horizon + d.side]}" tabindex="0" role="button"><title></title><rect x="-3" y="-3" width="36" height="26" fill="transparent"/>${DUCK}</g>`;
    }).join("");
    $$(".flock .d", svg).forEach((g) => { const d = birds.find((b) => b.n === +g.dataset.n); $("title", g).textContent = `${d.side === "for" ? "For" : "Against"}: ${d.text}. ${{ holding: "Holding", slipping: "Slipping", lifted: "No longer true", open: "Not measured" }[d.status]}`; g.onclick = () => onDuck?.(d); g.onkeydown = (e) => e.key === "Enter" && onDuck?.(d); });
  };
  const frame = (t) => {
    const dt = Math.min(.032, (t - last) / 1000 || .016); last = t; let moving = false;
    for (let i = 0; i < cur.length; i++) {
      vel[i] += ((goal[i] - cur[i]) * 90 - vel[i] * 15) * dt; cur[i] += vel[i] * dt;
      if (Math.abs(goal[i] - cur[i]) > .0008 || Math.abs(vel[i]) > .004) moving = true; else { cur[i] = goal[i]; vel[i] = 0; }
    }
    paint(); raf = moving ? requestAnimationFrame(frame) : 0;
  };
  const paint = () => {
    if (!W()) return;                              // not on the page yet; the observer draws it
    const w = W(), f = spline(cur.map((_, i) => X(i)), cur.map(Y)); let p = "";
    for (let x = 0; x <= w; x += Math.max(3, w / 160)) p += (p ? "L" : "M") + x.toFixed(1) + " " + f(x).toFixed(1);
    $(".ty", svg).setAttribute("y", H / 2 + (f(40) > H / 2 + 1 ? -14 : 26));
    $(".wood", svg).setAttribute("d", p); $(".shade", svg).setAttribute("d", p);
    $(".knots", svg).innerHTML = cur.map((v, i) => `<circle cx="${X(i)}" cy="${Y(v).toFixed(1)}" r="3.500"/>`).join("");
    for (const g of $$(".flock .d", svg)) {
      const i = +g.dataset.i, s = +g.dataset.side, k = +g.dataset.k, row = Math.floor(k / 3), z = w < 560 ? .7 : 1, cx = X(i) + (k % 3 - (Math.min(3, +g.dataset.of) - 1) / 2) * 33 * z;
      const off = g.classList.contains("lifted") ? 13 : g.classList.contains("slipping") ? 4 : 0;
      g.setAttribute("transform", `translate(${(cx - 15 * z).toFixed(1)} ${(f(cx) + (s < 0 ? -21 * z - off - row * 22 : 4 + off + row * 22)).toFixed(1)}) scale(${z})`);
    }
  };
  const go = () => { if (calm()) { cur = [...goal]; vel.fill(0); paint(); } else if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };
  svg.setAttribute("aria-label", "The six horizons as one curve. " + horizons.map((h) => `${h.over}: ${h.word}`).join(". "));
  svg.addEventListener("pointermove", (e) => { const i = Math.floor((e.clientX - svg.getBoundingClientRect().left) / W() * HN.length); onPick?.(i); });
  grid(); paint(); go();
  const ro = new ResizeObserver(() => { grid(); paint(); }); ro.observe(box);
  return { set(hs) { goal = hs.map((h) => lean(h, market)); go(); }, poke(i, by = .5) { vel[i] += by * 9; go(); }, ducks(d) { birds = d; flock(); paint(); }, stop() { ro.disconnect(); cancelAnimationFrame(raf); } };
}

// ---------------------------------------------------------------- bars

/** Bars left and right of a middle line. rows: [{name, v, text, href}] */
export const sides = (rows, unit = "%") => {
  const top = Math.max(.5, ...rows.map((r) => Math.abs(r.v ?? 0)));
  return html`<div class="sides">${rows.map((r) => html`<a class="s" ${r.href ? raw(`href="${r.href}"`) : ""}><span class="k">${r.name}</span><span class="t"><i class="${r.v < 0 ? "neg" : "pos"}" style="width:${(Math.abs(r.v ?? 0) / top * 50).toFixed(2)}%"></i></span><span class="n ${r.v < -.05 ? "down" : r.v > .05 ? "up" : "flat"}">${r.v == null ? "–" : unit === "%" ? pct(r.v) : num(r.v)}</span></a>`)}</div>`;
};

/** Yearly figures as a small bar row. */
export function years(rows, key, name, fmt) {
  const a = rows.filter((r) => r[key] != null), top = Math.max(...a.map((r) => Math.abs(r[key])), 1), low = a.some((r) => r[key] < 0);
  if (a.length < 2) return "";
  return html`<figure class="years"><figcaption>${name}</figcaption><div class="b ${low ? "low" : ""}" role="img" aria-label="${name}: ${a.map((r) => `${r.period.slice(0, 7)} ${fmt(r[key])}`).join(", ")}">${a.map((r) => html`<span tabindex="0" data-tip="${fmt(r[key])}, ${r.label}"><i class="${r[key] < 0 ? "neg" : ""}" style="height:calc((100% - 20px) * ${(Math.abs(r[key]) / top).toFixed(3)})"></i><em>${r.label}</em></span>`)}</div></figure>`;
}

/** Who moves with whom: a triangle of numbers. c: {ids, pairs:[{a,b,r}]} */
export const triangle = (c, sym) => {
  const r = (a, b) => c.pairs.find((p) => (p.a === a && p.b === b) || (p.a === b && p.b === a))?.r;
  return html`<table class="tri"><caption class="sr">How much they move together, from minus one to one</caption><tbody>${c.ids.slice(1).map((a, i) => html`<tr><th scope="row">${sym[a]}</th>${c.ids.slice(0, i + 1).map((b) => { const v = r(a, b); return html`<td style="--k:${v == null ? 0 : Math.max(0, v).toFixed(2)}" title="${sym[a]} and ${sym[b]}">${v == null ? "–" : v.toFixed(2).replace("-", "−")}</td>`; })}</tr>`)}</tbody><tfoot><tr><td></td>${c.ids.slice(0, -1).map((b) => html`<th scope="col">${sym[b]}</th>`)}</tr></tfoot></table>`;
};
