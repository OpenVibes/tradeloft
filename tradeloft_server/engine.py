"""The part that keeps working while nobody looks: prices, news, watches, the evening scan, picks and the two daily notes.

Each job runs in its own thread slot and a failing source never stops the others."""

from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Callable

from . import changes
from .agents import Agents
from .db import SYSTEM, jload, low, nice, now as db_now
from .loft import CORE, TAPE
from .market import DATA, IST, Market, utc
from .picks import Picks
from .research import Research
from .sources.net import SourceError
from .swing import clock


def grouped(v: float, cur: str) -> str:
    """12,34,567 for rupees, 1,234,567 for dollars; no paise."""
    n = f"{v:.0f}"
    if cur != "INR" or len(n) <= 3:
        return f"{v:,.0f}"
    head, tail = n[:-3], n[-3:]
    return ",".join([head[max(0, k - 2):k] for k in range(len(head), 0, -2)][::-1]) + "," + tail


class Engine:
    def __init__(self, loft: Research, picks: Picks, agents: Agents) -> None:
        self.loft, self.picks, self.agents = loft, picks, agents
        self.m: Market = loft.m
        self.db, self.news = loft.db, loft.news
        self.pool = ThreadPoolExecutor(5, thread_name_prefix="job")
        self.state: dict[str, dict[str, Any]] = {}
        known = json.loads((DATA / "holidays.json").read_text())
        clock.add_holidays(known["days"] | (self.db.meta("holidays") or {}), known["years"])

    # ------------------------------------------------------------ timing

    async def every(self, name: str, seconds: float, job: Callable[[], Any], first: float = 1.0) -> None:
        await asyncio.sleep(first)
        loop = asyncio.get_running_loop()
        while True:
            t = time.time()
            try:
                did = await loop.run_in_executor(self.pool, job)
                self.state[name] = {"at": t, "took": round(time.time() - t, 1), "did": did if isinstance(did, (int, str, dict)) else None, "error": ""}
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.state[name] = {"at": t, "took": round(time.time() - t, 1), "did": None, "error": f"{type(e).__name__}: {e}"[:200]}
            await asyncio.sleep(max(1.0, seconds - (time.time() - t)))

    def jobs(self) -> list[tuple[str, float, Callable[[], Any], float]]:
        return [("lists", 3600, self.lists, 1), ("surveillance", 3600, self.surveillance, 45), ("prices", 60, self.prices, 4), ("whole market", 300, self.sweep, 25), ("feeds", 20, self.feeds, 6), ("filings", 420, self.filings, 15),
                ("stories on what you follow", 60, self.stories, 30), ("reading", 45, self.read, 40), ("watches", 20, self.watch, 35), ("after the close", 180, self.after_close, 60), ("tasks", 20, self.tasks, 20), ("notes", 60, self.notes, 50), ("tidy", 3600, self.tidy, 120)]

    # ------------------------------------------------------------ jobs

    def lists(self) -> Any:
        if time.time() - (self.db.meta("lists_at") or 0) > 20 * 3600:
            return self.m.refresh_lists()
        return "fresh"

    def surveillance(self) -> Any:
        """The stocks the exchange itself keeps an eye on. One you follow landing there is worth an alert."""
        r = self.m.refresh_surveillance()
        for i in self.loft.followed():
            if i in r["new"]:
                self.loft.watches.alert(None, f"{self.m.get(i)['name']} went under NSE surveillance", f"{r['new'][i][0].upper()}{r['new'][i][1:]}. Trading in it can be limited at short notice.", i, f"surveillance|{i}|{r['d']}", kind="filing", level="today")
        return r | {"new": len(r["new"])}

    def prices(self) -> int:
        """Everything followed, once a minute while its market trades; the rest of the tape every five minutes."""
        ids = self.loft.followed()
        names = self.m.names(ids)
        live = [i for i in ids if self.m.live(names[i])]
        t = time.time()
        slow = t - (self.db.meta("tape_at") or 0) > 290
        if slow:
            core = CORE + self.loft.portfolio.rates()
            nm = self.m.names(core)
            live += [i for i in core if self.m.live(nm[i]) or not self.m.quote(i)]
            live += [i for i in ids if not self.db.val("SELECT 1 FROM quotes WHERE id=?", (i,))]
            self.db.set_meta("tape_at", t)
        live = list(dict.fromkeys(live))
        if not live:
            return 0
        n = self.m.refresh_quotes(live)
        self.loft.bus.publish({"kind": "prices", "ids": live, "n": n})
        return n

    def sweep(self) -> int:
        if not self.m.is_open("IN") and self.db.meta("sweep_at"):
            return 0
        n = self.m.sweep()
        self.loft.bus.publish({"kind": "market"})
        return n

    def feeds(self) -> int:
        due = self.news.due_feeds()
        n = sum(self.news.read_feed(f) for f in due[:5])
        if n:
            self.loft.bus.publish({"kind": "news", "n": n})
        return n

    def filings(self) -> int:
        n = self.news.read_filings()
        if time.time() - (self.db.meta("actions_at") or 0) > 4 * 3600:
            self.news.read_actions()
            self.db.set_meta("actions_at", time.time())
        if n:
            self.loft.bus.publish({"kind": "news", "n": n})
        return n

    def stories(self) -> int:
        """One followed stock a minute, the one not looked at for longest, each at most every 40 minutes."""
        nm = self.m.names(self.loft.followed())
        ids = sorted((i for i, r in nm.items() if r["kind"] in ("stock", "crypto")), key=lambda i: self.db.meta(f"about:{i}") or 0)
        return self.news.read_about(ids[0]) if ids and time.time() - (self.db.meta(f"about:{ids[0]}") or 0) > 2400 else 0

    def read(self) -> int:
        return self.news.read_with_model(6)

    def watch(self) -> int:
        n = 0
        for w in self.loft.watches.due():
            try:
                n += self.loft.watches.run(w)
            except Exception as e:  # noqa: BLE001
                self.db.x("UPDATE watches SET next_at=?, last_note=? WHERE id=?", (time.time() + max(300, w["every_minutes"] * 60), f"Couldn't look: {e}"[:200], w["id"]))
        return n

    def after_close(self) -> Any:
        """Once a trading day after 16:02 India time: final prices for everything, trends, the scan, picks, ducks."""
        day = clock.last_final_session(utc(time.time())).isoformat()
        followed = self.loft.followed()
        if self.db.meta("closed") == day:
            if time.time() - (self.db.meta("indices_at") or 0) > 1800:     # an index that fell behind gets its missing days
                self.db.set_meta("indices_at", time.time())
                self.m.patch_indices()
                self.m.mend()
            fresh = [i for i in followed if not self.db.val("SELECT 1 FROM trends WHERE id=?", (i,))]
            for i in fresh[:10]:
                self.loft.trend(i)
            self.coins(followed)
            if (self.db.meta("scan_d") or "") < day and time.time() - (self.db.meta("scan_at") or 0) > 3 * 3600:
                return self._scan(day)
            if (self.db.meta("chosen") or "") < day:       # the scan is there, but something stopped the step after it
                return self._choose(day)
            return "done"
        t0, end = time.time(), datetime.fromisoformat(day).replace(hour=15, minute=29, tzinfo=IST).timestamp()
        try:
            self.m.sweep()
        except SourceError:
            if time.time() < end + 5.5 * 3600:               # an afternoon price is not a close: ask again in three minutes
                return "waiting for the exchange's closing prices"
        if self.no_session(day, t0):
            return "no session"
        try:
            self.m.refresh_quotes(["IDX:SENSEX"])            # the one index that isn't NSE's
        except SourceError:
            pass
        self.m.mend()
        late = self.db.q("SELECT q.*, s.last FROM quotes q JOIN bar_state s ON s.id=q.id WHERE (q.id LIKE 'NSE:%' OR q.id='IDX:SENSEX') AND s.last<?", (day,))
        n = 0
        for q in late:
            final = q["got_at"] >= t0 if q["id"].startswith("NSE:") else q["at"] >= end
            if datetime.fromtimestamp(q["at"], IST).date().isoformat() == day and final:
                n += self.m.add_day(q["id"], day, q["open"], q["high"], q["low"], q["price"], q["volume"], q["prev"])
        self.m.many_bars(list(dict.fromkeys(CORE + followed)))
        self.m.patch_indices()
        for i in dict.fromkeys(CORE + followed):
            try:
                self.loft.trend(i)
            except Exception:  # noqa: BLE001
                continue
        self.db.set_meta("closed", day)
        self.loft.bus.publish({"kind": "close", "d": day})
        return {"added": n} | self._scan(day)

    def coins(self, followed: list[str]) -> None:
        """Coins have a close every day, weekends too: read their trend again once that day is in."""
        day = (utc(time.time()).date() - timedelta(days=1)).isoformat()
        for r in self.m.names(followed).values():
            if r["kind"] == "crypto" and (self.db.val("SELECT d FROM trends WHERE id=?", (r["id"],)) or "") < day:
                try:
                    self.loft.trend(r["id"])
                except Exception:  # noqa: BLE001, S112
                    continue

    def no_session(self, day: str, since: float) -> bool:
        """True when the exchange answered but nothing traded that day: a holiday our calendar doesn't have. Remembered."""
        n = self.db.one("SELECT COUNT(*) AS n, MAX(at) AS at FROM quotes WHERE id LIKE 'NSE:%' AND got_at>=?", (since,)) or {}
        if (n.get("n") or 0) < 200 or datetime.fromtimestamp(n["at"], IST).date().isoformat() >= day:
            return False
        self.db.set_meta("holidays", (self.db.meta("holidays") or {}) | {day: "No trading"})
        clock.add_holidays({day: "No trading"}, [])
        return True

    def _scan(self, day: str) -> dict[str, Any]:
        return self.picks.scan() | self._choose(day)

    def _choose(self, day: str) -> dict[str, Any]:
        """Score the old picks, choose new ones, look at the reasons people rely on. Runs again until it gets to the end."""
        self.picks.settle()
        for lens in ("swing", "year"):
            self.picks.choose(lens)
        for d in self.loft.check_ducks():
            nm = self.m.get(d["id"])["name"]
            self.loft.watches.alert(None, f"{nm}: a reason you relied on is {'slipping' if d['status'] == 'slipping' else 'gone'}", f"{d['text']}. Now {d['reading']:,.1f}, needed {d['op']} {d['value']:,g}.", d["id"], f"duck|{d['n']}|{d['status']}|{datetime.now(IST):%G-%V}", kind="duck", level="now" if d["status"] == "lifted" else "today")
        self.db.set_meta("chosen", day)
        self.loft.bus.publish({"kind": "picks"})
        return {"chosen": day}

    def tasks(self) -> int:
        return self.agents.sweep()

    def notes(self) -> str:
        """The morning note at 08:45 and the evening one at 16:15, on trading days."""
        t = datetime.now(IST)
        if not clock.is_trading_day(t.date()):
            return "no session"
        for name, h, mi, until in (("morning", 8, 45, 11), ("evening", 16, 15, 21)):
            key = f"note:{name}"
            if (t.hour, t.minute) >= (h, mi) and t.hour < until and self.db.meta(key) != t.date().isoformat():
                if name == "evening" and self.db.meta("closed") != t.date().isoformat():
                    return "waiting for the close"
                self.write_note(name)
                self.db.set_meta(key, t.date().isoformat())
                return name
        return ""

    def write_note(self, name: str) -> dict[str, Any]:
        t, L = datetime.now(IST), self.loft
        d = L.today(0, mark=False)
        lines = [d["regime"]["text"], ""]
        tape = ", ".join(f"{x['name']} {x['quote']['pct']:+.1f}%" for x in L.tiles(TAPE) if x["quote"] and x["quote"]["pct"] is not None and x["id"] in ("IDX:NIFTY50", "IDX:SP500", "IDX:NASDAQ", "DRV:BRENT", "DRV:GOLD", "DRV:USDINR"))
        lines += [tape, ""]
        if p := d["portfolio"]:
            lines += ["## What you own", self.owned(p), ""]
        if d["drivers"]:
            lines.append("## From outside")
            lines += [f"- **{x['name']}** {x['week_pct']:+.1f}% in a week. Usually: " + ", ".join(f"{low(z['name'])} {z['usual_pct']:+.1f}%" for z in x["links"][:9] if z["direct"]) for x in d["drivers"]] + [""]
        if d["turns"]:
            lines += ["## Trend turns"] + [f"- **{x['name']}**: {x['word'].lower()} since {nice(x['d'])}" for x in d["turns"]] + [""]
        if d["moved"]:
            lines += ["## Moved more than usual"] + [f"- **{x['name']}** {x['text']}" for x in d["moved"]] + [""]
        if d["news"]:
            lines += ["## News and filings"] + [f"- [{x['title']}]({x['url']}) ({x['source']})" for x in d["news"][:8]] + [""]
        since, shown = max(time.time() - 3 * 86400, self.db.val("SELECT MAX(at) FROM alerts WHERE kind='note'") or 0), {x["title"] for x in d["news"][:8]}
        waited = [a for a in L.watches.alerts(200, quiet=True) if a["level"] == "digest" and a["kind"] != "note" and a["title"] not in shown and datetime.fromisoformat(a["at"].replace("Z", "+00:00")).timestamp() > since]
        if waited:
            lines += ["## Your quiet watches"] + [f"- [{a['title']}]({a['link']})" if (a["link"] or "").startswith("http") else f"- **{a['title']}** {a['body']}" for a in waited[:15]]
            lines += [f"- and {len(waited) - 15} more under Alerts" if len(waited) > 15 else ""] + ([""] if len(waited) > 15 else [])
        if d["coming"]:
            lines += ["## Coming up"] + [f"- {nice(x['d'])}: {x['name']}, {low(x['title'])}" for x in d["coming"]] + [""]
        if name == "evening":
            for lens, word in (("swing", "days to weeks"), ("year", "about a year")):
                got = self.picks.choose(lens, save=False)["picks"]
                began = {r["id"]: r["d"] for r in self.db.q("SELECT id, MIN(d) AS d FROM picks WHERE horizon=? AND status IN ('open','waiting') GROUP BY id", (lens,))}
                old = lambda i: f" (since {nice(began[i])})" if began.get(i, "9") < t.date().isoformat() else ""  # noqa: E731, B023
                lines.append(f"**Picks, {word}:** " + (", ".join(x["name"] + old(x["id"]) for x in got) if got else "nothing qualified."))
        rest = {0: "" if L.followed() else "You don't follow any stock yet. Put some on your watchlist and this note covers them too.", 1: "Nothing changed in the one other stock you follow."}
        lines += ["", rest.get(d["quiet"], f"Nothing else changed in the other {d['quiet']} you follow.")]
        p = L.write_page(SYSTEM, f"{name.title()} note, {t:%-d %b %Y}", "\n".join(lines), "brief")
        L.watches.alert(None, f"Your {name} note is ready", d["regime"]["text"], None, f"note|{name}|{t.date()}", f"#/page/{p['slug']}", "note", "today")
        return p

    @staticmethod
    def owned(p: dict[str, Any]) -> str:
        """The portfolio in two sentences."""
        sign = {"INR": "₹", "USD": "$"}
        money = lambda v, cur, plus=False: ("−" if v < 0 else "+" if plus else "") + sign.get(cur, cur + " ") + grouped(abs(v), cur)  # noqa: E731
        t = f"{money(p['value'], p['currency'])} in {p['count']} {'holding' if p['count'] == 1 else 'holdings'}"
        if p["day"] is not None:
            t += f", {money(p['day'], p['currency'], True)} ({p['day_pct'] or 0:+.1f}%){',' if ',' in p['when'] else ''} {p['when']}"
        if p["gain_pct"] is not None:
            t += f". Against what you paid: {money(p['gain'], p['currency'], True)} ({p['gain_pct']:+.1f}%)"
        return t + (". Moved it most: " + ", ".join(f"{x['name']} {money(x['day'], x['currency'], True)}" for x in p["movers"]) if p["movers"] else "") + "."

    def tidy(self) -> int:
        t = db_now()
        with self.db.tx():
            self.db.x("DELETE FROM ticks WHERE at<?", (t - 12 * 86400,))
            self.db.x("DELETE FROM news WHERE at<? AND n NOT IN (SELECT n FROM news_links WHERE target IN (SELECT id FROM list_items UNION SELECT id FROM trades WHERE trashed_at IS NULL))", (t - 60 * 86400,))
            self.db.x("DELETE FROM news WHERE at<?", (t - 400 * 86400,))
            old_alerts = self.db.q("SELECT n, id, kind FROM alerts WHERE at<? AND read_at IS NOT NULL", (t - 120 * 86400,))
            for al in old_alerts:
                changes.record(self.db, changes.ITSELF, "alert.deleted", f"alert:{al['n']}", changes.alert_title(self.db, al["id"], al["kind"]), "Cleared old alert", at=t)
            if old_alerts:
                self.db.x("DELETE FROM alerts WHERE at<? AND read_at IS NOT NULL", (t - 120 * 86400,))
            gone = self.db.x("DELETE FROM activity WHERE t<?", (t - 400 * 86400,)).rowcount
            changes.prune(self.db, t)
        return gone

    def status(self) -> dict[str, Any]:
        from .db import iso  # noqa: PLC0415
        return {k: v | {"at": iso(v["at"])} for k, v in self.state.items()} | {"scan_at": iso(self.db.meta("scan_at")), "sweep_at": iso(self.db.meta("sweep_at")), "closed": self.db.meta("closed"), "seed": bool(jload("true"))}
