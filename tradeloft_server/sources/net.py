"""One polite HTTP client for every source: a pause per host, short retries, no secrets in errors, and a health
line per source (last answer, last error, calls today)."""

from __future__ import annotations

import ipaddress
import socket
import threading
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from .. import __version__
from ..db import DB
from ..vault import scrub

UA = f"Mozilla/5.0 (compatible; tradeloft/{__version__}; personal use)"
PAUSE = {"query1.finance.yahoo.com": 0.25, "query2.finance.yahoo.com": 0.25, "mcp.nseindia.in": 0.12, "news.google.com": 1.0,
         "nsearchives.nseindia.com": 1.0, "www.alphavantage.co": 1.2, "api.bseindia.com": 1.0, "api.twelvedata.com": 1.0}


class SourceError(Exception):
    """A source didn't answer, or answered with nothing usable. The text is safe to show."""


def public_host(host: str) -> bool:
    """False for this computer and private networks, so a feed can't be used to look around at home."""
    try:
        found = {ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(host, 443)}
    except (OSError, ValueError, UnicodeError):
        return False
    return bool(found) and all(ip.is_global for ip in found)


class Net:
    def __init__(self, db: DB | None, offline: bool = False, transport: httpx.BaseTransport | None = None) -> None:
        self.db, self.offline = db, offline and transport is None
        self.http = httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": UA, "Accept": "*/*"}, transport=transport,
                                 limits=httpx.Limits(max_connections=24, max_keepalive_connections=12))
        self._gate: dict[str, tuple[threading.Lock, list[float]]] = {}
        self._lock = threading.Lock()
        self.rest: dict[str, float] = {}            # host -> don't call before

    def _wait(self, host: str) -> None:
        with self._lock:
            lock, last = self._gate.setdefault(host, (threading.Lock(), [0.0]))
        with lock:
            gap = PAUSE.get(host, 0.1) - (time.monotonic() - last[0])
            if gap > 0:
                time.sleep(gap)
            last[0] = time.monotonic()

    def call(self, source: str, method: str, url: str, *, tries: int = 2, secrets: tuple[str, ...] = (), **kw: Any) -> httpx.Response:
        if self.offline:
            raise SourceError("This server is offline (demo or test).")
        host = urlsplit(url).hostname or ""
        if self.rest.get(host, 0) > time.time():
            raise SourceError(f"{source} asked us to slow down; trying again in a few minutes.")
        err = "no answer"
        for n in range(tries):
            self._wait(host)
            t = time.monotonic()
            try:
                r = self.http.request(method, url, **kw)
            except httpx.HTTPError as e:
                err = scrub(f"{type(e).__name__}: {e}"[:160], *secrets)
                time.sleep(0.6 * (n + 1))
                continue
            ms = (time.monotonic() - t) * 1000
            if r.status_code < 400:
                self.good(source, ms)
                return r
            err = f"HTTP {r.status_code}"
            if r.status_code == 429:
                self.rest[host] = time.time() + min(900, float(r.headers.get("retry-after") or 180) if (r.headers.get("retry-after") or "180").isdigit() else 180)
                break
            if r.status_code < 500:
                break
            time.sleep(0.8 * (n + 1))
        self.bad(source, err)
        raise SourceError(f"{source}: {err}")

    def get(self, source: str, url: str, **kw: Any) -> httpx.Response:
        return self.call(source, "GET", url, **kw)

    def page(self, source: str, url: str, most: int = 6 << 20) -> str:
        """A page somebody else chose the address of: no step of the way may lead to this computer or a private network."""
        if self.offline:
            raise SourceError("This server is offline (demo or test).")
        for _ in range(5):
            u = urlsplit(url)
            if u.scheme not in ("http", "https") or not public_host(u.hostname or ""):
                raise SourceError(f"{source}: that address isn't on the public internet")
            self._wait(u.hostname or "")
            t, got = time.monotonic(), b""
            try:
                with self.http.stream("GET", url, follow_redirects=False) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers.get("location") or "")
                        continue
                    if r.status_code >= 400:
                        self.bad(source, f"HTTP {r.status_code}")
                        raise SourceError(f"{source}: HTTP {r.status_code}")
                    for part in r.iter_bytes():
                        got += part
                        if len(got) > most:
                            raise SourceError(f"{source}: the answer is too big")
                    self.good(source, (time.monotonic() - t) * 1000)
                    return got.decode(r.encoding or "utf-8", "replace")
            except httpx.HTTPError as e:
                self.bad(source, type(e).__name__)
                raise SourceError(f"{source}: {type(e).__name__}") from e
        raise SourceError(f"{source}: too many redirects")

    def json(self, source: str, url: str, **kw: Any) -> Any:
        r = self.call(source, kw.pop("method", "GET"), url, **kw)
        try:
            return r.json()
        except ValueError as e:
            self.bad(source, "not JSON")
            raise SourceError(f"{source}: the answer wasn't JSON") from e

    # ------------------------------------------------------------ health

    def good(self, source: str, ms: float) -> None:
        self._mark(source, "ok_at=excluded.ok_at, ms=COALESCE(ms*0.8+excluded.ms*0.2, excluded.ms), error=''", ok_at=time.time(), ms=ms)

    def bad(self, source: str, error: str) -> None:
        self._mark(source, "error=excluded.error, error_at=excluded.error_at", error=error[:200], error_at=time.time())

    def _mark(self, source: str, sets: str, ok_at: float | None = None, ms: float | None = None, error: str = "", error_at: float | None = None) -> None:
        if self.db is None:
            return
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        try:
            self.db.x("INSERT INTO providers(id,ok_at,ms,error,error_at,day,calls) VALUES(?,?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET "
                      + sets + ", calls=CASE WHEN day=excluded.day THEN calls+1 ELSE 1 END, day=excluded.day",
                      (source, ok_at, ms, error, error_at, day))
        except Exception:  # noqa: BLE001  a busy database must never stop a price
            pass

    def close(self) -> None:
        self.http.close()
