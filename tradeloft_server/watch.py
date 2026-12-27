"""Watches: something to look at, how often, and when to speak up. Each firing is an alert, once per event.

Three levels keep the phone quiet: `now` rings, `today` waits in the list, `digest` only shows in the morning and evening
note. Prices need the market; news and filings are watched all day."""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from typing import Any

from . import changes
from .db import DB, Actor, Invalid, NotFound, iso, jdump, jload, now
from .market import IST, Market, utc
from .swing import clock

KINDS: dict[str, dict[str, Any]] = {
    "trend": {"name": "Trend turns", "about": "An uptrend weakens or becomes a downtrend, or the other way round", "rule": {"to": ["down", "weakening", "up", "recovering"], "early": True}, "every": 15, "hours": "market"},
    "price": {"name": "Price crosses a level", "about": "Above or below a price you set", "rule": {"op": "below", "value": None}, "every": 1, "hours": "market"},
    "move": {"name": "Moves a lot in a day", "about": "Up or down by at least this many percent", "rule": {"pct": 4}, "every": 5, "hours": "market"},
    "odd_move": {"name": "Moves more than is normal for it", "about": "At least twice its usual day, against the market", "rule": {"times": 2.2}, "every": 5, "hours": "market"},
    "volume": {"name": "Heavy trading", "about": "Volume well above its 20-day average", "rule": {"times": 3}, "every": 15, "hours": "market"},
    "high_low": {"name": "New 52-week high or low", "about": "", "rule": {}, "every": 15, "hours": "market"},
    "news": {"name": "News", "about": "A headline names it", "rule": {"events": [], "bad_only": False}, "every": 15, "hours": "always"},
    "filing": {"name": "Company filings", "about": "The company tells the exchange something", "rule": {}, "every": 10, "hours": "always"},
    "results": {"name": "Results are coming", "about": "A few days before the board meets on results", "rule": {"days": 3}, "every": 360, "hours": "always"},
    "driver": {"name": "A commodity or foreign market moves", "about": "And what that usually does here", "rule": {"pct": 4, "days": 5}, "every": 60, "hours": "always"},
    "agent": {"name": "An agent looks into it", "about": "Runs your question on a schedule and writes down what it finds", "rule": {"prompt": "", "agent": ""}, "every": 1440, "hours": "always"},
}
GROUPS = {"all": "Everything I follow", "portfolio": "What I own"}
HOURS = ("market", "always", "day")
LOUD = ("digest", "today", "now")
STARTERS = [("Trend turns on anything I follow", "trend", 2, 15), ("Unusual moves on anything I follow", "odd_move", 1, 5), ("Filings from companies I follow", "filing", 0, 10),
            ("News on anything I follow", "news", 0, 15), ("Results coming up", "results", 1, 360)]

LOCAL = re.compile(r"local|ollama|lm.?studio|llama|qwen|gemma|mistral|deepseek", re.I)


def no_local(agent: str) -> str:
    """The user's rule: research is never done by a local model."""
    if LOCAL.search(agent):
        raise Invalid("Tradeloft never uses a local model for research. Choose Claude or Codex, or leave it to whoever is free.")
    return agent.strip()[:40]


class Watches:
    def __init__(self, db: DB, m: Market, loft: Any) -> None:
        self.db, self.m, self.loft = db, m, loft
        if not db.meta("starters"):
            for name, kind, loud, every in STARTERS:
                self._insert(name, kind, ["all"], KINDS[kind]["rule"], every, KINDS[kind]["hours"], loud, False, "Tradeloft")
            db.set_meta("starters", 1)

    # ------------------------------------------------------------ keeping them

    def _insert(self, name: str, kind: str, targets: list[str], rule: dict[str, Any], every: int, hours: str, loud: int, once: bool, by: str) -> int:
        t = now()
        return self.db.x("INSERT INTO watches(name,kind,targets,rule,every_minutes,hours,loud,once,next_at,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                         (name[:120], kind, jdump(targets), jdump(rule), every, hours, loud, int(once), t, by, t, t)).lastrowid

    def _clean(self, kind: str, rule: dict[str, Any]) -> dict[str, Any]:
        base = KINDS[kind]["rule"]
        r = {k: rule.get(k, v) for k, v in base.items()}
        try:
            for k in ("value", "pct", "times", "days"):
                if k in r and r[k] is not None:
                    r[k] = float(r[k])
        except (TypeError, ValueError) as e:
            raise Invalid("That rule needs a number.") from e
        if kind == "price" and (not r["value"] or r["value"] <= 0 or r["op"] not in ("above", "below")):
            raise Invalid("Say above or below, and which price.")
        if kind in ("move", "driver") and not 0.1 <= r["pct"] <= 100:
            raise Invalid("Choose a move between 0.1% and 100%.")
        if kind == "price":
            r["on"] = self._today()                   # the day the level was set: a later split moves it
        if kind == "agent" and len(str(r["prompt"]).strip()) < 8:
            raise Invalid("Write what the agent should look into.")
        if kind == "agent":
            r["agent"] = no_local(str(r["agent"] or ""))
        if kind == "trend":
            r["to"] = [x for x in r["to"] if x in ("up", "down", "weakening", "recovering")] or base["to"]
        return r

    def create(self, a: Actor, kind: str, targets: list[str], rule: dict[str, Any] | None = None, name: str = "", every_minutes: int | None = None, hours: str = "", loud: int = 1, once: bool = False) -> dict[str, Any]:
        if kind not in KINDS:
            raise Invalid("Watch kinds: " + ", ".join(KINDS))
        every = int(every_minutes or KINDS[kind]["every"])
        if not 1 <= every <= 43200:
            raise Invalid("Check every 1 minute to 30 days.")
        if kind == "agent" and every < 15:
            raise Invalid("An agent can run every 15 minutes at most.")
        ids = [self.target(t) for t in targets or ["all"]]
        r = self._clean(kind, rule or {})
        label = name.strip() or self.title(kind, ids, r)
        with self.db.tx():
            n = self._insert(label, kind, ids, r, every, hours if hours in HOURS else KINDS[kind]["hours"], max(0, min(2, loud)), once, a.who)
            aid = self.db.log(a, "watch.add", str(n), {"name": name or kind}, {"do": "trash", "table": "watches", "id": n})
            changes.record(self.db, a, "watch.created", f"watch:{n}", changes.watch_title(self.db, label, ids), "Created a watch", activity_id=aid)
        return self.get(n)

    def target(self, t: str) -> str:
        """all, portfolio, list:<n>, or a stock by any name."""
        return t if t in GROUPS or t.startswith("list:") else self.m.resolve(t)["id"]

    def title(self, kind: str, ids: list[str], r: dict[str, Any]) -> str:
        names = self.m.names(i for i in ids if ":" in i and not i.startswith("list:"))
        who = ", ".join(names[i]["symbol"] if names[i]["market"] != "WORLD" else names[i]["name"] for i in ids if i in names) or ("what I follow" if "all" in ids else "what I own" if "portfolio" in ids else "a list")
        return {"price": f"{who} goes {r.get('op')} {r.get('value') or 0:,g}", "move": f"{who} moves {r.get('pct') or 0:g}% in a day", "agent": str(r.get("prompt"))[:80]}.get(kind, f"{KINDS[kind]['name']}: {who}")

    def out(self, w: dict[str, Any]) -> dict[str, Any]:
        ids, names = jload(w["targets"], []), self.m.names(i for i in jload(w["targets"], []) if ":" in i)
        return {"id": w["id"], "name": w["name"], "kind": w["kind"], "kind_name": KINDS[w["kind"]]["name"], "targets": ids, "target_names": [names[i]["name"] if i in names else GROUPS.get(i) or self.list_name(i) for i in ids],
                "rule": jload(w["rule"], {}), "every_minutes": w["every_minutes"], "hours": w["hours"], "loud": w["loud"], "once": bool(w["once"]), "on": bool(w["on_"]), "last_at": iso(w["last_at"]),
                "next_at": iso(w["next_at"]) if w["on_"] else None, "last_note": w["last_note"], "fired": w["fired"], "created_by": w["created_by"],
                "created_at": iso(w["created_at"]), "updated_at": iso(w.get("updated_at") or w["created_at"])}

    def list_name(self, i: str) -> str:
        return self.db.val("SELECT name FROM lists WHERE id=?", (i.partition(":")[2],), i) if i.startswith("list:") else i

    def get(self, n: int) -> dict[str, Any]:
        w = self.db.one("SELECT * FROM watches WHERE id=? AND trashed_at IS NULL", (n,))
        if not w:
            raise NotFound("No such watch.")
        return self.out(w)

    def all(self, span: changes.Span | None = None) -> list[dict[str, Any]]:
        more, args = span.sql("created_at", "COALESCE(updated_at, created_at)") if span else ("", [])
        return [self.out(w) for w in self.db.q(f"SELECT * FROM watches WHERE trashed_at IS NULL{more} ORDER BY on_ DESC, created_at", args)]

    def update(self, a: Actor, n: int, **c: Any) -> dict[str, Any]:
        old = self.db.one("SELECT * FROM watches WHERE id=? AND trashed_at IS NULL", (n,))
        if not old:
            raise NotFound("No such watch.")
        new: dict[str, Any] = {}
        if c.get("name") is not None:
            new["name"] = c["name"].strip()[:120] or old["name"]
        if c.get("rule") is not None:
            new["rule"], new["state"] = jdump(self._clean(old["kind"], jload(old["rule"], {}) | c["rule"])), "{}"
        if c.get("targets") is not None:
            new["targets"] = jdump([self.target(t) for t in c["targets"]] or ["all"])
        if c.get("every_minutes") is not None:
            if not (15 if old["kind"] == "agent" else 1) <= int(c["every_minutes"]) <= 43200:
                raise Invalid("Check every 1 minute to 30 days (an agent: every 15 minutes at most).")
            new["every_minutes"], new["next_at"] = int(c["every_minutes"]), now()
        if c.get("hours") in HOURS:
            new["hours"] = c["hours"]
        if c.get("loud") is not None:
            new["loud"] = max(0, min(2, int(c["loud"])))
        for k, col in (("on", "on_"), ("once", "once")):
            if c.get(k) is not None:
                new[col] = int(bool(c[k]))
        changed = {k: v for k, v in new.items() if k in ("next_at", "state") or v != old[k]}
        if any(k not in ("next_at", "state") for k in changed):
            t = now()
            with self.db.tx():
                self.db.x(f"UPDATE watches SET {','.join(k + '=?' for k in new)}, updated_at=? WHERE id=?", (*new.values(), t, n))
                aid = self.db.log(a, "watch.edit", str(n), {"changed": sorted(new)}, {"do": "restore", "table": "watches", "id": n, "row": {k: old[k] for k in new}})
                wname = new.get("name", old["name"])
                wtargets = new.get("targets", old["targets"])
                changes.record(self.db, a, "watch.updated", f"watch:{n}", changes.watch_title(self.db, wname, wtargets), "Updated a watch", activity_id=aid, at=t)
        return self.get(n)

    def remove(self, a: Actor, n: int) -> None:
        old = self.db.one("SELECT * FROM watches WHERE id=? AND trashed_at IS NULL", (n,))
        if not old:
            raise NotFound("No such watch.")
        t = now()
        with self.db.tx():
            self.db.x("UPDATE watches SET trashed_at=?, updated_at=? WHERE id=?", (t, t, n))
            aid = self.db.log(a, "watch.remove", str(n), {}, {"do": "untrash", "table": "watches", "id": n})
            changes.record(self.db, a, "watch.deleted", f"watch:{n}", changes.watch_title(self.db, old["name"], old["targets"]), "Moved to the trash", activity_id=aid, at=t)

    # ------------------------------------------------------------ looking

    def due(self) -> list[dict[str, Any]]:
        return self.db.q("SELECT * FROM watches WHERE on_=1 AND trashed_at IS NULL AND (next_at IS NULL OR next_at<=?) ORDER BY next_at LIMIT 20", (time.time(),))

    def allowed(self, w: dict[str, Any], ids: list[str]) -> bool:
        if w["hours"] == "always":
            return True
        t = datetime.now(IST)
        if w["hours"] == "day":
            return 8 <= t.hour < 22
        if self.m.is_open("IN") or (clock.is_trading_day(t.date()) and (15, 30) <= (t.hour, t.minute) < (16, 40)):
            return True
        return any(x["market"] != "IN" and self.m.live(x) for x in self.m.names(ids).values())

    def ids_of(self, w: dict[str, Any]) -> list[str]:
        out: list[str] = []
        for t in jload(w["targets"], []):
            out += self.loft.followed() if t == "all" else self.loft.portfolio.held() if t == "portfolio" else self.loft.followed(int(t[5:])) if t.startswith("list:") else [t]
        return list(dict.fromkeys(out))

    def run(self, w: dict[str, Any], force: bool = False) -> int:
        """Look once. Returns how many alerts it raised."""
        ids = self.ids_of(w)
        fired, note, wait = 0, "", w["every_minutes"] * 60
        if not (force or self.allowed(w, ids)):
            wait = min(wait, 900)
        else:
            state = jload(w["state"], {})
            try:
                hits, note = getattr(self, "_" + w["kind"])(ids, jload(w["rule"], {}), state, w)
            except (Invalid, NotFound) as e:
                hits, note = [], e.detail
            for h in hits:
                fired += self.alert(w, **h)
            self.db.x("UPDATE watches SET state=?, last_at=?, last_note=?, fired=fired+?, on_=CASE WHEN once=1 AND ?>0 THEN 0 ELSE on_ END WHERE id=?",
                      (jdump(state), time.time(), note or (f"{fired} new" if fired else "Nothing to report"), fired, fired, w["id"]))
        self.db.x("UPDATE watches SET next_at=? WHERE id=?", (time.time() + wait, w["id"]))
        return fired

    def alert(self, w: dict[str, Any] | None, title: str, body: str = "", id: str | None = None, key: str = "", link: str = "", kind: str = "", level: str = "") -> int:  # noqa: A002
        lv = level or LOUD[w["loud"] if w else 1]
        t, quiet = now(), lv == "digest"  # it waits for the daily note, so it is never unread
        akind = kind or (w["kind"] if w else "note")
        with self.db.tx():
            old = self.db.one("SELECT n,level FROM alerts WHERE key=?", (key,)) if key else None
            if old and LOUD.index(lv) > LOUD.index(old["level"]):
                self.db.x("DELETE FROM alerts WHERE n=?", (old["n"],))       # a quieter watch saw it first: say it again, louder, with a new number
            n = self.db.x("INSERT OR IGNORE INTO alerts(at,level,kind,id,title,body,link,watch,key,read_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                          (t, lv, akind, id, title[:200], body[:1200], link, w["id"] if w else None, key or None, t if quiet else None))
            if n.rowcount:
                aid = n.lastrowid
                changes.record(self.db, changes.ITSELF, "alert.created", f"alert:{aid}", changes.alert_title(self.db, id, akind), changes.alert_summary(akind), at=t)
                if not quiet:
                    self.db.after(lambda: self.loft.bus.publish({"kind": "alert", "level": lv, "n": aid, "title": title, "id": id}))
        return n.rowcount

    @staticmethod
    def _today() -> str:
        return datetime.now(IST).date().isoformat()

    def _q(self, ids: list[str]) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
        names, quotes = self.m.names(ids), self.m.quotes(ids)
        return [(i, names[i], quotes[i]) for i in ids if i in names and i in quotes]

    def _trend(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        hits = []
        for i in ids:
            t = self.loft.trend(i, live=True)
            if t["state"] == "none":
                continue
            name = self.m.get(i)["name"]
            was = state.get(i)
            if was and was != t["state"] and t["state"] in r["to"]:
                hits.append({"id": i, "key": f"trend|{i}|{t['since']}|{t['state']}", "title": f"{name}: {t['word'].lower()}" if t["state"] != "down" else f"{name} is now in a downtrend",
                             "body": f"{t['against']} of 7 checks point down, {t['for']} up, on the {t['d']} close. Turns like this come about {24} trading days after the real top and are wrong a little under once a year per stock."})
            state[i] = t["state"]
            nx = t.get("if_closed_now")
            if r.get("early") and nx and nx["state"] != t["state"] and nx["state"] in r["to"]:
                hits.append({"id": i, "level": "today", "key": f"early|{i}|{self._today()}|{nx['state']}", "title": f"{name} may turn: {nx['word'].lower()} if it closes here",
                             "body": f"At {nx['price']:,.2f} today {nx['against']} of 7 checks point down. It only counts at the close."})
        return hits, f"Looked at {len(ids)}"

    def _price(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        hits, note, tag = [], "", f"{r['op']}{r['value']:g}"
        for i, n, q in self._q(ids):
            level = r["value"] / self.m.growth(i, r.get("on") or datetime.fromtimestamp(w["created_at"], IST).date().isoformat())
            over = q["price"] >= level if r["op"] == "above" else q["price"] <= level
            back = q["price"] < level * 0.995 if r["op"] == "above" else q["price"] > level * 1.005
            note = f"{n['symbol']} at {q['price']:,.2f}"
            if over and state.get(i) != tag:
                state[i], state["#" + i] = tag, state.get("#" + i, 0) + 1
                hits.append({"id": i, "key": f"price|{w['id']}|{i}|{tag}|{int(w['last_at'] or 0)}|{state['#' + i]}", "title": f"{n['name']} is {r['op']} {level:,g}", "body": f"Now {q['price']:,.2f} ({q['pct'] or 0:+.1f}% today)."})
            elif back:
                state.pop(i, None)
        return hits, note

    def _move(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        return [{"id": i, "key": f"move|{w['id']}|{i}|{q['at'][:10]}|{'u' if q['pct'] > 0 else 'd'}", "title": f"{n['name']} {q['pct']:+.1f}% today", "body": why(self.loft.explain(i)["text"])}
                for i, n, q in self._q(ids) if q["pct"] is not None and abs(q["pct"]) >= r["pct"] and q["age_s"] < 8 * 3600], ""

    def _odd_move(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        hits = []
        for i, n, q in self._q(ids):
            if q["pct"] is None or q["age_s"] > 8 * 3600 or n["kind"] == "index":
                continue
            e = self.loft.explain(i)
            if e.get("times") and e["times"] >= r["times"] and abs(q["pct"]) >= 1.5:
                hits.append({"id": i, "key": f"odd|{r['times']:g}|{i}|{q['at'][:10]}|{'u' if q['pct'] > 0 else 'd'}", "title": f"{n['name']} {q['pct']:+.1f}%, {e['times']:.1f} times its normal day", "body": why(e["text"])})
        return hits, f"Looked at {len(ids)}"

    def _volume(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        hits = []
        for i, n, q in self._q(ids):
            avg = self.db.val("SELECT AVG(v) FROM (SELECT v FROM bars WHERE id=? ORDER BY d DESC LIMIT 20)", (i,))
            if avg and q["volume"] and q["age_s"] < 8 * 3600 and q["volume"] / avg >= r["times"]:
                hits.append({"id": i, "key": f"vol|{r['times']:g}|{i}|{q['at'][:10]}", "title": f"{n['name']}: {q['volume'] / avg:.1f} times its usual volume", "body": f"Price {q['price']:,.2f} ({q['pct'] or 0:+.1f}%)."})
        return hits, ""

    def _high_low(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        hits = []
        for i, n, q in self._q(ids):
            x = self.db.one("SELECT MAX(h) AS hi, MIN(l) AS lo, COUNT(*) AS n FROM (SELECT h,l FROM bars WHERE id=? AND d<? ORDER BY d DESC LIMIT 250)", (i, q["at"][:10]))
            if x and x["n"] > 200 and x["hi"]:
                for word, hit in (("high", q["price"] > x["hi"]), ("low", q["price"] < x["lo"])):
                    if hit and q["age_s"] < 8 * 3600:
                        hits.append({"id": i, "key": f"hl|{i}|{word}|{q['at'][:7]}", "title": f"{n['name']} at a new 52-week {word}", "body": f"{q['price']:,.2f}, past {x['hi' if word == 'high' else 'lo']:,.2f}."})
        return hits, ""

    def _stories(self, ids: list[str], kind: str, state: dict[str, Any]) -> list[dict[str, Any]]:
        last = state.get("n") or self.db.val("SELECT MAX(n) FROM news", default=0)
        state["n"] = self.db.val("SELECT MAX(n) FROM news", default=0)
        rows = self.db.q(f"SELECT DISTINCT n.* FROM news n JOIN news_links l ON l.n=n.n WHERE n.n>? AND n.kind=? AND n.same_as IS NULL AND l.how<>'text' AND l.target IN ({','.join('?' * len(ids))}) AND n.at>? ORDER BY n.at DESC LIMIT 40",
                         (last, kind, *ids, time.time() - 2 * 86400)) if ids else []
        return self.loft.news.dress(rows)

    def _news(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        rows = [x for x in self._stories(ids, "news", state) if (not r["events"] or x["event"] in r["events"]) and (not r["bad_only"] or (x["lean"] or 0) < 0)]
        return [{"id": next((a["id"] for a in x["about"] if a["id"] in ids), None), "key": f"news|{x['n']}", "title": x["title"], "body": x["source"] + (f". {x['why']}" if x["why"] else ""), "link": x["url"]} for x in rows], ""

    def _filing(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        return [{"id": next((a["id"] for a in x["about"] if a["id"] in ids), None), "key": f"news|{x['n']}", "title": x["title"], "body": x["summary"][:400], "link": x["url"]} for x in self._stories(ids, "filing", state)], ""

    def _results(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        t, names, hits = date.fromisoformat(self._today()), self.m.names(ids), []
        for e in self.m.events(None, t.isoformat(), (t + timedelta(days=int(r["days"]))).isoformat(), 500, among=ids):
            if e["kind"] == "results" and e["id"] in names:
                hits.append({"id": e["id"], "key": f"res|{r['days']:g}|{e['id']}|{e['d']}", "title": f"{names[e['id']]['name']} reports on {date.fromisoformat(e['d']):%-d %b}", "body": "Prices often jump on results day, in either direction.", "link": e["url"]})
        return hits, ""

    def _driver(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        from . import ripple  # noqa: PLC0415
        hits, iso_week = [], datetime.now(IST).strftime("%G-%V")
        for i in ids if "all" not in jload(w["targets"], []) else [d["id"] for d in ripple.drivers(self.m)]:
            mv = ripple.move(self.m, i, int(r["days"]))
            if mv is not None and abs(mv) >= r["pct"]:
                who = [f"{x['name']} {x['beta'] * mv:+.1f}%" for x in ripple.links(self.m) if x["driver"] == i and x["direct"]][:4]
                hits.append({"id": i, "key": f"drv|{r['pct']:g}|{r['days']:g}|{i}|{iso_week}|{'u' if mv > 0 else 'd'}", "title": f"{self.m.get(i)['name']} {mv:+.1f}% in {int(r['days'])} trading days", "body": "What usually follows: " + ", ".join(who) + "." if who else "No tested link to an Indian sector."})
        return hits, ""

    def _agent(self, ids: list[str], r: dict[str, Any], state: dict[str, Any], w: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        if self.db.val("SELECT 1 FROM tasks WHERE watch=? AND status IN ('queued','working')", (w["id"],)):
            return [], "The last run hasn't finished"
        named = [] if "all" in jload(w["targets"], []) and len(ids) > 25 else ids
        t = self.loft.agents.add(Actor(w["created_by"], "watch"), r["prompt"], named, r.get("agent") or "", "watch", w["id"])
        return [], f"Started task {t['id']}"

    # ------------------------------------------------------------ alerts

    def alerts(self, limit: int = 60, unread: bool = False, since: int = 0, id_: str = "", quiet: bool = False, span: changes.Span | None = None) -> list[dict[str, Any]]:
        """Newest first. What only waits for the daily note is left out unless `quiet`."""
        more, targs = span.sql("at", "COALESCE(read_at, at)") if span else ("", [])
        rows = self.db.q(f"SELECT * FROM alerts WHERE n>? AND (?=0 OR read_at IS NULL) AND (?='' OR id=?) AND (?=1 OR level<>'digest'){more} ORDER BY at DESC, n DESC LIMIT ?",
                         (since, int(unread), id_, id_, int(quiet), *targs, max(1, min(300, limit))))
        names = self.m.names(r["id"] for r in rows if r["id"])
        return [{"n": r["n"], "at": iso(r["at"]), "created_at": iso(r["at"]), "updated_at": iso(r["read_at"] or r["at"]),
                 "level": r["level"], "kind": r["kind"], "id": r["id"], "symbol": names[r["id"]]["symbol"] if r["id"] in names else "", "name": names[r["id"]]["name"] if r["id"] in names else "",
                 "title": r["title"], "body": r["body"], "link": r["link"], "watch": r["watch"], "read": r["read_at"] is not None} for r in rows]

    def unread(self) -> int:
        return self.db.val("SELECT COUNT(*) FROM alerts WHERE read_at IS NULL AND level<>'digest'", default=0)

    def mark_read(self, ns: list[int] | None = None) -> int:
        t = now()
        if ns is None:
            return self.db.x("UPDATE alerts SET read_at=? WHERE read_at IS NULL", (t,)).rowcount
        return sum(self.db.x("UPDATE alerts SET read_at=? WHERE n=? AND read_at IS NULL", (t, n)).rowcount for n in ns)


def why(text: str) -> str:
    """The explanation without its first words when the title already says how far it moved."""
    return re.sub(r"^[+-]?[\d.]+% (today|yesterday|on [^.]+)\. ", "", text)


def session_words(now: float) -> dict[str, Any]:
    s = clock.market_status(utc(now))
    label = s["label"].rstrip(".")
    if s["state"] == "closed" and s["next_open"]:
        n, days = s["next_open"], (s["next_open"].date() - datetime.fromtimestamp(now, IST).date()).days
        label = f"NSE opens {'today' if days == 0 else 'tomorrow' if days == 1 else f'on {n:%a} {n.day} {n:%b}'} at {n:%H:%M}"
    return {"state": s["state"], "label": label, "next_open": (s["next_open"].replace(tzinfo=IST).isoformat() if s["next_open"] else None)}
