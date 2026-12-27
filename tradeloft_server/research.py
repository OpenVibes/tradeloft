"""What people and agents write down: pages, saved comparisons, collections, the ducks that hold a view in place, and
decisions to look back on. Agents' work arrives as a draft; a person keeps it. Numbers an agent states are checked against
the ones measured here and marked."""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from typing import Any

from . import changes, company, outlook
from .db import Actor, Conflict, Forbidden, Invalid, NotFound, iso, jdump, jload, now, short
from .loft import Loft
from .market import BENCH, IST
from .portfolio import amount

PAGE_KINDS = ("note", "thesis", "report", "brief")
CALLS = ("buy", "wait", "skip", "hold", "sell")
UNDOABLE = {"watches": "id", "lists": "id", "pages": "id", "comparisons": "id", "collections": "id", "ducks": "n", "decisions": "n"}


def slugify(s: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s.lower())).strip("-")[:60] or "page"


class Research(Loft):
    # ------------------------------------------------------------ pages

    def _slug(self, table: str, title: str) -> str:
        s, n = slugify(title), 1
        while self.db.val(f"SELECT 1 FROM {table} WHERE slug=?", (s if n == 1 else f"{s}-{n}",)):
            n += 1
        return s if n == 1 else f"{s}-{n}"

    def _facts(self, facts: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        """Mark each stated number: checked (matches ours), differs, cited (has a link), or unproven."""
        out = []
        for f in (facts or [])[:80]:
            if not isinstance(f, dict) or not str(f.get("text") or "").strip():
                continue
            g: dict[str, Any] = {"text": str(f["text"]).strip()[:400], "url": str(f.get("url") or "")[:900], "mark": "unproven"}
            if g["url"] and re.match(r"https?://", g["url"]):
                g["mark"] = "cited"
            else:
                g["url"] = ""
            if f.get("stock") and f.get("metric") and f.get("value") is not None:
                try:
                    i, v = self.m.resolve(str(f["stock"]))["id"], float(f["value"])
                    ours = self.measure(i, str(f["metric"]))
                    g |= {"id": i, "metric": str(f["metric"]), "value": v}
                    if ours is not None:
                        g["ours"] = round(ours, 4)
                        g["mark"] = "checked" if abs(ours - v) <= max(abs(ours) * 0.03, 0.06) else "differs"
                except (NotFound, ValueError, TypeError):
                    pass
            out.append(g)
        return out

    def measure(self, id_: str, metric: str) -> float | None:
        """One of our own numbers by name: pe, roe, price, return_1Y, fall_from_high (a size, 12 = 12% below), volatility, chance_1M, checks_up …"""
        k = metric.strip()
        if k == "price":
            q = self.m.quote(id_)
            return q["price"] if q else None
        if k.startswith("return_") or k in ("volatility", "fall_from_high", "worst_fall") or k.startswith("chance_"):
            bars = self.m.bars(id_, "10y")
            if len(bars) < 30:
                return None
            if k == "fall_from_high":
                return -outlook.pct(max(b["h"] or b["c"] for b in bars[-252:]), bars[-1]["c"])
            if k == "worst_fall":
                return -outlook.worst_fall(bars[-1260:])["pct"]
            if k == "volatility":
                return outlook.swing_of(bars)[1] * 15.8745 * 100
            if k.startswith("return_"):
                return (outlook.past_returns(bars, self.bench(self.m.get(id_)["market"])).get(k[7:].upper()) or {}).get("pct")
            return next((h["chance"] for h in self.view(id_)["horizons"] if h["h"] == k[7:].upper()), None)
        if k in ("checks_up", "checks_down"):
            return float(self.trend(id_)["for" if k == "checks_up" else "against"])
        got = company.ratios(self.m, id_)["metrics"].get(k)
        return got["value"] if got else None

    def page_out(self, p: dict[str, Any], body: bool = True) -> dict[str, Any]:
        ids = jload(p["targets"], [])
        names = self.m.names(ids)
        facts = jload(p["facts"], [])
        out = {"id": p["id"], "slug": p["slug"], "kind": p["kind"], "title": p["title"], "stocks": [{"id": i, "symbol": names[i]["symbol"], "name": names[i]["name"]} for i in ids if i in names], "status": p["status"], "version": p["version"],
               "by": p["by_"], "via": p["via"], "task": p["task"], "created_at": iso(p["created_at"]), "updated_at": iso(p["updated_at"]), "marks": {k: sum(f["mark"] == k for f in facts) for k in ("checked", "cited", "differs", "unproven")},
               "collections": self.db.q("SELECT c.id,c.slug,c.name FROM collections c JOIN collection_items i ON i.collection=c.id WHERE i.kind='page' AND i.ref=? AND c.trashed_at IS NULL", (str(p["id"]),))}
        text = re.sub(r"(?m)^#.*$|[#*_>`\[\]]|\{\{[^}]*\}\}|\(https?:[^)]*\)", "", p["body"])
        out["excerpt"] = re.sub(r"\s+", " ", text).strip()[:220]
        if body:
            out |= {"body": p["body"], "facts": facts, "sources": jload(p["sources"], []),
                    "versions": [{"version": v["version"], "by": v["by_"], "at": iso(v["at"]), "note": v["note"]} for v in self.db.q("SELECT * FROM page_versions WHERE page=? ORDER BY version DESC LIMIT 40", (p["id"],))]}
        return out

    def _page(self, ref: str | int) -> dict[str, Any]:
        p = self.db.one("SELECT * FROM pages WHERE (id=? OR slug=?) AND trashed_at IS NULL", (ref if str(ref).isdigit() else -1, str(ref)))
        if not p:
            raise NotFound("No such page.")
        return p

    def page(self, ref: str | int) -> dict[str, Any]:
        return self.page_out(self._page(ref))

    def pages(self, kind: str = "", query: str = "", stock: str = "", status: str = "", limit: int = 100, span: changes.Span | None = None) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM pages WHERE trashed_at IS NULL", []
        for cond, v in (("kind=?", kind), ("status=?", status)):
            if v:
                sql += " AND " + cond
                args.append(v)
        if query:
            sql += " AND (title LIKE ? OR body LIKE ?)"
            args += [f"%{query}%"] * 2
        if stock:
            sql += " AND targets LIKE ?"
            args.append(f'%"{self.m.resolve(stock)["id"]}"%')
        if span:
            more, targs = span.sql("created_at", "updated_at")
            sql += more
            args += targs
        return [self.page_out(p, False) for p in self.db.q(sql + " ORDER BY updated_at DESC LIMIT ?", (*args, max(1, min(300, limit))))]

    def pages_about(self, id_: str) -> list[dict[str, Any]]:
        return [self.page_out(p, False) for p in self.db.q("SELECT * FROM pages WHERE trashed_at IS NULL AND targets LIKE ? ORDER BY updated_at DESC LIMIT 8", (f'%"{id_}"%',))]

    def write_page(self, a: Actor, title: str, body: str, kind: str = "note", stocks: list[str] | None = None, facts: list[dict[str, Any]] | None = None, sources: list[Any] | None = None, collection: str = "", task: int | None = None) -> dict[str, Any]:
        title = title.strip()[:160]
        if not title:
            raise Invalid("Give the page a title.")
        if kind not in PAGE_KINDS:
            raise Invalid("Page kinds: " + ", ".join(PAGE_KINDS))
        if len(body) > 200_000:
            raise Invalid("That page is too long.")
        ids, t = self.m.ids(stocks or []), now()
        fs, src = self._facts(facts), self._sources(sources)
        status = "kept" if a.via in ("web", "tradeloft") else "draft"
        with self.db.tx():
            n = self.db.x("INSERT INTO pages(slug,kind,title,body,targets,facts,sources,status,by_,via,task,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (self._slug("pages", title), kind, title, body, jdump(ids), jdump(fs), jdump(src), status, a.who, a.via, task, t, t)).lastrowid
            self.db.x("INSERT INTO page_versions(page,version,title,body,facts,by_,at,note) VALUES(?,1,?,?,?,?,?,'First version')", (n, title, body, jdump(fs), a.who, t))
            aid = self.db.log(a, "page.add", str(n), {"title": title}, {"do": "trash", "table": "pages", "id": n})
            changes.record(self.db, a, "page.created", f"page:{n}", changes.safe_title(title, changes.page_fallback(kind, title)), "Daily brief" if kind == "brief" else "Created", activity_id=aid, at=t)
            if collection:
                self.collect(a, collection, "page", str(n))
            self.db.after(lambda: self.bus.publish({"kind": "page", "id": n}))
        return self.page(n)

    @staticmethod
    def _sources(sources: list[Any] | None) -> list[dict[str, str]]:
        out = []
        for s in (sources or [])[:60]:
            url, title = (s, "") if isinstance(s, str) else (str(s.get("url") or ""), str(s.get("title") or ""))
            if re.match(r"https?://", url):
                out.append({"url": url[:900], "title": title[:200]})
        return out

    def edit_page(self, a: Actor, ref: str | int, title: str | None = None, body: str | None = None, stocks: list[str] | None = None, facts: list[dict[str, Any]] | None = None, sources: list[Any] | None = None,
                  note: str = "", status: str | None = None, base_version: int | None = None, append: str = "") -> dict[str, Any]:
        p = self._page(ref)
        if base_version is not None and base_version != p["version"]:
            raise Conflict(f"Someone changed this page (version {p['version']} now). Read it again first.")
        new = {"title": (title or p["title"]).strip()[:160], "body": p["body"] + ("\n\n" + append if append else "") if body is None else body, "targets": jdump(self.m.ids(stocks)) if stocks is not None else p["targets"],
               "facts": jdump(self._facts(facts)) if facts is not None else p["facts"], "sources": jdump(self._sources(sources)) if sources is not None else p["sources"], "status": p["status"]}
        if status:
            if status not in ("draft", "kept"):
                raise Invalid("A page is a draft or kept.")
            if status == "kept" and a.via != "web":
                raise Forbidden("Only a person can keep a page.")
            new["status"] = status
        text = new["title"] != p["title"] or new["body"] != p["body"] or facts is not None
        if text and a.via not in ("web", "tradeloft"):
            new["status"] = "draft"                       # an agent's change is looked at again
        if all(new[k] == p[k] for k in new) and not text:
            return self.page(p["id"])
        v, t = p["version"] + (1 if text else 0), now()
        sm = "Updated" if text else ("Kept" if status == "kept" else "Set back to draft" if status == "draft" else "Updated")
        with self.db.tx():
            self.db.x(f"UPDATE pages SET {','.join(k + '=?' for k in new)}, version=?, updated_at=? WHERE id=?", (*new.values(), v, t, p["id"]))
            if text:
                self.db.x("INSERT INTO page_versions(page,version,title,body,facts,by_,at,note) VALUES(?,?,?,?,?,?,?,?)", (p["id"], v, new["title"], new["body"], new["facts"], a.who, t, note.strip()[:200]))
            aid = self.db.log(a, "page.edit" if text else "page." + (status or "edit"), str(p["id"]), {"title": new["title"]}, {"do": "restore", "table": "pages", "id": p["id"], "row": {k: p[k] for k in new}})
            changes.record(self.db, a, "page.updated", f"page:{p['id']}", changes.safe_title(new["title"], changes.page_fallback(p["kind"], new["title"])), sm, activity_id=aid, at=t)
            self.db.after(lambda: self.bus.publish({"kind": "page", "id": p["id"]}))
        return self.page(p["id"])

    def page_version(self, ref: str | int, version: int) -> dict[str, Any]:
        v = self.db.one("SELECT * FROM page_versions WHERE page=? AND version=?", (self._page(ref)["id"], version))
        if not v:
            raise NotFound("No such version.")
        return {"version": v["version"], "title": v["title"], "body": v["body"], "facts": jload(v["facts"], []), "by": v["by_"], "at": iso(v["at"]), "note": v["note"]}

    # ------------------------------------------------------------ comparisons

    def save_comparison(self, a: Actor, stocks: list[str], name: str = "", question: str = "", cells: list[dict[str, Any]] | None = None, verdict: str = "", picks: dict[str, str] | None = None, collection: str = "", id: int | None = None) -> dict[str, Any]:  # noqa: A002
        """New, or with `id` an update of a saved one. Keeps the numbers of the day it was made."""
        old = self._comparison(id) if id else None
        ids = self.m.ids(stocks) if stocks else jload(old["targets"], []) if old else []
        if not 2 <= len(ids) <= 8:
            raise Invalid("Compare 2 to 8 at a time.")
        clean, wrote = [], {(c["q"], c["id"], c["text"]): c["by"] for c in jload(old["cells"], [])} if old else {}
        for c in (cells or [])[:200]:
            q, s = str(c.get("question") or c.get("q") or "").strip()[:160], c.get("stock") or c.get("id")
            said = c.get("text") if "text" in c else c.get("answer")
            if not q or not s or said is None:
                raise Invalid("Each answer needs a question, a stock and a text.")
            if str(said).strip():
                clean.append({"q": q, "id": self.m.resolve(str(s))["id"], "text": str(said).strip()[:600], "url": str(c.get("url") or "")[:900] if re.match(r"https?://", str(c.get("url") or "")) else "", "by": a.who})
                clean[-1]["by"] = wrote.get((q, clean[-1]["id"], clean[-1]["text"]), a.who)
        chosen = {h: self.m.resolve(v)["id"] for h, v in (picks or {}).items() if h in outlook.HORIZONS and v}
        names = self.m.names(ids)
        t = now()
        row = {"name": name.strip()[:120] or (old["name"] if old else " vs ".join(names[i]["symbol"] for i in ids)), "question": question.strip()[:300] or (old["question"] if old else ""), "targets": jdump(ids),
               "cells": jdump(clean) if cells is not None else (old["cells"] if old else "[]"), "verdict": verdict.strip()[:6000] or (old["verdict"] if old else ""), "verdict_by": a.who if verdict.strip() else (old["verdict_by"] if old else ""),
               "picks": jdump(chosen) if picks is not None else (old["picks"] if old else "{}"), "updated_at": t, "status": "kept" if a.via == "web" else "draft"}
        quotes = None if old else self.m.quotes(ids)
        with self.db.tx():
            if old:
                self.db.x(f"UPDATE comparisons SET {','.join(k + '=?' for k in row)} WHERE id=?", (*row.values(), id))
                aid = self.db.log(a, "comparison.edit", str(id), {"name": row["name"]}, {"do": "restore", "table": "comparisons", "id": id, "row": {k: old[k] for k in row}})
                changes.record(self.db, a, "comparison.updated", f"comparison:{id}", changes.safe_title(row["name"], "Comparison"), "Updated", activity_id=aid, at=t)
                n = id
            else:
                row |= {"frozen": jdump({"at": iso(t), "price": {i: quotes[i]["price"] for i in ids if i in (quotes or {})}}), "by_": a.who, "via": a.via, "created_at": t}
                n = self.db.x(f"INSERT INTO comparisons({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values())).lastrowid
                aid = self.db.log(a, "comparison.add", str(n), {"name": row["name"]}, {"do": "trash", "table": "comparisons", "id": n})
                changes.record(self.db, a, "comparison.created", f"comparison:{n}", changes.safe_title(row["name"], "Comparison"), "Created", activity_id=aid, at=t)
            if collection:
                self.collect(a, collection, "comparison", str(n))
            self.db.after(lambda: self.bus.publish({"kind": "comparison", "id": n}))
        return self.comparison(n, full=False)

    def _comparison(self, n: int) -> dict[str, Any]:
        c = self.db.one("SELECT * FROM comparisons WHERE id=? AND trashed_at IS NULL", (n,))
        if not c:
            raise NotFound("No such comparison.")
        return c

    @staticmethod
    def saved_on(at: float) -> str:
        return datetime.fromtimestamp(at, IST).date().isoformat()

    def comparison_out(self, c: dict[str, Any]) -> dict[str, Any]:
        ids, fr = jload(c["targets"], []), jload(c["frozen"], {}) or {}
        names, quotes = self.m.names(ids), self.m.quotes(ids)
        fr["price"] = {i: p / self.m.growth(i, self.saved_on(c["created_at"])) if p and i in names else p for i, p in (fr.get("price") or {}).items()}
        return {"id": c["id"], "name": c["name"], "question": c["question"], "stocks": [{"id": i, "symbol": names[i]["symbol"], "name": names[i]["name"], "then": (fr.get("price") or {}).get(i), "now": (quotes.get(i) or {}).get("price"),
                "since_pct": round((quotes[i]["price"] / fr["price"][i] - 1) * 100, 1) if i in quotes and (fr.get("price") or {}).get(i) else None} for i in ids if i in names], "cells": jload(c["cells"], []), "verdict": c["verdict"], "verdict_by": c["verdict_by"],
                "picks": jload(c["picks"], {}), "status": c["status"], "by": c["by_"], "via": c["via"], "created_at": iso(c["created_at"]), "updated_at": iso(c["updated_at"])}

    def comparison(self, n: int, full: bool = True, span: str = "1Y") -> dict[str, Any]:
        c = self.comparison_out(self._comparison(n))
        return c | {"live": self.compare([s["id"] for s in c["stocks"]], span)} if full else c

    def comparisons(self, span: changes.Span | None = None) -> list[dict[str, Any]]:
        more, args = span.sql("created_at", "updated_at") if span else ("", [])
        return [self.comparison_out(c) for c in self.db.q(f"SELECT * FROM comparisons WHERE trashed_at IS NULL{more} ORDER BY updated_at DESC LIMIT 200", args)]

    def keep_comparison(self, a: Actor, n: int) -> dict[str, Any]:
        c = self._comparison(n)
        if a.via != "web":
            raise Forbidden("Only a person can keep a comparison.")
        if c["status"] != "kept":
            t = now()
            with self.db.tx():
                self.db.x("UPDATE comparisons SET status='kept', updated_at=? WHERE id=?", (t, n))
                changes.record(self.db, a, "comparison.updated", f"comparison:{n}", changes.safe_title(c["name"], "Comparison"), "Kept", at=t)
        return self.comparison(n, False)

    # ------------------------------------------------------------ collections

    def _collection(self, ref: str | int) -> dict[str, Any]:
        c = self.db.one("SELECT * FROM collections WHERE (id=? OR slug=? OR lower(name)=?) AND trashed_at IS NULL", (ref if str(ref).isdigit() else -1, str(ref), str(ref).lower()))
        if not c:
            raise NotFound(f"No collection called '{ref}'.")
        return c

    def new_collection(self, a: Actor, name: str, about: str = "", color: str = "") -> dict[str, Any]:
        name = name.strip()[:80]
        if not name:
            raise Invalid("Give the collection a name.")
        if self.db.val("SELECT 1 FROM collections WHERE lower(name)=? AND trashed_at IS NULL", (name.lower(),)):
            raise Conflict("There is a collection with that name.")
        t = now()
        with self.db.tx():
            n = self.db.x("INSERT INTO collections(slug,name,about,color,by_,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (self._slug("collections", name), name, about.strip()[:600], color[:20], a.who, t, t)).lastrowid
            aid = self.db.log(a, "collection.add", str(n), {"name": name}, {"do": "trash", "table": "collections", "id": n})
            changes.record(self.db, a, "collection.created", f"collection:{n}", changes.safe_title(name, "Collection"), "Created", activity_id=aid, at=t)
        return self.collection(n)

    def edit_collection(self, a: Actor, ref: str | int, name: str | None = None, about: str | None = None, color: str | None = None) -> dict[str, Any]:
        c = self._collection(ref)
        new = {"name": (name or c["name"]).strip()[:80], "about": c["about"] if about is None else about.strip()[:600], "color": c["color"] if color is None else color[:20]}
        if any(new[k] != c[k] for k in new):
            t = now()
            with self.db.tx():
                self.db.x("UPDATE collections SET name=?, about=?, color=?, updated_at=? WHERE id=?", (*new.values(), t, c["id"]))
                aid = self.db.log(a, "collection.edit", str(c["id"]), {"name": new["name"]}, {"do": "restore", "table": "collections", "id": c["id"], "row": {k: c[k] for k in new}})
                changes.record(self.db, a, "collection.updated", f"collection:{c['id']}", changes.safe_title(new["name"], "Collection"), "Updated", activity_id=aid, at=t)
        return self.collection(c["id"])

    def collect(self, a: Actor, ref: str | int, kind: str, item: str, remove: bool = False) -> dict[str, Any]:
        """Put a page, comparison or stock in a collection (made when it's new), or take it out."""
        if kind not in ("page", "comparison", "stock"):
            raise Invalid("A collection holds pages, comparisons and stocks.")
        with self.db.tx():
            try:
                c = self._collection(ref)
            except NotFound:
                if remove:
                    raise
                c = self.new_collection(a, str(ref))
            key = str(self._page(item)["id"]) if kind == "page" else str(self._comparison(int(item))["id"]) if kind == "comparison" else self.m.resolve(item)["id"]
            t = now()
            if remove:
                changed = self.db.x("DELETE FROM collection_items WHERE collection=? AND kind=? AND ref=?", (c["id"], kind, key)).rowcount
            else:
                changed = self.db.x("INSERT OR IGNORE INTO collection_items(collection,kind,ref,pos,added_at) VALUES(?,?,?,(SELECT COALESCE(MAX(pos),0)+1 FROM collection_items WHERE collection=?),?)", (c["id"], kind, key, c["id"], t)).rowcount
            if changed:
                self.db.x("UPDATE collections SET updated_at=? WHERE id=?", (t, c["id"]))
                aid = self.db.log(a, "collection.out" if remove else "collection.in", str(c["id"]), {"kind": kind, "ref": key})
                changes.record(self.db, a, "collection.updated", f"collection:{c['id']}", changes.safe_title(c["name"], "Collection"), "Removed an item" if remove else "Added an item", activity_id=aid, at=t)
        return self.collection(c["id"])

    def collection(self, ref: str | int, span: changes.Span | None = None) -> dict[str, Any]:
        c = self._collection(ref)
        items = self.db.q("SELECT * FROM collection_items WHERE collection=? ORDER BY pos", (c["id"],))
        got = lambda k: [i["ref"] for i in items if i["kind"] == k]  # noqa: E731
        more, targs = span.sql("created_at", "updated_at") if span else ("", [])
        pages = [self.page_out(p, False) for i in got("page") for p in self.db.q(f"SELECT * FROM pages WHERE id=? AND trashed_at IS NULL{more}", (i, *targs))]
        comps = [self.comparison_out(x) for i in got("comparison") for x in self.db.q(f"SELECT * FROM comparisons WHERE id=? AND trashed_at IS NULL{more}", (i, *targs))]
        return {"id": c["id"], "slug": c["slug"], "name": c["name"], "about": c["about"], "color": c["color"], "by": c["by_"], "created_at": iso(c["created_at"]), "updated_at": iso(c["updated_at"]), "pages": pages, "comparisons": comps, "stocks": self.tiles(got("stock"))}

    def collections(self, span: changes.Span | None = None) -> list[dict[str, Any]]:
        more, args = span.sql("created_at", "updated_at") if span else ("", [])
        out = []
        for c in self.db.q(f"SELECT * FROM collections WHERE trashed_at IS NULL{more} ORDER BY updated_at DESC", args):
            n = {r["kind"]: r["n"] for r in self.db.q("SELECT kind,COUNT(*) AS n FROM collection_items WHERE collection=? GROUP BY kind", (c["id"],))}
            out.append({"id": c["id"], "slug": c["slug"], "name": c["name"], "about": c["about"], "color": c["color"], "pages": n.get("page", 0), "comparisons": n.get("comparison", 0), "stocks": n.get("stock", 0), "created_at": iso(c["created_at"]), "updated_at": iso(c["updated_at"])})
        return out

    def remove(self, a: Actor, table: str, n: int) -> None:
        """Into the trash; the activity log can bring it back."""
        key = UNDOABLE[table]
        row = self.db.one(f"SELECT * FROM {table} WHERE {key}=? AND trashed_at IS NULL", (n,))
        if not row:
            raise NotFound("Nothing there to remove.")
        t = now()
        with self.db.tx():
            self.db.x(f"UPDATE {table} SET trashed_at=? WHERE {key}=? AND trashed_at IS NULL", (t, n))
            aid = self.db.log(a, table.rstrip("s") + ".remove", str(n), {}, {"do": "untrash", "table": table, "id": n})
            if table == "pages":
                changes.record(self.db, a, "page.deleted", f"page:{n}", changes.safe_title(row["title"], changes.page_fallback(row["kind"], row["title"])), "Moved to the trash", activity_id=aid, at=t)
            elif table == "comparisons":
                changes.record(self.db, a, "comparison.deleted", f"comparison:{n}", changes.safe_title(row["name"], "Comparison"), "Moved to the trash", activity_id=aid, at=t)
            elif table == "collections":
                changes.record(self.db, a, "collection.deleted", f"collection:{n}", changes.safe_title(row["name"], "Collection"), "Moved to the trash", activity_id=aid, at=t)
            elif table == "ducks":
                changes.record(self.db, a, "evidence.deleted", f"evidence:{n}", changes.stock_name(self.db, row["id"]), "Moved to the trash", activity_id=aid, at=t)
            elif table == "decisions":
                changes.record(self.db, a, "decision.deleted", f"decision:{n}", changes.stock_name(self.db, row["id"]), "Moved to the trash", activity_id=aid, at=t)

    # ------------------------------------------------------------ ducks: what holds a view in place

    def add_duck(self, a: Actor, stock: str, text: str, side: str = "for", metric: str = "", op: str = "", value: float | None = None, by_date: str = "", horizon: str = "1Y", weight: int = 2, url: str = "", page: int | None = None) -> dict[str, Any]:
        i, text = self.m.resolve(stock)["id"], text.strip()[:400]
        if len(text) < 4:
            raise Invalid("Write the evidence in a sentence.")
        if side not in ("for", "against") or horizon not in outlook.HORIZONS:
            raise Invalid("Evidence is 'for' or 'against', over 1D, 1W, 1M, 1Y, 5Y or 10Y.")
        if metric:
            if op not in (">", "<") or value is None:
                raise Invalid("A measured duck needs a metric, > or <, and a number.")
            if self.measure(i, metric) is None:
                raise Invalid(f"'{metric}' can't be measured for this stock. Try pe, roe, profit_yoy, sales_yoy, price, return_1Y, volatility …")
        if by_date:
            date.fromisoformat(by_date)
        t = now()
        with self.db.tx():
            n = self.db.x("INSERT INTO ducks(id,side,text,metric,op,value,by_date,horizon,weight,url,page,by_,via,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (i, side, text, metric, op if metric else "", value if metric else None, by_date or None, horizon, max(1, min(3, int(weight))), url[:900] if re.match(r"https?://", url or "") else "", page, a.who, a.via, t, t)).lastrowid
            aid = self.db.log(a, "duck.add", i, {"text": short(text, 90)}, {"do": "trash", "table": "ducks", "id": n})
            changes.record(self.db, a, "evidence.created", f"evidence:{n}", changes.stock_name(self.db, i), "Added evidence", activity_id=aid, at=t)
        self.check_ducks(i)
        return next(d for d in self.ducks(i) if d["n"] == n)

    def edit_duck(self, a: Actor, n: int, status: str | None = None, text: str | None = None, weight: int | None = None, value: float | None = None) -> dict[str, Any]:
        d = self.db.one("SELECT * FROM ducks WHERE n=? AND trashed_at IS NULL", (n,))
        if not d:
            raise NotFound("No such duck.")
        if status and (status not in ("open", "holding", "slipping", "lifted") or d["metric"]):
            raise Invalid("A measured duck sets its own status." if d["metric"] else "Status: open, holding, slipping or lifted.")
        new = {"status": status or d["status"], "text": (text or d["text"]).strip()[:400], "weight": max(1, min(3, int(weight or d["weight"]))), "value": d["value"] if value is None else value}
        if any(new[k] != d[k] for k in new):
            t = now()
            with self.db.tx():
                self.db.x("UPDATE ducks SET status=?, text=?, weight=?, value=?, checked_at=?, updated_at=? WHERE n=?", (*new.values(), t, t, n))
                aid = self.db.log(a, "duck.edit", d["id"], new, {"do": "restore", "table": "ducks", "id": n, "row": {k: d[k] for k in new}})
                changes.record(self.db, a, "evidence.updated", f"evidence:{n}", changes.stock_name(self.db, d["id"]), "Updated evidence", activity_id=aid, at=t)
        self.check_ducks(d["id"])
        return next(x for x in self.ducks(d["id"]) if x["n"] == n)

    def check_ducks(self, id_: str | None = None) -> list[dict[str, Any]]:
        """Measure again. Returns the ones whose status got worse."""
        worse = []
        for d in self.db.q("SELECT * FROM ducks WHERE trashed_at IS NULL AND metric<>'' AND (? IS NULL OR id=?)", (id_, id_)):
            try:
                x = self.measure(d["id"], d["metric"])
            except (Invalid, NotFound):
                x = None
            if x is None:
                continue
            true = x > d["value"] if d["op"] == ">" else x < d["value"]
            near = abs(x - d["value"]) <= max(abs(d["value"]) * 0.08, 0.5)
            st = ("slipping" if near else "holding") if true else ("open" if d["by_date"] and d["by_date"] > date.today().isoformat() and d["status"] == "open" else "lifted")
            order = {"holding": 0, "open": 0, "slipping": 1, "lifted": 2}
            if order[st] > order[d["status"]] and d["checked_at"]:
                worse.append(d | {"status": st, "reading": x})
            self.db.x("UPDATE ducks SET status=?, reading=?, checked_at=? WHERE n=?", (st, x, time.time(), d["n"]))
        return worse

    def duck_out(self, d: dict[str, Any]) -> dict[str, Any]:
        lab = company.LABELS.get(d["metric"], (d["metric"].replace("_", " "), "", ""))
        return {"n": d["n"], "id": d["id"], "side": d["side"], "text": d["text"], "metric": d["metric"], "metric_name": lab[0], "unit": lab[1], "op": d["op"], "value": d["value"], "by_date": d["by_date"], "horizon": d["horizon"], "weight": d["weight"],
                "url": d["url"], "status": d["status"], "reading": round(d["reading"], 2) if d["reading"] is not None else None, "checked_at": iso(d["checked_at"]), "by": d["by_"], "via": d["via"], "created_at": iso(d["created_at"]),
                "updated_at": iso(d.get("updated_at") or d["checked_at"] or d["created_at"])}

    def ducks(self, id_: str, span: changes.Span | None = None) -> list[dict[str, Any]]:
        more, args = span.sql("created_at", "COALESCE(updated_at, checked_at, created_at)") if span else ("", [])
        return [self.duck_out(d) for d in self.db.q(f"SELECT * FROM ducks WHERE id=? AND trashed_at IS NULL{more} ORDER BY side DESC, weight DESC, n", (id_, *args))]

    def slipping(self) -> list[dict[str, Any]]:
        rows = self.db.q("SELECT * FROM ducks WHERE trashed_at IS NULL AND side='for' AND status IN ('slipping','lifted') ORDER BY checked_at DESC LIMIT 8")
        names = self.m.names(r["id"] for r in rows)
        return [self.duck_out(r) | {"symbol": names[r["id"]]["symbol"], "name": names[r["id"]]["name"]} for r in rows if r["id"] in names]

    # ------------------------------------------------------------ decisions, to learn from later

    def decide(self, a: Actor, stock: str, call: str, reason: str, horizon: str = "1M", sure: int = 55, wrong_if: str = "", review_on: str = "") -> dict[str, Any]:
        i = self.m.resolve(stock)["id"]
        if call not in CALLS or horizon not in outlook.HORIZONS:
            raise Invalid("Call: " + ", ".join(CALLS) + ". Horizon: " + ", ".join(outlook.HORIZONS))
        if len(reason.strip()) < 8:
            raise Invalid("Write one sentence on why. It's the part worth reading later.")
        q, b = self.m.quote(i), self.m.quote(BENCH.get(self.m.get(i)["market"], "IDX:SP500"))
        t = now()
        with self.db.tx():
            n = self.db.x("INSERT INTO decisions(id,at,call,horizon,price,bench,reason,wrong_if,sure,review_on,by_,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                          (i, t, call, horizon, q["price"] if q else None, b["price"] if b else None, reason.strip()[:1200], wrong_if.strip()[:600], max(50, min(99, int(sure))),
                           review_on or (date.today() + timedelta(days=round(outlook.DAYS[horizon] * 1.45))).isoformat(), a.who, t)).lastrowid
            aid = self.db.log(a, "decision.add", i, {"call": call}, {"do": "trash", "table": "decisions", "id": n})
            changes.record(self.db, a, "decision.created", f"decision:{n}", changes.stock_name(self.db, i), "Recorded a decision", activity_id=aid, at=t)
        return next(d for d in self.decisions(i) if d["n"] == n)

    def decisions(self, id_: str | None = None, span: changes.Span | None = None) -> list[dict[str, Any]]:
        more, targs = span.sql("at", "COALESCE(updated_at, at)") if span else ("", [])
        rows = self.db.q(f"SELECT * FROM decisions WHERE trashed_at IS NULL AND (? IS NULL OR id=?){more} ORDER BY at DESC LIMIT 200", (id_, id_, *targs))
        names = self.m.names(r["id"] for r in rows)
        out = []
        for r in rows:
            ins = names[r["id"]]
            q, b = self.m.quote(r["id"]), self.m.quote(BENCH.get(ins["market"], "IDX:SP500"))
            r["price"] = r["price"] / self.m.growth(r["id"], self.saved_on(r["at"])) if r["price"] else r["price"]
            res = (q["price"] / r["price"] - 1) * 100 if q and r["price"] else None
            ben = (b["price"] / r["bench"] - 1) * 100 if b and r["bench"] else None
            out.append({"n": r["n"], "id": r["id"], "symbol": ins["symbol"], "name": ins["name"], "at": iso(r["at"]), "created_at": iso(r["at"]), "updated_at": iso(r.get("updated_at") or r["at"]),
                        "call": r["call"], "horizon": r["horizon"], "price": r["price"], "reason": r["reason"], "wrong_if": r["wrong_if"], "sure": r["sure"], "review_on": r["review_on"],
                        "due": bool(r["review_on"] and r["review_on"] <= date.today().isoformat() and not r["lesson"]), "lesson": r["lesson"], "since_pct": round(res, 1) if res is not None else None, "market_pct": round(ben, 1) if ben is not None else None, "by": r["by_"]})
        return out

    def lesson(self, a: Actor, n: int, text: str) -> None:
        row = self.db.one("SELECT id, lesson FROM decisions WHERE n=? AND trashed_at IS NULL", (n,))
        if not row:
            raise NotFound("No such decision.")
        clean = text.strip()[:1200]
        t = now()
        with self.db.tx():
            self.db.x("UPDATE decisions SET lesson=?, updated_at=? WHERE n=? AND trashed_at IS NULL", (clean, t, n))
            aid = self.db.log(a, "decision.lesson", str(n))
            changes.record(self.db, a, "decision.updated", f"decision:{n}", changes.stock_name(self.db, row["id"]), "Added a lesson", activity_id=aid, at=t)

    # ------------------------------------------------------------ search and undo

    def find(self, text: str, span: changes.Span | None = None) -> dict[str, Any]:
        t = text.strip()
        return {"stocks": self.m.search(t, 8), "pages": self.pages(query=t, limit=6, span=span) if len(t) > 1 else [], "collections": [c for c in self.collections(span=span) if t.lower() in c["name"].lower()][:4],
                "comparisons": [{"id": c["id"], "name": c["name"]} for c in self.comparisons(span=span) if t.lower() in c["name"].lower()][:4]}

    def activity(self, limit: int = 80, span: changes.Span | None = None) -> list[dict[str, Any]]:
        more, targs = span.sql("t", "t") if span else ("", [])
        rows = [{**r, "detail": jload(r["detail"], {})} for r in self.db.q(f"SELECT * FROM activity WHERE 1=1{more} ORDER BY id DESC LIMIT ?", (*targs, max(1, min(400, limit))))]
        return [{"id": r["id"], "at": iso(r["t"]), "who": r["who"], "via": r["via"], "action": r["action"], "text": self.said(r), "target": r["target"], "detail": r["detail"], "can_undo": bool(r["undo"]) and not r["undone_at"], "undone": bool(r["undone_at"])} for r in rows]

    def said(self, r: dict[str, Any]) -> str:
        """One log line in words, to follow the person's name."""
        kind, _, did = r["action"].partition(".")
        d, t = r["detail"], r["target"]
        row = lambda table, col, n=None: str(self.db.val(f"SELECT {col} FROM {table} WHERE {UNDOABLE.get(table, 'id')}=?", (n or t,), "") or "")  # noqa: E731
        stock = lambda i: (row("instruments", "name", i) or i)  # noqa: E731
        if r["action"] == "undo":
            return "took back: " + (lambda o: self.said({**o, "detail": jload(o["detail"], {})}) if o else "something")(self.db.one("SELECT * FROM activity WHERE id=?", (t,)))
        if kind == "list" and did in ("follow", "unfollow"):
            return f"{'followed' if did == 'follow' else 'stopped following'} {stock(t)}"
        if kind == "collection" and did in ("in", "out"):
            what = {"stock": lambda: stock(d.get("ref")), "page": lambda: f"“{row('pages', 'title', d.get('ref'))}”", "comparison": lambda: f"“{row('comparisons', 'name', d.get('ref'))}”"}.get(d.get("kind"), lambda: "something")()
            return f"{'put' if did == 'in' else 'took'} {what} {'in' if did == 'in' else 'out of'} {row('collections', 'name')}"
        if kind == "provider":
            return {"key": "added a key for", "remove": "forgot the key for", "on": "switched on", "off": "switched off"}[did] + f" {t}"
        if kind in ("trade", "holding"):
            q, each = d.get("qty") or 0, d.get("price") or 0
            many = f"{amount(q, True)} {stock(t)} for {q * each:,.2f} {d['cur']}" if d.get("cur") else f"{amount(q)} {stock(t)} at {each:,.2f}"
            return {"trade.add": f"wrote down {'selling' if d.get('side') == 'sell' else 'buying'} {many}", "trade.edit": f"corrected a trade in {stock(t)}", "trade.remove": f"removed a trade in {stock(t)}", "holding.set": f"set the holding to {many}",
                    "holding.remove": f"took {stock(t)} off the portfolio", "holding.import": f"brought {d.get('count')} {'trades' if d.get('kind') == 'trades' else 'holdings'} into the portfolio"}.get(r["action"], r["action"])
        if kind == "feed":
            return f"added the news feed {t}"
        if kind == "decision":
            return f"wrote down what they learned about {stock(row('decisions', 'id'))}" if did == "lesson" else f"decided on {stock(t)}: {d.get('call')}"
        verb = {"add": {"page": "wrote", "comparison": "compared", "task": "asked:", "watch": "started the watch"}.get(kind, "added the " + {"duck": "reason"}.get(kind, kind)), "edit": "changed the " + {"duck": "reason", "comparison": "comparison"}.get(kind, kind),
                "remove": "removed the " + {"duck": "reason"}.get(kind, kind), "rename": "renamed the " + kind, "kept": "kept", "draft": "set back to draft", "done": "finished", "failed": "couldn't finish", "cancel": "stopped"}.get(did, did)
        name = d.get("title") or d.get("name") or d.get("text") or d.get("prompt") or {"page": lambda: row("pages", "title"), "comparison": lambda: row("comparisons", "name"), "collection": lambda: row("collections", "name"), "list": lambda: row("lists", "name"), "watch": lambda: row("watches", "name"), "duck": lambda: row("ducks", "text"), "task": lambda: short(row("tasks", "prompt"), 90)}.get(kind, lambda: t)()
        return f"{verb} “{name}”" if name else verb

    def undo(self, a: Actor, n: int) -> dict[str, Any]:
        r = self.db.one("SELECT * FROM activity WHERE id=?", (n,))
        u = jload(r["undo"]) if r else None
        if not r or not u or r["undone_at"]:
            raise Invalid("That can't be undone.")
        t, key = u.get("table"), UNDOABLE.get(u.get("table") or "", "id")
        ts = now()
        with self.db.tx():
            if u["do"] == "trash":
                self.db.x(f"UPDATE {t} SET trashed_at=? WHERE {key}=?", (ts, u["id"]))
            elif u["do"] == "untrash":
                self.db.x(f"UPDATE {t} SET trashed_at=NULL WHERE {key}=?", (u["id"],))
            elif u["do"] == "restore":
                self.db.x(f"UPDATE {t} SET {','.join(k + '=?' for k in u['row'])} WHERE {key}=?", (*u["row"].values(), u["id"]))
                if t in ("pages", "comparisons", "collections", "lists", "watches", "ducks"):
                    self.db.x(f"UPDATE {t} SET updated_at=? WHERE {key}=?", (ts, u["id"]))
                if t == "pages" and "body" in u["row"]:
                    v = self.db.val("SELECT MAX(version) FROM page_versions WHERE page=?", (u["id"],), 0) + 1
                    self.db.x("UPDATE pages SET version=?, updated_at=? WHERE id=?", (v, ts, u["id"]))
                    self.db.x("INSERT INTO page_versions(page,version,title,body,facts,by_,at,note) VALUES(?,?,?,?,?,?,?,'Undone')", (u["id"], v, u["row"]["title"], u["row"]["body"], u["row"]["facts"], a.who, ts))
            elif u["do"] == "insert":
                self.db.x(f"INSERT OR IGNORE INTO {t}({','.join(u['row'])}) VALUES({','.join('?' * len(u['row']))})", tuple(u["row"].values()))
            elif u["do"] == "trades":
                self.portfolio.undo(u)
            elif u["do"] == "delete_item":
                self.db.x("DELETE FROM list_items WHERE list=? AND id=?", (u["list"], u["id"]))
            self.db.x("UPDATE activity SET undone_at=? WHERE id=?", (ts, n))
            aid = self.db.log(a, "undo", str(n), {"of": r["action"]})
            told = changes._from_undo(self.db, {"target": str(n)})
            if told:
                changes.record(self.db, a, told[0], told[1], told[2], told[3], activity_id=aid, at=ts)
        return {"undone": r["action"]}
