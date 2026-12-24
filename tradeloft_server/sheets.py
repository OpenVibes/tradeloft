"""Reads holdings and trades out of what brokers export (CSV or Excel) or a person types, whatever the columns are called."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date, datetime, timedelta
from typing import Any
from xml.etree import ElementTree

from .db import Invalid

ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
NUM = re.compile(r"^(?:₹|rs\.?|inr|\$|usd)?\s*([-+]?\d[\d,]*(?:\.\d+)?)$", re.I)
FORMS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d-%b-%y", "%d/%m/%y", "%Y/%m/%d", "%d %B %Y")
MOST = 3_000_000


def number(v: Any) -> float | None:
    m = NUM.match(str(v if v is not None else "").strip().replace("\u2212", "-"))
    return float(m[1].replace(",", "")) if m else None


def day(v: Any) -> str | None:
    s = str(v or "").strip()
    if re.fullmatch(r"\d{5}(\.\d+)?", s):                 # a date as Excel stores it
        return (date(1899, 12, 30) + timedelta(days=int(float(s)))).isoformat()
    s = re.split(r"[T ](?=\d{1,2}:)", s)[0]
    for f in FORMS:
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            continue
    return None


def excel(data: bytes) -> list[list[list[str]]]:
    """Every sheet of an .xlsx file as rows of text."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        if sum(f.file_size for f in z.infolist()) > 40_000_000:
            raise Invalid("That file is too large.")
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        words = []
        if "xl/sharedStrings.xml" in z.namelist():
            words = ["".join(t.text or "" for t in si.iter(ns + "t")) for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).iter(ns + "si")]
        out = []
        for name in sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            rows = []
            for row in ElementTree.fromstring(z.read(name)).iter(ns + "row"):
                cells: list[str] = []
                for c in row.iter(ns + "c"):
                    at = 0
                    for ch in re.match(r"[A-Z]*", c.get("r") or "")[0]:
                        at = at * 26 + ord(ch) - 64
                    if at > 200:
                        break
                    cells += [""] * (at - 1 - len(cells))
                    v = c.find(ns + "v")
                    cells.append("".join(t.text or "" for t in c.iter(ns + "t")) if c.get("t") == "inlineStr" else words[int(v.text)] if c.get("t") == "s" and v is not None else (v.text or "") if v is not None else "")
                rows.append(cells)
            out.append(rows)
        return out
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, IndexError, ValueError) as e:
        raise Invalid("I can't read that file. Save it as .xlsx or .csv and try again.") from e


def columns(cells: list[str]) -> dict[str, Any] | None:
    """Which column is which, when this row looks like a table's heading."""
    h = [re.sub(r"[^a-z0-9/]+", " ", str(c).lower()).strip() for c in cells]
    first = lambda *tests: next((i for t in tests for i, w in enumerate(h) if w and t(w)), None)  # noqa: E731
    c: dict[str, Any] = {
        "isin": first(lambda w: w.startswith("isin")),
        "name": first(lambda w: w in ("symbol", "instrument", "tradingsymbol", "trading symbol", "ticker", "stock symbol", "scrip symbol", "nse symbol"), lambda w: re.search(r"\b(symbol|instrument|scrip|stock|company|security)\b", w) and not re.search(r"exchange|code|type|sector|value", w), lambda w: w == "name"),
        "qty": first(lambda w: w in ("quantity available", "net qty", "net quantity", "total quantity", "total qty"), lambda w: w in ("quantity", "qty", "shares", "units", "no of shares", "holding qty", "traded quantity"), lambda w: re.match(r"(quantity|qty|shares|units)\b", w) and not re.search(r"discrepant|pledged|long|short|t1", w)),
        "price": first(lambda w: re.search(r"\b(avg|average)\b", w) and not re.search(r"value|pct|p l", w), lambda w: re.search(r"\b(buy|purchase|cost|trade|traded)\b.*\b(price|rate)\b", w), lambda w: w in ("price", "rate", "cost", "buy price")),
        "spent": first(lambda w: w in ("invested", "invested value", "invested amount", "buy value", "cost value", "cost basis", "investment")),
        "date": first(lambda w: w in ("trade date", "buy date", "purchase date", "date", "transaction date", "bought on"), lambda w: "date" in w and "expiry" not in w),
        "side": first(lambda w: w in ("trade type", "buy/sell", "side", "transaction type", "action", "type", "buy sell")),
    }
    c["pledged"] = [i for i, w in enumerate(h) if "pledged" in w and re.search("qty|quantity", w)]
    return c if (c["name"] is not None or c["isin"] is not None) and c["qty"] is not None and (c["price"] is not None or c["spent"] is not None) else None


def table(rows: list[list[str]]) -> dict[str, Any] | None:
    for k, head in enumerate(rows[:60]):
        c = columns(head)
        if not c:
            continue
        get = lambda r, key: str(r[c[key]]).strip() if c[key] is not None and c[key] < len(r) else ""  # noqa: E731, B023
        sides = {get(r, "side").lower() for r in rows[k + 1:]} - {""}
        trades, out = c["date"] is not None and bool(sides) and sides <= {"buy", "sell", "b", "s", "bought", "sold", "purchase", "sale"}, []
        for r in rows[k + 1:]:
            isin, name, q = get(r, "isin").upper(), get(r, "name"), number(get(r, "qty"))
            isin = isin if ISIN.match(isin) else ""
            if q is None or not (isin or name) or re.match(r"(grand )?total\b", name, re.I):
                continue
            q += sum(number(r[i]) or 0 for i in c["pledged"] if i < len(r) and i != c["qty"])
            p, spent = number(get(r, "price")), number(get(r, "spent"))
            side = "sell" if trades and get(r, "side").lower()[:1] == "s" else "buy"
            if q == 0:
                continue
            out.append({"text": " ".join(x for x in (name or isin, get(r, "qty"), get(r, "price")) if x), "name": name, "isin": isin, "qty": abs(q), "price": p if p else spent / q if spent else None, "date": day(get(r, "date")) if c["date"] is not None else None, "side": side})
        if out:
            return {"kind": "trades" if trades else "holdings", "rows": gather(out) if trades else out}
    return None


def gather(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One order often fills in many pieces: put those of one day back together at their average price."""
    by: dict[tuple[Any, ...], dict[str, Any]] = {}
    for r in rows:
        x = by.setdefault((r["isin"] or r["name"], r["date"], r["side"]), r | {"qty": 0.0, "_sum": 0.0})
        x["qty"] += r["qty"]
        x["_sum"] += r["qty"] * (r["price"] or 0)
    out = []
    for x in by.values():
        total = x.pop("_sum")
        out.append(x | {"qty": round(x["qty"], 6), "price": round(total / x["qty"], 4) if total else None})
    return out


def line(text: str) -> dict[str, Any] | None:
    """'HAL 10 4200', '10 HAL @ 4,200', 'Infosys, 25, 1512.5, 2025-03-14'."""
    t, d = text.strip().strip("-*•").strip(), None
    if not t or t.startswith("#"):
        return None
    for m in re.finditer(r"\b(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}[- ][A-Za-z]{3,9}[- ]\d{2,4})\b", t):
        if d := day(m[1]):
            t = (t[:m.start()] + " " + t[m.end():]).strip(" ,;\t")
            break
    side = "sell" if re.match(r"(sold|sell)\b", t, re.I) else "buy"
    t = re.sub(r"^(sold|sell|bought|buy)\b", "", t, flags=re.I).strip()
    cells = [c.strip() for c in re.split(r"[\t;]" if re.search(r"[\t;]", t) else r",\s+" if re.search(r",\s", t) else ",", t)]
    if not (len(cells) == 3 and all(number(c) is not None for c in cells[1:])) or re.search(r"(?:^|[\s₹$@])\d{1,3}$", cells[0]):
        t = re.sub(r"(?<=\d),(?=\d{2,3}(?:\D|$))", "", t)                  # 1,23,456
        t = re.sub(r"^([\d.]+)\s+(?:shares?|units?|qty)\b(?:\s+of\b)?", r"\1", t, flags=re.I)
        t = re.sub(r"\b(?:rs\.?|inr|usd|shares?|units?|qty|at|avg|average)\b\.?(?=\W*\d|\s*[@]|$)|[₹$@]", " ", t, flags=re.I)
        cells = re.split(r"[\s,;]+", t.strip(" ,;"))
        at = [i for i, c in enumerate(cells) if number(c) is not None][-2:]
        if len(at) < 2 or len(cells) < 3:
            return {"text": text.strip(), "name": " ".join(c for c in cells if number(c) is None), "isin": "", "qty": None, "price": None, "date": d, "side": side}
        cells = [" ".join(c for i, c in enumerate(cells) if i not in at), cells[at[0]], cells[at[1]]]
    name = cells[0]
    coded = bool(ISIN.match(name.upper()))
    return {"text": text.strip(), "name": "" if coded else name, "isin": name.upper() if coded else "", "qty": number(cells[1]), "price": number(cells[2]), "date": d, "side": side}


def read(text: str = "", file: bytes | None = None) -> dict[str, Any]:
    """{"kind": "holdings" | "trades", "rows": [{text, name, isin, qty, price, date, side}]}"""
    if file:
        if len(file) > MOST:
            raise Invalid("That file is too large. Holdings files are small; is it the right one?")
        if file[:2] == b"PK":
            for sheet in excel(file):
                if got := table(sheet):
                    return got
            raise Invalid("I found no table with a stock, a quantity and an average price in that file.")
        if file[:4] == b"\xd0\xcf\x11\xe0":
            raise Invalid("That is an old Excel file (.xls). Save it as .xlsx or .csv and try again.")
        try:
            text = file.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = file.decode("latin-1")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n\ufeff")
    if not text.strip():
        raise Invalid("Paste your holdings, or choose a file.")
    if len(text) > MOST:
        raise Invalid("That is too much text at once.")
    for sep in (",", "\t", ";", "|"):
        if sep in text and (got := table(list(csv.reader(io.StringIO(text), delimiter=sep)))):
            return got
    rows = [r for r in (line(x) for x in text.split("\n")[:800]) if r]
    if not rows:
        raise Invalid("I found no holdings in that.")
    return {"kind": "trades" if any(r["date"] or r["side"] == "sell" for r in rows) else "holdings", "rows": rows}
