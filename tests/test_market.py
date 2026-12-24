import json
import time
from datetime import datetime, timedelta

import pytest

from tradeloft_server import ripple
from tradeloft_server.db import NotFound, iso, low, nice, short
from tradeloft_server.market import DATA, IST, utc
from tradeloft_server.swing import clock
from tradeloft_server.watch import session_words


def test_names_people_and_agents_type(loft):
    m = loft.m
    assert m.resolve("tejora")["id"] == m.resolve("NSE:TEJORA")["id"] == m.resolve("Tejora Defence Systems Ltd")["id"] == "NSE:TEJORA"
    assert m.resolve("brent")["id"] == "DRV:BRENT"


def test_an_unclear_name_is_asked_about_not_guessed(loft):
    with pytest.raises(NotFound) as e:
        loft.m.resolve("HAL")                    # only inside "Thalora" here
    assert "Did you mean THALORA" in str(e.value)


def test_quotes_carry_their_time_and_source(loft):
    q = loft.m.quote("NSE:TEJORA")
    assert q["price"] and q["at"].endswith("Z") and q["source"] and q["age_s"] >= 0


def test_ripple_links_are_the_ones_that_held():
    d = json.loads((DATA / "ripple.json").read_text())
    assert len(d["links"]) > 40 and all(abs(x["t"]) >= 2.9 for x in d["links"]), "only links far from chance"
    assert ripple.about()


def test_words():
    assert nice("2026-12-07") == "7 Dec 2026" and nice("2026-06") == "Jun 2026"
    assert low("Return on equity") == "return on equity" and low("P/E") == "P/E" and low("IT services") == "IT services"
    assert short("one two three four", 12) == "one two…" and short("short", 12) == "short"


def test_a_longer_history_keeps_the_exchanges_newer_days(loft, monkeypatch):
    m, id_ = loft.m, "NSE:KAVSHIP"
    rows = m.db.q("SELECT d,o,h,l,c,v,tr FROM bars WHERE id=? ORDER BY d", (id_,))
    late = {"bars": [dict(b) for b in rows[:-2]], "meta": {}, "dividends": [], "splits": []}     # the source is two days behind
    monkeypatch.setattr(m.yahoo, "chart", lambda *a: late)
    monkeypatch.setattr(m, "patch", lambda ids: 0)
    m.fetch_bars(m.get(id_), "10y")
    after = m.db.q("SELECT d,o,h,l,c,v,tr FROM bars WHERE id=? ORDER BY d", (id_,))
    assert [(b["d"], b["c"]) for b in after] == [(b["d"], b["c"]) for b in rows] and abs(after[-1]["tr"] / rows[-1]["tr"] - 1) < 0.02
    late["bars"] = [b | {k: b[k] / 2 for k in ("o", "h", "l", "c", "tr")} for b in map(dict, rows[:-2])]     # a 2-for-1 split: the old days no longer fit
    m.fetch_bars(m.get(id_), "10y")
    assert m.db.val("SELECT MAX(d) FROM bars WHERE id=?", (id_,)) == rows[-3]["d"]
    with m.db.tx() as c:
        c.execute("DELETE FROM bars WHERE id=?", (id_,))
        c.executemany("INSERT INTO bars(id,d,o,h,l,c,v,tr) VALUES(?,?,?,?,?,?,?,?)", [(id_, *(b[k] for k in ("d", "o", "h", "l", "c", "v", "tr"))) for b in rows])
    m.db.x("UPDATE bar_state SET last=? WHERE id=?", (rows[-1]["d"], id_))
    m._cache.clear()


def test_the_previous_close_is_on_the_prices_own_scale(loft):
    m, id_ = loft.m, "NSE:KAVSHIP"
    last = m.db.q("SELECT d,c FROM bars WHERE id=? ORDER BY d DESC LIMIT 3", (id_,))
    at = datetime.fromisoformat(last[0]["d"] + "T10:00:00+00:00").timestamp() + 86400
    c = last[0]["c"]
    assert m._prev(id_, {"price": c * 1.03, "prev": c, "at": at}, "nse", at) == c
    assert m._prev(id_, {"price": c * 1.19, "prev": c * 20, "at": at}, "nse", at) == c, "a split isn't a crash"
    assert m._prev(id_, {"price": c * 1.01, "prev": last[2]["c"], "at": at + 5 * 86400}, "yahoo", at) == 0, "an older close is not the previous one"
    assert m._prev(id_, {"price": c * 1.01, "prev": c, "at": at + 5 * 86400}, "yahoo", at) == 0, "nor when we have nothing newer either"
    assert m.quote_out({"price": 5.0, "prev": 0, "open": 0, "high": 0, "low": 0, "volume": 0, "at": at, "source": "yahoo"})["pct"] is None


def test_prices_name_their_day(loft):
    now = datetime.now(IST)
    say = lambda t: loft.when({"at": iso(t.timestamp())})  # noqa: E731
    assert say(now) == "today" and say(now - timedelta(days=1)) == "yesterday" and say(now - timedelta(days=4)).startswith("on ")


def test_the_session_in_plain_words():
    at = lambda *a: session_words(datetime(*a, tzinfo=IST).timestamp())["label"]  # noqa: E731
    assert at(2026, 12, 24, 4, 8) == "NSE opens today at 09:15"
    assert at(2026, 12, 24, 17, 0) == "NSE opens on Mon 28 Dec at 09:15"                      # Christmas, then the weekend
    assert at(2026, 12, 23, 17, 0) == "NSE opens tomorrow at 09:15"


def test_a_missing_trading_day_is_fetched_again(loft, monkeypatch):
    m, me, got, now = loft.m, "NSE:TAMRA", [], time.time()
    d, days = clock.last_final_session(utc(now)), []
    for _ in range(12):
        d = clock.prev_trading_day(d)
        days.append(d.isoformat())
    bars, state = m.db.q("SELECT * FROM bars WHERE id=?", (me,)), m.db.q("SELECT id,fetched_at FROM bar_state")
    monkeypatch.setattr(m, "fetch_bars", lambda r, depth: got.append(r["id"]))
    try:
        m.db.x("UPDATE bar_state SET fetched_at=?", (now,))
        m.db.x("UPDATE bar_state SET fetched_at=0 WHERE id=?", (me,))
        m.db.many("INSERT OR IGNORE INTO bars(id,d,o,h,l,c,v,tr) VALUES(?,?,1,1,1,1,1,1)", [(me, x) for x in days])
        assert m.mend() == 0 and not got, "every day is there"
        m.db.x("DELETE FROM bars WHERE id=? AND d=?", (me, days[3]))
        assert m.mend() == 1 and got == [me]
        m.db.x("UPDATE bar_state SET fetched_at=? WHERE id=?", (now, me))
        assert m.mend() == 0, "just fetched: the source doesn't have it yet, so wait"
    finally:
        m.db.x("DELETE FROM bars WHERE id=?", (me,))
        m.db.many(f"INSERT INTO bars({','.join(bars[0])}) VALUES({','.join('?' * len(bars[0]))})", [tuple(b.values()) for b in bars])
        m.db.many("UPDATE bar_state SET fetched_at=? WHERE id=?", [(s["fetched_at"], s["id"]) for s in state])


def test_the_exchanges_watch_list(app, monkeypatch):
    """100 means not flagged; 0 can be a stage. A stock that lands on the list alerts whoever follows it, and is never picked."""
    from tradeloft_server.engine import Engine
    from tradeloft_server.sources.net import SourceError
    loft = app.state.loft
    m, e = loft.m, getattr(app.state, "engine", None) or Engine(loft, app.state.picks, app.state.agents)
    head = ["Symbol", "GSM", "Long_Term_Additional_Surveillance_Measure (Long Term ASM)", "Insolvency_Resolution_Process(IRP)", "Short_Term_Additional_Surveillance_Measure (Short Term ASM)", "Default", "ICA", "ESM",
            "The Overall encumbered share in the scrip is more than 50 Percent.", "Derivative contracts in the scrip to be moved out of F and O"]
    follow, other = [i for i in loft.followed() if i.startswith("NSE:")][:2]
    syms, day = [follow[4:], other[4:]] + [f"X{k}" for k in range(1200)], []
    table = lambda **set_: [dict.fromkeys(head, "100") | {"Symbol": s} | set_.get(s, {}) for s in syms]  # noqa: E731
    sheet = {}

    def rows(path):
        day.append(path)
        if len(day) == 1:
            raise SourceError("404")                      # not out yet: the day before is
        return sheet["now"]
    monkeypatch.setattr(m.nse, "rows", rows)
    old = m.db.q("SELECT id,flags FROM instruments WHERE id IN (?,?)", (follow, other))
    try:
        sheet["now"] = table(**{other[4:]: {head[8]: "0"}})
        first = e.surveillance()
        assert day[0] != day[1] and first["watched"] == 0 and m.notice(m.get(follow)) is None
        assert m.notice(m.get(other)) == {"level": "caution", "text": "More than half of its shares are pledged or promised to lenders in some other way."}
        second = e.surveillance()                         # an hour later the newer day is out
        assert second["d"] > first["d"] and len(day) == 3 and e.surveillance()["d"] == second["d"] and len(day) == 3
        m.db.set_meta("surveillance_d", "2020-01-01")
        sheet["now"] = table(**{follow[4:]: {"GSM": "0", head[4]: "1"}})
        assert e.surveillance()["new"] == 1
        assert m.notice(m.get(follow))["text"].startswith("Under NSE surveillance: graded list (GSM), stage 0; short-term list (ASM), stage 1. Trading")
        assert any(a["id"] == follow and "surveillance" in a["title"] for a in loft.watches.alerts(5))
        assert follow not in {p["id"] for lens in ("swing", "year") for p in app.state.picks.choose(lens, save=False)["picks"]} and loft.stock(follow)["notice"]["level"] == "watch"
        m.db.set_meta("surveillance_d", "2020-01-01")
        sheet["now"] = [{"Symbol": s, "Something": "0"} for s in syms]
        with pytest.raises(SourceError, match="looks different"):
            e.surveillance()
        assert m.notice(m.get(follow))["level"] == "watch"                # a file it can't read clears nobody
    finally:
        for r in old:
            m.db.x("UPDATE instruments SET flags=? WHERE id=?", (r["flags"], r["id"]))
        m.db.x("DELETE FROM alerts WHERE key LIKE 'surveillance|%'")
        m.db.x("DELETE FROM meta WHERE key='surveillance_d'")
