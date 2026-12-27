"""The FastAPI app: REST under /api/v1, the web app at /app/, a landing page at /, MCP at /mcp."""

from __future__ import annotations

import logging
import asyncio
import time
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Mount, Route

from . import __version__, changes, timewords
from .agents import Agents
from .ai import AI
from .auth import Auth
from .bus import Bus
from .config import Settings
from .db import DB, LoftError
from .engine import Engine
from .guard import Guard
from .market import Market
from .mcp_tools import create_mcp
from .news import News
from .picks import Picks
from .research import Research
from .routes import router
from .routes_auth import router as auth_router
from .sources.net import Net, SourceError
from .vault import Vault

WEB = Path(__file__).parent / "web"
CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
       "font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


class Site(StaticFiles):
    def __init__(self, directory: Path, spa: bool = False) -> None:
        super().__init__(directory=directory, html=True, check_dir=False)
        self.root, self.spa = Path(directory), spa

    async def get_response(self, path: str, scope):  # type: ignore[no-untyped-def]
        if not (self.root / "index.html").is_file():
            return HTMLResponse('<!doctype html><title>Tradeloft</title><p>This page isn\'t in this build. The app is at <a href="/app/">/app/</a>.')
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code == 404 and self.spa and "." not in path.rsplit("/", 1)[-1]:
                return await super().get_response("index.html", scope)
            raise


# httpx writes every address it calls to the log, and some providers want their key in the address.
for noisy in ("httpx", "httpcore"):
    logging.getLogger(noisy).setLevel(logging.WARNING)


def create_app(settings: Settings | None = None) -> FastAPI:
    st = settings or Settings.from_env()
    timewords.zone(st.tz)
    st.data.mkdir(parents=True, exist_ok=True)
    db, bus = DB(st.data / "tradeloft.sqlite"), Bus()
    changes.fill(db)
    net = Net(db, st.offline or st.demo)
    ai = AI(st)
    m = Market(db, net, Vault(st.data), st)
    news = News(db, net, m, ai)
    loft = Research(db, m, news, bus, st, ai)
    agents = Agents(loft, st.lease_minutes)
    picks = Picks(loft)
    loft.agents, loft.picks = agents, picks
    engine = Engine(loft, picks, agents) if not st.demo else None

    @asynccontextmanager
    async def lifespan(a: FastAPI) -> AsyncIterator[None]:
        bus.bind(asyncio.get_running_loop())
        tasks = [asyncio.create_task(engine.every(*j)) for j in engine.jobs()] if engine and st.run_background and not st.offline else []
        if st.demo and st.run_background:
            from .demo import tick  # noqa: PLC0415
            tasks.append(asyncio.create_task(tick(a)))
        async with AsyncExitStack() as stack:
            for srv in a.state.mcp.values():
                await stack.enter_async_context(srv.session_manager.run())
            yield
        for t in tasks:
            t.cancel()
        for t in tasks:
            with suppress(asyncio.CancelledError):
                await t
        if engine:
            engine.pool.shutdown(wait=False, cancel_futures=True)
        ai.close()
        net.close()

    app = FastAPI(title="Tradeloft", version=__version__, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json", lifespan=lifespan)
    s = app.state
    s.settings, s.db, s.bus, s.loft, s.picks, s.agents, s.engine, s.started = st, db, bus, loft, picks, agents, engine, time.time()
    s.auth = Auth(db, st.registration, st.session_days)
    app.include_router(auth_router)
    app.include_router(router)
    s.mcp, mcp_asgi = create_mcp(app)
    for path in ("/mcp", "/mcp/"):
        app.router.routes.append(Route(path, endpoint=mcp_asgi, methods=["GET", "POST", "DELETE"], include_in_schema=False))

    @app.exception_handler(LoftError)
    async def _err(_: Request, e: LoftError) -> JSONResponse:
        return JSONResponse({"detail": e.detail}, status_code=e.status)

    @app.exception_handler(SourceError)
    async def _source(_: Request, e: SourceError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0] if e.errors() else {}
        where = ".".join(str(x) for x in first.get("loc", ())[1:])
        return JSONResponse({"detail": f"{where + ': ' if where else ''}{first.get('msg', 'Invalid request.')}"}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException) -> JSONResponse:
        return JSONResponse({"detail": e.detail if isinstance(e.detail, str) else "Error."}, status_code=e.status_code, headers=getattr(e, "headers", None))

    app.add_middleware(Guard, fastapi_app=app)

    @app.middleware("http")
    async def _headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        r = await call_next(request)
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith("/api/"):
            r.headers.setdefault("Cache-Control", "no-cache")
        if (r.headers.get("content-type") or "").lower().startswith("text/html") and not request.url.path.startswith("/api/docs"):
            r.headers.setdefault("Content-Security-Policy", CSP)
        return r

    @app.get("/api/v1/health")
    def health() -> dict[str, object]:
        return {"app": "tradeloft", "version": __version__, "ok": True}

    @app.get("/runner.py", include_in_schema=False)
    def runner_source() -> PlainTextResponse:
        return PlainTextResponse((Path(__file__).parent / "runner.py").read_text(), media_type="text/x-python")

    @app.get("/app", include_in_schema=False)
    def app_redirect() -> RedirectResponse:
        return RedirectResponse("/app/")

    app.router.routes.append(Mount("/app", app=Site(WEB / "app", spa=True), name="web"))
    app.router.routes.append(Mount("/", app=Site(WEB / "landing"), name="landing"))
    return app
