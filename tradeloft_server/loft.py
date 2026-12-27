"""The research room: puts prices, trends, figures, news and links together into the answers the app and agents ask for."""

from __future__ import annotations

import math
import time
from datetime import date, datetime, timedelta, timezone
from statistics import fmean, pstdev
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

from . import changes, company, outlook, ripple, trend
from .bus import Bus
from .config import Settings
from .db import DB, Actor, Conflict, Invalid, NotFound, iso, jdump, jload, now
from .market import BENCH, IST, Market
from .news import News
from .portfolio import Portfolio
from .watch import Watches, session_words

SECTORS = ["BANKNIFTY", "NIFTYIT", "NIFTYFIN", "NIFTYAUTO", "NIFTYPHARMA", "NIFTYFMCG", "NIFTYMETAL", "NIFTYENERGY", "NIFTYREALTY", "NIFTYPSUBANK", "NIFTYINFRA", "NIFTYCONSUM"]
TAPE = ["IDX:NIFTY50", "IDX:SENSEX", "IDX:BANKNIFTY", "IDX:MIDCAP150", "IDX:SMALLCAP250", "IDX:INDIAVIX", "IDX:SP500", "IDX:NASDAQ", "DRV:BRENT", "DRV:GOLD", "DRV:USDINR", "DRV:US10Y"]
CORE = [f"IDX:{x}" for x in SECTORS] + TAPE + ["IDX:NIFTY500", "IDX:SOX", "IDX:VIX", "IDX:SHANGHAI", "IDX:HANGSENG", "IDX:NIKKEI"]
SPANS = {"1M": 31, "3M": 92, "6M": 183, "1Y": 365, "3Y": 1096, "5Y": 1826, "10Y": 3652}
SHOW = ["pe", "pb", "mcap", "roe", "roce", "margin", "debt_equity", "sales_3y", "profit_3y", "sales_yoy", "profit_yoy", "yield", "fcf_yield", "cash_profit"]


NY = ZoneInfo("America/New_York")


class Loft:
    def __init__(self, db: DB, m: Market, news: News, bus: Bus, st: Settings, ai: Any) -> None:
        self.db, self.m, self.news, self.bus, self.st, self.ai = db, m, news, bus, st, ai
        self._bench: dict[str, tuple[str, dict[str, float]]] = {}
        self._spread: tuple[float, dict[str, tuple[float, float]]] = (0.0, {})
        self._exp: dict[str, tuple[float, dict[str, Any]]] = {}
        if not db.val("SELECT 1 FROM lists LIMIT 1"):
            db.x("INSERT INTO lists(name,created_at) VALUES('Watchlist',?)", (time.time(),))
        self.portfolio = Portfolio(self)
        self.watches = Watches(db, m, self)
        self.agents: Any = None                     # set by the app
        self.picks: Any = None

    def session(self) -> dict[str, Any]:
        return {"state": "open", "label": "Demo market: invented companies, made-up prices", "next_open": None} if self.st.demo else session_words(time.time())

    # ------------------------------------------------------------ lists

    def lists(self, span: changes.Span | None = None) -> list[dict[str, Any]]:
        more, args = span.sql("l.created_at", "COALESCE(l.updated_at, l.created_at)") if span else ("", [])
        rows = self.db.q(
            f"SELECT l.*, (SELECT COUNT(*) FROM list_items WHERE list=l.id) AS n FROM lists l WHERE l.trashed_at IS NULL{more} ORDER BY l.pos, l.id",
            args,
        )
        return [{"id": r["id"], "name": r["name"], "count": r["n"], "created_at": iso(r["created_at"]), "updated_at": iso(r["updated_at"] or r["created_at"])} for r in rows]

    def list_id(self, which: str | int | None) -> int:
        """A list by number or name; the first one when nothing is said."""
        rows = self.lists()
        for r in rows:
            if which in (None, "", 0) or str(which) == str(r["id"]) or str(which).lower() == r["name"].lower():
                return r["id"]
        raise NotFound(f"No list called '{which}'.")

    def new_list(self, a: Actor, name: str) -> dict[str, Any]:
        name = name.strip()[:60]
        if not name:
            raise Invalid("Give the list a name.")
        if any(r["name"].lower() == name.lower() for r in self.lists()):
            raise Conflict("There is a list with that name.")
        t = now()
        with self.db.tx():
            n = self.db.x("INSERT INTO lists(name,pos,created_at,updated_at) VALUES(?,(SELECT COALESCE(MAX(pos),0)+1 FROM lists),?,?)", (name, t, t)).lastrowid
            aid = self.db.log(a, "list.add", str(n), {"name": name}, {"do": "trash", "table": "lists", "id": n})
            changes.record(self.db, a, "list.created", f"list:{n}", changes.safe_title(name, "Watchlist"), "Created a list", activity_id=aid, at=t)
        return next(r for r in self.lists() if r["id"] == n)

    def rename_list(self, a: Actor, n: int, name: str) -> dict[str, Any]:
        old = self.db.one("SELECT * FROM lists WHERE id=? AND trashed_at IS NULL", (n,))
        clean = name.strip()[:60]
        if not old or not clean:
            raise NotFound("No such list.")
        if clean != old["name"]:
            t = now()
            with self.db.tx():
                self.db.x("UPDATE lists SET name=?, updated_at=? WHERE id=?", (clean, t, n))
                aid = self.db.log(a, "list.rename", str(n), {"name": clean}, {"do": "restore", "table": "lists", "id": n, "row": {"name": old["name"]}})
                changes.record(self.db, a, "list.updated", f"list:{n}", changes.safe_title(clean, "Watchlist"), "Renamed a list", activity_id=aid, at=t)
        return next(r for r in self.lists() if r["id"] == n)

    def drop_list(self, a: Actor, n: int) -> None:
        if len(self.lists()) < 2:
            raise Invalid("Keep at least one list.")
        old = self.db.one("SELECT * FROM lists WHERE id=? AND trashed_at IS NULL", (n,))
        if not old:
            raise NotFound("No such list.")
        t = now()
        with self.db.tx():
            self.db.x("UPDATE lists SET trashed_at=?, updated_at=? WHERE id=? AND trashed_at IS NULL", (t, t, n))
            aid = self.db.log(a, "list.remove", str(n), {}, {"do": "untrash", "table": "lists", "id": n})
            changes.record(self.db, a, "list.deleted", f"list:{n}", changes.safe_title(old["name"], "Watchlist"), "Moved to the trash", activity_id=aid, at=t)

    def follow(self, a: Actor, texts: list[str], which: str | int | None = None, note: str = "") -> dict[str, Any]:
        n, added = self.list_id(which), []
        ids = self.m.ids(texts)
        t = now()
        with self.db.tx():
            for i in ids:
                q = self.m.quote(i)
                if self.db.x("INSERT OR IGNORE INTO list_items(list,id,note,pos,added_at,added_by,added_price) VALUES(?,?,?,(SELECT COALESCE(MAX(pos),0)+1 FROM list_items WHERE list=?),?,?,?)",
                             (n, i, note[:300], n, t, a.who, q["price"] if q else None)).rowcount:
                    added.append(i)
                    aid = self.db.log(a, "list.follow", i, {"list": n}, {"do": "delete_item", "list": n, "id": i})
                    changes.record(self.db, a, "list.updated", f"list:{n}", changes.stock_name(self.db, i), "Followed", activity_id=aid, at=t)
            if added:
                self.db.x("UPDATE lists SET updated_at=? WHERE id=?", (t, n))
                self.db.after(lambda: self.bus.publish({"kind": "follow", "ids": added}))
        return {"added": added, "list": n}

    def unfollow(self, a: Actor, texts: list[str], which: str | int | None = None) -> int:
        n, gone = self.list_id(which), 0
        ids = self.m.ids(texts)
        t = now()
        with self.db.tx():
            for i in ids:
                row = self.db.one("SELECT * FROM list_items WHERE list=? AND id=?", (n, i))
                if row:
                    self.db.x("DELETE FROM list_items WHERE list=? AND id=?", (n, i))
                    aid = self.db.log(a, "list.unfollow", i, {"list": n}, {"do": "insert", "table": "list_items", "row": row})
                    changes.record(self.db, a, "list.updated", f"list:{n}", changes.stock_name(self.db, i), "Stopped following", activity_id=aid, at=t)
                    gone += 1
            if gone:
                self.db.x("UPDATE lists SET updated_at=? WHERE id=?", (t, n))
        return gone

    def note_item(self, a: Actor, which: int, id_: str, note: str) -> None:
        old = self.db.one("SELECT * FROM list_items WHERE list=? AND id=?", (which, id_))
        if not old:
            raise NotFound("It isn't on that list.")
        with self.db.tx():
            self.db.x("UPDATE list_items SET note=? WHERE list=? AND id=?", (note.strip()[:300], which, id_))
            self.db.x("UPDATE lists SET updated_at=? WHERE id=?", (now(), which))

    def followed(self, which: int | None = None) -> list[str]:
        """What is on a list; without one, everything on any list and everything in the portfolio."""
        ids = [r["id"] for r in self.db.q("SELECT i.id, MIN(i.pos) AS p FROM list_items i JOIN lists l ON l.id=i.list WHERE l.trashed_at IS NULL AND (? IS NULL OR i.list=?) GROUP BY i.id ORDER BY MIN(l.pos), p", (which, which))]
        return ids if which is not None else list(dict.fromkeys(ids + self.portfolio.held()))

    # ------------------------------------------------------------ one instrument

    def bench(self, market: str) -> dict[str, float]:
        i = BENCH.get(market, BENCH["WORLD"])
        bars = self.m.bars(i, "10y")
        mark = bars[-1]["d"] + str(len(bars)) if bars else ""
        if self._bench.get(i, ("",))[0] != mark or not mark:
            self._bench[i] = (mark, {b["d"]: b["c"] for b in bars})
        return self._bench[i][1]

    def trend(self, id_: str, live: bool = False, save: bool = True) -> dict[str, Any]:
        """The trend on finished days; with `live`, also what it would be if today closed at this price."""
        r, bars = self.m.get(id_), self.m.bars(id_)
        if r["id"] == "IDX:INDIAVIX" or r["id"] == "IDX:VIX":
            return {"state": "none", "word": "Not a price trend", "since": None, "days": 0, "checks": [], "turns": [], "for": 0, "against": 0, "early": None, "note": "A fear gauge has no trend to follow."}
        b = self.bench(r["market"]) if r["id"] != BENCH.get(r["market"]) and r["kind"] in ("stock", "etf", "index") else None
        t = trend.read(bars, b)
        t["id"] = id_
        if save and t["state"] != "none":
            self.db.x("INSERT INTO trends(id,state,since,votes,d,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state, since=excluded.since, votes=excluded.votes, d=excluded.d, updated_at=excluded.updated_at",
                      (id_, t["state"], t["since"], jdump({"for": t["for"], "against": t["against"], "move": t["move"]}), t["d"], time.time()))
            self.db.many("INSERT OR IGNORE INTO trend_turns(id,d,was,state,price) VALUES(?,?,?,?,?)", [(id_, x["d"], x["was"], x["state"], x["price"]) for x in t["turns"]])
        day = self.unfinished(id_, bars) if live else None
        if day:
            x = trend.read(bars + [day], b)
            t["if_closed_now"] = {"state": x["state"], "word": x["word"], "for": x["for"], "against": x["against"], "price": day["c"]}
        return t

    def unfinished(self, id_: str, bars: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Today so far as one more bar, when there is a live price newer than the last finished day."""
        q = self.m.quote(id_) if bars else None
        if not q or q["source"] == "daily":
            return None
        zone = {"IN": IST, "US": NY}.get(self.m.get(id_)["market"], timezone.utc)
        d, p = datetime.fromisoformat(q["at"].replace("Z", "+00:00")).astimezone(zone).date().isoformat(), q["price"]
        if d <= bars[-1]["d"]:
            return None
        return {"d": d, "o": q["open"] or p, "h": max(q["high"] or p, p), "l": min(q["low"] or p, p), "c": p, "v": q["volume"] or 0, "tr": p}

    def when(self, q: dict[str, Any] | None, market: str = "IN") -> str:
        """The day a price belongs to, in words: today, yesterday, on 18 Dec."""
        if not q or not q.get("at"):
            return "today"
        zone = {"IN": IST, "US": NY}.get(market, timezone.utc)
        d, now = datetime.fromisoformat(q["at"].replace("Z", "+00:00")).astimezone(zone).date(), datetime.fromtimestamp(time.time(), zone).date()
        return "today" if d >= now else "yesterday" if (now - d).days == 1 else f"on {d.day} {d:%b}"

    def spread(self) -> dict[str, tuple[float, float]]:
        if time.time() - self._spread[0] > 1800:
            rows = [jload(r["row"], {}).get("signals") or {} for r in self.db.q("SELECT row FROM screen")]
            self._spread = (time.time(), outlook.spread_of(rows))
        return self._spread[1]

    def view(self, id_: str, own: dict[str, Any] | None = None) -> dict[str, Any]:
        r, bars = self.m.get(id_), self.m.bars(id_, "10y")
        if len(bars) < 30:
            raise Invalid(f"Not enough price history for {r['name']} yet.")
        c = company.ratios(self.m, id_) if r["kind"] == "stock" else {"metrics": {}}
        v = outlook.view(bars, self.bench(r["market"]), r["market"], c, self.trend(id_), self.spread() if r["market"] == "IN" else {}, own)
        if not own:
            self.db.x("INSERT OR REPLACE INTO views(id,d,view,made_at) VALUES(?,?,?,?)", (id_, v["d"], jdump({"price": v["price"], "horizons": [{k: h[k] for k in ("h", "lean", "word", "chance")} for h in v["horizons"]]}), time.time()))
        return v

    def explain(self, id_: str) -> dict[str, Any]:
        """Why did it move today? The market's part first, then its sector's, then a story from the same hours, else 'no clear reason'."""
        q = self.m.quote(id_)
        if not q or q["pct"] is None:
            return {"text": "No price for today.", "pct": None, "times": None, "parts": [], "stories": []}
        hit = self._exp.get(id_)
        if hit and time.time() - hit[0] < 60 and hit[1]["pct"] == q["pct"]:
            return hit[1]
        r = self.m.get(id_)
        ix = BENCH.get(r["market"], BENCH["WORLD"])
        sec = "IDX:" + self.m.seed_doc["sector_index"][r["sector"]] if r["market"] == "IN" and r["sector"] in self.m.seed_doc["sector_index"] else None
        parts: list[dict[str, Any]] = []
        rest, times = q["pct"], None
        for who in [w for w in (sec, ix) if w and w != id_ and r["kind"] != "crypto"][:1]:      # a coin trades when shares don't
            b, sd = self.beta(id_, who)
            o = self.m.quote(who)
            if o and o["pct"] is not None and b is not None:
                part = b * o["pct"]
                parts.append({"id": who, "name": self.m.get(who)["name"], "pct": round(o["pct"], 2), "part": round(part, 2), "beta": round(b, 2)})
                rest = q["pct"] - part
                times = abs(rest) / sd if sd else None
        since = time.time() - 40 * 3600
        stories = [s for s in self.news.list([id_], since=since, limit=8) if any(self.news.by_rule(s))][:3]
        day = self.when(q, r["market"])
        t = f"{q['pct']:+.1f}% {day}."
        if parts:
            p = parts[0]
            big = abs(p["part"]) >= abs(q["pct"]) * 0.6 and p["part"] * q["pct"] > 0
            t += f" {p['name']} {'is' if day == 'today' else 'was'} {p['pct']:+.1f}%, " + ("which explains most of it." if big else f"which explains about {p['part']:+.1f} points; {rest:+.1f} is its own.")
        else:
            big = False
        if not big and abs(q["pct"]) >= 1:
            t += f" Around the same time: “{stories[0]['title']}” ({stories[0]['source']})." if stories else " No clear reason found in filings or news."
        out = {"text": t, "pct": q["pct"], "own": round(rest, 2), "times": round(times, 1) if times else None, "parts": parts, "stories": stories}
        self._exp[id_] = (time.time(), out)
        return out

    def beta(self, a: str, b: str, n: int = 120) -> tuple[float | None, float | None]:
        """How much `a` moves for 1% in `b`, and the normal size of a day once that is taken out."""
        rows = self.db.q("SELECT x.c AS a, y.c AS b FROM bars x JOIN bars y ON y.id=? AND y.d=x.d WHERE x.id=? ORDER BY x.d DESC LIMIT ?", (b, a, n + 1))
        if len(rows) < 40:
            return None, None
        ra = [math.log(p["a"] / q["a"]) for p, q in zip(rows, rows[1:])]
        rb = [math.log(p["b"] / q["b"]) for p, q in zip(rows, rows[1:])]
        ma, mb = fmean(ra), fmean(rb)
        var = sum((x - mb) ** 2 for x in rb)
        k = sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / var if var else 0.0
        return k, pstdev([x - k * y for x, y in zip(ra, rb)]) * 100

    def tile(self, id_: str, names: dict[str, Any], quotes: dict[str, Any], trends: dict[str, Any]) -> dict[str, Any]:
        """What a watchlist row needs."""
        r = names[id_]
        bars = self.db.q("SELECT d,c FROM bars WHERE id=? ORDER BY d DESC LIMIT 63", (id_,))[::-1]
        spark, q = [x["c"] for x in bars], quotes.get(id_)
        if q and bars:
            spark = (spark if self.m.quote_day(r, q) > bars[-1]["d"] else spark[:-1]) + [q["price"]]
        t = trends.get(id_)
        ret = {k: round((spark[-1] / spark[-1 - n] - 1) * 100, 1) if len(spark) > n else None for k, n in ((("1W", 7), ("1M", 30)) if r["kind"] == "crypto" else (("1W", 5), ("1M", 21)))}
        votes = jload(t["votes"], {}) if t else {}
        return self.m.out(r) | {"quote": q, "trend": {"state": t["state"], "word": trend.WORDS[t["state"]], "since": t["since"], "for": votes.get("for"), "against": votes.get("against"), "move": votes.get("move")} if t else None, "spark": spark, "past": ret}

    def tiles(self, ids: list[str]) -> list[dict[str, Any]]:
        names, quotes = self.m.names(ids), self.m.quotes(ids)
        trends = {t["id"]: t for t in self.db.q("SELECT * FROM trends")}
        return [self.tile(i, names, quotes, trends) for i in ids if i in names]

    def watchlist(self, which: str | int | None = None) -> dict[str, Any]:
        n = self.list_id(which)
        rows = {r["id"]: r for r in self.db.q("SELECT * FROM list_items WHERE list=?", (n,))}
        out = self.tiles(self.followed(n))
        t = datetime.now(IST).date()
        soon = {e["id"]: e for e in reversed(self.m.events(None, t.isoformat(), (t + timedelta(days=21)).isoformat(), 900, among=rows)) if e["id"] in rows}
        for x in out:
            i = rows[x["id"]]
            i["added_price"] = i["added_price"] / self.m.growth(x["id"], datetime.fromtimestamp(i["added_at"], IST).date().isoformat()) if i["added_price"] else i["added_price"]
            x |= {"note": i["note"], "added_at": iso(i["added_at"]), "added_price": i["added_price"], "since_added": round((x["quote"]["price"] / i["added_price"] - 1) * 100, 1) if x["quote"] and i["added_price"] else None,
                  "next": soon.get(x["id"]), "news": self.news.mood(x["id"], 2)}
        return {"list": next(r for r in self.lists() if r["id"] == n), "items": out, "session": self.session(), "when": self.when(self.m.quote("IDX:NIFTY50"))}

    def stock(self, text: str) -> dict[str, Any]:
        """Everything about one instrument on one page."""
        r = self.m.resolve(text)
        i = r["id"]
        q = self.m.quote(i)
        if (not q or q["age_s"] > 120) and not self.st.offline and self.m.live(r):
            self.m.refresh_quotes([i])
        bars = self.m.bars(i, "10y")
        comp = company.ratios(self.m, i) if r["kind"] == "stock" else {"have": False, "metrics": {}, "years": [], "quarters": [], "note": ""}
        view = self.view(i) if len(bars) >= 30 and r["kind"] != "crypto" else None      # the odds were measured on shares, never on coins
        today = datetime.now(IST).date().isoformat()
        ducks = self.ducks(i)
        return {"instrument": self.m.out(r), "quote": self.m.quote(i), "trend": self.trend(i, live=True), "view": view, "company": comp, "peers": self.peers(i, comp) if r["kind"] == "stock" else [],
                "explain": self.explain(i), "news": self.news.list([i], limit=14), "ripple": ripple.for_stock(self.m, i), "next": self.m.events(i, today, None, 6), "past_events": self.m.events(i, None, today, 400)[-8:][::-1],
                "ducks": ducks, "on_lists": [x["list"] for x in self.db.q("SELECT list FROM list_items WHERE id=?", (i,))], "alerts": self.watches.alerts(6, id_=i),
                "pages": self.pages_about(i), "decisions": self.decisions(i), "why_it_matters": self.reach(i), "notice": self.m.notice(r), "holding": self.portfolio.one(i)}

    def reach(self, id_: str) -> list[dict[str, Any]]:
        """For a commodity or a foreign index: the Indian sectors it moves."""
        w = ripple.move(self.m, id_)
        return [{"name": x["name"], "members": x["members"], "beta": x["beta"], "t": x["t"], "lag": x["lag"], "why": x["why"], "direct": x["direct"], "usual_pct": round(x["beta"] * w, 2) if w is not None else None} for x in ripple.links(self.m) if x["driver"] == id_]

    def peers(self, id_: str, comp: dict[str, Any], n: int = 6) -> list[dict[str, Any]]:
        r = self.m.get(id_)
        if not r["sector"]:
            return []
        rows = self.db.q("SELECT i.*, s.row FROM instruments i LEFT JOIN screen s ON s.id=i.id WHERE i.market=? AND i.sector=? AND i.kind='stock' AND i.id<>? AND (i.groups LIKE '%nifty500%' OR i.market='US' OR i.groups LIKE '%nifty50%')", (r["market"], r["sector"], id_))
        for x in rows:
            x["_row"] = jload(x["row"], {}) or {}
        me = (jload(self.db.val("SELECT row FROM screen WHERE id=?", (id_,)), {}) or {}).get("value_cr") or 0
        basket = next((set(b["members"]) for b in ripple.baskets(self.m).values() if id_ in b["members"] and len(b["members"]) > 1), set())
        rows.sort(key=lambda x: (x["id"] not in basket, abs(math.log((x["_row"].get("value_cr") or 0.01) / (me or 1)))))
        quotes = self.m.quotes([x["id"] for x in rows[:n]])
        return [self.m.out(x) | {"quote": quotes.get(x["id"]), "trend": x["_row"].get("trend"), "past": x["_row"].get("past")} for x in rows[:n]]

    def chart(self, id_: str, span: str = "1Y") -> dict[str, Any]:
        r = self.m.get(id_)
        if span in ("1D", "5D"):
            return {"id": id_, "span": span, "intraday": True, **self.m.intraday(id_, span.lower()), "prev": (self.m.quote(id_) or {}).get("prev")}
        bars = self.m.bars(id_, "10y")
        days = SPANS.get(span, 365)
        start = (date.today() - timedelta(days=days)).isoformat()
        v, ok, p = trend.checks(bars, None) if len(bars) > 20 else (None, None, {})
        k = next((j for j, b in enumerate(bars) if b["d"] >= start), 0) if span != "MAX" else 0
        clean = lambda a: [None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 4) for x in a]  # noqa: E731
        t = self.trend(id_, save=False)
        day = self.unfinished(id_, bars)  # the averages and the strip cover finished days only
        ev = [e for e in self.m.events(id_, bars[k]["d"] if bars else None, None, 200) if e["kind"] in ("dividend", "split", "bonus", "results")]
        return {"id": id_, "span": span, "currency": r["currency"], "live": bool(day), "bars": [[b["d"], b["o"], b["h"], b["l"], b["c"], b["v"]] for b in bars[k:] + ([day] if day else [])],
                "s50": clean(p["s50"][k:]) if p else [], "s200": clean(p["s200"][k:]) if p else [], "turns": [x for x in t["turns"] if bars and x["d"] >= bars[k]["d"]], "strip": t.get("strip") or [], "events": ev}

    # ------------------------------------------------------------ several side by side

    def compare(self, texts: list[str], span: str = "1Y") -> dict[str, Any]:
        ids = self.m.ids(texts)
        if not 2 <= len(ids) <= 8:
            raise Invalid("Compare 2 to 8 at a time.")
        self.m.many_bars(ids, "10y")
        names, quotes = self.m.names(ids), self.m.quotes(ids)
        out, comps = [], {}
        for i in ids:
            comps[i] = company.ratios(self.m, i) if names[i]["kind"] == "stock" else {"metrics": {}, "note": ""}
            v = self.view(i)
            t = self.trend(i, live=True)
            out.append(self.m.out(names[i]) | {"quote": quotes.get(i), "trend": {k: t.get(k) for k in ("state", "word", "since", "days", "for", "against", "move", "early")}, "horizons": v["horizons"], "past": v["past"], "swing": v["swing"], "worst_fall": v["worst_fall"],
                                               "metrics": comps[i]["metrics"], "health": v["health"], "basis": comps[i].get("basis"), "split": self.split(i, comps[i]), "news": self.news.mood(i, 7), "ripple": ripple.for_stock(self.m, i)[:2],
                                               "next": next(iter(self.m.events(i, datetime.now(IST).date().isoformat(), None, 1)), None)})
        table = []
        for k in SHOW:
            vals = {i: (comps[i]["metrics"].get(k) or {}).get("value") for i in ids}
            if sum(v is not None for v in vals.values()) >= 1:
                lab = company.LABELS[k]
                table.append({"key": k, "label": lab[0], "unit": lab[1], "about": lab[2], "values": vals, "place": outlook.rank(vals, k) if k != "mcap" else {}})
        return {"ids": ids, "items": out, "best": self.best(out), "table": table, "correlation": self.correlation(ids), "lines": self.lines(ids, span), "span": span, "same_currency": len({x["currency"] for x in out}) == 1}

    @staticmethod
    def best(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Best of the row per horizon, only when the lead is bigger than noise."""
        out: dict[str, dict[str, Any]] = {}
        for k, h in enumerate(outlook.HORIZONS):
            rows = [(x["id"], x["horizons"][k]) for x in items]
            if h in ("5Y", "10Y"):
                xs = sorted(((r["range"]["mid_pct"], i) for i, r in rows if r["range"] and "mid_pct" in r["range"]), reverse=True)
                gap, need, unit = 3.0, "3 points a year", "% a year in the middle case"
            else:
                xs = sorted(((r["chance"], i) for i, r in rows if r["chance"] is not None), reverse=True)
                gap, need, unit = 2.5, "2.5 in 100", " in 100"
            if len(xs) > 1 and xs[0][0] - xs[1][0] >= gap:
                out[h] = {"id": xs[0][1], "why": f"{xs[0][0]:.0f}{unit}, ahead by more than {need}"}
            else:
                out[h] = {"id": None, "why": "Too close to call" if len(xs) > 1 else "Not enough to compare"}
        return out

    def split(self, id_: str, comp: dict[str, Any]) -> dict[str, Any] | None:
        """Where three years of return came from: profit growth, a higher or lower price for that profit, and dividends."""
        bars, m = self.m.bars(id_, "10y"), {k: v["value"] for k, v in (comp.get("metrics") or {}).items()}
        if len(bars) < 740 or m.get("profit_3y") is None:
            return None
        start = (date.fromisoformat(bars[-1]["d"]) - timedelta(days=1096)).isoformat()
        a = next(b for b in bars if b["d"] >= start)
        yr = lambda x, y: ((y / x) ** (1 / 3) - 1) * 100  # noqa: E731
        price, total = yr(a["c"], bars[-1]["c"]), yr(a["tr"], bars[-1]["tr"])
        dil = m.get("dilution") or 0
        eps = ((1 + m["profit_3y"] / 100) / (1 + dil / 100) ** (1 / 3) - 1) * 100
        return {"years": 3, "total": round(total, 1), "profit": round(eps, 1), "price_paid": round(((1 + price / 100) / (1 + eps / 100) - 1) * 100, 1), "dividends": round(total - price, 1)}

    def correlation(self, ids: list[str], n: int = 252) -> dict[str, Any]:
        """How much they move together, on days that both traded in the last year."""
        rows = {i: {b["d"]: b["c"] for b in self.m.bars(i, refresh=False)[-n - 1:]} for i in ids}
        pairs = []
        for x in range(len(ids)):
            for y in range(x):
                a, b = rows[ids[x]], rows[ids[y]]
                days = sorted(set(a) & set(b))
                if len(days) > 60:
                    p = np.diff(np.log([[a[d], b[d]] for d in days]), axis=0)
                    pairs.append({"a": ids[y], "b": ids[x], "r": round(float(np.corrcoef(p.T)[0, 1]), 2), "days": len(days)})
        return {"pairs": pairs, "note": "1 means they move as one, 0 that they have nothing to do with each other."}

    def lines(self, ids: list[str], span: str) -> dict[str, Any]:
        """Total return from one shared start day, so nobody gets a head start."""
        rows = {i: self.m.bars(i, "10y", refresh=False) for i in ids}
        want = (date.today() - timedelta(days=SPANS.get(span, 365))).isoformat()
        start = max([want] + [r[0]["d"] for r in rows.values() if r])
        step = 1 if SPANS.get(span, 365) <= 366 else 5 if SPANS.get(span, 365) <= 1900 else 10
        out = {}
        for i, r in rows.items():
            r = [b for b in r if b["d"] >= start]
            if r:
                pick = r[:-1][::step] + [r[-1]]
                out[i] = [[b["d"], round((b["tr"] / r[0]["tr"] - 1) * 100, 2)] for b in pick]
        return {"start": start, "asked": want, "shortened": start > (date.today() - timedelta(days=SPANS.get(span, 365) - 8)).isoformat(), "series": out}

    # ------------------------------------------------------------ the whole market

    def regime(self) -> dict[str, Any]:
        """The market's weather, by the user's own swing rules: NIFTY against its averages, and the fear gauge."""
        bars = self.m.bars("IDX:NIFTY50", "10y")
        if len(bars) < 210:
            return {"label": "Unknown", "size": 0.75, "text": "No NIFTY history yet."}
        from .swing import ind  # noqa: PLC0415
        c = [b["c"] for b in bars]
        e, s = ind.ema(c, 50), ind.sma(c, 200)
        up = e[-1] > e[-11]
        label, size = ("Uptrend", 1.0) if c[-1] > e[-1] and c[-1] > s[-1] and up else ("Downtrend", 0.5) if c[-1] < e[-1] and c[-1] < s[-1] and not up else ("Mixed", 0.75)
        vix = self.m.quote("IDX:INDIAVIX")
        v = vix["price"] if vix else None
        fear = None if v is None else "calm" if v < 13 else "normal" if v < 18 else "raised" if v < 24 else "high"
        size *= {"raised": 0.85, "high": 0.7}.get(fear or "", 1)
        return {"label": label, "size": round(size, 2), "vix": v, "fear": fear, "close": c[-1], "d": bars[-1]["d"], "ema50": round(e[-1], 1), "sma200": round(s[-1], 1),
                "text": f"NIFTY is {'above' if c[-1] > e[-1] else 'below'} its 50-day average ({'rising' if up else 'falling'}) and {'above' if c[-1] > s[-1] else 'below'} its 200-day average." + (f" Fear is {fear} (India VIX {v:.1f})." if v else "")}

    def breadth(self) -> dict[str, Any]:
        rows = self.db.q("SELECT price,prev,at FROM quotes WHERE id LIKE 'NSE:%' AND prev>0 AND got_at>?", (time.time() - 4 * 86400,))
        newest = max((r["at"] for r in rows), default=0)
        rows = [r for r in rows if r["at"] > newest - 86400]
        up, dn = sum(r["price"] > r["prev"] for r in rows), sum(r["price"] < r["prev"] for r in rows)
        scr = [jload(r["row"], {}) for r in self.db.q("SELECT row FROM screen")]
        n = max(1, len(scr))
        return {"up": up, "down": dn, "same": len(rows) - up - dn, "at": iso(newest) if newest else None, "above50": round(100 * sum(bool(s.get("above50")) for s in scr) / n) if scr else None,
                "above200": round(100 * sum(bool(s.get("above200")) for s in scr) / n) if scr else None, "looked": len(scr), "states": {k: sum(s.get("trend") == k for s in scr) for k in ("up", "weakening", "recovering", "down")}}

    def sectors(self) -> list[dict[str, Any]]:
        ids = [f"IDX:{x}" for x in SECTORS]
        names, quotes = self.m.names(ids), self.m.quotes(ids)
        out = []
        for i in ids:
            bars = self.db.q("SELECT d,c FROM bars WHERE id=? ORDER BY d DESC LIMIT 253", (i,))
            t = self.db.one("SELECT state,since FROM trends WHERE id=?", (i,))
            q = quotes.get(i)
            c = [b["c"] for b in bars]
            if q:
                c = [q["price"]] + (c if not bars or self.m.quote_day(names[i], q) > bars[0]["d"] else c[1:])
            now = c[0] if c else None
            ret = {k: round((now / c[n] - 1) * 100, 1) if now and len(c) > n else None for k, n in (("1W", 5), ("1M", 21), ("3M", 63), ("1Y", 252))}
            out.append({"id": i, "name": names[i]["name"].replace("NIFTY ", ""), "quote": q, "past": ret, "trend": t["state"] if t else None, "since": t["since"] if t else None})
        return sorted(out, key=lambda x: -((x["quote"] or {}).get("pct") or -99))

    def movers(self, n: int = 8, group: str = "nifty500") -> dict[str, list[dict[str, Any]]]:
        rows = self.db.q("SELECT i.id,i.symbol,i.name,i.sector,q.price,q.prev,q.volume,q.at,q.source,q.open,q.high,q.low,q.got_at FROM quotes q JOIN instruments i ON i.id=q.id WHERE i.groups LIKE ? AND q.prev>0 AND q.at>? ", (f'%"{group}"%', time.time() - 4 * 86400))
        rows.sort(key=lambda r: r["price"] / r["prev"])
        one = lambda r: {"id": r["id"], "symbol": r["symbol"], "name": r["name"], "sector": r["sector"], "quote": self.m.quote_out(r)}  # noqa: E731
        return {"up": [one(r) for r in rows[::-1][:n] if r["price"] > r["prev"]], "down": [one(r) for r in rows[:n] if r["price"] < r["prev"]]}

    def market(self) -> dict[str, Any]:
        names, quotes = self.m.names(TAPE), self.m.quotes(TAPE)
        val = {r["metric"]: r["value"] for r in self.db.q("SELECT metric,value FROM facts WHERE id='IDX:NIFTY50' AND span='D' ORDER BY period")}
        return {"session": self.session(), "tape": [self.m.out(names[i]) | {"quote": quotes.get(i)} for i in TAPE if i in names], "regime": self.regime(), "breadth": self.breadth(), "sectors": self.sectors(),
                "movers": self.movers(), "drivers": ripple.drivers(self.m), "ripple": ripple.about(), "valuation": {"pe": val.get("PeRatio"), "pb": val.get("PbRatio"), "yield": val.get("DividendYield")}, "when": self.when(quotes.get("IDX:NIFTY50"))}

    # ------------------------------------------------------------ what changed since last time

    def today(self, uid: int, mark: bool = True) -> dict[str, Any]:
        """The first screen: only what is new, then a plain line for everything that isn't."""
        key = f"seen:{uid}"
        seen = self.db.meta(key) or {}
        last, prev = seen.get("last") or 0, seen.get("prev") or time.time() - 86400
        if mark:
            if time.time() - last > 1800:                # a new visit, not a refresh
                prev = last or prev
            self.db.set_meta(key, {"last": time.time(), "prev": prev})
        ids = self.followed()
        names = self.m.names(ids)
        turns = [t for t in self.db.q("SELECT * FROM trend_turns WHERE d>=? ORDER BY d DESC", (datetime.fromtimestamp(min(prev, time.time() - 20 * 3600), IST).date().isoformat(),)) if t["id"] in names]
        tiles = self.tiles(ids)
        moved = []
        for t in tiles:
            q = t["quote"]
            if q and q["pct"] is not None and q["age_s"] < 26 * 3600 and abs(q["pct"]) >= 1.2:
                e = self.explain(t["id"])
                if (e["times"] or 0) >= 1.6 or abs(q["pct"]) >= 4:
                    moved.append({k: t[k] for k in ("id", "symbol", "name", "quote", "trend", "spark")} | {"text": e["text"], "times": e["times"]})
        moved.sort(key=lambda x: -(x["times"] or 0))
        news = [n for n in self.news.list(ids, since=max(prev, time.time() - 2 * 86400), limit=60) if n["event"] or n["lean"] or n["kind"] == "filing"][:8]
        t0 = datetime.now(IST).date()
        coming = [e | {"name": names[e["id"]]["name"], "symbol": names[e["id"]]["symbol"]} for e in self.m.events(None, t0.isoformat(), (t0 + timedelta(days=10)).isoformat(), 900, among=names) if e["id"] in names][:10]
        touched = {t["id"] for t in turns} | {x["id"] for x in moved} | {a["id"] for n in news for a in n["about"]}
        quiet = [i for i in ids if i not in touched]
        drafts = self.db.q("SELECT id,slug,title,kind,by_,updated_at FROM pages WHERE status='draft' AND via<>'web' AND trashed_at IS NULL ORDER BY updated_at DESC LIMIT 6")
        return {"since": iso(prev), "session": self.session(), "regime": self.regime(), "tape": self.tiles(TAPE[:3] + ["DRV:BRENT", "DRV:USDINR", "IDX:SP500"]),
                "turns": [{"id": t["id"], "name": names[t["id"]]["name"], "symbol": names[t["id"]]["symbol"], "d": t["d"], "was": t["was"], "state": t["state"], "word": trend.WORDS[t["state"]], "price": t["price"]} for t in turns],
                "moved": moved[:8], "news": news, "coming": coming, "alerts": self.watches.alerts(12, unread=True), "drafts": [{"id": d["id"], "slug": d["slug"], "title": d["title"], "kind": d["kind"], "by": d["by_"], "at": iso(d["updated_at"])} for d in drafts],
                "slipping": self.slipping(), "drivers": [d for d in ripple.drivers(self.m) if d["size"] >= 0.8][:4], "following": len(ids), "quiet": len(quiet), "tasks": self.agents.list("open") if self.agents else [], "portfolio": self.portfolio.brief()}

    # filled in by research.py
    def ducks(self, id_: str) -> list[dict[str, Any]]:
        return []

    def slipping(self) -> list[dict[str, Any]]:
        return []

    def pages_about(self, id_: str) -> list[dict[str, Any]]:
        return []

    def decisions(self, id_: str | None = None) -> list[dict[str, Any]]:
        return []
