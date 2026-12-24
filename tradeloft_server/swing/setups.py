"""Swing setups on daily bars, and the trade plan for each.

A detector looks only at bars 0..i (never ahead), so the same code finds today's setups and
replays every past one in backtest.history().

  ipo_base   a young listing (first year) closes at a new high since listing, at least 10
             sessions after listing and 5 after the old high, on 1.5x its average volume
  high52     close above every high of the 250 sessions before, on 1.3x the 20-day volume,
             above the 50-day EMA
  breakout   close above every high of the 20 sessions before, on 1.5x the 20-day volume,
             closing in the upper half of the day's range, above the 50-day EMA
  flag       up 12 %+ from the low of the 25 sessions before the last 5 ("the pole"), then a
             5-session range within 2 ATR, within 5 % of the 20-day high, above the 20 EMA,
             on drying volume
  pullback   uptrend (close > 50 EMA > 200 SMA, 50 EMA rising), dipped to within 1 % of the
             20 EMA today or yesterday after being above it a week ago, closed up and back
             above it, RSI 40 to 65
  bounce     above the 200 SMA, RSI 14 under 35 in the 3 sessions before, closed above
             yesterday's high

The plan, for every setup: buy only if the price trades above the signal day's high (a buy-stop
"trigger" one tick and 0.1 % above it) within entry_window_days sessions; stop under the setup's
low (never more than 2.5 ATR and never less than 1 ATR below the trigger); target at target_r
times the risk; out at the close after holding_days sessions if neither is hit.

  setup      stop under
  breakout   the breakout day's low, less a quarter ATR (a breakout that gives back its whole
  high52     day has failed; the 5-session low after a run is too far away to be useful)
  flag       the flag's low (5 sessions)
  pullback   the 3-session low, less a quarter ATR
  bounce     the 5-session low, less a quarter ATR
  ipo_base   the base's low (10 sessions)
"""

from . import clock
from .util import tick_size, to_tick

SETUPS = [
    ("ipo_base", "IPO base breakout (new high since listing)", 20),
    ("high52", "52-week high breakout", 20),
    ("breakout", "20-day breakout on volume", 18),
    ("flag", "tight flag after a run", 17),
    ("pullback", "pullback to the 20 EMA in an uptrend", 16),
    ("bounce", "oversold bounce above the 200-day average", 10),
]
LABEL = {k: lbl for k, lbl, _ in SETUPS}
SHORT = {"ipo_base": "IPO base", "high52": "52-week high", "breakout": "20-day breakout", "flag": "flag",
         "pullback": "pullback to 20 EMA", "bounce": "oversold bounce"}
POINTS = {k: p for k, _, p in SETUPS}
ORDER = [k for k, _, _ in SETUPS]
IPO_DAYS = 250


def uptrend(S, i):
    e50, s200 = S.ema50[i], S.sma200[i]
    if e50 is None or s200 is None or i < 10 or S.ema50[i - 10] is None:
        return False
    return S.c[i] > e50 > s200 and e50 > S.ema50[i - 10]


def downtrend(S, i):
    e50, s200 = S.ema50[i], S.sma200[i]
    if e50 is None or i < 10 or S.ema50[i - 10] is None:
        return False
    below = S.c[i] < e50 and (s200 is None or e50 < s200)
    return below and e50 < S.ema50[i - 10]


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def detect(S, i, young=False):
    """Setup keys that fire on bar i, best first."""
    if i < 2:
        return []
    c, h, l, v = S.c, S.h, S.l, S.v
    hits = set()
    atr = S.atr_at(i)
    rng = h[i] - l[i]
    upper_half = rng <= 0 or (c[i] - l[i]) / rng >= 0.5
    vavg = S.vavg20[i]

    if young and 10 <= i < IPO_DAYS:
        prior = h[:i]
        top = max(prior)
        j = prior.index(top)
        base_vol = _mean(v[2:i])
        if c[i] > top and i - j >= 5 and base_vol and v[i] >= 1.5 * base_vol and upper_half:
            hits.add("ipo_base")

    if S.hh250[i] is not None and c[i] > S.hh250[i] and vavg and v[i] >= 1.3 * vavg and upper_half \
            and (S.ema50[i] is None or c[i] > S.ema50[i]):
        hits.add("high52")

    if S.hh20[i] is not None and c[i] > S.hh20[i] and vavg and v[i] >= 1.5 * vavg and upper_half \
            and S.ema50[i] is not None and c[i] > S.ema50[i]:
        hits.add("breakout")

    if i >= 30 and S.ema20[i] is not None and atr:
        base = min(c[i - 30:i - 5])
        pole = c[i - 5] / base - 1.0 if base > 0 else 0.0
        tight = (max(h[i - 4:i + 1]) - min(l[i - 4:i + 1])) <= 2.0 * atr
        hi20 = max(h[i - 19:i + 1])
        dry = _mean(v[i - 4:i + 1]) is not None and _mean(v[i - 25:i - 5]) and \
            _mean(v[i - 4:i + 1]) < 0.8 * _mean(v[i - 25:i - 5])
        if pole >= 0.12 and tight and c[i] >= 0.95 * hi20 and c[i] > S.ema20[i] and dry:
            hits.add("flag")

    if uptrend(S, i) and S.ema20[i] is not None and S.rsi[i] is not None and i >= 6 \
            and S.ema20[i - 6] is not None:
        touched = min(l[i], l[i - 1]) <= S.ema20[i] * 1.01
        was_above = c[i - 6] > S.ema20[i - 6]
        if touched and was_above and c[i] > S.ema20[i] and c[i] > c[i - 1] and 40 <= S.rsi[i] <= 65:
            hits.add("pullback")

    if S.sma200[i] is not None and c[i] > S.sma200[i] and i >= 4:
        recent = [x for x in S.rsi[i - 3:i] if x is not None]
        if recent and min(recent) < 35 and c[i] > h[i - 1]:
            hits.add("bounce")

    return [k for k in ORDER if k in hits]


def stop_rule_text(key):
    return {
        "ipo_base": "under the 10-session low (the base)",
        "high52": "a quarter ATR under the breakout day's low",
        "breakout": "a quarter ATR under the breakout day's low",
        "flag": "under the flag's low (5 sessions)",
        "pullback": "a quarter ATR under the 3-session low",
        "bounce": "a quarter ATR under the 5-session low",
    }.get(key, "")


def make_plan(S, i, key, cfg, entry=None):
    """The trade plan for setup `key` signalled on bar i. entry=None: the buy-stop trigger above
    the signal high; a number: buy at that price instead (e.g. 'buy now' at the last close)."""
    atr = S.atr_at(i)
    if not atr:
        return None
    ref = S.c[i]
    t = tick_size(ref)
    trigger = to_tick(S.h[i] + max(t, 0.001 * S.h[i]), ref, "up") if entry is None else to_tick(entry, ref)
    back = {"ipo_base": 9, "flag": 4, "bounce": 4, "pullback": 2, "high52": 0, "breakout": 0}.get(key, 4)
    raw = min(S.l[max(0, i - back):i + 1])
    if key in ("pullback", "bounce", "breakout", "high52"):
        raw -= 0.25 * atr
    capped = ""
    stop = raw
    if stop < trigger - 2.5 * atr:
        stop, capped = trigger - 2.5 * atr, " (capped at 2.5 ATR)"
    if stop > trigger - 1.0 * atr:
        stop, capped = trigger - 1.0 * atr, " (widened to 1 ATR: the setup low was too close)"
    stop = to_tick(stop, ref, "down")
    risk = round(trigger - stop, 2)
    if risk <= 0:
        return None
    r = float(cfg.get("target_r") or 2.0)
    target = to_tick(trigger + r * risk, ref, "up")
    sig = clock.parse_date(S.d[i])
    win = int(cfg.get("entry_window_days") or 2)
    return {
        "symbol": S.symbol, "setup": key, "label": LABEL.get(key, key), "signal_date": S.d[i],
        "entry_type": "trigger" if entry is None else "price", "trigger": trigger, "stop": stop,
        "target": target, "risk": risk, "risk_pct": risk / trigger, "r": round((target - trigger) / risk, 2),
        "atr": round(atr, 2), "stop_rule": stop_rule_text(key) + capped,
        "valid_until": clock.add_trading_days(sig, win).isoformat() if entry is None else None,
        "holding_days": int(cfg.get("holding_days") or 15), "tick": t,
    }


def manual_plan(S, i, cfg, entry, stop=None, target=None, stop_rule=None, target_r=None):
    """A plan from your own numbers (or ATR defaults): stop 2 ATR under, target_r x risk above."""
    atr = S.atr_at(i) or 0.0
    ref = S.c[i]
    entry = to_tick(entry, ref)
    if stop is None:
        stop = to_tick(entry - 2.0 * atr, ref, "down")
        stop_rule = stop_rule or "2 ATR under the entry"
    r = float(target_r or cfg.get("target_r") or 2.0)
    risk = round(entry - stop, 2)
    if risk <= 0:
        return None
    if target is None:
        target = to_tick(entry + r * risk, ref, "up")
    return {
        "symbol": S.symbol, "setup": "manual", "label": "your levels", "signal_date": S.d[i],
        "entry_type": "price", "trigger": entry, "stop": stop, "target": target, "risk": risk,
        "risk_pct": risk / entry, "r": round((target - entry) / risk, 2), "atr": round(atr, 2),
        "stop_rule": stop_rule or "your stop", "valid_until": None,
        "holding_days": int(cfg.get("holding_days") or 15), "tick": tick_size(ref),
    }
