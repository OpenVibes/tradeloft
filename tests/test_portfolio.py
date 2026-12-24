"""The portfolio: sums on made-up holdings, splits, dividends, imports, undo, and who may write."""
import base64
import io
import json
import time
import zipfile
from datetime import date, datetime, timedelta

import pytest

from tradeloft_server import sheets
from tradeloft_server.db import Invalid, NotFound
from tradeloft_server.market import IST

from .conftest import BOT, H, MAYA

ME = "NSE:TAMRA"


@pytest.fixture
def p(loft):
    """The demo portfolio, put back afterwards."""
    db, P = loft.db, loft.portfolio
    keep = db.q("SELECT * FROM trades")
    yield P
    db.x("DELETE FROM trades")
    for r in keep:
        db.x(f"INSERT INTO trades({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values()))
    db.x("DELETE FROM events WHERE source='test'")
    P.reset()


def ago(n):
    return (datetime.now(IST).date() - timedelta(days=n)).isoformat()


def event(m, d, title, kind, source="test"):
    m.db.x("INSERT OR REPLACE INTO events(key,id,d,kind,title,url,source,got_at) VALUES(?,?,?,?,?,'',?,?)", (f"test|{d}|{title}", ME, d, kind, title, source, time.time()))


def test_what_was_bought_and_sold_adds_up(p):
    price = p.m.quote(ME)["price"]
    p.record(MAYA, ME, "buy", 10, 100, ago(400), charges=20)
    h = p.record(MAYA, "Tamra Copper", "bought", 30, 200, ago(200))
    assert h["quantity"] == 40 and h["average"] == pytest.approx((10 * 102 + 30 * 200) / 40) and h["value"] == pytest.approx(40 * price, abs=.01)
    h = p.record(MAYA, ME, "sell", 20, 300, ago(50), charges=40)
    # first in, first out: ten that cost 102 and ten that cost 200 leave, and 2 a share goes in charges
    sold = next(x for x in p.look()["sold"] if x["id"] == ME)
    assert h["quantity"] == 20 and h["average"] == 200 and sold["gain"] == pytest.approx(20 * 298 - 10 * 102 - 10 * 200) and not sold["all"]
    d = p.look()
    assert sum(x["weight"] for x in d["holdings"]) == pytest.approx(100, abs=.6) and d["total"]["gain"] == pytest.approx(d["total"]["value"] - d["total"]["invested"], abs=.02)
    assert d["holdings"] == sorted(d["holdings"], key=lambda x: -x["weight"]) and not any(k.startswith("_") for x in d["holdings"] for k in x)


def test_more_than_held_cannot_be_sold(p):
    p.record(MAYA, ME, "buy", 10, 100, ago(30))
    for args, words in (((11, 120, ago(10)), "You held 10 TAMRA"), ((5, 120, ago(40)), "Your record of it starts on")):
        with pytest.raises(Invalid, match=words):
            p.record(MAYA, ME, "sell", *args)
    p.record(MAYA, ME, "sell", 10, 120, ago(10))
    assert p.one(ME) is None and ME not in p.held() and [t["side"] for t in p.trades(ME)] == ["sell", "buy"]
    first = p.trades(ME)[1]["n"]
    with pytest.raises(Invalid):
        p.remove(MAYA, first)                          # the sale needs it
    assert len(p.trades(ME)) == 2, "a refused change leaves everything as it was"
    for bad in ({"quantity": 0, "price": 5}, {"quantity": 5, "price": -1}, {"quantity": "x", "price": 5}, {"quantity": 5, "price": 5, "day": "2999-01-01"}, {"quantity": 5, "price": 5, "day": "soon"}):
        with pytest.raises(Invalid):
            p.record(MAYA, ME, "buy", **bad)
    with pytest.raises(Invalid, match="can't be held"):
        p.record(MAYA, "NIFTY50", "buy", 1, 100)


def test_a_split_moves_old_shares_and_prices(p, loft):
    p.record(MAYA, ME, "buy", 10, 1000, ago(100))
    event(loft.m, ago(60), "Split 5:1", "split")
    p.reset()
    h = p.one(ME)
    assert h["quantity"] == 50 and h["average"] == 200 and h["invested"] == 10_000 and h["trades"][0]["quantity"] == 10 and h["trades"][0]["split"] == 5
    assert p.record(MAYA, ME, "sell", 20, 300, ago(30))["quantity"] == 30, "20 of the new shares, though only 10 were ever bought"
    event(loft.m, ago(20), "Ex-date: Bonus 1:2", "bonus")
    p.reset()
    assert p.one(ME)["quantity"] == 45


def test_dividends_go_to_who_held_before_the_day(p, loft):
    event(loft.m, ago(80), "Dividend 4 a share", "dividend", "yahoo")
    event(loft.m, ago(79), "Ex-date: Interim dividend - rs 4 per share", "dividend", "nse")
    event(loft.m, ago(20), "Ex-date: Final dividend - rs 2.50 per share", "dividend", "nse")
    try:
        p.record(MAYA, ME, "buy", 10, 100, ago(90))
        p.record(MAYA, ME, "buy", 10, 100, ago(80))    # bought on the ex-date: too late
        p.record(MAYA, ME, "sell", 5, 100, ago(30))
        assert p.one(ME)["dividends"] == pytest.approx(5 * 4 + 15 * 2.5), "of the shares still held; one payout reported twice counts once"
    finally:
        loft.db.x("DELETE FROM events WHERE key LIKE 'test|%'")


def test_owned_already_without_dates(p):
    p.hold(MAYA, ME, 12, 340.5, "from my old account")
    h = p.one(ME)
    assert h["quantity"] == 12 and h["average"] == 340.5 and h["since"] is None and h["trades"][0]["date"] is None
    assert p.hold(BOT, ME, 15, 350)["quantity"] == 15 and len(p.trades(ME)) == 1, "said again, it replaces"
    assert p.hold(MAYA, ME, 0) is None and ME not in p.held()
    with pytest.raises(NotFound):
        p.drop(MAYA, ME)


def test_every_change_can_be_taken_back(p, loft):
    last = lambda: loft.activity(1)[0]  # noqa: E731
    p.record(MAYA, ME, "buy", 10, 100, ago(30))
    a = last()
    assert a["can_undo"] and a["text"] == "wrote down buying 10 Tamra Copper at 100.00"
    n = p.trades(ME)[0]["n"]
    p.edit(MAYA, n, quantity=12, price=90)
    assert p.one(ME)["quantity"] == 12
    loft.undo(MAYA, last()["id"])
    assert p.one(ME)["quantity"] == 10 and p.trades(ME)[0]["n"] == n
    p.record(MAYA, ME, "sell", 10, 100, ago(3))
    with pytest.raises(Invalid):
        loft.undo(MAYA, a["id"])                       # the sale would have nothing to sell
    assert len(p.trades(ME)) == 2
    p.drop(MAYA, ME)
    loft.undo(MAYA, last()["id"])
    assert len(p.trades(ME)) == 2


def test_fair_comparison_with_the_index(p, loft):
    m = loft.m
    b = m.bars(ME, "10y", refresh=False)
    ix = {x["d"]: x["c"] for x in m.bars("IDX:NIFTY50", "10y", refresh=False)}
    d = b[-200]["d"]
    p.record(MAYA, ME, "buy", 10, b[-200]["c"], d)
    x = p.one(ME)["beside"]
    assert x["since"] == d and x["yours_pct"] == pytest.approx((m.quote(ME)["price"] / b[-200]["c"] - 1) * 100, abs=.06) and x["market_pct"] == pytest.approx((m.quote("IDX:NIFTY50")["price"] / ix[d] - 1) * 100, abs=.06)
    h, t = p.history(), p.look()["total"]
    assert h["points"][-1][1] == pytest.approx(t["value"], rel=1e-4) and h["points"][-1][2] == pytest.approx(t["invested"], rel=1e-4)
    assert [x[0] for x in h["points"]] == sorted({x[0] for x in h["points"]})


def test_holdings_are_followed_like_a_list(p, loft):
    assert ME in p.held() or ME not in loft.followed() or loft.db.val("SELECT 1 FROM list_items WHERE id=?", (ME,))
    i = "NSE:VAYUNA"
    assert i not in loft.followed()
    p.hold(MAYA, i, 3, 2000)
    assert i in loft.followed() and i not in loft.followed(1)
    w = loft.watches.create(MAYA, "trend", ["portfolio"], {"to": ["down"]})
    assert w["target_names"] == ["What I own"] and set(loft.watches.ids_of(loft.db.one("SELECT * FROM watches WHERE id=?", (w["id"],)))) == set(p.held())
    loft.watches.remove(MAYA, w["id"])
    assert loft.today(0, mark=False)["portfolio"]["count"] == len(p.held()) and loft.stock(i)["holding"]["quantity"] == 3


KITE = '''"Instrument","Qty.","Avg. cost","LTP","Invested","Cur. val","P&L","Net chg.","Day chg."
"TAMRA",25,"400.50",412,10012.5,10300,287.5,2.87,0
"VAYUNA-BE",4,"2,100.00",2140,8400,8560,160,1.9,0
"NOSUCHTHING",4,"10",10,40,40,0,0,0
"SUVARNA",60,%s,2875,1,1,1,1,1'''


def kite(p):
    return KITE % p.one("NSE:SUVARNA")["average"]


GROWW = "Name\tAsha\nHoldings statement for stocks as on 24-12-2026\n\nStock Name\tISIN\tQuantity\tAverage buy price\tBuy value\tClosing price\nTamra Copper\tINE000000000\t25\t400.5\t10012.5\t412\nTotal\t\t25\t\t10012.5\t"
BOOK = "symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id\nTAMRA,,2026-03-02,NSE,EQ,EQ,buy,false,6,300,1\nTAMRA,,2026-03-02,NSE,EQ,EQ,buy,false,4,310,2\nTAMRA,,2026-06-01,NSE,EQ,EQ,sell,false,5,350,3"


def test_a_brokers_file_is_understood_and_nothing_is_saved_before_yes(p):
    KITE = kite(p)
    d = p.bring_in(MAYA, KITE)
    assert [(x["symbol"], x["state"]) for x in d["rows"]] == [("TAMRA", "new"), ("VAYUNA", "new"), ("", "problem"), ("SUVARNA", "same")] and d["saved"] == 0 and ME not in p.held()
    assert d["rows"][1]["price"] == 2100 and "No stock" in d["rows"][2]["note"]
    assert p.bring_in(MAYA, KITE, save=True)["saved"] == 2 and p.one(ME)["average"] == 400.5
    again = p.bring_in(MAYA, KITE.replace("25,", "30,"))
    assert again["rows"][0]["state"] == "differs" and again["rows"][0]["note"] == "Here it is 25 at 400.50" and again["new"] == 0
    with pytest.raises(Invalid, match="nothing new"):
        p.bring_in(MAYA, KITE.replace("25,", "30,"), save=True)
    assert p.bring_in(MAYA, KITE.replace("25,", "30,"), save=True, replace=True)["saved"] == 1 and p.one(ME)["quantity"] == 30
    p.loft.undo(MAYA, p.loft.activity(1)[0]["id"])
    assert p.one(ME)["quantity"] == 25
    assert [x["symbol"] for x in p.bring_in(MAYA, GROWW)["rows"]] == ["TAMRA"]


def test_a_trade_book_keeps_its_dates(p):
    d = p.bring_in(MAYA, BOOK, save=True)
    assert d["kind"] == "trades" and d["saved"] == 2, "two fills of one day are one purchase"
    h = p.one(ME)
    assert h["quantity"] == 5 and h["average"] == 304 and h["since"] == "2026-03-02"
    assert p.bring_in(MAYA, BOOK)["same"] == 2
    with pytest.raises(Invalid, match="can't have been sold"):
        p.bring_in(MAYA, BOOK.replace("TAMRA", "VAYUNA").replace("sell,false,5", "sell,false,50"), save=True)
    assert "NSE:VAYUNA" not in p.held()


@pytest.mark.parametrize(("text", "want"), [
    ("HAL 10 4200", ("HAL", 10, 4200, None)), ("10 HAL @ 4,200.50", ("HAL", 10, 4200.5, None)), ("Tata Motors, 25, 612.5, 2025-03-14", ("Tata Motors", 25, 612.5, "2025-03-14")), ("HAL,10,420", ("HAL", 10, 420, None)),
    ("10 shares of Bank of India at ₹1,05,000", ("Bank of India", 10, 105000, None)), ("M&M 5 2,950", ("M&M", 5, 2950, None)), ("bought 3M India 2 35,000 14/03/2025", ("3M India", 2, 35000, "2025-03-14")), ("360 ONE 10 1000", ("360 ONE", 10, 1000, None)),
    ("BEL, 1,000, 210", ("BEL", 1000, 210, None)), ("NVDA 1.5 $180.20", ("NVDA", 1.5, 180.2, None)), ("BAJAJ-AUTO 2 Rs. 9000", ("BAJAJ-AUTO", 2, 9000, None))])
def test_plain_lines(text, want):
    x = sheets.line(text)
    assert (x["name"], x["qty"], x["price"], x["date"]) == want


def test_an_excel_file():
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    head = ["Symbol", "ISIN", "Sector", "Quantity Available", "Quantity Discrepant", "Quantity Long Term", "Quantity Pledged (Margin)", "Quantity Pledged (Loan)", "Average Price", "Previous Closing Price"]
    row = lambda k, cells: f'<row r="{k}">' + "".join(f'<c r="{chr(66 + j)}{k}" t="s"><v>{c}</v></c>' if isinstance(c, int) else f'<c r="{chr(66 + j)}{k}"><v>{c}</v></c>' for j, c in enumerate(cells)) + "</row>"  # noqa: E731
    words = head + ["TAMRA", "INE000A00001", "Metals"]
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>" + "".join(f"<si><t>{w}</t></si>" for w in words) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>" + row(15, list(range(10))) + row(16, [10, 11, 12, "20", "0", "15", "5", "0", "401.25", "412"]) + "</sheetData></worksheet>")
    d = sheets.read(file=b.getvalue())
    assert d["kind"] == "holdings" and [(x["name"], x["qty"], x["price"]) for x in d["rows"]] == [("TAMRA", 25, 401.25)], "pledged shares are still owned"
    for bad in (b"PK\x03\x04nonsense", b"\xd0\xcf\x11\xe0old", b""):
        with pytest.raises(Invalid):
            sheets.read(file=bad)


def test_over_http_and_with_an_agents_key(p, client, keys, mcp):
    r = client.post("/api/v1/portfolio/trades", json={"stock": "TAMRA", "side": "buy", "quantity": 4, "price": 400, "date": ago(9)}, headers=H)
    assert r.status_code == 200 and r.json()["holding"]["quantity"] == 4
    n = client.get("/api/v1/portfolio/trades?stock=TAMRA").json()["trades"][0]["n"]
    assert client.patch(f"/api/v1/portfolio/trades/{n}", json={"price": 390}, headers=H).json()["trade"]["price"] == 390
    assert client.put("/api/v1/portfolio/holdings", json={"stock": "TAMRA", "quantity": 8, "average_price": 380}, headers=H).json()["holding"]["quantity"] == 8
    f = base64.b64encode(kite(p).encode()).decode()
    assert client.post("/api/v1/portfolio/import", json={"file": f"data:text/csv;base64,{f}"}, headers=H).json()["differs"] == 1
    assert client.post("/api/v1/portfolio/import", json={"file": "not base64!"}, headers=H).status_code == 400
    assert client.delete("/api/v1/portfolio/holdings/NSE:TAMRA", headers=H).status_code == 200
    d = client.get("/api/v1/portfolio").json()
    assert d["total"]["count"] == len(d["holdings"]) and len(client.get("/api/v1/portfolio/history").json()["points"]) > 100
    read = {"Authorization": f"Bearer {keys['read']}"}
    client.cookies, jar = {}, client.cookies
    try:
        assert client.get("/api/v1/portfolio").status_code == 401 and client.get("/api/v1/portfolio", headers=read).status_code == 200
        assert client.post("/api/v1/portfolio/trades", json={"stock": "TAMRA", "quantity": 4, "price": 400}, headers=read).status_code == 403
    finally:
        client.cookies = jar
    call = lambda name, scope="full", **a: mcp("tools/call", {"name": name, "arguments": a}, scope)  # noqa: E731
    assert {"portfolio", "portfolio_trades"} <= {t["name"] for t in mcp("tools/list", scope="read")["tools"]} and not {"record_trade", "set_holding", "import_holdings", "edit_trade", "remove_trade"} & {t["name"] for t in mcp("tools/list", scope="read")["tools"]}
    got = json.loads(call("import_holdings", text="TAMRA 10 400\nTAMRA 5 1")["content"][0]["text"])
    assert got["new"] == 1 and got["problems"] == 1 and got["saved"] == 0
    assert json.loads(call("record_trade", stock="TAMRA", side="buy", quantity=3, price=410)["content"][0]["text"])["quantity"] == 3
    d = json.loads(call("portfolio")["content"][0]["text"])
    assert next(h for h in d["holdings"] if h["symbol"] == "TAMRA")["quantity"] == 3 and len(json.dumps(d)) < 20_000
    assert "wrote down buying 3 Tamra Copper" in p.loft.activity(1)[0]["text"]
    assert call("record_trade", stock="TAMRA", side="sell", quantity=30, price=410)["isError"]


def test_the_daily_note_has_it(p, loft):
    from tradeloft_server.engine import Engine, grouped
    assert [grouped(v, "INR") for v in (999, 1234, 1234567, 123456789)] == ["999", "1,234", "12,34,567", "12,34,56,789"] and grouped(1234567, "USD") == "1,234,567"
    t = Engine.owned(loft.today(0, mark=False)["portfolio"])
    assert t.startswith("₹") and "Against what you paid" in t and "--" not in t
