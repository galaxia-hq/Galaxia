"""The agents this layer started, its one owner: table `sessions` of the agent layer's database (db.py), one row per
agent, typed in and out (the model's Agent; the runtime's sessions.py says what each field means and does):

    session_id       the agent's id                        harness, cwd, permission_mode, model, harness_id, started_as
    gatherer         the group it was STARTED IN (Agent.started_in): its group is the log's record (groups.py), this
                     only until it has one -- a move is a new record, never a change of this row; a merge renames it,
                     the group it names being gone
    created_at, turns, status, last_error, kept, ended     what the runtime last did with it
    role             the agent layer's own role of it: "coordinator", or NULL
    app, app_instance   the app's instance it is ATTACHED to (Attachment), apart from its role: NULL, none. A row from
                     before the two were apart kept its attachment in `role`, as JSON ({"app", "key"}, or {"<name>":
                     key}): taken out of it once, as the columns are added (`_split`)
    over             NOT THE AGENT LAYER'S: the application's record of the part of its list a coordinator agent is
                     over, kept in this table where it was until step 21's home move takes it to the application's own
                     database -- read and written by application_layer/server/folders/kept.py alone; never read or
                     written here (a coordinator agent's reach is its scope: scopes.py)

Nothing else reads or writes this table (but `over`, above): the agent layer asks these calls."""

import json
import sqlite3
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from galaxia.agents.model.agent import Agent, Attachment
from galaxia.agents.model.roles import role_of  # pyright: ignore[reportUnknownVariableType] - held (roles.py)

from . import db, groups, scopes
from galaxia.core import home

TABLE = "sessions"
SCHEMA = """CREATE TABLE IF NOT EXISTS sessions (
    session_id      TEXT PRIMARY KEY,
    gatherer        TEXT NOT NULL,
    harness         TEXT NOT NULL,
    cwd             TEXT NOT NULL,
    permission_mode TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    turns           INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL,
    last_error      TEXT,
    kept            REAL NOT NULL DEFAULT 0,
    model           TEXT,
    started_as      TEXT,
    ended           REAL NOT NULL DEFAULT 0,
    role            TEXT,
    over            TEXT,
    harness_id      TEXT,
    app             TEXT,
    app_instance    TEXT
)"""
COLUMNS = ("session_id", "gatherer", "harness", "cwd", "permission_mode", "created_at", "turns", "status", "last_error",
           "kept", "model", "started_as", "ended", "role", "harness_id", "app", "app_instance")   # (not `over`: module doc)
ADDED = (("kept", "REAL NOT NULL DEFAULT 0"), ("model", "TEXT"), ("started_as", "TEXT"),
         ("ended", "REAL NOT NULL DEFAULT 0"), ("role", "TEXT"), ("over", "TEXT"),
         ("harness_id", "TEXT"), ("app", "TEXT"), ("app_instance", "TEXT"))   # columns a table from before lacks
#: The model's names for the fields the table names otherwise
NAMES = {"id": "session_id", "started_in": "gatherer"}
#: What a change may set (`change`): the runtime's facts of what it did, and what an agent is
CHANGES = {"turns", "status", "last_error", "kept", "model", "ended", "role", "harness_id", "started_as", "attached"}


def _added(conn: sqlite3.Connection, column: str) -> None:
    if column == "ended":                # what had run and stopped, not kept: ended by now
        conn.execute("UPDATE sessions SET ended = ? WHERE status IN ('stopped', 'failed') AND kept = 0 AND turns > 0",
                     (time.time(),))
    elif column == "app_instance":       # (after `app`): the attachments taken out of the roles that held them
        _split(conn)


def _split(conn: sqlite3.Connection) -> None:
    """Each row whose role held an app's attachment (module doc): the attachment in its own columns, the role none."""
    rows = conn.execute("SELECT session_id, role FROM sessions WHERE role LIKE '{%'").fetchall()
    moved = [(got[0], got[1], r[0]) for r in rows for got in [role_of({"role": r[1]})] if got is not None]
    if moved:
        conn.executemany("UPDATE sessions SET app = ?, app_instance = ?, role = NULL WHERE session_id = ?", moved)


def _stays(conn: sqlite3.Connection, group: str, to: str, actors: Sequence[str]) -> None:
    """An agent moved to another group: its row as it was -- the move is the log's record (module doc)."""


db.table(TABLE, SCHEMA, added=ADDED, on_added=_added, actor="session_id", merged=db.MOVE, on_move=_stays)


def _agent(row: sqlite3.Row, recorded: Dict[str, Optional[str]]) -> Agent:
    r: Dict[str, Any] = dict(row)
    app, instance = r.get("app"), r.get("app_instance")
    started_in = r["gatherer"]
    return Agent(id=r["session_id"], group=groups.group_of(recorded, r["session_id"], r.get("started_as")) or started_in,
                 harness=r["harness"], cwd=r["cwd"], permission_mode=r["permission_mode"], created_at=r["created_at"],
                 turns=r["turns"], status=r["status"], last_error=r["last_error"], kept=r.get("kept") or 0,
                 model=r.get("model"), started_as=r.get("started_as"), ended=r.get("ended") or 0,
                 role=r.get("role"), attached=Attachment(app, instance) if app and instance else None,
                 harness_id=r.get("harness_id"), started_in=started_in)


def _recorded() -> Dict[str, Optional[str]]:
    """{channel: its group} as the log records them (groups.py): {} with a database per group."""
    return groups.now() if home.merged() else {}


def _db() -> sqlite3.Connection:
    return db.write(TABLE, rows=True)


def add(agent: Agent) -> Agent:
    """`agent` kept, its row made: its group as the one it is started in. -> it, as read back. ValueError for one
    whose role holds an attachment (a role is the agent layer's own: COORDINATOR or None)."""
    if agent.role is not None and agent.role.startswith("{"):
        raise ValueError("an app's attachment is no role: give it as `attached`")
    row = {"session_id": agent.id, "gatherer": agent.started_in or agent.group, "harness": agent.harness,
           "cwd": agent.cwd, "permission_mode": agent.permission_mode, "created_at": agent.created_at,
           "turns": agent.turns, "status": agent.status, "last_error": agent.last_error, "kept": agent.kept,
           "model": agent.model, "started_as": agent.started_as, "ended": agent.ended, "role": agent.role,
           "harness_id": agent.harness_id,
           "app": agent.attached.app if agent.attached else None,
           "app_instance": agent.attached.instance if agent.attached else None}
    conn = _db()
    try:
        conn.execute(f"INSERT INTO sessions ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                     tuple(row.values()))
    finally:
        conn.close()
    made = get(agent.id)
    assert made is not None, agent.id               # (its row, just made)
    return made


def get(agent_id: str) -> Optional[Agent]:
    """The agent kept under `agent_id`; None: none is."""
    conn = _db()
    try:
        r = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM sessions WHERE session_id = ?", (agent_id,)).fetchone()
    finally:
        conn.close()
    return _agent(r, _recorded()) if r else None


def every() -> List[Agent]:
    """Every agent kept, newest first, read-only: [] while there is no table."""
    with db.reading(rows=True) as conn:
        if conn is None or not db.has(conn, TABLE):
            return []
        have = db.columns(conn, TABLE)      # a table from before columns were added (read before any write added them)
        rows = conn.execute(f"SELECT {', '.join(c for c in COLUMNS if c in have)} FROM sessions "
                            "ORDER BY created_at DESC").fetchall()
    recorded = _recorded()
    return [_agent(r, recorded) for r in rows]


def change(agent_id: str, **values: Any) -> Optional[Agent]:
    """The agent's fields changed (CHANGES, the model's names; `attached` an Attachment or None) -> it after; None for
    one not kept."""
    unknown = set(values) - CHANGES
    if unknown:
        raise ValueError(f"no such field of an agent to change: {', '.join(sorted(unknown))}")
    if "role" in values and str(values["role"] or "").startswith("{"):
        raise ValueError("an app's attachment is no role: give it as `attached`")
    columns = {k: v for k, v in values.items() if k != "attached"}
    if "attached" in values:
        a = values["attached"]
        columns.update(app=a.app if a else None, app_instance=a.instance if a else None)
    if columns:
        conn = _db()
        try:
            conn.execute(f"UPDATE sessions SET {', '.join(k + ' = ?' for k in columns)} WHERE session_id = ?",
                         (*columns.values(), agent_id))
        finally:
            conn.close()
    return get(agent_id)


def attach(attachments: Iterable[Tuple[str, Optional[Attachment]]]) -> None:
    """Each agent given its attachment, in one transaction: [(its id, the Attachment or None)]."""
    rows = [(a.app if a else None, a.instance if a else None, agent_id) for agent_id, a in attachments]
    if rows:
        with db.transaction(TABLE) as conn:
            conn.executemany("UPDATE sessions SET app = ?, app_instance = ? WHERE session_id = ?", rows)


def left_running(held: Iterable[str], at: Optional[float] = None) -> Tuple[List[str], Set[str]]:
    """What a process from before left running -- starting, running, idle or in a terminal -- that is not `held` (the
    supervisor holds it on), stopped and kept as of `at`: (those ids, every agent's id)."""
    held = set(held)
    conn = _db()
    try:
        running = [r[0] for r in conn.execute(
            "SELECT session_id FROM sessions WHERE status IN ('starting', 'running', 'idle', 'terminal')")]
        known = {r[0] for r in conn.execute("SELECT session_id FROM sessions")}
        stopped = [sid for sid in running if sid not in held]
        conn.executemany("UPDATE sessions SET status = 'stopped', kept = ? WHERE session_id = ?",
                         [(time.time() if at is None else at, sid) for sid in stopped])
    finally:
        conn.close()
    return stopped, known


def discard(conn: sqlite3.Connection, agent: Agent) -> None:
    """In `conn`'s transaction: the agent's row gone, with every row the agent layer keeps of it as an actor
    (db.py's `discard_actor`, by the group its row names) and its scope (scopes.py)."""
    db.discard_actor(conn, agent.started_in, agent.id)
    scopes.forget(conn, agent.id)


def aliases(rows: Iterable[Mapping[str, Any]]) -> Dict[str, str]:
    """{the id an agent was started under: its id} of the sessions `rows` that have one (`started_as`: a codex
    session's thread, as it was first named)."""
    return {r["started_as"]: r["session_id"] for r in rows if r.get("started_as")}


def named(rows: Sequence[Mapping[str, Any]], ref: str, known: Iterable[str] = (),
          start: bool = True) -> Tuple[Optional[Mapping[str, Any]], bool]:
    """The session of `rows` (sessions as the registry lists them) the id `ref` names -- the one rule for every match of
    an agent by its id (DESIGN.md, "Step 20c"): a whole id, or the id one was started under; else, `ref` a whole id
    among `known` (agents seen in the log, not run here), none of the sessions; only then, `start`, the start of one
    session's id (or of the id it was started under), where it names that one alone (`galaxia actors --as <start>`).
    -> (the session, or None; whether `ref` was found whole -- among the rows or `known`)."""
    whole = next((r for r in rows if ref in (r["session_id"], r.get("started_as"))), None)
    if whole is not None:
        return whole, True
    if ref in set(known):
        return None, True
    if not start or not ref:
        return None, False
    some = [r for r in rows if r["session_id"].startswith(ref) or (r.get("started_as") or "").startswith(ref)]
    return (some[0] if len(some) == 1 else None), False


def as_json(agent: Agent) -> str:
    """The agent's row as JSON (a log line's)."""
    return json.dumps(agent.session(), sort_keys=True)
