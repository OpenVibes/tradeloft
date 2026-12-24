"""Faults found in review on 24 Dec 2026, each with the case that showed it."""
import json
import time
from datetime import date, datetime, timedelta

import httpx
import pytest

from tradeloft_server.engine import Engine
from tradeloft_server.market import DATA, IST, utc
from tradeloft_server.sources.net import Net, SourceError
from tradeloft_server.swing import clock

from .conftest import MAYA

ME = "NSE:TAMRA"


def put_event(m, d, title, kind="split"):
    m.db.x("INSERT OR REPLACE INTO events(key,id,d,kind,title,url,source,got_at) VALUES(?,?,?,?,?,'','test',?)", (f"test|{d}|{title}", ME, d, kind, title, time.time()))


@pytest.fixture
def m(loft):
    """The demo market, with this test's events, quote and newest days taken out again."""
    m = loft.m
    q, bars, st = m.db.one("SELECT * FROM quotes WHERE id=?", (ME,)), m.db.q("SELECT * FROM bars WHERE id=?", (ME,)), m.db.one("SELECT * FROM bar_state WHERE id=?", (ME,))
    yield m
    put = lambda t, r: m.db.x(f"INSERT OR REPLACE INTO {t}({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values()))  # noqa: E731
    m.db.x("DELETE FROM events WHERE source='test'")
    m.db.x("DELETE FROM bars WHERE id=?", (ME,))
    m.db.x("DELETE FROM quotes WHERE id=?", (ME,))
    for r in bars:
        put("bars", r)
    for t, r in (("quotes", q), ("bar_state", st)):
        if r:
            put(t, r)
    m._cache.clear()


def last_bar(m):
    return m.db.one("SELECT * FROM bars WHERE id=? ORDER BY d DESC LIMIT 1", (ME,))


def test_a_split_day_is_not_saved_as_a_crash(m):
    b = last_bar(m)
    d = clock.next_trading_day(date.fromisoformat(b["d"])).isoformat()
    half = b["c"] * 0.505
    assert m.add_day(ME, d, half, half, half, half, 1, 0) == 0, "previous close not known and the price halved"
    put_event(m, d, "Ex-date: Bonus 1:1", "bonus")
    assert m.add_day(ME, d, half, half, half, half, 1, b["c"]) == 0, "the source's previous close is on the old scale"
    assert m.db.val("SELECT fetched_at FROM bar_state WHERE id=?", (ME,)) == 0 and last_bar(m)["d"] == b["d"]
    m.db.x("UPDATE bars SET c=c/2 WHERE id=?", (ME,))
    assert m.add_day(ME, d, half, half, half, half, 1, b["c"]) == 1, "our history is on the new scale already"


def test_growth_counts_one_split_once(m):
    day = m.day_of(ME)
    before = (date.fromisoformat(day) - timedelta(days=20)).isoformat()
    put_event(m, day, "Split 5:1")
    put_event(m, day, "Ex-date: Face value split (sub-division) - from rs 10/- per share to rs 2/- per share")
    assert m.growth(ME, before) == 5 and m.growth(ME, day) == 1
    put_event(m, (date.fromisoformat(day) + timedelta(days=9)).isoformat(), "Split 2:1")
    assert m.growth(ME, before) == 5, "a split still to come changes nothing yet"


def test_what_was_saved_before_a_split_moves_with_it(loft, m):
    p = m.quote(ME)["price"]
    n = loft.decide(MAYA, ME, "buy", "It is cheap for what it earns.", "1Y")["n"] if hasattr(loft, "decide") else None
    old = time.time() - 30 * 86400
    if n:
        loft.db.x("UPDATE decisions SET at=?, price=? WHERE n=?", (old, p * 2, n))
    w = loft.watches.create(MAYA, "price", [ME], {"op": "below", "value": p * 2 * 0.9})
    loft.db.x("UPDATE watches SET rule=json_set(rule,'$.on',?) WHERE id=?", ((datetime.now(IST).date() - timedelta(days=30)).isoformat(), w["id"]))
    row = lambda: loft.db.one("SELECT * FROM watches WHERE id=?", (w["id"],))  # noqa: E731
    put_event(m, m.day_of(ME), "Split 2:1")
    assert loft.watches.run(row(), force=True) == 0, "the level moves with the shares, so nothing was crossed"
    if n:
        d = next(x for x in loft.decisions(ME) if x["n"] == n)
        assert d["price"] == pytest.approx(p) and abs(d["since_pct"]) < 0.2
        loft.db.x("DELETE FROM decisions WHERE n=?", (n,))
    loft.db.x("DELETE FROM watches WHERE id=?", (w["id"],))


def test_a_newer_close_beats_an_old_quote(m):
    b = last_bar(m)
    m.db.x("UPDATE quotes SET price=1, at=?, got_at=? WHERE id=?", (time.time() - 20 * 86400,) * 2 + (ME,)) if m.db.one("SELECT 1 FROM quotes WHERE id=?", (ME,)) else m.db.x(
        "INSERT INTO quotes(id,price,at,source,got_at) VALUES(?,1,?,'test',?)", (ME, time.time() - 20 * 86400, time.time() - 20 * 86400))
    assert m.quote(ME)["price"] == b["c"]


def test_a_week_is_five_sessions_before_and_after_the_close(loft, m):
    bars = m.db.q("SELECT d,c FROM bars WHERE id=? ORDER BY d", (ME,))
    names, trends = m.names([ME]), {}
    at = lambda d: d + "T10:00:00Z"  # noqa: E731
    after = {ME: {"price": bars[-1]["c"], "at": at(bars[-1]["d"])}}
    assert loft.tile(ME, names, after, trends)["past"]["1W"] == round((bars[-1]["c"] / bars[-6]["c"] - 1) * 100, 1)
    live = {ME: {"price": 100.0, "at": at(clock.next_trading_day(date.fromisoformat(bars[-1]["d"])).isoformat())}}
    assert loft.tile(ME, names, live, trends)["past"]["1W"] == round((100 / bars[-5]["c"] - 1) * 100, 1)


def test_a_loud_watch_is_heard_after_a_quiet_one(loft):
    L = loft.watches
    assert L.alert(None, "HAL tells the exchange something", key="t|loud", level="digest") == 1
    assert L.alert({"loud": 2, "id": 0, "kind": "filing"}, "HAL tells the exchange something", key="t|loud") == 1
    assert [x["level"] for x in L.alerts(300, quiet=True) if x["title"].startswith("HAL tells")] == ["now"]
    assert L.alert({"loud": 1, "id": 0, "kind": "filing"}, "HAL tells the exchange something", key="t|loud") == 0
    loft.db.x("DELETE FROM alerts WHERE key='t|loud'")


def test_a_changed_level_is_told_at_once_and_each_crossing_once(loft, m):
    say = lambda p: m.db.x("UPDATE quotes SET price=?, at=?, got_at=? WHERE id=?", (p, time.time(), time.time(), ME))  # noqa: E731
    m.quote(ME)
    m.db.x("INSERT OR IGNORE INTO quotes(id,price,at,source,got_at) VALUES(?,1,?,'test',?)", (ME, time.time(), time.time()))
    w = loft.watches.create(MAYA, "price", [ME], {"op": "below", "value": 98})
    run = lambda: loft.watches.run(loft.db.one("SELECT * FROM watches WHERE id=?", (w["id"],)), force=True)  # noqa: E731
    say(97)
    assert run() == 1 and run() == 0
    loft.watches.update(MAYA, w["id"], rule={"value": 95})
    say(94)
    assert run() == 1, "a new level"
    say(99)
    assert run() == 0
    say(94)
    assert run() == 1, "back over and down again, within the hour"
    loft.db.x("DELETE FROM watches WHERE id=?", (w["id"],))
    loft.db.x("DELETE FROM alerts WHERE watch=?", (w["id"],))


def test_a_daily_watch_made_in_the_evening_gets_its_turn(loft, monkeypatch):
    w = loft.watches.create(MAYA, "move", [ME], {"pct": 4}, every_minutes=1440)
    monkeypatch.setattr(loft.watches, "allowed", lambda w, ids: False)
    loft.watches.run(loft.db.one("SELECT * FROM watches WHERE id=?", (w["id"],)))
    assert loft.db.val("SELECT next_at FROM watches WHERE id=?", (w["id"],)) <= time.time() + 901
    loft.db.x("DELETE FROM watches WHERE id=?", (w["id"],))


def test_two_companies_results_are_two_stories(loft):
    add = lambda t, u: loft.news.add({"title": t, "url": u, "at": time.time()}, "Paper")  # noqa: E731
    a = add("Tejora Q3 results: Net profit rises 11% to Rs 12,380 crore", "https://example.com/r1")
    b = add("Tamra Q3 results: Net profit rises 8% to Rs 7,100 crore", "https://example.com/r2")
    c = add("Tamra Q3 results: Net profit rises 8% to Rs 7,100 cr, beats estimates", "https://example.com/r3")
    same = lambda n: loft.db.val("SELECT same_as FROM news WHERE n=?", (n,))  # noqa: E731
    assert a and b and c and same(b) is None and same(c) == b


def test_only_the_asked_stocks_count_towards_the_limit(loft, m):
    d = "2031-01-02"
    m.db.many("INSERT INTO events(key,id,d,kind,title,url,source,got_at) VALUES(?,?,?,'results','R','','test',0)", [(f"many{k}", f"NSE:Z{k}", d) for k in range(520)])
    put_event(m, "2031-01-03", "Results", "results")
    assert [e["id"] for e in m.events(None, d, "2031-01-04", 500, among=[ME])] == [ME]


def test_next_years_holidays_are_known(app):
    known = json.loads((DATA / "holidays.json").read_text())
    assert known["years"] == [2027] and all(date.fromisoformat(d).weekday() < 5 for d in known["days"])
    assert not clock.is_trading_day(date(2027, 1, 26)) and clock.is_trading_day(date(2027, 1, 27)) and 2027 in clock.KNOWN_YEARS


class Closing:
    """An engine whose exchange fails, answers, or has a holiday."""

    def __init__(self, app, monkeypatch):
        self.e, self.m, self.calls = getattr(app.state, "engine", None) or Engine(app.state.loft, app.state.picks, app.state.agents), app.state.loft.m, []
        monkeypatch.setattr(self.m, "sweep", self.sweep)
        self.fail = True

    def sweep(self):
        self.calls.append(1)
        if self.fail:
            raise SourceError("no answer")
        return 0


def test_without_closing_prices_the_day_stays_open(app, monkeypatch):
    c = Closing(app, monkeypatch)
    day = clock.last_final_session(utc(time.time()))
    monkeypatch.setattr("tradeloft_server.engine.time.time", lambda: datetime(day.year, day.month, day.day, 16, 5, tzinfo=IST).timestamp())
    before = c.m.db.meta("closed")
    c.m.db.set_meta("closed", "2000-01-01")
    try:
        assert "waiting" in str(c.e.after_close()) and c.m.db.meta("closed") == "2000-01-01" and c.calls
    finally:
        c.m.db.set_meta("closed", before)


def test_an_unknown_holiday_is_noticed(app, monkeypatch):
    c = Closing(app, monkeypatch)
    m, t = c.m, time.time()
    day = "2031-03-04"
    m.db.many("INSERT OR REPLACE INTO quotes(id,price,at,source,got_at) VALUES(?,1,?,'holiday',?)", [(f"NSE:H{k}", datetime(2031, 3, 3, 15, 30, tzinfo=IST).timestamp(), t + 9e8) for k in range(250)])
    try:
        assert c.e.no_session(day, t + 8e8) is True and not clock.is_trading_day(date(2031, 3, 4)) and day in m.db.meta("holidays")
        assert c.e.no_session("2031-03-03", t + 8e8) is False
    finally:
        m.db.x("DELETE FROM quotes WHERE source='holiday'")
        m.db.set_meta("holidays", {})
        clock.HOLIDAYS.pop(day, None)


def test_a_session_is_written_down_once(app):
    P, db = app.state.picks, app.state.loft.db
    rows = lambda: db.val("SELECT COUNT(*) FROM picks") + db.val("SELECT COUNT(*) FROM pick_runs")  # noqa: E731
    P.choose("swing")
    n = rows()
    P.choose("swing")
    assert rows() == n and db.val("SELECT MAX(d) FROM pick_runs WHERE horizon='swing'") >= db.val("SELECT MAX(d) FROM screen")


def test_a_feed_cannot_be_sent_indoors(monkeypatch):
    monkeypatch.setattr("tradeloft_server.sources.net.public_host", lambda h: h == "news.example.com")

    def answer(r):
        if r.url.path == "/moved":
            return httpx.Response(302, headers={"location": "http://127.0.0.1:11434/api/tags"})
        if r.url.path == "/hop":
            return httpx.Response(301, headers={"location": "/feed"})
        return httpx.Response(200, text="<rss/>" if r.url.path == "/feed" else "x" * 3000)

    net = Net(None, transport=httpx.MockTransport(answer))
    assert net.page("rss", "https://news.example.com/feed") == net.page("rss", "https://news.example.com/hop") == "<rss/>"
    for bad in ("https://news.example.com/moved", "http://127.0.0.1/feed", "file:///etc/passwd"):
        with pytest.raises(SourceError, match="public internet"):
            net.page("rss", bad)
    with pytest.raises(SourceError, match="too big"):
        net.page("rss", "https://news.example.com/big", most=1000)


@pytest.mark.parametrize("day,status,result", [
    ({"o": 100, "h": 101, "l": 99, "c": 100}, "waiting", None),            # nothing yet: this one divided by zero
    ({"o": 99, "h": 100, "l": 90, "c": 91}, "never", None),                 # through its stop before its entry
    ({"o": 100, "h": 103, "l": 99, "c": 102}, "open", None),
    ({"o": 100, "h": 103, "l": 94, "c": 95}, "stopped", round((95 / 102 - 1) * 100, 2)),
])
def test_a_swing_pick_after_one_day(app, m, day, status, result):
    P, db = app.state.picks, m.db
    d0, d1 = [r["d"] for r in db.q("SELECT d FROM bars WHERE id=? ORDER BY d DESC LIMIT 2", (ME,))][::-1]
    db.x("UPDATE bars SET o=?, h=?, l=?, c=? WHERE id=? AND d=?", (day["o"], day["h"], day["l"], day["c"], ME, d1))
    db.x("UPDATE bar_state SET fetched_at=? WHERE id=?", (time.time(), ME))
    m._cache.clear()
    db.x("DELETE FROM picks WHERE id=? AND d=?", (ME, d0))
    db.x("INSERT INTO picks(d,horizon,id,rank,score,price,bench,plan,card,status,made_at) VALUES(?,'swing',?,9,70,100,100,?,'{}','waiting',?)",
         (d0, ME, json.dumps({"trigger": 102, "stop": 95, "target": 116, "holding_days": 15}), time.time()))
    try:
        P.settle()
        got = db.one("SELECT status,result FROM picks WHERE id=? AND d=? AND rank=9", (ME, d0))
        assert (got["status"], got["result"]) == (status, result)
    finally:
        db.x("DELETE FROM picks WHERE id=? AND d=? AND rank=9", (ME, d0))


def test_a_plan_says_what_today_did_to_it(app, m):
    P, r, plan = app.state.picks, {"id": ME}, {"trigger": 102.0, "stop": 95.0}
    q = lambda p, hi, lo: m.quote(ME) | {"price": p, "high": hi, "low": lo}  # noqa: E731
    assert P.since(r, plan, q(100, 101, 99), "2020-01-01") is None
    assert P.since(r, plan, q(94, 101, 94), "2020-01-01")["state"] == "off"
    assert P.since(r, plan, q(103, 103, 99), "2020-01-01")["state"] == "in"
    assert P.since(r, plan, q(94, 103, 94), "2020-01-01")["state"] == "off"
    assert P.since(r, plan, q(94, 103, 94), "2099-01-01") is None and P.since(r, None, q(94, 103, 94), "2020-01-01") is None


def test_one_idea_is_counted_once(app):
    P, db = app.state.picks, app.state.loft.db
    P.choose("year")
    ids = [p["id"] for p in P.choose("year", save=False)["picks"]]
    if not ids:
        pytest.skip("nothing qualified")
    d = db.val("SELECT MAX(d) FROM screen")
    kept, runs = db.q("SELECT * FROM picks WHERE horizon='year' AND d=?", (d,)), db.q("SELECT * FROM pick_runs WHERE horizon='year' AND d=?", (d,))
    db.x("DELETE FROM picks WHERE horizon='year' AND d=?", (d,))
    db.x("DELETE FROM pick_runs WHERE horizon='year' AND d=?", (d,))
    db.x("INSERT INTO picks(d,horizon,id,rank,score,price,bench,plan,card,status,made_at) VALUES('2020-01-01','year',?,1,70,100,100,'{}','{}','open',?)", (ids[0], time.time()))
    try:
        P.choose("year")
        assert ids[0] not in {r["id"] for r in db.q("SELECT id FROM picks WHERE horizon='year' AND d=?", (d,))}
    finally:
        db.x("DELETE FROM picks WHERE horizon='year' AND d IN (?, '2020-01-01')", (d,))
        db.x("DELETE FROM pick_runs WHERE horizon='year' AND d=?", (d,))
        for tb, rows in (("picks", kept), ("pick_runs", runs)):
            for r in rows:
                db.x(f"INSERT INTO {tb}({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values()))


def test_choosing_is_tried_again_after_a_crash(app, monkeypatch):
    e, db = getattr(app.state, "engine", None) or Engine(app.state.loft, app.state.picks, app.state.agents), app.state.loft.db
    before = {k: db.meta(k) for k in ("closed", "scan_d", "chosen", "indices_at")}
    monkeypatch.setattr("tradeloft_server.engine.clock.last_final_session", lambda t=None: date(2030, 1, 4))
    monkeypatch.setattr(e.picks, "choose", lambda *a, **k: {"picks": []})
    for k, v in (("closed", "2030-01-04"), ("scan_d", "2030-01-04"), ("chosen", "2030-01-03"), ("indices_at", time.time())):
        db.set_meta(k, v)
    try:
        with monkeypatch.context() as x:
            x.setattr(e.picks, "settle", lambda: 1 / 0)
            with pytest.raises(ZeroDivisionError):
                e.after_close()
        assert db.meta("chosen") == "2030-01-03"
        assert e.after_close() == {"chosen": "2030-01-04"} and e.after_close() == "done"
    finally:
        for k, v in before.items():
            db.set_meta(k, v)
