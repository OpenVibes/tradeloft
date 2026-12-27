"""Everything known about instruments: who they are, their prices (daily and live), company figures and dates.

Prices come from a chain. India: the user's own Upstox or Kite key when there is one, else NSE's public service (1 to 3
minutes behind). Everything else: Finnhub, Tiingo or Twelve Data when there is a key, else Yahoo. Every stored price keeps
its source and the time the source gave it."""

from __future__ import annotations

import json
import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from .config import Settings
from .db import DB, Actor, Invalid, NotFound, iso, jdump, jload
from .sources import keyed
from .sources.net import Net, SourceError
from .sources.nse import NSE
from .sources.yahoo import Yahoo
from .swing import clock
from .vault import Vault, scrub

DATA = Path(__file__).parent / "data"
IST = timezone(timedelta(hours=5, minutes=30))
NY = ZoneInfo("America/New_York")
INDEX_FILES = {"nifty50": "ind_nifty50list", "nifty100": "ind_nifty100list", "nifty200": "ind_nifty200list", "nifty500": "ind_nifty500list",
               "total": "ind_niftytotalmarket_list"}
SUFFIX = re.compile(r"\b(limited|ltd|private|pvt|corporation|corp|company|co|industries|enterprises|inc|plc|the|india|of|and|&)\b\.?", re.I)
US_EXCHANGES = {"NMS", "NYQ", "NGM", "NCM", "ASE", "PCX", "BTS", "NAS"}
BENCH = {"IN": "IDX:NIFTY50", "US": "IDX:SP500", "WORLD": "IDX:SP500"}


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", SUFFIX.sub(" ", name.lower())).strip()


def times(title: str) -> tuple[float, float | None, float | None] | None:
    """(shares now for one before, face value before, after) from a split or bonus line of Yahoo or NSE."""
    if x := re.match(r"Split ([\d.]+):([\d.]+)$", title):
        return float(x[1]) / float(x[2]), None, None
    if x := re.search(r"from (?:rs|re)\.? ?([\d.]+).*? to (?:rs|re)\.? ?([\d.]+)", title, re.I):
        return float(x[1]) / float(x[2]), float(x[1]), float(x[2])
    if x := re.search(r"bonus\D*([\d.]+) ?: ?([\d.]+)", title, re.I):
        return 1 + float(x[1]) / float(x[2]), 0, 0
    return None


def firm(name: str) -> str:
    """'Hindustan Aeronautics' for 'Hindustan Aeronautics Limited', 'Force Motors' for 'FORCE MOTORS LTD'."""
    shouted = name.isupper()  # 'CEAT Limited' is CEAT's own spelling, 'FORCE MOTORS LTD' is only the list's
    name = re.sub(r"[\s.,]*\b(limited|ltd)\b\.?$", "", name.strip(), flags=re.I) or name.strip()
    if shouted:
        name = re.sub(r"[A-Z]{4,}", lambda w: w[0].capitalize() if re.search("[AEIOU]", w[0]) else w[0], name)
    return name


def now() -> float:
    return time.time()


def utc(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)


# The exchange's own warnings, by the words in its file's column names
WATCHED = {"GSM": "graded list (GSM), stage {}", "Long Term ASM": "long-term list (ASM), stage {}", "Short Term ASM": "short-term list (ASM), stage {}",
           "ESM": "small-company list (ESM), stage {}", "IRP": "insolvency proceedings", "Default": "a default on its debt", "ICA": "its lenders are working out its debt together (ICA)"}
CAUTIONS = {"encumbered share": "More than half of its shares are pledged or promised to lenders in some other way", "moved out of F and O": "NSE is ending futures and options on it"}
SERIES = {"BE": "Trade-for-trade (series BE): whatever you buy must be delivered before you can sell it", "BZ": "Series BZ: it isn't meeting the exchange's listing rules", "SM": "An SME stock: it trades only in fixed lots", "ST": "An SME stock: it trades only in fixed lots, for delivery"}


class Market:
    def __init__(self, db: DB, net: Net, vault: Vault, st: Settings) -> None:
        self.db, self.net, self.vault, self.st = db, net, vault, st
        self.nse, self.yahoo = NSE(net), Yahoo(net)
        self.pool = ThreadPoolExecutor(6, thread_name_prefix="loft")
        self.seed_doc = json.loads((DATA / "seed.json").read_text())
        self.coin_doc = json.loads((DATA / "coins.json").read_text())
        self._bars_lock: dict[str, threading.Lock] = {}
        self._lk = threading.Lock()
        self._cache: dict[str, tuple[str, list[dict[str, Any]]]] = {}
        self.clock_offset = 0.0
        if not db.val("SELECT 1 FROM instruments LIMIT 1"):
            self.seed()
        self._coins_in()
        old = self.db.q("SELECT id,name FROM instruments WHERE kind='stock' AND (name LIKE '%Limited%' OR name LIKE '%Ltd%')")  # lists read before 0.1.0 was finished
        self.db.many("UPDATE instruments SET name=? WHERE id=?", [(firm(r["name"]), r["id"]) for r in old if firm(r["name"]) != r["name"]])

    # ------------------------------------------------------------ who is who

    def seed(self) -> None:
        s, rows = self.seed_doc, []
        for sym, name, sector, isin, n50 in s["india"]:
            rows.append(self._row(f"NSE:{sym}", sym, name, "stock", "IN", "INR", sector, isin, sym + ".NS", groups=["nifty50"] if n50 else []))
        for sym, name, sector in s["us"]:
            rows.append(self._row(f"US:{sym}", sym, name, "stock", "US", "USD", sector, "", sym))
        for sym, name, y, market, cur, nse_name in s["indices"]:
            rows.append(self._row(f"IDX:{sym}", sym, name, "index", market, cur, "", "", y, aliases=[nse_name] if nse_name else []))
        for sym, name, y, kind, cur, unit in s["drivers"]:
            rows.append(self._row(f"DRV:{sym}", sym, name, kind, "WORLD", cur, unit, "", y))
        self._put(rows)

    def _coins_in(self) -> None:
        """The well-known coins, and the exchange rates of the currencies people pay with. Bitcoin was there before the others, among the drivers."""
        have = {r["id"] for r in self.db.q("SELECT id FROM instruments WHERE id LIKE 'COIN:%' OR kind='fx'")}
        rows = [self._row(self.coin_id(s), s, n, "crypto", "WORLD", "USD", "", "", y, aliases=al) for s, n, y, al in self.coin_doc["coins"] if s != "BTC" and self.coin_id(s) not in have]
        rows += [self._row(f"DRV:USD{c}", f"USD{c}", f"US dollar in {n}", "fx", "WORLD", c, "", "", y) for c, n, y in self.coin_doc["money"] if y and f"DRV:USD{c}" not in have]
        self._put(rows)
        self.db.x("UPDATE instruments SET symbol='BTC', aliases='[\"XBT\"]' WHERE id='DRV:BITCOIN' AND symbol<>'BTC'")

    @staticmethod
    def coin_id(symbol: str) -> str:
        return "DRV:BITCOIN" if symbol == "BTC" else f"COIN:{symbol}"

    @staticmethod
    def _row(id_: str, symbol: str, name: str, kind: str, market: str, cur: str, sector: str, isin: str, yahoo: str,
             series: str = "", groups: list[str] | None = None, aliases: list[str] | None = None, listed: str | None = None) -> tuple:
        return (id_, symbol, firm(name) if kind == "stock" else name.strip(), kind, market, cur, sector, isin, yahoo, series, jdump(groups or []), jdump(aliases or []), norm(name), listed)

    def _put(self, rows: list[tuple]) -> None:
        self.db.many("""INSERT INTO instruments(id,symbol,name,kind,market,currency,sector,isin,yahoo,series,groups,aliases,norm,listed)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, series=excluded.series, isin=excluded.isin,
          sector=CASE WHEN excluded.sector<>'' THEN excluded.sector ELSE sector END,
          groups=CASE WHEN excluded.groups<>'[]' THEN excluded.groups ELSE groups END, norm=excluded.norm, listed=COALESCE(excluded.listed, listed)""", rows)

    def refresh_lists(self) -> dict[str, int]:
        """All NSE stocks, their industry and index membership, price bands. Published files, once a day."""
        groups: dict[str, list[str]] = {}
        sector: dict[str, str] = {}
        for g, f in INDEX_FILES.items():
            for r in self.nse.rows(f"indices/{f}.csv"):
                groups.setdefault(r["Symbol"], []).append(g)
                sector[r["Symbol"]] = r["Industry"]
        rows, face = [], list(self.nse.rows("equities/EQUITY_L.csv"))
        for r in face:
            sym = r["SYMBOL"]
            try:
                listed = datetime.strptime(r.get("DATE OF LISTING", ""), "%d-%b-%Y").strftime("%Y-%m-%d")
            except ValueError:
                listed = None
            rows.append(self._row(f"NSE:{sym}", sym, r["NAME OF COMPANY"], "stock", "IN", "INR", sector.get(sym, ""), r.get("ISIN NUMBER", ""),
                                  sym + ".NS", r.get("SERIES", ""), groups.get(sym, []), listed=listed))
        self._put(rows)
        self.db.many("UPDATE instruments SET flags=json_set(COALESCE(flags,'{}'),'$.face',?) WHERE id=?",
                     [(float(r["FACE VALUE"]), f"NSE:{r['SYMBOL']}") for r in face if re.fullmatch(r"[\d.]+", (r.get("FACE VALUE") or "").strip())])
        bands = 0
        try:
            for r in self.nse.rows("equities/sec_list.csv"):
                band = (r.get("Band") or r.get("BAND") or "").strip()
                if r.get("Symbol") and band:
                    self.db.x("UPDATE instruments SET flags=json_set(flags,'$.band',?) WHERE id=?", (band, f"NSE:{r['Symbol']}"))
                    bands += 1
        except SourceError:
            pass
        self.db.set_meta("lists_at", now())
        return {"stocks": len(rows), "with_industry": len(sector), "bands": bands}

    def refresh_surveillance(self) -> dict[str, Any]:
        """Which stocks the exchange itself is watching: one published file a trading day, out by about 19:45. 100 means not flagged."""
        have, t = self.db.meta("surveillance_d") or "", datetime.now(IST)
        d = t.date() if clock.is_trading_day(t.date()) and t.hour >= 19 else clock.prev_trading_day(t.date())
        for _ in range(5):
            if d.isoformat() <= have:
                return {"d": have, "new": {}}
            try:
                rows = self.nse.rows(f"cm/REG1_IND{d:%d%m%y}.csv")
                break
            except SourceError:
                d = clock.prev_trading_day(d)
        else:
            return {"d": have, "new": {}}
        cols = {k: next((c for c in (rows[0] if rows else {}) if k in c), "") for k in (*WATCHED, *CAUTIONS)}
        if len(rows) < 1000 or not all(cols.values()):
            raise SourceError("nse_files: the surveillance file looks different now, so no stock can be cleared by it")
        flag = lambda r, k: r[cols[k]] if r.get(cols[k]) not in ("100", "", None) else None  # noqa: E731
        was = {r["id"]: r["w"] or "" for r in self.db.q("SELECT id, json_extract(flags,'$.watch') AS w FROM instruments WHERE id LIKE 'NSE:%'")}
        put, new = [], {}
        for r in rows:
            i = f"NSE:{r['Symbol']}"
            if i not in was:
                continue
            on = "; ".join(w.format(flag(r, k)) for k, w in WATCHED.items() if flag(r, k) is not None)
            put.append((on, jdump([w for k, w in CAUTIONS.items() if flag(r, k) is not None]), i))
            if on and not was[i]:
                new[i] = on
        self.db.many("UPDATE instruments SET flags=json_set(COALESCE(flags,'{}'),'$.watch',?,'$.cautions',json(?)) WHERE id=?", put)
        self.db.set_meta("surveillance_d", d.isoformat())
        return {"d": d.isoformat(), "watched": sum(bool(p[0]) for p in put), "new": new if have else {}}

    def notice(self, r: dict[str, Any]) -> dict[str, str] | None:
        """What the exchange says about a stock that a buyer should see before anything else."""
        f = jload(r.get("flags"), {}) or {}
        more = list(f.get("cautions") or []) + ([SERIES[r["series"]]] if r.get("series") in SERIES else [])
        if f.get("watch"):
            return {"level": "watch", "text": ". ".join([f"Under NSE surveillance: {f['watch']}", "Trading in it can be limited at short notice, and it's never picked here", *more]) + "."}
        return {"level": "caution", "text": ". ".join(more) + "."} if more else None

    def get(self, id_: str) -> dict[str, Any]:
        r = self.db.one("SELECT * FROM instruments WHERE id=?", (id_,))
        if not r:
            raise NotFound(f"I don't know {id_}. Search for it first.")
        return r

    @staticmethod
    def out(r: dict[str, Any]) -> dict[str, Any]:
        return {"id": r["id"], "symbol": r["symbol"], "name": r["name"], "kind": r["kind"], "market": r["market"], "currency": r["currency"],
                "sector": r["sector"] if r["kind"] in ("stock", "etf") else "", "unit": r["sector"] if r["kind"] not in ("stock", "etf", "index") else "",
                "groups": jload(r["groups"], [])}

    def search(self, text: str, limit: int = 12, web: bool = True) -> list[dict[str, Any]]:
        t = text.strip()
        if not t:
            return []
        up, n = t.upper(), norm(t) or t.lower()
        rows = self.db.q("""SELECT *, CASE WHEN symbol=:u THEN 0 WHEN id=:u THEN 0 WHEN norm=:n THEN 1 WHEN symbol LIKE :up THEN 2 WHEN norm LIKE :np THEN 3 ELSE 4 END AS r
          FROM instruments WHERE symbol LIKE :up OR id=:u OR norm LIKE :nl OR lower(name) LIKE :tl
          ORDER BY r, CASE WHEN groups LIKE '%nifty50"%' THEN 0 WHEN groups LIKE '%nifty500%' THEN 1 WHEN market='US' THEN 2 ELSE 3 END, length(name) LIMIT :k""",
                         {"u": up, "n": n, "up": up + "%", "np": n + "%", "nl": f"%{n}%", "tl": f"%{t.lower()}%", "k": limit})
        if not rows and web and len(t) >= 2:
            try:
                for q in self.yahoo.search(t)["quotes"]:
                    r = self._from_yahoo(q)
                    if r:
                        rows.append(r)
            except SourceError:
                pass
        return [self.out(r) for r in rows[:limit]]

    def _from_yahoo(self, q: dict[str, Any]) -> dict[str, Any] | None:
        y, ex, name = q["symbol"], q.get("exchange") or "", q.get("longname") or q.get("shortname") or q["symbol"]
        kind = {"EQUITY": "stock", "ETF": "etf", "INDEX": "index", "FUTURE": "commodity", "CURRENCY": "fx", "CRYPTOCURRENCY": "crypto"}.get(q.get("quoteType") or "")
        if not kind:
            return None
        if y.endswith(".NS"):
            id_, sym, market, cur = f"NSE:{y[:-3]}", y[:-3], "IN", "INR"
        elif y.endswith(".BO"):
            id_, sym, market, cur = f"BSE:{y[:-3]}", y[:-3], "IN", "INR"
        elif ex in US_EXCHANGES:
            id_, sym, market, cur = f"US:{y}", y, "US", "USD"
        elif kind == "crypto":
            if not y.endswith("-USD"):
                return None                           # the same coin in another currency: we turn dollars into it ourselves
            sym, name = re.sub(r"(?<=[A-Z])\d{4,}$", "", y[:-4]), re.sub(r" USD$", "", name)
            id_, market, cur = self.coin_id(sym), "WORLD", "USD"
            taken = self.db.val("SELECT yahoo FROM instruments WHERE id=?", (id_,))
            if taken and taken != y:                  # two coins with one symbol: the lesser known keeps Yahoo's number
                sym = y[:-4]
                id_ = f"COIN:{sym}"
        else:
            id_, sym, market, cur = f"Y:{y}", y, "WORLD", ""
        have = self.db.one("SELECT * FROM instruments WHERE id=? OR yahoo=?", (id_, y))
        if not have:
            self._put([self._row(id_, sym, name.title() if name.isupper() and kind != "crypto" else name, kind, market, cur, q.get("industry") or q.get("sector") or "", "", y)])
            have = self.get(id_)
        return have

    def resolve(self, text: str) -> dict[str, Any]:
        """An instrument from whatever a person or an agent typed: HAL, NSE:HAL, hal.ns, nvidia, brent."""
        t = (text or "").strip()
        if not t:
            raise Invalid("Which stock?")
        up = t.upper()
        for sql, arg in (("id=?", up), ("symbol=? AND market='IN' AND kind IN ('stock','etf')", up), ("yahoo=?", up), ("symbol=?", up), ("norm=?", norm(t) or "-"), ("kind='crypto' AND aliases LIKE ?", f'%"{up}"%')):
            r = self.db.one(f"SELECT * FROM instruments WHERE {sql} ORDER BY kind='crypto', id LIKE 'BSE:%' LIMIT 1", (arg,))
            if r:
                return r
        hits, n = self.search(t, 4), norm(t) or t.lower()
        for h in hits:                                    # "Tejora" for Tejora Defence Systems is clear; the middle of some other word isn't
            if h["symbol"].upper().startswith(up) or re.search(rf"\b{re.escape(n)}", norm(h["name"])):
                return self.get(h["id"])
        near = ", ".join(f"{h['symbol']} ({h['name']})" for h in hits[:3])
        raise NotFound(f"No stock, index or commodity is called '{t}'." + (f" Did you mean {near}?" if near else ""))

    def coins(self, text: str = "", limit: int = 8) -> list[dict[str, Any]]:
        """Coins by name or symbol, the best known first; without words, the largest ones."""
        t, order = text.strip().lower(), {self.coin_id(c[0]): k for k, c in enumerate(self.coin_doc["coins"])}
        rows = self.db.q("SELECT * FROM instruments WHERE kind='crypto'")
        if t:
            fit = lambda r: 0 if t in (r["symbol"].lower(), r["name"].lower(), r["id"].lower(), (r["yahoo"] or "").lower()) or t.upper() in jload(r["aliases"], []) else 1 if r["symbol"].lower().startswith(t) or r["name"].lower().startswith(t) else 2 if f" {t}" in r["name"].lower() else None  # noqa: E731
            rows = [r | {"_fit": fit(r)} for r in rows if fit(r) is not None]
            if len(t) >= 2 and not any(r["_fit"] < 2 for r in rows) and not self.st.offline:
                try:
                    more = [self._from_yahoo(q) for q in self.yahoo.search(t, 12)["quotes"] if q.get("quoteType") == "CRYPTOCURRENCY"]
                    rows += [r | {"_fit": 3 if fit(r) is None else fit(r)} for r in more if r and r["id"] not in {x["id"] for x in rows}]
                except SourceError:
                    pass
        rows.sort(key=lambda r: (r.get("_fit", 0), order.get(r["id"], 999), len(r["name"])))
        return [self.out(r) for r in rows[:limit]]

    def live(self, r: dict[str, Any]) -> bool:
        """Whether its price moves now. Coins trade around the clock, every day."""
        return r["kind"] == "crypto" or self.is_open(r["market"])

    def ids(self, texts: Iterable[str]) -> list[str]:
        out: list[str] = []
        for t in texts:
            i = self.resolve(t)["id"]
            if i not in out:
                out.append(i)
        return out

    def names(self, ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        ids = list(dict.fromkeys(ids))
        out: dict[str, dict[str, Any]] = {}
        for k in range(0, len(ids), 400):
            part = ids[k:k + 400]
            for r in self.db.q(f"SELECT * FROM instruments WHERE id IN ({','.join('?' * len(part))})", part):
                out[r["id"]] = r
        return out

    # ------------------------------------------------------------ daily bars

    def _is_stale(self, r: dict[str, Any], s: dict[str, Any] | None, depth: str) -> bool:
        if s is None or not s["last"]:
            return s is None or now() - (s["fetched_at"] or 0) > 1800
        if depth == "10y" and s["depth"] != "10y":
            return True
        age = now() - (s["fetched_at"] or 0)
        if s["error"]:
            return age > 1800
        if r["market"] == "IN":
            return (s["last"] < clock.last_final_session(utc(now())).isoformat() and age > 1500) or age > 7 * 86400
        if r["kind"] == "crypto" and s["last"] < (utc(now()).date() - timedelta(days=1)).isoformat():
            return age > 1500                         # a coin's day ends at midnight in London, weekends too
        return age > 6 * 3600

    def bars(self, id_: str, depth: str = "2y", refresh: bool = True) -> list[dict[str, Any]]:
        """Daily bars, oldest first, only finished days. Fetches when missing or old."""
        r = self.get(id_)
        s = self.db.one("SELECT * FROM bar_state WHERE id=?", (id_,))
        if refresh and not self.st.offline and self._is_stale(r, s, depth):
            with self._lk:
                lock = self._bars_lock.setdefault(id_, threading.Lock())
            with lock:
                s = self.db.one("SELECT * FROM bar_state WHERE id=?", (id_,))
                if self._is_stale(r, s, depth):
                    self.fetch_bars(r, depth if not s or s["depth"] != "10y" else "10y")
                    s = self.db.one("SELECT * FROM bar_state WHERE id=?", (id_,))
        mark = f"{(s or {}).get('fetched_at')}|{(s or {}).get('last')}"
        hit = self._cache.get(id_)
        if hit and hit[0] == mark:
            return hit[1]
        rows = self.db.q("SELECT d,o,h,l,c,v,tr FROM bars WHERE id=? ORDER BY d", (id_,))
        if len(self._cache) > 900:
            self._cache.clear()
        self._cache[id_] = (mark, rows)
        return rows

    def fetch_bars(self, r: dict[str, Any], depth: str) -> int:
        err, rows, src = "", [], "yahoo"
        try:
            doc = self.yahoo.chart(r["yahoo"] or r["symbol"], depth)
            rows = doc["bars"]
            end = (((doc["meta"].get("currentTradingPeriod") or {}).get("regular") or {}).get("end")) or 0
            if r["market"] == "IN":
                last = clock.last_final_session(utc(now())).isoformat()
                rows = [b for b in rows if b["d"] <= last]
            elif rows and end > now():
                off = int(doc["meta"].get("gmtoffset") or 0)
                today = datetime.fromtimestamp(now() + off, timezone.utc).strftime("%Y-%m-%d")
                rows = [b for b in rows if b["d"] < today]
            ev = [(f"{r['id']}|dividend|{x['d']}", r["id"], x["d"], "dividend", f"Dividend {x['amount']:g} a share", "", "yahoo", now()) for x in doc["dividends"] if x.get("amount")]
            ev += [(f"{r['id']}|split|{x['d']}", r["id"], x["d"], "split", f"Split {x['ratio']}", "", "yahoo", now()) for x in doc["splits"]]
            self.db.many("INSERT OR IGNORE INTO events(key,id,d,kind,title,url,source,got_at) VALUES(?,?,?,?,?,?,?,?)", ev)
        except SourceError as e:
            err = str(e)
        if rows:
            # Yahoo runs a day or two behind for India: keep the newer days that came from the exchange itself
            tail = self.db.q("SELECT d,o,h,l,c,v,tr FROM bars WHERE id=? AND d>? ORDER BY d", (r["id"], rows[-1]["d"])) if r["market"] == "IN" else []
            old = self.db.val("SELECT c FROM bars WHERE id=? AND d=?", (r["id"], rows[-1]["d"])) if tail else None
            if tail and old and abs(rows[-1]["c"] / old - 1) < 0.002:      # the same price scale as before: no split or bonus in between
                for b in tail:
                    rows.append(b | {"tr": (rows[-1]["tr"] or rows[-1]["c"]) * b["c"] / rows[-1]["c"]})
            with self.db.tx() as c:
                c.execute("DELETE FROM bars WHERE id=? AND d>=?", (r["id"], rows[0]["d"]))
                c.executemany("INSERT INTO bars(id,d,o,h,l,c,v,tr) VALUES(?,?,?,?,?,?,?,?)",
                              [(r["id"], b["d"], b["o"], b["h"], b["l"], b["c"], b["v"], b["tr"]) for b in rows])
        self._state(r["id"], src, err, depth if rows else None)
        if rows and r["market"] == "IN" and r["id"].startswith("NSE:"):
            self.patch([r["id"]])
        return len(rows)

    def _state(self, id_: str, src: str, err: str, depth: str | None = None) -> None:
        self.db.x("""INSERT INTO bar_state(id,fetched_at,source,first,last,error,depth) SELECT ?,?,?,MIN(d),MAX(d),?,? FROM bars WHERE id=?
          ON CONFLICT(id) DO UPDATE SET fetched_at=excluded.fetched_at, source=excluded.source, first=excluded.first, last=excluded.last,
          error=excluded.error, depth=COALESCE(excluded.depth, depth)""", (id_, now(), src, err, depth, id_))

    def patch(self, ids: list[str]) -> int:
        """Yahoo is often a day behind for India: add the newest finished day from the exchange itself."""
        want = clock.last_final_session(utc(now())).isoformat()
        late = [r["id"] for r in self.db.q(f"SELECT id FROM bar_state WHERE last<? AND id IN ({','.join('?' * len(ids))})", (want, *ids)) if r["id"].startswith("NSE:")]
        n = 0
        for k in range(0, len(late), 40):
            try:
                d = self.nse.daily_tool("get_bulk_quote", symbols=[i[4:] for i in late[k:k + 40]])
            except SourceError:
                break
            for q in d.get("quotes") or []:
                n += self.add_day(f"NSE:{q['symbol']}", q["date"], q["open"], q["high"], q["low"], q["close"], q["volume"], q.get("prev_close"))
        return n

    def mend(self, limit: int = 40) -> int:
        """Fetch a history again when a trading day is missing among its last 12: the server was off, or the source ran behind when the next day came in."""
        d, days = clock.last_final_session(utc(now())), []
        for _ in range(12):
            d = clock.prev_trading_day(d)
            days.append(d.isoformat())
        holes = self.db.q(f"""SELECT s.id, COUNT(b.d) AS n FROM bar_state s JOIN instruments i ON i.id=s.id LEFT JOIN bars b ON b.id=s.id AND b.d IN ({','.join('?' * 12)})
          WHERE i.market='IN' AND s.first<? AND s.fetched_at<? GROUP BY s.id HAVING n<12 ORDER BY s.fetched_at LIMIT ?""", (*days, days[-1], now() - 3 * 3600, limit))
        for h in holes:
            self.fetch_bars(self.get(h["id"]), self.db.val("SELECT depth FROM bar_state WHERE id=?", (h["id"],)) or "2y")
        return len(holes)

    def patch_indices(self) -> int:
        """The same for Indian indices, from the exchange's daily index file (one call a day of prices). Sensex is BSE's, so not in it."""
        want = clock.last_final_session(utc(now()))
        rows = self.db.q("SELECT i.id,i.name,i.aliases,s.last FROM instruments i JOIN bar_state s ON s.id=i.id WHERE i.kind='index' AND i.market='IN' AND i.id!='IDX:SENSEX' AND s.last<?", (want.isoformat(),))
        rows = [r for r in rows if r["last"] and jload(r["aliases"], [])]
        if not rows:
            return 0
        by = {}
        for r in rows:
            by[self._ix(r["name"])] = by[self._ix(jload(r["aliases"], [""])[0])] = r["id"]
        n, d = 0, clock.next_trading_day(date.fromisoformat(max(min(r["last"] for r in rows), (want - timedelta(days=12)).isoformat())))
        while d <= want:
            try:
                snap = self.nse.daily_tool("get_index_snapshot", date=d.isoformat(), filter="")
            except SourceError:
                break
            for x in snap.get("indices") or []:
                i = by.get(self._ix(x.get("indexName") or ""))
                if i and x.get("date") == d.isoformat():
                    n += self.add_day(i, d.isoformat(), x["open"], x["high"], x["low"], x["close"], x.get("volume"), x["close"] - (x.get("pointsChange") or 0))
                    if x.get("pe"):
                        self.db.many("INSERT OR REPLACE INTO facts(id,metric,period,span,value,cur,source,got_at) VALUES(?,?,?,?,?,?,?,?)",
                                     [(i, m, d.isoformat(), "D", x[k], "", "nse", now()) for m, k in (("PeRatio", "pe"), ("PbRatio", "pb"), ("DividendYield", "divYield")) if x.get(k)])
            d = clock.next_trading_day(d)
        return n

    @staticmethod
    def _ix(name: str) -> str:
        t = re.sub(r"[^a-z0-9]", "", name.lower())
        return {"niftyfinancialservices": "niftyfinservice", "niftyindiaconsumption": "niftyconsumption", "niftysmlcap250": "niftysmallcap250", "niftyinfrastructure": "niftyinfra"}.get(t, t)

    def growth(self, id_: str, since: str, until: str | None = None) -> float:
        """How many shares one share of the day `since` has become by `until`, through splits and bonuses. A price saved then is divided by this."""
        got: list[tuple[str, float]] = []
        for e in self.events(id_, since, until or self.day_of(id_) or datetime.now(IST).date().isoformat(), 200):
            x = times(e["title"]) if e["d"] > since and e["kind"] in ("split", "bonus") else None
            # Yahoo and NSE both report one split, at times a day apart
            if x and not any(abs(k / x[0] - 1) < 0.01 and abs((date.fromisoformat(e["d"]) - date.fromisoformat(d)).days) <= 4 for d, k in got):
                got.append((e["d"], x[0]))
        return math.prod(k for _, k in got)

    def quote_day(self, r: dict[str, Any], q: dict[str, Any]) -> str:
        """The trading day a price belongs to, in its own market's time."""
        return self._day(r["market"], datetime.fromisoformat(q["at"].replace("Z", "+00:00")).timestamp())

    def day_of(self, id_: str) -> str | None:
        q = self.quote(id_)
        return self.quote_day(self.get(id_), q) if q else None

    @staticmethod
    def _day(market: str | None, at: float) -> str:
        return datetime.fromtimestamp(at, IST if market == "IN" else NY if market == "US" else timezone.utc).date().isoformat()

    def add_day(self, id_: str, d: str, o: float, h: float, lo: float, c: float, v: float | None, prev: float | None) -> int:
        """Append one finished day. A previous close that doesn't match ours means a split or bonus: fetch the whole history again."""
        last = self.db.one("SELECT d,c,tr FROM bars WHERE id=? ORDER BY d DESC LIMIT 1", (id_,))
        if not last or last["d"] >= d or not c:
            return 0
        k = self.growth(id_, last["d"], d)
        if (k != 1 and abs(c / last["c"] - 1) > abs(c * k / last["c"] - 1)) or (prev == 0 and abs(c / last["c"] - 1) > 0.12):
            self.db.x("UPDATE bar_state SET fetched_at=0 WHERE id=?", (id_,))      # fetch it again, on one scale
            return 0
        if prev and abs(prev / last["c"] - 1) > 0.012 and abs(c / last["c"] - 1) < 0.25 and k != 1:
            prev = None                               # split today, and our history is already on the new scale
        if prev and abs(prev / last["c"] - 1) > 0.012:
            before = clock.prev_trading_day(date.fromisoformat(d)).isoformat()
            if last["d"] == before:
                self.db.x("UPDATE bar_state SET fetched_at=0 WHERE id=?", (id_,))
            return 0
        self.db.x("INSERT OR IGNORE INTO bars(id,d,o,h,l,c,v,tr) VALUES(?,?,?,?,?,?,?,?)",
                  (id_, d, o or c, h or c, lo or c, c, v, (last["tr"] or last["c"]) * c / (prev or last["c"])))
        self.db.x("UPDATE bar_state SET last=?, error='' WHERE id=?", (d, id_))
        return 1

    def many_bars(self, ids: list[str], depth: str = "2y") -> dict[str, list[dict[str, Any]]]:
        def one(i: str) -> tuple[str, list[dict[str, Any]]]:
            try:
                return i, self.bars(i, depth)
            except Exception:  # noqa: BLE001
                return i, []
        return dict(self.pool.map(one, ids)) if ids else {}

    def intraday(self, id_: str, rng: str = "1d") -> dict[str, Any]:
        r = self.get(id_)
        step = {"1d": "5m", "5d": "15m"}.get(rng, "5m")
        if not self.st.offline:
            try:
                d = self.yahoo.chart(r["yahoo"], rng, step)
                return {"points": [{"t": b["t"], "c": b["c"], "v": b["v"]} for b in d["bars"]], "source": "yahoo"}
            except SourceError:
                pass
        since = now() - (86400 if rng == "1d" else 5 * 86400)
        return {"points": [{"t": x["at"], "c": x["price"], "v": x["volume"]} for x in self.db.q("SELECT * FROM ticks WHERE id=? AND at>? ORDER BY at", (id_, since))],
                "source": "tradeloft"}

    # ------------------------------------------------------------ live prices

    def is_open(self, market: str = "IN", at: float | None = None) -> bool:
        t = at or now()
        if market == "IN":
            return clock.market_status(utc(t))["state"] == "open"
        d = datetime.fromtimestamp(t, timezone.utc)
        if market == "US":
            y = d.year
            mar = date(y, 3, 8 + (6 - date(y, 3, 8).weekday()) % 7)
            nov = date(y, 11, 1 + (6 - date(y, 11, 1).weekday()) % 7)
            m = d.hour * 60 + d.minute + (60 if mar <= d.date() < nov else 0)
            return d.weekday() < 5 and 14 * 60 + 30 <= m < 21 * 60
        return d.weekday() < 5 or (d.weekday() == 6 and d.hour >= 23)

    def put_quotes(self, rows: dict[str, dict[str, Any]], source: str, tick: bool = True) -> int:
        t, ok = now(), []
        for id_, q in rows.items():
            if q.get("price"):
                ok.append((id_, float(q["price"]), self._prev(id_, q, source, t), q.get("open"), q.get("high"), q.get("low"), q.get("volume"), q.get("at") or t, source, t))
        self.db.many("""INSERT INTO quotes(id,price,prev,open,high,low,volume,at,source,got_at) VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
          price=excluded.price, prev=COALESCE(excluded.prev, prev), open=COALESCE(excluded.open, open), high=COALESCE(excluded.high, high),
          low=COALESCE(excluded.low, low), volume=COALESCE(excluded.volume, volume), at=excluded.at, source=excluded.source, got_at=excluded.got_at
          WHERE excluded.at>=quotes.at-1""", ok)
        if tick:
            self.db.many("INSERT OR REPLACE INTO ticks(id,at,price,volume) VALUES(?,?,?,?)", [(o[0], int(o[7] // 60 * 60), o[1], o[6]) for o in ok])
        return len(ok)

    def _prev(self, id_: str, q: dict[str, Any], source: str, t: float) -> float | None:
        """The previous close to compare with. 0 means "not known", so an older value is not kept.

        A split or bonus leaves the source's previous close on the old scale: use our own adjusted one. Yahoo sometimes
        skips a day for Asian indices and then calls an older close the previous one: say nothing rather than that."""
        prev, p = q.get("prev"), float(q["price"])
        if not prev:
            return None
        jump = abs(p / prev - 1)
        if jump <= 0.25 and source != "yahoo":
            return prev
        r = self.db.one("SELECT market,kind FROM instruments WHERE id=?", (id_,)) or {}
        zone = IST if r.get("market") == "IN" else NY if r.get("market") == "US" else timezone.utc
        day = datetime.fromtimestamp(q.get("at") or t, zone).date()
        past = self.db.q("SELECT d,c FROM bars WHERE id=? AND d<? ORDER BY d DESC LIMIT 5", (id_, day.isoformat()))
        if jump > 0.25:
            if past and abs(p / past[0]["c"] - 1) < jump:
                return past[0]["c"]
            return prev if jump <= 0.45 else 0
        same = next((b["d"] for b in past if abs(prev / b["c"] - 1) < 1e-4), None)
        if same and r.get("market") != "US":
            before = clock.prev_trading_day(day) if r.get("market") == "IN" else day - timedelta(days=1 if r.get("kind") == "crypto" else {0: 3, 6: 2}.get(day.weekday(), 1))
            if same < before.isoformat():             # it is the close of an earlier day
                return past[0]["c"] if past[0]["d"] == before.isoformat() else 0
        return prev

    @staticmethod
    def _nse_time(s: str | None) -> float:
        try:
            return datetime.strptime(s or "", "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST).timestamp()
        except ValueError:
            return now()

    @classmethod
    def _nse_quote(cls, x: dict[str, Any]) -> dict[str, Any]:
        return {"price": x.get("lastTradedPrice"), "prev": x.get("preClosePrice"), "open": x.get("openPrice"), "high": x.get("highPrice"),
                "low": x.get("lowPrice"), "volume": x.get("volume"), "at": cls._nse_time(x.get("latestTimestamp"))}

    def sweep(self) -> int:
        """Every NSE stock at once: the whole market in under forty small calls."""
        known = {r["symbol"]: r["id"] for r in self.db.q("SELECT id,symbol FROM instruments WHERE id LIKE 'NSE:%'")}
        got: dict[str, dict[str, Any]] = {}
        for p in "ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890":
            for x in self.nse.stocks(p):
                if x.get("symbol") in known and x.get("series") not in ("GB", "GS"):
                    got[known[x["symbol"]]] = self._nse_quote(x)
        self.put_quotes(got, "nse", tick=False)
        self.index_quotes()
        self.db.set_meta("sweep_at", now())
        return len(got)

    def index_quotes(self) -> int:
        by = {(jload(r["aliases"], []) or [""])[0]: r["id"] for r in self.db.q("SELECT id,aliases FROM instruments WHERE kind='index' AND market='IN'")}
        got = {}
        for x in self.nse.indices():
            i = by.get(x.get("indexName"))
            if i:
                try:
                    at = datetime.strptime(x.get("timeVal") or "", "%d-%b-%Y %H:%M").replace(tzinfo=IST).timestamp()
                except ValueError:
                    at = now()
                got[i] = {"price": x.get("last"), "prev": x.get("previousClose"), "open": x.get("open"), "high": x.get("high"), "low": x.get("low"), "at": at}
        return self.put_quotes(got, "nse")

    def refresh_quotes(self, ids: list[str]) -> int:
        """Fresh prices for these instruments, through the best source there is a key for."""
        info = self.names(ids)
        n, left = 0, dict(info)
        ind = {i: r for i, r in info.items() if i.startswith("NSE:")}
        for prov in ("upstox", "kite"):
            key = self.key(prov)
            if ind and key:
                try:
                    if prov == "upstox":
                        by = {f"NSE_EQ|{r['isin']}": i for i, r in ind.items() if r["isin"]}
                        got = {by[k]: v for k, v in keyed.upstox(self.net, key, list(by)[:500]).items() if k in by}
                    else:
                        by = {f"NSE:{r['symbol']}": i for i, r in ind.items()}
                        got = {by[k]: v for k, v in keyed.kite(self.net, key, list(by)).items() if k in by}
                    n += self.put_quotes(got, prov)
                    for i in got:
                        left.pop(i, None)
                        ind.pop(i, None)
                except SourceError:
                    continue
        if ind:
            def one(i: str) -> tuple[str, dict[str, Any] | None]:
                try:
                    return i, self._nse_quote(self.nse.quote(ind[i]["symbol"]).get("stock") or {})
                except (SourceError, AttributeError):
                    return i, None
            got = {i: q for i, q in self.pool.map(one, ind) if q}
            n += self.put_quotes(got, "nse")
            for i in got:
                left.pop(i, None)
        if any(i.startswith("IDX:") and r["market"] == "IN" for i, r in left.items()):
            try:
                n += self.index_quotes()
                left = {i: r for i, r in left.items() if not (r["kind"] == "index" and jload(r["aliases"], []))}
            except SourceError:
                pass
        us = [i for i, r in left.items() if r["market"] == "US" and r["kind"] in ("stock", "etf")]
        if us and self.key("finnhub"):
            for i in us[:50]:
                try:
                    n += self.put_quotes({i: keyed.finnhub_quote(self.net, self.key("finnhub"), left[i]["symbol"])}, "finnhub")
                    left.pop(i)
                except SourceError:
                    break
        elif us and self.key("tiingo"):
            try:
                got = keyed.tiingo(self.net, self.key("tiingo"), [left[i]["symbol"] for i in us])
                n += self.put_quotes({f"US:{s}": q for s, q in got.items()}, "tiingo")
                left = {i: r for i, r in left.items() if i[3:] not in got}
            except SourceError:
                pass
        if left:
            by = {r["yahoo"]: i for i, r in left.items() if r["yahoo"]}
            try:
                n += self.put_quotes({by[s]: q for s, q in self.yahoo.spark(list(by)).items() if s in by}, "yahoo")
            except SourceError:
                pass
        return n

    def quote(self, id_: str) -> dict[str, Any] | None:
        return self.quotes([id_]).get(id_)

    def quotes(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        """The newest price we have for each, live or the last close, with its source and age."""
        out: dict[str, dict[str, Any]] = {}
        ids = list(dict.fromkeys(ids))
        for k in range(0, len(ids), 400):
            part = ids[k:k + 400]
            for q in self.db.q(f"SELECT * FROM quotes WHERE id IN ({','.join('?' * len(part))})", part):
                out[q["id"]] = self.quote_out(q)
            old = [q for q in part if q in out and out[q]["age_s"] > 15 * 3600]
            if old:
                marks = ",".join("?" * len(old))
                for r in self.db.q(f"SELECT b.id, MAX(b.d) AS d, i.market FROM bars b JOIN instruments i ON i.id=b.id WHERE b.id IN ({marks}) GROUP BY b.id", old):
                    if r["d"] > self._day(r["market"], now() - out[r["id"]]["age_s"]):
                        del out[r["id"]]
        for i in ids:
            if i not in out:
                two = self.db.q("SELECT d,o,h,l,c,v FROM bars WHERE id=? ORDER BY d DESC LIMIT 2", (i,))
                if two:
                    b, p = two[0], two[-1]["c"] if len(two) > 1 else None
                    at = datetime.fromisoformat(b["d"] + "T10:00:00+00:00").timestamp()
                    out[i] = self.quote_out({"id": i, "price": b["c"], "prev": p, "open": b["o"], "high": b["h"], "low": b["l"], "volume": b["v"], "at": at, "source": "daily", "got_at": at})
        return out

    @staticmethod
    def quote_out(q: dict[str, Any]) -> dict[str, Any]:
        prev = q["prev"] or None
        return {"price": q["price"], "prev": prev, "change": (q["price"] - prev) if prev else None, "pct": (q["price"] / prev - 1) * 100 if prev else None,
                "open": q["open"], "high": q["high"], "low": q["low"], "volume": q["volume"], "at": iso(q["at"]), "age_s": max(0, int(now() - q["at"])), "source": q["source"]}

    # ------------------------------------------------------------ company figures

    def facts(self, id_: str, refresh: bool = True) -> list[dict[str, Any]]:
        r = self.get(id_)
        if r["kind"] != "stock":
            return []
        s = self.db.one("SELECT * FROM fact_state WHERE id=?", (id_,))
        wait = 86400 if s and s["error"] else 5 * 86400
        if s and wait > 86400 and self.db.val("SELECT 1 FROM events WHERE id=? AND kind IN ('split','bonus') AND d BETWEEN date('now','-60 days') AND date('now')", (id_,)):
            wait = 86400                              # share counts move to the new scale some days after a split
        if refresh and not self.st.offline and (not s or now() - (s["fetched_at"] or 0) > wait):
            err = ""
            try:
                rows = self.yahoo.figures(r["yahoo"])
                t = now()
                self.db.many("INSERT OR REPLACE INTO facts(id,metric,period,span,value,cur,source,got_at) VALUES(?,?,?,?,?,?,?,?)",
                             [(id_, x["metric"], x["period"], x["span"], x["value"], x.get("currency") or "", "yahoo", t) for x in rows])
                err = "" if rows else "no figures"
            except SourceError as e:
                err = str(e)
            self.db.x("INSERT OR REPLACE INTO fact_state(id,fetched_at,error) VALUES(?,?,?)", (id_, now(), err))
        return self.db.q("SELECT * FROM facts WHERE id=? ORDER BY period", (id_,))

    def events(self, id_: str | None = None, start: str | None = None, end: str | None = None, limit: int = 60, among: Iterable[str] | None = None) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM events WHERE 1=1", []
        if among is not None:
            sql, args = "SELECT * FROM events WHERE id IN (SELECT value FROM json_each(?))", [jdump(list(among))]
        for cond, v in (("id=?", id_), ("d>=?", start), ("d<=?", end)):
            if v:
                sql += " AND " + cond
                args.append(v)
        rows = self.db.q(sql + " ORDER BY d LIMIT ?", (*args, limit))
        return [{k: e[k] for k in ("id", "d", "kind", "title", "url", "source")} for e in rows]

    # ------------------------------------------------------------ the providers' keys

    def key(self, provider: str) -> str:
        r = self.db.one("SELECT secret,on_ FROM providers WHERE id=?", (provider,))
        return self.vault.open(r["secret"]) if r and r["on_"] and r["secret"] else ""

    def providers(self) -> list[dict[str, Any]]:
        have = {r["id"]: r for r in self.db.q("SELECT * FROM providers")}
        out = []
        for p in keyed.CATALOG:
            r = have.get(p["id"]) or {}
            fresh = (r.get("ok_at") or 0) >= (r.get("error_at") or 0)
            ready = bool(p.get("keyless") or r.get("secret"))
            state = "off" if ready and r and not r.get("on_", 1) else "needs key" if not ready else "working" if r.get("ok_at") and fresh else "trouble" if r.get("error") else "ready"
            out.append({k: p.get(k) for k in ("id", "name", "gives", "about", "url", "field", "free", "best")} | {
                "keyless": bool(p.get("keyless")), "has_key": bool(r.get("secret")), "hint": r.get("hint") or "", "on": bool(r.get("on_", 1)), "state": state,
                "ok_at": iso(r.get("ok_at")), "error": "" if fresh else r.get("error") or "", "calls_today": (r.get("calls") or 0) if r.get("day") == datetime.now(timezone.utc).strftime("%Y-%m-%d") else 0,
                "ms": round(r["ms"]) if r.get("ms") else None})
        return out

    def set_key(self, a: Actor, provider: str, secret: str, check: bool = True) -> dict[str, Any]:
        p = keyed.BY_ID.get(provider)
        if not p or p.get("keyless"):
            raise Invalid("That source doesn't take a key.")
        secret = secret.strip()
        if not 6 <= len(secret) <= 4000 or any(c.isspace() for c in secret):
            raise Invalid("That doesn't look like a key.")
        if check and not self.st.offline:
            try:
                p["test"](self.net, secret)
            except SourceError as e:
                raise Invalid("The key didn't work: " + scrub(str(e), secret)) from e
        from . import changes  # noqa: PLC0415
        with self.db.tx():
            self.db.x("""INSERT INTO providers(id,secret,hint,on_,ok_at) VALUES(?,?,?,1,?) ON CONFLICT(id) DO UPDATE SET secret=excluded.secret, hint=excluded.hint,
          on_=1, error='', ok_at=excluded.ok_at""", (provider, self.vault.lock(secret), "…" + secret[-4:], now() if check else None))
            aid = self.db.log(a, "provider.key", provider)
            changes.record(self.db, a, "provider.updated", f"provider:{provider}", changes.provider_title(provider), "Added a source key", activity_id=aid)
        return next(x for x in self.providers() if x["id"] == provider)

    def drop_key(self, a: Actor, provider: str) -> None:
        from . import changes  # noqa: PLC0415
        with self.db.tx():
            changed = self.db.x("UPDATE providers SET secret=NULL, hint='', error='' WHERE id=? AND secret IS NOT NULL", (provider,)).rowcount
            if changed:
                aid = self.db.log(a, "provider.remove", provider)
                changes.record(self.db, a, "provider.updated", f"provider:{provider}", changes.provider_title(provider), "Removed a source key", activity_id=aid)

    def set_on(self, a: Actor, provider: str, on: bool) -> None:
        if provider not in keyed.BY_ID:
            raise NotFound("No such source.")
        from . import changes  # noqa: PLC0415
        with self.db.tx():
            prev = self.db.val("SELECT on_ FROM providers WHERE id=?", (provider,))
            self.db.x("INSERT INTO providers(id,on_) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET on_=excluded.on_", (provider, int(on)))
            if prev is None or bool(prev) != bool(on):
                aid = self.db.log(a, "provider.on" if on else "provider.off", provider)
                changes.record(self.db, a, "provider.updated", f"provider:{provider}", changes.provider_title(provider), "Switched on" if on else "Switched off", activity_id=aid)

    def web_search(self, words: str, n: int = 8, news: bool = True) -> dict[str, Any]:
        """Search the web through whichever search key there is; without one, Google News headlines."""
        for prov, fn in (("tavily", keyed.tavily), ("exa", keyed.exa), ("brave", keyed.brave)):
            key = self.key(prov)
            if key:
                try:
                    return {"by": prov, "results": fn(self.net, key, words, n, news)}
                except SourceError:
                    continue
        from .news import google_news  # noqa: PLC0415
        return {"by": "google news", "results": google_news(self.net, words, 14)[:n]}
