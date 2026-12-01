"""When the reader last looked at each actor, kept in the application's own database
(<home>/galaxia.db, store.py: next to hiding.py's and saved.py's tables), so every platform on this home shows the same
actors FINISHED (the page: done since the reader last looked) -- at either address the page is opened at
(localhost, 127.0.0.1: each a browser storage of its own), in any browser, after a restart. Table `seen`,
one row per actor looked at:

    gatherer, channel   the actor
    last                its latest activity (the agent layer's `last`, in seconds, the server's clock) when looked at
    at                  when it was looked at (ISO, UTC)

A row only moves forward: a look at an older `last` (a page behind the server) keeps the newer one. No
table yet: no platform on this home has kept a look, and the page takes every actor as seen."""

from datetime import datetime, timezone
from typing import Dict, List, Optional

from . import store

SCHEMA = """CREATE TABLE IF NOT EXISTS seen (
    group_name TEXT NOT NULL,
    channel    TEXT NOT NULL,
    last       REAL NOT NULL,
    at         TEXT NOT NULL,
    PRIMARY KEY (group_name, channel)
)"""
store.table("seen", SCHEMA, actor="channel", merged=store.MOVE)


def stored() -> Optional[Dict[str, Dict[str, float]]]:
    """{gatherer: {channel: last}}, read-only: None when none was ever kept (no table yet: it is made by the first look)."""
    with store.reading() as conn:
        if conn is None or not store.has(conn, "seen"):
            return None
        found: Dict[str, Dict[str, float]] = {}
        for g, c, last in conn.execute("SELECT group_name, channel, last FROM seen ORDER BY group_name, channel"):
            found.setdefault(g, {})[c] = last
        return found


def look(looked: List) -> Dict[str, Dict[str, float]]:
    """Each of `looked`, [gatherer, channel, last], looked at with its `last`: every one seen, after."""
    rows = []
    at = datetime.now(timezone.utc).isoformat()
    for item in looked if isinstance(looked, list) else []:
        g, c, last = item if isinstance(item, list) and len(item) == 3 else (None, None, None)
        if not (g and c and isinstance(g, str) and isinstance(c, str)) \
                or not isinstance(last, (int, float)) or isinstance(last, bool):
            raise ValueError("each actor looked at is [gatherer, channel, last]")
        rows.append((g, c, float(last), at))
    if not rows:
        raise ValueError("which actors?")
    with store.transaction("seen") as conn:
        conn.executemany("INSERT INTO seen (group_name, channel, last, at) VALUES (?, ?, ?, ?) "
                         "ON CONFLICT (group_name, channel) DO UPDATE SET last = excluded.last, at = excluded.at "
                         "WHERE excluded.last > seen.last", rows)
    return stored() or {}
