"""SQLite storage: one file in the data volume, WAL mode, a connection per thread."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL DEFAULT '',
  password TEXT, role TEXT NOT NULL DEFAULT 'member', created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', prefix TEXT NOT NULL, hash TEXT UNIQUE NOT NULL,
  scope TEXT NOT NULL DEFAULT 'full', created_at REAL NOT NULL, last_used_at REAL, expires_at REAL
);

-- ------------------------------------------------------------ the market
CREATE TABLE IF NOT EXISTS instruments(
  id TEXT PRIMARY KEY,                            -- NSE:HAL, BSE:500325, US:NVDA, IDX:NIFTY50, DRV:BRENT
  symbol TEXT NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'stock',             -- stock | etf | index | commodity | fx | rate | crypto
  market TEXT NOT NULL DEFAULT 'IN',              -- IN | US | WORLD
  currency TEXT NOT NULL DEFAULT 'INR',
  sector TEXT NOT NULL DEFAULT '', isin TEXT NOT NULL DEFAULT '', yahoo TEXT NOT NULL DEFAULT '',
  series TEXT NOT NULL DEFAULT '', groups TEXT NOT NULL DEFAULT '[]',   -- nifty50, nifty500 …
  flags TEXT NOT NULL DEFAULT '{}',               -- price band, surveillance
  aliases TEXT NOT NULL DEFAULT '[]', norm TEXT NOT NULL DEFAULT '', listed TEXT
);
CREATE INDEX IF NOT EXISTS instruments_symbol ON instruments(symbol);

CREATE TABLE IF NOT EXISTS bars(
  id TEXT NOT NULL, d TEXT NOT NULL,              -- split-adjusted; tr also counts dividends
  o REAL, h REAL, l REAL, c REAL NOT NULL, v REAL, tr REAL,
  PRIMARY KEY(id, d)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS bar_state(id TEXT PRIMARY KEY, fetched_at REAL, source TEXT, first TEXT, last TEXT, error TEXT, depth TEXT);

CREATE TABLE IF NOT EXISTS quotes(
  id TEXT PRIMARY KEY, price REAL NOT NULL, prev REAL, open REAL, high REAL, low REAL, volume REAL,
  at REAL NOT NULL,                               -- when the price was made, as the source says
  source TEXT NOT NULL, got_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS ticks(id TEXT NOT NULL, at INTEGER NOT NULL, price REAL NOT NULL, volume REAL,
  PRIMARY KEY(id, at)) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS facts(                 -- fundamentals: one figure for one period
  id TEXT NOT NULL, metric TEXT NOT NULL, period TEXT NOT NULL, span TEXT NOT NULL,   -- span: FY | Q
  value REAL NOT NULL, cur TEXT NOT NULL DEFAULT '', source TEXT NOT NULL, got_at REAL NOT NULL, PRIMARY KEY(id, metric, span, period)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS fact_state(id TEXT PRIMARY KEY, fetched_at REAL, error TEXT);

CREATE TABLE IF NOT EXISTS events(
  key TEXT PRIMARY KEY, id TEXT NOT NULL, d TEXT NOT NULL, kind TEXT NOT NULL,    -- results | dividend | split | bonus | meeting | other
  title TEXT NOT NULL, url TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', got_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS events_id ON events(id, d);

CREATE TABLE IF NOT EXISTS trends(
  id TEXT PRIMARY KEY, state TEXT NOT NULL,       -- up | weakening | down | recovering | none
  since TEXT, votes TEXT NOT NULL DEFAULT '{}', d TEXT, updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS trend_turns(
  id TEXT NOT NULL, d TEXT NOT NULL, was TEXT NOT NULL, state TEXT NOT NULL, price REAL, PRIMARY KEY(id, d)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS screen(id TEXT PRIMARY KEY, d TEXT NOT NULL, row TEXT NOT NULL, made_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS views(                 -- the six-horizon view, one row per stock and day
  id TEXT NOT NULL, d TEXT NOT NULL, view TEXT NOT NULL, made_at REAL NOT NULL, PRIMARY KEY(id, d)
) WITHOUT ROWID;

-- ------------------------------------------------------------ news
CREATE TABLE IF NOT EXISTS news(
  n INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE NOT NULL, kind TEXT NOT NULL DEFAULT 'news',    -- news | filing
  title TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
  region TEXT NOT NULL DEFAULT '', at REAL NOT NULL, got_at REAL NOT NULL,
  words TEXT NOT NULL DEFAULT '', same_as INTEGER, copies INTEGER NOT NULL DEFAULT 1,
  event TEXT NOT NULL DEFAULT '', lean INTEGER, why TEXT NOT NULL DEFAULT '', read_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS news_at ON news(at);
CREATE TABLE IF NOT EXISTS news_links(n INTEGER NOT NULL REFERENCES news(n) ON DELETE CASCADE, target TEXT NOT NULL,
  how TEXT NOT NULL DEFAULT 'name', PRIMARY KEY(n, target)) WITHOUT ROWID;      -- instrument id, sector:…, or driver id
CREATE INDEX IF NOT EXISTS news_links_target ON news_links(target);
CREATE TABLE IF NOT EXISTS feeds(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, url TEXT UNIQUE NOT NULL, region TEXT NOT NULL DEFAULT '',
  topics TEXT NOT NULL DEFAULT '[]', on_ INTEGER NOT NULL DEFAULT 1, every_minutes INTEGER NOT NULL DEFAULT 15,
  etag TEXT, checked_at REAL, ok_at REAL, error TEXT NOT NULL DEFAULT '', items INTEGER NOT NULL DEFAULT 0
);

-- ------------------------------------------------------------ following
CREATE TABLE IF NOT EXISTS lists(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, trashed_at REAL);
CREATE TABLE IF NOT EXISTS list_items(list INTEGER NOT NULL REFERENCES lists(id) ON DELETE CASCADE, id TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '', pos INTEGER NOT NULL DEFAULT 0, added_at REAL NOT NULL, added_by TEXT NOT NULL DEFAULT '',
  added_price REAL, PRIMARY KEY(list, id));

CREATE TABLE IF NOT EXISTS watches(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, kind TEXT NOT NULL, targets TEXT NOT NULL DEFAULT '[]',
  rule TEXT NOT NULL DEFAULT '{}', every_minutes INTEGER NOT NULL DEFAULT 15, hours TEXT NOT NULL DEFAULT 'market',
  loud INTEGER NOT NULL DEFAULT 1, once INTEGER NOT NULL DEFAULT 0, on_ INTEGER NOT NULL DEFAULT 1,
  state TEXT NOT NULL DEFAULT '{}', last_at REAL, next_at REAL, last_note TEXT NOT NULL DEFAULT '', fired INTEGER NOT NULL DEFAULT 0,
  created_by TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, trashed_at REAL
);
CREATE TABLE IF NOT EXISTS alerts(
  n INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, level TEXT NOT NULL,       -- now | today | digest
  kind TEXT NOT NULL, id TEXT, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', link TEXT NOT NULL DEFAULT '',
  watch INTEGER, key TEXT UNIQUE, read_at REAL
);
CREATE INDEX IF NOT EXISTS alerts_at ON alerts(at);

-- ------------------------------------------------------------ research
CREATE TABLE IF NOT EXISTS pages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE NOT NULL, kind TEXT NOT NULL DEFAULT 'note',   -- note | thesis | report | brief
  title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', targets TEXT NOT NULL DEFAULT '[]', facts TEXT NOT NULL DEFAULT '[]',
  sources TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'draft', version INTEGER NOT NULL DEFAULT 1,
  by_ TEXT NOT NULL DEFAULT '', via TEXT NOT NULL DEFAULT '', task INTEGER,
  created_at REAL NOT NULL, updated_at REAL NOT NULL, trashed_at REAL
);
CREATE TABLE IF NOT EXISTS page_versions(page INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE, version INTEGER NOT NULL,
  title TEXT NOT NULL, body TEXT NOT NULL, facts TEXT NOT NULL DEFAULT '[]', by_ TEXT NOT NULL, at REAL NOT NULL, note TEXT NOT NULL DEFAULT '',
  PRIMARY KEY(page, version)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS comparisons(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, question TEXT NOT NULL DEFAULT '', targets TEXT NOT NULL DEFAULT '[]',
  cells TEXT NOT NULL DEFAULT '[]',               -- [{q, id, text, source, by}]
  verdict TEXT NOT NULL DEFAULT '', verdict_by TEXT NOT NULL DEFAULT '', picks TEXT NOT NULL DEFAULT '{}',  -- horizon -> id
  frozen TEXT, status TEXT NOT NULL DEFAULT 'draft', by_ TEXT NOT NULL DEFAULT '', via TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL, trashed_at REAL
);
CREATE TABLE IF NOT EXISTS collections(id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  about TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '', by_ TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL,
  updated_at REAL NOT NULL, trashed_at REAL);
CREATE TABLE IF NOT EXISTS collection_items(collection INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, ref TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0, added_at REAL NOT NULL,     -- page | comparison | stock
  PRIMARY KEY(collection, kind, ref)) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS ducks(                 -- evidence that holds a view in place
  n INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, side TEXT NOT NULL DEFAULT 'for',     -- for | against
  text TEXT NOT NULL, metric TEXT NOT NULL DEFAULT '', op TEXT NOT NULL DEFAULT '', value REAL, by_date TEXT,
  horizon TEXT NOT NULL DEFAULT '1Y', weight INTEGER NOT NULL DEFAULT 2, url TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',            -- open | holding | slipping | lifted
  reading REAL, checked_at REAL, page INTEGER, by_ TEXT NOT NULL DEFAULT '', via TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, trashed_at REAL
);
CREATE INDEX IF NOT EXISTS ducks_id ON ducks(id);
CREATE TABLE IF NOT EXISTS decisions(
  n INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, at REAL NOT NULL, call TEXT NOT NULL,   -- buy | wait | skip | hold | sell
  horizon TEXT NOT NULL DEFAULT '1M', price REAL, bench REAL, reason TEXT NOT NULL, wrong_if TEXT NOT NULL DEFAULT '',
  sure INTEGER NOT NULL DEFAULT 55, review_on TEXT, lesson TEXT NOT NULL DEFAULT '', by_ TEXT NOT NULL DEFAULT '', trashed_at REAL
);

CREATE TABLE IF NOT EXISTS trades(                -- what the user owns, as they or their agents wrote it down
  n INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, side TEXT NOT NULL, d TEXT NOT NULL,      -- buy | sell; the day it happened
  qty REAL NOT NULL, price REAL NOT NULL, charges REAL NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '',   -- as they were on that day
  opening INTEGER NOT NULL DEFAULT 0,             -- 1: owned already, at this average; d is only the day it was written down
  cur TEXT NOT NULL DEFAULT '',                   -- a coin: the currency price and charges are in; empty: the stock's own
  by_ TEXT NOT NULL DEFAULT '', via TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, trashed_at REAL
);
CREATE INDEX IF NOT EXISTS trades_id ON trades(id, d);

CREATE TABLE IF NOT EXISTS picks(
  n INTEGER PRIMARY KEY AUTOINCREMENT, d TEXT NOT NULL, horizon TEXT NOT NULL, id TEXT NOT NULL, rank INTEGER NOT NULL,
  score REAL NOT NULL, price REAL NOT NULL, bench REAL, plan TEXT NOT NULL DEFAULT '{}', card TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'open',            -- open | waiting | target | stopped | time | never
  closed_on TEXT, result REAL, bench_result REAL, made_at REAL NOT NULL, UNIQUE(d, horizon, id)
);
CREATE TABLE IF NOT EXISTS pick_runs(n INTEGER PRIMARY KEY AUTOINCREMENT, d TEXT NOT NULL, horizon TEXT NOT NULL, at REAL NOT NULL,
  looked INTEGER NOT NULL, passed INTEGER NOT NULL, report TEXT NOT NULL DEFAULT '{}');

-- ------------------------------------------------------------ agents
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, prompt TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'research', targets TEXT NOT NULL DEFAULT '[]',
  agent TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'queued',     -- queued | working | done | failed | cancelled
  worker TEXT NOT NULL DEFAULT '', lease_until REAL, notes TEXT NOT NULL DEFAULT '[]', summary TEXT NOT NULL DEFAULT '',
  made TEXT NOT NULL DEFAULT '[]', watch INTEGER, by_ TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, started_at REAL, finished_at REAL
);
CREATE INDEX IF NOT EXISTS tasks_status ON tasks(status, created_at);
CREATE TABLE IF NOT EXISTS workers(name TEXT PRIMARY KEY, agents TEXT NOT NULL DEFAULT '[]', seen_at REAL NOT NULL);

CREATE TABLE IF NOT EXISTS providers(
  id TEXT PRIMARY KEY, secret TEXT, hint TEXT NOT NULL DEFAULT '', on_ INTEGER NOT NULL DEFAULT 1, rank INTEGER NOT NULL DEFAULT 50,
  ok_at REAL, error TEXT NOT NULL DEFAULT '', error_at REAL, day TEXT NOT NULL DEFAULT '', calls INTEGER NOT NULL DEFAULT 0, ms REAL
);
CREATE TABLE IF NOT EXISTS activity(
  id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, who TEXT NOT NULL, via TEXT NOT NULL, action TEXT NOT NULL,
  target TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '{}', undo TEXT, undone_at REAL
);
CREATE TABLE IF NOT EXISTS changes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, at REAL NOT NULL, kind TEXT NOT NULL,
  object TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
  actor_type TEXT NOT NULL DEFAULT '', actor_name TEXT NOT NULL DEFAULT '', actor_via TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '', activity_id INTEGER
);
CREATE INDEX IF NOT EXISTS changes_at ON changes(at, id);
CREATE INDEX IF NOT EXISTS changes_object ON changes(object);
CREATE INDEX IF NOT EXISTS changes_activity ON changes(activity_id);
CREATE TABLE IF NOT EXISTS changes_upto(activity_id INTEGER NOT NULL DEFAULT 0, alert_id INTEGER NOT NULL DEFAULT 0);
"""


class LoftError(Exception):
    status = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class Invalid(LoftError):
    status = 400


class Unauthorized(LoftError):
    status = 401


class Forbidden(LoftError):
    status = 403


class NotFound(LoftError):
    status = 404


class Conflict(LoftError):
    status = 409


class TooMany(LoftError):
    status = 429


class Unavailable(LoftError):
    status = 503


@dataclass(frozen=True)
class Actor:
    """Who made a change: a person's name or an API key's name, and how (web, api, mcp, tradeloft)."""

    who: str
    via: str
    type: str = ""  # me | agent | app; empty when inferred from via


SYSTEM = Actor("Tradeloft", "tradeloft", "app")


def now() -> float:
    return time.time()


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def nice(d: str) -> str:
    """'2026-12-17' as '17 Dec 2026', and '2026-12' as 'Dec 2026'."""
    p = str(d).split("-")
    return " ".join([str(int(x)) for x in p[2:3]] + [MONTHS[int(p[1]) - 1], p[0]]) if len(p) > 1 else str(d)


def low(text: str) -> str:
    """'Return on equity' inside a sentence, while P/E, IT and NIFTY stay as they are."""
    return re.sub(r"^[A-Z](?=[a-z])", lambda w: w[0].lower(), text)


def short(text: str, n: int) -> str:
    """Cut at a word, with an ellipsis that says so."""
    text = text.strip()
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def jload(v: Any, default: Any = None) -> Any:
    if v is None or v == "":
        return default
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default


def jdump(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


class DB:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._local = threading.local()
        c = sqlite3.connect(self.path, timeout=30)
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        if "cur" not in {r[1] for r in c.execute("PRAGMA table_info(trades)")}:      # written before 0.3.0, when only stocks could be owned
            c.execute("ALTER TABLE trades ADD COLUMN cur TEXT NOT NULL DEFAULT ''")
        for tbl in ("lists", "watches", "ducks", "decisions", "tasks"):
            if "updated_at" not in {r[1] for r in c.execute(f"PRAGMA table_info({tbl})")}:
                c.execute(f"ALTER TABLE {tbl} ADD COLUMN updated_at REAL")
        if c.execute("SELECT version FROM schema_version").fetchone() is None:
            c.execute("INSERT INTO schema_version(version) VALUES(?)", (SCHEMA_VERSION,))
        c.commit()
        c.close()

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None, check_same_thread=False)
            c.row_factory = sqlite3.Row
            for p in ("foreign_keys=ON", "synchronous=NORMAL", "busy_timeout=30000", "cache_size=-32000"):
                c.execute("PRAGMA " + p)
            self._local.c = c
        return c

    def q(self, sql: str, args: tuple | list | dict = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn().execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple | list | dict = ()) -> dict[str, Any] | None:
        r = self.conn().execute(sql, args).fetchone()
        return dict(r) if r else None

    def val(self, sql: str, args: tuple | list | dict = (), default: Any = None) -> Any:
        r = self.conn().execute(sql, args).fetchone()
        return r[0] if r and r[0] is not None else default

    def x(self, sql: str, args: tuple | list | dict = ()) -> sqlite3.Cursor:
        return self.conn().execute(sql, args)

    def many(self, sql: str, rows: list) -> None:
        if rows:
            with self.tx() as c:
                c.executemany(sql, rows)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        c = self.conn()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        self._local.after = []
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            self._local.after = []
            raise
        todo, self._local.after = self._local.after, []
        for fn in todo:
            fn()

    def after(self, fn: Callable[[], None]) -> None:
        """Run fn once the transaction is saved; now, if there is none."""
        if self.conn().in_transaction:
            self._local.after.append(fn)
        else:
            fn()

    def meta(self, key: str, default: Any = None) -> Any:
        return jload(self.val("SELECT value FROM meta WHERE key=?", (key,)), default)

    def set_meta(self, key: str, value: Any) -> None:
        self.x("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, jdump(value)))

    def log(self, a: Actor, action: str, target: str = "", detail: dict | None = None, undo: dict | None = None) -> int:
        return self.x("INSERT INTO activity(t,who,via,action,target,detail,undo) VALUES(?,?,?,?,?,?,?)",
                      (now(), a.who, a.via, action, target, jdump(detail or {}), jdump(undo) if undo else None)).lastrowid
