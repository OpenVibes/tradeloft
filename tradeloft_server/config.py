"""Settings from environment variables. Generic defaults; personal values live only in the server's .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _on(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "on", "true", "yes")


@dataclass
class Settings:
    data: Path = Path("/data")                      # SQLite + secret.key
    bind: str = "0.0.0.0"
    port: int = 8720
    tz: str = "UTC"
    registration: str = "closed"
    session_days: int = 30
    ai: bool = True                                 # tag news and write short notes with the local Ollama
    ollama: str = "http://127.0.0.1:11434"
    model: str = "qwen3.5:9b"                       # labels headlines; never used for research
    universe: str = "nifty500"                      # which stocks Picks and the screener look at
    history: str = "10y"                            # how far back daily bars go for followed stocks
    lease_minutes: float = 20.0                     # a task a runner went quiet on goes back to the queue
    demo: bool = False
    run_background: bool = True
    offline: bool = False                           # tests and demo: never touch the network

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            data=Path(e("TRADELOFT_DATA", "/data")), bind=e("TRADELOFT_BIND", "0.0.0.0"),
            port=int(e("TRADELOFT_PORT", "8720")),
            tz=e("TRADELOFT_TZ", "UTC").strip() or "UTC",
            registration=e("TRADELOFT_REGISTRATION", "closed").strip().lower(),
            session_days=int(e("TRADELOFT_SESSION_DAYS", "30")), ai=_on("TRADELOFT_AI", "on"),
            ollama=e("TRADELOFT_OLLAMA", "http://127.0.0.1:11434").rstrip("/"),
            model=e("TRADELOFT_MODEL", "qwen3.5:9b"),
            universe=e("TRADELOFT_UNIVERSE", "nifty500").strip().lower(), history=e("TRADELOFT_HISTORY", "10y"),
            lease_minutes=float(e("TRADELOFT_LEASE_MINUTES", "20")), demo=_on("TRADELOFT_DEMO", "off"),
            offline=_on("TRADELOFT_OFFLINE", "off"),
        )
