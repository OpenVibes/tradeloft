"""A throwaway Tradeloft with an invented market: companies that don't exist, prices from a random walk, made-up news and
research. Nothing here comes from a real exchange. Every public picture of Tradeloft is taken from it."""

from __future__ import annotations

import asyncio
import json
import random
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .config import Settings
from .db import Actor, jdump
from .market import utc
from .swing import clock

EMAIL, PASSWORD = "demo@example.com", "demo-password-1"
MAYA, CLAUDE, CODEX = Actor("Maya", "web"), Actor("Claude", "mcp"), Actor("Codex", "mcp")

# symbol, name, sector, price, beta, yearly drift, mood now, P/E, net margin, sales growth, return on equity, debt/equity
INDIA: list[tuple[Any, ...]] = [
    ("TEJORA", "Tejora Defence Systems", "Capital Goods", 4812, 1.1, .30, "up", 41, .21, .19, .29, .02),
    ("KAVSHIP", "Kaveri Shipworks", "Capital Goods", 1986, 1.2, .26, "up", 38, .15, .13, .24, .05),
    ("VINDHOR", "Vindhor Cables", "Capital Goods", 7410, 1.0, .24, "up", 46, .08, .20, .22, .10),
    ("ONTARA", "Ontara Switchgear", "Capital Goods", 642, 1.1, .12, "weak", 52, .11, .14, .18, .12),
    ("MARUTAL", "Marutal Turbines", "Capital Goods", 318, 1.3, .15, "down", 34, .09, .11, .14, .45),
    ("QUILLON", "Quillon Software", "Information Technology", 3890, .8, .10, "back", 24, .19, .09, .33, .06),
    ("NAYAKI", "Nayaki Systems", "Information Technology", 1524, .9, .08, "back", 22, .16, .08, .27, .04),
    ("PRAVIK", "Pravik Infotech", "Information Technology", 5230, 1.1, .16, "up", 39, .13, .18, .25, .08),
    ("KESARBK", "Kesar Valley Bank", "Financial Services", 1712, .9, .13, "up", 18, .24, .16, .17, 0),
    ("TARINIBK", "Tarini Bank", "Financial Services", 268, 1.2, .09, "weak", 9, .20, .12, .14, 0),
    ("UDAYFIN", "Udayan Finance", "Financial Services", 942, 1.3, .20, "up", 29, .26, .24, .20, 0),
    ("SUVARNA", "Suvarna Point Finance", "Financial Services", 2875, 1.0, .22, "up", 17, .31, .21, .22, 0),
    ("INDRAJAL", "Indrajal Life Assurance", "Financial Services", 715, .8, .07, "down", 61, .04, .10, .11, 0),
    ("ARANYOIL", "Aranya Oil and Gas", "Oil Gas & Consumable Fuels", 246, .9, .05, "up", 8, .14, .06, .15, .40),
    ("RANNREF", "Rannside Refineries", "Oil Gas & Consumable Fuels", 388, 1.0, .04, "down", 11, .03, .05, .12, .80),
    ("USHASPOW", "Ushas Solar Power", "Power", 184, 1.4, .18, "weak", 58, .17, .28, .13, 1.90),
    ("NILVAN", "Nilvan Hydro", "Power", 97, .7, .08, "flat", 16, .28, .05, .12, .95),
    ("TAMRA", "Tamra Copper", "Metals & Mining", 412, 1.4, .17, "up", 44, .18, .13, .19, .20),
    ("LOHGARH", "Lohgarh Steel", "Metals & Mining", 156, 1.4, .06, "down", 19, .05, .06, .10, .90),
    ("SHVETAL", "Shvetal Aluminium", "Metals & Mining", 693, 1.3, .14, "up", 12, .12, .09, .16, .50),
    ("VAYUNA", "Vayuna Motors", "Automobile and Auto Components", 2140, 1.1, .15, "up", 25, .09, .13, .22, .10),
    ("PAHIYA", "Pahiya Tyres", "Automobile and Auto Components", 498, 1.0, .10, "back", 21, .06, .08, .15, .35),
    ("SAVARI", "Savari Two Wheelers", "Automobile and Auto Components", 5615, .9, .16, "up", 31, .13, .14, .31, .01),
    ("OJAVI", "Ojavi Pharma", "Healthcare", 1348, .6, .14, "turn", 27, .18, .12, .21, .08),
    ("AMRUTAL", "Amrutal Labs", "Healthcare", 6120, .6, .18, "up", 55, .24, .13, .20, .01),
    ("NIROGHOS", "Nirogya Hospitals Group", "Healthcare", 874, .7, .17, "up", 48, .12, .18, .18, .30),
    ("NILGARA", "Nilgara Tea and Foods", "Fast Moving Consumer Goods", 612, .5, .08, "flat", 44, .11, .07, .19, .05),
    ("CHANDORA", "Chandora Soaps", "Fast Moving Consumer Goods", 2266, .4, .06, "down", 52, .17, .04, .38, .02),
    ("MITHORA", "Mithora Foods", "Fast Moving Consumer Goods", 1189, .6, .13, "up", 59, .13, .12, .28, .03),
    ("RANGORA", "Rangora Paints", "Consumer Durables", 2433, .8, .05, "down", 49, .12, .05, .24, .04),
    ("KUNDORA", "Kundora Jewels", "Consumer Durables", 1067, 1.1, .21, "up", 51, .05, .27, .23, .60),
    ("MEGHVI", "Meghvi Airways", "Services", 3904, 1.2, .16, "down", 33, .07, .17, .35, 2.60),
    ("THALORA", "Thalora Delivery", "Consumer Services", 261, 1.4, .22, "weak", 190, .02, .52, .05, .01),
    ("AANGORA", "Aangora Estates", "Realty", 738, 1.4, .12, "down", 36, .22, .15, .13, .55),
    ("RASORA", "Rasora Chemicals", "Chemicals", 1433, 1.0, .11, "flat", 35, .12, .07, .16, .20),
    ("HIMVAN", "Himvan Cement", "Construction Materials", 5580, .9, .10, "flat", 37, .10, .09, .13, .15),
    ("SETUVA", "Setuva Infrastructure", "Construction", 1210, 1.2, .16, "up", 28, .07, .16, .17, .70),
    ("DHVANIX", "Dhvanix Telecom", "Telecommunication", 1645, .7, .19, "up", 42, .14, .15, .21, 1.40),
]
US: list[tuple[Any, ...]] = [
    ("LKSP", "Larkspur Semiconductor", "Semiconductors", 212.4, 1.6, .38, "up", 44, .48, .55, .62, .10),
    ("NLSW", "Northlight Software", "Technology", 468.1, 1.0, .18, "up", 33, .35, .15, .34, .20),
    ("MRDC", "Meridia Cloud", "Technology", 187.6, 1.3, .16, "weak", 61, .12, .24, .15, .30),
    ("CRDG", "Cobalt Ridge Energy", "Energy", 118.3, .8, .06, "up", 13, .11, .03, .17, .20),
    ("HBPN", "Harbor and Pine", "Consumer Cyclical", 74.9, 1.0, .07, "down", 19, .05, .06, .22, .60),
    ("ORRN", "Orrin Biologics", "Healthcare", 301.7, .6, .15, "up", 28, .29, .14, .30, .40),
]
FIRST = "Alvar Bhimora Chitral Devgiri Ekaya Falguna Gomtala Harsil Ishvaan Jalori Kopara Lavanga Mandira Narvik Oorja Palasha Revaan Sindoor Tulsira Umaria Varuna Yashora Zarina Ambika Bansura Chaya Dhruvika Eshani Girija Hansara".split()
LAST = [("Engineering", "Capital Goods"), ("Finance", "Financial Services"), ("Chemicals", "Chemicals"), ("Pharma", "Healthcare"), ("Foods", "Fast Moving Consumer Goods"), ("Autoparts", "Automobile and Auto Components"),
        ("Infotech", "Information Technology"), ("Metals", "Metals & Mining"), ("Estates", "Realty"), ("Power", "Power")]
LEVEL = {"NIFTY50": 25526, "SENSEX": 83110, "BANKNIFTY": 57420, "NIFTY500": 23390, "MIDCAP150": 21940, "SMALLCAP250": 16480, "NIFTYIT": 36850, "NIFTYAUTO": 27310, "NIFTYPHARMA": 22140, "NIFTYFMCG": 54120, "NIFTYMETAL": 10740,
         "NIFTYREALTY": 872, "NIFTYENERGY": 35660, "NIFTYINFRA": 9430, "NIFTYPSUBANK": 8120, "NIFTYFIN": 27080, "NIFTYCONSUM": 11960, "NIFTYPSE": 9870, "SP500": 7480, "NASDAQ": 25030, "SOX": 8120, "SHANGHAI": 4060, "HANGSENG": 26240,
         "NIKKEI": 51800, "EEM": 58.2, "BRENT": 71.4, "WTI": 67.2, "NATGAS": 3.9, "GOLD": 4310, "SILVER": 62.4, "COPPER": 5.42, "ALUMINIUM": 2890, "STEEL": 905, "IRONORE": 104, "PALMOIL": 4120, "SOYOIL": 51.3, "SUGAR": 15.8, "COTTON": 66.1,
         "FREIGHT": 11.2, "USDINR": 90.2, "DXY": 98.6, "USDCNY": 7.02, "US10Y": 4.14, "BITCOIN": 98200, "USDEUR": .861, "USDGBP": .748, "USDAED": 3.6725, "USDSGD": 1.29, "USDAUD": 1.51, "USDCAD": 1.38, "USDCHF": .80, "USDJPY": 154.6}
COINS = {"ETH": 3420, "SOL": 171.5, "XRP": 2.18, "DOGE": .184, "BNB": 742, "ADA": .52, "USDT": 1.0, "USDC": 1.0, "SHIB": .0000117}
SECTOR_OF = {"NIFTYIT": "Information Technology", "NIFTYAUTO": "Automobile and Auto Components", "NIFTYPHARMA": "Healthcare", "NIFTYFMCG": "Fast Moving Consumer Goods", "NIFTYMETAL": "Metals & Mining", "NIFTYREALTY": "Realty",
             "NIFTYENERGY": "Oil Gas & Consumable Fuels", "NIFTYINFRA": "Construction", "BANKNIFTY": "Financial Services", "NIFTYFIN": "Financial Services", "NIFTYPSUBANK": "Financial Services", "NIFTYCONSUM": "Consumer Durables", "NIFTYPSE": "Power"}
# the shape of the last months, as daily drift per stretch of trading days, newest last
MOODS = {"up": [(60, .0), (84, .0027)], "weak": [(100, .0018), (16, -.0058)], "turn": [(120, .0016), (11, -.0125)], "down": [(60, .0), (85, -.0034)], "back": [(110, -.0024), (17, .0052)], "flat": [(140, .0001)]}
LINKS = [("DRV:BRENT", "Airlines", ["MEGHVI"], -.21, -6.1, 0, "Fuel is about two fifths of what an airline spends."), ("DRV:BRENT", "Paint makers", ["RANGORA"], -.09, -4.6, 1, "Their raw materials come from crude."),
         ("DRV:BRENT", "Tyre makers", ["PAHIYA"], -.08, -4.2, 1, "Synthetic rubber and carbon black follow crude."), ("DRV:BRENT", "Oil producers", ["ARANYOIL"], .27, 8.3, 0, "It is what they sell."),
         ("DRV:BRENT", "Fuel retailers", ["RANNREF"], -.19, -5.4, 0, "They can't always raise pump prices when crude rises."), ("DRV:COPPER", "Copper miners", ["TAMRA"], .64, 9.4, 1, "It is what they sell."),
         ("DRV:COPPER", "Cable makers", ["VINDHOR"], .18, 4.4, 1, "Copper is most of a cable's cost and stock on hand gains value."), ("DRV:ALUMINIUM", "Aluminium makers", ["SHVETAL"], .58, 10.1, 1, "It is what they sell."),
         ("DRV:GOLD", "Gold lenders", ["SUVARNA"], .24, 5.2, 0, "Dearer gold lets them lend more against the same jewellery."), ("DRV:GOLD", "Jewellers", ["KUNDORA"], .11, 3.4, 0, "Stock on hand gains value, though fewer grams are sold."),
         ("IDX:NASDAQ", "IT services", ["QUILLON", "NAYAKI", "PRAVIK"], .31, 7.7, 1, "Their customers are American, and so is much of their sales."), ("IDX:SP500", "IT services", ["QUILLON", "NAYAKI", "PRAVIK"], .29, 6.9, 1, "Their customers are American, and so is much of their sales."),
         ("DRV:IRONORE", "Steel makers", ["LOHGARH"], .16, 4.8, 1, "Ore and steel prices move together.")]

NEWS: list[tuple[float, str, str, str, list[str], str, int, str]] = [   # hours ago, kind, title, source, about, event, lean, why
    (.6, "news", "Tejora wins ₹2,140 crore order for coastal radars", "Bombay Board", ["NSE:TEJORA"], "order", 2, "The order is about a fifth of a year's sales."),
    (.9, "filing", "Tejora Defence Systems: Receipt of order from the Coast Guard", "NSE filing", ["NSE:TEJORA"], "order", 1, "The company's own notice of the same order."),
    (1.4, "news", "Crude climbs for a third day as Gulf shipping slows", "Tradewind", ["DRV:BRENT", "NSE:MEGHVI", "NSE:ARANYOIL"], "commodity", -1, "Dearer fuel; good for producers, bad for airlines."),
    (2.2, "news", "Ojavi recalls one batch of blood pressure tablets in the US", "The Morning Ledger", ["NSE:OJAVI"], "legal", -2, "A recall brings costs and a closer look by the regulator."),
    (3.1, "news", "Larkspur lifts its outlook; data-centre orders outrun supply", "Tradewind", ["US:LKSP", "IDX:NASDAQ"], "guidance", 2, "Raised its own forecast."),
    (4.0, "news", "Meghvi grounds six aircraft for engine checks", "Bombay Board", ["NSE:MEGHVI"], "operations", -1, "Fewer flights until the engines are cleared."),
    (5.5, "filing", "Kesar Valley Bank: Board meeting on 16 January to consider quarterly results", "NSE filing", ["NSE:KESARBK"], "results", 0, "A date, not news about the business."),
    (7.0, "news", "Copper at a five-month high after a mine closes in Chile", "Tradewind", ["DRV:COPPER", "NSE:TAMRA", "NSE:VINDHOR"], "commodity", 1, "Dearer copper lifts copper producers."),
    (9.5, "news", "Quillon signs seven-year deal with a Nordic insurer", "The Morning Ledger", ["NSE:QUILLON"], "order", 1, "A long contract, size not given."),
    (13, "news", "Savari's November sales up 14%, scooters lead", "Bombay Board", ["NSE:SAVARI"], "sales", 1, "Sales grew faster than the industry."),
    (16, "news", "Ushas Solar to raise ₹3,000 crore by selling new shares", "Bombay Board", ["NSE:USHASPOW"], "funding", -1, "More shares mean each owns less."),
    (20, "news", "Two funds sell their Thalora stakes in block deals", "The Morning Ledger", ["NSE:THALORA"], "deal", -1, "Large holders sold."),
    (26, "news", "Rangora cuts prices on economy paints for the second time this year", "Bombay Board", ["NSE:RANGORA"], "pricing", -1, "Lower prices press on margins."),
    (30, "filing", "Suvarna Point Finance: Interim dividend of ₹14 a share", "NSE filing", ["NSE:SUVARNA"], "dividend", 1, "A payout to shareholders."),
    (38, "news", "Kaveri Shipworks to build a second dry dock", "Tradewind", ["NSE:KAVSHIP"], "expansion", 1, "Room for more orders from 2029."),
    (47, "news", "Rain leaves tea output down 9% in the south", "Tradewind", ["NSE:NILGARA"], "operations", -1, "Less tea to sell, though prices may rise."),
    (52, "news", "Amrutal's plant clears its American inspection with no findings", "The Morning Ledger", ["NSE:AMRUTAL"], "regulation", 2, "Nothing stands in the way of shipments."),
    (60, "news", "Gold slips from its record as the dollar firms", "Tradewind", ["DRV:GOLD", "NSE:SUVARNA", "NSE:KUNDORA"], "commodity", -1, "Lower gold trims what lenders can lend."),
]


def rows(st: Settings) -> list[tuple[Any, ...]]:
    from .market import Market  # noqa: PLC0415
    mk = Market._row
    out = [mk(f"NSE:{x[0]}", x[0], x[1], "stock", "IN", "INR", x[2], "", "", "EQ", ["nifty50", "nifty500"], listed="2014-06-02") for x in INDIA]
    out += [mk(f"US:{x[0]}", x[0], x[1], "stock", "US", "USD", x[2], "", "") for x in US]
    for k, f in enumerate(FIRST):
        for j in (0, 1):
            w, sec = LAST[(k + j * 4) % len(LAST)]
            sym = (f[:5] + w[:3]).upper()
            out.append(mk(f"NSE:{sym}", sym, f"{f} {w}", "stock", "IN", "INR", sec, "", "", "EQ", ["nifty500"], listed="2016-02-01"))
    return out


def walk(rng: np.random.Generator, n: int, end: float, drift: float, vol: float, market: np.ndarray | None = None, beta: float = 0.0, extra: np.ndarray | None = None, mood: str = "") -> np.ndarray:
    """A price path that ends at `end`: the market's share, the sector's share, its own noise and slow swings."""
    own = rng.standard_t(5, n) * vol / 1.29
    slow = np.repeat(rng.normal(0, .0009, n // 45 + 1), 45)[:n]
    r = drift / 252 + own + slow - slow.mean()
    r += (market[-n:] * beta if market is not None else 0) + (extra[-n:] if extra is not None else 0)
    at = n
    for days, d in reversed(MOODS.get(mood, [])):
        lo = max(0, at - days)
        r[lo:at] += d - r[lo:at].mean()
        at = lo
    p = np.exp(np.cumsum(r))
    return p / p[-1] * end


def candles(rng: np.random.Generator, c: np.ndarray, vol: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    o = np.concatenate([[c[0]], c[:-1]]) * (1 + rng.normal(0, vol * .35, len(c)))
    wide = np.abs(rng.normal(0, vol * .55, (2, len(c))))
    return o, np.maximum(o, c) * (1 + wide[0]), np.minimum(o, c) * (1 - wide[1])


def seed(app: Any) -> None:
    s = app.state
    L, m, db = s.loft, s.loft.m, s.db
    rng, rnd = np.random.default_rng(20), random.Random(20)
    db.x("DELETE FROM instruments WHERE kind='stock'")
    m._put(rows(s.settings))
    m.links = [{"driver": d, "target": "basket:" + n.lower().replace(" ", "-"), "name": n, "members": ["NSE:" + x for x in who], "beta": b, "t": t, "lag": lag, "why": why, "direct": True} for d, n, who, b, t, lag, why in LINKS]
    m.baskets = {x["target"]: {"name": x["name"], "members": x["members"]} for x in m.links}
    last = clock.last_final_session(utc(time.time()))
    days, d = [], last
    while len(days) < 2580:
        if clock.is_trading_day(d) if d.year == 2026 else d.weekday() < 5:
            days.append(d.isoformat())
        d -= timedelta(days=1)
    days.reverse()
    n = len(days)
    mk = rng.standard_t(5, n) * .0072 / 1.29 + .10 / 252
    mk[-70:] += .0002
    us = .45 * mk + rng.normal(.00035, .0075, n)
    sec = {x: rng.normal(0, .0062, n) + np.repeat(rng.normal(0, .0011, n // 60 + 1), 60)[:n] for x in {r[2] for r in INDIA} | {r[1] for r in LAST}}
    series: dict[str, tuple[np.ndarray, float]] = {}
    for sym, end in LEVEL.items():
        i = ("IDX:" if db.val("SELECT 1 FROM instruments WHERE id=?", ("IDX:" + sym,)) else "DRV:") + sym
        if sym in ("SP500", "NASDAQ", "SOX", "SHANGHAI", "HANGSENG", "NIKKEI", "EEM"):
            series[i] = (walk(rng, n, end, .02, .005, us, {"NASDAQ": 1.25, "SOX": 1.8}.get(sym, .8)), .007)
        elif i.startswith("IDX:"):
            series[i] = (walk(rng, n, end, 0, .001 if sym in ("NIFTY50", "SENSEX") else .003, mk, 1.0 if sym in ("NIFTY50", "SENSEX") else 1.08, sec.get(SECTOR_OF.get(sym, ""))), .006)
        else:
            v = {"USDINR": .0025, "DXY": .004, "USDCNY": .002, "USDAED": .0001, **dict.fromkeys(("USDEUR", "USDGBP", "USDSGD", "USDAUD", "USDCAD", "USDCHF", "USDJPY"), .004), "US10Y": .012, "BITCOIN": .028, "NATGAS": .03}.get(sym, .013)
            series[i] = (walk(rng, n, end, .03, v, None, 0, None, {"BRENT": "up", "COPPER": "up", "GOLD": "weak"}.get(sym, "")), v)
    luck = np.random.default_rng(21)                  # its own dice, so that everything made before stays as it was
    for sym, end in COINS.items():
        v = .0002 if sym in ("USDT", "USDC") else .036
        series["COIN:" + sym] = (walk(luck, n, end, .0 if v < .01 else .10, v, None, 0, None, {"ETH": "weak", "SOL": "up"}.get(sym, "")), v)
    vix = 13 + np.abs(np.convolve(mk, np.ones(8), "same")) * 160 + rng.normal(0, .4, n)
    series["IDX:INDIAVIX"], series["IDX:VIX"] = (vix, .03), (vix + 3, .03)
    for x in INDIA:
        v = .011 + .004 * x[4]
        series["NSE:" + x[0]] = (walk(rng, n, x[3], x[5] - .10 * x[4], v, mk, x[4], sec[x[2]], x[6]), v)
    for x in US:
        v = .010 + .006 * x[4]
        series["US:" + x[0]] = (walk(rng, n, x[3], x[5] - .10 * x[4], v, us, x[4], None, x[6]), v)
    for r in db.q("SELECT id,sector FROM instruments WHERE kind='stock' AND groups='[\"nifty500\"]'"):
        series[r["id"]] = (walk(rng, 520, float(rng.uniform(60, 3200)), .08, .019, mk, 1.1, sec.get(r["sector"]), rnd.choice(["up", "up", "down", "flat", "weak", "back"])), .019)
    bars, state, now = [], [], time.time()
    for i, (c, v) in series.items():
        o, h, lo = candles(rng, c, v)
        vol = rng.lognormal(0, .35, len(c)) * (4e8 / max(1, c[-1])) * (3 if i.startswith("US:") else 1)
        if i.startswith("NSE:") and MOODS.get(next((x[6] for x in INDIA if "NSE:" + x[0] == i), "")):
            vol[-1] *= 1.6
        dd = days[-len(c):]
        k = np.linspace(.90, 1, len(c)) if i.startswith(("NSE:", "US:")) else np.ones(len(c))
        bars += [(i, dd[j], *(round(float(z), 4 if c[-1] > .1 else 10) for z in (o[j], h[j], lo[j], c[j])), int(vol[j]) if not i.startswith("IDX:") else None, round(float(c[j] * k[j]), 4 if c[-1] > .1 else 10)) for j in range(len(c))]
        state.append((i, now, "demo", dd[0], dd[-1], "", "10y"))
    db.many("INSERT OR REPLACE INTO bars(id,d,o,h,l,c,v,tr) VALUES(?,?,?,?,?,?,?,?)", bars)
    db.many("INSERT OR REPLACE INTO bar_state(id,fetched_at,source,first,last,error,depth) VALUES(?,?,?,?,?,?,?)", state)
    figures(db, now)
    prices(db, m, series, rng, now)
    news(db, now)
    dates(db, last)
    db.set_meta("lists_at", now)
    db.set_meta("sweep_at", now)
    db.set_meta("closed", last.isoformat())
    s.picks.scan(fetch=False)
    for i in L.m.names([r["id"] for r in db.q("SELECT id FROM instruments WHERE kind<>'stock' OR market='US'")]):
        if i in series:
            L.trend(i)
    written(s, last, now)


def figures(db: Any, now: float) -> None:
    out = []
    fy = [date(y, 3, 31) for y in range(2022, 2027)]
    for x in INDIA + US:
        i, price, pe, margin, g, roe, de = ("US:" if x in US else "NSE:") + x[0], x[3], x[7], x[8], x[9], x[10], x[11]
        r, cur = random.Random(x[0]), "USD" if x in US else "INR"
        sales = r.uniform(3.2e10, 6e11) if cur == "INR" else r.uniform(4e9, 1.4e11)
        shares = sales * margin * pe / price / 1.10
        put = lambda span, d, **k: out.extend((i, a, d.isoformat(), span, float(b), cur, "demo", now) for a, b in k.items())  # noqa: E731,B023
        for k, d in enumerate(fy):
            sl = sales / (1 + g) ** (4 - k) * r.uniform(.97, 1.03)
            mg = margin * (1 - .05 * (4 - k)) * r.uniform(.95, 1.05)
            ni = sl * mg
            eq = ni / roe * 1.06
            cl = sl * .22
            bank = x[2] == "Financial Services"
            put("FY", d, OperatingRevenue=sl, NetIncomeCommonStockholders=ni, OrdinarySharesNumber=shares * (1.0 if i != "NSE:THALORA" else .92 + .02 * k), StockholdersEquity=eq)
            if not bank:
                put("FY", d, OperatingIncome=ni * 1.42, TotalAssets=eq * (1 + de) + cl, CurrentLiabilities=cl, TotalDebt=eq * de, InterestExpense=max(1.0, eq * de * .085), OperatingCashFlow=ni * r.uniform(.78, 1.25), FreeCashFlow=ni * r.uniform(.35, .9))
        for k in range(6):
            d = [date(2025, 6, 30), date(2025, 9, 30), date(2025, 12, 31), date(2026, 3, 31), date(2026, 6, 30), date(2026, 9, 30)][k]
            sl = sales / 4 * (1 + g) ** ((k - 3) / 4) * r.uniform(.96, 1.05)
            put("Q", d, OperatingRevenue=sl, NetIncomeCommonStockholders=sl * margin * r.uniform(.93, 1.08) * (.82 if i in ("NSE:OJAVI", "NSE:RANGORA") and k == 5 else 1), OrdinarySharesNumber=shares)
        db.x("INSERT OR REPLACE INTO fact_state(id,fetched_at,error) VALUES(?,?,'')", (i, now))
    db.many("INSERT OR REPLACE INTO facts(id,metric,period,span,value,cur,source,got_at) VALUES(?,?,?,?,?,?,?,?)", out)


def prices(db: Any, m: Any, series: dict[str, Any], rng: np.random.Generator, now: float) -> None:
    """Today: a morning of five-minute prices for everything with a name, a live price for all."""
    push = {"NSE:TEJORA": .043, "NSE:OJAVI": -.052, "NSE:MEGHVI": -.031, "NSE:TAMRA": .028, "NSE:ARANYOIL": .021, "US:LKSP": .061, "DRV:BRENT": .019, "DRV:COPPER": .016, "NSE:USHASPOW": -.027}
    got, ticks = {}, []
    base = rng.normal(0, .0007, 70)
    base += .0043 / 70 - base.mean()
    for i, (c, v) in series.items():
        p0 = float(c[-1])
        step = rng.normal(0, v / (40 if i.startswith("IDX:") else 11), 70) + (base if m.get(i)["market"] == "IN" and i != "IDX:INDIAVIX" else 0) + push.get(i, 0) / 70
        if i in push:
            step[18:24] += push[i] / 12
            step -= push[i] / 140
        path = p0 * np.exp(np.cumsum(step))
        cents = 2 if p0 > 5 else 4 if p0 > .1 else 10
        price = round(float(path[-1]), cents)
        got[i] = {"price": price, "prev": round(p0, max(4, cents)), "open": round(float(path[0]), max(2, cents)), "high": round(float(path.max()), max(2, cents)), "low": round(float(path.min()), max(2, cents)), "volume": float(rng.lognormal(0, .3) * 2.6e8 / max(1, p0)) * (2.9 if i in push else 1), "at": now}
        ticks += [(i, int(now // 300 * 300 - (69 - j) * 300), round(float(path[j]), max(4, cents)), None) for j in range(70)]
    m.put_quotes(got, "demo", tick=False)
    db.many("INSERT OR REPLACE INTO ticks(id,at,price,volume) VALUES(?,?,?,?)", ticks)


def news(db: Any, now: float) -> None:
    for k, (ago, kind, title, source, about, event, lean, why) in enumerate(NEWS):
        n = db.x("INSERT INTO news(key,kind,title,url,source,region,at,got_at,words,copies,event,lean,why,read_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (f"demo{k}", kind, title, f"https://example.com/news/{k + 1}", source, "in", now - ago * 3600, now - ago * 3600 + 40, "", 1 + (k * 7) % 5 if kind == "news" else 1, event, lean, why, "demo")).lastrowid
        db.many("INSERT OR IGNORE INTO news_links(n,target,how) VALUES(?,?,'name')", [(n, t) for t in about])


def dates(db: Any, last: date) -> None:
    day = lambda k: (date.today() + timedelta(days=k)).isoformat()  # noqa: E731
    ev = [("NSE:KESARBK", day(6), "results", "Results for the December quarter"), ("NSE:QUILLON", day(9), "results", "Results for the December quarter"), ("NSE:SUVARNA", day(4), "dividend", "Dividend 14.00 a share"),
          ("NSE:TEJORA", day(18), "results", "Results for the December quarter"), ("NSE:VAYUNA", day(12), "split", "Split: one share becomes five"), ("US:LKSP", day(27), "results", "Results"), ("NSE:SUVARNA", day(-180), "dividend", "Dividend 12.00 a share"),
          ("NSE:KESARBK", day(-150), "dividend", "Dividend 22.00 a share"), ("NSE:ARANYOIL", day(-90), "dividend", "Dividend 9.00 a share"), ("NSE:TEJORA", day(-120), "dividend", "Dividend 41.00 a share"), ("NSE:NILVAN", day(-200), "dividend", "Dividend 4.20 a share")]
    db.many("INSERT OR REPLACE INTO events(key,id,d,kind,title,url,source,got_at) VALUES(?,?,?,?,?,?,?,?)", [(f"{i}|{d}|{k}", i, d, k, t, "", "demo", time.time()) for i, d, k, t in ev])


def written(s: Any, last: date, now: float) -> None:
    """The research already on the shelves when you sign in."""
    L, db = s.loft, s.db
    ago = lambda **k: now - timedelta(**k).total_seconds()  # noqa: E731
    user = s.auth.register(EMAIL, PASSWORD, "Maya")
    db.set_meta(f"seen:{user['id']}", {"last": ago(hours=17), "prev": ago(hours=17)})
    L.follow(MAYA, ["TEJORA", "OJAVI", "KAVSHIP", "QUILLON", "MEGHVI", "KESARBK", "TAMRA", "RANGORA", "PAHIYA", "SUVARNA", "SAVARI", "US:LKSP", "DRV:BRENT"])
    for name, who in (("Pays me to wait", ["ARANYOIL", "NILVAN", "SUVARNA", "KESARBK"]), ("From New York", ["US:LKSP", "US:NLSW", "US:CRDG", "US:ORRN", "IDX:NASDAQ"])):
        L.new_list(MAYA, name)
        L.follow(MAYA, who, name)
    L.note_item(MAYA, 1, "NSE:TEJORA", "Order book first, price second")
    L.note_item(MAYA, 1, "NSE:OJAVI", "Watching the recall")

    pg = L.write_page
    met = lambda sym, k: round(L.measure(f"NSE:{sym}", k) or 0, 1)  # noqa: E731
    p1 = pg(CLAUDE, "Is Tejora's order book already in the price?", f"""The price asks for a lot, and the order book covers about half of it.

{{{{chart TEJORA 1Y}}}}

## What the price needs

At {met('TEJORA', 'pe')} times profit, a fair return over ten years needs profit to grow by roughly a fifth every year for the first five. Tejora has managed that for three years. Few companies its size have kept it up for ten.

{{{{horizons TEJORA}}}}

## What is already signed

Orders on hand cover a little over three years of sales. The coastal radar order adds two more quarters. Deliveries start in the second half of next year, so the profit comes later than the headline.

## The case against

- One customer, the government, places nine orders out of ten. A delayed budget is a delayed year.
- Money owed by customers has grown faster than sales in both of the last two years.
- Every defence stock is dear at the same time, so good news on orders may already be paid for.

## What would prove this wrong

Order intake below last year's in the March quarter, or margin under 18% for two quarters running.

{{{{evidence TEJORA}}}}""", "report", ["TEJORA"], [
        {"text": f"Trades at {met('TEJORA', 'pe')} times profit", "stock": "TEJORA", "metric": "pe", "value": met("TEJORA", "pe")}, {"text": f"Return on equity is {met('TEJORA', 'roe')}%", "stock": "TEJORA", "metric": "roe", "value": met("TEJORA", "roe")},
        {"text": "Sales grew 31% a year over three years", "stock": "TEJORA", "metric": "sales_3y", "value": 31}, {"text": "Orders on hand cover 3.2 years of sales", "url": "https://example.com/tejora/annual-report"}, {"text": "Money owed by customers grew 34% last year"}],
        [{"title": "Annual report, page 41", "url": "https://example.com/tejora/annual-report"}, {"title": "Results call, September quarter", "url": "https://example.com/tejora/call"}, {"title": "Bombay Board on the radar order", "url": "https://example.com/news/1"}], "Defence and shipbuilding")
    p2 = pg(MAYA, "Why I hold Suvarna", """Gold lenders earn more when gold is dear, and lose little when it falls because they lend three quarters of the value.

- The loan book grows about a fifth a year without cutting rates.
- It pays me about one percent while I wait.
- Biggest worry: the regulator changing how much they may lend against gold.

{{stock SUVARNA}}""", "thesis", ["SUVARNA"], None, None, "Money and lending")
    p3 = pg(CODEX, "Oil at a five-month high: who pays, who gains", """Crude is up on slower Gulf shipping. In weekly numbers since 2021, five groups move with it in a way that isn't chance.

{{chart BRENT 1Y}}

## Pays

**Meghvi Airways** feels it first and most: fuel is about two fifths of costs, and only part is passed on within a quarter. **Rannside Refineries** and **Rangora Paints** follow with a delay.

## Gains

**Aranya Oil and Gas** sells what is getting dearer, though part of a big rise is taxed away.

{{compare MEGHVI, RANNREF, RANGORA, ARANYOIL}}

## What this doesn't say

A usual effect is an average. In one week out of three the stock went the other way.""", "report", ["BRENT", "MEGHVI", "RANGORA", "ARANYOIL", "RANNREF"], [{"text": "Meghvi's debt is 2.6 times its equity", "stock": "MEGHVI", "metric": "debt_equity", "value": 2.6}, {"text": "Fuel was 38% of Meghvi's costs last year", "url": "https://example.com/meghvi/annual-report"}],
        [{"title": "Meghvi annual report", "url": "https://example.com/meghvi/annual-report"}, {"title": "Tradewind on Gulf shipping", "url": "https://example.com/news/3"}], "When oil moves")
    p4 = pg(MAYA, "Questions before I buy any IT company again", "1. How much of its sales come from its five largest customers?\n2. Did the number of people fall while sales grew?\n3. What do customers in America say about next year's budget?\n4. Is the price below its own ten-year middle?\n\n{{compare QUILLON, NAYAKI, PRAVIK}}", "note", ["QUILLON", "NAYAKI", "PRAVIK"], None, None, "IT, once more")
    s.db.x("UPDATE pages SET status='kept' WHERE id IN (?,?)", (p3["id"], p2["id"]))
    for p, t in ((p1, ago(hours=2)), (p2, ago(days=19)), (p3, ago(hours=21)), (p4, ago(days=6))):
        db.x("UPDATE pages SET created_at=?, updated_at=? WHERE id=?", (t, t, p["id"]))

    ans = lambda q, st, text, url="": {"question": q, "stock": st, "text": text, "url": url}  # noqa: E731
    q1, q2, q3 = "Who pays them?", "What could stop the growth?", "What has management promised for 2027?"
    c1 = L.save_comparison(CLAUDE, ["TEJORA", "KAVSHIP", "VINDHOR"], "Three ways to own the defence and power build-out", "Which of these three is worth its price for the next five years?", [
        ans(q1, "TEJORA", "The government, nine orders in ten.", "https://example.com/tejora/annual-report"), ans(q1, "KAVSHIP", "The navy for two thirds, private shipping for the rest.", "https://example.com/kaveri/annual-report"), ans(q1, "VINDHOR", "Thousands of dealers and builders. No customer above 4%.", "https://example.com/vindhor/annual-report"),
        ans(q2, "TEJORA", "A delayed defence budget."), ans(q2, "KAVSHIP", "Its one dry dock is full until 2029."), ans(q2, "VINDHOR", "A jump in copper it can't pass on."),
        ans(q3, "TEJORA", "Sales up a fifth, margin near 21%.", "https://example.com/tejora/call"), ans(q3, "KAVSHIP", "Two frigates delivered.", "https://example.com/kaveri/call"), ans(q3, "VINDHOR", "A second plant running by October.", "https://example.com/vindhor/call")],
        "Tejora is the best business and Vindhor has the safest customers. What separates them is price: all three need profit to grow by close to a fifth a year for five years. Only Tejora has done that for the last three. Kaveri can't grow faster than its dock allows before 2029. A quarter of falling orders at Tejora would change this.", {"5Y": "TEJORA"}, "Defence and shipbuilding")
    c2 = L.save_comparison(MAYA, ["QUILLON", "NAYAKI", "PRAVIK", "US:NLSW"], "IT: old, new and American", "Is the cheap one cheap for a reason?", None, "", None, "IT, once more")
    db.x("UPDATE comparisons SET created_at=?, updated_at=? WHERE id=?", (ago(hours=3), ago(hours=3), c1["id"]))
    db.x("UPDATE comparisons SET created_at=?, updated_at=? WHERE id=?", (ago(days=5), ago(days=5), c2["id"]))
    for name, about in (("Defence and shipbuilding", "Orders, docks and who really has a moat."), ("Money and lending", "Banks, gold lenders and insurers."), ("When oil moves", "Who pays and who gains."), ("IT, once more", "Is it cheap, or is it over?")):
        L.edit_collection(MAYA, name, about=about)
    for coll, st in (("Defence and shipbuilding", ["TEJORA", "KAVSHIP", "VINDHOR"]), ("Money and lending", ["SUVARNA", "KESARBK", "TARINIBK"]), ("When oil moves", ["DRV:BRENT", "MEGHVI", "ARANYOIL"])):
        for x in st:
            L.collect(MAYA, coll, "stock", x)

    dk = L.add_duck
    dk(MAYA, "TEJORA", "Earns more than 20% on its owners' money", "for", "roe", ">", 20, "", "5Y", 3)
    dk(MAYA, "TEJORA", "Sales keep growing faster than 15% a year", "for", "sales_3y", ">", 15, "", "5Y", 3)
    dk(CLAUDE, "TEJORA", "Orders on hand cover more than two years of sales", "for", horizon="1Y", weight=2, url="https://example.com/tejora/annual-report")
    dk(CLAUDE, "TEJORA", "Costs more than 35 times its profit", "against", "pe", ">", 35, "", "1Y", 2)
    dk(CLAUDE, "TEJORA", "One customer places nine orders out of ten", "against", horizon="5Y", weight=2)
    dk(MAYA, "TEJORA", "March quarter orders above last year's", "for", by_date=(date.today() + timedelta(days=112)).isoformat(), horizon="1Y", weight=2)
    dk(MAYA, "OJAVI", "Profit grows on last year", "for", "profit_yoy", ">", 0, "", "1Y", 3)
    dk(MAYA, "OJAVI", "Stays within 15% of its high", "for", "fall_from_high", "<", 15, "", "1M", 1)
    dk(CLAUDE, "OJAVI", "The recall stays with one batch", "for", horizon="1M", weight=3, url="https://example.com/news/4")
    dk(MAYA, "SUVARNA", "Costs less than 20 times its profit", "for", "pe", "<", 20, "", "5Y", 2)
    dk(MAYA, "SUVARNA", "The regulator lowers how much can be lent against gold", "against", horizon="1Y", weight=3)
    L.check_ducks()

    call = L.decide
    seen = [(call(MAYA, "SUVARNA", "buy", "Gold high, book growing, price fair.", "1Y", 65, "Loan growth under 10%"), 142), (call(MAYA, "MEGHVI", "skip", "Oil rising and too much debt.", "1M", 60, "Crude under 65"), 47), (call(MAYA, "RANGORA", "buy", "Cheapest it has been in years.", "1Y", 70, "Another price cut"), 96),
            (call(MAYA, "TEJORA", "wait", "Good company, dear price. Wait for a dip or the March orders.", "1M", 55), 12), (call(MAYA, "SAVARI", "hold", "Sales strong, nothing broken.", "1Y", 60), 30)]
    for dec, back in seen:
        day = (last - timedelta(days=back)).isoformat()
        px = db.val("SELECT c FROM bars WHERE id=? AND d<=? ORDER BY d DESC LIMIT 1", (dec["id"], day))
        bx = db.val("SELECT c FROM bars WHERE id='IDX:NIFTY50' AND d<=? ORDER BY d DESC LIMIT 1", (day,))
        db.x("UPDATE decisions SET at=?, price=?, bench=? WHERE n=?", (ago(days=back), px, bx, dec["n"]))
    L.lesson(MAYA, seen[2][0]["n"], "Cheap against its own past isn't a reason. I skipped asking why it got cheap.")

    s.agents.claim("Studio", ["claude", "codex"])
    t1 = s.agents.add(MAYA, "Go through Tejora's last two results calls. Is the order book already in the price? Give me the case against as well.", ["TEJORA"], "claude")
    s.agents.claim("Studio", ["claude", "codex"])
    s.agents.note(CLAUDE, t1["id"], "Plan: price first, then the order book, then who disagrees")
    db.x("UPDATE pages SET task=? WHERE id=?", (t1["id"], p1["id"]))
    s.agents.finish(CLAUDE, t1["id"], "About half of it is. Signed orders cover three years of sales, but the price needs a fifth more profit every year for five years. The March quarter's order intake is the number to wait for. Nobody can be sure beyond that.")
    t2 = s.agents.add(MAYA, "Ojavi's recall: is it one batch or a pattern? Look for the last five years of notices from the American regulator.", ["OJAVI"], "claude")
    s.agents.claim("Studio", ["claude", "codex"])
    for x in ("Plan: list every notice since 2021, then compare with two rivals", "Found 3 notices: 2022, 2024 and this week's", "Two of the three are from the same plant. Checking what the company said then"):
        s.agents.note(CLAUDE, t2["id"], x)
    s.agents.add(MAYA, "Every Sunday evening: what changed in the tyre business this week? Rubber, crude, prices, new plants.", ["PAHIYA"], "codex")
    db.x("UPDATE tasks SET created_at=?, started_at=?, finished_at=? WHERE id=?", (ago(hours=2.6), ago(hours=2.5), ago(hours=2), t1["id"]))

    w = L.watches
    w.create(MAYA, "price", ["TEJORA"], {"op": "below", "value": 4400}, "Tejora on sale", loud=2, once=True)
    w.create(MAYA, "agent", ["PAHIYA", "RANGORA"], {"prompt": "What changed this week for these two? Raw materials, prices, new plants. Only what is new.", "agent": "claude"}, "Sunday look at crude users", 10080)
    al = [(.55, "now", "news", "NSE:TEJORA", "Tejora wins ₹2,140 crore order for coastal radars", "Bombay Board. The order is about a fifth of a year's sales.", "#/stock/NSE:TEJORA"),
          (1.9, "now", "trend", "NSE:OJAVI", "Ojavi Pharma: the uptrend is weakening", "4 of 7 checks now point down. It had been in an uptrend for months.", "#/stock/NSE:OJAVI"),
          (2.0, "today", "agent", "NSE:TEJORA", "Claude finished: is the order book in the price?", "About half of it is. The March quarter's order intake is the number to wait for.", f"#/page/{p1['slug']}"),
          (3.2, "today", "driver", "DRV:BRENT", "Brent crude is up this week", "Usually: Airlines down, Oil producers up, Paint makers down.", "#/market"),
          (18, "today", "results", "NSE:KESARBK", "Kesar Valley Bank reports soon", "Results for the December quarter.", "#/stock/NSE:KESARBK"), (27, "digest", "note", None, "Your evening note is ready", "NIFTY 50 is in an uptrend.", "#/research")]
    for h, level, kind, i, title, body, link in al:
        db.x("INSERT INTO alerts(at,level,kind,id,title,body,link,key,read_at) VALUES(?,?,?,?,?,?,?,?,?)", (ago(hours=h), level, kind, i, title, body, link, f"demo|{title}", ago(hours=h - 1) if h > 10 else None))

    owned(s, last)
    past_picks(s, last, now)
    for lens in ("swing", "year"):
        s.picks.choose(lens)
    from .engine import Engine  # noqa: PLC0415
    n = Engine(L, s.picks, s.agents).write_note("morning")
    db.x("DELETE FROM alerts WHERE key LIKE 'note|%'")
    db.x("UPDATE pages SET created_at=?, updated_at=? WHERE id=?", (ago(hours=1), ago(hours=1), n["id"]))
    db.x("INSERT INTO providers(id,secret,hint,on_,ok_at,day,calls,ms) VALUES('finnhub',?,'…k3Qp',1,?,?,412,180) ON CONFLICT(id) DO NOTHING", (L.m.vault.lock("made-up-key"), now - 40, datetime.now(timezone.utc).strftime("%Y-%m-%d")))
    for pid, calls, ms in (("nse", 1310, 240), ("yahoo", 388, 210), ("feeds", 960, 330), ("google", 74, 410)):
        db.x("INSERT INTO providers(id,on_,ok_at,day,calls,ms) VALUES(?,1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET ok_at=excluded.ok_at, day=excluded.day, calls=excluded.calls, ms=excluded.ms", (pid, now - 20, datetime.now(timezone.utc).strftime("%Y-%m-%d"), calls, ms))
    from . import changes  # noqa: PLC0415
    changes.fill(db)


def owned(s: Any, last: date) -> None:
    """Maya's invented portfolio: bought over two years, a little sold, one holding whose dates she no longer knows."""
    p, db = s.loft.portfolio, s.db
    for i, back, qty, who, note in (("NSE:SUVARNA", 610, 40, MAYA, ""), ("NSE:KESARBK", 540, 70, MAYA, ""), ("NSE:ARANYOIL", 455, 320, MAYA, "For the dividend"), ("NSE:TEJORA", 390, 14, MAYA, ""), ("NSE:RANGORA", 330, 20, MAYA, ""), ("US:LKSP", 300, 12, CLAUDE, "From the statement of March"),
                                    ("NSE:OJAVI", 262, 45, MAYA, ""), ("NSE:QUILLON", 214, 16, MAYA, ""), ("NSE:SUVARNA", 142, 20, MAYA, "Added after results"), ("NSE:MEGHVI", 96, 9, MAYA, ""), ("NSE:RANGORA", 47, -20, MAYA, "The reason I bought it was gone"), ("NSE:OJAVI", 19, -15, CLAUDE, "")):
        day = (last - timedelta(days=back)).isoformat()
        b = db.one("SELECT d,c FROM bars WHERE id=? AND d<=? ORDER BY d DESC LIMIT 1", (i, day))
        p._insert(who, i, "buy" if qty > 0 else "sell", abs(qty), round(b["c"], 1), b["d"], 20 if i.startswith("NSE") else 0, note)
    for i, back, qty, cur, who, note in (("DRV:BITCOIN", 410, .0062, "INR", MAYA, ""), ("COIN:ETH", 233, .11, "INR", MAYA, ""), ("DRV:BITCOIN", 121, .0024, "INR", MAYA, ""), ("COIN:SOL", 74, 1.6, "USDT", CLAUDE, "From the exchange's statement"), ("COIN:ETH", 28, -.04, "INR", MAYA, "Took some off")):
        day = (last - timedelta(days=back)).isoformat()
        b, r = (db.one("SELECT d,c FROM bars WHERE id=? AND d<=? ORDER BY d DESC LIMIT 1", (x, day)) for x in (i, "DRV:USDINR"))
        total = round(abs(qty) * b["c"] * (r["c"] * 1.02 if cur == "INR" else 1), 0 if cur == "INR" else 1)      # an Indian exchange asks a little more
        p._insert(who, i, "buy" if qty > 0 else "sell", abs(qty), total / abs(qty), b["d"], 0, note, cur=cur)
    p.reset()
    p.hold(CLAUDE, "NILVAN", 500, 86.4, "Held since before the split of the family account")


def past_picks(s: Any, last: date, now: float) -> None:
    """Two months of picks, put on the record the way the engine does it: written down first, then followed day by day."""
    db, rnd = s.db, random.Random(7)
    ids = [r["id"] for r in db.q("SELECT id FROM instruments WHERE market='IN' AND kind='stock' ORDER BY id")]
    days = [r["d"] for r in db.q("SELECT d FROM bars WHERE id='IDX:NIFTY50' ORDER BY d DESC LIMIT 62")][::-1][:44]
    for k, d in enumerate(days):
        got = 0 if rnd.random() < .34 else rnd.choice([1, 1, 2, 3])
        for r, i in enumerate(rnd.sample(ids, got)):
            c = db.one("SELECT c,h FROM bars WHERE id=? AND d=?", (i, d))
            trig, stop = c["h"] * 1.002, c["c"] * .955
            db.x("INSERT OR IGNORE INTO picks(d,horizon,id,rank,score,price,bench,plan,card,status,made_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                 (d, "swing", i, r + 1, rnd.randint(66, 92), c["c"], db.val("SELECT c FROM bars WHERE id='IDX:NIFTY50' AND d=?", (d,)), jdump({"trigger": round(trig, 2), "stop": round(stop, 2), "target": round(trig + 2 * (trig - stop), 2), "holding_days": 15}), "{}", "waiting", now - (len(days) - k) * 86400))
        db.x("INSERT INTO pick_runs(d,horizon,at,looked,passed,report) VALUES(?,?,?,?,?,'{}')", (d, "swing", now - (len(days) - k) * 86400, 98, got))
    s.picks.settle()


async def tick(app: Any) -> None:
    """Keeps the demo alive: prices breathe, a headline now and then, and one agent keeps working."""
    s, rnd = app.state, random.Random()
    m, db, k = s.loft.m, s.db, 0
    more = [("Tyre makers say rubber costs ease from January", "Tradewind", ["NSE:PAHIYA"], 1), ("Kesar Valley opens its hundredth branch in the hills", "Bombay Board", ["NSE:KESARBK"], 1), ("Meghvi: four of six aircraft cleared to fly", "Bombay Board", ["NSE:MEGHVI"], 1)]
    steps = ["The company blamed a supplier both times. Looking for the plant's inspection report", "Inspection report found, dated last March. Reading it", "Writing it up with the case against"]
    ids = [r["id"] for r in db.q("SELECT id FROM quotes")]
    main = s.loft.followed() + ["IDX:NIFTY50", "IDX:SENSEX", "IDX:BANKNIFTY", "DRV:BRENT", "DRV:USDINR", "IDX:SP500"]
    while True:
        await asyncio.sleep(3)
        k += 1
        who = list(dict.fromkeys(rnd.sample(main, 5) + rnd.sample(ids, 4)))
        q, t = m.quotes(who), time.time()
        m.put_quotes({i: {"price": round(x["price"] * (1 + rnd.gauss(0, .0007)), 2 if x["price"] >= 5 else 4 if x["price"] > .1 else 10), "at": t} for i, x in q.items()}, "demo")
        s.bus.publish({"kind": "prices", "ids": who, "n": len(who)})
        if k % 30 == 0 and more:
            title, src, about, lean = more.pop(0)
            n = db.x("INSERT INTO news(key,kind,title,url,source,region,at,got_at,event,lean,why,read_by) VALUES(?,'news',?,'https://example.com/news',?,'in',?,?,'',?,'','demo')", (f"tick{k}", title, src, t, t, lean)).lastrowid
            db.many("INSERT INTO news_links(n,target,how) VALUES(?,?,'name')", [(n, a) for a in about])
            s.bus.publish({"kind": "news", "n": 1})
        if k % 20 == 0 and steps:
            tk = next((x for x in s.agents.list("working")), None)
            if tk:
                s.agents.note(CLAUDE, tk["id"], steps.pop(0))


def make(data: Path | None = None, background: bool = True) -> Any:
    from .app import create_app  # noqa: PLC0415
    st = Settings(data=data or Path(tempfile.mkdtemp(prefix="tradeloft-demo-")), demo=True, offline=True, ai=False, run_background=background)
    app = create_app(st)
    if not app.state.auth.has_users():
        seed(app)
    return app


def run_demo(host: str, port: int) -> int:
    import uvicorn  # noqa: PLC0415
    t = time.time()
    print("Making up a market…", flush=True)
    app = make()
    print(f"Ready in {time.time() - t:.0f} s: http://{host}:{port}/app/\nSign in as {EMAIL} with {PASSWORD}. Everything in it is invented.", flush=True)
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    print(json.dumps({"companies": len(INDIA) + len(US)}))
