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
