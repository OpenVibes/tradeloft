"""When does an uptrend become a downtrend? Seven plain yes/no checks on daily closes, and a small state machine that
waits for two closes in a row before it changes its mind.

  up          most checks point up
  weakening   an uptrend in which 3 or more checks have turned down for 2 closes
  down        5 or more of 7 point down for 2 closes
  recovering  a downtrend in which 3 or more checks have turned up for 2 closes

The settings were chosen on 2014 to 2019 and then judged on 2020 to 2026, on the NIFTY 500 stocks of the time: a turn is
called about 24 trading days after the top, with less than one false alarm per stock and year, and about one real top in
eight is missed. Faster rules (Supertrend alone: 14 days) give twice as many false alarms, so they are shown as an early
sign and not as the trend."""

from __future__ import annotations

from typing import Any

import numpy as np

from .db import nice

Bars = list[dict[str, Any]]
STATES = {0: "none", 1: "weakening", 2: "up", -2: "down", -1: "recovering"}
WORDS = {"up": "Uptrend", "weakening": "Uptrend weakening", "down": "Downtrend", "recovering": "Recovering", "none": "No call yet"}
CHECKS = [("close50", "Close against its 50-day average"), ("slope50", "50-day average rising or falling"), ("cross", "20-day average against the 50-day"),
          ("supertrend", "Supertrend (10, 3)"), ("range20", "Last break of the 20-day range"), ("close200", "Close against its 200-day average"),
          ("relative", "50-day return against the market")]
RECORD = {"delay_days": 24, "false_per_year": 0.85, "missed_pct": 13, "tested": "NIFTY 500 stocks, 2020 to 2026", "early_delay_days": 14, "early_false_per_year": 1.55}


def arrays(bars: Bars) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return tuple(np.array([b[k] or b["c"] for b in bars], float) for k in "hlc")  # type: ignore[return-value]


def sma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        s = np.cumsum(np.r_[0.0, x])
        out[n - 1:] = (s[n:] - s[:-n]) / n
    return out


def atr(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - lo, np.maximum(abs(h - pc), abs(lo - pc)))
    out, a = np.full(len(c), np.nan), float(tr[0])
    for i in range(1, len(c)):
        a += (tr[i] - a) / n
        if i >= n - 1:
            out[i] = a
    return out


def supertrend(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int = 10, m: float = 3) -> tuple[np.ndarray, np.ndarray]:
    a, mid = atr(h, lo, c, n), (h + lo) / 2
    ub, lb, st, line = mid + m * a, mid - m * a, np.zeros(len(c)), np.full(len(c), np.nan)
    d, up, dn = 0, np.nan, np.nan
    for i in range(len(c)):
        if np.isnan(a[i]):
            continue
        if np.isnan(up):
            up, dn, d = ub[i], lb[i], 1
        else:
            up = ub[i] if ub[i] < up or c[i - 1] > up else up
            dn = lb[i] if lb[i] > dn or c[i - 1] < dn else dn
            if d == 1 and c[i] < dn:
                d = -1
            elif d == -1 and c[i] > up:
                d = 1
        st[i], line[i] = d, dn if d == 1 else up
    return st, line


def rolling(x: np.ndarray, n: int, fn: Any) -> np.ndarray:
    """max/min of the n values before each one."""
    out = np.full(len(x), np.nan)
    if len(x) > n:
        out[n:] = fn(np.lib.stride_tricks.sliding_window_view(x, n)[:-1], axis=1)
    return out


def hold(up: np.ndarray, dn: np.ndarray) -> np.ndarray:
    out, s = np.zeros(len(up)), 0
    for i in range(len(up)):
        s = 1 if up[i] else -1 if dn[i] else s
        out[i] = s
    return out


def checks(bars: Bars, market: dict[str, float] | None = None) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """(bearish, ok, parts): bearish is +1 where a check points down, -1 where it points up, 0 in between."""
    h, lo, c = arrays(bars)
    s20, s50, s200, a = sma(c, 20), sma(c, 50), sma(c, 200), atr(h, lo, c)
    slope = s50 - np.r_[np.full(10, np.nan), s50[:-10]] if len(c) > 10 else np.full(len(c), np.nan)
    st, line = supertrend(h, lo, c)
    dc = hold(c > np.nan_to_num(rolling(h, 20, np.max), nan=np.inf), c < np.nan_to_num(rolling(lo, 20, np.min), nan=-np.inf))
    rel = np.zeros(len(c))
    if market and len(c) > 50:
        mk, last = np.empty(len(c)), np.nan
        for i, b in enumerate(bars):
            last = market.get(b["d"], last)
            mk[i] = last
        with np.errstate(invalid="ignore", divide="ignore"):
            rel[50:] = np.nan_to_num((c[50:] / c[:-50]) / (mk[50:] / mk[:-50]) - 1)
    with np.errstate(invalid="ignore"):
        v = np.stack([np.where(c < s50 - a / 2, 1, np.where(c > s50 + a / 2, -1, 0)), -np.sign(np.nan_to_num(slope)), np.where(s20 < s50, 1, -1),
                      -st, -dc, np.where(c < s200, 1, -1), -np.sign(rel)], axis=1)
    ok = ~np.isnan(s200) & ~np.isnan(slope)
    v[~ok] = 0
    return v, ok, {"s20": s20, "s50": s50, "s200": s200, "atr": a, "st": st, "st_line": line, "rel": rel, "c": c}


def states(v: np.ndarray, ok: np.ndarray, weak: int = 3, down: int = 5, conf: int = 2) -> np.ndarray:
    b, g = (v > 0).sum(1), (v < 0).sum(1)
    out, s, cd, cu, cw, cs = np.zeros(len(v), int), 0, 0, 0, 0, 0
    for i in range(len(v)):
        if not ok[i]:
            continue
        cd = cd + 1 if b[i] >= down else 0
        cu = cu + 1 if g[i] >= down else 0
        cw = cw + 1 if b[i] >= weak else 0
        cs = cs + 1 if g[i] >= weak else 0
        if s == 0:
            s = 2 if g[i] >= 4 else -2
        elif s > 0:
            s = -2 if cd >= conf else 1 if s == 2 and cw >= conf else 2 if s == 1 and cu >= conf else s
        else:
            s = 2 if cu >= conf else -1 if s == -2 and cs >= conf else -2 if s == -1 and cd >= conf else s
        out[i] = s
    return out


def read(bars: Bars, market: dict[str, float] | None = None, turns: int = 12) -> dict[str, Any]:
    """The trend now, since when, each check in plain words, and the last turns."""
    if len(bars) < 210:
        return {"state": "none", "word": WORDS["none"], "since": None, "days": 0, "checks": [], "turns": [], "against": 0, "for": 0, "early": None,
                "note": f"Needs 210 trading days of history; there are {len(bars)}."}
    v, ok, p = checks(bars, market)
    s = states(v, ok)
    n, c = len(s) - 1, p["c"]
    flips = [i for i in range(1, n + 1) if s[i] != s[i - 1] and s[i - 1] != 0]
    start = flips[-1] if flips else int(np.argmax(ok))
    now = {k: float(p[k][n]) for k in ("s20", "s50", "s200", "atr", "st_line", "rel")}
    say = [f"{(c[n] / now['s50'] - 1) * 100:+.1f}% from {now['s50']:,.2f}", f"{(now['s50'] / p['s50'][n - 10] - 1) * 100:+.1f}% in 10 days",
           f"{(now['s20'] / now['s50'] - 1) * 100:+.1f}%", f"{'under' if p['st'][n] < 0 else 'above'} {now['st_line']:,.2f}",
           "broke down last" if v[n, 4] > 0 else "broke up last" if v[n, 4] < 0 else "no break yet",
           f"{(c[n] / now['s200'] - 1) * 100:+.1f}% from {now['s200']:,.2f}", f"{now['rel'] * 100:+.1f} points" if market else "not compared"]
    st, early = p["st"], None
    if st[n] < 0 < s[n] or (st[n] > 0 > s[n]):
        k = n
        while k > 0 and st[k - 1] == st[n]:
            k -= 1
        early = {"way": "down" if st[n] < 0 else "up", "since": bars[k]["d"], "text": f"Early sign: Supertrend turned {'down' if st[n] < 0 else 'up'} on {nice(bars[k]['d'])}. Wrong about half the time."}
    word = STATES[int(s[n])]
    return {"state": word, "word": WORDS[word], "since": bars[start]["d"], "days": n - start, "price_then": float(c[start]), "move": float(c[n] / c[start] - 1) * 100,
            "for": int((v[n] < 0).sum()), "against": int((v[n] > 0).sum()), "early": early, "d": bars[n]["d"],
            "checks": [{"key": k, "name": name, "way": "down" if v[n, j] > 0 else "up" if v[n, j] < 0 else "flat", "text": say[j]} for j, (k, name) in enumerate(CHECKS)],
            "turns": [{"d": bars[i]["d"], "was": STATES[int(s[i - 1])], "state": STATES[int(s[i])], "price": float(c[i])} for i in flips[-turns:]],
            "strip": [[bars[i]["d"], STATES[int(s[i])]] for i in range(max(0, n - 260), n + 1) if i == max(0, n - 260) or s[i] != s[i - 1]], "note": ""}
