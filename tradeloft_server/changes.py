"""`changes`: what was made, changed and deleted in Tradeloft, in the words of docs/CHANGES.md.

Privacy rule: never record a quantity, price paid, or amount of the portfolio in any line, nor any number or
currency sign from a title or summary that somebody typed. Portfolio changes always read as a plain holding
change with the stock's name, and nothing here may ever look like an order.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import tzinfo
from typing import Any

from fastapi import Query, Request

from . import db as dbm
from . import timewords
from .db import DB, Actor, Invalid, jload
from .sources import keyed

SLUG = "tradeloft"
KEPT_DAYS = 30
ITSELF: tuple[str, str, str] = ("app", "Tradeloft", "system")
NOBODY: tuple[str, str, str] = ("", "", "")
_SENSITIVE = re.compile(r"[\d₹$€£¥]")

ALERT_SUMMARIES = {
    "trend": "Trend alert",
    "price": "Price alert",
    "move": "Move alert",
    "odd_move": "Unusual move alert",
    "volume": "Volume alert",
    "high_low": "High or low alert",
    "news": "News alert",
    "filing": "Filing alert",
    "results": "Results alert",
    "driver": "Driver alert",
    "agent": "Task alert",
    "note": "Daily note ready",
    "duck": "Evidence alert",
}
ALERT_TITLES = {
    "note": "Daily note",
    "agent": "Research task",
    "driver": "Market driver",
    "news": "News",
    "filing": "Filing",
    "duck": "Evidence",
}


def safe_title(text: str | None, fallback: str) -> str:
    """Drop any user-typed title that contains digits or currency signs so portfolio figures can never leak."""
    clean = " ".join((text or "").split())[:120]
    if not clean or _SENSITIVE.search(clean):
        return fallback
    return clean


def page_fallback(kind: str | None = None, title: str | None = None) -> str:
    low = (title or "").strip().lower()
    if low.startswith("morning note"):
        return "Morning note"
    if low.startswith("evening note"):
        return "Evening note"
    if kind == "brief":
        return "Daily brief"
    return "Research page"


def actor_of(a: Actor) -> tuple[str, str, str]:
    via = (a.via or "").strip().lower()
    if a.type == "app" or via in ("tradeloft", "system", "watch"):
        return "app", ("Tradeloft" if via == "watch" or not a.who else a.who[:80]), "system"
    if a.type == "me" or (not a.type and via in ("web", "phone")):
        return "me", (a.who or "")[:80], ("phone" if via == "phone" else "web")
    if a.type == "agent" or (not a.type and via in ("api", "mcp")):
        return "agent", (a.who or "")[:80], via
    return a.type, (a.who or "")[:80], via


def stock_name(db: DB, id_: str | None, fallback: str = "Stock") -> str:
    if not id_:
        return fallback
    name = db.val("SELECT name FROM instruments WHERE id=?", (id_,))
    return str(name)[:120] if name else fallback


def task_title(db: DB, targets: list[str] | str | None) -> str:
    ids = jload(targets, []) if isinstance(targets, str) else (targets or [])
    if not ids:
        return "Research task"
    names = [str(db.val("SELECT name FROM instruments WHERE id=?", (i,)) or "") for i in ids[:4]]
    names = [n for n in names if n]
    return ", ".join(names)[:120] if names else "Research task"


def alert_title(db: DB, stock_id: str | None, kind: str) -> str:
    if stock_id:
        name = db.val("SELECT name FROM instruments WHERE id=?", (stock_id,))
        if name:
            return str(name)[:120]
    return ALERT_TITLES.get(kind, "Alert")


def alert_summary(kind: str) -> str:
    return ALERT_SUMMARIES.get(kind, "Alert raised")


def watch_title(db: DB, name: str | None, targets: list[str] | str | None) -> str:
    ids = jload(targets, []) if isinstance(targets, str) else (targets or [])
    fallback = "Watch"
    if ids:
        stocks = [str(db.val("SELECT name FROM instruments WHERE id=?", (i,)) or "") for i in ids if ":" in i and not i.startswith("list:")]
        stocks = [s for s in stocks if s]
        if stocks:
            fallback = ", ".join(stocks[:3])[:120]
        elif "portfolio" in ids:
            fallback = "Portfolio"
        elif "all" in ids:
            fallback = "Followed stocks"
        elif any(i.startswith("list:") for i in ids):
            fallback = "Watchlist"
    return safe_title(name, fallback)


def provider_title(pid: str) -> str:
    p = keyed.BY_ID.get(pid)
    return str(p["name"])[:120] if p and p.get("name") else safe_title(pid, "Data source")


def record(
    db: DB,
    actor: Actor | tuple[str, str, str],
    kind: str,
    obj: str,
    title: str,
    summary: str,
    *,
    uid: int | None = None,
    activity_id: int | None = None,
    at: float | None = None,
) -> int:
    """Write one line to `changes`. Call inside the transaction of the change itself."""
    by = actor_of(actor) if isinstance(actor, Actor) else actor
    clean_sum = "" if _SENSITIVE.search(summary or "") else (summary or "").strip()[:200]
    return db.x(
        "INSERT INTO changes(uid, at, kind, object, title, actor_type, actor_name, actor_via, summary, activity_id) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (uid, dbm.now() if at is None else at, f"{SLUG}.{kind}", obj[:128], title[:120], by[0], by[1][:80], by[2], clean_sum, activity_id),
    ).lastrowid


# ------------------------------------------------------------ time ranges


@dataclass(frozen=True)
class Span:
    """`from`, `to` and `by` of a list or search."""

    start: str | None
    end: str | None
    by: str | None
    tz: tzinfo

    def active(self) -> bool:
        return any((x or "").strip() for x in (self.start, self.end, self.by))

    def sql(self, created: str, updated: str) -> tuple[str, list[float]]:
        if not self.active():
            return "", []
        try:
            where, args = timewords.within(self.start, self.end, self.by, self.tz, created, updated, dbm.now())
        except timewords.BadTime as e:
            raise Invalid(str(e)) from None
        return "".join(" AND " + w for w in where), args


def make_span(tz_name: str, start: str | None = None, end: str | None = None, by: str | None = None) -> Span:
    got = Span(start, end, by, timewords.zone(tz_name))
    got.sql("a", "b")
    return got


def asked(request: Request, from_: str | None = Query(None, alias="from"), to: str | None = None, by: str | None = None) -> Span:
    """The time range of a REST list. What can't be read is refused before anything is looked up."""
    return make_span(request.app.state.settings.tz, from_, to, by)


# ------------------------------------------------------------ reading


def wanted(kinds: str | list[str] | None) -> list[str]:
    """`page`, `page.deleted` or `tradeloft.page`, as a list or comma-separated string."""
    given = [kinds] if isinstance(kinds, str) else (kinds or [])
    clean = [k.strip().lower() for part in given for k in str(part).split(",") if k.strip()]
    return [SLUG if k == SLUG else f"{SLUG}.{k.removeprefix(SLUG + '.')}" for k in clean]


def listing(
    db: DB,
    uid: int,
    span: Span,
    *,
    kinds: str | list[str] | None = None,
    actor: str | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    lim = max(1, min(200, int(limit)))
    more, targs = span.sql("c.at", "c.at")
    cutoff = dbm.now() - KEPT_DAYS * 86400
    # Upkeep prunes old deletions; until it has run, neither expired deletions nor their earlier rows are returned.
    not_expired_self = (
        "NOT (c.kind LIKE '%.deleted' AND c.at < ? AND "
        "(c.object = '' OR NOT EXISTS (SELECT 1 FROM changes r WHERE r.object = c.object AND r.kind LIKE '%.restored' AND r.at >= c.at)))"
    )
    not_expired_obj = (
        "NOT (c.object <> '' AND EXISTS (SELECT 1 FROM changes d WHERE d.object = c.object AND d.at >= c.at "
        "AND d.kind LIKE '%.deleted' AND d.at < ? AND "
        "NOT EXISTS (SELECT 1 FROM changes r WHERE r.object = d.object AND r.kind LIKE '%.restored' AND r.at >= d.at)))"
    )
    where = [f"(c.uid IS NULL OR c.uid = ?){more}", not_expired_self, not_expired_obj]
    args: list[Any] = [uid, *targs, cutoff, cutoff]
    names = wanted(kinds)
    if names:
        where.append("(" + " OR ".join("substr(c.kind || '.', 1, ?) = ?" for _ in names) + ")")
        args += [x for k in names for x in (len(k) + 1, k + ".")]
    if actor and actor.strip():
        where.append("(c.actor_type = ? OR lower(c.actor_name) = lower(?))")
        args += [actor.strip().lower(), actor.strip()]
    if cursor:
        try:
            at_s, _, last_s = str(cursor).partition("_")
            args += [float(at_s), int(last_s)]
        except ValueError:
            raise Invalid("That cursor isn't one of ours. Pass next_cursor back as it came.") from None
        where.append("(c.at, c.id) < (?, ?)")
    rows = db.q(f"SELECT c.* FROM changes c WHERE {' AND '.join(where)} ORDER BY c.at DESC, c.id DESC LIMIT ?", (*args, lim + 1))
    return {
        "changes": [
            {
                "id": int(r["id"]),
                "at": timewords.iso(r["at"], span.tz),
                "kind": r["kind"],
                "object": r["object"],
                "title": r["title"],
                "actor": {"type": r["actor_type"], "name": r["actor_name"], "via": r["actor_via"]},
                "summary": "" if _SENSITIVE.search(r["summary"] or "") else r["summary"],
            }
            for r in rows[:lim]
        ],
        "next_cursor": f"{rows[lim - 1]['at']!r}_{rows[lim - 1]['id']}" if len(rows) > lim else None,
    }


# ------------------------------------------------------------ upkeep and backfill


def _page_info(db: DB, pid: str, detail: dict[str, Any]) -> tuple[str, str]:
    row = db.one("SELECT kind, title FROM pages WHERE id=?", (pid,)) if str(pid).isdigit() else None
    kind = row["kind"] if row else None
    title = (detail.get("title") or (row["title"] if row else ""))
    return f"page:{pid}", safe_title(title, page_fallback(kind, title))


def _from_undo(db: DB, a: dict[str, Any]) -> tuple[str, str, str, str] | None:
    orig = db.one("SELECT * FROM activity WHERE id=?", (a["target"],)) if str(a["target"]).isdigit() else None
    if not orig:
        return None
    u = jload(orig["undo"], {}) or {}
    do, table, oid = u.get("do"), u.get("table"), u.get("id")
    if do == "trades":
        ids = u.get("ids") or []
        act = orig["action"]
        if len(ids) == 1:
            return ("holding.restored", f"holding:{ids[0]}", stock_name(db, ids[0]), "Restored a holding") if act == "holding.remove" else ("holding.updated", f"holding:{ids[0]}", stock_name(db, ids[0]), "Changed a holding")
        return "holding.updated", "", "Portfolio", "Changed holdings"
    if do == "delete_item":
        return "list.updated", f"list:{u.get('list', '')}", stock_name(db, u.get("id")), "Stopped following"
    if do == "insert" and table == "list_items":
        row = u.get("row") or {}
        return "list.updated", f"list:{row.get('list', '')}", stock_name(db, row.get("id")), "Followed"
    if table == "pages":
        obj, title = _page_info(db, str(oid), {"title": (u.get("row") or {}).get("title")})
        if do == "trash":
            return "page.deleted", obj, title, "Moved to the trash"
        if do == "untrash":
            return "page.restored", obj, title, "Restored"
        return "page.updated", obj, title, "Undid a change"
    if table == "comparisons":
        row = db.one("SELECT name FROM comparisons WHERE id=?", (oid,))
        title = safe_title((u.get("row") or {}).get("name") or (row["name"] if row else ""), "Comparison")
        ev, sm = ("deleted", "Moved to the trash") if do == "trash" else ("restored", "Restored") if do == "untrash" else ("updated", "Undid a change")
        return f"comparison.{ev}", f"comparison:{oid}", title, sm
    if table == "collections":
        row = db.one("SELECT name FROM collections WHERE id=?", (oid,))
        title = safe_title((u.get("row") or {}).get("name") or (row["name"] if row else ""), "Collection")
        ev, sm = ("deleted", "Moved to the trash") if do == "trash" else ("restored", "Restored") if do == "untrash" else ("updated", "Undid a change")
        return f"collection.{ev}", f"collection:{oid}", title, sm
    if table == "ducks":
        row = db.one("SELECT id FROM ducks WHERE n=?", (oid,))
        ev, sm = ("deleted", "Moved to the trash") if do == "trash" else ("restored", "Restored") if do == "untrash" else ("updated", "Undid a change")
        return f"evidence.{ev}", f"evidence:{oid}", stock_name(db, row["id"] if row else ""), sm
    if table == "decisions":
        row = db.one("SELECT id FROM decisions WHERE n=?", (oid,))
        ev, sm = ("deleted", "Moved to the trash") if do == "trash" else ("restored", "Restored") if do == "untrash" else ("updated", "Undid a change")
        return f"decision.{ev}", f"decision:{oid}", stock_name(db, row["id"] if row else ""), sm
    if table == "watches":
        row = db.one("SELECT name, targets FROM watches WHERE id=?", (oid,))
        title = watch_title(db, (u.get("row") or {}).get("name") or (row["name"] if row else ""), row["targets"] if row else [])
        ev, sm = ("deleted", "Moved to the trash") if do == "trash" else ("restored", "Restored") if do == "untrash" else ("updated", "Undid a change")
        return f"watch.{ev}", f"watch:{oid}", title, sm
    if table == "lists":
        row = db.one("SELECT name FROM lists WHERE id=?", (oid,))
        title = safe_title((u.get("row") or {}).get("name") or (row["name"] if row else ""), "Watchlist")
        ev, sm = ("deleted", "Moved to the trash") if do == "trash" else ("restored", "Restored") if do == "untrash" else ("updated", "Undid a change")
        return f"list.{ev}", f"list:{oid}", title, sm
    return None


def _from_activity(db: DB, a: dict[str, Any]) -> tuple[str, str, str, str] | None:
    """Translate a pre-0.3.1 activity row into (kind, object, title, summary), scrubbing all numbers/portfolio values."""
    act, t, d = a["action"], a["target"] or "", jload(a["detail"], {}) or {}
    u = jload(a["undo"], {}) or {}
    if act == "undo":
        return _from_undo(db, a)
    if act in ("trade.add", "trade.edit", "trade.remove", "holding.set"):
        return "holding.updated", f"holding:{t}" if t else "", stock_name(db, t, "Portfolio"), "Changed a holding"
    if act == "holding.remove":
        return "holding.deleted", f"holding:{t}" if t else "", stock_name(db, t, "Portfolio"), "Removed a holding"
    if act == "holding.import":
        return "holding.updated", "", "Portfolio", "Changed holdings"
    if act.startswith("page."):
        obj, title = _page_info(db, t, d)
        m = {"page.add": ("page.created", "Created"), "page.edit": ("page.updated", "Updated"),
             "page.kept": ("page.updated", "Kept"), "page.draft": ("page.updated", "Set back to draft"),
             "page.remove": ("page.deleted", "Moved to the trash")}
        if act in m:
            return m[act][0], obj, title, m[act][1]
    if act.startswith("comparison."):
        row = db.one("SELECT name FROM comparisons WHERE id=?", (t,)) if t.isdigit() else None
        title = safe_title(d.get("name") or (row["name"] if row else ""), "Comparison")
        m = {"comparison.add": ("comparison.created", "Created"), "comparison.edit": ("comparison.updated", "Updated"),
             "comparison.remove": ("comparison.deleted", "Moved to the trash")}
        if act in m:
            return m[act][0], f"comparison:{t}", title, m[act][1]
    if act.startswith("collection."):
        row = db.one("SELECT name FROM collections WHERE id=?", (t,)) if t.isdigit() else None
        title = safe_title(d.get("name") or (row["name"] if row else ""), "Collection")
        m = {"collection.add": ("collection.created", "Created"), "collection.edit": ("collection.updated", "Updated"),
             "collection.in": ("collection.updated", "Added an item"), "collection.out": ("collection.updated", "Removed an item"),
             "collection.remove": ("collection.deleted", "Moved to the trash")}
        if act in m:
            return m[act][0], f"collection:{t}", title, m[act][1]
    if act.startswith("decision."):
        if act == "decision.add":
            nid = u.get("id")
            return "decision.created", f"decision:{nid}" if nid else "", stock_name(db, t), "Recorded a decision"
        row = db.one("SELECT id FROM decisions WHERE n=?", (t,)) if t.isdigit() else None
        sid = row["id"] if row else ""
        if act == "decision.lesson":
            return "decision.updated", f"decision:{t}", stock_name(db, sid), "Added a lesson"
        if act == "decision.remove":
            return "decision.deleted", f"decision:{t}", stock_name(db, sid), "Moved to the trash"
    if act.startswith("duck."):
        if act == "duck.add":
            nid = u.get("id")
            return "evidence.created", f"evidence:{nid}" if nid else "", stock_name(db, t), "Added evidence"
        if act == "duck.edit":
            nid = u.get("id")
            return "evidence.updated", f"evidence:{nid}" if nid else "", stock_name(db, t), "Updated evidence"
        if act == "duck.remove":
            row = db.one("SELECT id FROM ducks WHERE n=?", (t,)) if t.isdigit() else None
            return "evidence.deleted", f"evidence:{t}", stock_name(db, row["id"] if row else ""), "Moved to the trash"
    if act.startswith("task."):
        row = db.one("SELECT targets FROM tasks WHERE id=?", (t,)) if t.isdigit() else None
        title = task_title(db, row["targets"] if row else [])
        m = {"task.add": ("task.created", "Queued a task"), "task.done": ("task.finished", "Finished"),
             "task.failed": ("task.failed", "Failed"), "task.cancel": ("task.cancelled", "Cancelled")}
        if act in m:
            return m[act][0], f"task:{t}", title, m[act][1]
    if act.startswith("watch."):
        row = db.one("SELECT name, targets FROM watches WHERE id=?", (t,)) if t.isdigit() else None
        title = watch_title(db, (row["name"] if row else d.get("name")), row["targets"] if row else [])
        m = {"watch.add": ("watch.created", "Created a watch"), "watch.edit": ("watch.updated", "Updated a watch"),
             "watch.remove": ("watch.deleted", "Moved to the trash")}
        if act in m:
            return m[act][0], f"watch:{t}", title, m[act][1]
    if act.startswith("list."):
        if act in ("list.follow", "list.unfollow"):
            lid = d.get("list")
            return "list.updated", f"list:{lid}" if lid else "", stock_name(db, t), ("Followed" if act == "list.follow" else "Stopped following")
        row = db.one("SELECT name FROM lists WHERE id=?", (t,)) if t.isdigit() else None
        title = safe_title(d.get("name") or (row["name"] if row else ""), "Watchlist")
        m = {"list.add": ("list.created", "Created a list"), "list.rename": ("list.updated", "Renamed a list"),
             "list.remove": ("list.deleted", "Moved to the trash")}
        if act in m:
            return m[act][0], f"list:{t}", title, m[act][1]
    if act == "feed.add":
        return "feed.created", "", safe_title(t, "News feed"), "Added a news feed"
    if act.startswith("provider."):
        m = {"provider.key": "Added a source key", "provider.remove": "Removed a source key",
             "provider.on": "Switched on", "provider.off": "Switched off"}
        if act in m:
            return "provider.updated", f"provider:{t}", provider_title(t), m[act]
    return None


def _seen(db: DB) -> None:
    db.x("DELETE FROM changes_upto")
    db.x(
        "INSERT INTO changes_upto(activity_id, alert_id) VALUES("
        "(SELECT COALESCE(MAX(id), 0) FROM activity), (SELECT COALESCE(MAX(n), 0) FROM alerts))"
    )


def fill(db: DB) -> None:
    """Backfill lines from pre-0.3.1 activity, alerts and keys once at start. Safe on restart and after rollback."""
    with db.tx():
        upto = db.one("SELECT MAX(activity_id) AS act, MAX(alert_id) AS al FROM changes_upto") or {}
        act_upto, al_upto = int(upto.get("act") or 0), int(upto.get("al") or 0)
        for a in db.q(
            "SELECT * FROM activity WHERE id > ? AND NOT EXISTS (SELECT 1 FROM changes c WHERE c.activity_id = activity.id) ORDER BY id",
            (act_upto,),
        ):
            told = _from_activity(db, a)
            if told:
                record(db, Actor(a["who"], a["via"]), told[0], told[1], told[2], told[3], activity_id=a["id"], at=a["t"])
        for al in db.q(
            "SELECT * FROM alerts WHERE n > ? AND NOT EXISTS (SELECT 1 FROM changes c WHERE c.object = 'alert:' || alerts.n AND c.kind = ?) ORDER BY n",
            (al_upto, f"{SLUG}.alert.created"),
        ):
            record(db, ITSELF, "alert.created", f"alert:{al['n']}", alert_title(db, al["id"], al["kind"]), alert_summary(al["kind"]), at=al["at"])
        for t in db.q(
            "SELECT * FROM tokens WHERE kind = 'key' AND NOT EXISTS (SELECT 1 FROM changes c WHERE c.object = 'key:' || tokens.id AND c.kind = ?) ORDER BY id",
            (f"{SLUG}.key.created",),
        ):
            record(db, NOBODY, "key.created", f"key:{t['id']}", safe_title(t["name"], "API key"), "New key", uid=t["user_id"], at=t["created_at"])
        _seen(db)


def prune(db: DB, now_ts: float | None = None) -> int:
    """30 days after something was deleted (and not restored since), remove its lines from `changes`."""
    old = (dbm.now() if now_ts is None else now_ts) - KEPT_DAYS * 86400
    gone = 0
    with db.tx():
        _seen(db)
        dead = db.q(
            "SELECT c.id, c.object, c.at FROM changes c WHERE c.kind LIKE '%.deleted' AND c.at < ? "
            "AND (c.object = '' OR NOT EXISTS (SELECT 1 FROM changes r WHERE r.object = c.object AND r.kind LIKE '%.restored' AND r.at >= c.at))",
            (old,),
        )
        for d in dead:
            gone += db.x(
                "DELETE FROM changes WHERE id = ? OR (object = ? AND object <> '' AND at <= ?)",
                (d["id"], d["object"], d["at"]),
            ).rowcount
        # Rows from alerts or keys removed by 0.3.0 without a .deleted tombstone
        gone += db.x(
            "DELETE FROM changes WHERE at < ? AND object LIKE 'alert:%' "
            "AND CAST(substr(object, 7) AS INTEGER) NOT IN (SELECT n FROM alerts)",
            (old,),
        ).rowcount
        gone += db.x(
            "DELETE FROM changes WHERE at < ? AND object LIKE 'key:%' "
            "AND CAST(substr(object, 5) AS INTEGER) NOT IN (SELECT id FROM tokens WHERE kind = 'key')",
            (old,),
        ).rowcount
    return int(gone)
