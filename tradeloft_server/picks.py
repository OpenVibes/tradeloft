"""The best stock right now, if there is one. A scan of the whole universe, hard gates first, then a score, then at most
three names, each with a bear case, an exit and a size. "Nothing qualifies" is a normal answer.

Two lenses. `swing` (days to a few weeks) follows the user's own Indian swing rules: a setup on today's chart, liquidity,
no surveillance, no results within a week, the market's own trend. `year` (about a year) wants an uptrend, strength against
the market, a sound business and a price that growth can justify.

Every pick is written down with its price and NIFTY's on the day, and never edited: the record page is what it is."""

from __future__ import annotations

import time
from datetime import date, datetime
from typing import Any

from . import company, outlook, ripple, trend
from .db import Actor, Invalid, iso, jdump, jload, nice
from .market import IST
from .research import Research
from .swing import backtest, clock, costs, ind, setups
from .swing.util import CONFIG_DEFAULTS

LENSES = {"swing": {"name": "Days to weeks", "h": "1W", "hold": 15}, "year": {"name": "About a year", "h": "1Y", "hold": 252}}
CFG = dict(CONFIG_DEFAULTS)
ENOUGH = 30


class Picks:
    def __init__(self, loft: Research) -> None:
        self.loft, self.db, self.m = loft, loft.db, loft.m
        self.busy = False

    def universe(self) -> list[str]:
        g = self.loft.st.universe
        ids = [r["id"] for r in self.db.q("SELECT id FROM instruments WHERE groups LIKE ? AND kind='stock' ORDER BY id", (f'%"{g}"%',))]
        return ids or [r["id"] for r in self.db.q("SELECT id FROM instruments WHERE market='IN' AND kind='stock' ORDER BY id LIMIT 200")]

    # ------------------------------------------------------------ the scan

    def scan(self, ids: list[str] | None = None, fetch: bool = True) -> dict[str, Any]:
        """Read every stock's chart once and keep the row the screener, breadth and picks work from."""
        ids, t0 = ids or self.universe(), time.time()
        bench, rows, names = self.loft.bench("IN"), [], self.m.names(ids)
        today = datetime.now(IST).date()
        for k in range(0, len(ids), 40):
            part = ids[k:k + 40]
            got = self.m.many_bars(part, "2y") if fetch else {i: self.m.bars(i, refresh=False) for i in part}
            for i, bars in got.items():
                if len(bars) < 60:
                    continue
                r = names[i]
                S = ind.Series(bars, r["symbol"])
                n = S.n - 1
                t = trend.read(bars, bench)
                young = bool(r["listed"] and (today - date.fromisoformat(r["listed"])).days < 370)
                hits = setups.detect(S, n, young=young)
                sig = outlook.signals(bars, bench, t)
                past = {h: round(x["pct"], 1) if x["pct"] is not None else None for h, x in outlook.past_returns(bars, bench).items() if h in ("1D", "1W", "1M", "1Y")}
                a = S.atr_at(n) or 0
                rows.append((i, S.d[n], jdump({"trend": t["state"], "since": t["since"], "for": t["for"], "against": t["against"], "signals": {k2: round(v, 2) for k2, v in sig.items()}, "past": past, "setups": hits, "value_cr": round(S.value_cr(n), 2),
                                               "atr_pct": round(a / S.c[n] * 100, 2), "rsi": round(S.rsi[n], 1) if S.rsi[n] is not None else None, "above50": bool(S.ema50[n] and S.c[n] > S.ema50[n]), "above200": bool(S.sma200[n] and S.c[n] > S.sma200[n]),
                                               "from_high": round(sig.get("near_high", 0), 1), "close": S.c[n], "vol_ratio": round(S.v[n] / S.vavg20[n], 2) if S.vavg20[n] else None}), time.time()))
        self.db.many("INSERT OR REPLACE INTO screen(id,d,row,made_at) VALUES(?,?,?,?)", rows)
        for i, d, row, _ in rows:
            x = jload(row, {})
            if x["trend"] != "none":
                self.db.x("INSERT INTO trends(id,state,since,votes,d,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state, since=excluded.since, votes=excluded.votes, d=excluded.d, updated_at=excluded.updated_at",
                          (i, x["trend"], x["since"], jdump({"for": x["for"], "against": x["against"]}), d, time.time()))
        self.loft._spread = (0.0, {})
        self.db.set_meta("scan_at", time.time())
        self.db.set_meta("scan_d", self.db.val("SELECT MAX(d) FROM screen") or "")
        return {"looked": len(rows), "of": len(ids), "seconds": round(time.time() - t0, 1)}

    def screen(self, rules: dict[str, Any] | None = None, sort: str = "chance_1Y", limit: int = 40, sector: str = "") -> dict[str, Any]:
        """Stocks that pass simple rules: {"trend": "up", "pe": "<25", "return_1M": ">5", "setup": "breakout"}."""
        rows = self.db.q("SELECT s.*, i.symbol, i.name, i.sector FROM screen s JOIN instruments i ON i.id=s.id WHERE (?='' OR i.sector=?)", (sector, sector))
        out, spread, used_figures = [], self.loft.spread(), False
        figs = {}
        tests = []
        for k, v in (rules or {}).items():
            if k in ("trend", "setup"):
                tests.append((k, "=", v))
            else:
                s = str(v).strip()
                op, num = (s[0], s[1:]) if s[:1] in "<>" else (">", s)
                try:
                    tests.append((k, op, float(num)))
                except ValueError as e:
                    raise Invalid(f"'{k}' needs something like '>10' or '<25'.") from e
                used_figures |= k in company.LABELS
        if used_figures or sort in company.LABELS:
            have = {r["id"] for r in self.db.q("SELECT id FROM fact_state WHERE error=''")}
            figs = {r["id"]: {k: v["value"] for k, v in company.ratios(self.m, r["id"], refresh=False)["metrics"].items()} for r in rows if r["id"] in have}
        for r in rows:
            x = jload(r["row"], {})
            flat = {f"return_{h}": v for h, v in x["past"].items()} | {k: x.get(k) for k in ("value_cr", "atr_pct", "rsi", "from_high", "vol_ratio")} | figs.get(r["id"], {})
            for h in ("1W", "1M", "1Y"):
                flat[f"chance_{h}"] = round(outlook.odds(x["signals"], h, spread)[0], 1)
            ok = True
            for k, op, v in tests:
                if k == "trend":
                    ok &= x["trend"] in (v if isinstance(v, list) else [v])
                elif k == "setup":
                    ok &= bool(x["setups"]) if v == "any" else v in x["setups"]
                else:
                    y = flat.get(k)
                    ok &= y is not None and (y > v if op == ">" else y < v)
            if ok:
                out.append({"id": r["id"], "symbol": r["symbol"], "name": r["name"], "sector": r["sector"], "trend": x["trend"], "setups": [setups.SHORT[s] for s in x["setups"]], "past": x["past"], "close": x["close"], "figures": {k: round(v, 2) for k, v in flat.items() if v is not None}})
        down = sort.lstrip("-") not in ("pe", "pb", "debt_equity", "atr_pct")
        k = sort.lstrip("-")
        out.sort(key=lambda o: (o["figures"].get(k) is None, -(o["figures"].get(k) or 0) if down else (o["figures"].get(k) or 0)))
        return {"count": len(out), "of": len(rows), "with_figures": len(figs), "items": out[:max(1, min(200, limit))], "sort": sort, "scanned_at": iso(self.db.meta("scan_at"))}

    # ------------------------------------------------------------ the swing score, from the user's own rules

    def swing_score(self, id_: str, x: dict[str, Any], S: ind.Series, reg: dict[str, Any]) -> dict[str, Any]:
        """0 to 100, every point explained: trend 35, strength against NIFTY 20, setup 20, momentum 10, liquidity 10, volatility 5, minus the warnings."""
        i, c = S.n - 1, S.c[-1]
        e20, e50, s200 = S.ema20[i], S.ema50[i], S.sma200[i]
        tests = [(e50, 8, lambda: c > e50), (s200 if e50 else None, 8, lambda: e50 > s200), (s200 if i >= 20 else None, 5, lambda: s200 > (S.sma200[i - 20] or s200)), (e20, 5, lambda: c > e20), (e50 if e20 else None, 4, lambda: e20 > e50)]
        got = sum(p for have, p, f in tests if have and f())
        top = sum(p for have, p, _ in tests if have) + 5
        fh = x["from_high"]
        got += 5 if fh >= -10 else 2 if fh >= -20 else 0
        rs, rsi, v, a = x["signals"].get("relative"), x["rsi"], x["value_cr"], x["atr_pct"]
        best = x["setups"][0] if x["setups"] else None
        parts = {"trend": round(35 * got / top), "strength": 10 if rs is None else 20 if rs >= 15 else 15 if rs >= 5 else 10 if rs >= 0 else 5 if rs >= -5 else 0, "setup": setups.POINTS.get(best, 0),
                 "momentum": 5 if rsi is None else 10 if 50 <= rsi <= 68 else 6 if 68 < rsi <= 75 else 5 if 40 <= rsi < 50 else 2 if rsi > 75 else 0, "liquidity": 10 if v >= 100 else 8 if v >= 25 else 5 if v >= 5 else 2 if v >= 1 else 0,
                 "volatility": 5 if 1.5 <= a <= 4 else 3 if 4 < a <= 6 else 2 if a < 1.5 else 0}
        minus = []
        ins = self.m.get(id_)
        flags = jload(ins["flags"], {})
        band = str(flags.get("band") or "")
        if flags.get("watch"):
            minus.append([40, f"Under NSE surveillance ({flags['watch']})"])
        if band in ("2", "5", "10"):
            minus.append([{"2": 15, "5": 8, "10": 3}[band], f"{band}% price band: it can lock at the limit"])
        if ins["series"] in ("BE", "BZ", "SM", "ST"):
            minus.append([20, f"Series {ins['series']}: restricted trading"])
        if v < CFG["min_avg_value_cr"]:
            minus.append([10, f"Thin: ₹{v:.1f} crore a day"])
        ev = next((e for e in self.m.events(id_, date.today().isoformat(), None, 5) if e["kind"] in ("results", "meeting")), None)
        if ev:
            away = clock.trading_days_between(date.today(), date.fromisoformat(ev["d"]))
            if away <= 15:
                minus.append([10 if away <= 5 else 4, f"{ev['title']} on {ev['d']}, {away} trading days away"])
        if reg["label"] in ("Downtrend", "Mixed"):
            minus.append([10 if reg["label"] == "Downtrend" else 3, f"The market is {'falling' if reg['label'] == 'Downtrend' else 'mixed'}"])
        total = max(0, sum(parts.values()) - sum(p for p, _ in minus))
        return {"total": total, "grade": "A" if total >= 75 else "B" if total >= 60 else "C" if total >= 45 else "D", "parts": parts, "minus": minus, "event_in": clock.trading_days_between(date.today(), date.fromisoformat(ev["d"])) if ev else None}

    def plan(self, id_: str, capital: float = 100000, risk_pct: float = 1.0, entry: float | None = None, stop: float | None = None, target: float | None = None) -> dict[str, Any]:
        """Entry, stop, target, size and what it costs, for one Indian stock, with 4,000 replays of its own last year."""
        r = self.m.get(id_)
        if r["market"] != "IN" or r["kind"] not in ("stock", "etf"):
            raise Invalid("Plans follow Indian delivery rules, so they only work for NSE and BSE stocks.")
        bars = self.m.bars(id_, "10y")                # ten years, so the setup's record on this stock has enough cases
        if len(bars) < 60:
            raise Invalid("Not enough price history for a plan.")
        S = ind.Series(bars, r["symbol"])
        i = S.n - 1
        hits, q = setups.detect(S, i), self.m.quote(id_)
        p = setups.manual_plan(S, i, CFG, entry or (q or {}).get("price") or S.c[i], stop, target) if entry or stop or target or not hits else setups.make_plan(S, i, hits[0], CFG)
        if not p:
            raise Invalid("The stop has to be below the entry.")
        reg = self.loft.regime()
        lose = capital * risk_pct / 100 * reg["size"]
        qty = max(0, min(int(lose / p["risk"]), int(capital * CFG["max_position_pct"] / 100 / p["trigger"])))
        out = {k: p[k] for k in ("setup", "label", "trigger", "stop", "target", "risk", "r", "stop_rule", "valid_until", "holding_days", "entry_type")}
        cost = costs.cost_pct(max(qty, 1), p["trigger"], costs.broker(CFG)) * 100
        mc = backtest.montecarlo(S, p["trigger"], p["stop"], p["target"], p["holding_days"], 4000)
        out |= {"id": id_, "risk_pct": round(p["risk"] / p["trigger"] * 100, 2), "quantity": qty, "capital": capital, "puts_in": round(qty * p["trigger"], 2), "loses_at_stop": round(qty * p["risk"], 2), "makes_at_target": round(qty * (p["target"] - p["trigger"]), 2),
                "charges_pct": round(cost, 2), "market_size": reg["size"], "odds": self._odds(mc), "history": self._history(S, hits[0]) if hits else None, "setup_today": bool(hits)}
        return out

    @staticmethod
    def _odds(mc: dict[str, Any]) -> dict[str, Any]:
        f = mc.get("flat") or mc.get("no_drift") or mc
        g = lambda d, *ks: next((round(d[k] * 100 if d[k] <= 1 else d[k], 1) for k in ks if isinstance(d.get(k), (int, float))), None)  # noqa: E731
        return {"target_first": g(f, "p_target", "target"), "stop_first": g(f, "p_stop", "stop"), "neither": g(f, "p_time", "time"), "average_r": round(f.get("avg_R", 0), 2) if isinstance(f.get("avg_R"), (int, float)) else None, "with_trend": {"target_first": g(mc, "p_target"), "stop_first": g(mc, "p_stop"), "average_r": round(mc.get("avg_R", 0), 2)},
                "break_even": round(100 / (1 + (mc.get("r_at_target") or 2))), "note": "Replayed from its own last year, once with the year's rise taken out and once with it left in."}

    @staticmethod
    def _history(S: ind.Series, key: str) -> dict[str, Any]:
        h = backtest.history(S, key, CFG)
        return {"setup": setups.SHORT[key], "times": len(h["trades"]), "won": h["wins"], "average_r": h["avg_R"], "from": h["from"], "few": len(h["trades"]) < 10}

    def replayed(self, S: ind.Series, key: str) -> float | None:
        """The average result of a setup's plan in 1,500 replays of the stock's own last year, in units of what is risked, after charges."""
        p = setups.make_plan(S, S.n - 1, key, CFG)
        mc = backtest.montecarlo(S, p["trigger"], p["stop"], p["target"], p["holding_days"], 1500) if p else None
        if not mc:
            return None
        qty = max(1, int(1000 / p["risk"]))
        return round(mc["avg_R"] - backtest.cost_in_r(costs.cost_pct(qty, p["trigger"], costs.broker(CFG)), p["trigger"], p["stop"]), 2)

    def _lost_before(self, f: dict[str, Any]) -> bool:
        """Has this setup lost money on this stock over ten years, with enough cases to say so?"""
        S = ind.Series(self.m.bars(f["r"]["id"], "10y"), f["r"]["symbol"])
        hits = setups.detect(S, S.n - 1)
        h = self._history(S, hits[0]) if hits else None
        f["before"] = h if h and not h["few"] and (h["average_r"] or 0) <= 0 else None
        return bool(f["before"])

    # ------------------------------------------------------------ choosing

    def choose(self, lens: str = "swing", save: bool = True, sector: str = "", capital: float = 100000) -> dict[str, Any]:
        if lens not in LENSES:
            raise Invalid("Lenses: swing or year.")
        rows = self.db.q("SELECT s.*, i.symbol, i.name, i.sector FROM screen s JOIN instruments i ON i.id=s.id WHERE (?='' OR i.sector=?)", (sector, sector))
        if not rows:
            return {"lens": lens, "picks": [], "looked": 0, "why_none": "The first scan of the market hasn't finished yet.", "near": [], "funnel": []}
        reg, spread, t0 = self.loft.regime(), self.loft.spread(), time.time()
        funnel: list[list[Any]] = [["Stocks read", len(rows)]]
        pool = [(r, jload(r["row"], {})) for r in rows]
        newest = max(r["d"] for r, _ in pool)
        pool = [(r, x) for r, x in pool if r["d"] == newest]

        def keep(name: str, f: Any) -> None:
            nonlocal pool
            pool = [(r, x) for r, x in pool if f(r, x)]
            funnel.append([name, len(pool)])
        flags = {r["id"]: (jload(r["flags"], {}), r["series"]) for r in self.db.q("SELECT id,flags,series FROM instruments WHERE market='IN'")}
        keep("Easy to buy and sell (₹5 crore a day)", lambda r, x: x["value_cr"] >= CFG["min_avg_value_cr"] and x["close"] >= CFG["min_price"])
        keep("No trading limits, not under NSE surveillance", lambda r, x: not flags[r["id"]][0].get("watch") and flags[r["id"]][1] not in ("BE", "BZ", "SM", "ST") and str(flags[r["id"]][0].get("band") or "") not in ("2", "5"))
        near: list[dict[str, Any]] = []
        found: list[dict[str, Any]] = []
        if lens == "swing":
            keep("Not in a downtrend", lambda r, x: x["trend"] in ("up", "weakening", "recovering"))
            keep("A setup on the last chart", lambda r, x: bool(x["setups"]))
            for r, x in pool:
                S = ind.Series(self.m.bars(r["id"], refresh=False), r["symbol"])
                sc = self.swing_score(r["id"], x, S, reg)
                item = {"r": r, "x": x, "score": sc["total"], "detail": sc, "S": S}
                (found if sc["total"] >= 65 and (sc["event_in"] is None or sc["event_in"] > 5) else near).append(item)
            funnel.append(["Score 65 or more, no results within a week", len(found)])
            found.sort(key=lambda f: (-f["score"], -(f["x"]["signals"].get("relative") or 0)))
            found, rest = found[:30], found[30:]
            for f in found:
                f["net"] = self.replayed(f["S"], f["x"]["setups"][0])
            near += [f for f in found if (f["net"] or 0) <= 0]
            found = [f for f in found if (f["net"] or 0) > 0]
            funnel.append(["The best 30 of those, and the plan makes money in replays of its last year" if rest else "The plan makes money in replays of its last year", len(found)])
            if reg["label"] == "Downtrend":
                near, found = found + near, []
                funnel.append(["The market itself is falling, so no new swing trades", 0])
        else:
            keep("In an uptrend", lambda r, x: x["trend"] == "up")
            for r, x in pool:
                x["chance"] = outlook.odds(x["signals"], "1Y", spread)[0]
            keep("Odds over a year above 52 in 100", lambda r, x: x["chance"] >= 52)
            pool.sort(key=lambda p: -p[1]["chance"])
            for r, x in pool[:40]:
                comp = company.ratios(self.m, r["id"])
                met = comp["metrics"]
                hs = outlook.health(met, bool(comp.get("bank"))) if met else []
                known = [h for h in hs if h["ok"] is not None]
                ok = sum(h["ok"] for h in known)
                case = outlook.long_case(met, x["close"], "5Y", "IN") if met else None
                mid = case["cases"]["middle"]["a_year"] if case else None
                score = max(0, min(40, (x["chance"] - 50) * 4)) + (ok / len(known) * 35 if known else 0) + max(0, min(25, (mid or 0) * 1.4))
                item = {"r": r, "x": x, "score": round(score), "detail": {"checks_ok": ok, "checks": len(known), "middle_5y": mid, "chance": round(x["chance"], 1)}, "S": None}
                (found if known and ok / len(known) >= 0.6 and mid is not None and mid >= 8 else near).append(item)
            funnel.append(["Sound business at a price growth can justify", len(found)])
        found.sort(key=lambda f: (-f["score"], -(f.get("net") or 0), -(f["x"]["signals"].get("relative") or 0)))
        near.sort(key=lambda f: -f["score"])
        out: list[dict[str, Any]] = []
        used: list[str] = []
        for f in found:
            if len(out) == 3:
                break
            if used.count(f["r"]["sector"]) >= 1:            # three ideas, not one idea three times
                near.append(f)
                continue
            if lens == "swing" and self._lost_before(f):
                near.append(f)
                continue
            used.append(f["r"]["sector"])
            out.append(self.card(f, lens, reg, capital))
        d = newest
        why = "" if out else "The market is in a downtrend. Your own rules say wait." if lens == "swing" and reg["label"] == "Downtrend" else "Nothing passes every gate today. That is a normal answer, and waiting costs nothing."
        report = {"funnel": funnel, "why_none": why}
        if save and not self.db.val("SELECT 1 FROM pick_runs WHERE d=? AND horizon=?", (d, lens)):
            bench = self.m.quote("IDX:NIFTY50")
            running = {r["id"] for r in self.db.q("SELECT id FROM picks WHERE horizon=? AND status IN ('open','waiting')", (lens,))}
            for k, c in enumerate(out):
                if c["id"] in running:                   # still open from an earlier day: one idea counts once
                    continue
                self.db.x("INSERT OR IGNORE INTO picks(d,horizon,id,rank,score,price,bench,plan,card,status,made_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (d, lens, c["id"], k + 1, c["score"], c["price"], bench["price"] if bench else None, jdump(c.get("plan") or {}), jdump({k2: c[k2] for k2 in ("why", "against", "wrong_if", "symbol", "name")}), "waiting" if lens == "swing" else "open", time.time()))
            self.db.x("INSERT INTO pick_runs(d,horizon,at,looked,passed,report) VALUES(?,?,?,?,?,?)", (d, lens, time.time(), len(rows), len(found), jdump(report)))
        return {"lens": lens, "name": LENSES[lens]["name"], "d": newest, "made_at": iso(time.time()), "regime": reg, "looked": len(rows), "picks": out, "why_none": why, "funnel": funnel, "seconds": round(time.time() - t0, 1),
                "near": [{"id": f["r"]["id"], "symbol": f["r"]["symbol"], "name": f["r"]["name"], "score": f["score"], "missing": self.missing(f, lens, reg)} for f in sorted(near, key=lambda f: -f["score"])[:6]], "record": self.record(lens)}

    def missing(self, f: dict[str, Any], lens: str, reg: dict[str, Any]) -> str:
        d = f["detail"]
        if lens == "swing":
            if reg["label"] == "Downtrend":
                return "The market is falling"
            if d["event_in"] is not None and d["event_in"] <= 5:
                return f"Results in {d['event_in']} trading days"
            if f.get("net") is not None and f["net"] <= 0:
                return "Its plan loses in replays of its last year"
            if f.get("before"):
                return f"This setup worked only {f['before']['won']} of {f['before']['times']} times on it"
            return "Same sector as a better pick" if d["total"] >= 65 else f"Score {d['total']}, needs 65"
        if d["checks"] and d["checks_ok"] / d["checks"] < 0.6:
            return f"Only {d['checks_ok']} of {d['checks']} business checks pass"
        if d["middle_5y"] is None:
            return "No steady profit to judge"
        return "Same sector as a better pick" if d["middle_5y"] >= 8 else f"Middle case returns {d['middle_5y']:.0f}% a year"

    def card(self, f: dict[str, Any], lens: str, reg: dict[str, Any], capital: float) -> dict[str, Any]:
        """One pick, with the case against it as prominent as the case for it."""
        r, x, i = f["r"], f["x"], f["r"]["id"]
        q = self.m.quote(i)
        why, against = [], []
        sig = x["signals"]
        if x["setups"]:
            why.append(f"{setups.LABEL[x['setups'][0]][0].upper()}{setups.LABEL[x['setups'][0]][1:]}")
        if x["trend"] == "up":
            why.append(f"In an uptrend since {nice(x['since'])}")
        if (sig.get("relative") or 0) > 3:
            why.append(f"Beat NIFTY by {sig['relative']:.0f} points in 3 months")
        d = f["detail"]
        against += [m[1] for m in d.get("minus", [])]
        if (x["past"].get("1M") or 0) > 25:
            against.append(f"Already up {x['past']['1M']:.0f}% in a month")
        if x["rsi"] and x["rsi"] > 70:
            against.append(f"Stretched: RSI {x['rsi']:.0f}")
        against += (jload(self.m.get(i)["flags"], {}) or {}).get("cautions") or []
        links = [z for z in ripple.for_stock(self.m, i) if z["usual_pct"] is not None and abs(z["usual_pct"]) >= 0.4]
        for z in links[:2]:
            (why if z["usual_pct"] > 0 else against).append(f"{z['name']} moved {z['week_pct']:+.1f}% this week, usually worth {z['usual_pct']:+.1f}% here")
        bad = [n for n in self.loft.news.list([i], since=time.time() - 5 * 86400, limit=10) if self.loft.news.by_rule(n)[1] < 0]
        if bad:
            against.append(f"In the news: {bad[0]['title'][:110]}")
        plan = None
        if lens == "swing":
            plan = self.plan(i, capital)
            h = plan["history"]
            if h and h["times"]:
                (why if (h["average_r"] or 0) > 0 and not h["few"] else against).append(f"This setup worked {h['won']} of {h['times']} times on this stock" + (" (too few to mean much)" if h["few"] else ""))
            wrong = [f"It closes under {plan['stop']:,.2f}", f"It hasn't reached {plan['target']:,.2f} after {plan['holding_days']} trading days", "The market turns to a downtrend"]
        else:
            why += [f"{d['checks_ok']} of {d['checks']} business checks pass", f"Middle case returns {d['middle_5y']:.0f}% a year over 5 years"]
            met = company.ratios(self.m, i, refresh=False)["metrics"]
            pe, usual = (met.get("pe") or {}).get("value"), (met.get("pe_median") or {}).get("value")
            if pe and usual and pe > usual * 1.15:
                against.append(f"Costs {pe:.0f} times profit; its usual is {usual:.0f}")
            against += [h["text"].replace("Earns", "Doesn't earn").replace("Didn't issue", "Issued").replace("Borrows less", "Borrows more").replace("Profit grew", "Profit didn't grow").replace("Sales grew", "Sales didn't grow").replace("Profit arrives", "Profit doesn't arrive").replace("Interest is easy", "Interest isn't easy")
                        for h in outlook.health(met, self.m.get(i)["sector"] == "Financial Services") if h["ok"] is False][:3]
            wrong = ["The trend turns to a downtrend", "Profit falls against last year for two quarters", "It falls behind NIFTY by 15 points"]
        fall = outlook.worst_fall(self.m.bars(i, "10y" if lens == "year" else "2y", refresh=False))
        if len(against) < 3 and fall and fall["pct"] < -20:
            against.append(f"It has fallen {-fall['pct']:.0f}% from a high before ({nice(fall['from'][:7])} to {nice(fall['to'][:7])})")
        if len(against) < 3 and x["atr_pct"]:
            against.append(f"A normal day moves it {x['atr_pct']:.1f}%, so a stop can be hit by noise alone" if lens == "swing" else f"Its range for a year is wide: a normal day alone moves it {x['atr_pct']:.1f}%")
        return {"id": i, "symbol": r["symbol"], "name": r["name"], "sector": r["sector"], "score": f["score"], "now": self.since(r, plan, q, f["r"]["d"]), "detail": d, "price": q["price"] if q else x["close"], "quote": q, "why": why[:5], "against": against[:5], "wrong_if": wrong, "plan": plan, "trend": x["trend"], "past": x["past"],
                "spark": [b["c"] for b in self.m.bars(i, refresh=False)[-63:]], "chance": round(outlook.odds(sig, LENSES[lens]["h"], self.loft.spread())[0], 1)}

    def since(self, r: dict[str, Any], plan: dict[str, Any] | None, q: dict[str, Any] | None, d: str) -> dict[str, str] | None:
        """What the session after the scan already did to a swing plan. None while nothing happened to it."""
        if not plan or not q or self.m.quote_day(self.m.get(r["id"]), q) <= d:
            return None
        hi, lo = max(q.get("high") or 0, q["price"]), min(q.get("low") or q["price"], q["price"])
        if hi >= plan["trigger"]:
            if q["price"] <= plan["stop"]:
                return {"state": "off", "text": f"Off: it reached its entry today and then fell to its stop, {plan['stop']:,.2f}"}
            return {"state": "in", "text": f"It reached its entry of {plan['trigger']:,.2f} today"}
        if lo <= plan["stop"]:
            return {"state": "off", "text": f"Off: it fell to its stop, {plan['stop']:,.2f}, before it reached its entry"}
        return None

    # ------------------------------------------------------------ keeping score

    def settle(self) -> int:
        """Follow every open pick to its stop, target or time limit, using daily bars only."""
        n = 0
        for p in self.db.q("SELECT * FROM picks WHERE status IN ('open','waiting')"):
            bars = [b for b in self.m.bars(p["id"]) if b["d"] > p["d"]]
            scale = self.m.growth(p["id"], p["d"], bars[-1]["d"]) if bars else 1.0
            plan, status, end, price = jload(p["plan"], {}), p["status"], None, None
            plan |= {x: plan[x] / scale for x in ("trigger", "stop", "target") if plan.get(x)}
            if p["horizon"] == "swing" and plan:
                fill = None
                for k, b in enumerate(bars):
                    if fill is None:
                        if k >= 2 and p["status"] == "waiting":
                            status, end = "never", b["d"]
                            break
                        if (b["h"] or b["c"]) >= plan["trigger"]:
                            fill, start = max(plan["trigger"], b["o"] or 0), k
                            status = "open"
                        elif (b["l"] or b["c"]) <= plan["stop"]:      # fell through its stop before it ever reached the entry
                            status, end = "never", b["d"]
                            break
                        else:
                            continue
                    lo, hi, o = b["l"] or b["c"], b["h"] or b["c"], b["o"] or b["c"]
                    if lo <= plan["stop"]:
                        status, price, end = "stopped", min(o, plan["stop"]) if k > start else plan["stop"], b["d"]
                    elif hi >= plan["target"] and k > start:
                        status, price, end = "target", max(o, plan["target"]), b["d"]
                    elif k - start + 1 >= plan["holding_days"]:
                        status, price, end = "time", b["c"], b["d"]
                    if end:
                        break
                base = fill or p["price"] / scale
            else:
                base = p["price"] / scale
                if len(bars) >= 252:
                    status, price, end = "time", bars[251]["c"], bars[251]["d"]
            if status != p["status"] or end:
                bench = self.loft.bench("IN")
                b0, b1 = p["bench"], outlook.bench_at(bench, end) if end else None
                self.db.x("UPDATE picks SET status=?, closed_on=?, result=?, bench_result=? WHERE n=?", (status, end, round((price / base - 1) * 100, 2) if price else None, round((b1 / b0 - 1) * 100, 2) if b0 and b1 and price else None, p["n"]))
                n += 1
        return n

    def record(self, lens: str = "") -> dict[str, Any]:
        """How the picks really did, against NIFTY, with nothing left out."""
        rows = self.db.q("SELECT * FROM picks WHERE (?='' OR horizon=?) ORDER BY made_at DESC", (lens, lens))
        done = [r for r in rows if r["result"] is not None]
        beat = sum(r["result"] > (r["bench_result"] or 0) for r in done)
        runs = self.db.val("SELECT COUNT(DISTINCT d) FROM pick_runs WHERE (?='' OR horizon=?)", (lens, lens), 0)
        none = self.db.val("SELECT COUNT(*) FROM (SELECT d,MAX(passed) AS p FROM pick_runs WHERE (?='' OR horizon=?) GROUP BY d) WHERE p=0", (lens, lens), 0)
        names, quotes = self.m.names(r["id"] for r in rows[:120]), self.m.quotes([r["id"] for r in rows[:120]])
        items = []
        for r in rows[:120]:
            q = quotes.get(r["id"])
            r["price"] /= self.m.growth(r["id"], r["d"])
            items.append({"n": r["n"], "d": r["d"], "lens": r["horizon"], "id": r["id"], "symbol": names[r["id"]]["symbol"], "name": names[r["id"]]["name"], "rank": r["rank"], "score": r["score"], "price": r["price"], "status": r["status"], "closed_on": r["closed_on"], "result": r["result"], "bench_result": r["bench_result"],
                          "now_pct": round((q["price"] / r["price"] - 1) * 100, 1) if q and r["result"] is None and r["status"] == "open" else None})
        return {"made": len(rows), "finished": len(done), "beat_nifty": beat, "average": round(sum(r["result"] for r in done) / len(done), 2) if done else None, "average_nifty": round(sum(r["bench_result"] or 0 for r in done) / len(done), 2) if done else None, "worst": min((r["result"] for r in done), default=None),
                "days": runs, "days_with_nothing": none, "enough": len(done) >= ENOUGH, "note": "" if len(done) >= ENOUGH else f"Too few to judge: {len(done)} finished, {ENOUGH} needed.", "items": items}


def by_person(a: Actor) -> bool:
    return a.via == "web"
