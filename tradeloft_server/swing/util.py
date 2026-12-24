"""Small shared helpers: errors, files, numbers, Indian money format, NSE ticks, tables, config.

Standard library only. Python 3.8 or newer.
"""

import json
import math
import os
import re
import sys
import tempfile

VERSION = "1.0.0"
PACK = "swing-trader-india"
NOTE_NOT_ADVICE = ("Education and tooling, not investment advice. The tools read free, unofficial data and do "
                   "arithmetic; you decide and you place every order yourself.")


class SwingError(Exception):
    """A plain one-line reason a tool cannot go on."""


def utf8_stdout():
    """Print the rupee sign even when the terminal's locale is not UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


# ---------------------------------------------------------------- files

def home_dir(arg=None):
    """The data folder: --home, else $SWING_HOME, else ./.swing in the current folder."""
    return os.path.abspath(arg or os.environ.get("SWING_HOME") or ".swing")


def read_json(path, default=None, required=False, what=None):
    if not os.path.exists(path):
        if required:
            raise SwingError("%s not found: %s" % (what or "file", path))
        return default
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except ValueError as e:
        raise SwingError("%s is not valid JSON (%s)" % (path, e))


def write_json(path, doc):
    """Write atomically: a crash never leaves half a file."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


# ---------------------------------------------------------------- numbers

_NUM_JUNK = re.compile(r"(₹|rs\.?|inr|,|\s|%|\+)", re.I)


def num(x, what="a number"):
    """'₹1,23,456.50', '(1,234)', '-12.5%', 12 -> float. Raises SwingError on anything else."""
    if isinstance(x, bool):
        raise SwingError("%s: expected %s, got %r" % (what, "a number", x))
    if isinstance(x, (int, float)):
        if math.isnan(x) or math.isinf(x):
            raise SwingError("%s: not a finite number" % what)
        return float(x)
    s = str(x if x is not None else "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = _NUM_JUNK.sub("", s.strip("()"))
    if s in ("", "-", "--"):
        raise SwingError("%s: empty" % what)
    try:
        v = float(s)
    except ValueError:
        raise SwingError("%s: %r is not a number" % (what, x))
    return -v if neg else v


def num_or_none(x):
    try:
        return num(x)
    except SwingError:
        return None


def group_in(whole):
    """'12345678' -> '1,23,45,678' (Indian grouping)."""
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def fnum(x, dec=2):
    """12345.5 -> '12,345.50' with Indian grouping, no currency sign."""
    if x is None:
        return "-"
    s = "%.*f" % (dec, abs(x))
    whole, _, frac = s.partition(".")
    out = group_in(whole) + (("." + frac) if dec else "")
    return ("-" + out) if x < 0 and float(s) != 0 else out


def inr(x, dec=2, sign=False):
    """1234567.8 -> '₹12,34,567.80'. sign=True adds '+' to gains."""
    if x is None:
        return "-"
    body = "₹" + fnum(abs(x), dec)
    if x < 0 and round(abs(x), dec) != 0:
        return "-" + body
    if sign and round(x, dec) != 0:
        return "+" + body
    return body


def inr0(x, sign=False):
    return inr(x, 0, sign)


def crore(x, dec=2):
    """Rupees -> '₹12.34 Cr'."""
    if x is None:
        return "-"
    return "₹%s Cr" % fnum(x / 1e7, dec)


def pct(x, dec=1, sign=True):
    """0.1234 -> '+12.3%'."""
    if x is None:
        return "-"
    return ("%+.*f%%" if sign else "%.*f%%") % (dec, 100.0 * x)


def round2(x):
    return None if x is None else round(x + 0.0, 2)


# ---------------------------------------------------------------- NSE tick sizes

def tick_size(ref):
    """NSE cash-segment tick size by price, the bands in force since 15 Apr 2025:
    below 250: 0.01; 250 to 1,000: 0.05; above 1,000 to 5,000: 0.10; above 5,000 to 10,000: 0.50;
    above 10,000 to 20,000: 1; above 20,000: 5. NSE sets a stock's tick each month from the last
    close of the month before, so pass that stock's recent close as `ref`, not each order's price."""
    if ref < 250:
        return 0.01
    if ref <= 1000:
        return 0.05
    if ref <= 5000:
        return 0.10
    if ref <= 10000:
        return 0.50
    if ref <= 20000:
        return 1.0
    return 5.0


def to_tick(price, ref=None, mode="nearest"):
    """Round a price onto the NSE tick grid: 'down', 'up' or 'nearest'."""
    t = tick_size(ref if ref is not None else price)
    n = price / t
    if mode == "down":
        k = math.floor(n + 1e-9)
    elif mode == "up":
        k = math.ceil(n - 1e-9)
    else:
        k = math.floor(n + 0.5)
    return round(k * t, 2)


# ---------------------------------------------------------------- text tables

def table(rows, headers, align=None, gap="  "):
    """rows of cells -> a plain fixed-width table. align: string of 'l'/'r' per column."""
    cols = len(headers)
    align = align or ("l" * cols)
    cells = [[str(h) for h in headers]] + [["" if c is None else str(c) for c in r] for r in rows]
    width = [max(len(r[i]) for r in cells) for i in range(cols)]
    out = []
    for n, r in enumerate(cells):
        line = gap.join(r[i].rjust(width[i]) if align[i] == "r" else r[i].ljust(width[i]) for i in range(cols))
        out.append(line.rstrip())
        if n == 0:
            out.append(gap.join("-" * width[i] for i in range(cols)))
    return "\n".join(out)


def wrap(text, width=96, indent="  "):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width - len(indent):
            lines.append(indent + cur)
            cur = w
        else:
            cur = (cur + " " + w) if cur else w
    if cur:
        lines.append(indent + cur)
    return "\n".join(lines)


# ---------------------------------------------------------------- config

CONFIG_DEFAULTS = {
    "capital": None,
    "cash": None,
    "risk_per_trade_pct": 1.0,
    "max_loss_per_trade_inr": None,
    "max_position_pct": 20,
    "max_open_positions": 8,
    "max_sector_pct": 35,
    "max_portfolio_heat_pct": 6,
    "cash_buffer_pct": 5,
    "min_reward_risk": 2.0,
    "target_r": 2.0,
    "holding_days": 15,
    "entry_window_days": 2,
    "max_loss_from_cost_pct": 10,
    "min_avg_value_cr": 5,
    "min_price": 20,
    "event_days": 5,
    "allow_sme": False,
    "allow_t2t": False,
    "regime_sizing": True,
    "benchmark": "^NSEI",
    "broker": "zerodha",
    "exchange": "NSE",
    "blocked": [],
}
