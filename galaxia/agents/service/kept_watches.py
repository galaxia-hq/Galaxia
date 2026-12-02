"""The watches (`galaxia actors when`), its one owner: table `watches` of the agent layer's database (db.py), one row per
watch, typed in and out (the model's Watch):

    id            its number
    group_name    the group it was asked in: the watched actor's (followed as the actor moves: coordination's
                  `_regrouped`; it is no group's row to move with a merge, so a merge leaves it)
    watcher       who asked: an actor, or a coordinator agent
    target        whom it watches
    note          what the watcher wrote with it
    created       when it was asked
    seen_running  whether the target was seen at work since
    fired         when the watcher was told (0: still waiting)
    outcome       what became of it: "telling", "told", "moved", or why it was not told"""

import sqlite3
import time
from typing import Any, List, Optional

from galaxia.agents.model.watch import Watch
from galaxia.agents.model.agent import GroupId

from . import db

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


def add(group: GroupId, watcher: str, target: str, note: str = "", seen_running: bool = False,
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


def waiting(watcher: Optional[str] = None) -> List[Watch]:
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


def drop(n: int, watcher: str) -> bool:
    """`watcher`'s watch `n`, still waiting, dropped -> whether there was one."""
    conn = _db()
    try:
        return conn.execute("DELETE FROM watches WHERE id = ? AND watcher = ? AND fired = 0", (n, watcher)).rowcount > 0
    finally:
        conn.close()


def mark(n: int, **values: Any) -> None:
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
