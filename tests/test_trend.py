"""An uptrend that becomes a downtrend is the first thing Tradeloft has to notice."""
import math

from tradeloft_server import trend

from .conftest import bars


def shape(*legs):
    c, out = 100.0, []
    for n, rate in legs:
        for i in range(n):
            c *= 1 + rate + .004 * math.sin(i)
            out.append(c)
    return out


def test_up_then_down_is_noticed_and_dated():
    up = trend.read(bars(shape((320, .002))))
    assert up["state"] == "up" and up["for"] >= 5
    x = trend.read(bars(shape((320, .002), (70, -.006))))
    assert x["state"] == "down" and x["against"] >= 5
    turn = [t for t in x["turns"] if t["state"] == "down"][-1]
    late = [b["d"] for b in bars(shape((320, .002), (70, -.006)))].index(turn["d"]) - 319
    assert 0 < late <= 45, f"noticed {late} days after the top"


def test_one_bad_day_does_not_turn_it():
    c = shape((320, .002))
    assert trend.read(bars(c + [c[-1] * .97]))["state"] in ("up", "weakening")


def test_seven_checks_with_readings():
    x = trend.read(bars(shape((320, .002))))
    assert len(x["checks"]) == 7 and all(c["name"] and c["way"] in (-1, 0, 1, "up", "down", "flat") for c in x["checks"])


def test_too_little_history_says_so():
    x = trend.read(bars(shape((15, .002))))
    assert x["state"] == "none" and x["checks"] == []


def test_live_price_only_says_what_would_be(loft):
    t = loft.trend("NSE:OJAVI", live=True)
    assert t["d"] <= loft.m.bars("NSE:OJAVI")[-1]["d"]
    doc = loft.chart("NSE:OJAVI", "1Y")
    assert doc["live"] and doc["bars"][-1][0] > t["d"] and len(doc["s50"]) == len(doc["bars"]) - 1
