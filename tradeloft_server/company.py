"""Company figures, worked out here from reported numbers so that each one can be traced: which quarters went in, which price."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timezone
from statistics import median
from typing import Any

from .db import jload, nice
from .market import IST, Market, times

LABELS = {"pe": ("P/E", "x", "Price against the last four quarters' profit"), "pb": ("P/B", "x", "Price against book value"),
          "mcap": ("Market value", "money", "Price times shares"), "roe": ("Return on equity", "%", "Yearly profit against shareholders' money"),
          "roce": ("Return on capital", "%", "Operating profit against shareholders' money plus debt"), "margin": ("Net margin", "%", "Profit out of each 100 of sales"),
          "op_margin": ("Operating margin", "%", "Operating profit out of each 100 of sales"), "debt_equity": ("Debt to equity", "x", "Borrowings against shareholders' money"),
          "cover": ("Interest cover", "x", "How many times operating profit pays the interest"), "yield": ("Dividend yield", "%", "Last 12 months' dividends against the price"),
          "fcf_yield": ("Free cash yield", "%", "Cash left after spending, against market value"), "sales_3y": ("Sales growth, 3 years", "% a year", ""),
          "profit_3y": ("Profit growth, 3 years", "% a year", ""), "sales_yoy": ("Sales, latest quarter", "% on last year", ""),
          "profit_yoy": ("Profit, latest quarter", "% on last year", ""), "cash_profit": ("Cash against profit", "%", "Operating cash over net profit, 3 years: under 70 is a warning"),
          "dilution": ("Share count, 3 years", "% change", "More shares means each owns less"),
          "issued": ("New shares since the year end", "%", "Issued after the last yearly accounts, often to pay for a company")}
HIGHER_BETTER = {"roe", "roce", "margin", "op_margin", "cover", "yield", "fcf_yield", "sales_3y", "profit_3y", "sales_yoy", "profit_yoy", "cash_profit"}


def grow(a: float | None, b: float | None, years: float = 1) -> float | None:
    return ((b / a) ** (1 / years) - 1) * 100 if a and b and a > 0 and b > 0 else None


def share_scale(m: Market, r: dict[str, Any], rows: list[dict[str, Any]], day: str) -> tuple[float | None, str]:
    """What the reported share counts must be multiplied by to match the price of `day`, and the split's date. None = can't tell.

    A price changes scale on the day of a split; Yahoo's share counts follow some days later, all at once. The paid-up capital
    reported with a count says which scale it is on: capital / count is the face value of a share, and that is known."""
    counts = [x for x in rows if x["metric"] == "OrdinarySharesNumber" and x["value"]]
    if not counts:
        return 1.0, ""
    new = max(counts, key=lambda x: (x["period"], x["span"]))
    by: dict[str, dict[str, Any]] = {}
    for e in m.events(r["id"], new["period"], day):
        if e["kind"] in ("split", "bonus") and e["d"] > new["period"] and (t := times(e["title"])):
            d = by.setdefault(e["d"], {"k": t[0], "was": None, "now": None, "bonus": False})
            d |= {"k": t[0], "was": t[1], "now": t[2]} if t[1] else {"bonus": True} if t[1] == 0 else {}
    if not by:
        return 1.0, ""
    last, k = max(by), math.prod(d["k"] for d in by.values())
    if datetime.fromtimestamp(new["got_at"], timezone.utc).date().isoformat() < min(by):
        return k, last
    cap = next((x["value"] for x in rows if x["metric"] == "CommonStock" and x["period"] == new["period"] and x["span"] == new["span"]), None)
    face = (jload(r.get("flags"), {}) or {}).get("face")
    if cap and len(by) == 1:
        f, e = cap / new["value"], by[last]
        near = lambda x: bool(x) and abs(f / x - 1) < 0.06  # noqa: E731
        if e["was"]:
            old, moved = near(e["was"]), near(e["now"])
        elif face:
            old, moved = near(face if e["bonus"] else face * k), near(face / k)
        else:
            old = moved = False
        if old != moved:
            return (k if old else 1.0), last
    return (1.0 if (date.fromisoformat(day) - date.fromisoformat(last)).days > 60 else None), last


def ratios(m: Market, id_: str, refresh: bool = True) -> dict[str, Any]:
    rows = m.facts(id_, refresh)
    if not rows:
        return {"have": False, "metrics": {}, "years": [], "quarters": [], "note": "No company figures for this one."}
    r = m.get(id_)
    fy: dict[str, dict[str, float]] = {}
    qs: dict[str, dict[str, float]] = {}
    cur = ""
    for x in rows:
        (fy if x["span"] == "FY" else qs).setdefault(x["period"], {})[x["metric"]] = x["value"]
        cur = x["cur"] if x["cur"] and x["metric"] in ("OperatingRevenue", "NetIncome") else cur
    fx = 1.0
    if cur and r["currency"] and cur != r["currency"]:
        q = m.quote("DRV:USDINR")
        if {cur, r["currency"]} == {"USD", "INR"} and q:
            fx = q["price"] if cur == "USD" else 1 / q["price"]
        else:
            return {"have": False, "metrics": {}, "years": [], "quarters": [], "note": f"Its accounts are in {cur} and its price in {r['currency']}."}
    quote = m.quote(id_)
    scale, split = share_scale(m, r, rows, datetime.fromisoformat(quote["at"].replace("Z", "+00:00")).astimezone(IST).date().isoformat() if quote else date.today().isoformat())
    for d in (*fy.values(), *qs.values()):
        for k in d:
            if k not in ("OrdinarySharesNumber", "PeRatio", "PbRatio"):
                d[k] *= fx
        if "OrdinarySharesNumber" in d:
            d["OrdinarySharesNumber"] = d["OrdinarySharesNumber"] * scale if scale else 0
    F, Q = [fy[k] | {"period": k} for k in sorted(fy)], [qs[k] | {"period": k} for k in sorted(qs) if "NetIncome" in qs[k] or "OperatingRevenue" in qs[k]]
    L: dict[str, Any] = F[-1] if F else {}
    P: dict[str, Any] = F[-2] if len(F) > 1 else {}
    prof = lambda d: d.get("NetIncomeCommonStockholders", d.get("NetIncome"))  # noqa: E731
    four = Q[-4:]
    straight = len(four) == 4 and (date.fromisoformat(four[-1]["period"]) - date.fromisoformat(four[0]["period"])).days < 290 and all(prof(q) is not None for q in four)
    ttm = straight and four[-1]["period"] > str(L.get("period", ""))
    profit = sum(prof(q) for q in four) if ttm else prof(L)  # type: ignore[misc]
    sales = sum(q.get("OperatingRevenue") or 0 for q in four) if ttm and all(q.get("OperatingRevenue") for q in four) else L.get("OperatingRevenue")
    basis = f"four quarters to {nice(four[-1]['period'])}" if ttm else f"year to {nice(L.get('period') or '')}"
    shares = next((q["OrdinarySharesNumber"] for q in reversed(list(qs.values())) if q.get("OrdinarySharesNumber")), None) or L.get("OrdinarySharesNumber")
    price = quote["price"] if quote else None
    mcap = price * shares if price and shares else None
    eq, prev_eq = L.get("StockholdersEquity"), P.get("StockholdersEquity")
    bank = r["sector"] in ("Financial Services", "Banks")
    div = sum(float(e["title"].split()[1]) for e in m.events(id_, date.fromordinal(date.today().toordinal() - 365).isoformat(), date.today().isoformat()) if e["kind"] == "dividend" and e["title"].startswith("Dividend "))
    out: dict[str, float | None] = {
        "mcap": mcap, "pe": mcap / profit if mcap and profit and profit > 0 else None, "pb": mcap / eq if mcap and eq and eq > 0 else None,
        "roe": prof(L) / ((eq + (prev_eq or eq)) / 2) * 100 if eq and eq > 0 and prof(L) is not None else None,  # type: ignore[operator]
        "margin": profit / sales * 100 if profit is not None and sales else None,
        "yield": div / price * 100 if price else None,
        "sales_3y": grow(F[-4].get("OperatingRevenue"), L.get("OperatingRevenue"), 3) if len(F) >= 4 else None,
        "profit_3y": grow(prof(F[-4]), prof(L), 3) if len(F) >= 4 else None,
        "dilution": (shares / F[-4]["OrdinarySharesNumber"] - 1) * 100 if len(F) >= 4 and shares and F[-4].get("OrdinarySharesNumber") else None,
        "issued": (shares / L["OrdinarySharesNumber"] - 1) * 100 if shares and L.get("OrdinarySharesNumber") else None}
    notes = ["Worked out here from reported figures. Banks are read differently: debt and cash flow don't apply."] if bank else []
    if not scale:
        notes.append(f"It split or issued bonus shares on {nice(split)}, and the reported share count can't be matched to the new price yet. P/E, P/B and market value are left out until it can.")
    if (out["issued"] or 0) > 10:
        notes.append(f"It has {out['issued']:.0f}% more shares than on {nice(L['period'])}. The P/E counts all of them, but the last four quarters may hold only part of the profit they paid for.")
    if len(Q) >= 5:
        year_ago = next((q for q in Q[:-1] if 350 <= (date.fromisoformat(Q[-1]["period"]) - date.fromisoformat(q["period"])).days <= 380), None)
        if year_ago:
            out["sales_yoy"] = grow(year_ago.get("OperatingRevenue"), Q[-1].get("OperatingRevenue"))
            out["profit_yoy"] = grow(prof(year_ago), prof(Q[-1]))
    if not bank:
        op, cap = L.get("OperatingIncome"), (eq or 0) + (L.get("TotalDebt") or 0)      # owners' money and lenders'; customers' advances are neither
        cash = [(f.get("OperatingCashFlow"), prof(f)) for f in F[-3:]]
        out |= {"roce": op / cap * 100 if op is not None and cap > 0 else None, "op_margin": op / L["OperatingRevenue"] * 100 if op is not None and L.get("OperatingRevenue") else None,
                "debt_equity": L.get("TotalDebt", 0) / eq if eq and eq > 0 else None,
                "cover": op / L["InterestExpense"] if op and L.get("InterestExpense") else None,
                "fcf_yield": L["FreeCashFlow"] / mcap * 100 if mcap and L.get("FreeCashFlow") is not None else None,
                "cash_profit": sum(a for a, _ in cash) / sum(b for _, b in cash) * 100 if cash and all(a is not None and b and b > 0 for a, b in cash) else None}  # type: ignore[misc]
    past = pe_history(m, id_, F, prof, fx)
    if past and out["pe"]:
        out["pe_median"] = median(past)
    met = {k: {"value": round(v, 4), "label": LABELS.get(k, ("Its usual P/E", "x", "Median of the last years"))[0], "unit": LABELS.get(k, ("", "x", ""))[1],
               "about": LABELS.get(k, ("", "", "Median of the last years"))[2]} for k, v in out.items() if v is not None}
    line = lambda d: {"period": d["period"], "sales": d.get("OperatingRevenue"), "profit": prof(d), "cash": d.get("FreeCashFlow"), "debt": d.get("TotalDebt"), "equity": d.get("StockholdersEquity")}  # noqa: E731
    return {"have": True, "metrics": met, "years": [line(f) for f in F], "quarters": [line(q) for q in Q], "currency": r["currency"], "basis": basis, "bank": bank,
            "source": rows[0]["source"], "converted": fx != 1.0, "note": " ".join(notes)}


def pe_history(m: Market, id_: str, F: list[dict[str, Any]], prof: Any, fx: float) -> list[float]:
    """The P/E on each past quarter end, using the year's profit that was known by then (90 days after the year end)."""
    bars = m.db.q("SELECT substr(d,1,7) AS mo, MAX(d) AS d, c FROM bars WHERE id=? GROUP BY mo HAVING CAST(substr(mo,6,2) AS INTEGER)%3=0 ORDER BY mo", (id_,))
    out = []
    for b in bars:
        known = [f for f in F if (date.fromisoformat(b["d"]) - date.fromisoformat(f["period"])).days >= 90]
        if known and (prof(known[-1]) or 0) > 0 and known[-1].get("OrdinarySharesNumber"):
            out.append(b["c"] * known[-1]["OrdinarySharesNumber"] / prof(known[-1]))
    return [x for x in out if 0 < x < 400][-20:]
