"""Times, `changes` (docs/CHANGES.md), strict portfolio/number privacy, 0.3.0 compatibility, and migration roundtrip.

tests/data/ holds a made-up loft saved by 0.3.0, and what 0.3.0 answered for it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from tradeloft_server import changes
from tradeloft_server import db as dbm
from tradeloft_server.app import create_app
from tradeloft_server.config import Settings
from tradeloft_server.db import Actor, Unavailable
from tradeloft_server.engine import Engine
from tradeloft_server.market import Market

DATA = Path(__file__).parent / "data"
OLD_DB = DATA / "tradeloft-0.3.0.db"
OLD_ANSWERS = DATA / "tradeloft-0.3.0-answers.json"
OLD_CODE = Path(__file__).resolve().parents[2] / "_old" / "tradeloft"
API = "/api/v1"
DAY = 86400
IST = ZoneInfo("Asia/Kolkata")
SENTENCE = "To see what happened, call `changes` with a time range such as `yesterday` or `last 7 days`."
ROW_KEYS = {"id", "at", "kind", "object", "title", "actor", "summary"}
ORDER_WORDS = re.compile(r"\b(buy|sell|bought|sold|order|orders|trade|trades|broker|shares)\b", re.I)


class Clock:
    """Fake wall clock for tradeloft_server.db; each read steps forward slightly so ordering is exact."""

    def __init__(self, t: float) -> None:
        self.t = t

    def time(self) -> float:
        self.t += 0.01
        return self.t


@pytest.fixture
def clock(monkeypatch) -> Clock:
    c = Clock(datetime(2026, 12, 25, 10, 30, 0, tzinfo=IST).timestamp())
    monkeypatch.setattr(dbm, "time", c)
    return c


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Tradeloft": "1"}


def rpc(client: TestClient, token: str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    r = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"},
    )
    assert r.status_code == 200, (method, r.status_code, r.text)
    m = re.search(r"data: (.*)", r.text)
    return json.loads(m[1] if m else r.text)["result"]


def tool(client: TestClient, token: str, name: str, **args: Any) -> tuple[bool, Any]:
    res = rpc(client, token, "tools/call", {"name": name, "arguments": args})
    text = res["content"][0]["text"] if res.get("content") else ""
    if res.get("isError"):
        return True, text
    return False, json.loads(text) if text[:1] in "[{" else text


def assert_additive(old: Any, new: Any, path: str = "") -> None:
    """Every 0.3.0 field keeps its exact value; only created_at/updated_at may be added."""
    if isinstance(old, dict):
        assert isinstance(new, dict), f"{path}: expected dict"
        extra = set(new) - set(old)
        assert extra <= {"created_at", "updated_at"}, f"{path}: unexpected extra keys {extra}"
        for k, v in old.items():
            assert k in new, f"{path}.{k}: missing"
            assert_additive(v, new[k], f"{path}.{k}")
    elif isinstance(old, list):
        assert isinstance(new, list) and len(old) == len(new), f"{path}: list length mismatch"
        for i, (a, b) in enumerate(zip(old, new)):
            assert_additive(a, b, f"{path}[{i}]")
    else:
        assert old == new, f"{path}: {old!r} != {new!r}"


def seed_mini(app) -> None:
    """Tiny offline market for isolated tests."""
    db = app.state.db
    mk = Market._row
    now_t = dbm.now()
    rows = [
        mk("NSE:TEJORA", "TEJORA", "Tejora Defence Systems", "stock", "IN", "INR", "Capital Goods", "", "", "EQ", ["nifty50", "nifty500"], listed="2014-06-02"),
        mk("NSE:KAVSHIP", "KAVSHIP", "Kaveri Shipworks", "stock", "IN", "INR", "Capital Goods", "", "", "EQ", ["nifty50", "nifty500"], listed="2016-05-01"),
        mk("NSE:SUVARNA", "SUVARNA", "Suvarna Point Finance", "stock", "IN", "INR", "Financial Services", "", "", "EQ", ["nifty50", "nifty500"], listed="2015-03-01"),
        mk("NSE:TAMRA", "TAMRA", "Tamra Copper", "stock", "IN", "INR", "Metals & Mining", "", "", "EQ", ["nifty50", "nifty500"], listed="2012-01-01"),
        mk("IDX:NIFTY50", "NIFTY50", "NIFTY 50", "index", "IN", "INR", "", "", ""),
        mk("DRV:USDINR", "USDINR", "US Dollar / Rupee", "fx", "WORLD", "INR", "", "", ""),
        mk("DRV:BITCOIN", "BTC", "Bitcoin", "crypto", "WORLD", "USD", "", "", ""),
    ]
    prices = {
        "NSE:TEJORA": 4812.0,
        "NSE:KAVSHIP": 1986.0,
        "NSE:SUVARNA": 2875.0,
        "NSE:TAMRA": 412.0,
        "IDX:NIFTY50": 25526.0,
        "DRV:USDINR": 90.2,
        "DRV:BITCOIN": 98200.0,
    }
    with db.tx():
        db.x("DELETE FROM instruments")
        db.many("INSERT OR REPLACE INTO instruments(id,symbol,name,kind,market,currency,sector,isin,yahoo,series,groups,aliases,norm,listed) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        for iid, px in prices.items():
            db.x("INSERT OR REPLACE INTO quotes(id,price,prev,open,high,low,volume,at,source,got_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                 (iid, px, round(px * 0.99, 2), px, round(px * 1.01, 2), round(px * 0.99, 2), 10000.0, now_t - 30, "demo", now_t - 30))
            db.x("INSERT OR REPLACE INTO bars VALUES(?,?,?,?,?,?,?,?)", (iid, "2026-06-15", px, px, px, px, 10000.0, px))
            db.x("INSERT OR REPLACE INTO bars VALUES(?,?,?,?,?,?,?,?)", (iid, "2026-12-24", px, px, px, px, 10000.0, px))


@pytest.fixture
def env(tmp_path, clock):
    """Fresh isolated Tradeloft app with two accounts (Maya owner, Priya member) and full/read keys."""
    app = create_app(Settings(data=tmp_path / "data", tz="Asia/Kolkata", registration="open", session_days=365, ai=False, run_background=False, offline=True))
    seed_mini(app)
    with TestClient(app) as client:
        r1 = client.post(f"{API}/auth/register", json={"email": "maya@example.com", "password": "strong-password-1", "name": "Maya"}, headers={"X-Tradeloft": "1"})
        assert r1.status_code == 200, r1.text
        maya_sess = r1.json()["token"]
        maya_full = client.post(f"{API}/keys", json={"name": "claude", "scope": "full"}, headers=auth(maya_sess)).json()["token"]
        maya_read = client.post(f"{API}/keys", json={"name": "reader", "scope": "read"}, headers=auth(maya_sess)).json()["token"]

        r2 = client.post(f"{API}/auth/register", json={"email": "priya@example.com", "password": "strong-password-2", "name": "Priya"}, headers={"X-Tradeloft": "1"})
        assert r2.status_code == 200, r2.text
        priya_sess = r2.json()["token"]
        priya_full = client.post(f"{API}/keys", json={"name": "priya-bot", "scope": "full"}, headers=auth(priya_sess)).json()["token"]

        yield {
            "app": app,
            "client": client,
            "clock": clock,
            "tokens": {
                "maya": maya_sess,
                "full": maya_full,
                "read": maya_read,
                "priya": priya_sess,
                "priya_full": priya_full,
            },
        }


def get_changes(client: TestClient, token: str, query: str = "limit=200") -> list[dict[str, Any]]:
    r = client.get(f"{API}/changes?{query}", headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()["changes"]


# ------------------------------------------------------------ what 0.3.0 answered


@pytest.fixture(scope="module")
def was() -> dict[str, Any]:
    return json.loads(OLD_ANSWERS.read_text())


@pytest.fixture
def old(tmp_path, clock, was):
    clock.t = was["at"]
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    shutil.copy2(OLD_DB, data_dir / "tradeloft.sqlite")
    app = create_app(Settings(data=data_dir, tz=was["tz"], registration="open", ai=False, run_background=False, offline=True))
    # Prevent token touch from mutating last_used_at compared to recorded answers
    app.state.auth._touch = dict.fromkeys(range(1, 50), 9e12)
    with TestClient(app) as client:
        yield {"app": app, "client": client, "clock": clock, "data": data_dir, "tokens": was["tokens"]}


def test_old_answers_over_rest(old, was):
    assert old["app"].state.db.val("SELECT version FROM schema_version") == 1
    for tok_name, path, status, expected in was["rest"]:
        r = old["client"].get(API + path, headers=auth(old["tokens"][tok_name]))
        assert r.status_code == status, (tok_name, path, r.text)
        assert_additive(expected, r.json(), f"REST {path}")


def test_old_answers_over_mcp(old, was):
    for tok_name, name, args, expected in was["mcp"]:
        is_err, got = tool(old["client"], old["tokens"][tok_name], name, **args)
        assert not is_err, (name, got)
        assert_additive(expected, got, f"MCP {name}")
    range_tools = {
        "list_pages", "list_collections", "list_comparisons", "list_tasks",
        "list_alerts", "list_watches", "recent_activity", "decisions",
        "evidence", "news", "portfolio_trades",
    }
    for scope, tok_name in (("read", "maya_read"), ("full", "maya_full")):
        now_tools = {t["name"]: t for t in rpc(old["client"], old["tokens"][tok_name], "tools/list")["tools"]}
        assert set(now_tools) - {t["name"] for t in was["tools"][scope]} == {"changes"}
        for t in was["tools"][scope]:
            got = json.loads(json.dumps(now_tools[t["name"]]))
            if t["name"] == "find_stock":
                got["description"] = got["description"].removesuffix(" A catalogue lookup; what happened is in `changes`.")
            if t["name"] == "recent_activity":
                got["description"] = got["description"].removesuffix(" Same history with filters is in `changes`.")
            if t["name"] in range_tools:
                for k in ("from", "to", "by"):
                    got["inputSchema"]["properties"].pop(k, None)
            assert got == t, (scope, t["name"])
        hello = rpc(old["client"], old["tokens"][tok_name], "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        assert hello["instructions"] == was["instructions"][scope] + "\n" + SENTENCE


def test_old_database_backfill_and_zero_leaks(old, was):
    maya_rows = get_changes(old["client"], old["tokens"]["maya_read"])
    priya_rows = get_changes(old["client"], old["tokens"]["priya_full"])
    assert len(maya_rows) >= 40
    assert all(set(r) == ROW_KEYS for r in maya_rows)
    assert all(r["at"].endswith("+05:30") for r in maya_rows)
    assert [r["at"] for r in maya_rows] == sorted((r["at"] for r in maya_rows), reverse=True)

    # Privacy: NONE of the numbers planted in 0.3.0 trades/holdings/titles/prompts/summaries/alerts may leak
    raw_all = json.dumps(maya_rows) + json.dumps(priya_rows) + json.dumps(old["app"].state.db.q("SELECT kind, object, title, summary FROM changes"))
    for secret in (
        "7391", "7,391", "4812", "4,812", "35569187", "0.0086", "104473", "613", "2461", "427", "1951",
        "4419", "419", "847291", "998877", "441122", "552233", "663344", "918273", "112233", "774455",
        "512", "8899", "4100", "991188", "882277", "773366", "334455", "833397", "2,140", "2140", "₹",
    ):
        assert secret not in raw_all, f"leaked {secret!r} from 0.3.0 backfill"

    # Holding rows say plain "Changed a holding" / "Removed a holding" / "Changed holdings" with stock name
    holdings = [r for r in maya_rows if r["kind"].startswith("tradeloft.holding.")]
    assert holdings
    assert {r["summary"] for r in holdings} <= {"Changed a holding", "Removed a holding", "Changed holdings"}
    assert {"Tejora Defence Systems", "Bitcoin", "Suvarna Point Finance", "Portfolio"} <= {r["title"] for r in holdings}

    # Pre-0.3.1 keys carry honest empty actor and stay private to their own account
    maya_keys = [r for r in maya_rows if r["kind"] == "tradeloft.key.created"]
    priya_keys = [r for r in priya_rows if r["kind"] == "tradeloft.key.created"]
    assert {r["title"] for r in maya_keys} == {"claude", "reader"}
    assert {r["title"] for r in priya_keys} == {"priya-bot"}
    assert all(r["actor"] == {"type": "", "name": "", "via": ""} for r in maya_keys + priya_keys)

    # Undo of list rename shows old title ("Temp List") again
    list_rows = [r for r in maya_rows if r["object"] == f"list:{was['ids']['lst2']}"]
    assert [r["title"] for r in list_rows] == ["Temp List", "Temp Renamed", "Temp List"]

    # Opening twice adds nothing
    before = list(maya_rows)
    changes.fill(old["app"].state.db)
    assert get_changes(old["client"], old["tokens"]["maya_read"]) == before


def test_old_db_roundtrip_with_real_old_code(tmp_path, clock, was):
    """0.3.0 DB -> 0.3.1 writes -> real _old/tradeloft opens and writes -> 0.3.1 reads, integrity ok."""
    if not OLD_CODE.is_dir():
        pytest.skip("_old/tradeloft is not present in this environment")
    clock.t = was["at"]
    data_dir = tmp_path / "rt"
    data_dir.mkdir()
    shutil.copy2(OLD_DB, data_dir / "tradeloft.sqlite")

    app1 = create_app(Settings(data=data_dir, tz="Asia/Kolkata", registration="open", ai=False, run_background=False, offline=True))
    loft1 = app1.state.loft
    maya = Actor("Maya", "web", "me")
    p_new = loft1.write_page(maya, "Written by new code", "Clean body", stocks=["TEJORA"])
    loft1.portfolio.record(maya, "TAMRA", "buy", 555, 412.5, "2026-06-15")
    loft1.new_collection(maya, "New shelf")
    app1.state.db.conn().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    app1.state.db.conn().close()

    # Run untouched 0.3.0 against the upgraded database
    script = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from pathlib import Path; "
        "from tradeloft_server.app import create_app; "
        "from tradeloft_server.config import Settings; "
        "from tradeloft_server.db import Actor; "
        "app = create_app(Settings(data=Path(sys.argv[2]), registration='open', ai=False, run_background=False, offline=True)); "
        "L = app.state.loft; "
        "assert any(p['title'] == 'Written by new code' for p in L.pages()); "
        "assert any(c['name'] == 'New shelf' for c in L.collections()); "
        "assert L.portfolio.one('NSE:TAMRA')['quantity'] == 555; "
        "m = Actor('Maya', 'web'); "
        "L.write_page(m, 'Written during rollback', 'Body from 0.3.0', stocks=['KAVSHIP']); "
        "L.portfolio.record(m, 'KAVSHIP', 'buy', 8192, 3456.75, '2026-06-15', note='secret 654321'); "
        "L.watches.alert(None, 'Rollback alert 987654', 'Body 111222', 'NSE:KAVSHIP', 'rb|1', kind='price', level='today'); "
        "app.state.auth.issue(1, 'key', 'rollback-key', 'read'); "
        "app.state.db.conn().execute('PRAGMA wal_checkpoint(TRUNCATE)'); "
        "app.state.db.conn().close(); "
        "print('OLD_OK')"
    )
    env_sub = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    res = subprocess.run([sys.executable, "-c", script, str(OLD_CODE), str(data_dir)], capture_output=True, text=True, env=env_sub, check=False)
    assert res.returncode == 0 and "OLD_OK" in res.stdout, (res.stdout, res.stderr)

    # Re-open with 0.3.1 twice: rollback writes appear once, integrity ok, schema_version still 1, zero leaked numbers
    c = sqlite3.connect(data_dir / "tradeloft.sqlite")
    assert c.execute("SELECT version FROM schema_version").fetchall() == [(1,)]
    assert c.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    c.close()

    app2 = create_app(Settings(data=data_dir, tz="Asia/Kolkata", registration="open", ai=False, run_background=False, offline=True))
    first = changes.listing(app2.state.db, 1, changes.make_span("Asia/Kolkata"), limit=200)["changes"]
    changes.fill(app2.state.db)
    second = changes.listing(app2.state.db, 1, changes.make_span("Asia/Kolkata"), limit=200)["changes"]
    assert first == second
    titles = {(r["kind"], r["title"]) for r in first}
    assert ("tradeloft.page.created", "Written by new code") in titles
    assert ("tradeloft.page.created", "Written during rollback") in titles
    assert ("tradeloft.holding.updated", "Kaveri Shipworks") in titles
    assert ("tradeloft.alert.created", "Kaveri Shipworks") in titles
    assert ("tradeloft.key.created", "rollback-key") in titles
    assert app2.state.loft.page(p_new["id"])["title"] == "Written by new code"
    raw = json.dumps(first)
    for num in ("8192", "3456", "654321", "987654", "111222", "555"):
        assert num not in raw, f"leaked {num!r} after rollback"


# ------------------------------------------------------------ privacy: numbers everywhere


def test_privacy_numbers_everywhere_never_leak(env):
    """Put distinctive numbers and currency amounts everywhere and verify NONE appear in ANY `changes` answer."""
    c, tok_m, tok_f, tok_r = env["client"], env["tokens"]["maya"], env["tokens"]["full"], env["tokens"]["read"]
    loft, agents = env["app"].state.loft, env["app"].state.agents
    maya = Actor("Maya", "web", "me")

    # 1. Portfolio trades, coins, holdings, edits, removals, drop, bulk import, undo
    c.post(f"{API}/portfolio/trades", json={"stock": "TEJORA", "side": "buy", "quantity": 7391, "price": 4812.5, "date": "2026-06-15", "charges": 419, "note": "paid 551122 for 7391"}, headers=auth(tok_m))
    c.post(f"{API}/portfolio/trades", json={"stock": "TEJORA", "side": "sell", "quantity": 1234, "price": 5123.75, "date": "2026-06-16", "charges": 217, "note": "sold 1234 got 6322707"}, headers=auth(tok_m))
    c.post(f"{API}/portfolio/trades", json={"stock": "BTC", "side": "buy", "quantity": 0.0086, "total": 104473, "currency": "INR", "date": "2026-06-17", "note": "btc 104473"}, headers=auth(tok_f))
    c.put(f"{API}/portfolio/holdings", json={"stock": "SUVARNA", "quantity": 613, "average_price": 2461.25, "note": "demat 773366"}, headers=auth(tok_m))
    tid = c.get(f"{API}/portfolio/trades?stock=TEJORA", headers=auth(tok_m)).json()["trades"][0]["n"]
    tid2 = c.patch(f"{API}/portfolio/trades/{tid}", json={"quantity": 2345, "price": 4999.25, "note": "fix 884455"}, headers=auth(tok_m)).json()["trade"]["n"]
    c.delete(f"{API}/portfolio/trades/{tid2}", headers=auth(tok_m))
    c.delete(f"{API}/portfolio/holdings/SUVARNA", headers=auth(tok_m))
    # Undo dropping SUVARNA
    last_act = c.get(f"{API}/activity?limit=1", headers=auth(tok_m)).json()["activity"][0]["id"]
    c.post(f"{API}/activity/{last_act}/undo", headers=auth(tok_m))
    c.post(f"{API}/portfolio/import", json={"text": "KAVSHIP 427 1951.75\nTAMRA 319 405.50", "save": True}, headers=auth(tok_m))

    # 2. Pages with numbers in title, body, facts, edit note (plus brief with portfolio value in body)
    p = c.post(f"{API}/pages", json={
        "title": "Bought 661122 shares of Tejora at ₹4,812.50 worth $99,887",
        "body": "Paid 35569187 for 7391 shares.",
        "kind": "report",
        "stocks": ["TEJORA"],
    }, headers=auth(tok_m)).json()["page"]
    c.patch(f"{API}/pages/{p['id']}", json={"title": "Now 772233 shares at €8,888", "note": "changed 112233"}, headers=auth(tok_m))
    c.delete(f"{API}/pages/{p['id']}", headers=auth(tok_m))
    Engine(loft, env["app"].state.picks, agents).write_note("morning")

    # 3. Collections, comparisons, decisions, evidence, watches, alerts, tasks, lists, keys with numbers everywhere
    col = c.post(f"{API}/collections", json={"name": "Portfolio ₹847,291", "about": "Worth 998877"}, headers=auth(tok_m)).json()["collection"]
    c.patch(f"{API}/collections/{col['id']}", json={"name": "Holdings 858585"}, headers=auth(tok_m))
    cmp_ = c.post(f"{API}/comparisons", json={
        "stocks": ["TEJORA", "KAVSHIP"], "name": "512 TEJORA vs 613 KAVSHIP",
        "question": "Worth 443322?", "verdict": "Keep 332211 at 4812.50",
    }, headers=auth(tok_f)).json()["comparison"]
    c.post(f"{API}/comparisons/{cmp_['id']}/keep", headers=auth(tok_m))
    dec = c.post(f"{API}/decisions", json={
        "stock": "TEJORA", "call": "buy", "reason": "Paid 4812.50 for 7391 shares total 35569187",
        "sure": 87, "wrong_if": "Below 3987", "review_on": "2099-01-01",
    }, headers=auth(tok_m)).json()["decision"]
    c.post(f"{API}/decisions/{dec['n']}/lesson", json={"text": "Spent 221199 on 7391 shares"}, headers=auth(tok_m))
    c.post(f"{API}/ducks", json={"stock": "TEJORA", "text": "Hold 7391 shares above 4777", "side": "for"}, headers=auth(tok_m))
    w = c.post(f"{API}/watches", json={"kind": "price", "targets": ["TEJORA"], "rule": {"op": "below", "value": 4419}, "name": "Sell 7391 TEJORA at 4419"}, headers=auth(tok_m)).json()["watch"]
    c.post(f"{API}/watches", json={"kind": "price", "targets": ["KAVSHIP"], "rule": {"op": "below", "value": 4321}}, headers=auth(tok_m))
    loft.watches.alert(loft.db.one("SELECT * FROM watches WHERE id=?", (w["id"],)), "TEJORA is below 4419 for 7391", "Now 4390 worth 32446490", "NSE:TEJORA", "p|sec|1")
    t = c.post(f"{API}/tasks", json={"prompt": "Analyze my 7391 shares paid 4812.50 total 35569187", "stocks": ["TEJORA"]}, headers=auth(tok_m)).json()["task"]
    agents.note(Actor("claude", "mcp", "agent"), t["id"], "Checking 665544")
    c.post(f"{API}/tasks/{t['id']}/finish", json={"summary": "Your 7391 shares are worth 36111222 today"}, headers=auth(tok_f))
    lst = c.post(f"{API}/lists", json={"name": "My 918273 portfolio"}, headers=auth(tok_m)).json()["list"]
    c.post(f"{API}/follow", json={"stocks": ["TEJORA"], "list": lst["id"], "note": "Bought at 4654"}, headers=auth(tok_m))
    k = c.post(f"{API}/keys", json={"name": "bot-135791", "scope": "read"}, headers=auth(tok_m)).json()["key"]
    c.delete(f"{API}/keys/{k['id']}", headers=auth(tok_m))
    # Also test undo of page rename where old title had numbers
    p_clean = loft.write_page(maya, "Clean thesis", "No numbers")
    loft.edit_page(maya, p_clean["id"], title="Secret 909090 title")
    act_pe = loft.db.val("SELECT id FROM activity WHERE action='page.edit' ORDER BY id DESC LIMIT 1")
    loft.undo(maya, act_pe)

    # Collect EVERY answer of `changes`: REST (all + every kind filter), MCP (read + full), and raw DB
    rest_all = get_changes(c, tok_r, "limit=200")
    assert len(rest_all) >= 25
    blobs = [json.dumps(rest_all)]
    for kind in ("page", "collection", "comparison", "decision", "evidence", "holding", "task", "alert", "watch", "list", "key"):
        blobs.append(json.dumps(get_changes(c, tok_r, f"kinds={kind}&limit=200")))
    for scope_tok in (tok_r, tok_f):
        is_err, got = tool(c, scope_tok, "changes", limit=200)
        assert not is_err
        blobs.append(json.dumps(got))
    blobs.append(json.dumps(env["app"].state.db.q("SELECT kind, object, title, summary FROM changes")))
    joined = "\n".join(blobs)

    planted = [
        "7391", "7,391", "4812", "4,812", "419", "551122", "1234", "5123", "217", "6322707",
        "0.0086", "104473", "1,04,473", "613", "2461", "773366", "2345", "4999", "884455",
        "427", "1951", "319", "405.5", "661122", "99,887", "99887", "35569187", "772233", "8,888",
        "112233", "847,291", "847291", "998877", "858585", "512", "443322", "332211", "3987",
        "221199", "4777", "4419", "4321", "4390", "32446490", "665544", "36111222", "918273",
        "4654", "135791", "909090", "₹", "$", "€", "£", "¥",
    ]
    for secret in planted:
        assert secret not in joined, f"PRIVACY BREACH: {secret!r} leaked into changes!"

    # Nothing in kind or summary may ever look like an order, and no summary/title may carry typed digits
    for row in rest_all:
        assert not ORDER_WORDS.search(row["kind"]), row
        assert not ORDER_WORDS.search(row["summary"]), row
        assert not re.search(r"[\d₹$€£¥]", row["summary"]), row
        if row["kind"].startswith("tradeloft.holding."):
            assert row["summary"] in ("Changed a holding", "Removed a holding", "Changed holdings", "Restored a holding"), row
            assert row["title"] in ("Tejora Defence Systems", "Bitcoin", "Suvarna Point Finance", "Portfolio"), row
        if not row["kind"].startswith(("tradeloft.holding.", "tradeloft.decision.", "tradeloft.evidence.", "tradeloft.task.", "tradeloft.alert.", "tradeloft.list.")):
            assert not re.search(r"[\d₹$€£¥]", row["title"]), row


# ------------------------------------------------------------ lifecycle, undo, no-ops


def test_lifecycle_undo_rename_and_no_ops(env):
    c, tok_m, tok_f = env["client"], env["tokens"]["maya"], env["tokens"]["full"]
    loft, agents = env["app"].state.loft, env["app"].state.agents

    p = c.post(f"{API}/pages", json={"title": "Alpha", "body": "First"}, headers=auth(tok_m)).json()["page"]
    c.patch(f"{API}/pages/{p['id']}", json={"title": "Beta"}, headers=auth(tok_m))
    act = c.get(f"{API}/activity?limit=1", headers=auth(tok_m)).json()["activity"][0]["id"]
    c.post(f"{API}/activity/{act}/undo", headers=auth(tok_m))
    page_rows = [r for r in get_changes(c, tok_m, "kinds=page") if r["object"] == f"page:{p['id']}"]
    assert [(r["kind"], r["title"], r["summary"]) for r in page_rows] == [
        ("tradeloft.page.updated", "Alpha", "Undid a change"),
        ("tradeloft.page.updated", "Beta", "Updated"),
        ("tradeloft.page.created", "Alpha", "Created"),
    ]

    # Task lifecycle: claim, beat, note, release leave NO change; add, finish, fail, cancel DO
    t1 = c.post(f"{API}/tasks", json={"prompt": "Look at Tejora orders", "stocks": ["TEJORA"]}, headers=auth(tok_m)).json()["task"]
    before = len(get_changes(c, tok_m))
    agents.claim("Desk", ["claude"])
    agents.beat(t1["id"])
    agents.note(Actor("claude", "mcp", "agent"), t1["id"], "Working")
    agents.release(Actor("claude", "mcp", "agent"), t1["id"], "Paused")
    agents.claim("Desk", ["claude"])
    assert len(get_changes(c, tok_m)) == before
    c.post(f"{API}/tasks/{t1['id']}/finish", json={"summary": "Done", "failed": True}, headers=auth(tok_f))
    task_rows = [r for r in get_changes(c, tok_m, "kinds=task") if r["object"] == f"task:{t1['id']}"]
    assert [(r["kind"], r["title"], r["summary"]) for r in task_rows] == [
        ("tradeloft.task.failed", "Tejora Defence Systems", "Failed"),
        ("tradeloft.task.created", "Tejora Defence Systems", "Queued a task"),
    ]

    # No-op edits leave NO line
    col = c.post(f"{API}/collections", json={"name": "Defence"}, headers=auth(tok_m)).json()["collection"]
    c.post(f"{API}/collections/{col['id']}/items", json={"kind": "page", "ref": str(p["id"])}, headers=auth(tok_m))
    cmp_ = c.post(f"{API}/comparisons", json={"stocks": ["TEJORA", "KAVSHIP"], "name": "Pair"}, headers=auth(tok_m)).json()["comparison"]
    w = c.post(f"{API}/watches", json={"kind": "move", "targets": ["TEJORA"], "rule": {"pct": 4}, "name": "Big move"}, headers=auth(tok_m)).json()["watch"]
    loft.watches.alert(None, "Once", "Body", "NSE:TEJORA", "dup|key", kind="news", level="today")
    before = get_changes(c, tok_m)
    c.patch(f"{API}/pages/{p['id']}", json={"title": "Alpha"}, headers=auth(tok_m))
    c.patch(f"{API}/collections/{col['id']}", json={"name": "Defence"}, headers=auth(tok_m))
    c.post(f"{API}/collections/{col['id']}/items", json={"kind": "page", "ref": str(p["id"])}, headers=auth(tok_m))
    c.post(f"{API}/comparisons/{cmp_['id']}/keep", headers=auth(tok_m))  # already kept
    c.patch(f"{API}/watches/{w['id']}", json={"name": "Big move"}, headers=auth(tok_m))
    c.post(f"{API}/tasks/{t1['id']}/cancel", headers=auth(tok_m))  # already failed
    c.post(f"{API}/alerts/read", json={}, headers=auth(tok_m))  # reading alerts is not a change
    loft.watches.alert(None, "Once", "Body", "NSE:TEJORA", "dup|key", kind="news", level="today")  # duplicate key
    c.post(f"{API}/auth/login", json={"email": "maya@example.com", "password": "strong-password-1"}, headers={"X-Tradeloft": "1"})
    assert get_changes(c, tok_m) == before


# ------------------------------------------------------------ visibility & auth


def test_visibility_and_auth(env):
    c = env["client"]
    tok_m, tok_f, tok_r = env["tokens"]["maya"], env["tokens"]["full"], env["tokens"]["read"]
    tok_p, tok_pf = env["tokens"]["priya"], env["tokens"]["priya_full"]

    # Strangers get 401 even with bad time parameters (fresh client without session cookies)
    anon = TestClient(env["app"])
    assert anon.get(f"{API}/changes").status_code == 401
    assert anon.get(f"{API}/changes?from=someday maybe").status_code == 401
    assert anon.get(f"{API}/pages?from=someday maybe").status_code == 401
    assert anon.post("/mcp", json={}).status_code == 401

    # Maya creates a page and a private key; Priya creates a private key
    c.post(f"{API}/pages", json={"title": "Shared note", "body": "Hi"}, headers=auth(tok_m))
    km = c.post(f"{API}/keys", json={"name": "maya-secret-key", "scope": "read"}, headers=auth(tok_m)).json()["key"]
    kp = c.post(f"{API}/keys", json={"name": "priya-secret-key", "scope": "read"}, headers=auth(tok_p)).json()["key"]
    c.delete(f"{API}/keys/{km['id']}", headers=auth(tok_m))

    # Shared loft page is visible to all; each account's keys are NEVER visible to the other account
    maya_text = json.dumps(get_changes(c, tok_r))
    priya_text = json.dumps(get_changes(c, tok_pf))
    assert "Shared note" in maya_text and "Shared note" in priya_text
    assert "maya-secret-key" in maya_text and "maya-secret-key" not in priya_text
    assert "priya-secret-key" in priya_text and "priya-secret-key" not in maya_text

    # Same over MCP for both read and full keys
    for tok, own, other in ((tok_r, "maya-secret-key", "priya-secret-key"), (tok_f, "maya-secret-key", "priya-secret-key"), (tok_pf, "priya-secret-key", "maya-secret-key")):
        is_err, got = tool(c, tok, "changes", limit=200)
        assert not is_err and set(got) == {"changes", "next_cursor"}
        txt = json.dumps(got)
        assert own in txt and other not in txt
        hello = rpc(c, tok, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        assert SENTENCE in hello["instructions"]


# ------------------------------------------------------------ ranges, kinds, actor, cursor, all lists


def test_ranges_kinds_actor_cursor_and_all_lists(env):
    c, clk = env["client"], env["clock"]
    tok_m, tok_f, tok_r = env["tokens"]["maya"], env["tokens"]["full"], env["tokens"]["read"]
    loft = env["app"].state.loft

    at = lambda *d: datetime(*d, tzinfo=IST).timestamp()  # noqa: E731
    clk.t = at(2026, 12, 25, 12, 0, 0)
    p_old = c.post(f"{API}/pages", json={"title": "Old page", "body": "x", "stocks": ["TEJORA"]}, headers=auth(tok_m)).json()["page"]
    col_old = c.post(f"{API}/collections", json={"name": "Old shelf"}, headers=auth(tok_m)).json()["collection"]
    cmp_old = c.post(f"{API}/comparisons", json={"stocks": ["TEJORA", "KAVSHIP"], "name": "Old pair"}, headers=auth(tok_m)).json()["comparison"]
    dec_old = c.post(f"{API}/decisions", json={"stock": "TEJORA", "call": "wait", "reason": "Waiting for dip", "review_on": "2099-01-01"}, headers=auth(tok_m)).json()["decision"]
    c.post(f"{API}/ducks", json={"stock": "TEJORA", "text": "Old evidence"}, headers=auth(tok_m))
    w_old = c.post(f"{API}/watches", json={"kind": "move", "targets": ["TEJORA"], "rule": {"pct": 5}, "name": "Old watch"}, headers=auth(tok_m)).json()["watch"]
    loft.watches.alert(None, "Old alert", "Body", "NSE:TEJORA", "a|old", kind="news", level="today")
    t_old = c.post(f"{API}/tasks", json={"prompt": "Old research task", "stocks": ["TEJORA"]}, headers=auth(tok_m)).json()["task"]
    c.post(f"{API}/lists", json={"name": "Old list"}, headers=auth(tok_m))
    c.post(f"{API}/portfolio/trades", json={"stock": "TEJORA", "side": "buy", "quantity": 10, "price": 100, "date": "2026-06-15"}, headers=auth(tok_m))
    loft.db.x("INSERT INTO news(key,kind,title,summary,url,source,region,at,got_at,words,event,lean,why,read_by) VALUES('n1','news','Old story','','https://example.com/1','Wire','in',?,?,'old story','',0,'','rules')", (clk.t, clk.t))
    loft.db.x("INSERT INTO news_links(n,target,how) VALUES((SELECT MAX(n) FROM news),'NSE:TEJORA','headline')")

    # Exact last second of yesterday (23:59:59.x IST)
    clk.t = at(2026, 12, 26, 23, 59, 59) + 0.2
    p_eve = c.post(f"{API}/pages", json={"title": "Eve page", "body": "y", "stocks": ["KAVSHIP"]}, headers=auth(tok_f)).json()["page"]
    c.post(f"{API}/collections", json={"name": "Eve shelf"}, headers=auth(tok_f))
    c.post(f"{API}/comparisons", json={"stocks": ["TEJORA", "SUVARNA"], "name": "Eve pair"}, headers=auth(tok_f))
    c.post(f"{API}/decisions", json={"stock": "KAVSHIP", "call": "hold", "reason": "Holding steady", "review_on": "2099-01-01"}, headers=auth(tok_f))
    c.post(f"{API}/ducks", json={"stock": "TEJORA", "text": "Eve evidence"}, headers=auth(tok_f))
    c.post(f"{API}/watches", json={"kind": "move", "targets": ["KAVSHIP"], "rule": {"pct": 6}, "name": "Eve watch"}, headers=auth(tok_f))
    loft.watches.alert(None, "Eve alert", "Body", "NSE:KAVSHIP", "a|eve", kind="trend", level="today")
    c.post(f"{API}/tasks", json={"prompt": "Eve research task", "stocks": ["KAVSHIP"]}, headers=auth(tok_f))
    c.post(f"{API}/lists", json={"name": "Eve list"}, headers=auth(tok_f))
    c.post(f"{API}/portfolio/trades", json={"stock": "KAVSHIP", "side": "buy", "quantity": 5, "price": 200, "date": "2026-06-16"}, headers=auth(tok_f))
    loft.db.x("INSERT INTO news(key,kind,title,summary,url,source,region,at,got_at,words,event,lean,why,read_by) VALUES('n2','news','Eve story','','https://example.com/2','Wire','in',?,?,'eve story','',0,'','rules')", (clk.t, clk.t))
    loft.db.x("INSERT INTO news_links(n,target,how) VALUES((SELECT MAX(n) FROM news),'NSE:TEJORA','headline')")

    # Today: update old records so by=updated differs from by=created
    clk.t = at(2026, 12, 27, 9, 0, 0)
    c.patch(f"{API}/pages/{p_old['id']}", json={"body": "updated"}, headers=auth(tok_m))
    c.patch(f"{API}/collections/{col_old['id']}", json={"about": "updated"}, headers=auth(tok_m))
    c.patch(f"{API}/comparisons/{cmp_old['id']}", json={"verdict": "updated"}, headers=auth(tok_m))
    c.post(f"{API}/decisions/{dec_old['n']}/lesson", json={"text": "Lesson today"}, headers=auth(tok_m))
    c.patch(f"{API}/watches/{w_old['id']}", json={"every_minutes": 30}, headers=auth(tok_m))
    c.post(f"{API}/tasks/{t_old['id']}/finish", json={"summary": "Finished today"}, headers=auth(tok_f))

    # Changes: ranges, exact end-of-to second, kinds whole-part matching, actor filter, cursor paging
    titles = lambda q: [r["title"] for r in get_changes(c, tok_r, q)]  # noqa: E731
    assert titles("from=yesterday&kinds=page.created") == ["Eve page"]
    assert titles("to=2026-12-26&kinds=page.created") == ["Eve page", "Old page"]
    assert titles("from=2026-12-26T23:59:59&to=2026-12-26T23:59:59&kinds=page.created") == ["Eve page"]
    assert titles("to=2026-12-26T23:59:58&kinds=page.created") == ["Old page"]
    assert titles("from=today&kinds=page.created") == []
    assert titles("from=today&kinds=page.updated") == ["Old page"]
    assert titles("kinds=pag") == [] and titles("kinds=page.upd") == []
    assert titles("kinds=tradeloft.page.created") == ["Eve page", "Old page"]
    assert len(titles("kinds=page.created,collection.created")) == 4
    assert titles("kinds=page.created&actor=me") == ["Old page"]
    assert titles("kinds=page.created&actor=CLAUDE") == ["Eve page"]
    assert titles("kinds=page.created&actor=agent") == ["Eve page"]
    assert all(r["actor"]["type"] == "app" for r in get_changes(c, tok_r, "actor=app"))

    # Cursor paging: no skips, no duplicates, null on last page
    all_pages = get_changes(c, tok_r, "kinds=page&limit=200")
    seen, cur = [], ""
    while cur is not None:
        r = c.get(f"{API}/changes", params={"kinds": "page", "limit": 2, **({"cursor": cur} if cur else {})}, headers=auth(tok_r)).json()
        seen += [x["id"] for x in r["changes"]]
        cur = r["next_cursor"]
    assert seen == [x["id"] for x in all_pages]

    # Empty fields preserved over MCP
    loft.db.x("UPDATE changes SET summary='' WHERE id=?", (all_pages[0]["id"],))
    is_err, mcp_one = tool(c, tok_r, "changes", kinds=["page"], limit=1)
    assert not is_err and set(mcp_one) == {"changes", "next_cursor"} and mcp_one["changes"][0]["summary"] == ""

    # Bad params -> 400 with helpful sentence
    for bad in ("from=someday maybe", "to=soon", "from=2026-12-27&to=2026-12-25", "cursor=bogus", "by=size"):
        r = c.get(f"{API}/changes?{bad}", headers=auth(tok_r))
        assert r.status_code == 400, bad
    assert "last 7 days" in c.get(f"{API}/changes?from=someday maybe", headers=auth(tok_r)).json()["detail"]
    is_err, err_txt = tool(c, tok_r, "changes", **{"from": "someday maybe"})
    assert is_err and "last 7 days" in err_txt

    # Every REST list/search endpoint respects from/to/by
    assert [x["title"] for x in c.get(f"{API}/pages?from=yesterday", headers=auth(tok_r)).json()["pages"]] == ["Eve page"]
    assert [x["title"] for x in c.get(f"{API}/pages?from=today&by=updated", headers=auth(tok_r)).json()["pages"]] == ["Old page"]
    assert [x["name"] for x in c.get(f"{API}/collections?from=yesterday", headers=auth(tok_r)).json()["collections"]] == ["Eve shelf"]
    assert [x["name"] for x in c.get(f"{API}/collections?from=today&by=updated", headers=auth(tok_r)).json()["collections"]] == ["Old shelf"]
    assert [x["name"] for x in c.get(f"{API}/comparisons?from=yesterday", headers=auth(tok_r)).json()["comparisons"]] == ["Eve pair"]
    assert [x["name"] for x in c.get(f"{API}/comparisons?from=today&by=updated", headers=auth(tok_r)).json()["comparisons"]] == ["Old pair"]
    assert [x["name"] for x in c.get(f"{API}/watches?from=yesterday", headers=auth(tok_r)).json()["watches"]] == ["Eve watch"]
    assert [x["name"] for x in c.get(f"{API}/watches?from=today&by=updated", headers=auth(tok_r)).json()["watches"]] == ["Old watch"]
    assert [x["title"] for x in c.get(f"{API}/alerts?from=yesterday", headers=auth(tok_r)).json()["alerts"]] == ["Eve alert"]
    assert [x["prompt"] for x in c.get(f"{API}/tasks?from=yesterday", headers=auth(tok_r)).json()["tasks"]] == ["Eve research task"]
    assert [x["prompt"] for x in c.get(f"{API}/tasks?from=today&by=updated", headers=auth(tok_r)).json()["tasks"]] == ["Old research task"]
    assert len(c.get(f"{API}/activity?from=today", headers=auth(tok_r)).json()["activity"]) >= 5
    assert [x["symbol"] for x in c.get(f"{API}/decisions?from=yesterday", headers=auth(tok_r)).json()["decisions"]] == ["KAVSHIP"]
    assert [x["symbol"] for x in c.get(f"{API}/decisions?from=today&by=updated", headers=auth(tok_r)).json()["decisions"]] == ["TEJORA"]
    assert [x["text"] for x in c.get(f"{API}/ducks/NSE:TEJORA?from=yesterday", headers=auth(tok_r)).json()["ducks"]] == ["Eve evidence"]
    assert [x["name"] for x in c.get(f"{API}/lists?from=yesterday", headers=auth(tok_r)).json()["lists"]] == ["Eve list"]
    assert [x["symbol"] for x in c.get(f"{API}/portfolio/trades?from=yesterday", headers=auth(tok_r)).json()["trades"]] == ["KAVSHIP"]
    assert [x["title"] for x in c.get(f"{API}/news?from=yesterday", headers=auth(tok_r)).json()["news"]] == ["Eve story"]
    assert [x["title"] for x in c.get(f"{API}/search?q=page&from=yesterday", headers=auth(tok_r)).json()["pages"]] == ["Eve page"]
    assert c.get(f"{API}/pages?from=someday maybe", headers=auth(tok_r)).status_code == 400

    # Every MCP list/search tool respects from/to/by
    assert [x["title"] for x in tool(c, tok_r, "list_pages", **{"from": "yesterday"})[1]] == ["Eve page"]
    assert [x["title"] for x in tool(c, tok_r, "list_pages", **{"from": "today", "by": "updated"})[1]] == ["Old page"]
    assert [x["name"] for x in tool(c, tok_r, "list_collections", **{"from": "yesterday"})[1]] == ["Eve shelf"]
    assert [x["name"] for x in tool(c, tok_r, "list_comparisons", **{"from": "yesterday"})[1]] == ["Eve pair"]
    assert [x["name"] for x in tool(c, tok_r, "list_watches", **{"from": "yesterday"})[1]["watches"]] == ["Eve watch"]
    assert [x["title"] for x in tool(c, tok_r, "list_alerts", unread=False, **{"from": "yesterday"})[1]] == ["Eve alert"]
    assert [x["prompt"] for x in tool(c, tok_r, "list_tasks", status="", **{"from": "yesterday"})[1]] == ["Eve research task"]
    assert len(tool(c, tok_r, "recent_activity", **{"from": "today"})[1]) >= 5
    assert [x["symbol"] for x in tool(c, tok_r, "decisions", **{"from": "yesterday"})[1]] == ["KAVSHIP"]
    assert [x["text"] for x in tool(c, tok_r, "evidence", stock="TEJORA", **{"from": "yesterday"})[1]] == ["Eve evidence"]
    assert [x["symbol"] for x in tool(c, tok_r, "portfolio_trades", **{"from": "yesterday"})[1]] == ["KAVSHIP"]
    assert [x["title"] for x in tool(c, tok_r, "news", about="TEJORA", **{"from": "yesterday"})[1]] == ["Eve story"]
    assert p_eve["id"] > p_old["id"]


# ------------------------------------------------------------ 30-day tombstones


def test_tombstones_stay_30_days_then_vanish(env):
    c, clk, tok_m, tok_r = env["client"], env["clock"], env["tokens"]["maya"], env["tokens"]["read"]
    loft = env["app"].state.loft
    eng = Engine(loft, env["app"].state.picks, env["app"].state.agents)

    p_gone = c.post(f"{API}/pages", json={"title": "Gone page", "body": "x"}, headers=auth(tok_m)).json()["page"]
    p_back = c.post(f"{API}/pages", json={"title": "Restored page", "body": "x"}, headers=auth(tok_m)).json()["page"]
    k_gone = c.post(f"{API}/keys", json={"name": "ephemeral", "scope": "read"}, headers=auth(tok_m)).json()["key"]
    c.post(f"{API}/portfolio/trades", json={"stock": "TAMRA", "side": "buy", "quantity": 10, "price": 400, "date": "2026-06-15"}, headers=auth(tok_m))
    loft.watches.alert(None, "Old read alert", "Body", "NSE:SUVARNA", "al|old", kind="news", level="today")
    c.post(f"{API}/alerts/read", json={}, headers=auth(tok_m))

    # Delete page, key, holding; delete & undo second page
    c.delete(f"{API}/pages/{p_gone['id']}", headers=auth(tok_m))
    c.delete(f"{API}/pages/{p_back['id']}", headers=auth(tok_m))
    act_del = c.get(f"{API}/activity?limit=1", headers=auth(tok_m)).json()["activity"][0]["id"]
    c.post(f"{API}/activity/{act_del}/undo", headers=auth(tok_m))
    c.delete(f"{API}/keys/{k_gone['id']}", headers=auth(tok_m))
    c.delete(f"{API}/portfolio/holdings/TAMRA", headers=auth(tok_m))

    # Re-add TAMRA at day 20: its NEW line must survive after day 31 while pre-drop lines expire
    clk.t += 20 * DAY
    c.post(f"{API}/portfolio/trades", json={"stock": "TAMRA", "side": "buy", "quantity": 5, "price": 410, "date": "2026-06-16"}, headers=auth(tok_m))

    # Day 29: deleted page, key, and pre-drop TAMRA still visible
    clk.t += 9 * DAY
    changes.prune(loft.db)
    objs_29 = {r["object"] for r in get_changes(c, tok_r)}
    assert {f"page:{p_gone['id']}", f"page:{p_back['id']}", f"key:{k_gone['id']}", "holding:NSE:TAMRA"} <= objs_29

    # Day 31: expired deletions (and their earlier rows) are hidden EVEN BEFORE prune runs
    clk.t += 2 * DAY
    rows_31 = get_changes(c, tok_r)
    objs_31 = {r["object"] for r in rows_31}
    assert f"page:{p_gone['id']}" not in objs_31
    assert f"key:{k_gone['id']}" not in objs_31
    back_31 = [r["kind"] for r in rows_31 if r["object"] == f"page:{p_back['id']}"]
    assert back_31 == ["tradeloft.page.restored", "tradeloft.page.deleted", "tradeloft.page.created"]
    tamra_31 = [r for r in rows_31 if r["object"] == "holding:NSE:TAMRA"]
    assert len(tamra_31) == 1 and tamra_31[0]["kind"] == "tradeloft.holding.updated"

    # Prune removes them from the DB, and fill() does not bring them back
    assert changes.prune(loft.db) > 0
    changes.fill(loft.db)
    left = loft.db.q("SELECT object, kind FROM changes")
    assert all(r["object"] not in (f"page:{p_gone['id']}", f"key:{k_gone['id']}") for r in left)
    assert [r["kind"] for r in left if r["object"] == f"page:{p_back['id']}"] == [
        "tradeloft.page.created", "tradeloft.page.deleted", "tradeloft.page.restored",
    ]

    # Alert older than 120d is cleared by tidy(), stays 30d as alert.deleted, then pruned
    clk.t += 95 * DAY
    eng.tidy()
    assert any(r["kind"] == "tradeloft.alert.deleted" and r["title"] == "Suvarna Point Finance" for r in get_changes(c, tok_r))
    clk.t += 31 * DAY
    eng.tidy()
    assert not any(r["kind"] == "tradeloft.alert.deleted" for r in get_changes(c, tok_r))


def test_old_0_3_0_deletions_expire_after_30_days(old, was):
    # p_del was deleted at was["at"] - 3 days, so +26d is 29d after deletion and +28d is 31d after deletion
    db = old["app"].state.db
    tok = old["tokens"]["maya_read"]
    old["clock"].t += 26 * DAY
    changes.prune(db)
    assert f"page:{was['ids']['p_del']}" in {r["object"] for r in get_changes(old["client"], tok)}
    old["clock"].t += 2 * DAY
    assert f"page:{was['ids']['p_del']}" not in {r["object"] for r in get_changes(old["client"], tok)}
    changes.prune(db)
    changes.fill(db)
    assert f"page:{was['ids']['p_del']}" not in {r["object"] for r in get_changes(old["client"], tok)}


# ------------------------------------------------------------ atomicity & DB.after


def test_all_or_nothing_transaction_and_events_after_commit(env, monkeypatch):
    c, tok_m, tok_f = env["client"], env["tokens"]["maya"], env["tokens"]["full"]
    loft, agents, db = env["app"].state.loft, env["app"].state.agents, env["app"].state.db

    p = c.post(f"{API}/pages", json={"title": "Base", "body": "x"}, headers=auth(tok_m)).json()["page"]
    col = c.post(f"{API}/collections", json={"name": "Shelf"}, headers=auth(tok_m)).json()["collection"]
    cmp_ = c.post(f"{API}/comparisons", json={"stocks": ["TEJORA", "KAVSHIP"], "name": "Pair"}, headers=auth(tok_f)).json()["comparison"]
    dec = c.post(f"{API}/decisions", json={"stock": "TEJORA", "call": "wait", "reason": "Wait for results", "review_on": "2099-01-01"}, headers=auth(tok_m)).json()["decision"]
    dk = c.post(f"{API}/ducks", json={"stock": "TEJORA", "text": "Good margins"}, headers=auth(tok_m)).json()["duck"]
    w = c.post(f"{API}/watches", json={"kind": "move", "targets": ["TEJORA"], "rule": {"pct": 4}, "name": "Watch"}, headers=auth(tok_m)).json()["watch"]
    tk = c.post(f"{API}/tasks", json={"prompt": "Check Tejora margins", "stocks": ["TEJORA"]}, headers=auth(tok_m)).json()["task"]
    lst = c.post(f"{API}/lists", json={"name": "Extra"}, headers=auth(tok_m)).json()["list"]
    c.post(f"{API}/portfolio/trades", json={"stock": "TEJORA", "side": "buy", "quantity": 10, "price": 4000, "date": "2026-06-15"}, headers=auth(tok_m))
    k_id = c.post(f"{API}/keys", json={"name": "temp-key", "scope": "read"}, headers=auth(tok_m)).json()["key"]["id"]
    act_id = c.get(f"{API}/activity?limit=1", headers=auth(tok_m)).json()["activity"][0]["id"]

    tables = ("pages", "collections", "comparisons", "decisions", "ducks", "watches", "alerts", "tasks", "lists", "trades", "activity", "changes", "tokens")
    snap = lambda: {t: db.q(f"SELECT * FROM {t}") for t in tables}  # noqa: E731
    before, real_record, published = snap(), changes.record, []

    def broken(*a: Any, **k: Any) -> int:
        real_record(*a, **k)
        raise Unavailable("disk full")

    monkeypatch.setattr(changes, "record", broken)
    monkeypatch.setattr(loft.bus, "publish", published.append)

    for method, path, body in (
        ("POST", "/pages", {"title": "Fail", "body": "x"}),
        ("PATCH", f"/pages/{p['id']}", {"title": "Fail"}),
        ("DELETE", f"/pages/{p['id']}", None),
        ("POST", "/collections", {"name": "Fail"}),
        ("PATCH", f"/collections/{col['id']}", {"name": "Fail"}),
        ("POST", f"/collections/{col['id']}/items", {"kind": "page", "ref": str(p["id"])}),
        ("POST", "/comparisons", {"stocks": ["TEJORA", "KAVSHIP"], "name": "Fail"}),
        ("POST", f"/comparisons/{cmp_['id']}/keep", {}),
        ("POST", "/decisions", {"stock": "TEJORA", "call": "wait", "reason": "Failing transaction test"}),
        ("POST", f"/decisions/{dec['n']}/lesson", {"text": "Fail"}),
        ("POST", "/ducks", {"stock": "TEJORA", "text": "Fail duck"}),
        ("PATCH", f"/ducks/{dk['n']}", {"text": "Fail edit"}),
        ("POST", "/watches", {"kind": "move", "targets": ["TEJORA"], "rule": {"pct": 5}}),
        ("PATCH", f"/watches/{w['id']}", {"every_minutes": 30}),
        ("DELETE", f"/watches/{w['id']}", None),
        ("POST", "/tasks", {"prompt": "Failing task prompt"}),
        ("POST", f"/tasks/{tk['id']}/finish", {"summary": "Fail"}),
        ("POST", f"/tasks/{tk['id']}/cancel", {}),
        ("POST", "/lists", {"name": "Fail list"}),
        ("PATCH", f"/lists/{lst['id']}", {"name": "Fail list"}),
        ("DELETE", f"/lists/{lst['id']}", None),
        ("POST", "/follow", {"stocks": ["TAMRA"], "list": lst["id"]}),
        ("POST", "/portfolio/trades", {"stock": "TAMRA", "side": "buy", "quantity": 5, "price": 400, "date": "2026-06-15"}),
        ("PUT", "/portfolio/holdings", {"stock": "TAMRA", "quantity": 5, "average_price": 400}),
        ("DELETE", "/portfolio/holdings/TEJORA", None),
        ("POST", f"/activity/{act_id}/undo", {}),
        ("POST", "/keys", {"name": "fail-key"}),
        ("DELETE", f"/keys/{k_id}", None),
    ):
        r = c.request(method, API + path, json=body, headers=auth(tok_m))
        assert r.status_code == 503, (method, path, r.status_code, r.text)
        assert snap() == before, f"partial write on {method} {path}"

    with pytest.raises(Unavailable):
        loft.watches.alert(None, "Fail alert", "Body", "NSE:TEJORA", "al|fail", kind="news", level="today")
    assert snap() == before and published == []

    # On a normal write, bus.publish fires ONLY after COMMIT (never inside an open transaction)
    monkeypatch.undo()
    in_tx: list[bool] = []
    monkeypatch.setattr(loft.bus, "publish", lambda e: in_tx.append(db.conn().in_transaction))
    c.post(f"{API}/pages", json={"title": "Committed", "body": "ok"}, headers=auth(tok_m))
    c.post(f"{API}/portfolio/trades", json={"stock": "TAMRA", "side": "buy", "quantity": 2, "price": 400, "date": "2026-06-15"}, headers=auth(tok_m))
    act2 = c.get(f"{API}/activity?limit=1", headers=auth(tok_m)).json()["activity"][0]["id"]
    c.post(f"{API}/activity/{act2}/undo", headers=auth(tok_m))
    loft.watches.alert(None, "Committed alert", "Body", "NSE:TEJORA", "al|ok", kind="news", level="today")
    c.post(f"{API}/tasks/{tk['id']}/finish", json={"summary": "Committed"}, headers=auth(tok_f))
    assert len(in_tx) >= 5 and not any(in_tx)


def test_unknown_timezone_stops_start(tmp_path):
    with pytest.raises(ValueError, match="Unknown time zone"):
        create_app(Settings(data=tmp_path / "tz", tz="Mars/Base", ai=False, run_background=False, offline=True))
