from datetime import datetime, timezone

import pytest

from tradeloft_server.company import ratios, share_scale, times

DAY, NSE_SPLIT, NSE_BONUS = "2026-12-24", "Ex-date: Face value split (sub-division) - from rs 10/- per share to rs 2/- per share", "Ex-date: Bonus 1:1"


class Fake:
    def __init__(self, *events):
        self.rows = [{"d": d, "title": t, "kind": k} for d, k, t in events]

    def events(self, id_, start, end):
        return [e for e in self.rows if start <= e["d"] <= end]


def figures(count, capital=None, period="2026-09-30", read="2026-12-24"):
    at = datetime.fromisoformat(read).replace(tzinfo=timezone.utc).timestamp()
    rows = [{"metric": "OrdinarySharesNumber", "value": count, "period": period, "span": "Q", "got_at": at}]
    return rows + ([{"metric": "CommonStock", "value": capital, "period": period, "span": "Q", "got_at": at}] if capital else [])


def scale(m, rows, face=2, day=DAY):
    return share_scale(m, {"id": "NSE:X", "flags": f'{{"face": {face}}}' if face else "{}"}, rows, day)[0]


def test_the_ratio_is_read_from_either_source():
    assert times("Split 5:1")[0] == times(NSE_SPLIT)[0] == 5 and times("Split 6:5")[0] == 1.2
    assert times(NSE_BONUS)[0] == 2 and times("Ex-date: Bonus 1:2")[0] == 1.5 and times("Ex-date: Dividend 3") is None


def test_a_count_from_before_a_split_is_moved_to_the_new_price():
    split = Fake(("2026-12-23", "split", "Split 5:1"), ("2026-12-23", "split", NSE_SPLIT))
    assert scale(split, figures(29.5e6, 295e6)) == 5, "capital says ten rupees a share: still the old count"
    assert scale(split, figures(147.5e6, 295e6)) == 1, "two rupees a share: already moved"
    assert scale(split, figures(29.5e6, read="2026-12-20")) == 5, "read before the split"
    assert scale(split, figures(29.5e6)) is None, "nothing says which it is, so no figure"
    assert scale(split, figures(29.5e6, 295e6), day="2026-12-22") == 1, "the price is still from before the split"
    assert scale(split, figures(29.5e6, period="2026-12-31")) == 1, "counted after the split"


def test_a_bonus_adds_capital_only_later():
    bonus = Fake(("2026-12-23", "bonus", NSE_BONUS), ("2026-12-23", "split", "Split 2:1"))
    assert scale(bonus, figures(10e6, 20e6)) == 2
    assert scale(bonus, figures(20e6, 20e6)) == 1


def test_only_the_ratio_is_known():
    m = Fake(("2026-12-23", "split", "Split 5:1"))
    assert scale(m, figures(29.5e6, 295e6)) == 5 and scale(m, figures(147.5e6, 295e6)) is None, "a split already moved or a bonus not yet: leave it out"
    assert scale(Fake(("2026-10-01", "split", "Split 5:1")), figures(147.5e6, 295e6)) == 1, "months later the count has moved"


def test_market_value_and_new_shares(loft):
    m, me = loft.m, "NSE:TAMRA"
    before = ratios(m, me)["metrics"]
    last = m.db.one("SELECT * FROM facts WHERE id=? AND metric='OrdinarySharesNumber' ORDER BY period DESC, span DESC LIMIT 1", (me,))
    if not last:
        pytest.skip("the demo has no share count")
    try:
        m.db.x("INSERT OR REPLACE INTO facts(id,metric,period,span,value,cur,source,got_at) VALUES(?,?,?,?,?,?,?,?)", (me, "OrdinarySharesNumber", "2030-01-01", "Q", last["value"] * 1.3, "", "demo", last["got_at"]))
        after = ratios(m, me)
        assert after["metrics"]["mcap"]["value"] == pytest.approx(before["mcap"]["value"] * 1.3)
        assert after["metrics"]["issued"]["value"] > 25 and "more shares than on" in after["note"]
    finally:
        m.db.x("DELETE FROM facts WHERE id=? AND period='2030-01-01'", (me,))
