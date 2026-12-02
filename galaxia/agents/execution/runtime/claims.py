"""Which process has each session open (agents.db's `claims`: execution's since step 22.5b, context.db's `_open`
before): one per session, so two processes (a terminal, the platform's chat) never run it at once -- claimed by the
launcher as it starts the harness on a known session (launching.py's `claim`), and by each model call of a process the
relay could tell (Claude Code's hook), a holder that `yields` giving way to another's claim (`hold`: the runtime's,
between a platform agent's turns). A row whose process has ended holds nothing; a process holds one session. Where a
process cannot be told (no /proc: macOS), nothing is claimed (galaxia/utils/processes/recorded.py).

    claim(session, process, by)          `process` opens `session`, unless a live holder that does not yield has it
    hold(session, process, yields)       the holder yields to another's claim (idle) or not (a turn begins)
    holder(session)                      who has it open, and still runs
        (each `home=`: another home's -- a command run for a home it does not keep to: `galaxia <harness> --home`)
    told(group, home)                    a claim's change told to the home's change feed (the context service's
                                         `changed`, "open"): the agent service's follower hears it, the home read again

What the home shows of each holder is knowledge's to read (knowledge/agents/home_reads.py's `claimed`: this table, by
its SQL). None of a home's claims outlives a full restart -- every process that held one ends with it -- so the table
starts empty, and context.db's `_open` of before is read by nothing.
"""

import os
import signal
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple, cast

from galaxia.agents import db

TABLE = "claims"
db.table(TABLE, """CREATE TABLE IF NOT EXISTS claims (
    session     TEXT    PRIMARY KEY,   -- the session: its calls' `channel`
    pid         INTEGER NOT NULL,      -- the harness's process, and when it started
    pid_started TEXT    NOT NULL,      -- ("<boot id>:<start ticks>", as the read log has it)
    opened_at   TEXT    NOT NULL,
    opened_by   TEXT,                  -- what claimed it: "launcher", "call"
    yields      INTEGER NOT NULL DEFAULT 0   -- 1: idle, and gives way to another process's claim
)""")

WAIT = 0.25                     # the longest a change waits to be told: a connection's try (the change feed's own)


def now() -> str:
    """When a claim was made (UTC, ISO): one function, so a test holds it."""
    return datetime.now(timezone.utc).isoformat()


def _alive(pid: Any, started: Any) -> Optional[bool]:
    from galaxia.utils.processes import recorded        # (the supervisor's library: typed here, as read)
    alive: Optional[bool] = cast(Any, recorded).alive(pid, started, start_unreadable=False)
    return alive


def claim(session: str, process: Dict[str, Any], by: str, home: Optional[str] = None) -> Dict[str, Any]:
    """`process` ({"pid", "started"}) opens `session`: {"claimed": True}, and "took_over", the holder it stopped, when
    that one yielded (idle, `hold`). Refused while another process that still runs has it and does not yield:
    {"claimed": False, "holder": that one ({"pid", "started", "opened_at", "opened_by"})}, and nothing changes. A
    process holds one session: one it held before is let go."""
    pid, started = process["pid"], process["started"]
    out: Dict[str, Any] = {"claimed": True}
    with db.transaction(TABLE, root=home) as conn:     # read and write as one: two claims never both win
        row: Optional[Tuple[Any, ...]] = conn.execute(
            "SELECT pid, pid_started, opened_at, opened_by, yields FROM claims WHERE session = ?", (session,)).fetchone()
        if row is not None and (row[0], row[1]) != (pid, started) and _alive(row[0], row[1]) is not False:
            held: Dict[str, Any] = {"pid": row[0], "started": row[1], "opened_at": row[2], "opened_by": row[3]}
            if not row[4]:
                return {"claimed": False, "holder": held}    # (nothing written: committed as it is)
            try:                                 # idle, and yields: stopped, under the lock (its `hold` waits)
                os.kill(int(row[0]), signal.SIGTERM)
            except OSError:
                pass
            out["took_over"] = held
        conn.execute("DELETE FROM claims WHERE pid = ? AND pid_started = ? AND session != ?", (pid, started, session))
        if row is None or (row[0], row[1]) != (pid, started):
            conn.execute("INSERT OR REPLACE INTO claims (session, pid, pid_started, opened_at, opened_by, yields) "
                         "VALUES (?, ?, ?, ?, ?, 0)", (session, pid, started, now(), by))
    return out


def hold(session: str, process: Dict[str, Any], yields: bool, home: Optional[str] = None) -> bool:
    """`process`, which has `session` open, says whether it yields to another's claim (idle: it may be stopped) or not
    (a turn begins). Whether it still has the session: False when another took it (or it never had it)."""
    with db.transaction(TABLE, root=home) as conn:
        cur = conn.execute("UPDATE claims SET yields = ? WHERE session = ? AND pid = ? AND pid_started = ?",
                           (1 if yields else 0, session, process["pid"], process["started"]))
    return cur.rowcount == 1


def holder(session: str, home: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The process that has `session` open and still runs (`claim`'s), or None."""
    with db.reading(root=home) as conn:
        if conn is None or not db.has(conn, TABLE):
            return None
        row = conn.execute("SELECT pid, pid_started, opened_at, opened_by, yields FROM claims WHERE session = ?",
                           (session,)).fetchone()
    if row is None or _alive(row[0], row[1]) is False:
        return None
    return {"pid": row[0], "started": row[1], "opened_at": row[2], "opened_by": row[3], "yields": bool(row[4])}


# ---------------------------------------------------------------- told to the change feed

_clients: Dict[str, Any] = {}           # socket path -> this process's client of it
_lock = threading.Lock()


def told(group: Optional[str], home: Optional[str] = None) -> bool:
    """A claim's change told to the home's change feed -- the context service's `changed` ("open"; no property named:
    every stream of the group looks), a tell over one connection kept per process -- after it committed: True where the
    service took it. Never raises, never waits long (WAIT): one lost delays the home's update, never makes it wrong (the
    agent service's fallback check covers it)."""
    try:
        from galaxia.core import home as homes
        path = homes.context_socket(home or homes.galaxia())
        if not os.path.exists(path):
            return False
        from galaxia.agents.protocols import context_client
        from galaxia.utils import rpc
        with _lock:
            client = _clients.get(path)
            if client is None:
                client = _clients[path] = context_client.connect(path, lazy=True, connect_wait=WAIT, timeout=WAIT,
                                                                 name="claims")
        try:
            client.changed(what="open", group=group, at=time.time())
        except rpc.Error:
            return False
        return True
    except (OSError, ValueError, TypeError, sqlite3.Error):
        return False
