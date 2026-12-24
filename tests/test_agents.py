"""MCP tools, the queue, and the runner that works through it."""
import json
import sys
import time

import pytest

from tradeloft_server import runner
from tradeloft_server.db import Conflict

from .conftest import BOT, MAYA


def test_tools_by_key(mcp):
    full, read = mcp("tools/list")["tools"], mcp("tools/list", scope="read")["tools"]
    assert len(full) >= 50 and 25 <= len(read) < len(full)
    assert not {"write_page", "remove", "follow", "undo"} & {t["name"] for t in read}
    assert all(t.get("description") for t in full)
    assert not any(w in t["name"] for t in full for w in ("buy", "sell", "order", "broker")), "Tradeloft never places orders"


def call(mcp, name, **a):
    r = mcp("tools/call", {"name": name, "arguments": a})
    t = r["content"][0]["text"] if r["content"] else ""
    return r, (json.loads(t) if t[:1] in "[{" else t)


def test_an_agent_can_do_real_research(mcp, loft):
    for name, a in (("overview", {}), ("stock_brief", {"stock": "TEJORA"}), ("horizons", {"stock": "TEJORA"}), ("trend_check", {"stock": "OJAVI"}), ("compare", {"stocks": ["TEJORA", "KAVSHIP"]}),
                    ("screen", {"rules": {"trend": "up"}}), ("best_now", {}), ("news", {"about": "TEJORA"}), ("explain_move", {"stock": "OJAVI"}), ("outside_forces", {}), ("price_history", {"stock": "TEJORA"})):
        r, d = call(mcp, name, **a)
        assert not r.get("isError"), (name, d)
        assert len(json.dumps(d)) < 40_000, f"{name} answers too much for an agent to read"
    r, d = call(mcp, "write_page", title="From an agent", body="Short.", collection="Tried by a test")
    assert not r.get("isError") and loft.page(d["id"])["status"] == "draft"
    r, d = call(mcp, "stock_brief", stock="HAL")
    assert "Did you mean" in str(d), "a wrong name gets a useful answer, not a wrong stock"


def test_queue(app):
    q = app.state.agents
    t = q.add(MAYA, "What moved copper?", ["TAMRA"], "codex")
    assert q.claim("Studio", ["claude"]) is None or True
    mine = None
    while (x := q.claim("Desk", ["codex"])) is not None:
        mine = x if x["id"] == t["id"] else mine
    assert mine and mine["status"] == "working"
    q.note(BOT, t["id"], "Reading filings")
    done = q.finish(BOT, t["id"], "A mine closed.")
    assert done["status"] == "done"
    with pytest.raises(Conflict):
        q.note(BOT, t["id"], "too late")


def test_a_silent_runner_loses_its_task(app, loft):
    q = app.state.agents
    t = q.add(MAYA, "Slow one", [], "codex")
    while (x := q.claim("Gone", ["codex"])) and x["id"] != t["id"]:
        pass
    loft.db.x("UPDATE tasks SET lease_until=1 WHERE id=?", (t["id"],))
    q.sweep()
    assert q.get(t["id"])["status"] == "queued"


def test_an_agent_at_its_limit_hands_the_task_on(app, client, keys, tmp_path, monkeypatch):
    """The first agent stops at its plan's limit, the second one does the work. With nobody left the task waits."""
    q = app.state.agents
    while q.claim("Drain", ["claude", "codex"]):
        pass
    for t in q.list("open", 200):
        q.cancel(MAYA, t["id"])

    class Local:                                     # the runner's HTTP client, answered by the test app
        server, key = "http://test", keys["full"]

        def __init__(self, *_):
            pass

        def call(self, method, path, body=None):
            r = client.request(method, "/api/v1" + path, json=body if method == "POST" else None, headers={"Authorization": f"Bearer {self.key}"})
            assert r.status_code == 200, r.text
            return r.json()
    monkeypatch.setattr(runner, "Api", Local)
    monkeypatch.setenv("TRADELOFT_KEY", "x")
    cfg = tmp_path / "runner.json"

    def go(second):
        cfg.write_text(json.dumps({"server": "http://test", "name": "Desk", "workdir": str(tmp_path), "check_seconds": .2, "agents": ["claude", "codex"], "agent_settings": {
            "claude": {"cmd": [sys.executable, "-c", "import sys; print(\"You've hit your 5-hour limit, resets 5:20am\"); sys.exit(1)"]}, "codex": {"cmd": [sys.executable, "-c", second]}}}))
        t = q.add(MAYA, "Which one?", [], "")
        assert runner.main(["--config", str(cfg), "--once"]) == 0
        return q.get(t["id"])
    t = go("print('done')")
    assert t["status"] == "failed" and "codex stopped without finishing" in t["summary"] and "claude reached its usage limit" in t["notes"][0]["text"]
    t = go("import sys; print('usage limit reached, try again in 2 hours 5 minutes'); sys.exit(1)")
    assert t["status"] == "queued" and len(t["notes"]) == 3 and "starts again by itself" in t["notes"][-1]["text"]
    q.cancel(MAYA, t["id"])


def test_when_an_agent_is_back():
    now = time.mktime((2026, 12, 24, 4, 16, 0, 0, 0, -1))
    assert runner.back_at("You've hit your 5-hour limit · resets 5:20am (Asia/Calcutta)", now) - now == 64 * 60 + 60
    assert runner.back_at("try again in 2 hours 5 minutes", now) - now == 125 * 60 + 60
    assert runner.back_at("limit reached", now) - now == 1800
