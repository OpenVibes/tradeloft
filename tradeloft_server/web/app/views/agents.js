import { $, $$, api, addWatch, day, done, duck, every, fields, finder, html, href, label, menu, node, num, on, plural, raw, say, show, state, sure, when } from "../parts.js";
import { DOTS } from "../parts.js";
import { paper } from "./research.js";

const ST = { queued: "Waiting for a free agent", working: "Working", done: "Done", failed: "Didn't finish", cancelled: "Stopped" };
const task = (t, full) => html`<li class="task ${t.status}"><div class="row" style="align-items:flex-start"><h3 class="grow">${full ? t.prompt : html`<a href="#/task/${t.id}" style="text-decoration:none">${t.prompt}</a>`}</h3>${["queued", "working"].includes(t.status) ? html`<button class="btn quiet tiny" data-do="stopTask" data-id="${t.id}">Stop</button>` : ""}</div>
  <p class="q small">${ST[t.status]}${t.worker ? `, ${t.agent || "an agent"} on ${t.worker}` : t.agent ? `, for ${t.agent}` : ""}, ${when(t.finished_at || t.started_at || t.created_at)}${t.stocks.length ? html`. About ${t.stocks.map((s, i) => html`${i ? ", " : ""}<a href="${href(s)}">${s.symbol}</a>`)}` : ""}</p>
  ${t.notes.length && (full || t.status === "working") ? html`<ul class="notes">${(full ? t.notes : t.notes.slice(-3)).map((n) => html`<li><span>${when(n.at)}</span><span>${n.text}</span></li>`)}</ul>` : ""}
  ${t.summary ? full ? html`<div class="panel md" data-sum style="margin-top:14px"></div>` : html`<p style="margin-top:8px;max-width:820px">${t.summary.length > 420 ? t.summary.slice(0, 400) + "…" : t.summary}</p>` : ""}
  ${t.made.length ? html`<p class="row" style="margin-top:9px">${t.made.map((m) => html`<a class="chip" href="#/page/${m.slug}">${m.title}</a>`)}</p>` : ""}</li>`;
on({ async stopTask(b) { await api(`/tasks/${b.dataset.id}/cancel`, {}); say("Stopped"); dispatchEvent(new Event("again")); } });
const tabs = (now) => html`<div class="seg">${[["agents", "Questions"], ["watches", "Watches"], ["alerts", "Alerts"]].map(([k, w]) => html`<a href="#/${k}" ${k === now ? raw(`aria-current="page"`) : ""}>${w}</a>`)}</div>`;

export default async function agents(el) {
  let picked = [];
  const chips = () => show($("[data-who]", el), html`${picked.map((x, i) => html`<span class="chip" style="padding-right:4px">${label(x)}<button type="button" data-un="${i}" aria-label="Remove" style="padding:0 6px;font-size:18px;line-height:1">×</button></span>`)}`);
  show(el, html`<div class="head"><h1 style="flex:1">What should they find out?</h1>${tabs("agents")}</div>
    <form class="ask" data-do="sendTask"><textarea name="prompt" aria-label="Your question" required placeholder="Who are the three best shipbuilders outside India, and what does each earn on its capital?"></textarea><div class="row"><span class="row" data-who style="gap:6px"></span><label class="finder" style="width:190px"><input id="who" aria-label="About which stocks" placeholder="About which stocks?" style="min-height:36px"></label><span class="grow"></span><select name="agent" aria-label="Which agent" style="width:auto"><option value="">Whoever is free</option><option value="claude">Claude</option><option value="codex">Codex</option><option value="local">Local model</option></select><button class="btn">Send it</button></div></form>
    <p class="q small" data-state style="margin-top:12px"></p><ul data-list style="margin-top:22px"></ul>`);
  finder($("#who", el), (x) => { if (!picked.some((p) => p.id === x.id)) picked.push(x); chips(); });
  $("[data-who]", el).onclick = (e) => { const i = e.target.dataset.un; if (i != null) { picked.splice(+i, 1); chips(); } };
  const load = async () => {
    const r = await api("/tasks"), here = r.workers.filter((w) => w.here);
    show($("[data-state]", el), here.length ? html`${here.map((w) => `${w.name} is connected with ${w.agents.join(" and ")}`).join(". ")}.` : html`No computer with agents is connected. ${r.local.ready ? "The local model answers from Tradeloft's own numbers until one is." : ""} <a href="#/settings/agents">Connect one</a>`);
    show($("[data-list]", el), r.tasks.length ? html`${r.tasks.map((t) => task(t))}` : html`<div class="empty">${duck()}<p>Nothing asked yet. The agent researches with Tradeloft's numbers and the web, and writes a page you can keep.</p></div>`);
  };
  on({ async sendTask(f) { const v = fields(f); await api("/tasks", { ...v, stocks: picked.map((p) => p.id) }); f.reset(); picked = []; chips(); say("Sent"); await load(); } });
  addEventListener("again", load); await load();
  return { on: (e) => { if (e.kind === "task") load(); }, stop: () => removeEventListener("again", load) };
}

export async function oneTask(el, [n]) {
  let stop; const load = async () => { const t = (await api(`/tasks/${n}`)).task; show(el, html`<p class="q" style="margin-bottom:6px"><a href="#/agents">All questions</a></p><ul style="max-width:860px">${task(t, true)}</ul>`); if (t.summary) { stop?.(); stop = await paper($("[data-sum]", el), t.summary); } };
  addEventListener("again", load); await load();
  return { on: (e) => { if (e.kind === "task" && e.id === +n) load(); }, stop: () => { stop?.(); removeEventListener("again", load); } };
}

const LOUD = ["in the daily note", "in the list", "rings the phone"];
export async function watches(el) {
  const load = async () => {
    const ws = (await api("/watches")).watches;
    show(el, html`<div class="head"><h1 style="flex:1">Watches</h1>${tabs("watches")}<button class="btn" data-do="newWatch">New watch</button></div><p class="q" style="font-size:19px;margin:0 0 20px;max-width:740px">Tradeloft looks at these by itself, as often as you say, whether this page is open or not.</p>
      <div>${ws.map((w) => html`<div class="watch"><input type="checkbox" class="switch" role="switch" aria-label="${w.name}" ${w.on ? raw("checked") : ""} data-w="${w.id}"><div><b style="font-weight:560">${w.name}</b><p class="q small">${w.target_names.join(", ")}. ${w.last_note || (w.last_at ? `Last looked ${when(w.last_at)}` : "Not looked yet")}${w.fired ? `. Told you ${plural(w.fired, "time")}` : ""}</p><p class="q small">Looks ${every(w.every_minutes)}, ${LOUD[w.loud]}</p></div><button class="icon" data-do="watchMenu" data-id="${w.id}" aria-label="More for ${w.name}">${raw(DOTS)}</button></div>`)}</div>`);
    $$("[data-w]", el).forEach((c) => { c.onchange = async () => { await api(`/watches/${c.dataset.w}`, { on: c.checked }, "PATCH"); say(c.checked ? "Watching again" : "Paused"); }; });
    on({
      newWatch: () => addWatch(null, load),
      watchMenu(b) {
        const id = b.dataset.id, w = ws.find((x) => x.id === +id), set = (v, t) => async () => { await api(`/watches/${id}`, v, "PATCH"); say(t); load(); };
        menu(b, [["Look now", async () => { const r = await api(`/watches/${id}/run`, {}); say(r.fired ? `Found ${plural(r.fired, "thing")}` : r.watch?.last_note || "Nothing new"); load(); }], ...[[1, "every minute"], [15, "every 15 minutes"], [60, "every hour"], [1440, "every day"]].filter(([m]) => m !== w.every_minutes).map(([m, t]) => [`Look ${t}`, set({ every_minutes: m }, `Now ${t}`)]), ...[0, 1, 2].filter((l) => l !== w.loud).map((l) => [["Only in the daily note", "Show in the list", "Ring my phone"][l], set({ loud: l }, "Changed")]), ["Remove", async () => { await api(`/watches/${id}`, undefined, "DELETE"); await done("Watch removed", load); load(); }]]);
      },
    });
  };
  await load(); return { on: (e) => { if (e.kind === "alert") load(); } };
}
export async function alerts(el) {
  let quiet = false;
  const load = async () => {
    const r = await api(`/alerts?limit=120&quiet=${quiet}`);
    show(el, html`<div class="head"><h1 style="flex:1">Alerts</h1>${tabs("alerts")}${r.unread ? html`<button class="btn quiet" data-do="readThem">Mark all read</button>` : ""}</div><ul class="log" style="max-width:900px">${r.alerts.map((a) => html`<li style="grid-template-columns:110px minmax(0,1fr) auto"><span class="q small">${when(a.at)}</span><div><a href="${a.link || "#/alerts"}" style="text-decoration:none"><b style="font-weight:${a.read ? 440 : 640}">${a.title}</b></a><p class="q small">${a.body}</p></div>${a.read ? html`<span></span>` : html`<span class="chip look">New</span>`}</li>`)}</ul>${r.alerts.length ? "" : html`<div class="empty">${duck()}<p>Quiet so far.</p></div>`}<p style="margin-top:18px"><button class="link small" data-do="quieter">${quiet ? "Hide what only waits for the daily note" : "Show what only waits for the daily note"}</button></p>`);
    on({ quieter() { quiet = !quiet; load(); }, async readThem() { await api("/alerts/read", {}); load(); dispatchEvent(new Event("unread")); } });
  };
  await load(); return { on: (e) => { if (e.kind === "alert") load(); } };
}
