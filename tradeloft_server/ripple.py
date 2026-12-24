"""What a move in oil, metals, New York or Shanghai usually does to Indian sectors.

`data/ripple.json` holds the links that survived a test of every driver against every sector: weekly returns from December
2021 to December 2026, with the market's own move taken out, corrected for testing 1,161 pairs at once. Beliefs that did not
survive are listed too, because they are repeated so often."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from .market import DATA, Market

DOC = json.loads((DATA / "ripple.json").read_text())
LINKS: list[dict[str, Any]] = DOC["links"]
BASKETS: dict[str, dict[str, Any]] = DOC["baskets"]


def links(m: Market) -> list[dict[str, Any]]:
    return getattr(m, "links", None) or LINKS                      # the demo brings its own companies


def baskets(m: Market) -> dict[str, dict[str, Any]]:
    return getattr(m, "baskets", None) or BASKETS


def drivers(m: Market) -> list[dict[str, Any]]:
    """Each driver's last move, and what it usually does to whom."""
    ids = list(dict.fromkeys(x["driver"] for x in links(m)))
    names, quotes = m.names(ids), m.quotes(ids)
    out = []
    for i in ids:
        r, q = names.get(i), quotes.get(i)
        if not r:
            continue
        week = move(m, i)
        mine = [x | {"usual_pct": round(x["beta"] * week, 2) if week is not None else None} for x in links(m) if x["driver"] == i]
        out.append({"id": i, "name": r["name"], "kind": r["kind"], "unit": r["sector"], "quote": q, "week_pct": week, "links": mine,
                    "size": max((abs(x["usual_pct"] or 0) for x in mine if x["direct"]), default=0)})
    return sorted(out, key=lambda x: -x["size"])


def move(m: Market, id_: str, days: int = 5) -> float | None:
    """The driver's move over a trading week (or `days` trading days), up to the newest price. Counted by the calendar, because sources skip days."""
    q = m.quote(id_)
    if not q:
        return None
    since = (date.fromisoformat(q["at"][:10]) - timedelta(days=round(days * 7 / 5))).isoformat()
    base = m.db.val("SELECT c FROM bars WHERE id=? AND d<=? AND d>=? ORDER BY d DESC LIMIT 1", (id_, since, (date.fromisoformat(since) - timedelta(days=6)).isoformat()))
    return round((q["price"] / base - 1) * 100, 2) if base else None


def for_stock(m: Market, id_: str) -> list[dict[str, Any]]:
    """The links that touch one stock, through its basket or its sector."""
    r = m.get(id_)
    if r["market"] != "IN":
        return []
    ix = "IDX:" + m.seed_doc["sector_index"].get(r["sector"], "-")
    mine = [x for x in links(m) if id_ in x["members"]] or [x for x in links(m) if x["target"] == ix and x["direct"]]
    names = m.names(x["driver"] for x in mine)
    out = []
    for x in mine:
        w = move(m, x["driver"])
        out.append({"driver": x["driver"], "name": names[x["driver"]]["name"] if x["driver"] in names else x["driver"], "through": x["name"], "beta": x["beta"], "t": x["t"],
                    "lag": x["lag"], "why": x["why"], "direct": x["direct"], "week_pct": w, "usual_pct": round(x["beta"] * w, 2) if w is not None else None})
    return sorted(out, key=lambda x: -abs(x["usual_pct"] or 0))


def about() -> dict[str, Any]:
    return {"tested": DOC["tested"], "held": DOC["held"], "weeks": DOC["weeks"], "span": DOC["span"], "myths": DOC["myths"]}
