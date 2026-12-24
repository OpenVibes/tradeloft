"""The local model, through Ollama on the same computer. Its one job is the label under a headline on screen (good, bad, and a
short reason) and in "bad news only" alerts. It never does research: questions go to Claude or Codex, and picks, comparisons
and everything agents are given use the fixed rules in news.py instead. Nothing leaves the machine."""

from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from .config import Settings

STORY = """You sort market news for one investor in India. Read this headline and summary and answer in JSON.
Headline: {title}
Summary: {summary}
About: {about}

JSON keys, in this order:
"event": one of results, order, rating, regulator, deal, money, people, pledge, rates, trade, trouble, price, other
"why": at most 14 plain words saying what happened, using only what the text says.
{way}
Use "unclear" for a job advert, a price page, a company's routine notice (trading window, meeting date), an unproven claim or only a question.
"big": true only for fraud, a default, a ban, a very large order or a move of 5% or more."""
GOOD = '"way": is that "good", "bad" or "unclear" for the owners of {first}?'
PRICE = '"way": does the text say the price of {first} goes "up" or "down", or is it "unclear"? Shares falling because {first} is dear means "up". If no price is given: less supply or more demand is "up", more supply or less demand is "down".'
RUPEE = '"way": what one US dollar costs in rupees: "up" when the rupee falls, slips or weakens, "down" when the rupee rises, recovers or strengthens, else "unclear".'
WAYS = {"good": 1, "up": 1, "bad": -1, "down": -1}


class AI:
    def __init__(self, st: Settings, client: httpx.Client | None = None) -> None:
        self.on, self.url, self.model = st.ai and not st.offline, st.ollama, st.model
        self.http = client or httpx.Client(timeout=120)
        self._seen: tuple[float, list[str]] = (0.0, [])

    def models(self) -> list[str]:
        if not self.on:
            return []
        if time.time() - self._seen[0] > 60:
            try:
                names = [m.get("name") or "" for m in self.http.get(f"{self.url}/api/tags", timeout=3).json().get("models", [])]
            except Exception:  # noqa: BLE001
                names = []
            self._seen = (time.time(), names)
        return self._seen[1]

    def ready(self) -> bool:
        return self.model in self.models()

    def status(self) -> dict[str, Any]:
        return {"on": self.on, "model": self.model, "ready": self.ready()}

    def _ask(self, prompt: str) -> str | None:
        try:
            r = self.http.post(f"{self.url}/api/generate", json={"model": self.model, "prompt": prompt, "stream": False, "think": False, "keep_alive": "30s", "format": "json",
                                                                 "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 120}})
            r.raise_for_status()
            return (r.json().get("response") or "").strip()
        except Exception:  # noqa: BLE001
            return None

    def read_story(self, title: str, summary: str, about: list[str], price: bool = False) -> dict[str, Any] | None:
        """`price`: the first thing it is about is a commodity or a currency, so good and bad mean its price going up and down."""
        first = about[0] if about else "the market"
        way = (RUPEE if "rupee" in first.lower() else PRICE if price else GOOD).format(first=first)
        text = self._ask(STORY.format(title=title, summary=summary[:500] or "(none)", about=", ".join(about) or "the market", way=way))
        if text is None:
            return None
        try:
            d = json.loads(text)
            lean = WAYS.get(str(d.get("way") or "").strip().lower(), 0) * (2 if d.get("big") is True else 1)
        except (ValueError, TypeError, AttributeError):
            return {"event": "", "lean": 0, "why": "", "by": self.model}
        why = re.sub(r"\s+", " ", str(d.get("why") or ""))[:140]
        nums = set(re.findall(r"\d[\d,.]*", why))
        if any(n.strip(".,") not in f"{title} {summary}" for n in nums):
            why = ""                                     # it made a number up
        return {"event": str(d.get("event") or "")[:20], "lean": lean, "why": why, "by": self.model}

    def close(self) -> None:
        self.http.close()
