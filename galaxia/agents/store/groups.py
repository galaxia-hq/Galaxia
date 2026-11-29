"""A group's members: the ONE record of them is the log's, each channel's latest `group` event (DESIGN.md, "Step 19b":
Records) -- what context is built from (ag's policy reads the same records), and what the agent layer answers an
agent's group by (agents.py's Agent.group). A group's agents are no longer kept beside it: the agents table keeps the
group an agent was started in alone (`started_in`), its group until a record says otherwise.

Only in the home's one database (home.py's `merged`): with a database per group, an agent's group is its file, no
record is kept and nothing moves (`of` answers {}).

    of(conn)        {channel: its group}, as the database `conn` is on records them -- read again only once a `group`
                    record was added since (the last of their row ids, how many, and their sum)
    now()           the home's one database's; {} before there is one
    members(conn, group), alone(groups)    the channels of a group; the groups of one of the agents on their own

A database or table not there yet is nothing recorded; any other error (a database locked past its connection's
timeout) is raised."""

import json
import os
import sqlite3
import threading
from typing import Dict, List, Mapping, Optional, Set, Tuple

from galaxia.core.log import query  # the log's read schema: direct reads (step 19)

from . import home

GROUP = "group"                 # the record's event type
ALONE = "self:"                 # an agent on its own: its group of one, `self:<its channel>`

_kept: Dict[tuple, Tuple[tuple, Dict[str, Optional[str]]]] = {}   # (database file) -> (its records' mark, their groups)
_lock = threading.Lock()


def _missing(exc: sqlite3.OperationalError) -> bool:
    return str(exc).startswith(("no such table", "no such column"))


def payload(raw) -> Optional[dict]:
    """A `group` record's payload: {group, was, under, name, folder, ...}; None for one that is not an object."""
    try:
        got = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None
    return got if isinstance(got, dict) else None


#: The home's one database, read through one connection kept open (a new one parses the log's schema: half a
#: millisecond, on every agent's read): (its file's path, device and inode, the connection, its `data_version` when its
#: records were last read, what they said). `data_version` moves when another connection commits: unmoved, nothing new.
_home: Optional[tuple] = None
_home_lock = threading.Lock()


def now() -> Dict[str, Optional[str]]:
    """The home's one database's (module doc); {} before there is one."""
    global _home
    path = home.home_db()
    if not home.merged():
        return {}
    try:
        st = os.stat(path)
    except OSError:
        return {}
    key = (path, st.st_dev, st.st_ino)
    with _home_lock:
        if _home is None or _home[0] != key:
            if _home is not None:
                _home[1].close()
            _home = (key, sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=8, check_same_thread=False),
                     None, None)
        key, conn, version, groups = _home
        moved = conn.execute("PRAGMA data_version").fetchone()[0]
        if groups is not None and moved == version:
            return groups
        groups = of(conn)
        _home = (key, conn, moved, groups)
        return groups


def of(conn: sqlite3.Connection) -> Dict[str, Optional[str]]:
    """{channel: its group} as `conn`'s database records them (module doc). The caller's not to change."""
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    try:
        mark = tuple(conn.execute("SELECT max(e.row_id), count(*), total(e.row_id) FROM events e JOIN event_types t "
                                  "ON t.event_type_id = e.event_type_id WHERE t.name = ?", (GROUP,)).fetchone())
    except sqlite3.OperationalError as exc:
        if _missing(exc):
            return {}
        raise
    try:
        st = os.stat(path)
        key = (path, st.st_dev, st.st_ino)
    except OSError:                                # an in-memory or a temporary database: not kept
        key = None
    with _lock:
        got = _kept.get(key) if key else None
    if got and got[0] == mark:
        return got[1]
    groups = _read(conn)
    if key:
        with _lock:
            _kept[key] = (mark, groups)
    return groups


def _read(conn: sqlite3.Connection) -> Dict[str, Optional[str]]:
    if "p_channel" not in query.columns(conn):     # no channel's column yet: nothing recorded
        return {}
    groups: Dict[str, Optional[str]] = {}
    for ch, raw in conn.execute("SELECT e.p_channel, e.payload_json FROM events e JOIN event_types t "
                                "ON t.event_type_id = e.event_type_id WHERE t.name = ? AND e.p_channel IS NOT NULL "
                                "ORDER BY e.row_id", (GROUP,)):
        p = payload(raw)
        if p is not None:
            groups[ch] = p.get("group")
    return groups


def members(groups: Mapping[str, Optional[str]], group: str) -> Set[str]:
    """The channels whose latest record names `group`."""
    return {ch for ch, g in groups.items() if g == group}


def alone(groups: Mapping[str, Optional[str]]) -> List[str]:
    """The groups of one of the agents on their own (`self:<channel>`), by name."""
    return sorted({g for g in groups.values() if isinstance(g, str) and g.startswith(ALONE)})


def group_of(groups: Mapping[str, Optional[str]], *channels: Optional[str]) -> Optional[str]:
    """The group the first of `channels` that has a record is in; None: none has one."""
    for ch in channels:
        if ch and groups.get(ch):
            return groups[ch]
    return None
