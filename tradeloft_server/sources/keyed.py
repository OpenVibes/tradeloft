"""Providers that need a key. The user adds keys in Settings → Data sources; nothing here runs without one.

Each function takes (net, key, …) and returns plain dicts, or raises SourceError with a text that is safe to show."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from urllib.parse import quote

from .net import Net, SourceError

Quote = dict[str, Any]


def _f(v: Any) -> float | None:
    try:
        return float(v) if v not in (None, "", "None") else None
    except (TypeError, ValueError):
        return None


def _need(v: Any, who: str) -> Any:
    if not v:
        raise SourceError(f"{who}: an empty answer (is the key right?)")
    return v


# ---------------------------------------------------------------- prices

def upstox(net: Net, key: str, keys: list[str]) -> dict[str, Quote]:
    """Real-time NSE prices. `keys` are Upstox instrument keys (NSE_EQ|<ISIN>), at most 500."""
    d = net.json("upstox", "https://api.upstox.com/v3/market-quote/ltp?instrument_key=" + quote(",".join(keys)),
                 headers={"Authorization": f"Bearer {key}", "Accept": "application/json"}, secrets=(key,))
    now = datetime.now(timezone.utc).timestamp()
    return {v.get("instrument_token") or k: {"price": _f(v.get("last_price")), "prev": _f(v.get("cp")), "volume": _f(v.get("volume")), "at": now}
            for k, v in (d.get("data") or {}).items() if _f(v.get("last_price"))}


def kite(net: Net, key: str, keys: list[str]) -> dict[str, Quote]:
    """Real-time NSE prices from Kite Connect. `key` is 'api_key:access_token' (the token changes every morning)."""
    d = net.json("kite", "https://api.kite.trade/quote?" + "&".join("i=" + quote(k) for k in keys[:250]),
                 headers={"X-Kite-Version": "3", "Authorization": f"token {key}"}, secrets=(key, key.split(":")[-1]))
    now = datetime.now(timezone.utc).timestamp()
    return {k: {"price": _f(v.get("last_price")), "prev": _f((v.get("ohlc") or {}).get("close")), "open": _f((v.get("ohlc") or {}).get("open")),
                "high": _f((v.get("ohlc") or {}).get("high")), "low": _f((v.get("ohlc") or {}).get("low")), "volume": _f(v.get("volume")), "at": now}
            for k, v in (d.get("data") or {}).items()}


def finnhub_quote(net: Net, key: str, symbol: str) -> Quote:
    d = net.json("finnhub", f"https://finnhub.io/api/v1/quote?symbol={quote(symbol)}", headers={"X-Finnhub-Token": key}, secrets=(key,))
    if not d.get("c"):
        raise SourceError(f"Finnhub has no price for {symbol}")
    return {"price": _f(d["c"]), "prev": _f(d.get("pc")), "open": _f(d.get("o")), "high": _f(d.get("h")), "low": _f(d.get("l")), "at": float(d.get("t") or 0)}


def twelvedata(net: Net, key: str, symbols: list[str]) -> dict[str, Quote]:
    d = net.json("twelvedata", "https://api.twelvedata.com/quote?symbol=" + quote(",".join(symbols[:8])),
                 headers={"Authorization": f"apikey {key}"}, secrets=(key,))
    if d.get("status") == "error":
        raise SourceError(f"Twelve Data: {str(d.get('message'))[:120]}")
    many = d if len(symbols) > 1 else {symbols[0]: d}
    return {s: {"price": _f(v.get("close")), "prev": _f(v.get("previous_close")), "open": _f(v.get("open")), "high": _f(v.get("high")),
                "low": _f(v.get("low")), "volume": _f(v.get("volume")), "at": float(v.get("timestamp") or 0)}
            for s, v in many.items() if isinstance(v, dict) and _f(v.get("close"))}


def tiingo(net: Net, key: str, symbols: list[str]) -> dict[str, Quote]:
    d = net.json("tiingo", "https://api.tiingo.com/iex/?tickers=" + quote(",".join(symbols[:100])),
                 headers={"Authorization": f"Token {key}"}, secrets=(key,))
    now = datetime.now(timezone.utc).timestamp()
    return {v["ticker"].upper(): {"price": _f(v.get("last") or v.get("tngoLast")), "prev": _f(v.get("prevClose")), "open": _f(v.get("open")),
                                  "high": _f(v.get("high")), "low": _f(v.get("low")), "volume": _f(v.get("volume")), "at": now}
            for v in d or [] if _f(v.get("last") or v.get("tngoLast"))}


def polygon(net: Net, key: str, symbol: str) -> Quote:
    d = net.json("polygon", f"https://api.polygon.io/v2/aggs/ticker/{quote(symbol)}/prev?adjusted=true", headers={"Authorization": f"Bearer {key}"}, secrets=(key,))
    r = _need(d.get("results"), "Polygon")[0]
    return {"price": _f(r.get("c")), "open": _f(r.get("o")), "high": _f(r.get("h")), "low": _f(r.get("l")), "volume": _f(r.get("v")), "at": float(r.get("t") or 0) / 1000}


# ---------------------------------------------------------------- company figures and the economy

def fmp_ratios(net: Net, key: str, symbol: str) -> dict[str, Any]:
    d = net.json("fmp", f"https://financialmodelingprep.com/stable/ratios-ttm?symbol={quote(symbol)}&apikey={quote(key)}", secrets=(key,))
    return _need(d, "Financial Modeling Prep")[0] if isinstance(d, list) else d


def alpha_overview(net: Net, key: str, symbol: str) -> dict[str, Any]:
    d = net.json("alphavantage", f"https://www.alphavantage.co/query?function=OVERVIEW&symbol={quote(symbol)}&apikey={quote(key)}", secrets=(key,))
    if "Symbol" not in d:
        raise SourceError("Alpha Vantage: " + str(d.get("Information") or d.get("Note") or "no figures for this symbol")[:140].replace(key, "•••"))
    return d


def fred(net: Net, key: str, series: str, limit: int = 60) -> list[dict[str, Any]]:
    d = net.json("fred", f"https://api.stlouisfed.org/fred/series/observations?series_id={quote(series)}&api_key={quote(key)}&file_type=json&sort_order=desc&limit={limit}", secrets=(key,))
    return [{"d": o["date"], "value": _f(o["value"])} for o in d.get("observations") or [] if _f(o.get("value")) is not None]


def eia(net: Net, key: str, series: str = "PET.WCESTUS1.W") -> list[dict[str, Any]]:
    d = net.json("eia", f"https://api.eia.gov/v2/seriesid/{quote(series)}?api_key={quote(key)}", secrets=(key,))
    return [{"d": o.get("period"), "value": _f(o.get("value"))} for o in ((d.get("response") or {}).get("data") or [])[:60]]


# ---------------------------------------------------------------- news and search

def _news(title: str, url: str, source: str, at: str | float | None, summary: str = "", **more: Any) -> dict[str, Any]:
    return {"title": title or "", "url": url or "", "source": source or "", "at": at, "summary": summary or "", **more}


def finnhub_news(net: Net, key: str, symbol: str, days: int = 5) -> list[dict[str, Any]]:
    to = datetime.now(timezone.utc).date()
    d = net.json("finnhub", f"https://finnhub.io/api/v1/company-news?symbol={quote(symbol)}&from={to - timedelta(days=days)}&to={to}", headers={"X-Finnhub-Token": key}, secrets=(key,))
    return [_news(x.get("headline"), x.get("url"), x.get("source"), float(x.get("datetime") or 0), x.get("summary")) for x in (d or [])[:40]]


def marketaux(net: Net, key: str, words: str = "", symbols: str = "", countries: str = "in") -> list[dict[str, Any]]:
    q = f"&search={quote(words)}" if words else f"&symbols={quote(symbols)}" if symbols else f"&countries={quote(countries)}"
    d = net.json("marketaux", f"https://api.marketaux.com/v1/news/all?language=en&filter_entities=true&limit=20{q}&api_token={quote(key)}", secrets=(key,))
    return [_news(x.get("title"), x.get("url"), x.get("source"), x.get("published_at"), x.get("description")) for x in d.get("data") or []]


def tavily(net: Net, key: str, words: str, n: int = 8, news: bool = True) -> list[dict[str, Any]]:
    d = net.json("tavily", "https://api.tavily.com/search", method="POST", headers={"Authorization": f"Bearer {key}"}, secrets=(key,),
                 json={"query": words, "max_results": n, "topic": "news" if news else "general"})
    return [_news(x.get("title"), x.get("url"), "", x.get("published_date"), x.get("content")) for x in d.get("results") or []]


def brave(net: Net, key: str, words: str, n: int = 8, news: bool = True) -> list[dict[str, Any]]:
    kind = "news" if news else "web"
    d = net.json("brave", f"https://api.search.brave.com/res/v1/{kind}/search?q={quote(words)}&count={n}", headers={"X-Subscription-Token": key}, secrets=(key,))
    rows = d.get("results") or (d.get("web") or {}).get("results") or []
    return [_news(x.get("title"), x.get("url"), (x.get("meta_url") or {}).get("hostname", ""), x.get("page_age"), x.get("description")) for x in rows]


def exa(net: Net, key: str, words: str, n: int = 8, news: bool = True) -> list[dict[str, Any]]:
    d = net.json("exa", "https://api.exa.ai/search", method="POST", headers={"x-api-key": key}, secrets=(key,),
                 json={"query": words, "numResults": n, **({"category": "news"} if news else {}), "contents": {"highlights": True}})
    return [_news(x.get("title"), x.get("url"), "", x.get("publishedDate"), " ".join(x.get("highlights") or [])[:600]) for x in d.get("results") or []]


# ---------------------------------------------------------------- the shelf in Settings

def _try(fn: Callable[[Net, str], Any]) -> Callable[[Net, str], Any]:
    return fn


CATALOG: list[dict[str, Any]] = [
    {"id": "nse", "name": "NSE India", "gives": ["Indian prices", "Daily history"], "keyless": True,
     "about": "The exchange's own free data service. Live prices 1 to 3 minutes behind, five years of daily data. For personal, non-commercial use.", "url": "https://www.nseindia.in/"},
    {"id": "nse_files", "name": "NSE files and filings", "gives": ["Company filings", "Stock lists", "Price bands"], "keyless": True,
     "about": "Files and feeds the exchange publishes for download: announcements, results, dividends, index members.", "url": "https://nsearchives.nseindia.com/"},
    {"id": "yahoo", "name": "Yahoo Finance", "gives": ["Long history", "US stocks", "Commodities", "Company figures"], "keyless": True,
     "about": "Unofficial and delayed. Fills everything the exchange doesn't cover.", "url": "https://finance.yahoo.com/"},
    {"id": "rss", "name": "Newspapers and wires", "gives": ["News"], "keyless": True,
     "about": "The feeds listed below, read every few minutes.", "url": ""},
    {"id": "gnews", "name": "Google News", "gives": ["News about one stock"], "keyless": True, "about": "One search per stock you follow.", "url": "https://news.google.com/"},
    {"id": "upstox", "name": "Upstox", "gives": ["Real-time Indian prices"], "field": "Analytics token", "free": True, "best": "India",
     "about": "The best free way to real-time NSE prices. The read-only Analytics Token lasts a year and can't place orders. Needs an Upstox account.",
     "url": "https://account.upstox.com/developer/apps", "test": _try(lambda n, k: _need(upstox(n, k, ["NSE_EQ|INE002A01018"]), "Upstox"))},
    {"id": "kite", "name": "Zerodha Kite Connect", "gives": ["Real-time Indian prices"], "field": "api_key:access_token", "free": False,
     "about": "Real-time prices for ₹500 a month. The access token has to be renewed every morning.", "url": "https://developers.kite.trade/",
     "test": _try(lambda n, k: _need(kite(n, k, ["NSE:RELIANCE"]), "Kite"))},
    {"id": "finnhub", "name": "Finnhub", "gives": ["Real-time US prices", "US company news"], "field": "API key", "free": True, "best": "US",
     "about": "60 calls a minute for free.", "url": "https://finnhub.io/dashboard", "test": _try(lambda n, k: finnhub_quote(n, k, "AAPL"))},
    {"id": "twelvedata", "name": "Twelve Data", "gives": ["US prices", "Currencies", "Metals"], "field": "API key", "free": True,
     "about": "800 calls a day for free.", "url": "https://twelvedata.com/account/api-keys", "test": _try(lambda n, k: _need(twelvedata(n, k, ["AAPL"]), "Twelve Data"))},
    {"id": "tiingo", "name": "Tiingo", "gives": ["US prices"], "field": "API token", "free": True, "about": "50 symbols an hour for free.",
     "url": "https://www.tiingo.com/account/api/token", "test": _try(lambda n, k: _need(tiingo(n, k, ["AAPL"]), "Tiingo"))},
    {"id": "polygon", "name": "Polygon (Massive)", "gives": ["US end-of-day prices"], "field": "API key", "free": True, "about": "5 calls a minute for free.",
     "url": "https://polygon.io/dashboard/keys", "test": _try(lambda n, k: polygon(n, k, "AAPL"))},
    {"id": "fmp", "name": "Financial Modeling Prep", "gives": ["Company ratios"], "field": "API key", "free": True, "about": "250 calls a day for free, mostly US companies.",
     "url": "https://site.financialmodelingprep.com/developer/docs/dashboard", "test": _try(lambda n, k: fmp_ratios(n, k, "AAPL"))},
    {"id": "alphavantage", "name": "Alpha Vantage", "gives": ["Company overview"], "field": "API key", "free": True, "about": "25 calls a day for free.",
     "url": "https://www.alphavantage.co/support/#api-key", "test": _try(lambda n, k: alpha_overview(n, k, "IBM"))},
    {"id": "fred", "name": "FRED", "gives": ["US rates and inflation"], "field": "API key", "free": True, "about": "The St. Louis Fed's database, free.",
     "url": "https://fredaccount.stlouisfed.org/apikeys", "test": _try(lambda n, k: _need(fred(n, k, "DGS10", 3), "FRED"))},
    {"id": "eia", "name": "US Energy Information", "gives": ["Weekly oil stocks"], "field": "API key", "free": True, "about": "US crude stocks every Wednesday, free.",
     "url": "https://www.eia.gov/opendata/register.php", "test": _try(lambda n, k: _need(eia(n, k), "EIA"))},
    {"id": "marketaux", "name": "Marketaux", "gives": ["News about one stock"], "field": "API token", "free": True, "about": "100 calls a day for free, covers India.",
     "url": "https://www.marketaux.com/account/dashboard", "test": _try(lambda n, k: _need(marketaux(n, k), "Marketaux"))},
    {"id": "tavily", "name": "Tavily", "gives": ["Web search for agents"], "field": "API key", "free": True, "best": "Search", "about": "1,000 searches a month for free.",
     "url": "https://app.tavily.com/home", "test": _try(lambda n, k: _need(tavily(n, k, "Nifty 50 today", 2), "Tavily"))},
    {"id": "brave", "name": "Brave Search", "gives": ["Web search for agents"], "field": "Subscription token", "free": True, "about": "Its own index, good for recent news.",
     "url": "https://api-dashboard.search.brave.com/app/keys", "test": _try(lambda n, k: _need(brave(n, k, "Nifty 50 today", 2), "Brave"))},
    {"id": "exa", "name": "Exa", "gives": ["Web search for agents"], "field": "API key", "free": True, "about": "Finds long reads and company pages by meaning.",
     "url": "https://dashboard.exa.ai/api-keys", "test": _try(lambda n, k: _need(exa(n, k, "Nifty 50 outlook", 2), "Exa"))},
]
BY_ID = {p["id"]: p for p in CATALOG}
