"""The NSE clock: India Standard Time, sessions, trading holidays.

IST is UTC+5:30 all year (India has no daylight saving), so everything here is plain
arithmetic and never uses the computer's own time zone.

Equity cash segment, regular days (IST):
  09:00-09:15  pre-open (order entry 09:00-09:08)
  09:15-15:30  normal market. Since 3 Aug 2026, F&O-eligible stocks stop continuous
               trading at 15:15 and their official close comes from the closing auction
               session (15:15-15:35); other stocks keep the old close (last 30 minutes' VWAP).
A day's daily bar is treated as final after 16:00 IST.
"""

import datetime as _dt

from .util import SwingError

IST = _dt.timedelta(hours=5, minutes=30)
PRE_OPEN = _dt.time(9, 0)
OPEN = _dt.time(9, 15)
CLOSE = _dt.time(15, 30)
FINAL = _dt.time(16, 0)

# NSE capital-market trading holidays, from nseindia.com/api/holiday-master?type=trading (read 2026-11-01).
# Holidays that fall on a weekend (15 Feb, 21 Mar, 15 Aug, 8 Nov) change nothing and are left out.
HOLIDAYS = {
    "2026-01-15": "Municipal Corporation Election - Maharashtra",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali-Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
}
# One-off sessions on a non-trading day: (name, open, close), IST. Muhurat 2026 per NSE's circular
# (normal market 14:20-15:30, Sunday 8 Nov 2026).
SPECIAL_SESSIONS = {
    "2026-11-08": ("Muhurat trading (Diwali)", _dt.time(14, 20), _dt.time(15, 30)),
}
KNOWN_YEARS = {2026}


def add_holidays(mapping, years):
    """Extend the calendar, e.g. with a newer NSE list cached by market.refresh_holidays()."""
    for d, name in (mapping or {}).items():
        HOLIDAYS.setdefault(d, name)
    KNOWN_YEARS.update(int(y) for y in years)


# ---------------------------------------------------------------- time

def now_utc():
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0, tzinfo=None)


def to_ist(utc):
    return utc.replace(tzinfo=None) + IST


def ist_to_utc(local):
    return local.replace(tzinfo=None) - IST


def parse_now(text):
    """--now text -> naive UTC. Without an offset it is India time: '2026-10-30 16:05'.
    '...Z' or '+00:00' is UTC. A bare date means 16:05 IST that day (after the close)."""
    if not text:
        return now_utc()
    t = text.strip().replace("Z", "+00:00")
    if len(t) == 10:
        t += " 16:05"
    try:
        dt = _dt.datetime.fromisoformat(t)
    except ValueError:
        raise SwingError('--now wants an India time like "2026-10-30 16:05" (or ...Z for UTC)')
    if dt.tzinfo is None:
        return ist_to_utc(dt)
    return (dt - dt.utcoffset()).replace(tzinfo=None)


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def parse_date(text):
    """'2026-10-30', '30-Oct-2026', '30-OCT-2026', '30 Oct 2026', '30/10/2026' -> date."""
    if isinstance(text, _dt.date):
        return text
    s = str(text or "").strip()
    if not s or s == "-":
        raise SwingError("empty date")
    s = s.split(" ")[0] if len(s) > 11 and s[4] == "-" else s
    try:
        return _dt.date.fromisoformat(s[:10])
    except ValueError:
        pass
    parts = s.replace("/", "-").replace(" ", "-").split("-")
    if len(parts) >= 3:
        d, m, y = parts[0], parts[1], parts[2][:4]
        try:
            month = int(m) if m.isdigit() else _MONTHS[m[:3].lower()]
            return _dt.date(int(y), month, int(d))
        except (KeyError, ValueError):
            pass
    raise SwingError("not a date: %r" % text)


def try_date(text):
    try:
        return parse_date(text)
    except SwingError:
        return None


# ---------------------------------------------------------------- the calendar

def year_known(year):
    return year in KNOWN_YEARS


def holiday_name(d):
    return HOLIDAYS.get(d.isoformat())


def is_trading_day(d):
    """Weekdays that are not NSE holidays, plus special sessions (Muhurat). A year NSE has not
    published yet is assumed to trade every weekday: see unknown_year_note()."""
    if d.isoformat() in SPECIAL_SESSIONS:
        return True
    if d.weekday() >= 5:
        return False
    return d.isoformat() not in HOLIDAYS


def why_closed(d):
    if d.weekday() >= 5 and d.isoformat() not in SPECIAL_SESSIONS:
        return "weekend"
    name = holiday_name(d)
    return ("NSE holiday: " + name) if name else ""


def session(d):
    """(open, close) IST for that day, or None when the market is shut all day."""
    sp = SPECIAL_SESSIONS.get(d.isoformat())
    if sp:
        return sp[1], sp[2]
    if not is_trading_day(d):
        return None
    return OPEN, CLOSE


def unknown_year_note(*dates):
    years = sorted({d.year for d in dates if d and not year_known(d.year)})
    if not years:
        return ""
    return ("NSE's holiday list for %s is not in this tool yet, so every weekday counts as a session "
            "(refresh with any tool's --refresh-holidays once NSE publishes it)." % ", ".join(map(str, years)))


def prev_trading_day(d):
    x = d - _dt.timedelta(days=1)
    while not is_trading_day(x):
        x -= _dt.timedelta(days=1)
    return x


def next_trading_day(d):
    x = d + _dt.timedelta(days=1)
    while not is_trading_day(x):
        x += _dt.timedelta(days=1)
    return x


def add_trading_days(d, n):
    """The n-th session after d (n >= 1). add_trading_days(Fri, 1) is Monday."""
    x = d
    for _ in range(n):
        x = next_trading_day(x)
    return x


def trading_days_between(a, b):
    """Sessions s with a < s <= b."""
    if b <= a:
        return 0
    n, x = 0, a
    while x < b:
        x = next_trading_day(x)
        if x <= b:
            n += 1
    return n


def last_final_session(now):
    """The latest session whose daily bar is final (after 16:00 IST that day)."""
    ist = to_ist(now)
    d = ist.date()
    s = session(d)
    if s and ist.time() >= max(FINAL, s[1]):
        return d
    return prev_trading_day(d)


def final_boundary_utc(now):
    """When the latest final bar became final: 16:00 IST on last_final_session(now)."""
    d = last_final_session(now)
    return ist_to_utc(_dt.datetime.combine(d, FINAL))


def market_status(now):
    """{'state': pre-open | open | closed, 'label': one line, 'next_open': IST datetime}."""
    ist = to_ist(now)
    d, t = ist.date(), ist.time()
    s = session(d)
    sp = SPECIAL_SESSIONS.get(d.isoformat())
    if s:
        o, c = s
        pre = PRE_OPEN if not sp else _dt.time(o.hour, max(0, o.minute - 15))
        if pre <= t < o:
            return {"state": "pre-open", "label": "NSE pre-open (%s IST); the market opens at %s." % (
                hhmm(t), hhmm(o)), "next_open": _dt.datetime.combine(d, o)}
        if o <= t < c:
            what = sp[0] if sp else "regular session"
            return {"state": "open", "label": "NSE open (%s IST, %s, closes %s)." % (hhmm(t), what, hhmm(c)),
                    "next_open": None}
    nd = d if (s and t < s[0]) else next_trading_day(d)
    no = session(nd)[0]
    reason = why_closed(d) if not s else ("before the open" if t < s[0] else "after the close")
    label = "NSE closed (%s, %s IST). Next session: %s %s IST." % (reason, hhmm(t), fmt_date(nd), hhmm(no))
    note = unknown_year_note(nd)
    if note:
        label += " " + note
    return {"state": "closed", "label": label, "next_open": _dt.datetime.combine(nd, no)}


# ---------------------------------------------------------------- formatting

def hhmm(t):
    return "%02d:%02d" % (t.hour, t.minute)


def fmt_date(d):
    return d.strftime("%a %d %b %Y")


def fmt_short(d):
    """'2026-11-13' or a date -> 'Fri 13 Nov'."""
    return parse_date(d).strftime("%a %d %b")


def fmt_dt(now):
    ist = to_ist(now)
    return "%s, %s IST" % (fmt_date(ist.date()), hhmm(ist.time()))


def fy_label(d):
    """Indian financial year: 1 Apr to 31 Mar. 2026-11-01 -> 'FY2026-27'."""
    start = d.year if d.month >= 4 else d.year - 1
    return "FY%d-%02d" % (start, (start + 1) % 100)
