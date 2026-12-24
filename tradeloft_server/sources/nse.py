"""NSE's own public data service (mcp.nseindia.in, opened December 2026): live prices with a 1 to 3 minute delay and
five years of end-of-day data. It speaks MCP over HTTP and needs no key. Its terms allow personal, non-commercial use for
information; it isn't meant for trading decisions made in real time, and its data may not be used to train AI models."""

from __future__ import annotations

import csv
import io
import json
import threading
from typing import Any

from .net import Net, SourceError

LIVE = "https://mcp.nseindia.in/cmmkt/mcp"
DAILY = "https://mcp.nseindia.in/bhavcopy/cm/mcp"
FILES = "https://nsearchives.nseindia.com/content/"
HEAD = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


class McpCaller:
    """The few lines of MCP that reading needs: say hello once, then call tools."""

    def __init__(self, net: Net, url: str) -> None:
        self.net, self.url, self.session, self.n = net, url, "", 0
        self._lock = threading.Lock()

    def _rpc(self, method: str, params: dict[str, Any], note: bool = False) -> Any:
        self.n += 1
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params}
        if not note:
            body["id"] = self.n
        head = dict(HEAD, **({"Mcp-Session-Id": self.session} if self.session else {}))
        r = self.net.call("nse", "POST", self.url, json=body, headers=head)
        self.session = r.headers.get("mcp-session-id") or self.session
        text = r.text
        if "text/event-stream" in (r.headers.get("content-type") or ""):
            text = next((ln[5:] for ln in reversed(text.splitlines()) if ln.startswith("data:") and ('"result"' in ln or '"error"' in ln)), "")
        if note or not text.strip():
            return None
        doc = json.loads(text)
        if "error" in doc:
            raise SourceError(f"NSE: {str(doc['error'].get('message'))[:140]}")
        return doc.get("result")

    def hello(self) -> None:
        self.session = ""
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "tradeloft", "version": "0.1"}})
        try:
            self._rpc("notifications/initialized", {}, note=True)
        except SourceError:
            pass

    def tool(self, name: str, **args: Any) -> Any:
        with self._lock:
            if not self.session:
                self.hello()
            try:
                res = self._rpc("tools/call", {"name": name, "arguments": args})
            except SourceError as e:
                if "HTTP 4" not in str(e):
                    raise
                self.hello()                        # an old session: start again once
                res = self._rpc("tools/call", {"name": name, "arguments": args})
        text = "".join(c.get("text", "") for c in (res or {}).get("content", []) if c.get("type") == "text")
        if (res or {}).get("isError"):
            raise SourceError(f"NSE: {text[:140]}")
        try:
            return json.loads(text)
        except ValueError:
            return res.get("structuredContent") or text


class NSE:
    def __init__(self, net: Net) -> None:
        self.net, self.live, self.daily = net, McpCaller(net, LIVE), McpCaller(net, DAILY)

    def quote(self, symbol: str) -> dict[str, Any]:
        return self.live.tool("cm_get_stock_quote", symbol=symbol)

    def stocks(self, prefix: str = "") -> list[dict[str, Any]]:
        """Every equity whose symbol starts with `prefix`, with today's prices (at most 500 a call)."""
        d = self.live.tool("cm_get_equity_stocks", limit=500, symbolFilter=prefix)
        return d.get("stocks") or [] if isinstance(d, dict) else []

    def indices(self) -> list[dict[str, Any]]:
        d = self.live.tool("cm_get_live_indices")
        groups = (d.get("indices") or {}) if isinstance(d, dict) else {}
        return [x for g in (groups.values() if isinstance(groups, dict) else [groups]) for x in g]

    def daily_tool(self, name: str, **args: Any) -> Any:
        return self.daily.tool(name, **args)

    # ------------------------------------------------------------ published files

    def rows(self, path: str) -> list[dict[str, str]]:
        r = self.net.get("nse_files", FILES + path)
        return [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(io.StringIO(r.text))]

    def rss(self, name: str) -> str:
        return self.net.get("nse_files", FILES + f"RSS/{name}.xml").text
