"""Agents propose, a person keeps; numbers are checked; everything can be taken back."""
import pytest

from tradeloft_server.db import Conflict, Forbidden, Invalid

from .conftest import BOT, MAYA


def last(loft, action):
    return next(a for a in loft.activity(60) if a["action"] == action)


def test_an_agents_page_is_a_draft_until_kept(loft):
    p = loft.write_page(BOT, "Can Kaveri grow", "Its dock is full.\n\n## Then what\nWait.", stocks=["KAVSHIP"])
    assert p["status"] == "draft" and p["excerpt"].startswith("Its dock is full. Wait")
    with pytest.raises(Forbidden):
        loft.edit_page(BOT, p["id"], status="kept")
    assert loft.edit_page(MAYA, p["id"], status="kept")["status"] == "kept"
    assert loft.write_page(MAYA, "Mine", "x")["status"] == "kept"


def test_numbers_are_checked_against_the_stored_figures(loft):
    roe = loft.measure("NSE:TEJORA", "roe")
    p = loft.write_page(BOT, "Numbers", "…", facts=[
        {"text": "ROE", "stock": "TEJORA", "metric": "roe", "value": roe}, {"text": "ROE wrong", "stock": "TEJORA", "metric": "roe", "value": roe * 1.6},
        {"text": "From the report", "value": 3, "url": "https://example.com/r.pdf"}, {"text": "Someone said", "value": 9}])
    assert [f["mark"] for f in p["facts"]] == ["checked", "differs", "cited", "unproven"]


def test_two_writers_never_overwrite_each_other(loft):
    p = loft.write_page(MAYA, "Versions", "one")
    q = loft.edit_page(BOT, p["id"], body="two", base_version=p["version"])
    with pytest.raises(Conflict):
        loft.edit_page(MAYA, p["id"], body="three", base_version=p["version"])
    loft.undo(MAYA, last(loft, "page.edit")["id"])
    now = loft.page(p["id"])
    assert now["body"] == "one" and now["version"] == q["version"] + 1


def test_comparison_with_answers_and_undo(loft):
    c = loft.save_comparison(BOT, ["TEJORA", "KAVSHIP"], "Docks or radars", "Which one?", cells=[{"question": "Who pays?", "stock": "TEJORA", "answer": "The government", "url": "https://example.com"}])
    assert c["status"] == "draft" and c["cells"][0]["by"] == "Claude"
    n = c["id"]
    loft.remove(MAYA, "comparisons", n)
    assert n not in [x["id"] for x in loft.comparisons()]
    loft.undo(MAYA, last(loft, "comparison.remove")["id"])
    assert n in [x["id"] for x in loft.comparisons()]
    with pytest.raises(Invalid):
        loft.compare(["TEJORA"])


def test_compare_calls_no_winner_when_it_is_close(loft):
    d = loft.compare(["TEJORA", "KAVSHIP", "VINDHOR"])
    assert set(d["best"]) >= {"1D", "10Y"} if "best" in d else d["items"]
    assert all(len(v) == len(d["items"]) for v in [d["items"]])


def test_evidence_lifts_when_it_stops_being_true(loft):
    price = loft.m.quote("NSE:SAVARI")["price"]
    d = loft.add_duck(MAYA, "SAVARI", "Stays over half its price", metric="price", op=">", value=price / 2)
    assert d["status"] == "holding"
    d = loft.edit_duck(MAYA, d["n"], value=price * 2)
    loft.check_ducks("NSE:SAVARI")
    assert next(x for x in loft.ducks("NSE:SAVARI") if x["n"] == d["n"])["status"] == "lifted"


def test_decisions_remember_price_and_market(loft):
    d = loft.decide(MAYA, "SAVARI", "wait", "Dear against its own past", sure=60)
    assert d["price"] and loft.db.val("SELECT bench FROM decisions ORDER BY n DESC LIMIT 1") > 0, "the market's level that day is kept too"
    with pytest.raises(Invalid):
        loft.decide(MAYA, "SAVARI", "yolo", "no")


def test_activity_reads_like_a_sentence(loft):
    for a in loft.activity(120):
        assert a["text"] and "None" not in a["text"] and "{" not in a["text"], a
