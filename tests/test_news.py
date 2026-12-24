import time

import pytest

from tradeloft_server.db import Invalid
from tradeloft_server.news import headline, junk, parse_feed, public_host

from .conftest import MAYA

RSS = """<rss><channel><item><title>Tejora wins &lt;b&gt;big&lt;/b&gt; order</title><link>https://example.com/a</link><pubDate>Thu, 24 Dec 2026 04:00:00 GMT</pubDate><description>One &amp; two</description></item></channel></rss>"""


def test_feed_is_read_as_text():
    x = parse_feed(RSS)[0]
    assert x["title"] == "Tejora wins big order" and x["url"] == "https://example.com/a"


@pytest.mark.parametrize("bad", ["", "not xml", "<rss><channel>", '<!DOCTYPE x [<!ENTITY a "b"><!ENTITY c "&a;&a;">]><rss><channel><item><title>&c;</title></item></channel></rss>'])
def test_broken_or_hostile_feeds_do_no_harm(bad):
    try:
        assert len(parse_feed(bad)) <= 1
    except Exception as e:
        assert type(e).__name__ in ("SourceError", "ParseError", "Invalid")


def test_the_same_story_counts_once(loft):
    t = "Savari Two Wheelers recalls 40,000 scooters over a brake hose"
    a = loft.news.add({"title": t, "url": "https://example.com/1", "at": time.time()}, "One Paper")
    b = loft.news.add({"title": "Savari Two Wheelers recalls 40,000 scooters over brake hose", "url": "https://example.org/2", "at": time.time()}, "Other Paper")
    rows = [x for x in loft.news.list(["NSE:SAVARI"], limit=20) if "brake hose" in x["title"]]
    assert a and b != a and len(rows) == 1 and rows[0]["copies"] >= 1
    assert any(s["id"] == "NSE:SAVARI" for s in rows[0]["about"])


def test_feeds_stay_on_the_public_internet(loft):
    assert not any(public_host(h) for h in ("127.0.0.1", "localhost", "10.0.0.4", "192.168.1.2", "169.254.169.254", "100.64.0.1", "::1"))
    with pytest.raises(Invalid):
        loft.news.add_feed(MAYA, "Inside", "http://127.0.0.1:8720/feed", "IN")


def test_adverts_and_pages_are_not_news():
    for t in ("HVAC Technician at Equinox Gold", "Senior Environmental Engineer - Air Quality at Freeport-McMoRan", "Paste Fill Operator at Gold Fields",
              "ORAV.NS", "TAG: DoubleLine", "Reliance Industries Limited (RIGD.IL) Analyst Insights, Price Targets & Recommendations", "Zerodha CASE Gold ETF"):
        assert junk(t), t
    for t in ("Nevada King extends gold mineralization at Atlanta", "National Fertilizers gets board approval for ₹10,382 crore urea plant at Nangal, Punjab", "Ricado Martinez named credit analyst at CTB",
              "ADNOC, TAQA Achieve First Water at Treatment Plant", "OPEC+ Oil Producers Set to Keep Output Targets Steady at Sunday Meeting", "Gold may rise", "Lead Prices Rise at Shanghai Exchange as Stocks Fall"):
        assert not junk(t), t
    assert headline("Brent above $93 - Moneycontrol.com", "Moneycontrol.com") == "Brent above $93" and headline("Oil - what next", "Mint") == "Oil - what next"


def test_a_question_is_neither_good_nor_bad(loft):
    n = loft.news.add({"title": "Missed the run in Tejora? What early buyers saw as shares fall", "url": "https://example.com/q", "at": time.time()}, "Tradewind")
    assert loft.db.val("SELECT lean FROM news WHERE n=?", (n,)) == 0


def test_a_bank_with_a_common_name_is_not_every_bank(loft, monkeypatch):
    real = {"NSE:CENTRALBK": "Central Bank of India", "NSE:BANKINDIA": "Bank of India", "NSE:LICI": "Life Insurance Corporation Of India", "NSE:MOTILALOFS": "Motilal Oswal Financial Services"}
    q = loft.db.q
    monkeypatch.setattr(loft.db, "q", lambda sql, *a: q(sql, *a) + ([{"id": i, "name": n, "norm": n.lower(), "symbol": i[4:], "groups": '["x"]', "market": "IN"} for i, n in real.items()] if sql.startswith("SELECT id,name,norm,symbol") else []))
    monkeypatch.setattr(loft.news, "_names", None)
    about = lambda t, s="": {i for i, _ in loft.news.about(t, s) if i.startswith("NSE:")}  # noqa: E731
    try:
        assert not about("European Central Bank holds rates", "The central bank said prices are rising") and not about("RBI tightens rules", "The Reserve Bank of India (Governance) Directions")
        assert not about("Life insurance premiums rise") and not about("Stocks to buy: SBI Securities picks two")
        assert about("Central Bank of India cuts deposit rates") == {"NSE:CENTRALBK"} and about("Bank of India launches a deposit") == {"NSE:BANKINDIA"}
        assert about("LIC profit rises 9%") == {"NSE:LICI"} and about("SBI to raise ₹10,000 crore") == {"NSE:SBIN"}
        assert about("Motilal Oswal sees 20% upside in Savari Two Wheelers") == about("Savari Two Wheelers: what Motilal Oswal thinks") == {"NSE:SAVARI"} and "NSE:MOTILALOFS" not in about("Paint stocks: Motilal Oswal picks two")
        assert about("Motilal Oswal profit jumps 30%") == {"NSE:MOTILALOFS"}
    finally:
        loft.news._names = None


class Ollama:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def post(self, url, json):
        self.asked.append(json)
        said = self.answers.pop(0)
        return type("R", (), {"raise_for_status": lambda s: None, "json": lambda s: {"response": said}})()


def reader(*answers):
    from tradeloft_server.ai import AI
    from tradeloft_server.config import Settings
    o = Ollama(*answers)
    return AI(Settings(), o), o


def test_the_local_model_answers_in_words_and_code_makes_the_mark():
    ai, o = reader('{"event":"price","why":"Gold fell 35% this year","way":"down","big":true}', '{"event":"rates","why":"The rupee fell","way":"up"}', '{"event":"order","why":"It won an order of 900 crore","way":"good"}', '{"way":["x"]}', "no idea")
    assert ai.read_story("Gold falls 35% this year", "", ["Gold"], price=True) | {"by": ""} == {"event": "price", "lean": -2, "why": "Gold fell 35% this year", "by": ""}
    assert ai.read_story("Rupee slips", "", ["US dollar in rupees"], price=True)["lean"] == 1
    got = ai.read_story("Tejora wins an order", "", ["Tejora"])
    assert got["lean"] == 1 and got["why"] == ""      # 900 isn't in the text
    assert ai.read_story("Tejora", "", ["Tejora"])["lean"] == 0 and ai.read_story("Tejora", "", [])["lean"] == 0
    gold, rupee, firm = (x["prompt"] for x in o.asked[:3])
    assert "price of Gold" in gold and "one US dollar costs in rupees" in rupee and "owners of Tejora" in firm
    assert all(x["think"] is False for x in o.asked)   # a thinking model would spend its words before the answer


def test_the_company_in_the_headline_comes_first(loft, monkeypatch):
    ai, o = reader('{"event":"order","why":"A radar order from the coast guard","way":"good"}')
    monkeypatch.setattr(loft.news, "ai", ai)
    n = loft.news.add({"title": "Tejora Defence Systems wins a radar order", "summary": "Rivals such as Savari Two Wheelers were not in the race", "url": "https://example.com/first", "at": time.time()}, "Tradewind")
    r = loft.db.one("SELECT * FROM news WHERE n=?", (n,))
    assert loft.news.read_one(r) and "owners of Tejora Defence Systems" in o.asked[0]["prompt"]
    assert loft.db.val("SELECT lean FROM news WHERE n=?", (n,)) == 1 and loft.db.val("SELECT read_by FROM news WHERE n=?", (n,)) == ai.model
