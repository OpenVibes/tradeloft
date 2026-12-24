"""Work for agents: a queue of questions. A runner on any computer takes one, starts Claude Code, Codex or another agent
CLI on it, and the agent writes its findings back over MCP. Without a runner, the local model answers from our own facts."""

from __future__ import annotations

import time
from typing import Any

from .db import Actor, Conflict, Invalid, NotFound, iso, jdump, jload, short
from .research import Research


class Agents:
    def __init__(self, loft: Research, lease_minutes: float = 20) -> None:
        self.loft, self.db, self.m, self.lease = loft, loft.db, loft.m, lease_minutes * 60

    def out(self, t: dict[str, Any]) -> dict[str, Any]:
        ids = jload(t["targets"], [])
        names = self.m.names(ids)
        return {"id": t["id"], "prompt": t["prompt"], "kind": t["kind"], "stocks": [{"id": i, "symbol": names[i]["symbol"], "name": names[i]["name"]} for i in ids if i in names], "agent": t["agent"], "status": t["status"], "worker": t["worker"],
                "notes": jload(t["notes"], []), "summary": t["summary"], "made": self.made(t["id"]), "watch": t["watch"], "by": t["by_"], "created_at": iso(t["created_at"]), "started_at": iso(t["started_at"]), "finished_at": iso(t["finished_at"])}

    def made(self, n: int) -> list[dict[str, Any]]:
        return [{"kind": "page", "id": p["id"], "slug": p["slug"], "title": p["title"]} for p in self.db.q("SELECT id,slug,title FROM pages WHERE task=? AND trashed_at IS NULL", (n,))]

    def add(self, a: Actor, prompt: str, stocks: list[str] | None = None, agent: str = "", kind: str = "research", watch: int | None = None) -> dict[str, Any]:
        prompt = prompt.strip()
        if len(prompt) < 6:
            raise Invalid("Write what to look into.")
        n = self.db.x("INSERT INTO tasks(prompt,kind,targets,agent,watch,by_,created_at) VALUES(?,?,?,?,?,?,?)", (prompt[:6000], kind, jdump(self.m.ids(stocks or [])[:40]), agent.strip()[:40], watch, a.who, time.time())).lastrowid
        self.db.log(a, "task.add", str(n), {"prompt": short(prompt, 90)})
        self.loft.bus.publish({"kind": "task", "id": n})
        return self.get(n)

    def _row(self, n: int) -> dict[str, Any]:
        t = self.db.one("SELECT * FROM tasks WHERE id=?", (n,))
        if not t:
            raise NotFound("No such task.")
        return t

    def get(self, n: int) -> dict[str, Any]:
        return self.out(self._row(n))

    def list(self, status: str = "", limit: int = 40) -> list[dict[str, Any]]:
        cond = {"open": "status IN ('queued','working')", "": "1=1"}.get(status, "status=?")
        return [self.out(t) for t in self.db.q(f"SELECT * FROM tasks WHERE {cond} ORDER BY id DESC LIMIT ?", ((status, limit) if cond == "status=?" else (limit,)))]

    def workers(self) -> list[dict[str, Any]]:
        return [{"name": w["name"], "agents": jload(w["agents"], []), "seen_at": iso(w["seen_at"]), "here": time.time() - w["seen_at"] < 120} for w in self.db.q("SELECT * FROM workers ORDER BY seen_at DESC")]

    def claim(self, worker: str, agents: list[str]) -> dict[str, Any] | None:
        """The oldest waiting task this worker's agents may take."""
        self.db.x("INSERT INTO workers(name,agents,seen_at) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET agents=excluded.agents, seen_at=excluded.seen_at", (worker[:60], jdump(agents[:10]), time.time()))
        if not agents:                                # here, but every agent is resting
            return None
        with self.db.tx():
            for t in self.db.q("SELECT * FROM tasks WHERE status='queued' AND agent<>'local' ORDER BY id LIMIT 30"):
                if not t["agent"] or t["agent"] in agents:
                    self.db.x("UPDATE tasks SET status='working', worker=?, lease_until=?, started_at=? WHERE id=?", (worker[:60], time.time() + self.lease, time.time(), t["id"]))
                    break
            else:
                return None
        self.loft.bus.publish({"kind": "task", "id": t["id"]})
        return self.get(t["id"])

    def beat(self, n: int) -> dict[str, Any]:
        self.db.x("UPDATE tasks SET lease_until=? WHERE id=? AND status='working'", (time.time() + self.lease, n))
        t = self._row(n)
        self.db.x("UPDATE workers SET seen_at=? WHERE name=?", (time.time(), t["worker"]))
        return {"status": t["status"]}

    def note(self, a: Actor, n: int, text: str) -> dict[str, Any]:
        t = self._row(n)
        if t["status"] not in ("working", "queued"):
            raise Conflict(f"Task {n} is {t['status']}.")
        notes = jload(t["notes"], [])[-39:] + [{"at": iso(time.time()), "text": text.strip()[:400], "by": a.who}]
        self.db.x("UPDATE tasks SET notes=?, status='working', started_at=COALESCE(started_at,?), lease_until=?, worker=CASE WHEN worker='' THEN ? ELSE worker END WHERE id=?", (jdump(notes), time.time(), time.time() + self.lease, a.who, n))
        self.loft.bus.publish({"kind": "task", "id": n})
        return self.get(n)

    def release(self, a: Actor, n: int, why: str) -> dict[str, Any]:
        """Give a task back unfinished: it waits in the queue, with a line that says why."""
        t = self._row(n)
        if t["status"] != "working":
            raise Conflict(f"Task {n} is {t['status']}.")
        notes = jload(t["notes"], [])[-39:] + [{"at": iso(time.time()), "text": why.strip()[:400], "by": t["worker"] or a.who}]
        self.db.x("UPDATE tasks SET status='queued', worker='', lease_until=NULL, notes=? WHERE id=?", (jdump(notes), n))
        self.loft.bus.publish({"kind": "task", "id": n})
        return self.get(n)

    def finish(self, a: Actor, n: int, summary: str, failed: bool = False, alert: bool = True) -> dict[str, Any]:
        t = self._row(n)
        if t["status"] in ("done", "failed", "cancelled"):
            raise Conflict(f"Task {n} is already {t['status']}.")
        self.db.x("UPDATE tasks SET status=?, summary=?, finished_at=?, lease_until=NULL WHERE id=?", ("failed" if failed else "done", summary.strip()[:4000], time.time(), n))
        self.db.log(a, "task.failed" if failed else "task.done", str(n), {"summary": summary[:120]})
        if alert:
            w = self.db.one("SELECT * FROM watches WHERE id=?", (t["watch"],)) if t["watch"] else None
            ids = jload(t["targets"], [])
            self.loft.watches.alert(w, ("Couldn't finish: " if failed else "") + (w["name"] if w else short(t["prompt"].splitlines()[0], 110)), summary[:1100], ids[0] if len(ids) == 1 else None, f"task|{n}", f"#/task/{n}", "agent")
        self.loft.bus.publish({"kind": "task", "id": n})
        return self.get(n)

    def cancel(self, a: Actor, n: int) -> dict[str, Any]:
        self._row(n)
        self.db.x("UPDATE tasks SET status='cancelled', finished_at=? WHERE id=? AND status IN ('queued','working')", (time.time(), n))
        self.db.log(a, "task.cancel", str(n))
        self.loft.bus.publish({"kind": "task", "id": n})
        return self.get(n)

    def sweep(self) -> int:
        """A worker that went quiet loses the task; it goes back in the queue."""
        return self.db.x("UPDATE tasks SET status='queued', worker='', lease_until=NULL WHERE status='working' AND lease_until<?", (time.time(),)).rowcount

    # ------------------------------------------------------------ the local model's turn

    def facts_text(self, ids: list[str]) -> str:
        """Our own numbers in plain lines: everything the local model is allowed to use."""
        lines = [f"Market: {self.loft.regime()['text']}"]
        for i in ids[:6]:
            s = self.loft.stock(i)
            r, q, t, v = s["instrument"], s["quote"] or {}, s["trend"], s["view"]
            lines.append(f"\n{r['name']} ({r['symbol']}, {r['sector'] or r['kind']}): price {q.get('price')}, today {q.get('pct') or 0:+.1f}%. Trend: {t['word']} since {t['since']} ({t['against']} of 7 checks point down).")
            lines.append("Why today: " + s["explain"]["text"])
            if v:
                lines += [f"{h['over']}: {h['word']}" + (f", {h['chance']:.0f} in 100 to beat a typical stock" + (", which is a coin toss: nobody can tell which way it goes" if h["word"] == "No edge" else "") if h["chance"] is not None else "") + ". " + "; ".join(w["text"] for w in h["why"][:3]) for h in v["horizons"]]
                lines.append("Past: " + ", ".join(f"{k} {x['pct']:+.0f}% (market {x['bench']:+.0f}%)" for k, x in v["past"].items() if x["pct"] is not None and x["bench"] is not None))
            lines.append("Figures: " + ", ".join(f"{m['label']} {m['value']:,.1f}{'%' if '%' in m['unit'] else ''}" for k, m in s["company"]["metrics"].items() if k != "mcap"))
            lines += [f"News {n['at'][:10]} ({n['source']}): {n['title']}" for n in s["news"][:6]]
            lines += [f"Coming: {e['d']} {e['title']}" for e in s["next"][:3]]
        return "\n".join(lines)

    def run_local(self) -> int:
        """Answer waiting tasks with the local model when no runner is around (or when asked for it by name)."""
        here = any(w["here"] for w in self.workers())
        ai = self.loft.ai
        t = self.db.one("SELECT * FROM tasks WHERE status='queued' AND (agent='local' OR (?=0 AND created_at<?)) ORDER BY id LIMIT 1", (int(here), time.time() - 45))
        if not t or not ai or not ai.ready(ai.model):
            return 0
        me = Actor(ai.model, "tradeloft")
        self.note(me, t["id"], "No agent is connected, so the local model answers from Tradeloft's own numbers.")
        ids = jload(t["targets"], []) or self.loft.followed()[:6]
        text = ai.note(t["prompt"], self.facts_text(ids))
        self.finish(me, t["id"], text or "The local model didn't answer.", failed=not text)
        return 1
