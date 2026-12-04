"""What agents asked to be told of others (`galaxia actors when`, `watches`, `unwatch`), and the telling (DESIGN.md, "Step
19b": coordination). The watches are kept here, their one owner: table `watches` of the agent layer's database
(galaxia/agents/db.py), one row per watch, typed in and out as the model's Watch (`add_watch`, `waiting_watches`,
`drop_watch`, `mark_watch`):

    id            its number, by which it is dropped
    gatherer      the group of both actors
    watcher       the channel to tell
    target        the channel watched
    note          what the watcher asked to be reminded of when told ("" none)
    created       when it was asked (epoch seconds)
    seen_running  1 once the target was seen at work since
    fired         when the watcher was told (epoch seconds); 0 not yet
    outcome       what telling it did: "told", or why it could not be told; "due <status>: why" (fired still 0) while
                  the watcher's message box could not take it

`check` looks at them (actors.py's Coordination, every WATCH_CHECK seconds): a target is done once it no longer works --
idle, closed, or stopped on an error; not while it waits on the user, nor while work it left running in the background
(which wakes it again) goes on -- after it was seen at work, or WATCH_GRACE seconds after the watch was asked, never
seen at work (idle already, and nothing woke it). The watcher is then sent what it asked to be told, with what the
target was asked and said last. A watcher whose message box cannot take it then -- a dialog or a question open in its
terminal, something typed there and not sent (sessions.py's NotAtBox) -- is told at each later look until it can be, of
the end it missed, whatever its target does meanwhile. A watch whose target or watcher moved to another group goes with
them, or ends (`_regrouped`); a coordinator agent's, once the actor leaves its scope (`_left`).

    Watches(reacher, deliver, organization)    `reacher`: organization's (protocols/organization.py's Reaching);
                                 `deliver(group, to, body, sender)`: a message typed into an agent's terminal, who it
                                 is from kept beside it (actors.py's: a watch's news, messages.py's `news`);
                                 `organization`: where each actor is now (its `now`)
"""

import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional

from galaxia.agents.service import listing, messages as messaging
from galaxia.agents.organization import reach as reaching
from galaxia.agents.organization.scopes import Scopes
from galaxia.agents.model import status as status_words
from galaxia.agents.model.agent import Agent, GroupId
from galaxia.agents.model.home_agent import HomeAgent, LatestTurn
from galaxia.agents.model.scope import COORDINATOR_NAME
from galaxia.agents.model.watch import Watch
from galaxia.agents.execution.runtime.errors import NotAtBox
from galaxia.agents.model import agent as kept_agents
from galaxia.agents.organization.part import ORGANIZED
from galaxia.agents.protocols.organization import Organization, Reaching
from galaxia.agents import db


NOTE_CHARS = 2000               # the longest note a watch keeps
WATCH_CHECK = 3.0               # how often the watches are looked at
WATCH_GRACE = 20.0              # a target never seen at work: over, this long after the watch was asked
#: An actor at work: its turn not over -- waiting on the user, or on work it left running in the background, which
#: wakes it again when done (Claude Code's background commands, agents and monitors).
BUSY = (status_words.RUNNING, status_words.ASKING, status_words.BACKGROUND)
DUE = "due "                     # a watch's outcome while its watcher's box could not take it: "due <status>: why"


def over(status: Optional[str], seen_running: bool, since: float, now: float) -> bool:
    """Whether an actor of `status` is done (module doc): not at work (BUSY), after it was seen at work, or WATCH_GRACE
    seconds after `since` never seen at work -- what a watch's telling and a wait's end (waits.py) wait for."""
    return status not in BUSY and (seen_running or now - since >= WATCH_GRACE)


def _due(w: Watch) -> Optional[str]:
    """The status a watch's target was over with, when its watcher could not be told then (DUE); else None."""
    outcome = w.outcome or ""
    return outcome[len(DUE):].split(":", 1)[0] or None if outcome.startswith(DUE) else None


class Watches:
    """The watches (module doc)."""

    def __init__(self, reacher: Reaching, deliver: Callable[[str, HomeAgent, str, Dict[str, Any]], Any],
                 organization: Organization = ORGANIZED):
        self.reacher, self.deliver, self.organization = reacher, deliver, organization

    def when(self, actor: str, ref: str, note: str = "") -> Dict[str, Any]:
        sc = self.reacher.reach(actor)
        to = self.reacher.target(sc, ref)
        if to.id == sc.me.id:
            raise reaching.CoordinationError("that is you: your turn is over when you end it")
        note = (note or "").strip()[:NOTE_CHARS]
        n = add_watch(to.group or sc.g, sc.me.id, to.id, note, seen_running=to.status in BUSY)
        return {"watch": n, "target": listing.as_shown(to, sc.me), "note": note}

    def watches(self, actor: str) -> Dict[str, Any]:
        sc = self.reacher.reach(actor)
        by = {a.id: a for a in sc.agents}
        return {"watches": [{"watch": w.id, "note": w.note, "created": w.created,
                             "target": listing.as_shown(by[w.target], sc.me) if w.target in by else {"id": w.target}}
                            for w in waiting_watches(sc.me.id)]}

    def unwatch(self, actor: str, n: Any) -> Dict[str, Any]:
        _, me, _ = self.reacher.asker(actor)
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise reaching.CoordinationError("which watch? Its number, as `galaxia actors watches` lists it") from None
        if not drop_watch(n, me.id):
            raise reaching.CoordinationError(f"you have no watch {n} waiting")
        return {"dropped": n}

    def check(self, now: Optional[float] = None) -> List[int]:
        """The watches whose watcher was told now: their numbers."""
        now = time.time() if now is None else now
        waiting = waiting_watches()
        if not waiting:
            return []
        started = self.reacher.started.list()
        now_as = kept_agents.aliases(r.agent for r in started)       # a codex session: its thread's
        by_group: Dict[str, Dict[str, HomeAgent]] = {}
        for g in {w.group for w in waiting}:
            channels = {now_as.get(w.target, w.target) for w in waiting if w.group == g}
            try:
                by_group[g] = {a.id: a for a in self.reacher.records.of(g, channels, started)}
            except sqlite3.Error:                # not read: left as it is, till the next look
                continue
        told: List[int] = []
        now_in = self.organization.now()   # the home's one database: where each actor is now (a move between groups)
        watching = {r.agent.id: r.agent for r in started if r.agent.role == reaching.COORDINATOR}
        sc = self.reacher.scopes(started) if any(w.watcher in watching for w in waiting) else None
        for w in waiting:
            target = now_as.get(w.target, w.target)
            if w.watcher in watching:             # a coordinator agent's: while its scope covers the actor
                if self._left(w, watching[w.watcher], sc, now_in.get(target), now):
                    told.append(w.id)
                    continue
            elif self._regrouped(w, now_in.get(target), now_in.get(w.watcher), now):
                told.append(w.id)
                continue
            if w.group not in by_group:
                continue
            a = by_group[w.group].get(now_as.get(w.target, w.target))
            due = _due(w)                    # over before, its watcher's box busy then: told now, as it was then
            busy = a is not None and a.status in BUSY
            if busy and not w.seen_running and not due:
                self._mark(w.id, seen_running=True)
            if not due and not over(a.status if a is not None else None, w.seen_running, w.created, now):
                continue
            status = due or (a.status if a is not None else None) or status_words.CLOSED
            self._mark(w.id, fired=now, outcome="telling")       # once: a slow message is not sent twice
            try:
                self._tell(w, a, status)
                self._mark(w.id, outcome="told")
            except NotAtBox as exc:     # nothing typed: a dialog, a draft in its box -- told at a later look
                self._mark(w.id, fired=0, outcome=f"{DUE}{status}: {exc}"[:300])
                continue
            except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
                self._mark(w.id, outcome=f"not told: {exc}"[:300])
            told.append(w.id)
        return told

    def _regrouped(self, w: Watch, target_in: Optional[str], watcher_in: Optional[str], now: float) -> bool:
        """A watch whose target or watcher changed group since it was made (groups.py): both in one group again, the
        watch goes with them (looked at in it next time); apart, it ends -- the watcher told only that, nothing of the
        target's work, which is no longer its group's. -> whether the watcher was told."""
        g = w.group
        target_in, watcher_in = target_in or g, watcher_in or g
        if target_in == g and watcher_in == g:
            return False
        if target_in == watcher_in:
            self._mark(w.id, group=target_in)
            return False
        how = "it left your group, so this watch has ended" if watcher_in == g else \
            "you left its group, so this watch has ended"
        self._mark(w.id, fired=now, outcome="moved")
        try:
            self.deliver(watcher_in, self._watcher(w, watcher_in), messaging.update(w.id, w.target, None, how, ""),
                         messaging.news(w.id, w.target, None, how, ""))
        except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
            self._mark(w.id, outcome=f"moved, not told: {exc}"[:300])
        return True

    def _left(self, w: Watch, row: Agent, sc: Optional[Scopes], target_in: Optional[str], now: float) -> bool:
        """A coordinator agent's watch: the actor still in its scope, the watch goes on (looked at in the actor's group,
        should it have moved); left it, the watch ends -- the coordinator agent told only that. -> whether it was
        told."""
        g = target_in or w.group
        started_as = next((r.agent.started_as for r in self.reacher.started.list() if r.agent.id == w.target), None)
        assert sc is not None                   # (made where a watcher is a coordinator agent: `check`)
        if sc.covers(sc.of(row.id), w.target, g, started_as):
            if g != w.group:
                self._mark(w.id, group=g)
            return False
        self._mark(w.id, fired=now, outcome="moved")
        how = "it left your scope, so this watch has ended"
        try:
            self.deliver(row.group, self._watcher(w, row.group), messaging.update(w.id, w.target, None, how, ""),
                         messaging.news(w.id, w.target, None, how, ""))
        except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
            self._mark(w.id, outcome=f"moved, not told: {exc}"[:300])
        return True

    def _watcher(self, w: Watch, g: str) -> HomeAgent:
        """The watch's watcher, as an actor of `g`, else as the platform's table has it."""
        rows = self.reacher.started.list()
        watcher = next((x for x in self.reacher.records.group(g, rows) if x.id == w.watcher), None)
        if watcher is None:
            row, _ = kept_agents.named([r.agent for r in rows], w.watcher, start=False)
            if row is None:
                raise reaching.CoordinationError(f"no actor {w.watcher} to tell")
            watcher = HomeAgent(id=row.id, agent=row, harness=row.harness)
        return watcher

    def _tell(self, w: Watch, a: Optional[HomeAgent], status: Optional[str] = None) -> None:
        g = w.group
        status = status or (a.status if a is not None else None) or status_words.CLOSED
        how = {status_words.IDLE: "its turn is over", status_words.CLOSED: "it is closed", status_words.ERROR: "its turn stopped on an error"}.get(status, status)
        name = (a.name or (COORDINATOR_NAME if a.coordinator else None)) if a is not None else None
        target = (a.id if a is not None else None) or w.target
        lines: List[str] = []
        try:
            got = self.reacher.records.latest(g, target, a.cwd if a is not None else None)
        except Exception:  # noqa: BLE001 - told all the same, without it
            got = LatestTurn()
        if got.asked:
            lines.append(f"It was asked: {reaching.clip(messaging.unwrapped(got.asked, got.asked_by), reaching.SAID_CHARS)}")
        if got.said:
            lines.append(f"It said last: {reaching.clip(got.said, reaching.SAID_CHARS)}")
        if w.note:
            lines.append(f"Your note: {w.note}")
        told = "\n\n".join(lines)
        self.deliver(g, self._watcher(w, g), messaging.update(w.id, target, name, how, told),
                     messaging.news(w.id, target, name, how, told))

    def _mark(self, n: int, **values: Any) -> None:
        mark_watch(n, **values)


# ---------------------------------------------------------------- the table

SCHEMA = """CREATE TABLE IF NOT EXISTS watches (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name   TEXT NOT NULL,
    watcher      TEXT NOT NULL,
    target       TEXT NOT NULL,
    note         TEXT NOT NULL DEFAULT '',
    created      REAL NOT NULL,
    seen_running INTEGER NOT NULL DEFAULT 0,
    fired        REAL NOT NULL DEFAULT 0,
    outcome      TEXT
)"""
# a watch's group is followed by the watch itself (coordination's `_regrouped`: with its actors when both move, ended
# when they part)
db.table("watches", SCHEMA, merged=db.STAY)

#: A watch's fields as the table names them, apart from its own names (the model's)
COLUMNS = {"group": "group_name"}


def _watch(r: sqlite3.Row) -> Watch:
    return Watch(id=r["id"], group=r["group_name"], watcher=r["watcher"], target=r["target"], note=r["note"] or "",
                 created=r["created"], seen_running=bool(r["seen_running"]), fired=r["fired"] or 0.0,
                 outcome=r["outcome"])


def _db() -> sqlite3.Connection:
    return db.write("watches", rows=True)


def add_watch(group: GroupId, watcher: str, target: str, note: str = "", seen_running: bool = False,
        created: Optional[float] = None) -> int:
    """A new watch, waiting -> its number."""
    conn = _db()
    try:
        return int(conn.execute("INSERT INTO watches (group_name, watcher, target, note, created, seen_running) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (group, watcher, target, note, time.time() if created is None else created,
                             int(seen_running))).lastrowid or 0)
    finally:
        conn.close()


def waiting_watches(watcher: Optional[str] = None) -> List[Watch]:
    """The watches not yet told, oldest first: every one's, or `watcher`'s. [] while there is no database."""
    if watcher is None and not db.exists():
        return []
    conn = _db()
    try:
        if watcher is None:
            rows = conn.execute("SELECT * FROM watches WHERE fired = 0 ORDER BY id").fetchall()
        else:
            rows = conn.execute("SELECT * FROM watches WHERE watcher = ? AND fired = 0 ORDER BY id",
                                (watcher,)).fetchall()
    finally:
        conn.close()
    return [_watch(r) for r in rows]


def drop_watch(n: int, watcher: str) -> bool:
    """`watcher`'s watch `n`, still waiting, dropped -> whether there was one."""
    conn = _db()
    try:
        return conn.execute("DELETE FROM watches WHERE id = ? AND watcher = ? AND fired = 0", (n, watcher)).rowcount > 0
    finally:
        conn.close()


def mark_watch(n: int, **values: Any) -> None:
    """Watch `n` changed: `seen_running`, `fired`, `outcome`, `group` (the model's names)."""
    if not values:
        return
    names = {COLUMNS.get(k, k): (int(v) if k == "seen_running" else v) for k, v in values.items()}
    unknown = set(names) - {"group_name", "seen_running", "fired", "outcome", "note"}
    if unknown:
        raise ValueError(f"no such field of a watch: {', '.join(sorted(unknown))}")
    conn = _db()
    try:
        conn.execute(f"UPDATE watches SET {', '.join(k + ' = ?' for k in names)} WHERE id = ?", (*names.values(), n))
    finally:
        conn.close()
