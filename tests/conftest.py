import json
import re

import pytest
from fastapi.testclient import TestClient

from tradeloft_server.db import Actor
from tradeloft_server.demo import EMAIL, PASSWORD, make

H = {"X-Tradeloft": "1"}
MAYA, BOT = Actor("Maya", "web"), Actor("Claude", "mcp")


@pytest.fixture(scope="session")
def app():
    """The demo market: invented companies, offline, one owner."""
    return make(background=False)


@pytest.fixture(scope="session")
def loft(app):
    return app.state.loft


@pytest.fixture(scope="session")
def client(app):
    with TestClient(app) as c:
        r = c.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD}, headers=H)
        assert r.status_code == 200, r.text
        yield c


@pytest.fixture(scope="session")
def keys(client):
    return {s: client.post("/api/v1/keys", json={"name": f"test {s}", "scope": s}, headers=H).json()["token"] for s in ("full", "read")}


@pytest.fixture(scope="session")
def mcp(client, keys):
    def call(method, params=None, scope="full"):
        r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                        headers={"Authorization": f"Bearer {keys[scope]}", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"})
        assert r.status_code == 200, r.text
        body = re.search(r"data: (.*)", r.text)
        return json.loads(body[1] if body else r.text)["result"]
    return call


def days(n, start="2024-01-01"):
    """n weekdays as ISO dates."""
    from datetime import date, timedelta
    d, out = date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def bars(closes, start="2024-01-01"):
    return [{"d": d, "o": c, "h": c * 1.006, "l": c * .994, "c": c, "v": 1000, "tr": c} for d, c in zip(days(len(closes), start), closes)]
