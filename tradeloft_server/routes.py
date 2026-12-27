"""REST under /api/v1. The web app, the phone app and scripts all use these; MCP calls the same functions."""

from __future__ import annotations

import asyncio
import base64
import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import changes, outlook, ripple, trend
from .db import Actor, Invalid
from .deps import Ctx, current, need_full, need_owner
from .research import UNDOABLE
from .watch import KINDS

router = APIRouter(prefix="/api/v1")


def L(r: Request) -> Any:  # noqa: N802
    return r.app.state.loft


def who(r: Request) -> Actor:
    return need_full(r).actor


class Body(BaseModel):
    model_config = {"extra": "forbid", "populate_by_name": True}


class FollowIn(Body):
    stocks: list[str]
    to: str | int | None = Field(None, alias="list")
    note: str = ""


class ListIn(Body):
    name: str


class ItemIn(Body):
    note: str


class TradeIn(Body):
    stock: str
    side: str = "buy"
    quantity: float
    price: float | None = None
    total: float | None = None                        # all of it in one sum, instead of the price of one
    currency: str = ""                                # for a coin: what it was paid in
    date: str = ""
    charges: float = 0
    note: str = ""


class TradePatch(Body):
    side: str | None = None
    quantity: float | None = None
    price: float | None = None
    total: float | None = None
    currency: str | None = None
    date: str | None = None
    charges: float | None = None
    note: str | None = None


class HoldingIn(Body):
    stock: str
    quantity: float
    average_price: float | None = None
    total: float | None = None
    currency: str = ""
    note: str = ""


class ImportIn(Body):
    text: str = ""
    file: str = ""                                    # base64 of a .csv or .xlsx
    save: bool = False
    replace: bool = False


class WatchIn(Body):
    kind: str
    targets: list[str] = ["all"]
    rule: dict[str, Any] = {}
    name: str = ""
    every_minutes: int | None = None
    hours: str = ""
    loud: int = 1
    once: bool = False


class WatchPatch(Body):
    name: str | None = None
    rule: dict[str, Any] | None = None
    targets: list[str] | None = None
    every_minutes: int | None = None
    hours: str | None = None
    loud: int | None = None
    once: bool | None = None
    on: bool | None = None


class ReadIn(Body):
    alerts: list[int] | None = None


class PageIn(Body):
    title: str
    body: str = ""
    kind: str = "note"
    stocks: list[str] = []
    facts: list[dict[str, Any]] = []
    sources: list[Any] = []
    collection: str = ""


class PagePatch(Body):
    title: str | None = None
    body: str | None = None
    stocks: list[str] | None = None
    facts: list[dict[str, Any]] | None = None
    sources: list[Any] | None = None
    note: str = ""
    status: str | None = None
    base_version: int | None = None


class CompareIn(Body):
    stocks: list[str] = []
    name: str = ""
    question: str = ""
    cells: list[dict[str, Any]] | None = None
    verdict: str = ""
    picks: dict[str, str] | None = None
    collection: str = ""


class CollectionIn(Body):
    name: str
    about: str = ""
    color: str = ""


class CollectionPatch(Body):
    name: str | None = None
    about: str | None = None
    color: str | None = None


class CollectIn(Body):
    kind: str
    ref: str


class DuckIn(Body):
    stock: str
    text: str
    side: str = "for"
    metric: str = ""
    op: str = ""
    value: float | None = None
    by_date: str = ""
    horizon: str = "1Y"
    weight: int = 2
    url: str = ""


class DuckPatch(Body):
    status: str | None = None
    text: str | None = None
    weight: int | None = None
    value: float | None = None


class DecisionIn(Body):
    stock: str
    call: str
    reason: str
    horizon: str = "1M"
    sure: int = 55
    wrong_if: str = ""
    review_on: str = ""


class TextIn(Body):
    text: str


class TaskIn(Body):
    prompt: str
    stocks: list[str] = []
    agent: str = ""


class ClaimIn(Body):
    worker: str
    agents: list[str] = []


class NoteIn(Body):
    text: str


class FinishIn(Body):
    summary: str
    failed: bool = False


class KeyValue(Body):
    key: str = Field(min_length=6, max_length=4000)
    check: bool = True


class OnIn(Body):
    on: bool


class ScreenIn(Body):
    rules: dict[str, Any] = {}
    sort: str = "chance_1Y"
    limit: int = 40
    sector: str = ""


class FeedIn(Body):
    name: str
    url: str
    region: str = "IN"


# ---------------------------------------------------------------- the first screen and the market

@router.get("/today")
def today(request: Request) -> dict[str, Any]:
    c = current(request)
    return L(request).today(c.uid, mark=c.token["kind"] == "session")


@router.get("/market")
def market(request: Request) -> dict[str, Any]:
    current(request)
    return L(request).market()


@router.get("/ripple")
def ripples(request: Request) -> dict[str, Any]:
    current(request)
    return {"drivers": ripple.drivers(L(request).m), "about": ripple.about()}


@router.get("/search")
def search(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked), q: str = "") -> dict[str, Any]:
    return L(request).find(q, span=span)


@router.get("/guide")
def guide(request: Request) -> dict[str, Any]:
    """Names and words the apps need: watch kinds, trend words, horizons, how good the methods are."""
    current(request)
    return {"watch_kinds": KINDS, "trend_words": trend.WORDS, "horizons": outlook.SPELL, "trend_record": trend.RECORD, "strength": outlook.STRENGTH, "long_run": outlook.LONG_RUN}


# ---------------------------------------------------------------- stocks

@router.get("/stocks/{id_}")
def stock(id_: str, request: Request) -> dict[str, Any]:
    current(request)
    return L(request).stock(id_)


@router.get("/stocks/{id_}/chart")
def chart(id_: str, request: Request, span: str = "1Y") -> dict[str, Any]:
    current(request)
    x = L(request)
    return x.chart(x.m.resolve(id_)["id"], span)


@router.get("/stocks/{id_}/what-if")
def what_if(id_: str, request: Request, growth: float, exit_pe: float) -> dict[str, Any]:
    """The 5 and 10 year arithmetic with your own growth and end P/E."""
    current(request)
    if not -30 <= growth <= 60 or not 1 <= exit_pe <= 200:
        raise Invalid("Growth between -30 and 60% a year, end P/E between 1 and 200.")
    x, own = L(request), {"growth": growth, "exit_pe": exit_pe}
    v = x.view(x.m.resolve(id_)["id"], {"5Y": own, "10Y": own})
    return {"horizons": v["horizons"][4:]}


@router.get("/stocks/{id_}/plan")
def plan(id_: str, request: Request, capital: float = 100000, risk_pct: float = 1, entry: float | None = None, stop: float | None = None, target: float | None = None) -> dict[str, Any]:
    current(request)
    if not 1000 <= capital <= 1e10 or not 0.05 <= risk_pct <= 10:
        raise Invalid("Capital from 1,000 and risk between 0.05 and 10%.")
    return request.app.state.picks.plan(L(request).m.resolve(id_)["id"], capital, risk_pct, entry, stop, target)


@router.get("/quotes")
def quotes(request: Request, ids: str) -> dict[str, Any]:
    current(request)
    return {"quotes": L(request).m.quotes([i for i in ids.split(",") if i][:200])}


@router.get("/compare")
def compare(request: Request, stocks: str, span: str = "1Y") -> dict[str, Any]:
    current(request)
    return L(request).compare([s for s in stocks.split(",") if s], span)


@router.post("/screen")
def screen(body: ScreenIn, request: Request) -> dict[str, Any]:
    current(request)
    return request.app.state.picks.screen(body.rules, body.sort, body.limit, body.sector)


@router.get("/picks")
def picks(request: Request, lens: str = "swing", sector: str = "", capital: float = 100000) -> dict[str, Any]:
    current(request)
    return request.app.state.picks.choose(lens, save=False, sector=sector, capital=capital)


@router.get("/picks/record")
def record(request: Request, lens: str = "") -> dict[str, Any]:
    current(request)
    return request.app.state.picks.record(lens)


# ---------------------------------------------------------------- lists

@router.get("/lists")
def lists(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked)) -> dict[str, Any]:
    return {"lists": L(request).lists(span=span)}


@router.post("/lists")
def add_list(body: ListIn, request: Request) -> dict[str, Any]:
    return {"list": L(request).new_list(who(request), body.name)}


@router.get("/lists/{n}")
def one_list(n: str, request: Request) -> dict[str, Any]:
    current(request)
    return L(request).watchlist(None if n == "main" else n)


@router.patch("/lists/{n}")
def rename_list(n: int, body: ListIn, request: Request) -> dict[str, Any]:
    return {"list": L(request).rename_list(who(request), n, body.name)}


@router.delete("/lists/{n}")
def drop_list(n: int, request: Request) -> dict[str, Any]:
    L(request).drop_list(who(request), n)
    return {"ok": True}


@router.post("/follow")
def follow(body: FollowIn, request: Request) -> dict[str, Any]:
    return L(request).follow(who(request), body.stocks, body.to, body.note)


@router.post("/unfollow")
def unfollow(body: FollowIn, request: Request) -> dict[str, Any]:
    return {"removed": L(request).unfollow(who(request), body.stocks, body.to)}


@router.patch("/lists/{n}/items/{id_}")
def note_item(n: int, id_: str, body: ItemIn, request: Request) -> dict[str, Any]:
    L(request).note_item(who(request), n, id_, body.note)
    return {"ok": True}


# ---------------------------------------------------------------- news

# ================================================================ the portfolio


@router.get("/portfolio")
def portfolio(request: Request, part: str = "all") -> dict[str, Any]:
    current(request)
    return L(request).portfolio.look(part)


@router.get("/portfolio/history")
def portfolio_history(request: Request, part: str = "all") -> dict[str, Any]:
    current(request)
    return L(request).portfolio.history(part)


@router.get("/coins")
def coins(request: Request, q: str = "") -> dict[str, Any]:
    current(request)
    return L(request).portfolio.coins(q)


@router.get("/coins/{id_}")
def coin(id_: str, request: Request, currency: str = "INR") -> dict[str, Any]:
    current(request)
    return L(request).portfolio.coin(id_, currency)


@router.get("/portfolio/trades")
def portfolio_trades(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked), stock: str = "") -> dict[str, Any]:
    return {"trades": L(request).portfolio.trades(stock, span=span)}


@router.post("/portfolio/trades")
def add_trade(body: TradeIn, request: Request) -> dict[str, Any]:
    return {"holding": L(request).portfolio.record(who(request), body.stock, body.side, body.quantity, body.price, body.date, body.charges, body.note, body.currency, body.total)}


@router.patch("/portfolio/trades/{n}")
def edit_trade(n: int, body: TradePatch, request: Request) -> dict[str, Any]:
    return {"trade": L(request).portfolio.edit(who(request), n, **body.model_dump(exclude_unset=True))}


@router.delete("/portfolio/trades/{n}")
def drop_trade(n: int, request: Request) -> dict[str, Any]:
    L(request).portfolio.remove(who(request), n)
    return {"ok": True}


@router.put("/portfolio/holdings")
def set_holding(body: HoldingIn, request: Request) -> dict[str, Any]:
    return {"holding": L(request).portfolio.hold(who(request), body.stock, body.quantity, body.average_price, body.note, body.currency, body.total)}


@router.delete("/portfolio/holdings/{id_}")
def drop_holding(id_: str, request: Request) -> dict[str, Any]:
    L(request).portfolio.drop(who(request), id_)
    return {"ok": True}


@router.post("/portfolio/import")
def import_holdings(body: ImportIn, request: Request) -> dict[str, Any]:
    a = who(request)
    try:
        file = base64.b64decode(body.file.partition(",")[2] if body.file.startswith("data:") else body.file, validate=True) if body.file else None
    except ValueError as e:
        raise Invalid("I can't read that file.") from e
    return L(request).portfolio.bring_in(a, body.text, file, body.save, body.replace)


@router.get("/news")
def news(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked), about: str = "", q: str = "", kind: str = "", region: str = "", before: float | None = None, limit: int = 40) -> dict[str, Any]:
    """`about` is a stock, 'followed', 'portfolio', 'portfolio:stocks', 'portfolio:crypto', or empty for everything."""
    x = L(request)
    ids = None if not about else x.followed() if about == "followed" else x.portfolio.held(about.partition(":")[2] or "all") if about.partition(":")[0] == "portfolio" else [about] if about.startswith("sector:") else [x.m.resolve(about)["id"]]
    return {"news": x.news.list(ids, q, kind, None, limit, before, region, span=span)}


@router.get("/feeds")
def feeds(request: Request) -> dict[str, Any]:
    current(request)
    return {"feeds": L(request).news.feeds()}


@router.post("/feeds")
def add_feed(body: FeedIn, request: Request) -> dict[str, Any]:
    c = need_owner(request)
    L(request).news.add_feed(c.actor, body.name, body.url, body.region)
    return {"feeds": L(request).news.feeds()}


@router.patch("/feeds/{n}")
def feed_on(n: int, body: OnIn, request: Request) -> dict[str, Any]:
    c = need_owner(request)
    db = L(request).db
    with db.tx():
        row = db.one("SELECT id, name, url, on_ FROM feeds WHERE id=?", (n,))
        if row and bool(row["on_"]) != bool(body.on):
            db.x("UPDATE feeds SET on_=? WHERE id=?", (int(body.on), n))
            from urllib.parse import urlsplit  # noqa: PLC0415
            host = urlsplit(row["url"]).hostname or row["name"]
            changes.record(db, c.actor, "feed.updated", f"feed:{n}", changes.safe_title(host, "News feed"), "Switched on" if body.on else "Switched off")
    return {"ok": True}


# ---------------------------------------------------------------- watches and alerts

@router.get("/watches")
def watches(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked)) -> dict[str, Any]:
    return {"watches": L(request).watches.all(span=span)}


@router.post("/watches")
def add_watch(body: WatchIn, request: Request) -> dict[str, Any]:
    return {"watch": L(request).watches.create(who(request), **body.model_dump())}


@router.patch("/watches/{n}")
def edit_watch(n: int, body: WatchPatch, request: Request) -> dict[str, Any]:
    return {"watch": L(request).watches.update(who(request), n, **body.model_dump(exclude_none=True))}


@router.delete("/watches/{n}")
def drop_watch(n: int, request: Request) -> dict[str, Any]:
    L(request).watches.remove(who(request), n)
    return {"ok": True}


@router.post("/watches/{n}/run")
def run_watch(n: int, request: Request) -> dict[str, Any]:
    who(request)
    x = L(request)
    x.watches.get(n)
    fired = x.watches.run(x.db.one("SELECT * FROM watches WHERE id=?", (n,)), force=True)
    return {"fired": fired, "watch": x.watches.get(n)}


@router.get("/alerts")
def alerts(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked), unread: bool = False, since: int = 0, limit: int = 60, quiet: bool = False) -> dict[str, Any]:
    x = L(request)
    return {"alerts": x.watches.alerts(limit, unread, since, quiet=quiet, span=span), "unread": x.watches.unread(), "newest": x.db.val("SELECT MAX(n) FROM alerts", default=0)}


@router.post("/alerts/read")
def read_alerts(body: ReadIn, request: Request) -> dict[str, Any]:
    who(request)
    n = L(request).watches.mark_read(body.alerts)
    L(request).bus.publish({"kind": "read"})
    return {"read": n}


# ---------------------------------------------------------------- research

@router.get("/pages")
def pages(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked), kind: str = "", q: str = "", stock: str = "", status: str = "") -> dict[str, Any]:
    return {"pages": L(request).pages(kind, q, stock, status, span=span)}


@router.post("/pages")
def add_page(body: PageIn, request: Request) -> dict[str, Any]:
    return {"page": L(request).write_page(who(request), **body.model_dump())}


@router.get("/pages/{ref}")
def page(ref: str, request: Request) -> dict[str, Any]:
    current(request)
    return {"page": L(request).page(ref)}


@router.patch("/pages/{ref}")
def edit_page(ref: str, body: PagePatch, request: Request) -> dict[str, Any]:
    return {"page": L(request).edit_page(who(request), ref, **body.model_dump())}


@router.get("/pages/{ref}/versions/{v}")
def page_version(ref: str, v: int, request: Request) -> dict[str, Any]:
    current(request)
    return L(request).page_version(ref, v)


@router.get("/comparisons")
def comparisons(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked)) -> dict[str, Any]:
    return {"comparisons": L(request).comparisons(span=span)}


@router.post("/comparisons")
def add_comparison(body: CompareIn, request: Request) -> dict[str, Any]:
    return {"comparison": L(request).save_comparison(who(request), **body.model_dump())}


@router.get("/comparisons/{n}")
def comparison(n: int, request: Request, span: str = "1Y") -> dict[str, Any]:
    current(request)
    return {"comparison": L(request).comparison(n, True, span)}


@router.patch("/comparisons/{n}")
def edit_comparison(n: int, body: CompareIn, request: Request) -> dict[str, Any]:
    return {"comparison": L(request).save_comparison(who(request), **body.model_dump(), id=n)}


@router.post("/comparisons/{n}/keep")
def keep_comparison(n: int, request: Request) -> dict[str, Any]:
    return {"comparison": L(request).keep_comparison(who(request), n)}


@router.get("/collections")
def collections(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked)) -> dict[str, Any]:
    return {"collections": L(request).collections(span=span)}


@router.post("/collections")
def add_collection(body: CollectionIn, request: Request) -> dict[str, Any]:
    return {"collection": L(request).new_collection(who(request), body.name, body.about, body.color)}


@router.get("/collections/{ref}")
def collection(ref: str, request: Request) -> dict[str, Any]:
    current(request)
    return {"collection": L(request).collection(ref)}


@router.patch("/collections/{ref}")
def edit_collection(ref: str, body: CollectionPatch, request: Request) -> dict[str, Any]:
    return {"collection": L(request).edit_collection(who(request), ref, body.name, body.about, body.color)}


@router.post("/collections/{ref}/items")
def collect(ref: str, body: CollectIn, request: Request) -> dict[str, Any]:
    return {"collection": L(request).collect(who(request), ref, body.kind, body.ref)}


@router.delete("/collections/{ref}/items/{kind}/{item}")
def uncollect(ref: str, kind: str, item: str, request: Request) -> dict[str, Any]:
    return {"collection": L(request).collect(who(request), ref, kind, item, remove=True)}


@router.get("/ducks/{stock_}")
def ducks(stock_: str, request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked)) -> dict[str, Any]:
    return {"ducks": L(request).ducks(L(request).m.resolve(stock_)["id"], span=span)}


@router.post("/ducks")
def add_duck(body: DuckIn, request: Request) -> dict[str, Any]:
    return {"duck": L(request).add_duck(who(request), **body.model_dump())}


@router.patch("/ducks/{n}")
def edit_duck(n: int, body: DuckPatch, request: Request) -> dict[str, Any]:
    return {"duck": L(request).edit_duck(who(request), n, **body.model_dump())}


@router.get("/decisions")
def decisions(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked)) -> dict[str, Any]:
    return {"decisions": L(request).decisions(span=span)}


@router.post("/decisions")
def decide(body: DecisionIn, request: Request) -> dict[str, Any]:
    return {"decision": L(request).decide(who(request), **body.model_dump())}


@router.post("/decisions/{n}/lesson")
def lesson(n: int, body: TextIn, request: Request) -> dict[str, Any]:
    L(request).lesson(who(request), n, body.text)
    return {"ok": True}


@router.delete("/{table}/{n}")
def remove(table: str, n: int, request: Request) -> dict[str, Any]:
    if table not in ("pages", "comparisons", "collections", "ducks", "decisions") or table not in UNDOABLE:
        raise Invalid("That can't be removed.")
    L(request).remove(who(request), table, n)
    return {"ok": True}


# ---------------------------------------------------------------- agents

@router.get("/tasks")
def tasks(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked), status: str = "") -> dict[str, Any]:
    a = request.app.state.agents
    return {"tasks": a.list(status, span=span), "workers": a.workers()}


@router.post("/tasks")
def add_task(body: TaskIn, request: Request) -> dict[str, Any]:
    return {"task": request.app.state.agents.add(who(request), body.prompt, body.stocks, body.agent)}


@router.post("/tasks/claim")
def claim(body: ClaimIn, request: Request) -> dict[str, Any]:
    who(request)
    return {"task": request.app.state.agents.claim(body.worker, body.agents)}


@router.get("/tasks/{n}")
def task(n: int, request: Request) -> dict[str, Any]:
    current(request)
    return {"task": request.app.state.agents.get(n)}


@router.post("/tasks/{n}/beat")
def beat(n: int, request: Request) -> dict[str, Any]:
    who(request)
    return request.app.state.agents.beat(n)


@router.post("/tasks/{n}/note")
def note(n: int, body: NoteIn, request: Request) -> dict[str, Any]:
    return {"task": request.app.state.agents.note(who(request), n, body.text)}


@router.post("/tasks/{n}/release")
def release(n: int, body: FinishIn, request: Request) -> dict[str, Any]:
    return {"task": request.app.state.agents.release(who(request), n, body.summary)}


@router.post("/tasks/{n}/finish")
def finish(n: int, body: FinishIn, request: Request) -> dict[str, Any]:
    return {"task": request.app.state.agents.finish(who(request), n, body.summary, body.failed)}


@router.post("/tasks/{n}/cancel")
def cancel(n: int, request: Request) -> dict[str, Any]:
    return {"task": request.app.state.agents.cancel(who(request), n)}


# ---------------------------------------------------------------- settings

@router.get("/providers")
def providers(request: Request) -> dict[str, Any]:
    current(request)
    return {"providers": L(request).m.providers()}


@router.put("/providers/{pid}/key")
def set_key(pid: str, body: KeyValue, request: Request) -> dict[str, Any]:
    c = need_owner(request)
    return {"provider": L(request).m.set_key(c.actor, pid, body.key, body.check)}


@router.delete("/providers/{pid}/key")
def drop_key(pid: str, request: Request) -> dict[str, Any]:
    c = need_owner(request)
    L(request).m.drop_key(c.actor, pid)
    return {"ok": True}


@router.patch("/providers/{pid}")
def provider_on(pid: str, body: OnIn, request: Request) -> dict[str, Any]:
    c = need_owner(request)
    L(request).m.set_on(c.actor, pid, body.on)
    return {"ok": True}


@router.get("/activity")
def activity(request: Request, c: Ctx = Depends(current), span: changes.Span = Depends(changes.asked), limit: int = 80) -> dict[str, Any]:
    return {"activity": L(request).activity(limit, span=span)}


@router.get("/changes")
def list_changes(
    request: Request,
    c: Ctx = Depends(current),
    span: changes.Span = Depends(changes.asked),
    kinds: str | None = None,
    actor: str | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    return changes.listing(L(request).db, c.uid, span, kinds=kinds, actor=actor, limit=limit, cursor=cursor)


@router.post("/activity/{n}/undo")
def undo(n: int, request: Request) -> dict[str, Any]:
    return L(request).undo(who(request), n)


@router.get("/status")
def status(request: Request) -> dict[str, Any]:
    current(request)
    x, st = L(request), request.app.state
    size = sum(f.stat().st_size for f in st.settings.data.glob("*") if f.is_file())
    count = {k: x.db.val(f"SELECT COUNT(*) FROM {t}", default=0) for k, t in (("instruments", "instruments"), ("daily_bars", "bars"), ("stories", "news"), ("pages", "pages"), ("alerts", "alerts"))}
    return {"version": request.app.version, "jobs": st.engine.status() if st.engine else {}, "ai": x.ai.status() if x.ai else {"on": False}, "bytes": size, "counts": count, "demo": st.settings.demo}


@router.get("/events")
async def events(request: Request) -> StreamingResponse:
    """Server-sent events: prices, news, alerts, tasks. The apps refresh what changed."""
    current(request)
    bus = request.app.state.bus
    q = bus.subscribe()

    async def feed():  # type: ignore[no-untyped-def]
        try:
            yield "retry: 4000\n\n"
            while True:
                try:
                    yield f"data: {json.dumps(await asyncio.wait_for(q.get(), 25))}\n\n"
                except asyncio.TimeoutError:
                    yield ": still here\n\n"
        finally:
            bus.unsubscribe(q)
    return StreamingResponse(feed(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


_ = Ctx
