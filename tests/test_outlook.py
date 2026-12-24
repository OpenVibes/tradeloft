"""Six horizons: bounded odds, honest ranges, arithmetic that turns around."""
import pytest

from tradeloft_server import outlook


def test_six_horizons_and_their_words(loft):
    v = loft.view("NSE:TEJORA")
    assert [h["h"] for h in v["horizons"]] == ["1D", "1W", "1M", "1Y", "5Y", "10Y"]
    for h in v["horizons"][:4]:
        assert 42 <= h["chance"] <= 58, "signals this weak must never claim more"
        assert h["range"]["low_pct"] < 0 < h["range"]["high_pct"]
    wide = [h["range"]["high_pct"] - h["range"]["low_pct"] for h in v["horizons"][:4]]
    assert wide == sorted(wide)


def test_long_cases_are_in_order_and_need_is_the_same_sum_backwards(loft):
    h = loft.view("NSE:TEJORA")["horizons"][4]
    c = h["case"]["cases"]
    assert c["bad"]["a_year"] < c["middle"]["a_year"] < c["good"]["a_year"]
    need = h["case"]["needs"]
    again = loft.view("NSE:TEJORA", {"5Y": {"growth": need["growth"], "exit_pe": need["exit_pe"]}})["horizons"][4]["case"]["cases"]["middle"]["a_year"]
    assert again == pytest.approx(need["for_return"], abs=1.2)


def test_an_index_has_no_company_case(loft):
    v = loft.view("IDX:NIFTY50")
    assert not v["horizons"][4].get("case")


def test_total_return_split_adds_up(loft):
    from tradeloft_server import company
    s = loft.split("NSE:TEJORA", company.ratios(loft.m, "NSE:TEJORA"))
    price = (1 + s["profit"] / 100) * (1 + s["price_paid"] / 100) - 1
    assert price * 100 + s["dividends"] == pytest.approx(s["total"], abs=.3)


def test_worst_fall():
    from .conftest import bars
    w = outlook.worst_fall(bars([100, 120, 60, 90, 130]))
    assert w["pct"] == pytest.approx(-50, abs=1)
