"""Coins in the portfolio: paid in one currency, priced in another, bought in tiny amounts, traded on Sundays."""
import json
import sqlite3
from datetime import datetime, timezone

import pytest

from tradeloft_server.db import DB, Invalid, NotFound
from tradeloft_server.engine import Engine
from tradeloft_server.portfolio import amount, neat

from .conftest import BOT, H, MAYA
from .test_portfolio import ago, p  # noqa: F401

BTC, ETH, SHIB = "DRV:BITCOIN", "COIN:ETH", "COIN:SHIB"


@pytest.fixture
def none(p, loft):  # noqa: F811
    """A portfolio with nothing in it yet."""
    loft.db.x("DELETE FROM trades")
    p.reset()
    return p


def rate(p, cur="INR"):  # noqa: F811
    return p.m.quote(f"DRV:USD{cur}")["price"]


def test_a_coin_is_told_in_the_money_it_was_paid_with(none):
    h = none.hold(MAYA, "Bitcoin", 0.0002, currency="inr", total=1500)
    now = none.m.quote(BTC)["price"] * rate(none)
    assert h["quantity"] == 0.0002 and h["currency"] == "INR" and h["quoted"] == "USD" and h["invested"] == 1500 and h["paid"] == [{"currency": "INR", "amount": 1500}]
    assert h["average"] == pytest.approx(7_500_000) and h["value"] == pytest.approx(0.0002 * now, abs=.01) and h["gain"] == pytest.approx(h["value"] - 1500, abs=.01)
    t = none.look()["total"]
    assert t["currency"] == "INR" and t["invested"] == 1500 and t["value"] == h["value"] and h["trades"][0]["total"] == 1500 and h["trades"][0]["currency"] == "INR"
    assert none.hold(MAYA, "BTC", 0.0002, currency="INR", average_price=7_500_000)["invested"] == 1500, "the price of one says the same"


def test_the_currency_has_to_be_said_and_known(none):
    with pytest.raises(Invalid, match="which currency you paid in"):
        none.hold(BOT, "BTC", 1, 100)
    with pytest.raises(Invalid, match="can't add up"):
        none.record(MAYA, "BTC", "buy", 1, 100, currency="XYZ")
    with pytest.raises(Invalid, match="trades in INR"):
        none.record(MAYA, "TAMRA", "buy", 1, 100, currency="USDT")
    with pytest.raises(Invalid, match="amount of money"):
        none.hold(MAYA, "BTC", 1, currency="INR", total=0)
    with pytest.raises(Invalid, match="amount of BTC"):
        none.record(MAYA, "BTC", "buy", 0, total=10, currency="INR")
    assert none.record(MAYA, "TAMRA", "buy", 4, currency="INR", total=1600)["average"] == 400, "a stock takes a sum too, in its own money"
    note = none.bring_in(MAYA, "BTC 0.1 100")["rows"][0]
    assert note["state"] == "problem" and "Add crypto" in note["note"]


def test_several_currencies_for_one_coin(none):
    none.record(MAYA, ETH, "buy", 0.5, day=ago(20), currency="INR", total=100_000)
    h = none.record(MAYA, "eth", "bought", 0.5, day=ago(10), currency="USDT", total=1500)
    then = none._rate("USD", "INR", ago(10))
    assert h["currency"] == "INR" and h["invested"] == pytest.approx(100_000 + 1500 * then, abs=.01) and {x["currency"]: x["amount"] for x in h["paid"]} == {"INR": 100_000, "USDT": 1500}
    # sold for euros: the first half goes first, and the gain is counted at the rates of each day
    h = none.record(MAYA, ETH, "sell", 0.5, day=ago(2), currency="EUR", total=1200)
    sold = none.look("crypto")["sold"][0]
    assert h["quantity"] == 0.5 and h["currency"] == "USD" and h["invested"] == 1500, "what is left was paid in dollars, and Tether is a dollar"
    assert sold["currency"] == "INR" and sold["gain"] == pytest.approx(1200 * none._rate("EUR", "INR", ago(2)) - 100_000, abs=.02)
    assert none._rate("EUR", "INR") == pytest.approx(rate(none) / rate(none, "EUR")) and none._rate("USDT", "USDC") == 1


def test_tiny_and_huge_amounts_stay_exact(none):
    none.record(MAYA, "BTC", "buy", 0.00000105, currency="INR", total=9, day=ago(5))
    none.record(MAYA, "BTC", "buy", 0.00000021, currency="INR", total=2, day=ago(4))
    assert none.one(BTC)["quantity"] == pytest.approx(0.00000126, rel=1e-12)
    with pytest.raises(Invalid, match="You held 0.00000126 BTC"):
        none.record(MAYA, "BTC", "sell", 0.00000127, currency="INR", total=9)
    assert none.record(MAYA, "BTC", "sell", 0.00000126, currency="INR", total=10)["quantity"] == 0 and none.held() == []
    h = none.record(MAYA, "shib", "buy", 25_000_000, currency="INR", total=26_000)
    assert h["average"] == pytest.approx(0.00104) and h["value"] > 1000
    assert amount(0.00015, True) == "0.00015" and amount(1.5, True) == "1.5" and amount(0.00000000012, True) == "0.00000000012" and neat(0.0000032109876543) == 0.0000032109877


def test_stocks_and_coins_apart_and_together(p):  # noqa: F811
    d = {k: p.look(k) for k in ("all", "stocks", "crypto")}
    assert {h["kind"] for h in d["crypto"]["holdings"]} == {"crypto"} and "crypto" not in {h["kind"] for h in d["stocks"]["holdings"]} and d["stocks"]["parts"] == {}
    for k in ("value", "invested", "gain", "booked", "dividends"):
        assert d["all"]["total"][k] == pytest.approx(d["stocks"]["total"][k] + d["crypto"]["total"][k], abs=.05), k
    assert d["all"]["parts"]["crypto"]["value"] == d["crypto"]["total"]["value"] and d["all"]["parts"]["stocks"]["count"] == d["stocks"]["total"]["count"]
    assert "Crypto" in {s["name"] for s in d["all"]["sectors"]} and "crypto" in {c["currency"] for c in d["all"]["currencies"]} and sum(c["weight"] for c in d["all"]["currencies"]) == pytest.approx(100, abs=.3)
    h = {k: p.history(k)["points"][-1] for k in d}
    for k in d:
        assert h[k][1] == pytest.approx(d[k]["total"]["value"], rel=1e-4) and h[k][2] == pytest.approx(d[k]["total"]["invested"], rel=1e-4)
    with pytest.raises(Invalid):
        p.look("bonds")


def test_only_dollars_makes_a_dollar_portfolio(none):
    none.record(MAYA, "BTC", "buy", 0.1, day=ago(30), currency="USDC", total=9000)
    d = none.look()
    assert d["total"]["currency"] == "USD" and d["total"]["invested"] == 9000 and d["rate"] is None and none.history()["market"] == "S&P 500"
    none.hold(MAYA, "TAMRA", 1, 400)
    assert none.look()["total"]["currency"] == "INR" and none.one(BTC)["currency"] == "USD"


def test_every_change_to_a_coin_can_be_taken_back(none, loft):
    none.record(MAYA, "BTC", "buy", 0.01, day=ago(9), currency="INR", total=80_000)
    a = loft.activity(1)[0]
    assert a["text"] == "wrote down buying 0.01 Bitcoin for 80,000.00 INR"
    n = none.trades(BTC)[0]["n"]
    t = none.edit(MAYA, n, total=900, currency="USDT")
    assert t["currency"] == "USDT" and t["total"] == 900 and none.one(BTC)["invested"] == 900 and none.one(BTC)["currency"] == "USD"
    assert none.edit(MAYA, t["n"], quantity=0.02, total=900)["price"] == 45_000
    for _ in range(2):
        loft.undo(MAYA, next(x["id"] for x in loft.activity(9) if x["can_undo"]))
    assert none.trades(BTC)[0]["currency"] == "INR" and none.one(BTC)["invested"] == 80_000
    assert none.hold(MAYA, "BTC", 0) is None and none.held() == []


def test_coins_are_found_by_name_symbol_and_old_name(loft):
    m = loft.m
    one = lambda t: m.coins(t)[0]["id"]  # noqa: E731
    assert [one(t) for t in ("btc", "Bitcoin", "eth", "ether", "MATIC", "toncoin", "doge")] == [BTC, BTC, ETH, ETH, "COIN:POL", "COIN:GRAM", "COIN:DOGE"]
    assert [m.resolve(t)["id"] for t in ("BTC", "BITCOIN", "bitcoin", "ETH-USD", "solana")] == [BTC, BTC, BTC, ETH, "COIN:SOL"] and m.coins("zzzz") == []
    assert m.coins()[0]["symbol"] == "BTC" and all(c["currency"] == "USD" and c["kind"] == "crypto" for c in m.coins("", 99))
    q = {"symbol": "PEPE99999-USD", "quoteType": "CRYPTOCURRENCY", "shortname": "Another Pepe USD"}
    try:
        got = m._from_yahoo(q)
        assert got["id"] == "COIN:PEPE99999" and got["name"] == "Another Pepe" and m.get("COIN:PEPE")["yahoo"] == "PEPE24478-USD", "a coin with the same symbol doesn't take its place"
        assert m._from_yahoo(q | {"symbol": "BTC-EUR"}) is None and m._from_yahoo(q | {"symbol": "ETH-USD"})["id"] == ETH
    finally:
        m.db.x("DELETE FROM instruments WHERE id='COIN:PEPE99999'")


def test_a_stock_wins_over_a_coin_with_its_symbol(loft):
    m = loft.m
    m._put([m._row("US:LTC", "LTC", "Longreach Care", "stock", "US", "USD", "", "", "LTC")])
    try:
        assert m.resolve("LTC")["id"] == "US:LTC" and m.resolve("litecoin")["id"] == "COIN:LTC" and m.coins("ltc")[0]["id"] == "COIN:LTC"
    finally:
        m.db.x("DELETE FROM instruments WHERE id='US:LTC'")
    assert m.resolve("LTC")["id"] == "COIN:LTC"


def test_coins_have_no_closing_bell(loft, monkeypatch):
    m = loft.m
    monkeypatch.setattr(m, "is_open", lambda *a, **k: False)
    assert m.live(m.get(BTC)) and not m.live(m.get("NSE:TAMRA")) and not m.live(m.get("DRV:USDINR"))
    # a Sunday: Saturday is the day before, for a coin; the same close would be old news for anything else
    sunday = datetime(2026, 11, 15, 12, tzinfo=timezone.utc)
    keep = m.db.q("SELECT * FROM bars WHERE id=? AND d>='2026-11-10'", (ETH,))
    try:
        m.db.x("DELETE FROM bars WHERE id=? AND d>='2026-11-10'", (ETH,))
        m.db.many("INSERT INTO bars(id,d,o,h,l,c,v,tr) VALUES(?,?,?,?,?,?,?,?)", [(ETH, f"2026-11-{d}", c, c, c, c, 1, c) for d, c in ((13, 3000), (14, 3100))])
        assert m._prev(ETH, {"price": 3200, "prev": 3100, "at": sunday.timestamp()}, "yahoo", sunday.timestamp()) == 3100
        assert m._prev(ETH, {"price": 3200, "prev": 3000, "at": sunday.timestamp()}, "yahoo", sunday.timestamp()) == 3100, "Yahoo called Friday's close the last one"
    finally:
        m.db.x("DELETE FROM bars WHERE id=? AND d>='2026-11-10'", (ETH,))
        for r in keep:
            m.db.x(f"INSERT INTO bars({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values()))


def test_the_rate_must_be_there_before_anything_is_written(none, loft):
    db = loft.db
    keep = [(t, r) for t in ("quotes", "bars") for r in db.q(f"SELECT * FROM {t} WHERE id='DRV:USDCHF'")]
    try:
        for t in ("quotes", "bars"):
            db.x(f"DELETE FROM {t} WHERE id='DRV:USDCHF'")
        with pytest.raises(Invalid, match="nothing was written down"):
            none.hold(MAYA, "BTC", 1, currency="CHF", total=10)
        assert none.held() == []
    finally:
        with db.tx() as c:
            for t, r in keep:
                c.execute(f"INSERT INTO {t}({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values()))


def test_an_older_database_learns_the_currency(tmp_path):
    f = tmp_path / "old.sqlite"
    c = sqlite3.connect(f)
    c.execute("CREATE TABLE trades(n INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, side TEXT NOT NULL, d TEXT NOT NULL, qty REAL NOT NULL, price REAL NOT NULL, charges REAL NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '', opening INTEGER NOT NULL DEFAULT 0, by_ TEXT NOT NULL DEFAULT '', via TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, trashed_at REAL)")
    c.execute("INSERT INTO trades(id,side,d,qty,price,created_at) VALUES('NSE:X','buy','2026-01-01',5,10,1)")
    c.commit()
    c.close()
    for _ in range(2):
        r = DB(f).one("SELECT * FROM trades")
        assert r["cur"] == "" and r["qty"] == 5


def test_over_http_with_an_agent_and_on_other_pages(none, client, mcp, loft):
    r = client.get("/api/v1/coins?q=bit").json()
    assert r["coins"][0]["id"] == BTC and [c["code"] for c in r["currencies"]][:3] == ["INR", "USDT", "USDC"]
    c = client.get(f"/api/v1/coins/{BTC}?currency=INR").json()
    assert c["here"] == pytest.approx(c["price"] * rate(none), rel=1e-6) and client.get("/api/v1/coins/NSE:TAMRA").status_code == 400
    r = client.put("/api/v1/portfolio/holdings", json={"stock": BTC, "quantity": 0.001, "total": 9000, "currency": "INR"}, headers=H)
    assert r.status_code == 200 and r.json()["holding"]["invested"] == 9000
    assert client.post("/api/v1/portfolio/trades", json={"stock": BTC, "side": "sell", "quantity": 0.0005, "total": 60, "currency": "USDT"}, headers=H).json()["holding"]["quantity"] == 0.0005
    assert client.put("/api/v1/portfolio/holdings", json={"stock": BTC, "quantity": 1, "average_price": 5}, headers=H).status_code == 400
    assert client.get("/api/v1/portfolio?part=crypto").json()["total"]["count"] == 1 and client.get("/api/v1/portfolio/history?part=stocks").json()["points"] == []
    call = lambda name, **a: mcp("tools/call", {"name": name, "arguments": a}, "full")  # noqa: E731
    got = json.loads(call("record_trade", stock="ETH", side="buy", quantity=0.01, total=30, currency="USDT")["content"][0]["text"])
    assert got["currency"] == "USD" and got["quantity"] == 0.01 and call("set_holding", stock="ETH", quantity=1, average_price=5)["isError"]
    d = json.loads(call("portfolio", part="crypto")["content"][0]["text"])
    assert {h["symbol"] for h in d["holdings"]} == {"BTC", "ETH"} and d["holdings"][0]["price_currency"] == "USD" and d["holdings"][0]["paid"]
    s = loft.stock(BTC)
    assert s["holding"]["quantity"] == 0.0005 and s["view"] is None, "the odds were measured on shares"
    assert BTC in loft.followed() and "DRV:USDINR" in none.rates() and Engine.owned(loft.today(0, mark=False)["portfolio"]).startswith("₹")
    assert any(k == ETH for k, _ in loft.news.about("Ether slips as Bitcoin holds")) and any(k == BTC for k, _ in loft.news.about("Ether slips as Bitcoin holds"))


def test_the_day_is_named_for_both(p, loft, monkeypatch):  # noqa: F811
    monkeypatch.setattr(loft, "when", lambda q, market="IN": "on 18 Dec")
    assert p.look()["when"] == "stocks on 18 Dec, crypto today" and p.look("crypto")["when"] == "today" and p.look("stocks")["when"] == "on 18 Dec"
    t = Engine.owned(loft.today(0, mark=False)["portfolio"])
    assert "%), stocks on 18 Dec, crypto today." in t


def test_nothing_that_is_not_a_coin(none):
    with pytest.raises(Invalid, match="isn't a coin"):
        none.coin("TAMRA")
    with pytest.raises(NotFound):
        none.coin("no such thing at all")
