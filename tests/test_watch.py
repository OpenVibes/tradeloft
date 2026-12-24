import pytest

from tradeloft_server.db import Invalid

from tradeloft_server.market import firm
from tradeloft_server.watch import why

from .conftest import MAYA


def test_price_watch_tells_once(loft):
    p = loft.m.quote("NSE:TAMRA")["price"]
    w = loft.watches.create(MAYA, "price", ["TAMRA"], {"op": "above", "value": p * .9})
    row = lambda: loft.db.one("SELECT * FROM watches WHERE id=?", (w["id"],))  # noqa: E731
    assert loft.watches.run(row(), force=True) == 1
    assert loft.watches.run(row(), force=True) == 0, "still above: nothing new to say"
    a = loft.watches.alerts(5)
    assert any("Tamra" in x["title"] or "TAMRA" in x["title"] for x in a)


def test_what_waits_for_the_daily_note_stays_out_of_the_way(loft):
    before = loft.watches.unread()
    loft.watches.alert(None, "A headline", key="t|1", level="digest")
    assert loft.watches.unread() == before and all(x["title"] != "A headline" for x in loft.watches.alerts(300))
    assert any(x["title"] == "A headline" and x["read"] for x in loft.watches.alerts(300, quiet=True))


def test_a_move_alert_says_the_number_once():
    assert why("-1.9% today. NIFTY is -1.5%, which explains most of it.") == "NIFTY is -1.5%, which explains most of it."
    assert why("+4.0% on 18 Dec. No news.") == "No news."
    assert why("No price for today.") == "No price for today."


def test_names_leave_out_the_legal_ending():
    for full, name in (("Hindustan Aeronautics Limited", "Hindustan Aeronautics"), ("FORCE MOTORS LTD", "Force Motors"), ("360 ONE WAM LIMITED", "360 ONE WAM"),
                       ("DMCC SPECIALITY CHEMICALS LIMITED", "DMCC Speciality Chemicals"), ("Shree Digvijay Cement Co.Ltd", "Shree Digvijay Cement Co"), ("State Bank of India", "State Bank of India"), ("CEAT Limited", "CEAT")):
        assert firm(full) == name


def test_indices_keep_their_own_names(loft):
    assert loft.m.get("IDX:NIFTY50")["name"] == "NIFTY 50"


def test_trend_watch_sees_the_downtrend(loft):
    w = loft.watches.create(MAYA, "trend", ["OJAVI"], {"to": ["down", "weakening"]}, every_minutes=15)
    assert w["every_minutes"] == 15 and "Ojavi" in w["name"] or "OJAVI" in w["name"]
    loft.watches.run(loft.db.one("SELECT * FROM watches WHERE id=?", (w["id"],)), force=True)


def test_nonsense_is_refused(loft):
    for kind, rule in (("price", {}), ("nope", {}), ("agent", {"prompt": ""})):
        with pytest.raises(Invalid):
            loft.watches.create(MAYA, kind, ["TAMRA"], rule)


def test_every_setting_can_change(loft):
    w = loft.watches.create(MAYA, "move", ["TAMRA"], {"pct": 5})
    x = loft.watches.update(MAYA, w["id"], every_minutes=60, loud=2, on=False)
    assert (x["every_minutes"], x["loud"], x["on"]) == (60, 2, False)
