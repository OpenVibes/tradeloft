"""Indicators on daily bars, pure Python. Each series is a list aligned with the bars; None while
it warms up. Definitions:

  EMA n      seeded with the simple average of the first n closes, then k = 2 / (n + 1)
  SMA n      simple average of the last n closes
  RSI 14     Wilder's: average gain / average loss, smoothed (n-1)/n
  ATR 14     Wilder's average of the true range (high-low, or the gap from the previous close)
  *_prior    the window BEFORE bar i, so a breakout compares today with the days before it
"""

import collections
import math


def sma(xs, n):
    out = [None] * len(xs)
    s = 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(xs, n):
    out = [None] * len(xs)
    if len(xs) < n:
        return out
    k = 2.0 / (n + 1)
    e = sum(xs[:n]) / n
    out[n - 1] = e
    for i in range(n, len(xs)):
        e = xs[i] * k + e * (1 - k)
        out[i] = e
    return out


def _rsi(ag, al):
    return 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)


def rsi(closes, n=14):
    out = [None] * len(closes)
    if len(closes) < n + 1:
        return out
    g = l = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        g += max(d, 0.0)
        l += max(-d, 0.0)
    ag, al = g / n, l / n
    out[n] = _rsi(ag, al)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0.0)) / n
        al = (al * (n - 1) + max(-d, 0.0)) / n
        out[i] = _rsi(ag, al)
    return out


def true_range(h, l, c):
    tr = [h[0] - l[0]] if c else []
    for i in range(1, len(c)):
        tr.append(max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])))
    return tr


def atr(h, l, c, n=14):
    out = [None] * len(c)
    if len(c) < n + 1:
        return out
    tr = true_range(h, l, c)
    a = sum(tr[1:n + 1]) / n
    out[n] = a
    for i in range(n + 1, len(c)):
        a = (a * (n - 1) + tr[i]) / n
        out[i] = a
    return out


def _window_extreme(xs, n, bigger):
    """out[i] = max (or min) of xs[i-n:i], the n values before i; None when i < n."""
    out = [None] * len(xs)
    dq = collections.deque()
    for i in range(len(xs)):
        if i >= n:
            out[i] = xs[dq[0]]
        # push i, then drop indexes that fell out of the next window (i+1-n .. i)
        while dq and ((xs[dq[-1]] <= xs[i]) if bigger else (xs[dq[-1]] >= xs[i])):
            dq.pop()
        dq.append(i)
        while dq[0] <= i - n:
            dq.popleft()
    return out


def max_prior(xs, n):
    return _window_extreme(xs, n, True)


def min_prior(xs, n):
    return _window_extreme(xs, n, False)


def mean_prior(xs, n):
    out = [None] * len(xs)
    s = 0.0
    for i in range(len(xs)):
        if i >= n:
            out[i] = s / n
            s -= xs[i - n]
        s += xs[i]
    return out


class Series(object):
    """A stock's bars with every indicator computed once."""

    def __init__(self, bars, symbol=""):
        self.symbol = symbol
        self.bars = bars
        self.d = [b["d"] for b in bars]
        self.o = [b["o"] for b in bars]
        self.h = [b["h"] for b in bars]
        self.l = [b["l"] for b in bars]
        self.c = [b["c"] for b in bars]
        self.v = [b.get("v") or 0.0 for b in bars]
        self.n = len(bars)
        self.ema20 = ema(self.c, 20)
        self.ema50 = ema(self.c, 50)
        self.sma200 = sma(self.c, 200)
        self.rsi = rsi(self.c, 14)
        self.atr = atr(self.h, self.l, self.c, 14)
        self.tr = true_range(self.h, self.l, self.c)
        self.vavg20 = mean_prior(self.v, 20)
        self.hh20 = max_prior(self.h, 20)
        self.hh250 = max_prior(self.h, 250)
        self.idx = {d: i for i, d in enumerate(self.d)}

    def atr_at(self, i):
        """ATR 14, or the average true range of what there is for a young stock (3+ bars)."""
        if self.atr[i] is not None:
            return self.atr[i]
        trs = self.tr[1:i + 1]
        return sum(trs) / len(trs) if len(trs) >= 3 else None

    def ret(self, i, k):
        if i - k < 0 or k <= 0:
            return None
        return self.c[i] / self.c[i - k] - 1.0

    def value_cr(self, i, k=20):
        """Average traded value over the last k sessions, in rupees crore."""
        lo = max(0, i - k + 1)
        vals = [self.c[j] * self.v[j] for j in range(lo, i + 1)]
        return (sum(vals) / len(vals)) / 1e7 if vals else 0.0

    def high_low(self, i, k=250):
        lo = max(0, i - k + 1)
        return max(self.h[lo:i + 1]), min(self.l[lo:i + 1])

    def swing_low(self, i, k=3, lookback=40):
        """The most recent pivot low (lowest of k bars each side) at or before i-k: (index, price)."""
        for j in range(i - k, max(k - 1, i - lookback), -1):
            lo = self.l[j]
            if all(lo <= self.l[x] for x in range(j - k, j + k + 1) if x != j):
                return j, lo
        return None

    def at_or_before(self, date_iso):
        """Index of the last bar on or before a date (for aligning a stock with the index)."""
        if date_iso in self.idx:
            return self.idx[date_iso]
        lo, hi = 0, self.n - 1
        if self.n == 0 or self.d[0] > date_iso:
            return None
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.d[mid] <= date_iso:
                lo = mid
            else:
                hi = mid - 1
        return lo


def rel_strength(S, B, i, k):
    """Stock return minus benchmark return over k sessions ending at bar i, in percentage points."""
    r = S.ret(i, k)
    if r is None or B is None:
        return None
    j = B.at_or_before(S.d[i])
    j0 = B.at_or_before(S.d[i - k])
    if j is None or j0 is None or B.c[j0] == 0:
        return None
    return 100.0 * (r - (B.c[j] / B.c[j0] - 1.0))


def log_returns(closes):
    return [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes)) if closes[i - 1] > 0]
