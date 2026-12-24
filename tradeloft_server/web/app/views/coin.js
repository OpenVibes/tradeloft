// Coins: paid in one currency, priced in another. The form asks for the whole sum, because that is what an exchange shows.
import { $, $$, api, ask, done, fields, finder, html, money, on, raw, say } from "../parts.js";

/** 0.00012345: coins are counted to the eighth decimal, and further when there is almost nothing. */
export const coins = (q) => q.toLocaleString("en-IN", { maximumFractionDigits: q && Math.abs(q) < 1e-6 ? 12 : 8 });
/** What was given for it, in the money it was given in: "₹1,500 and USDT 20". */
export const given = (paid) => paid.map((p) => money(p.amount, p.currency, { d: Number.isInteger(p.amount) ? 0 : 2 })).join(" and ");
const look = (q) => api(`/coins?q=${encodeURIComponent(q)}`);
let known;
const W = { have: ["Own it already", (s) => `How much ${s} you have`, "What you paid for all of it"], buy: ["Bought", (s) => `How much ${s} you got`, "What you paid in all"], sell: ["Sold", (s) => `How much ${s} you sold`, "What you got in all"] };
export const currencies = (list, now) => html`<select name="currency">${list.map((c) => html`<option value="${c.code}" ${c.code === now ? raw("selected") : ""}>${c.code}${c.name ? `, ${c.name}` : ""}</option>`)}</select>`;

/** "Add crypto", "I bought more", "I sold some". x may be null: then it asks which coin. */
export function addCoin(x, then, kind = "have") {
  const start = x?.paid?.at(-1)?.currency || localStorage.coincur || "INR", today = new Date().toLocaleDateString("en-CA"), has = x?.quantity;
  let now = null, seq = 0;
  const d = ask(x ? x.name : "Add crypto", html`<form class="stack" data-do="saveCoin">
    ${x ? "" : html`<label class="f finder">Which coin<input data-find placeholder="Bitcoin, ETH, Solana" autofocus required></label>`}
    <div class="seg" role="group" aria-label="What happened" style="justify-self:start">${Object.entries(W).map(([k, w]) => html`<button type="button" data-k="${k}" aria-pressed="${k === kind}">${w[0]}</button>`)}</div>
    <label class="f"><span data-w1></span><input name="quantity" type="number" step="any" min="0" inputmode="decimal" placeholder="0.00000000" ${x ? raw("autofocus") : ""} required></label>
    <div class="cols"><label class="f"><span data-w2></span><input name="total" type="number" step="any" min="0" inputmode="decimal" required></label><label class="f">In which currency${currencies(known || [{ code: start, name: "" }], start)}</label></div>
    <label class="f" data-dated>On<input name="date" type="date" max="${today}" value="${today}"></label>
    <label class="f">A note, if you like<input name="note" maxlength="300"></label><p class="hint" data-sum aria-live="polite"></p>
    <div class="row end"><button class="btn">Write it down</button></div></form>`, { cls: "small" });
  const f = $("form", d), cur = () => f.currency.value;
  if (!known) look("").then((r) => { known = r.currencies; f.currency.innerHTML = String(currencies(known, cur())).replace(/^<select[^>]*>|<\/select>$/g, ""); }).catch(() => {});
  const sum = () => {
    const q = +f.quantity.value, t = +f.total.value, one = now?.here, each = t / q, far = q && t && one && (each / one > 15 || one / each > 15), s = x?.symbol;
    $("[data-sum]", d).textContent = !x ? "" : [
      q && t ? `${kind === "sell" ? "You sold at" : "You paid"} ${money(each, cur())} for one ${s}.` : "",
      one ? `One ${s} is ${money(one, cur())} now${q && kind !== "sell" ? `, so yours is worth ${money(q * one, cur())}` : ""}.` : "",
      far ? "That is far from today's price. Write the sum for all of it, not the price of one coin." : "",
      kind === "have" && has ? `This replaces what is written down about it now: ${coins(has)} ${s} for ${given(x.paid)}.` : kind === "sell" && has && q ? q > has * (1 + 1e-9) ? `You only have ${coins(has)}.` : `${coins(+(has - q).toPrecision(12))} ${s} left.` : "",
    ].filter(Boolean).join(" ");
  };
  const price = async () => { const me = ++seq; now = null; sum(); if (!x) return; const r = await api(`/coins/${encodeURIComponent(x.id)}?currency=${cur()}`).catch((e) => { say(e.message, "bad"); }); if (me === seq && r) { now = r; sum(); } };
  const pick = (k) => { kind = k; const s = x?.symbol || "of it"; $$("[data-k]", d).forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k)); $("[data-w1]", d).textContent = W[k][1](s); $("[data-w2]", d).textContent = W[k][2]; $("[data-dated]", d).hidden = k === "have"; sum(); };
  $$("[data-k]", d).forEach((b) => { b.onclick = () => pick(b.dataset.k); }); f.addEventListener("input", sum); f.currency.onchange = price; pick(kind); price();
  if (!x) finder($("[data-find]", d), (s) => { x = s; pick(kind); price(); f.quantity.focus(); }, { keep: true, find: async (q) => (await look(q)).coins, none: "No coin found by that name." });
  on({ async saveCoin() {
    const v = fields(f), stock = x?.id || (await look($("[data-find]", d).value)).coins[0]?.id, body = { stock, quantity: +v.quantity, total: +v.total, currency: v.currency, note: v.note };
    if (!stock) throw new Error("Choose a coin from the list first.");
    if (kind === "have") await api("/portfolio/holdings", body, "PUT"); else await api("/portfolio/trades", { ...body, side: kind, date: v.date });
    localStorage.coincur = v.currency; d.close(); await done("Written down", then); then?.();
  } });
}
