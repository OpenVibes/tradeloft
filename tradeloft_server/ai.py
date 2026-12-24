"""The local model, through Ollama on the same computer. It reads headlines and writes short notes from facts it is given;
it never supplies a number. Nothing leaves the machine."""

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
NOTE = """You are writing a short note for one investor. Use ONLY the facts below. Don't add numbers, names or reasons that aren't there. Say when something is unknown. Where the facts say "a coin toss", start with "Nobody can tell" and never say that it will, won't, is likely or is unlikely to rise.

Question: {question}

Facts:
{facts}

Write at most {words} words in plain English: first the answer in one sentence, then the two or three facts that matter most, then what would change the view. No headings, no advice to buy or sell."""


class AI:
    def __init__(self, st: Settings, client: httpx.Client | None = None) -> None:
        self.on, self.url, self.model, self.fast = st.ai and not st.offline, st.ollama, st.model, st.fast_model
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

    def ready(self, model: str | None = None) -> bool:
        return (model or self.fast) in self.models()

    def status(self) -> dict[str, Any]:
        return {"on": self.on, "model": self.model, "ready": self.ready(self.model), "fast_model": self.fast, "fast_ready": self.ready(self.fast)}

    def _ask(self, model: str, prompt: str, js: bool = False, ctx: int = 4096, most: int = 400) -> str | None:
        try:
            r = self.http.post(f"{self.url}/api/generate", json={"model": model, "prompt": prompt, "stream": False, "think": False, "keep_alive": "30s", **({"format": "json"} if js else {}),
                                                                 "options": {"temperature": 0.1, "num_ctx": ctx, "num_predict": most}})
            r.raise_for_status()
            return (r.json().get("response") or "").strip()
        except Exception:  # noqa: BLE001
            return None

    def read_story(self, title: str, summary: str, about: list[str], price: bool = False) -> dict[str, Any] | None:
        """`price`: the first thing it is about is a commodity or a currency, so good and bad mean its price going up and down."""
        first = about[0] if about else "the market"
        way = (RUPEE if "rupee" in first.lower() else PRICE if price else GOOD).format(first=first)
        text = self._ask(self.fast, STORY.format(title=title, summary=summary[:500] or "(none)", about=", ".join(about) or "the market", way=way), js=True, ctx=2048, most=120)
        if text is None:
            return None
        try:
            d = json.loads(text)
            lean = WAYS.get(str(d.get("way") or "").strip().lower(), 0) * (2 if d.get("big") is True else 1)
        except (ValueError, TypeError, AttributeError):
            return {"event": "", "lean": 0, "why": "", "by": self.fast}
        why = re.sub(r"\s+", " ", str(d.get("why") or ""))[:140]
        nums = set(re.findall(r"\d[\d,.]*", why))
        if any(n.strip(".,") not in f"{title} {summary}" for n in nums):
            why = ""                                     # it made a number up
        return {"event": str(d.get("event") or "")[:20], "lean": lean, "why": why, "by": self.fast}

    def note(self, question: str, facts: str, words: int = 110) -> str | None:
        if not self.ready(self.model):
            return None
        text = self._ask(self.model, NOTE.format(question=question, facts=facts[:9000], words=words), ctx=8192)
        return text or None

    def close(self) -> None:
        self.http.close()
