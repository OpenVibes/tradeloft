import { Gain } from "./portfolio.js";
import { $, $$, api, ahead, C, P, day, done, duck, html, href, label, money, num, on, pct, plural, raw, show, spark, stories, trend, way, when, low, minus } from "../parts.js";

const tape = (xs) => html`<div class="tape">${xs.map((x) => html`<a href="${href(x)}"><span class="k">${x.name}</span><span class="v">${P(x.id, x.quote, x)} ${C(x.id, x.quote)}</span></a>`)}</div>`;
const since = (iso) => { const t = new Date(iso), h = (Date.now() - t) / 36e5; return h < 1 ? "in the last hour" : h < 30 ? `since ${when(iso)}` : `since ${day(iso)}`; };

export default async function today(el) {
  let doc = await api("/today");
  const draw = () => {
    const t = doc, need = t.alerts.length + t.drafts.length + t.slipping.length, n = t.turns.length + t.moved.length + t.news.length + need;
    const outside = t.drivers.map((d) => ({ d, hit: d.links.filter((l) => l.direct && l.usual_pct != null).sort((a, b) => Math.abs(b.usual_pct) - Math.abs(a.usual_pct)).slice(0, 3) })).filter((x) => x.hit.length);
    show(el, html`
      <div class="lead"><h1>${n ? `${plural(n, "thing")} changed ${since(t.since)}` : "Nothing changed. Good."}</h1><p>${t.regime.text}</p></div>
      ${tape(t.tape)}
      <div class="two" style="margin-top:38px"><div>
        ${t.turns.length ? html`<section style="margin-top:0"><header><h2>Trends that turned</h2></header><ul class="log">${t.turns.map((x) => html`<li><a class="who" href="${href(x)}">${label(x)}<small>${x.name}</small></a><div>${trend({ state: x.state, word: x.word })}<p class="q small">Was ${trend(x.was)} until ${day(x.d)}</p></div><span></span></li>`)}</ul></section>` : ""}
        ${t.moved.length ? html`<section ${t.turns.length ? "" : raw(`style="margin-top:0"`)}><header><h2>Moved more than usual</h2></header><ul class="log">${t.moved.map((x) => html`<li><a class="who" href="${href(x)}">${label(x)}<small>${x.name}</small></a><div><p>${minus(x.text)}</p><p class="q small">${x.times ? `${num(x.times)} times a normal day` : ""}</p></div><div>${html`<p class="mv">${C(x.id, x.quote)}</p>`}${spark(x.spark, { w: 104, h: 30, trend: x.trend?.state })}</div></li>`)}</ul></section>` : ""}
        ${t.news.length ? html`<section><header><h2>News and filings that matter</h2><a class="link small" href="#/news">All news</a></header>${stories(t.news)}</section>` : ""}
        ${outside.length ? html`<section><header><h2>From outside India</h2></header><ul class="log">${outside.map(({ d, hit }) => html`<li><a class="who" href="${href(d)}">${d.name}<small>${pct(d.week_pct)} in a week</small></a><p>In a week like this: ${hit.map((l, i) => html`${i ? ", " : ""}${low(l.name)} usually <span class="n ${l.usual_pct < 0 ? "down" : "up"}">${pct(l.usual_pct)}</span>`)}.</p><span></span></li>`)}</ul><p class="q small" style="margin-top:8px">Averages over five years of weeks. One week can go the other way.</p></section>` : ""}
        <p class="last">${duck()}${!t.following ? html`You don't follow any stock yet. <a class="link" href="#/watch">Start your watchlist</a>` : !t.quiet ? "That's everything you follow." : t.quiet === 1 ? "Nothing changed in the one other stock you follow." : `Nothing else changed in the other ${t.quiet} you follow.`}</p>
      </div><aside>
        ${t.portfolio ? html`<section><header><h2>What you own</h2><a class="link small" href="#/portfolio">Portfolio</a></header><p style="font-size:23px;font-weight:620;line-height:1.2"><span class="n">${money(t.portfolio.value, t.portfolio.currency, { d: 0 })}</span></p><p class="small">${t.portfolio.day == null ? "" : html`${Gain(t.portfolio.day, t.portfolio.currency)} <span class="n ${way(t.portfolio.day_pct)}">${pct(t.portfolio.day_pct, 2)}</span> <span class="q">${t.portfolio.when}</span>`}</p>${t.portfolio.movers.length ? html`<ul class="lines" style="margin-top:8px">${t.portfolio.movers.map((m) => html`<li><a class="grow" href="${href(m)}">${label(m)}</a>${Gain(m.day, m.currency)}</li>`)}</ul>` : ""}</section>` : ""}
        ${need ? html`<section><header><h2>Needs your eyes</h2>${t.alerts.length ? html`<button class="link small" data-do="readAll">Mark alerts read</button>` : ""}</header><ul class="lines">
          ${t.alerts.map((a) => html`<li><a class="grow" href="${a.link || "#/alerts"}">${a.title}<small class="q small" style="display:block">${when(a.at)}</small></a></li>`)}
          ${t.slipping.map((d) => html`<li><a class="grow" href="${href(d)}">${d.symbol}: “${d.text}” ${d.status === "slipping" ? "is slipping" : "is no longer true"}</a></li>`)}
          ${t.drafts.map((d) => html`<li><a class="grow" href="#/page/${d.slug}">${d.title}<small class="q small" style="display:block">A draft by ${d.by}</small></a></li>`)}</ul></section>` : ""}
        ${t.tasks.length ? html`<section><header><h2>Agents at work</h2></header><ul class="lines">${t.tasks.map((k) => html`<li><a class="grow" href="#/task/${k.id}">${k.prompt.length > 90 ? k.prompt.slice(0, 88) + "…" : k.prompt}<small class="q small" style="display:block">${k.status === "working" ? k.notes.at(-1)?.text || `${k.agent} has started` : "Waiting for a free agent"}</small></a></li>`)}</ul></section>` : ""}
        ${t.coming.length ? html`<section><header><h2>Coming up</h2></header><ul class="lines">${t.coming.map((e) => html`<li><a href="${href(e)}">${e.symbol}<small class="q small" style="display:block">${e.title}</small></a><span class="q" style="white-space:nowrap">${ahead(e.d)}</span></li>`)}</ul></section>` : ""}
      </aside></div>`);
  };
  draw();
  on({ async readAll() { await api("/alerts/read", {}); again(); dispatchEvent(new Event("unread")); } });
  let t; const again = async () => { doc = await api("/today"); draw(); };
  return { on: (e) => { if (["news", "alert", "task", "page", "close", "portfolio"].includes(e.kind)) { clearTimeout(t); t = setTimeout(() => !document.hidden && again(), 1200); } } };
}
