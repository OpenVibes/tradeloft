"""One stock over six horizons: the next day, week, month, year, five years and ten.

Short horizons (1D, 1W, 1M, 1Y) are about odds and normal size of a move. The odds come from signals whose strength was
measured on Indian stocks from 2017 to 2026 (`STRENGTH`, a rank correlation with what happened next). They are weak, as they
are everywhere, so honest odds stay between 42 and 58 in 100 and "no edge" is the usual answer. The range is the band that
held the price about 8 times out of 10 in the same test.

Long horizons (5Y, 10Y) are arithmetic about the business: growth, what the market pays for it, dividends and new shares,
in three cases. That isn't a forecast; it shows what has to be true."""

from __future__ import annotations

import math
from bisect import bisect_right
from datetime import date, timedelta
from statistics import fmean, pstdev
from typing import Any

from . import trend
from .company import HIGHER_BETTER

HORIZONS = ("1D", "1W", "1M", "1Y", "5Y", "10Y")
DAYS = {"1D": 1, "1W": 5, "1M": 21, "1Y": 252, "5Y": 1260, "10Y": 2520}
SPELL = {"1D": "next trading day", "1W": "next week", "1M": "next month", "1Y": "next year", "5Y": "next 5 years", "10Y": "next 10 years"}
# signal -> horizon -> rank correlation with the return that followed (own test, 220 large Indian stocks, 2017 to 2026)
STRENGTH = {
    "dip": {"1D": 0.022, "1W": 0.028},
    "year": {"1D": 0.011, "1W": 0.026, "1M": 0.046, "1Y": 0.033},
    "half": {"1M": 0.027, "1Y": 0.053},
    "near_high": {"1D": 0.011, "1W": 0.016, "1M": 0.026},
    "trend": {"1W": 0.011, "1M": 0.021, "1Y": 0.056},
    "relative": {"1M": 0.017, "1Y": 0.068},
}
SAY = {"dip": ("Fell this week, and dips tend to be bought back", "Jumped this week, and jumps tend to fade"),
       "year": ("Strong year, leaving out the last month", "Weak year, leaving out the last month"),
       "half": ("Strong half-year, leaving out the last month", "Weak half-year, leaving out the last month"),
       "near_high": ("Close to its 52-week high", "Far below its 52-week high"),
       "trend": ("Averages point up", "Averages point down"),
       "relative": ("Beat the market over 3 months", "Behind the market over 3 months")}
USUAL = {"dip": (0.0, 4.2), "year": (12.0, 34.0), "half": (6.0, 21.0), "near_high": (-15.0, 12.0), "trend": (0.0, 2.2), "relative": (0.0, 13.0)}   # mean, spread
LONG_RUN = {"IN": 11.0, "US": 8.5, "WORLD": 7.0}        # % a year, what shares have to earn for the risk
GROWTH = {"IN": 10.0, "US": 5.5, "WORLD": 5.0}          # % a year, the economy in money terms: where growth ends up


def pct(a: float, b: float) -> float:
    return (b / a - 1) * 100


def signals(bars: trend.Bars, bench: dict[str, float], t: dict[str, Any] | None = None) -> dict[str, float]:
    """The raw signals of one stock on its last bar."""
    c = [b["tr"] or b["c"] for b in bars]
    n, out = len(c), {}
    if n > 6:
        out["dip"] = -pct(c[-6], c[-1])
    if n > 253:
        out["year"] = pct(c[-253], c[-22])
    if n > 127:
        out["half"] = pct(c[-127], c[-22])
    if n > 60:
        out["near_high"] = pct(max(b["h"] or b["c"] for b in bars[-252:]), bars[-1]["c"])
    if t and t["state"] != "none":
        out["trend"] = (t["for"] - t["against"]) / 7 * 3
    if n > 64:
        a, b = bench_at(bench, bars[-64]["d"]), bench_at(bench, bars[-1]["d"])
        if a and b:
            out["relative"] = pct(bars[-64]["c"], bars[-1]["c"]) - pct(a, b)      # the index has no dividends in it either
    return out


def bench_at(bench: dict[str, float], d: str) -> float | None:
    if d in bench:
        return bench[d]
    y = date.fromisoformat(d)
    for back in range(1, 12):
        k = (y - timedelta(days=back)).isoformat()
        if k in bench:
            return bench[k]
    return None


def spread_of(rows: list[dict[str, float]]) -> dict[str, tuple[float, float]]:
    """How each signal is spread over the market today, to judge one stock against the rest."""
    out = {}
    for k in USUAL:
        xs = sorted(r[k] for r in rows if k in r)
        if len(xs) >= 60:
            cut = xs[len(xs) // 50: len(xs) - len(xs) // 50]
            out[k] = (fmean(cut), max(pstdev(cut), 1e-6))
    return out


def odds(sig: dict[str, float], h: str, spread: dict[str, tuple[float, float]]) -> tuple[float, list[dict[str, Any]]]:
    """Chance in 100 of beating the typical stock over this horizon, with each signal's share."""
    parts, top, power = [], 0.0, 0.0
    for k, by in STRENGTH.items():
        if h in by and k in sig:
            mean, sd = spread.get(k) or USUAL[k]
            z = max(-2.5, min(2.5, (sig[k] - mean) / sd))
            parts.append({"key": k, "z": z, "part": by[h] * z})
            top, power = max(top, by[h]), power + by[h] ** 2
    if not parts:
        return 50.0, []
    z = max(-2.5, min(2.5, sum(p["part"] for p in parts) / math.sqrt(power)))
    chance = 50 + 40 * top * 1.15 * z
    why = [{"text": SAY[p["key"]][0 if p["z"] > 0 else 1], "way": "up" if p["z"] > 0.35 else "down" if p["z"] < -0.35 else "flat", "size": round(abs(p["part"]) * 1000)}
           for p in sorted(parts, key=lambda p: -abs(p["part"])) if abs(p["z"]) > 0.35]
    return chance, why


def swing_of(bars: trend.Bars) -> tuple[float, float]:
    """Daily volatility: what it is lately (weighted to recent days) and over the last year."""
    r = [math.log((b["tr"] or b["c"]) / (a["tr"] or a["c"])) for a, b in zip(bars[-253:], bars[-252:])]
    if len(r) < 20:
        return 0.02, 0.02
    v = fmean(x * x for x in r[:20])
    for x in r[20:]:
        v = 0.94 * v + 0.06 * x * x
    return math.sqrt(v), pstdev(r)


def band(bars: trend.Bars, h: str, market: str) -> dict[str, float]:
    """Where the price ends up 8 times out of 10 if the coming days are like the past year's."""
    near, year = swing_of(bars)
    n = DAYS[h]
    w = {"1D": 0.7, "1W": 0.7, "1M": 0.5}.get(h, 0.0)
    s = math.sqrt(w * near ** 2 + (1 - w) * year ** 2) * math.sqrt(n)
    mid = math.log(1 + LONG_RUN[market] / 100) * n / 252 - s * s / 2 if n >= 252 else 0.0
    price = bars[-1]["c"]
    z = 1.41 if n >= 252 else 1.28            # over a year the plain band held the price 75 times in 100, so it is drawn wider
    lo, hi = math.exp(mid - z * s), math.exp(mid + z * s)
    return {"low": price * lo, "high": price * hi, "low_pct": (lo - 1) * 100, "high_pct": (hi - 1) * 100, "typical_pct": s * 0.6745 * 100}


def long_case(m: dict[str, Any], price: float, h: str, market: str, own: dict[str, float] | None = None) -> dict[str, Any] | None:
    """Growth + a change in what people pay + dividends - new shares, per year, in three cases."""
    v = {k: x["value"] for k, x in m.items()}
    pe, years = v.get("pe"), 5 if h == "5Y" else 10
    if not pe or pe > 300:
        return None
    econ, past = GROWTH[market], v.get("profit_3y")
    keep = 0.55 if years == 5 else 0.3
    base = econ + (max(-5.0, min(28.0, past)) - econ) * keep if past is not None else econ
    fair = v.get("pe_median") or (22 if market == "IN" else 19)
    sane = 22 if market == "IN" else 19
    exit_pe = math.exp(math.log(max(6, min(70, fair))) * (0.6 if years == 5 else 0.35) + math.log(sane) * (0.4 if years == 5 else 0.65))
    own = own or {}
    base, exit_pe = own.get("growth", base), own.get("exit_pe", exit_pe)
    div, dil = min(v.get("yield") or 0, 8), ((1 + (v.get("dilution") or 0) / 100) / (1 + (v.get("issued") or 0) / 100) - 1) * 100      # what it issues as a habit, without one big issue since
    dil = max(-3.0, min(6.0, dil / 3)) if abs(dil) < 25 else 0.0
    cases = {}
    for name, g, x in (("bad", base - (7 if years == 5 else 5), exit_pe * 0.7), ("middle", base, exit_pe), ("good", base + (6 if years == 5 else 4), exit_pe * 1.25)):
        rate = ((x / pe) ** (1 / years) - 1) * 100
        total = ((1 + g / 100) * (1 + rate / 100) - 1) * 100 + div - dil
        cases[name] = {"a_year": round(total, 1), "growth": round(g, 1), "price_paid": round(rate, 1), "dividends": round(div, 1), "new_shares": round(-dil, 1),
                       "exit_pe": round(x, 1), "worth": round(price * (1 + total / 100) ** years, 2)}
    want = LONG_RUN[market] + 1
    need = ((1 + (want - div + dil) / 100) / (exit_pe / pe) ** (1 / years) - 1) * 100
    return {"cases": cases, "needs": {"for_return": want, "growth": round(need, 1), "had": round(past, 1) if past is not None else None, "exit_pe": round(exit_pe, 1)}, "own": bool(own)}


def health(m: dict[str, Any], bank: bool) -> list[dict[str, Any]]:
    """Yes/no checks on the business, the same for every company."""
    v = {k: x["value"] for k, x in m.items()}
    tests = [("roe", "Earns over 15% on shareholders' money", lambda x: x >= 15), ("profit_3y", "Profit grew over 8% a year", lambda x: x >= 8),
             ("sales_3y", "Sales grew over 8% a year", lambda x: x >= 8), ("dilution", "Didn't issue many new shares", lambda x: x <= 5)]
    if not bank:
        tests += [("roce", "Earns over 15% on all capital", lambda x: x >= 15), ("debt_equity", "Borrows less than it owns", lambda x: x <= 1),
                  ("cash_profit", "Profit arrives as cash", lambda x: x >= 70), ("cover", "Interest is easy to pay", lambda x: x >= 4)]
    return [{"key": k, "text": t, "ok": bool(f(v[k])) if k in v else None, "value": round(v[k], 1) if k in v else None} for k, t, f in tests]


def past_returns(bars: trend.Bars, bench: dict[str, float]) -> dict[str, dict[str, float | None]]:
    out: dict[str, dict[str, float | None]] = {}
    days = [b["d"] for b in bars]
    for h, n in DAYS.items():
        k = len(bars) - 1 - n
        if n >= 252 and bars:
            y = date.fromisoformat(days[-1])
            start = (y - timedelta(days=round(365.25 * n / 252))).isoformat()
            k = bisect_right(days, start) - 1
            if k < 0 and days[0] <= (y - timedelta(days=round(365.25 * n / 252 * 0.985))).isoformat():
                k = 0
        if k < 0 or len(bars) < 2:
            out[h] = {"pct": None, "bench": None, "a_year": None}
            continue
        a, b = bars[k], bars[-1]
        x, p, q = pct(a["tr"] or a["c"], b["tr"] or b["c"]), bench_at(bench, a["d"]), bench_at(bench, b["d"])
        out[h] = {"pct": round(x, 2), "bench": round(pct(p, q), 2) if p and q else None, "a_year": round(((1 + x / 100) ** (252 / n) - 1) * 100, 1) if n > 252 else None, "from": a["d"]}
    return out


def view(bars: trend.Bars, bench: dict[str, float], market: str, comp: dict[str, Any], t: dict[str, Any],
         spread: dict[str, tuple[float, float]], own: dict[str, dict[str, float]] | None = None) -> dict[str, Any]:
    """The whole six-horizon answer for one stock."""
    sig, price, met = signals(bars, bench, t), bars[-1]["c"], comp.get("metrics") or {}
    checks = health(met, bool(comp.get("bank"))) if met else []
    known = [c for c in checks if c["ok"] is not None]
    rows = []
    for h in HORIZONS:
        row: dict[str, Any] = {"h": h, "over": SPELL[h]}
        if h in ("5Y", "10Y"):
            case = long_case(met, price, h, market, (own or {}).get(h))
            passed = sum(1 for c in known if c["ok"])
            if case:
                mid, want = case["cases"]["middle"]["a_year"], LONG_RUN[market]
                sound = passed / len(known) if known else 0.5
                lean = "up" if mid >= want + 2 and sound >= 0.6 else "down" if mid <= want - 4 or sound < 0.35 else "flat"
                word = {"up": "Worth holding on these numbers", "down": "Hard to justify at this price", "flat": "Fair, no bargain"}[lean]
                why = [{"text": f"{passed} of {len(known)} business checks pass", "way": "up" if sound >= 0.6 else "down" if sound < 0.4 else "flat", "size": 3},
                       {"text": f"Needs profit to grow {case['needs']['growth']:.0f}% a year to return {case['needs']['for_return']:.0f}%" + (f"; it did {case['needs']['had']:.0f}%" if case["needs"]["had"] is not None else ""),
                        "way": "up" if case["needs"]["had"] is not None and case["needs"]["had"] > case["needs"]["growth"] + 2 else "down" if case["needs"]["had"] is None or case["needs"]["had"] < case["needs"]["growth"] - 2 else "flat", "size": 3}]
                row |= {"kind": "business", "lean": lean, "word": word, "chance": None, "case": case, "why": why, "sure": "judgement",
                        "range": {"low_pct": case["cases"]["bad"]["a_year"], "high_pct": case["cases"]["good"]["a_year"], "mid_pct": mid, "a_year": True}}
            else:
                row |= {"kind": "business", "lean": "flat", "word": "Not enough to judge", "chance": None, "case": None, "sure": "none", "range": None,
                        "why": [{"text": "It makes no steady profit, so growth and price can't be put together" if met else "No company figures", "way": "down" if met else "flat", "size": 1}]}
        else:
            ch, why = odds(sig, h, spread)
            lean = "up" if ch >= 52.5 else "down" if ch <= 47.5 else "flat"
            row |= {"kind": "odds", "lean": lean, "word": {"up": "Leans up", "down": "Leans down", "flat": "No edge"}[lean], "chance": round(ch, 1), "why": why[:4],
                    "sure": "low" if h in ("1D", "1W") else "some" if lean != "flat" else "low", "range": band(bars, h, market)}
        rows.append(row)
    near, year = swing_of(bars)
    return {"d": bars[-1]["d"], "price": price, "horizons": rows, "signals": {k: round(v, 2) for k, v in sig.items()}, "health": checks,
            "past": past_returns(bars, bench), "swing": {"now_pct": round(near * math.sqrt(252) * 100, 1), "year_pct": round(year * math.sqrt(252) * 100, 1)},
            "worst_fall": worst_fall(bars[-1260:])}


def worst_fall(bars: trend.Bars) -> dict[str, Any]:
    top, worst, at, top_d, from_d = 0.0, 0.0, None, None, None
    for b in bars:
        x = b["tr"] or b["c"]
        if x > top:
            top, top_d = x, b["d"]
        if top and x / top - 1 < worst:
            worst, at, from_d = x / top - 1, b["d"], top_d
    return {"pct": round(worst * 100, 1), "from": from_d, "to": at}


def rank(values: dict[str, float | None], key: str) -> dict[str, int]:
    """Place among peers, 0 to 100, higher is better for this figure."""
    xs = {k: v for k, v in values.items() if v is not None}
    up = key in HIGHER_BETTER
    out = {}
    for k, v in xs.items():
        worse = sum(1 for o in xs.values() if (o < v if up else o > v))
        same = sum(1 for o in xs.values() if o == v)
        out[k] = round(100 * (worse + (same - 1) / 2) / max(1, len(xs) - 1)) if len(xs) > 1 else 50
    return out
