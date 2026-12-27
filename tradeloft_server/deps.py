"""Request dependencies: who is calling, and whether their key may change things."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Request

from .db import Forbidden, Unauthorized
from .db import Actor

COOKIE = "tls"
CSRF_HEADER = "x-tradeloft"


@dataclass(frozen=True)
class Ctx:
    user: dict[str, Any]
    token: dict[str, Any]

    @property
    def uid(self) -> int:
        return self.user["id"]

    @property
    def scope(self) -> str:
        return self.token["scope"] if self.token["kind"] == "key" else "full"

    @property
    def actor(self) -> Actor:
        if self.token["kind"] == "key":
            return Actor(self.token["name"] or "API key", "api", "agent")
        return Actor(self.user.get("name") or self.user["email"].split("@")[0], "web", "me")


def bearer(request: Request) -> str | None:
    h = request.headers.get("authorization") or ""
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return request.cookies.get(COOKIE)


def current(request: Request) -> Ctx:
    cached = getattr(request.state, "ctx", None)
    if cached:
        return cached
    got = request.app.state.auth.check(bearer(request))
    if not got:
        raise Unauthorized("Sign in first.")
    request.state.ctx = Ctx(*got)
    return request.state.ctx


def need_full(request: Request) -> Ctx:
    c = current(request)
    if c.scope != "full":
        raise Forbidden("This API key is read-only.")
    return c


def need_person(request: Request) -> Ctx:
    c = need_full(request)
    if c.token["kind"] == "key":
        raise Forbidden("That needs you signed in, not an API key.")
    return c


def need_owner(request: Request) -> Ctx:
    """The owner in person: agents hold keys, and a key must not be able to change the sources or hand out more keys."""
    c = need_person(request)
    if c.user["role"] != "owner":
        raise Forbidden("Only the loft's owner can do that.")
    return c
