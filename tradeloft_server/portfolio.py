"""What the user owns: the trades they (or their agents) write down, and what those come to today.

This is a record, not a broker: nothing here can place an order. Shares leave first in, first out, as Indian brokers count
them. Splits and bonuses move older quantities and prices to today's scale. All sums are done here, never by an agent.

Coins sit beside the shares. Their price comes in dollars, but people pay in whatever money they have, so every trade in a
coin keeps the currency it was paid in. A coin is told in that currency; only totals are turned into one."""

from __future__ import annotations

import bisect
import re
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np

from . import changes
from .db import Actor, Invalid, NotFound, iso, low, nice, now
from .market import BENCH, IST

EPS = 1e-6
DOLLARS = {"USD", "USDT", "USDC"}                     # a dollar coin somebody paid with counts as a dollar
PARTS = {"all": "Everything", "stocks": "Stocks", "crypto": "Crypto"}


def amount(q: float, coin: bool = False) -> str:
    """12 for 12.0, 7.5 for 7.5; coins are counted to the eighth decimal and further when there is almost nothing."""
    text = f"{q:,.{8 if not q or abs(q) >= 1e-6 else 12}f}" if coin else f"{q:,.4f}"
    return text.rstrip("0").rstrip(".")


def neat(v: float, digits: int = 8) -> float:
    """Eight figures that count, however small the number: a price of 0.0000032 must not become 0."""
    return float(f"{v:.{digits}g}")


def payout(title: str) -> float:
    """Money per share in a dividend line: 'Dividend 5 a share' or 'Ex-date: Interim dividend - rs 3 per share'."""
    if x := re.match(r"Dividend ([\d.]+) a share", title):
        return float(x[1])
    return sum(float(v) for v in re.findall(r"\br[se]\.? ?(\d+(?:\.\d+)?)", title, re.I))


class Portfolio:
    def __init__(self, loft: Any) -> None:
        self.loft, self.db, self.m = loft, loft.db, loft.m
        self._lk = threading.Lock()
        self._book: tuple[float, dict[str, dict[str, Any]]] = (0.0, {})
        self.money = {c: {"code": c, "name": n, "rate": f"DRV:USD{c}" if y else ""} for c, n, y in self.m.coin_doc["money"]}

    # ------------------------------------------------------------ the book: trades into lots

    def rows(self, id_: str | None = None) -> list[dict[str, Any]]:
        """Trades oldest first; on one day what came in counts before what went out."""
        return self.db.q("SELECT * FROM trades WHERE trashed_at IS NULL AND (? IS NULL OR id=?) ORDER BY d, side, n", (id_, id_))

    def replay(self, id_: str, rows: list[dict[str, Any]], strict: bool = False) -> dict[str, Any]:
        """The lots still held and the parts sold, on today's scale."""
        r = self.m.get(id_)
        coin = r["kind"] == "crypto"
        lots: list[dict[str, Any]] = []
        sold: list[dict[str, Any]] = []
        for t in rows:
            cur = t["cur"] or r["currency"]
            k = self.m.growth(id_, t["d"])
            q, p = t["qty"] * k, t["price"] / k
            fee, eps = t["charges"] / q, 1e-9 * q if coin else EPS        # a hundredth of a rupee is a real amount of Bitcoin
            if t["side"] == "buy":
                lots.append({"n": t["n"], "d0": t["d"], "d1": None, "qty": q, "cost": p + fee, "got": None, "opening": bool(t["opening"]), "cur": cur})
                continue
            have = sum(x["qty"] for x in lots)
            if q > have + (eps if coin else EPS * max(1.0, q)):
                if strict:
                    first = next((x["d"] for x in rows if x["side"] == "buy"), None)
                    late = f" Your record of it starts on {nice(first)}; write down the earlier {'purchase' if coin else 'shares'} first." if first and first > t["d"] else ""
                    raise Invalid(f"You held {amount(have / k, coin)} {r['symbol']} on {nice(t['d'])}, so {amount(t['qty'], coin)} can't have been sold.{late}" if have > (0 if coin else EPS) else f"You held no {r['symbol']} on {nice(t['d'])}, so none can have been sold.{late}")
                q = have
            left = q
            while left > eps and lots:
                x = lots[0]
                part = min(left, x["qty"])
                sold.append(x | {"qty": part, "d1": t["d"], "got": p - fee, "gcur": cur, "sale": t["n"]})
                x["qty"] -= part
                left -= part
                if x["qty"] <= eps:
                    lots.pop(0)
            if r["market"] == "IN" and sum(x["qty"] for x in lots) < 1 - EPS:
                lots.clear()                          # an odd fraction left by a bonus is paid out in cash
        return {"lots": lots, "sold": sold}

    def book(self) -> dict[str, dict[str, Any]]:
        with self._lk:
            if time.time() - self._book[0] < 120:
                return self._book[1]
        by: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in self.rows():
            by[t["id"]].append(t)
        out = {i: self.replay(i, ts) for i, ts in by.items()}
        with self._lk:
            self._book = (time.time(), out)
        return out

    def reset(self) -> None:
        with self._lk:
            self._book = (0.0, {})

    def held(self, part: str = "all") -> list[str]:
        return [i for i, b in self._whose(part).items() if b["lots"]]

    # ------------------------------------------------------------ writing it down

    def _stock(self, text: str) -> dict[str, Any]:
        r = self.m.resolve(text)
        if r["kind"] == "crypto":
            raise Invalid(f"{r['name']} is a coin. Use “Add crypto”: there you also say which currency you paid in.")
        if r["kind"] not in ("stock", "etf"):
            raise Invalid(f"{r['name']} can't be held as shares. Add a company, a listed fund or a coin.")
        if r["currency"] not in ("INR", "USD"):
            raise Invalid(f"{r['name']} trades in a currency this portfolio can't add up yet. Indian and US listings work.")
        return r

    def _asset(self, text: str, currency: str = "") -> tuple[dict[str, Any], str]:
        """A stock, or a coin together with the currency it was paid in. Shares are always in their own exchange's money."""
        r, cur = self.m.resolve(text), (currency or "").strip().upper()
        if r["kind"] != "crypto":
            r = self._stock(text)
            if cur and cur != r["currency"]:
                raise Invalid(f"{r['name']} trades in {r['currency']}, so write its price in {r['currency']}. Only coins can be paid in another currency.")
            return r, ""
        if not cur:
            raise Invalid(f"{r['name']} is a coin. Say which currency you paid in as well ({', '.join(self.money)}). On the portfolio page that is “Add crypto”.")
        return r, self._currency(cur)

    def _currency(self, code: str) -> str:
        """A currency there is a rate for today; without one nothing may be added up."""
        c = self.money.get((code or "").strip().upper())
        if not c:
            raise Invalid(f"I can't add up {str(code)[:12]} yet. These work: {', '.join(self.money)}.")
        need = [i for i in {c["rate"], self.money["INR"]["rate"]} if i and not self.m.quote(i)]
        if need and not self.loft.st.offline:
            self.m.refresh_quotes(need)
        if any(not self.m.quote(i) for i in need):
            raise Invalid(f"I can't get today's rate for {c['name']} right now, so nothing was written down. Try again in a few minutes.")
        return c["code"]

    def _each(self, q: float, price: Any, total: Any, what: str) -> float:
        """The price of one, said directly or as one sum for all of them."""
        if total is not None and total != "":
            return self._number(total, "The amount of money") / q
        return self._number(price, what)

    @staticmethod
    def _number(v: Any, what: str, zero: bool = False) -> float:
        try:
            x = float(v)
        except (TypeError, ValueError) as e:
            raise Invalid(f"{what} needs a number.") from e
        if not (0 <= x < 1e15) or (x == 0 and not zero):
            raise Invalid(f"{what} has to be more than zero.")
        return x

    @staticmethod
    def _day(text: str | None) -> str:
        today = datetime.now(IST).date()
        if not text:
            return today.isoformat()
        try:
            d = date.fromisoformat(str(text)[:10])
        except ValueError as e:
            raise Invalid("Write the date as 2026-03-14.") from e
        if d > today:
            raise Invalid("That day hasn't come yet.")
        if d.year < 1990:
            raise Invalid("Use a date after 1990.")
        return d.isoformat()

    def _insert(self, a: Actor, id_: str, side: str, qty: float, price: float, d: str, charges: float = 0.0, note: str = "", opening: bool = False, cur: str = "") -> int:
        return self.db.x("INSERT INTO trades(id,side,d,qty,price,charges,note,opening,cur,by_,via,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                         (id_, side, d, qty, price, charges, note.strip()[:300], int(opening), cur, a.who, a.via, now())).lastrowid

    def check(self, ids: Any) -> None:
        for i in ids:
            self.replay(i, self.rows(i), strict=True)

    def _changed(self, ids: list[str], fresh: bool = False) -> None:
        def _finish() -> None:
            self.reset()
            self.loft.bus.publish({"kind": "portfolio", "ids": ids})
            if fresh and self.loft.st.offline:
                self.warm(ids)
            elif fresh:
                threading.Thread(target=self.warm, args=(ids,), daemon=True).start()
        self.db.after(_finish)

    def warm(self, ids: list[str]) -> None:
        """Prices, history and trend of what was just added, so nobody waits for the next round."""
        try:
            if not self.loft.st.offline:
                need = [*ids, *self.rates()]
                first = min((t["d"] for t in self.rows()), default="9999")
                self.m.refresh_quotes(need)
                self.m.many_bars(need, "10y" if first < (date.today() - timedelta(days=700)).isoformat() else "2y")
            for i in ids:
                self.loft.trend(i)
        except Exception:  # noqa: BLE001, S110  the regular jobs fetch it again within minutes
            pass
        self.reset()
        self.loft.bus.publish({"kind": "portfolio", "ids": ids})

    def record(self, a: Actor, stock: str, side: str, quantity: Any, price: Any = None, day: str = "", charges: Any = 0, note: str = "", currency: str = "", total: Any = None) -> dict[str, Any]:
        """One trade that happened. A coin also needs the currency; `total` is all that was paid or got, instead of a price for one."""
        r, cur = self._asset(stock, currency)
        coin = r["kind"] == "crypto"
        side = {"bought": "buy", "sold": "sell"}.get(str(side).lower(), str(side).lower())
        if side not in ("buy", "sell"):
            raise Invalid("side: buy or sell.")
        q, c, d = self._number(quantity, f"The amount of {r['symbol']}" if coin else "The number of shares"), self._number(charges or 0, "Charges", True), self._day(day)
        p = self._each(q, price, total, "The price")
        with self.db.tx():
            n = self._insert(a, r["id"], side, q, p, d, c, note, cur=cur)
            self.check([r["id"]])
            aid = self.db.log(a, "trade.add", r["id"], {"side": side, "qty": q, "price": p, "d": d, "n": n, "cur": cur}, {"do": "trades", "ids": [r["id"]], "trash": [n], "untrash": []})
            changes.record(self.db, a, "holding.updated", f"holding:{r['id']}", r["name"], "Changed a holding", activity_id=aid)
            self._changed([r["id"]], fresh=True)
        return self.one(r["id"]) or {"id": r["id"], "symbol": r["symbol"], "name": r["name"], "quantity": 0, "trades": self.trades(r["id"])}

    def hold(self, a: Actor, stock: str, quantity: Any, average_price: Any = None, note: str = "", currency: str = "", total: Any = None) -> dict[str, Any] | None:
        """'I own this many at this average' or 'for this much in all': replaces whatever was written down about it. 0 takes it off."""
        if str(quantity) in ("0", "0.0"):
            return self.drop(a, stock)
        r, cur = self._asset(stock, currency)
        i, q = r["id"], self._number(quantity, f"The amount of {r['symbol']}" if r["kind"] == "crypto" else "The number of shares")
        p, old = self._each(q, average_price, total, "The average price"), self.rows(i)
        with self.db.tx():
            gone = self._trash([t["n"] for t in old])
            n = self._insert(a, i, "buy", q, p, self._day(None), 0, note, opening=True, cur=cur)
            aid = self.db.log(a, "holding.set", i, {"qty": q, "price": p, "again": bool(old), "cur": cur}, {"do": "trades", "ids": [i], "trash": [n], "untrash": gone})
            changes.record(self.db, a, "holding.updated", f"holding:{i}", r["name"], "Changed a holding", activity_id=aid)
            self._changed([i], fresh=True)
        return self.one(i)

    def drop(self, a: Actor, stock: str) -> None:
        """Take a stock off the portfolio with all its trades (undo brings them back)."""
        i = self.m.resolve(stock)["id"]
        old = self.rows(i)
        if not old:
            raise NotFound(f"{self.m.get(i)['name']} isn't in the portfolio.")
        with self.db.tx():
            aid = self.db.log(a, "holding.remove", i, {}, {"do": "trades", "ids": [i], "trash": [], "untrash": self._trash([t["n"] for t in old])})
            changes.record(self.db, a, "holding.deleted", f"holding:{i}", self.m.get(i)["name"], "Removed a holding", activity_id=aid)
            self._changed([i])

    def _trash(self, ns: list[int], back: bool = False) -> list[int]:
        for n in ns:
            self.db.x("UPDATE trades SET trashed_at=? WHERE n=?", (None if back else now(), n))
        return ns

    def undo(self, u: dict[str, Any]) -> None:
        """Runs inside the undo's transaction: a refusal leaves everything as it was."""
        self._trash(u["trash"])
        self._trash(u["untrash"], back=True)
        self.check(u["ids"])
        self._changed(u["ids"])

    def _trade(self, n: int) -> dict[str, Any]:
        t = self.db.one("SELECT * FROM trades WHERE n=? AND trashed_at IS NULL", (n,))
        if not t:
            raise NotFound("No such trade.")
        return t

    def edit(self, a: Actor, n: int, **c: Any) -> dict[str, Any]:
        """Correct a trade. It is written anew and the old one kept in the trash, so undo is exact."""
        t = self._trade(n)
        r = self.m.get(t["id"])
        new = {"cur": t["cur"], "side": t["side"], "qty": t["qty"], "price": t["price"], "d": t["d"], "charges": t["charges"], "note": t["note"], "opening": bool(t["opening"])}
        if c.get("side") is not None:
            if c["side"] not in ("buy", "sell"):
                raise Invalid("side: buy or sell.")
            new["side"] = c["side"]
        if c.get("quantity") is not None:
            new["qty"] = self._number(c["quantity"], f"The amount of {r['symbol']}" if r["kind"] == "crypto" else "The number of shares")
        if c.get("price") is not None or c.get("total") is not None:
            new["price"] = self._each(new["qty"], c.get("price"), c.get("total"), "The price")
        if c.get("currency"):
            new["cur"] = self._asset(t["id"], c["currency"])[1]
        if c.get("charges") is not None:
            new["charges"] = self._number(c["charges"], "Charges", True)
        if c.get("date"):
            new["d"], new["opening"] = self._day(c["date"]), False       # now the day is known
        if c.get("note") is not None:
            new["note"] = c["note"]
        with self.db.tx():
            self._trash([n])
            k = self._insert(a, t["id"], new["side"], new["qty"], new["price"], new["d"], new["charges"], new["note"], new["opening"] and new["side"] == "buy", new["cur"])
            self.check([t["id"]])
            aid = self.db.log(a, "trade.edit", t["id"], {"n": k, "was": n}, {"do": "trades", "ids": [t["id"]], "trash": [k], "untrash": [n]})
            changes.record(self.db, a, "holding.updated", f"holding:{t['id']}", r["name"], "Changed a holding", activity_id=aid)
            self._changed([t["id"]])
        return next(x for x in self.trades(t["id"]) if x["n"] == k)

    def remove(self, a: Actor, n: int) -> None:
        t = self._trade(n)
        with self.db.tx():
            self._trash([n])
            self.check([t["id"]])
            aid = self.db.log(a, "trade.remove", t["id"], {"side": t["side"], "qty": t["qty"], "price": t["price"]}, {"do": "trades", "ids": [t["id"]], "trash": [], "untrash": [n]})
            changes.record(self.db, a, "holding.updated", f"holding:{t['id']}", self.m.get(t["id"])["name"], "Changed a holding", activity_id=aid)
            self._changed([t["id"]])

    # ------------------------------------------------------------ coins, for the form that adds them

    def coins(self, text: str = "") -> dict[str, Any]:
        """Coins to choose from and the currencies they can be paid with."""
        return {"coins": self.m.coins(text), "currencies": [{k: c[k] for k in ("code", "name")} for c in self.money.values()]}

    def coin(self, text: str, currency: str = "INR") -> dict[str, Any]:
        """What one coin costs now, in dollars and in the chosen currency."""
        r = self.m.resolve(text)
        if r["kind"] != "crypto":
            raise Invalid(f"{r['name']} isn't a coin.")
        cur, q = self._currency(currency), self.m.quote(r["id"])
        if (not q or q["age_s"] > 90) and not self.loft.st.offline:
            self.m.refresh_quotes([r["id"]])
            q = self.m.quote(r["id"])
        price = q["price"] if q else None
        return self.m.out(r) | {"price": price, "in": cur, "here": neat(price * self._rate(r["currency"], cur)) if price else None, "at": q["at"] if q else None}

    # ------------------------------------------------------------ a file or a pasted table

    def bring_in(self, a: Actor, text: str = "", file: bytes | None = None, save: bool = False, replace: bool = False) -> dict[str, Any]:
        """Holdings or trades from a broker's export or plain lines. Without `save` it only says what it understood."""
        from . import sheets  # noqa: PLC0415
        got = sheets.read(text, file)
        rows, seen = [], set()
        have = {i: self.one(i, lean=True) for i in self.held()}
        for x in got["rows"][:600]:
            row = {"text": x["text"][:120], "id": None, "symbol": "", "name": "", "quantity": x["qty"], "price": x["price"], "date": x["date"], "side": x["side"], "state": "problem", "note": ""}
            rows.append(row)
            try:
                r = self._found(x)
                row |= {"id": r["id"], "symbol": r["symbol"], "name": r["name"], "currency": r["currency"]}
                row["quantity"], row["price"] = self._number(x["qty"], "The number of shares"), self._number(x["price"], "The price")
                if x["date"]:
                    row["date"] = self._day(x["date"])
            except (Invalid, NotFound) as e:
                row["note"] = e.detail
                continue
            if x["date"] or x["side"] == "sell":                 # a trade; without a date a line only says what is owned
                row["date"] = row["date"] or self._day(None)
                same = self.db.val("SELECT 1 FROM trades WHERE id=? AND side=? AND d=? AND ABS(qty-?)<1e-6 AND ABS(price-?)<0.005 AND trashed_at IS NULL", (r["id"], row["side"], row["date"], row["quantity"], row["price"]))
                row |= {"state": "same" if same else "new", "note": "Already written down" if same else ""}
                continue
            if r["id"] in seen:
                row["note"] = "The same stock is on an earlier line"
                continue
            seen.add(r["id"])
            h = have.get(r["id"])
            if h and abs(h["quantity"] - row["quantity"]) < 1e-6 and abs(h["average"] / row["price"] - 1) < 0.005:
                row |= {"state": "same", "note": "Already here"}
            elif h:
                row |= {"state": "differs", "note": f"Here it is {amount(h['quantity'])} at {h['average']:,.2f}"}
            else:
                row["state"] = "new"
        out = {"kind": got["kind"], "rows": rows, "new": sum(x["state"] == "new" for x in rows), "differs": sum(x["state"] == "differs" for x in rows), "same": sum(x["state"] == "same" for x in rows), "problems": sum(x["state"] == "problem" for x in rows), "saved": 0}
        if save:
            take = [x for x in rows if x["state"] == "new" or (x["state"] == "differs" and replace)]
            if not take:
                raise Invalid("There is nothing new to add in that.")
            ids, new, gone = list(dict.fromkeys(x["id"] for x in take)), [], []
            with self.db.tx():
                for x in sorted(take, key=lambda x: (x["date"] or "", x["side"])):
                    if x["state"] == "differs":
                        gone += self._trash([t["n"] for t in self.rows(x["id"])])
                    known = bool(x["date"])
                    new.append(self._insert(a, x["id"], x["side"], x["quantity"], x["price"], x["date"] or self._day(None), 0, "", opening=not known))
                self.check(ids)
                aid = self.db.log(a, "holding.import", "", {"count": len(take), "kind": got["kind"]}, {"do": "trades", "ids": ids, "trash": new, "untrash": gone})
                changes.record(self.db, a, "holding.updated", "", "Portfolio", "Changed holdings", activity_id=aid)
                self._changed(ids, fresh=True)
            out["saved"] = len(take)
        return out

    def _found(self, x: dict[str, Any]) -> dict[str, Any]:
        if x["isin"]:
            r = self.db.one("SELECT * FROM instruments WHERE isin=? ORDER BY id LIKE 'NSE:%' DESC LIMIT 1", (x["isin"],))
            if r:
                return r
        name = re.sub(r"-(EQ|BE|BZ|SM|ST)$", "", x["name"].strip())
        if not name:
            raise Invalid("No name or symbol on this line.")
        return self._stock(name)

    # ------------------------------------------------------------ reading it back

    def trades(self, stock: str = "", span: changes.Span | None = None) -> list[dict[str, Any]]:
        """Newest first, as they were written down."""
        i = (stock if ":" in stock else self.m.resolve(stock)["id"]) if stock else None
        more, targs = span.sql("created_at", "created_at") if span else ("", [])
        rows = self.db.q(f"SELECT * FROM trades WHERE trashed_at IS NULL AND (? IS NULL OR id=?){more} ORDER BY d, side, n", (i, i, *targs))
        names = self.m.names(t["id"] for t in rows)
        return [{"n": t["n"], "id": t["id"], "symbol": names[t["id"]]["symbol"], "name": names[t["id"]]["name"], "kind": names[t["id"]]["kind"], "currency": t["cur"] or names[t["id"]]["currency"], "side": t["side"], "date": None if t["opening"] else t["d"], "written_on": iso(t["created_at"]),
                 "quantity": t["qty"], "price": neat(t["price"], 12), "total": neat(t["qty"] * t["price"], 12), "charges": t["charges"], "note": t["note"], "by": t["by_"], "split": round(self.m.growth(t["id"], t["d"]), 4)} for t in reversed(rows)]

    def _close(self, id_: str, d: str) -> float | None:
        """The close on that day or the last one before it, from what is stored."""
        days, bars = self._line(id_)
        k = bisect.bisect_right(days, d) - 1
        return bars[k]["c"] if k >= 0 else None

    def _line(self, id_: str) -> tuple[list[str], list[dict[str, Any]]]:
        bars = self.m.bars(id_, "10y", refresh=False)
        return [b["d"] for b in bars], bars

    def _rate(self, cur: str, base: str, d: str | None = None) -> float:
        """What one unit of `cur` was worth in `base` that day; today without a day. Every rate goes through the dollar."""
        if cur == base or {cur, base} <= DOLLARS:
            return 1.0
        return self._a_dollar(base, d) / self._a_dollar(cur, d)

    def _a_dollar(self, cur: str, d: str | None = None) -> float:
        """What a dollar cost in `cur`."""
        if cur in DOLLARS:
            return 1.0
        i = self.money[cur]["rate"]
        q = self.m.quote(i)
        return (self._close(i, d) if d else None) or (q["price"] if q else None) or self._close(i, "9999") or 1.0

    def rates(self) -> list[str]:
        """The exchange rates that what is written down needs, kept fresh with the prices."""
        used = {c for b in self.book().values() for x in b["lots"] + b["sold"] for c in (x["cur"], x.get("gcur") or "INR")} - DOLLARS
        return [self.money[c]["rate"] for c in sorted(used | {"INR"})]

    def _paid(self, id_: str, pieces: list[dict[str, Any]], base: str, cur: str) -> tuple[float, float]:
        """Dividends the pieces earned: held before the ex-date, and not sold before it. In the stock's money and in `base`."""
        if not pieces:
            return 0.0, 0.0
        today = datetime.now(IST).date().isoformat()
        got: list[tuple[str, float]] = []
        ev = [e for e in self.m.events(id_, min(p["d0"] for p in pieces), today, 400) if e["kind"] == "dividend" and payout(e["title"])]
        for e in sorted(ev, key=lambda e: e["source"] != "yahoo"):       # both report it, a day apart at times; Yahoo's is on today's scale
            if not any(abs((date.fromisoformat(e["d"]) - date.fromisoformat(d)).days) <= 4 for d, _ in got):
                got.append((e["d"], payout(e["title"])))
        own = here = 0.0
        for d, per in got:
            q = sum(p["qty"] for p in pieces if p["d0"] < d and (p["d1"] is None or d <= p["d1"]))
            own += q * per
            here += q * per * self._rate(cur, base, d)
        return own, here

    def _told_in(self, id_: str, pieces: list[dict[str, Any]], base: str) -> str:
        """The money a holding is told in: a stock's own; for a coin what was paid with, or the total's when that was several."""
        r = self.m.get(id_)
        if r["kind"] != "crypto":
            return r["currency"]
        used = {"USD" if c in DOLLARS else c for x in pieces for c in (x["cur"], x.get("gcur")) if c}
        return used.pop() if len(used) == 1 else base

    def _sum(self, id_: str, tile: dict[str, Any], b: dict[str, Any], base: str) -> dict[str, Any]:
        """One holding in its own money, with the same in `base` under `_…` for adding up."""
        lots, q, cur, coin = b["lots"], tile["quote"], tile["currency"], tile["kind"] == "crypto"
        own = self._told_in(id_, lots, base)                  # a coin's price is in dollars and what was paid for it may not be
        into, now = self._rate(cur, own), self._rate(cur, base)
        cost = [x["cost"] * self._rate(x["cur"], own, x["d0"]) for x in lots]
        n = sum(x["qty"] for x in lots)
        spent = sum(x["qty"] * c for x, c in zip(lots, cost))
        price = q["price"] if q else self._close(id_, "9999")
        value = n * price * into if price else None
        day = None
        if q and q.get("prev"):
            on = self.m.quote_day(tile, q)
            new = lambda x: not x["opening"] and (x["d0"] >= on if coin else x["d0"] == on)  # noqa: E731
            day = sum(x["qty"] * (q["price"] * into - (c if new(x) else q["prev"] * into)) for x, c in zip(lots, cost))
        paid, paid_here = (0.0, 0.0) if coin else self._paid(id_, lots, base, cur)
        out = {"currency": own, "quoted": cur, "fx": into, "fx_total": now, "quantity": neat(n, 12) if coin else round(n, 4), "average": neat(spent / n) if coin else round(spent / n, 4), "invested": round(spent, 2),
               "value": round(value, 2) if value is not None else None, "day": round(day, 2) if day is not None else None,
               "gain": round(value - spent, 2) if value is not None else None, "gain_pct": round((value / spent - 1) * 100, 2) if value is not None else None, "dividends": round(paid, 2),
               "since": min(x["d0"] for x in lots) if not any(x["opening"] for x in lots) else None, "beside": None}
        if coin:
            put = defaultdict(float)
            for x in lots:
                put[x["cur"]] += x["qty"] * x["cost"]
            out["paid"] = [{"currency": c, "amount": neat(v)} for c, v in put.items()]      # exactly as it was written down
        ix = BENCH["IN" if own == "INR" else "US"] if coin else BENCH[tile["market"]]
        t, iq = min(x["d0"] for x in lots), self.m.quote(ix)
        level = [self._close(ix, x["d0"]) for x in lots]
        if value is not None and iq and own in ("INR", "USD") and all(level) and t < self.m.quote_day(self.m.get(ix), iq):
            start = [x["qty"] * (c if not x["opening"] else (self._close(id_, x["d0"]) or 0) * self._rate(cur, own, x["d0"]) or c) for x, c in zip(lots, cost)]
            s = sum(start)
            out["beside"] = {"since": t, "yours_pct": round((value / s - 1) * 100, 1), "market_pct": round((sum(p * iq["price"] / v for p, v in zip(start, level)) / s - 1) * 100, 1), "market": self.m.get(ix)["name"]}
        spent_here = sum(x["qty"] * x["cost"] * self._rate(x["cur"], base, x["d0"]) for x in lots)
        return out | {"_value": n * price * now if price else None, "_day": day / into * now if day is not None else None, "_invested": spent_here, "_dividends": paid_here}

    def base(self) -> str:
        """Dollars when everything is in dollars, else rupees."""
        used = {c for b in self.book().values() for x in b["lots"] + b["sold"] for c in (x["cur"], x.get("gcur")) if c}
        return "USD" if used and used <= DOLLARS else "INR"

    def one(self, id_: str, lean: bool = False) -> dict[str, Any] | None:
        """One holding for its stock page, or None when it isn't held."""
        b = self.book().get(id_)
        if not b or not b["lots"]:
            return None
        r = self.m.out(self.m.get(id_))
        s = self._sum(id_, r | {"quote": self.m.quote(id_)}, b, self.base() if r["kind"] == "crypto" else r["currency"])
        out = {k: r[k] for k in ("id", "symbol", "name", "kind")} | {k: v for k, v in s.items() if k[0] != "_"}
        return out if lean else out | {"trades": self.trades(id_)}

    @staticmethod
    def _part(coin: bool, part: str) -> bool:
        return part == "all" or coin == (part == "crypto")

    def _whose(self, part: str) -> dict[str, dict[str, Any]]:
        """The book, or only its stocks or its coins."""
        if part not in PARTS:
            raise Invalid("part: all, stocks or crypto.")
        book = self.book()
        names = self.m.names(book)
        return {i: b for i, b in book.items() if self._part(names[i]["kind"] == "crypto", part)}

    def _total(self, hs: list[dict[str, Any]], base: str) -> dict[str, Any]:
        """Sums over holdings, in one currency."""
        known = [h for h in hs if h["_value"] is not None]
        whole, spent, day = sum(h["_value"] for h in known), sum(h["_invested"] for h in known), [h["_day"] for h in hs if h["_day"] is not None]
        before = whole - sum(day)
        return {"currency": base, "count": len(hs), "value": round(whole, 2), "invested": round(spent, 2), "gain": round(whole - spent, 2), "gain_pct": round((whole / spent - 1) * 100, 2) if spent else None,
                "day": round(sum(day), 2) if day else None, "day_pct": round(sum(day) / before * 100, 2) if day and before else None}

    def look(self, part: str = "all") -> dict[str, Any]:
        """The whole portfolio, largest holding first; or only its stocks, or only its coins."""
        book, base = self._whose(part), self.base()
        ids = [i for i, b in book.items() if b["lots"]]
        t0 = datetime.now(IST).date()
        soon = {e["id"]: e for e in reversed(self.m.events(None, t0.isoformat(), (t0 + timedelta(days=30)).isoformat(), 900, among=set(ids)))} if ids else {}
        hs = []
        for x in self.loft.tiles(ids):
            i = x["id"]
            hs.append(x | self._sum(i, x, book[i], base) | {"next": soon.get(i), "notice": self.m.notice(self.m.get(i)), "news": self.loft.news.mood(i, 7)})
        whole = sum(h["_value"] or 0 for h in hs)
        for h in hs:
            h["weight"] = round(h["_value"] / whole * 100, 1) if h["_value"] and whole else None
        hs.sort(key=lambda h: -(h["_value"] or 0))
        gone, booked = self._sold(book, base)
        paid_gone = sum(self._paid(i, b["sold"], base, self.m.get(i)["currency"])[1] for i, b in book.items() if b["sold"] and self.m.get(i)["kind"] != "crypto")
        total = self._total(hs, base) | {"booked": round(booked, 2), "dividends": round(sum(h["_dividends"] for h in hs) + paid_gone, 2)}
        known, coins = [h for h in hs if h["_value"] is not None], [h for h in hs if h["kind"] == "crypto"]
        cur = defaultdict(float)
        sec = defaultdict(float)
        for h in known:
            coin = h["kind"] == "crypto"
            cur["crypto" if coin else h["currency"]] += h["_value"]
            sec["Crypto" if coin else "Funds" if h["kind"] == "etf" else h["sector"] or "Other"] += h["_value"]
        both = bool(coins) and len(coins) < len(hs)
        when = self.loft.when(self.m.quote("IDX:NIFTY50"))
        if coins:                                     # their day began at midnight in London, half past five here
            when = "today" if not both or when == "today" else f"stocks {when}, crypto today"
        facts = self._facts(hs, sec, whole)
        parts = {k: self._total([h for h in hs if self._part(h["kind"] == "crypto", k)], base) for k in ("stocks", "crypto")} if both else {}
        for h in hs:
            for k in [k for k in h if k[0] == "_"]:
                del h[k]
        turned = any(h["quoted"] != base for h in hs)
        kinds = [r["kind"] == "crypto" for r in self.m.names(self.book()).values()]
        return {"part": part, "has": {"stocks": kinds.count(False), "crypto": kinds.count(True)}, "total": total, "parts": parts, "holdings": hs, "sectors": [{"name": k, "value": round(v, 2), "weight": round(v / whole * 100, 1)} for k, v in sorted(sec.items(), key=lambda x: -x[1])] if whole else [],
                "currencies": [{"currency": k, "value": round(v, 2), "weight": round(v / whole * 100, 1)} for k, v in sorted(cur.items(), key=lambda x: -x[1])] if len(cur) > 1 else [],
                "rate": round(self._rate("USD", "INR"), 4) if turned and base == "INR" else None, "facts": facts, "sold": gone, "when": when, "session": self.loft.session()}

    def _sold(self, book: dict[str, Any], base: str) -> tuple[list[dict[str, Any]], float]:
        """What was sold and what that made, newest first."""
        out, total, names = [], 0.0, self.m.names(book)
        for i, b in book.items():
            if not b["sold"]:
                continue
            coin, own = names[i]["kind"] == "crypto", self._told_in(i, b["sold"], base)
            both = lambda into: (sum(x["qty"] * x["cost"] * self._rate(x["cur"], into, x["d0"]) for x in b["sold"]), sum(x["qty"] * x["got"] * self._rate(x["gcur"], into, x["d1"]) for x in b["sold"]))  # noqa: E731, B023
            (cost, got), (cost_here, got_here) = both(own), both(base)
            total += got_here - cost_here
            n = sum(x["qty"] for x in b["sold"])
            out.append({"id": i, "symbol": names[i]["symbol"], "name": names[i]["name"], "kind": names[i]["kind"], "currency": own, "quantity": neat(n, 12) if coin else round(n, 4), "gain": round(got - cost, 2), "gain_pct": round((got / cost - 1) * 100, 1), "last": max(x["d1"] for x in b["sold"]), "all": not b["lots"]})
        return sorted(out, key=lambda x: x["last"], reverse=True), total

    def _facts(self, hs: list[dict[str, Any]], sec: dict[str, float], whole: float) -> list[dict[str, Any]]:
        """What stands out, in plain sentences. Observations only: what to do about them is the user's own business."""
        out: list[dict[str, Any]] = []
        say = lambda kind, text, ids: out.append({"kind": kind, "text": text, "ids": ids})  # noqa: E731
        lst = lambda xs: ", ".join(xs[:4]) + (f" and {len(xs) - 4} more" if len(xs) > 4 else "")  # noqa: E731
        for h in hs:
            if h["notice"] and h["notice"]["level"] == "watch":
                say("notice", f"{h['name']}: {low(h['notice']['text'])}", [h["id"]])
        if len(hs) > 2 and whole:
            big = hs[0]
            if (big["weight"] or 0) >= 25:
                say("size", f"{big['symbol']} alone is {big['weight']:.0f}% of the money. If it falls by a tenth, the whole falls by {big['weight'] / 10:.1f}%.", [big["id"]])
            name, v = max(sec.items(), key=lambda x: x[1])
            if name == "Crypto" and 0.4 <= v / whole < 0.999:
                say("sector", f"{v / whole * 100:.0f}% of it is in crypto. Coins tend to rise and fall together, and further than shares do.", [h["id"] for h in hs if h["kind"] == "crypto"])
            elif v / whole >= 0.4 and name not in ("Other", "Crypto"):
                say("sector", f"{v / whole * 100:.0f}% of it is in {low(name)}. Those shares tend to move together.", [h["id"] for h in hs if h["sector"] == name])
        for state, words in (("down", "in a downtrend"), ("weakening", "in an uptrend that is weakening")):
            x = [h for h in hs if (h["trend"] or {}).get("state") == state]
            if x:
                w = sum(h["weight"] or 0 for h in x)
                say("trend", f"{lst([h['symbol'] for h in x])} {'is' if len(x) == 1 else 'are'} {words}: {w:.0f}% of the money.", [h["id"] for h in x])
        near = (datetime.now(IST).date() + timedelta(days=10)).isoformat()
        x = [h for h in hs if h["next"] and h["next"]["kind"] == "results" and h["next"]["d"] <= near]
        if x:
            say("results", f"{lst([h['symbol'] for h in x])} {'reports' if len(x) == 1 else 'report'} within ten days. Prices often jump then, either way.", [h["id"] for h in x])
        mine = {h["id"] for h in hs}
        for d in self.loft.slipping():
            if d["id"] in mine:
                say("reason", f"{d['symbol']}: your reason “{d['text']}” {'is slipping' if d['status'] == 'slipping' else 'is no longer true'}.", [d["id"]])
        blank = [h["symbol"] for h in hs if h["value"] is None]
        if blank:
            say("price", f"No price yet for {lst(blank)}, so the totals leave {'it' if len(blank) == 1 else 'them'} out.", [h["id"] for h in hs if h["value"] is None])
        return out

    def brief(self) -> dict[str, Any] | None:
        """Two lines for Today and the daily note."""
        if not self.held():
            return None
        d = self.look()
        top = sorted((h for h in d["holdings"] if h["day"]), key=lambda h: -abs(h["day"] / h["fx"] * h["fx_total"]))[:3]
        return {**d["total"], "when": d["when"], "movers": [{k: h[k] for k in ("id", "symbol", "name", "day", "currency", "quote")} for h in top]}

    def history(self, part: str = "all") -> dict[str, Any]:
        """Day by day: what the holdings of that day were worth, what they had cost, and the same money in the index."""
        book, base = self._whose(part), self.base()
        pieces = [(i, x) for i, b in book.items() for x in b["lots"] + b["sold"]]
        if not pieces:
            return {"currency": base, "points": [], "market": ""}
        first = min(x["d0"] for _, x in pieces)
        names = self.m.names(book)
        coins = [i for i in book if names[i]["kind"] == "crypto"]
        ix = BENCH["US" if base == "USD" else "IN"]
        if not self.loft.st.offline:
            deep = "10y" if first < (date.today() - timedelta(days=700)).isoformat() else "2y"
            self.m.many_bars([*book, ix, *self.rates()], deep)
        cal = self._line(ix)[0]
        if len(coins) == len(book):                   # nothing but coins: they have weekends too
            cal = sorted({d for i in coins for d in self._line(i)[0]})
        days = cal[max(0, bisect.bisect_right(cal, first) - 1):]
        ends = [self.m.quote_day(self.m.get(i), q) for i in (ix, *coins) if (q := self.m.quote(i))]
        if days and ends and max(ends) > days[-1]:
            days = [*days, max(ends)]                 # today, at the prices of now
        if len(days) < 2:
            return {"currency": base, "points": [], "market": self.m.get(ix)["name"]}
        on = lambda i: np.array([v if v is not None else np.nan for v in self._along(i, days)])  # noqa: E731
        dollar = lambda c: np.ones(len(days)) if c in DOLLARS else on(self.money[c]["rate"])  # noqa: E731
        fx = {c: dollar(base) / dollar(c) if c != base else np.ones(len(days)) for c in {r["currency"] for r in names.values()}}
        close, level = {i: on(i) for i in book}, on(ix)
        value, cost, same = np.zeros(len(days)), np.zeros(len(days)), np.zeros(len(days))
        for i, x in pieces:
            a, z = bisect.bisect_left(days, x["d0"]), bisect.bisect_left(days, x["d1"]) if x["d1"] else len(days)
            if a >= z:
                continue
            cur = names[i]["currency"]
            rate, px = fx[cur], close[i]
            paid = x["cost"] * self._rate(x["cur"], base, x["d0"])
            line = np.where(np.isnan(px), x["cost"] * self._rate(x["cur"], cur, x["d0"]), px) * np.where(np.isnan(rate), self._rate(cur, base, x["d0"]), rate)
            value[a:z] += x["qty"] * line[a:z]
            cost[a:z] += x["qty"] * paid
            same[a:z] += x["qty"] * (line[a] if x["opening"] else paid) * level[a:z] / level[a]
        step = 1 if len(days) <= 520 else 5
        keep = [j for j in range(len(days)) if value[j] > 0 and (j % step == 0 or j == len(days) - 1)]
        return {"currency": base, "market": self.m.get(ix)["name"], "points": [[days[j], round(float(value[j]), 2), round(float(cost[j]), 2), round(float(same[j]), 2)] for j in keep]}

    def _along(self, id_: str, days: list[str]) -> list[float | None]:
        """Closes on the given days, each the last one known."""
        own, bars = self._line(id_)
        out, k = [], 0
        for d in days:
            while k < len(own) and own[k] <= d:
                k += 1
            out.append(bars[k - 1]["c"] if k else None)
        q = self.m.quote(id_)
        if q and out and (not own or self.m.quote_day(self.m.get(id_), q) >= own[-1]):
            out[-1] = q["price"]                      # the last point is now
        return out
