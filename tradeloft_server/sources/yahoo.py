"""Yahoo Finance's public chart service: long histories for Indian and US stocks, indices, commodities and currencies, and
company figures. Unofficial, keyless, delayed; every number from here says so."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from .net import Net, SourceError

HOSTS = ("https://query2.finance.yahoo.com", "https://query1.finance.yahoo.com")
FY = ("OperatingRevenue", "NetIncomeCommonStockholders", "OperatingIncome", "PretaxIncome", "TaxProvision", "InterestExpense", "FreeCashFlow",
      "OperatingCashFlow", "CapitalExpenditure", "TotalDebt", "CashAndCashEquivalents", "StockholdersEquity", "TotalAssets", "CurrentLiabilities",
      "CurrentAssets", "OrdinarySharesNumber", "CommonStock", "CashDividendsPaid", "NetIncome")
Q = ("OperatingRevenue", "NetIncome", "NetIncomeCommonStockholders", "OperatingIncome", "PretaxIncome", "OrdinarySharesNumber", "CommonStock", "PeRatio", "PbRatio")


class Yahoo:
    def __init__(self, net: Net) -> None:
        self.net = net

    def _json(self, path: str) -> Any:
        err: SourceError | None = None
        for h in HOSTS:
            try:
                return self.net.json("yahoo", h + path, tries=1)
            except SourceError as e:
                err = e
        raise err or SourceError("Yahoo: no answer")

    def chart(self, symbol: str, rng: str = "2y", interval: str = "1d") -> dict[str, Any]:
        """Bars oldest first. c is split-adjusted; tr also counts dividends. `day` is the exchange's own date."""
        doc = self._json(f"/v8/finance/chart/{quote(symbol, safe='.-')}?range={rng}&interval={interval}&events=div%2Csplits")
        return parse_chart(doc, symbol, interval)

    def spark(self, symbols: list[str]) -> dict[str, dict[str, Any]]:
        """Latest price and previous close for many symbols at once."""
        out: dict[str, dict[str, Any]] = {}
        for k in range(0, len(symbols), 20):
            part = symbols[k:k + 20]
            doc = self._json("/v7/finance/spark?symbols=" + ",".join(quote(s, safe=".-") for s in part) + "&range=1d&interval=5m")
            for item in ((doc.get("spark") or {}).get("result") or []):
                m = ((item.get("response") or [{}])[0] or {}).get("meta") or {}
                p = m.get("regularMarketPrice")
                if p:
                    out[item.get("symbol") or ""] = {"price": float(p), "prev": m.get("chartPreviousClose") or m.get("previousClose"),
                                                     "at": float(m.get("regularMarketTime") or 0), "high": m.get("regularMarketDayHigh"),
                                                     "low": m.get("regularMarketDayLow"), "volume": m.get("regularMarketVolume")}
        return out

    def search(self, text: str, count: int = 8, news: int = 0) -> dict[str, Any]:
        d = self._json(f"/v1/finance/search?q={quote(text)}&quotesCount={count}&newsCount={news}&enableFuzzyQuery=false")
        return {"quotes": [q for q in d.get("quotes") or [] if q.get("symbol")], "news": d.get("news") or []}

    def figures(self, symbol: str) -> list[dict[str, Any]]:
        """[{metric, span: FY|Q, period, value, currency}] for one company."""
        kinds = [f"annual{k}" for k in FY] + [f"quarterly{k}" for k in Q]
        start = int((datetime.now(timezone.utc) - timedelta(days=365 * 6)).timestamp())
        end = int(datetime.now(timezone.utc).timestamp()) + 86400
        out = []
        for k in range(0, len(kinds), 18):
            doc = self._json(f"/ws/fundamentals-timeseries/v1/finance/timeseries/{quote(symbol, safe='.-')}?symbol={quote(symbol, safe='.-')}"
                             f"&type={','.join(kinds[k:k + 18])}&period1={start}&period2={end}")
            for r in ((doc.get("timeseries") or {}).get("result") or []):
                name = ((r.get("meta") or {}).get("type") or [""])[0]
                for head, span in (("annual", "FY"), ("quarterly", "Q")):
                    if name.startswith(head):
                        for p in r.get(name) or []:
                            v = ((p or {}).get("reportedValue") or {}).get("raw")
                            if v is not None and p.get("asOfDate"):
                                out.append({"metric": name[len(head):], "span": span, "period": p["asOfDate"], "value": float(v),
                                            "currency": p.get("currencyCode")})
        return out


def parse_chart(doc: Any, symbol: str, interval: str = "1d") -> dict[str, Any]:
    if isinstance(doc, str):
        doc = json.loads(doc)
    res = ((doc.get("chart") or {}).get("result") or [None])[0]
    if not res:
        raise SourceError(f"Yahoo has no prices for {symbol}")
    meta, ts = res.get("meta") or {}, res.get("timestamp") or []
    ind = res.get("indicators") or {}
    q = (ind.get("quote") or [{}])[0] or {}
    adj = ((ind.get("adjclose") or [{}])[0] or {}).get("adjclose") or []
    off = int(meta.get("gmtoffset") or 0)
    bars: dict[str, dict[str, Any]] = {}
    for i, t in enumerate(ts):
        try:
            o, h, lo, c = (q[k][i] for k in ("open", "high", "low", "close"))
        except (KeyError, IndexError):
            continue
        if None in (o, h, lo, c) or c <= 0:
            continue
        v = (q.get("volume") or [])[i] if i < len(q.get("volume") or []) else None
        tr = adj[i] if i < len(adj) and adj[i] else c
        d = datetime.fromtimestamp(t + off, timezone.utc)
        key = d.strftime("%Y-%m-%d") if interval == "1d" else str(t)
        bars[key] = {"d": key, "t": int(t), "o": float(o), "h": float(max(h, o, c)), "l": float(min(lo, o, c)), "c": float(c),
                     "v": float(v or 0), "tr": float(tr)}
    ev = res.get("events") or {}
    day = lambda t: datetime.fromtimestamp(int(t) + off, timezone.utc).strftime("%Y-%m-%d")  # noqa: E731
    return {"meta": meta, "bars": [bars[k] for k in sorted(bars)],
            "dividends": [{"d": day(x["date"]), "amount": x.get("amount")} for x in (ev.get("dividends") or {}).values()],
            "splits": [{"d": day(x["date"]), "ratio": x.get("splitRatio")} for x in (ev.get("splits") or {}).values()]}
