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
them, or ends; a coordinator agent's, once the actor leaves its scope (`looks`, which `check` acts on).

    Watches(reacher, deliver, organization)    `reacher`: organization's (protocols/organization.py's Reaching);
                                 `deliver(group, to, body, sender)`: a message typed into an agent's terminal, who it
                                 is from kept beside it (actors.py's: a watch's news, messages.py's `news`);
                                 `organization`: where each actor is now (its `now`)
"""

import sqlite3
import time
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, List, Optional, Tuple

from galaxia.agents.service import listing, messages as messaging
from galaxia.agents.organization import reach as reaching
from galaxia.agents.model import status as status_words
from galaxia.agents.model.agent import GroupId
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
HANDING = "handing "             # (37.3b) a watch's outcome while handed out to the galaxia app, not yet kept by it:
#                                  "handing <when>|<its outcome before>" -- not looked at here for HANDING_BOUND
HANDING_BOUND = 120.0            # seconds a hand-out the app has not kept holds the watch, before it is ours again


def handing(w: Watch, now: Optional[float] = None) -> Tuple[bool, Watch]:
    """(37.3b) Whether the watch `w` is handed out to the galaxia app now (HANDING, within HANDING_BOUND): its owner,
    not this table's look -- and `w` as it was before it was handed out (its own outcome: a DUE's status kept)."""
    outcome = w.outcome or ""
    if not outcome.startswith(HANDING):
        return False, w
    when, _, before = outcome[len(HANDING):].partition("|")
    try:
        at = float(when)
    except ValueError:
        at = 0.0
    held = (time.time() if now is None else now) - at < HANDING_BOUND
    return held, replace(w, outcome=before or None)


def over(status: Optional[str], seen_running: bool, since: float, now: float) -> bool:
    """Whether an actor of `status` is done (module doc): not at work (BUSY), after it was seen at work, or WATCH_GRACE
    seconds after `since` never seen at work -- what a watch's telling and a wait's end (waits.py) wait for."""
    return status not in BUSY and (seen_running or now - since >= WATCH_GRACE)


def _due(w: Watch) -> Optional[str]:
    """The status a watch's target was over with, when its watcher could not be told then (DUE); else None."""
    outcome = w.outcome or ""
    return outcome[len(DUE):].split(":", 1)[0] or None if outcome.startswith(DUE) else None


@dataclass
class Look:
    """What a look at one watch found (Watches' `looks`): its `group` and `seen_running` as they are now; its target
    over -- `tell`, the status its watcher is told of -- or the watch ended by a move -- `moved`, what its watcher is
    told, in `told_in`; else nothing to tell yet. `target`: the target as read (for the telling)."""
    id: int
    group: str
    seen_running: bool
    tell: Optional[str] = None
    moved: Optional[str] = None
    told_in: Optional[str] = None
    target: Optional[HomeAgent] = field(default=None, compare=False, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "group": self.group, "seen_running": self.seen_running, "tell": self.tell,
                "moved": self.moved, "told_in": self.told_in}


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
        """The watches whose watcher was told now: their numbers. What each look found (`looks`), done here: the
        watches kept in this table (before step 37.3b's handover)."""
        now = time.time() if now is None else now
        waiting = [w for held, w in (handing(w, now) for w in waiting_watches()) if not held]   # (37.3b: one owner)
        if not waiting:
            return []
        told: List[int] = []
        by_id = {w.id: w for w in waiting}
        for look in self.looks(waiting, now):
            w = by_id[look.id]
            if look.moved is not None:
                self._mark(w.id, fired=now, outcome="moved")
                try:
                    self.tell_moved(w, look.moved, look.told_in or w.group)
                except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
                    self._mark(w.id, outcome=f"moved, not told: {exc}"[:300])
                told.append(w.id)
                continue
            if look.group != w.group:
                self._mark(w.id, group=look.group)
            if look.seen_running and not w.seen_running:
                self._mark(w.id, seen_running=True)
            if look.tell is None:
                continue
            self._mark(w.id, fired=now, outcome="telling")       # once: a slow message is not sent twice
            try:
                self._tell(w, look.target, look.tell)
                self._mark(w.id, outcome="told")
            except NotAtBox as exc:     # nothing typed: a dialog, a draft in its box -- told at a later look
                self._mark(w.id, fired=0, outcome=f"{DUE}{look.tell}: {exc}"[:300])
                continue
            except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
                self._mark(w.id, outcome=f"not told: {exc}"[:300])
            told.append(w.id)
        return told

    def looks(self, waiting: List[Watch], now: float) -> List["Look"]:
        """What a look at each watch of `waiting` finds now, nothing done (37.3a: what `check` does of it, and what the
        galaxia app asks of the watches it keeps -- AgentAPI's `watch_look`). A target is done once it no longer works
        (`over`); one before, its watcher's box busy then, is told now as it was then (`_due`). A watch whose target or
        watcher changed group since it was made: both in one group again, it goes with them (its `group`); apart, it
        ends, the watcher told only that (`moved`, `told_in`). A coordinator agent's: while its scope covers the actor
        (in the actor's group, should it have moved); left it, it ends so."""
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
        now_in = self.organization.now()   # the home's one database: where each actor is now (a move between groups)
        watching = {r.agent.id: r.agent for r in started if r.agent.role == reaching.COORDINATOR}
        sc = self.reacher.scopes(started) if any(w.watcher in watching for w in waiting) else None
        out: List[Look] = []
        for w in waiting:
            target = now_as.get(w.target, w.target)
            group = w.group
            if w.watcher in watching:             # a coordinator agent's: while its scope covers the actor
                row = watching[w.watcher]
                g = now_in.get(target) or w.group
                started_as = next((r.agent.started_as for r in started if r.agent.id == w.target), None)
                assert sc is not None
                if not sc.covers(sc.of(row.id), w.target, g, started_as):
                    out.append(Look(w.id, w.group, w.seen_running, moved="it left your scope, so this watch has ended",
                                    told_in=row.group))
                    continue
                group = g
            else:
                target_in, watcher_in = now_in.get(target) or w.group, now_in.get(w.watcher) or w.group
                if target_in != w.group or watcher_in != w.group:
                    if target_in != watcher_in:
                        how = "it left your group, so this watch has ended" if watcher_in == w.group else \
                            "you left its group, so this watch has ended"
                        out.append(Look(w.id, w.group, w.seen_running, moved=how, told_in=watcher_in))
                        continue
                    group = target_in
            if w.group not in by_group:
                out.append(Look(w.id, group, w.seen_running))
                continue
            a = by_group[w.group].get(target)
            due = _due(w)                    # over before, its watcher's box busy then: told now, as it was then
            busy = a is not None and a.status in BUSY
            seen = w.seen_running or (busy and not due)
            if not due and not over(a.status if a is not None else None, w.seen_running, w.created, now):
                out.append(Look(w.id, group, seen))
                continue
            status = due or (a.status if a is not None else None) or status_words.CLOSED
            out.append(Look(w.id, group, seen, tell=status, target=a))
        return out

    def tell_look(self, w: Watch, tell: Optional[str], moved: Optional[str], told_in: Optional[str]) -> None:
        """A look's telling done (37.3a: AgentAPI's `watch_tell`, for a watch the galaxia app keeps): its target over,
        `tell` its status, as `check` tells it -- what it was asked, what it said last, the watcher's note; or the watch
        ended by a move, `moved` the words, told in `told_in`. NotAtBox where the watcher's box cannot take it."""
        if moved is not None:
            self.tell_moved(w, moved, told_in or w.group)
            return
        started = self.reacher.started.list()
        target = kept_agents.aliases(r.agent for r in started).get(w.target, w.target)
        found = {a.id: a for a in self.reacher.records.of(w.group, {target}, started)}
        self._tell(w, found.get(target), tell)

    def tell_moved(self, w: Watch, how: str, g: str) -> None:
        """The watch ended by a move: its watcher told only that, in its group `g`."""
        self.deliver(g, self._watcher(w, g), messaging.update(w.id, w.target, None, how, ""),
                     messaging.news(w.id, w.target, None, how, ""))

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
# a watch's group is followed by the watch itself (Watches' `looks`: with its actors when both move, ended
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


def next_watch_number() -> int:
    """(37.3a) The number after the highest any watch ever had here (the table's AUTOINCREMENT's), 1 for none: where
    the galaxia app's numbers go on from, once the watches are handed over."""
    if not db.exists():
        return 1
    conn = _db()
    try:
        row = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'watches'").fetchone()
        top = conn.execute("SELECT MAX(id) FROM watches").fetchone()
    finally:
        conn.close()
    return max(int(row[0]) if row and row[0] is not None else 0, int(top[0] or 0) if top else 0) + 1


def hand_out(now: Optional[float] = None) -> List[Watch]:
    """(37.3b) The watches still waiting, handed out to the galaxia app -- each marked HANDING in the same transaction,
    so this table's look leaves it to the app (`check`), until the app says it keeps it (`hand_watches`) or
    HANDING_BOUND passes -> each as it was before (its own outcome), word for word. One handed out before and not yet
    kept: handed out again, its bound started anew."""
    if not db.exists():
        return []
    t = time.time() if now is None else now
    conn = _db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        out: List[Watch] = []
        for r in conn.execute("SELECT * FROM watches WHERE fired = 0 ORDER BY id").fetchall():
            _, w = handing(_watch(r), t)
            conn.execute("UPDATE watches SET outcome = ? WHERE id = ? AND fired = 0",
                         (f"{HANDING}{t}|{w.outcome or ''}", w.id))
            out.append(w)
        conn.execute("COMMIT")
        return out
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def hand_watches(ids: List[int], now: Optional[float] = None) -> List[int]:
    """(37.3a) The watches `ids` still waiting marked handed over (fired now, outcome "handed"): no longer looked at
    here -> those marked."""
    if not ids or not db.exists():
        return []
    conn = _db()
    try:
        marked: List[int] = []
        for n in ids:
            if conn.execute("UPDATE watches SET fired = ?, outcome = 'handed' WHERE id = ? AND fired = 0",
                            (time.time() if now is None else now, int(n))).rowcount:
                marked.append(int(n))
        return marked
    finally:
        conn.close()


def watch_of(d: Dict[str, Any]) -> Watch:
    """(37.3a) A watch as the galaxia app keeps it ({id, group, watcher, target, note, created, seen_running,
    outcome}), as the model's Watch."""
    return Watch(id=int(d["id"]), group=str(d.get("group") or ""), watcher=str(d["watcher"]), target=str(d["target"]),
                 note=str(d.get("note") or ""), created=float(d.get("created") or 0.0),
                 seen_running=bool(d.get("seen_running")), fired=0.0, outcome=d.get("outcome"))


def watch_dict(w: Watch) -> Dict[str, Any]:
    """(37.3a) A watch of the table as the galaxia app keeps it (`watch_of`'s other way)."""
    return {"id": w.id, "group": w.group, "watcher": w.watcher, "target": w.target, "note": w.note,
            "created": w.created, "seen_running": w.seen_running, "outcome": w.outcome}
