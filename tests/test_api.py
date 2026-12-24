"""Doors: who gets in, what a key may do, and that nothing secret comes out."""
import re
from pathlib import Path

from fastapi.testclient import TestClient

from .conftest import H

WEB = Path(__file__).parent.parent / "tradeloft_server" / "web"
GETS = ["today", "lists", "market", "news", "guide", "providers", "feeds", "keys", "watches", "alerts", "pages", "comparisons", "collections", "decisions", "tasks", "activity", "status", "picks?lens=swing", "picks?lens=year",
        "picks/record", "ripple", "search?q=tej", "stocks/TEJORA", "stocks/TEJORA/chart?span=1Y", "stocks/TEJORA/chart?span=1D", "stocks/TEJORA/plan", "stocks/TEJORA/what-if?growth=15&exit_pe=25", "compare?stocks=TEJORA,LKSP", "quotes?ids=NSE:TEJORA"]


def test_strangers_get_nothing(app):
    c = TestClient(app)                          # no lifespan: the shared client already started it
    assert c.get("/api/v1/health").json()["ok"] is not False
    for p in GETS:
        assert c.get(f"/api/v1/{p}").status_code == 401, p
    assert c.post("/mcp", json={}).status_code == 401
    assert c.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "long-enough-1"}, headers=H).status_code == 403, "sign-up closes after the owner"


def test_every_screen_has_its_answer(client):
    bad = {p: client.get(f"/api/v1/{p}").status_code for p in GETS}
    assert not {p: s for p, s in bad.items() if s != 200}


def test_a_cookie_alone_cannot_write(client):
    assert client.post("/api/v1/pages", json={"title": "x", "body": "y"}).status_code == 403


def test_read_only_keys_read(client, keys):
    h = {"Authorization": f"Bearer {keys['read']}"}
    c = TestClient(client.app)
    assert c.get("/api/v1/stocks/TEJORA", headers=h).status_code == 200
    assert c.post("/api/v1/pages", json={"title": "x", "body": "y"}, headers=h).status_code == 403
    assert c.post("/api/v1/screen", json={"rules": {"trend": "up"}}, headers=h).status_code == 200
    assert c.put("/api/v1/providers/finnhub/key", json={"key": "abcdef123"}, headers={"Authorization": f"Bearer {keys['full']}"}).status_code == 403, "only a signed-in owner changes source keys"
    assert c.post("/api/v1/keys", json={"name": "child"}, headers={"Authorization": f"Bearer {keys['full']}"}).status_code == 403, "a key can't make more keys"


def test_source_keys_never_come_back(client):
    t = client.get("/api/v1/providers").text
    assert "made-up-key" not in t and "secret" not in t


def test_wrong_passwords_run_out(app):
    c = TestClient(app)                          # no lifespan: the shared client already started it
    s = [c.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-wrong-1"}, headers=H).status_code for _ in range(8)]
    assert s[0] == 401 and s[-1] == 429


def test_pages_load_nothing_from_outside(client):
    r = client.get("/app/")
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "unsafe-eval" not in csp and r.headers["x-content-type-options"] == "nosniff"
    for f in [*WEB.rglob("*.html"), *WEB.rglob("*.css"), *[x for x in WEB.rglob("*.js") if "vendor" not in x.parts]]:
        for u in re.findall(r"""(?:src|href)=["'](https?:[^"'$]+)|url\(["']?(https?:[^)"']+)|from ["'](https?:[^"']+)""", f.read_text()):
            u = next(x for x in u if x)
            assert "src" not in u and not u.endswith((".js", ".css", ".woff2")), f"{f.name} loads {u}"


def test_every_module_the_app_imports_exists():
    app = WEB / "app"
    for f in [x for x in app.rglob("*.js") if "vendor" not in x.parts]:
        for u in re.findall(r"""(?:from|import\()\s*["'](\.[^"']+)["']""", f.read_text()):
            assert (f.parent / u).resolve().is_file(), f"{f.name} imports {u}"
    for u in re.findall(r"""(?:src|href)="([^"#:]+)\"""", (app / "index.html").read_text()):
        assert (app / u).is_file() or u in ("./", "/"), u


def test_addresses_with_keys_never_reach_the_log(app):
    import logging
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
