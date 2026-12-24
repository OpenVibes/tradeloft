import pytest

from tradeloft_server.db import Invalid


def test_gates_first_then_at_most_three_from_different_sectors(app):
    for lens in ("swing", "year"):
        r = app.state.picks.choose(lens, save=False)
        assert len(r["picks"]) <= 3
        s = [p["sector"] for p in r["picks"]]
        assert len(s) == len(set(s))
        n = [left for _, left in r["funnel"]]
        assert n == sorted(n, reverse=True), "each gate only takes away"
        for p in r["picks"]:
            assert p["against"], "a pick without a case against it isn't finished"


def test_record_counts_losers(app):
    r = app.state.picks.record()
    done = [p["result"] for p in r["items"] if p["result"] is not None]
    assert min(done) < 0 < max(done) and len(done) == r["finished"] and r["made"] == len(r["items"])


def test_plan_starts_at_todays_price_and_sizes_by_loss(app, loft):
    q = loft.m.quote("NSE:KAVSHIP")["price"]
    p = app.state.picks.plan("NSE:KAVSHIP", capital=200000, risk_pct=1, stop=q * .94)
    assert p["trigger"] == pytest.approx(q, rel=.002) and p["loses_at_stop"] <= 2000 * 1.01
    assert p["stop"] < p["trigger"] < p["target"]
    o = p["odds"]
    assert o["target_first"] + o["stop_first"] + o["neither"] == pytest.approx(100, abs=1)
    with pytest.raises(Invalid):
        app.state.picks.plan("US:LKSP")


def test_screener(app):
    r = app.state.picks.screen({"trend": "up", "rsi": "<60"}, "ret_1M", 10)
    assert 0 < r["count"] < r["of"] and all(x["trend"] == "up" and x["figures"]["rsi"] < 60 for x in r["items"])


def test_swing_picks_make_money_in_their_own_replays(app):
    r = app.state.picks.choose("swing", save=False)
    assert any("replays" in name for name, _ in r["funnel"])
    for p in r["picks"]:
        o, h = p["plan"]["odds"], p["plan"]["history"]
        assert o["with_trend"]["average_r"] > -0.05 and o["break_even"] == round(100 / (1 + p["plan"]["r"]))
        assert not h or h["few"] or h["average_r"] > 0
