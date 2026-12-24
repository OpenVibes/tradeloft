import { Pct, $, $$, api, C, P, day, duck, html, href, label, num, on, pct, raw, show, stories, trend, way, when } from "../parts.js";
import { TREND, WORD, sides } from "../draw.js";

/** Drivers on the left, the Indian groups they move on the right, joined by lines as thick as the usual effect. */
function ripples(ds) {
  const L = ds.map((d) => ({ ...d, links: d.links.filter((l) => l.direct && Math.abs(l.usual_pct ?? 0) >= .2) })).filter((d) => d.links.length && d.week_pct != null).slice(0, 7);
  const groups = [...new Set(L.flatMap((d) => d.links.map((l) => l.name)))], rh = 46, H = Math.max(L.length * 58, groups.length * rh) + 30, W = 1000, ly = (i) => 30 + (i + .5) * (H - 30) / L.length, gy = (i) => 30 + (i + .5) * (H - 30) / groups.length;
  if (!L.length) return html`<p class="q">Nothing abroad moved enough this week.</p>`;
  const top = Math.max(.6, ...L.flatMap((d) => d.links.map((l) => Math.abs(l.usual_pct))));
  const total = groups.map((g) => L.map((d) => d.links.find((l) => l.name === g)?.usual_pct || 0).reduce((a, v) => Math.abs(v) > Math.abs(a) ? v : a, 0));   // the strongest link, not a sum: New York and Nasdaq are nearly the same news
  return html`<svg class="ripple" viewBox="0 0 ${W} ${H}" role="img" aria-label="What moved abroad this week and what that usually does here"><text class="q" x="0" y="14">This week</text><text class="q" x="${W}" y="14" text-anchor="end">Usually does to</text>
    ${L.map((d, i) => d.links.map((l) => { const j = groups.indexOf(l.name), w = 1.500 + Math.abs(l.usual_pct) / top * 15; return html`<path data-a="${i}" data-b="${j}" d="M330 ${ly(i)}C520 ${ly(i)} 540 ${gy(j)} 700 ${gy(j)}" stroke="${Math.abs(l.usual_pct) < .05 ? "var(--dim)" : l.usual_pct < 0 ? "var(--down)" : "var(--up)"}" stroke-opacity=".62" stroke-width="${w.toFixed(1)}"/>`; }))}
    ${L.map((d, i) => html`<g data-g="a${i}"><rect x="0" y="${ly(i) - 24}" width="330" height="48" fill="transparent"/><a href="${href(d)}"><text x="0" y="${ly(i) - 1}">${d.name}</text></a><text class="q" x="0" y="${ly(i) + 17}">${d.kind === "index" ? "index" : d.unit}</text><text x="316" y="${ly(i) + 6}" text-anchor="end" style="font-weight:640;font-size:19px;fill:${Math.abs(d.week_pct) < .05 ? "var(--quiet)" : d.week_pct < 0 ? "var(--down)" : "var(--up)"}">${pct(d.week_pct)}</text></g>`)}
    ${groups.map((g, j) => html`<g data-g="b${j}"><rect x="700" y="${gy(j) - 22}" width="300" height="44" fill="transparent"/><text x="716" y="${gy(j) + 5}">${g}</text><text x="${W}" y="${gy(j) + 5}" text-anchor="end" style="font-weight:600;fill:${Math.abs(total[j]) < .05 ? "var(--quiet)" : total[j] < 0 ? "var(--down)" : "var(--up)"}">${pct(total[j])}</text></g>`)}</svg><ul class="ripples">${L.map((d) => html`<li><p class="h"><a href="${href(d)}">${d.name}</a>${Pct(d.week_pct)}</p>${d.links.map((l) => html`<p class="l"><span>${l.name} usually</span>${Pct(l.usual_pct)}</p>`)}</li>`)}</ul>`;
}

export default async function market(el) {
  let m = await api("/market"), by = "1M";
  const draw = () => {
    const b = m.breadth, S = [["up", "Uptrend"], ["weakening", "Weakening"], ["recovering", "Recovering"], ["down", "Downtrend"]], sum = S.reduce((a, [k]) => a + (b.states[k] || 0), 0) || 1;
    const sec = [...m.sectors].map((s) => ({ ...s, v: by === "1D" ? s.quote?.pct : s.past[by] })).sort((x, y) => (y.v ?? -99) - (x.v ?? -99));
    const move = (xs, t) => html`<div><h3 style="margin-bottom:8px">${t}</h3><ul class="lines">${xs.map((x) => html`<li><a class="grow" href="${href(x)}">${x.symbol} <span class="q small">${x.name}</span></a>${P(x.id, x.quote, x)} ${C(x.id, x.quote)}</li>`)}</ul></div>`;
    show(el, html`<div class="lead"><h1>${m.regime.label === "Uptrend" ? "The market is rising" : m.regime.label === "Downtrend" ? "The market is falling" : "The market can't decide"}</h1><p>${m.regime.text} ${m.session.label}.</p></div>
      <div class="tape">${m.tape.map((x) => html`<a href="${href(x)}"><span class="k">${x.name}</span><span class="v">${P(x.id, x.quote, x)} ${C(x.id, x.quote)}</span></a>`)}</div>
      <section><header><h2>How wide it is</h2><p class="q">${b.up} rose and ${b.down} fell ${m.when}. ${b.above200 != null ? `${b.above200} in 100 stand above their 200-day average.` : ""}</p></header>
        <div class="breadth" role="img" aria-label="${S.map(([k, w]) => `${w}: ${b.states[k] || 0}`).join(", ")}">${S.map(([k]) => html`<span style="flex:${b.states[k] || 0};--c:${TREND[k]}"></span>`)}</div><p class="row q small" style="margin-top:9px;gap:4px 22px">${S.map(([k, w]) => html`<span class="key" style="--c:${TREND[k]}">${w} <b style="color:var(--chalk)">${Math.round((b.states[k] || 0) / sum * 100)}%</b></span>`)}<span>of ${b.looked} stocks</span></p></section>
      <section><header><h2>Ripples</h2><p class="q">What moved abroad this week, and what a week like that usually does here. Only links that held up in a test of ${num(m.ripple.tested, 0)} pairs.</p></header>${ripples(m.drivers)}
        <details style="margin-top:14px"><summary class="link" style="cursor:pointer">Beliefs that failed the test</summary><ul class="lines" style="max-width:760px;margin-top:10px">${m.ripple.myths.map((x) => html`<li><span>${x.claim}</span><span class="q small">${x.beta != null ? `measured ${x.beta < 0 ? "the other way" : "too weak"} in ${m.ripple.weeks} weeks` : ""}</span></li>`)}</ul></details></section>
      <section><header><h2>Sectors</h2><p class="q"></p><div class="seg">${[["1D", m.when === "today" ? "Today" : "Last day"], ["1W", "Week"], ["1M", "Month"], ["3M", "3 months"], ["1Y", "Year"]].map(([k, w]) => html`<button data-do="by" data-v="${k}" aria-pressed="${k === by}">${w}</button>`)}</div></header>${sides(sec.map((s) => ({ name: html`${trend(s.trend, { bare: true })} ${s.name}`, v: s.v, href: href(s) })))}</section>
      <section class="half" style="gap:20px 56px">${move(m.movers.up, `Up most ${m.when}`)}${move(m.movers.down, `Down most ${m.when}`)}</section>`);
    $$(".ripple g[data-g]", el).forEach((g) => { const [k, i] = [g.dataset.g[0], g.dataset.g.slice(1)]; g.onpointerenter = () => $$(`.ripple path[data-${k}="${i}"]`, el).forEach((p) => p.classList.add("hot")); g.onpointerleave = () => $$(".ripple .hot", el).forEach((p) => p.classList.remove("hot")); });
  };
  on({ by(b) { by = b.dataset.v; const t = scrollY; draw(); scrollTo(0, t); } });
  draw();
  let t; return { on: (e) => { if (e.kind === "market" || e.kind === "close") { clearTimeout(t); t = setTimeout(async () => { if (document.hidden) return; m = await api("/market"); const y = scrollY; draw(); scrollTo(0, y); }, 1500); } } };
}

export async function news(el) {
  let about = "", q = "", kind = "", list = [];
  const load = async (more) => { const r = (await api(`/news?about=${about}&q=${encodeURIComponent(q)}&kind=${kind}&limit=40${more ? `&before=${Date.parse(list.at(-1).at) / 1000}` : ""}`)).news; list = more ? [...list, ...r] : r; show($("[data-list]", el), html`${stories(list)}${r.length === 40 ? html`<button class="btn quiet" data-do="more" style="margin-top:18px">Older</button>` : ""}`); };
  show(el, html`<div class="head"><h1 style="flex:1">News</h1><input id="q" placeholder="Words in the headline" style="width:min(290px,100%)"></div><div class="row" style="margin-bottom:22px"><div class="seg"><button data-do="nabout" data-v="" aria-pressed="true">Everything</button><button data-do="nabout" data-v="followed" aria-pressed="false">What I follow</button><button data-do="nabout" data-v="portfolio" aria-pressed="false">What I own</button></div><div class="seg"><button data-do="nkind" data-v="" aria-pressed="true">All</button><button data-do="nkind" data-v="news" aria-pressed="false">News</button><button data-do="nkind" data-v="filing" aria-pressed="false">Filings</button></div></div><div style="max-width:820px" data-list></div>`);
  const press = (b) => { $$("button", b.parentNode).forEach((x) => x.setAttribute("aria-pressed", x === b)); return load(); };
  on({ nabout(b) { about = b.dataset.v; return press(b); }, nkind(b) { kind = b.dataset.v; return press(b); }, more: () => load(true) });
  let t; $("#q", el).oninput = (e) => { clearTimeout(t); q = e.target.value; t = setTimeout(load, 250); };
  await load(); return { on: (e) => { if (e.kind === "news" && scrollY < 200) load(); } };
}
