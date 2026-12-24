"""How did this setup do on this stock before, and what are the odds this time?

history()     every past session where the setup fired on this stock, traded with the same rules:
              buy-stop at the trigger within entry_window_days (a gap above it fills at the open),
              then the stop, the target or the time stop (holding_days sessions, out at the close).
              Gaps are honest: an open below the stop fills at that open (worse than -1R), an
              open above the target fills at that open. On the day the buy fills, a low at or
              under the stop counts as stopped (the order of the day's moves is unknown, so the
              loss is assumed). One trade at a time: after an exit it looks for the next signal.
montecarlo()  10,000 replays of the next holding_days sessions, each session drawn at random from
              the stock's own last `lookback` sessions (open, high, low, close as ratios to the
              previous close), checked the same way. Run twice: as drawn (keeps the drift of the
              last year), and with the drift taken out (volatility only), so a rising year cannot
              pass for an edge. The seed (19) makes every run repeatable.
"""

import math
import random
import statistics

from .setups import detect, make_plan

COIN_FLIP = 0.05
STRONG = 0.15


def run_trade(S, i, plan, days, window):
    """Replay one signal from bar i. None if the trigger never traded within the window."""
    trig, stop, tgt = plan["trigger"], plan["stop"], plan["target"]
    j = fill = None
    for k in range(i + 1, min(S.n, i + 1 + window)):
        if S.o[k] >= trig:
            j, fill = k, S.o[k]
            break
        if S.h[k] >= trig:
            j, fill = k, trig
            break
    if j is None:
        return None
    risk = fill - stop
    if risk <= 0:
        return None
    last = j + days - 1
    exit_px = outcome = None
    k = j
    while k < S.n and k <= last:
        if k == j:
            if S.l[k] <= stop:
                exit_px, outcome = stop, "stop"
            elif S.h[k] >= tgt:
                exit_px, outcome = (S.o[k] if S.o[k] >= tgt else tgt), "target"
        else:
            if S.o[k] <= stop:
                exit_px, outcome = S.o[k], "stop"
            elif S.o[k] >= tgt:
                exit_px, outcome = S.o[k], "target"
            elif S.l[k] <= stop:
                exit_px, outcome = stop, "stop"
            elif S.h[k] >= tgt:
                exit_px, outcome = tgt, "target"
        if outcome:
            break
        k += 1
    if outcome is None:
        if last < S.n:
            k, exit_px, outcome = last, S.c[last], "time"
        else:
            k, exit_px, outcome = S.n - 1, S.c[S.n - 1], "open"
    return {"signal": S.d[i], "entry_date": S.d[j], "fill": round(fill, 2), "stop": stop, "target": tgt,
            "exit_date": S.d[k], "exit": round(exit_px, 2), "outcome": outcome,
            "R": round((exit_px - fill) / risk, 2), "days": k - j + 1, "exit_index": k}


def history(S, key, cfg, young=False, start=None):
    days = int(cfg.get("holding_days") or 15)
    window = int(cfg.get("entry_window_days") or 2)
    k = start if start is not None else (12 if key == "ipo_base" else 60)
    fired = triggered = 0
    trades, open_trade = [], None
    while k < S.n - 1:
        if key in detect(S, k, young=young and k < 250):
            fired += 1
            p = make_plan(S, k, key, cfg)
            t = run_trade(S, k, p, days, window) if p else None
            if t:
                triggered += 1
                if t["outcome"] == "open":
                    open_trade = t
                    break
                trades.append(t)
                k = t["exit_index"] + 1
                continue
        k += 1
    done = [t for t in trades]
    Rs = [t["R"] for t in done]
    return {
        "setup": key, "sessions": S.n, "fired": fired, "triggered": triggered, "trades": done,
        "target": sum(1 for t in done if t["outcome"] == "target"),
        "stop": sum(1 for t in done if t["outcome"] == "stop"),
        "time": sum(1 for t in done if t["outcome"] == "time"),
        "wins": sum(1 for r in Rs if r > 0),
        "avg_R": round(statistics.mean(Rs), 2) if Rs else None,
        "avg_days": round(statistics.mean(t["days"] for t in done), 1) if done else None,
        "worst_R": min(Rs) if Rs else None, "open": open_trade,
        "from": S.d[0] if S.n else None, "to": S.d[-1] if S.n else None,
    }


def history_line(h):
    if not h or not h["trades"]:
        n = h["fired"] if h else 0
        return "History: fired %d time(s) in %s sessions, no finished trade to learn from." % (
            n, h["sessions"] if h else "?")
    t = h["trades"]
    line = ("History (%s to %s): fired %d, bought %d; %d target, %d stop, %d time stop%s. "
            "Won %d of %d, average %+.2fR, %.1f sessions held." % (
                h["from"], h["to"], h["fired"], h["triggered"],
                h["target"], h["stop"], h["time"], ", 1 still open" if h.get("open") else "",
                h["wins"], len(t), h["avg_R"], h["avg_days"]))
    if len(t) < 10:
        line += " Only %d finished trade%s: an anecdote, not a statistic." % (len(t), "" if len(t) == 1 else "s")
    return line


def _pool(S, lookback):
    lo = max(1, S.n - lookback)
    return [(S.o[k] / S.c[k - 1], S.h[k] / S.c[k - 1], S.l[k] / S.c[k - 1], S.c[k] / S.c[k - 1])
            for k in range(lo, S.n) if S.c[k - 1] > 0]


BAND_Q = (0.05, 0.25, 0.5, 0.75, 0.95)


def _q(xs, x):
    return xs[min(len(xs) - 1, int(x * len(xs)))]


def _replay(pool, entry, stop, target, days, replays, seed, marks=()):
    """`marks`: days at which to record where every path is (it keeps going after an exit), for the
    day-by-day price bands."""
    rng = random.Random(seed)
    choice = rng.choice
    risk = entry - stop
    outs, Rs, ends, held = {"target": 0, "stop": 0, "time": 0}, [], [], []
    at = {m: [] for m in marks if 1 <= m <= days}
    gaps = 0
    for _ in range(replays):
        p = entry
        res = None
        for day in range(1, days + 1):
            ro, rh, rl, rc = choice(pool)
            o, h, l, c = p * ro, p * rh, p * rl, p * rc
            if res is None:
                if o <= stop:
                    res = ("stop", o, day)
                    gaps += 1
                elif o >= target:
                    res = ("target", o, day)
                elif l <= stop:
                    res = ("stop", stop, day)
                elif h >= target:
                    res = ("target", target, day)
            p = c
            if day in at:
                at[day].append(p)
        if res is None:
            res = ("time", p, days)
        outs[res[0]] += 1
        Rs.append((res[1] - entry) / risk)
        held.append(res[2])
        ends.append(p)
    ends.sort()
    bands = []
    for m in sorted(at):
        col = sorted(at[m])
        bands.append([m] + [round(_q(col, x), 2) for x in BAND_Q])
    return {
        "p_target": round(outs["target"] / replays, 4), "p_stop": round(outs["stop"] / replays, 4),
        "p_time": round(outs["time"] / replays, 4), "p_green": round(sum(1 for r in Rs if r > 0) / replays, 4),
        "avg_R": round(statistics.mean(Rs), 3), "avg_days": round(statistics.mean(held), 1),
        "gap_stops": round(gaps / max(1, outs["stop"]), 3),
        "end_p5": round(_q(ends, 0.05), 2), "end_median": round(_q(ends, 0.5), 2), "end_p95": round(_q(ends, 0.95), 2),
        "bands": bands,
    }


def montecarlo(S, entry, stop, target, days, replays=10000, seed=19, lookback=250):
    pool = _pool(S, lookback)
    if len(pool) < 40:
        return None
    mu = statistics.mean(math.log(x[3]) for x in pool)
    f = math.exp(-mu)
    flat = [(a * f, b * f, c * f, d * f) for a, b, c, d in pool]
    risk = entry - stop
    r_t = round((target - entry) / risk, 2)
    marks = sorted({1, 3, 5, 10, days})
    out = _replay(pool, entry, stop, target, days, replays, seed, marks)
    out["no_drift"] = _replay(flat, entry, stop, target, days, replays, seed)
    out["no_drift"].update({"r_at_target": r_t, "days": days})
    out.update({"replays": replays, "seed": seed, "days": days, "lookback": len(pool),
                "drift_pct_day": round(100 * (math.exp(mu) - 1), 3), "entry": entry, "stop": stop,
                "target": target, "r_at_target": r_t})
    return out


def lean(mc):
    """Among replays that ended at a level: (target share minus break-even share, share, break-even).
    Break-even for a target of R is 1 / (1 + R): 50 % at 1R, 33 % at 2R."""
    pt, ps = mc["p_target"], mc["p_stop"]
    if pt + ps <= 0:
        return None
    r = mc.get("r_at_target") or 1.0
    share, even = pt / (pt + ps), 1.0 / (1.0 + r)
    return share - even, share, even


def cost_in_r(cost_frac, entry, stop):
    """Round-trip charges (a fraction of the position) in units of the trade's risk."""
    risk_frac = (entry - stop) / entry if entry else 0.0
    return cost_frac / risk_frac if risk_frac > 0 else 0.0


def verdict(mc, cost_r=0.0):
    """One line from the numbers. The headline is the average R per trade after charges: with a time
    stop, many trades end at neither level, so target-first versus stop-first alone would mislead."""
    net = mc["avg_R"] - cost_r
    if abs(net) < 0.10:
        head = "Close to break-even"
    elif abs(net) < 0.30:
        head = "Leans positive" if net > 0 else "Leans negative"
    else:
        head = "Strongly positive" if net > 0 else "Strongly negative"
    return ("%s: average %+.2fR a trade after charges (%+.2fR before; charges %.2fR). Target first %.1f%%, "
            "stop first %.1f%%, time stop after %d sessions %.1f%%." % (
                head, net, mc["avg_R"], cost_r, 100 * mc["p_target"], 100 * mc["p_stop"], mc["days"],
                100 * mc["p_time"]))


def drift_note(mc):
    nd = mc.get("no_drift")
    if not nd:
        return ""
    diff = mc["avg_R"] - nd["avg_R"]
    s = ("Without the last %d sessions' drift (%+.3f%% a day): average %+.2fR, target %.1f%%, stop %.1f%%." % (
        mc["lookback"], mc["drift_pct_day"], nd["avg_R"], 100 * nd["p_target"], 100 * nd["p_stop"]))
    if diff >= 0.10:
        s += " The recent uptrend is what makes these replays look good; trends end."
    elif diff <= -0.10:
        s += " The recent downtrend is what drags these replays down."
    else:
        s += " The drift barely matters here: volatility and the stop/target distances decide."
    return s
