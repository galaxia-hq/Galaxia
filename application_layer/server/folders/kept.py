"""THE ONE ADAPTER (DESIGN.md, "Folders out"; deleted at step 21): where the list's folders are kept until step 21's
one-time home move, read and written there -- by this module alone, the one exception to "the application never opens
the agent layer's own folder" (tests/test_layers.py). Everything else of the platform's folders asks it.

Where they are:

  - IN THE HOME'S ONE DATABASE (`merged`: ag's context.db once `ag home merge` made it), the folders in groups are the
    log's records, read through core's query library and written through core's log service (core's log/writes.py):

        folder      no channel's: {id, group, parent, name, at, closed} -- the folder as it is now, in the group
                    `group`; {id, gone: true}, deleted. The latest of an id wins.
        group       in an actor's channel: {group, was, folder} -- `folder` its folder's id, none at its group's top. The
                    agent layer's record of a move has no `folder` (its group's top); one that only files an actor has
                    `was` its `group`: no move, nothing rebuilt (ag's policy reads `was`).
        filed       no channel's: {item, group, folder} -- an app's instance ("app:<id>", as the list has it) in a folder;
                    an app is no conversation, so it has no `group` record. Or a whole GROUP ("group:<name>", an actor
                    on its own's too, `self:<channel>`) placed in a folder of another group -- keeping its own group: a
                    group inside that folder -- `group` "" when at the list's top. The latest of an item wins.

    A change is made as in a database -- on a copy of the tree in memory, by the same code (`change_in_group`) -- and
    what it changed put in at once (`put`): a FolderError, and nothing kept, if the log did not take it.

  - IN THE AGENT LAYER'S DATABASE (<home>/agent_layer/agent.db), through this module's own connection to it, its
    statements naming what they touch:

        gatherer_folders, gatherers_filed   the folders above groups, and the groups in them (of_groups.py)
        folders, filed                      a home with a database per group: its folders in groups, and the actors in
                                            them -- copied once into the records above when the home is merged
                                            (`copy_in`; folders_in_home marks it done), no longer read then
        sessions.over                       the part of the list a coordinator agent is over (`overs`): "all",
                                            "groups:<id>", "folder:<id>"; NULL, its group's -- a column of the agent
                                            layer's own table that the agent layer neither reads nor writes
        sessions.app, app_instance, role    the app instance each agent an app started was started for, as the agent
                                            layer kept it before the attachments were the platform's (`app_agents`,
                                            step 20c's phase 5): read only, once at the platform's start, into the
                                            app host's records (own_agents.py)

What step 21 moves into the platform's own database (galaxia.db): `folders`, `filed`, `gatherer_folders` and
`gatherers_filed` as they are; the `folder`/`filed` records and the `folder` field of the `group` records as rows of
`folders` and `filed` (each item's latest); `sessions.over` as the platform's record of which coordinator agent is over
which folder; `sessions.app`, `app_instance` and an old role's JSON dropped (own_agents.py has them by then). Then this
module goes, and its callers read galaxia.db's tables."""

import contextlib
import json
import os
import secrets
import sqlite3
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from galaxia.core.log import query
from galaxia.core.log.writes import LOG_DOWN, NoLog, NotWritten, Writes

from .. import galaxia_home
from .errors import FolderError

FOLDER, GROUP, FILED = "folder", "group", "filed"
TYPES = (GROUP, FOLDER, FILED)
APP = "app:"                    # an app's instance in a folder (the list's item), kept by a FILED record
PLACED = "group:"               # a group placed in another group's folder, kept by a FILED record
COPIED = "folders_in_home"      # the agent layer's database's: when its folders were copied into the home's one database
TIMEOUT = 8                     # seconds a connection waits on another's lock
RETRY_FOR = 30.0                # how long a write is tried again while the log service is down (restarting)
#: Whether the home runs a log service to write through (the server's, as its app host's: True when it does); None,
#: where its socket is (core's Writes).
SERVICE: Optional[bool] = None

IN_GROUPS = (
    """CREATE TABLE IF NOT EXISTS folders (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    gatherer TEXT NOT NULL,
    parent   INTEGER,
    name     TEXT NOT NULL,
    at       TEXT NOT NULL,
    closed   TEXT
)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS folders_named ON folders (gatherer, ifnull(parent, 0), name COLLATE NOCASE)",
    """CREATE TABLE IF NOT EXISTS filed (
    gatherer TEXT NOT NULL,
    channel  TEXT NOT NULL,
    folder   INTEGER NOT NULL,
    at       TEXT NOT NULL,
    PRIMARY KEY (gatherer, channel)
)""",
)
OF_GROUPS = (
    """CREATE TABLE IF NOT EXISTS gatherer_folders (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    parent INTEGER,
    name   TEXT NOT NULL,
    at     TEXT NOT NULL
)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS gatherer_folders_named ON gatherer_folders (ifnull(parent, 0), name COLLATE NOCASE)",
    """CREATE TABLE IF NOT EXISTS gatherers_filed (
    gatherer TEXT PRIMARY KEY,
    folder   INTEGER NOT NULL,
    at       TEXT NOT NULL
)""",
)
MARKED = f"CREATE TABLE IF NOT EXISTS {COPIED} (at TEXT NOT NULL)"

_copied: set = set()            # the databases whose folders are copied in, as seen by this process
_writes: Dict[str, Writes] = {}
_lock = threading.Lock()


def _now() -> str:
    """Now (ISO, UTC), by time.time(): the clock an actor's activity is told by, which a folder's `closed` is compared with."""
    return datetime.fromtimestamp(time.time(), timezone.utc).isoformat()


# ---- where

def one_database() -> str:
    """The home's one database: ag's, where every group's log is once the home is merged."""
    return os.path.join(galaxia_home.home(), "ag", "context.db")


def merged() -> bool:
    """Whether every group's log is in the home's one database."""
    return os.path.isfile(one_database())


def agents_database() -> str:
    """The agent layer's database, where the folders above groups and the coordinator agents' nodes are kept until
    step 21 (module doc)."""
    return os.path.join(galaxia_home.home(), "agent_layer", "agent.db")


def _has(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def _columns(conn: sqlite3.Connection, name: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({name})")}


def _reading() -> Optional[sqlite3.Connection]:
    """The agent layer's database, read-only; None while there is none."""
    path = agents_database()
    if not os.path.exists(path):
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=TIMEOUT)


def _writing(*schema: str) -> sqlite3.Connection:
    """The agent layer's database for a change (autocommit), `schema`'s tables made first."""
    path = agents_database()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=TIMEOUT, isolation_level=None)
    try:
        for statement in schema:
            conn.execute(statement)
        if any("TABLE IF NOT EXISTS folders " in s for s in schema) and "closed" not in _columns(conn, "folders"):
            conn.execute("ALTER TABLE folders ADD COLUMN closed TEXT")     # (a table from before folders closed)
    except BaseException:
        conn.close()
        raise
    return conn


def _transaction(schema: Tuple[str, ...], do):
    """`do(conn)` on the agent layer's database, in a transaction of its own (BEGIN IMMEDIATE), rolled back if it
    raises."""
    conn = _writing(*schema)
    try:
        conn.execute("BEGIN IMMEDIATE")
        got = do(conn)
        conn.execute("COMMIT")
        return got
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


# ---- the records (the home's one database)

@dataclass
class Records:
    """What the log's records say of the list (module doc): the folders there are, where each item is, the highest
    folder id ever kept (gone or not: the next is made above it), and when what each group holds of the list last
    changed (its `folder` and `filed` records: the agent layer tells of its `group` records' own)."""
    folders: Dict[int, dict] = field(default_factory=dict)
    placed: Dict[str, Tuple[str, Optional[int]]] = field(default_factory=dict)
    top: int = 0
    changed: Dict[str, float] = field(default_factory=dict)


NONE = Records()
_kept: Dict[tuple, Tuple[tuple, Records]] = {}     # (database file) -> (what its records were then, what they said)


def _payload(raw) -> Optional[dict]:
    try:
        got = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None
    return got if isinstance(got, dict) else None


def _seconds(value) -> Optional[float]:
    if value is None:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()


_once = threading.local()      # within `one_read`: [the records read there, or None before]


@contextlib.contextmanager
def one_read():
    """Within it (on this thread), the records read once (`records`): what one read of the home asks of them --
    the folders, the places, when each group's changed -- all from the same read."""
    if getattr(_once, "held", None) is not None:
        yield
        return
    _once.held = [None]
    try:
        yield
    finally:
        _once.held = None


def records() -> Records:
    """The home's one database's records of the list, read again only once a record of their types has been added
    since (the last of their row ids, how many, and their sum); NONE before there is one. A database or table not
    there yet is nothing read; any other error (a database locked past the timeout) is raised. Within `one_read`,
    the first read's."""
    held = getattr(_once, "held", None)
    if held is not None and held[0] is not None:
        return held[0]
    if not merged():
        return NONE
    conn = query.connect(one_database(), TIMEOUT)
    try:
        got = _of(conn)
    finally:
        conn.close()
    if held is not None:
        held[0] = got
    return got


def _missing(exc: sqlite3.OperationalError) -> bool:
    return str(exc).startswith(("no such table", "no such column"))


def _of(conn: sqlite3.Connection) -> Records:
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    marks = ", ".join("?" * len(TYPES))
    try:
        mark = tuple(conn.execute(f"SELECT max(e.row_id), count(*), total(e.row_id) FROM events e JOIN event_types t "
                                  f"ON t.event_type_id = e.event_type_id WHERE t.name IN ({marks})", TYPES).fetchone())
    except sqlite3.OperationalError as exc:
        if _missing(exc):
            return NONE
        raise
    try:
        st = os.stat(path)
        key = (path, st.st_dev, st.st_ino)
    except OSError:
        key = None
    with _lock:
        got = _kept.get(key) if key else None
    if got and got[0] == mark:
        return got[1]
    read = _read(conn)
    if key:
        with _lock:
            _kept[key] = (mark, read)
    return read


def _read(conn: sqlite3.Connection) -> Records:
    if "p_channel" not in query.columns(conn):     # no channel's column yet: nothing placed
        return NONE
    r = Records()
    marks = ", ".join("?" * len(TYPES))
    for kind, ch, raw, at in conn.execute(
            f"SELECT t.name, e.p_channel, e.payload_json, e.inserted_at FROM events e JOIN event_types t "
            f"ON t.event_type_id = e.event_type_id WHERE t.name IN ({marks}) ORDER BY e.row_id", TYPES):
        payload = _payload(raw)
        if payload is None:
            continue
        if kind in (FOLDER, FILED):
            when = _seconds(at)
            for name in (payload.get("group"), payload.get("was")):
                if isinstance(name, str) and name and when:
                    r.changed[name] = max(r.changed.get(name, 0.0), when)
        folder = payload.get("folder")
        folder = folder if isinstance(folder, int) else None
        if kind == GROUP and ch is not None:
            r.placed[ch] = (str(payload.get("group") or ""), folder)
        elif kind == FOLDER and ch is None and isinstance(payload.get("id"), int):
            fid = payload["id"]
            r.top = max(r.top, fid)
            if payload.get("gone"):
                r.folders.pop(fid, None)
            else:
                r.folders[fid] = {k: payload.get(k) for k in ("id", "group", "parent", "name", "at", "closed")}
        elif kind == FILED and ch is None and str(payload.get("item") or "").startswith((APP, PLACED)):
            r.placed[payload["item"]] = (str(payload.get("group") or ""), folder)
    return r


def _writer() -> Writes:
    home = galaxia_home.home()
    with _lock:
        w = _writes.get(home)
        if w is None or w.service != SERVICE:
            w = _writes[home] = Writes(home, service=SERVICE)
        return w


def put(group: str, events: List[dict]) -> None:
    """`events` put in the log, as `group`'s writes, in one request -- tried again while the log service is down,
    RETRY_FOR seconds at most. FolderError if it did not take them."""
    if not events:
        return
    end, wait = time.monotonic() + RETRY_FOR, 0.05
    while True:
        try:
            _writer().insert(group, events)
            return
        except NotWritten as exc:
            if LOG_DOWN in str(exc) and time.monotonic() + wait <= end:
                time.sleep(wait)
                wait = min(wait * 2, 1.0)
                continue
            raise FolderError(f"ag couldn't save the change ({exc})") from None
        except (NoLog, ValueError) as exc:
            raise FolderError(f"ag couldn't save the change ({exc})") from None


def folder_event(fid: int, row: Optional[tuple], tag: Optional[str] = None) -> dict:
    """A folder's record: as it is now, `row` (group, parent, name, at, closed); None: deleted."""
    payload = ({"id": fid, "gone": True} if row is None else
               {"id": fid, "group": row[0], "parent": row[1], "name": row[2], "at": row[3], "closed": row[4]})
    return {"type": FOLDER, "id": f"{FOLDER}:{fid}:{tag or secrets.token_hex(6)}", "payload": payload}


def filed_event(group: str, item: str, folder: Optional[int], tag: Optional[str] = None) -> dict:
    """An app's instance, or a group placed in another's folder (`placed_event`), in `group`'s folder `folder`."""
    return {"type": FILED, "id": f"{FILED}:{item}:{tag or secrets.token_hex(6)}",
            "payload": {"item": item, "group": group, "folder": folder}}


def group_event(group: str, channel: str, folder: Optional[int], tag: Optional[str] = None) -> dict:
    """An actor filed in its group's folder (None: its top): a `group` record that moves nothing (`was` its group)."""
    # its id names the channel: a read returns an id once, whatever its channel
    return {"type": GROUP, "id": f"{GROUP}:{channel}:{tag or secrets.token_hex(6)}", "properties": {"channel": channel},
            "payload": {"group": group, "was": group, "folder": folder}}


def placed_event(group: str, key: str, folder: Optional[int], tag: Optional[str] = None) -> dict:
    """Where an item of the list is: an actor's `group` record, an app's or a group's `filed` one."""
    return (filed_event if key.startswith((APP, PLACED)) else group_event)(group, key, folder, tag)


def _filed(kept: Dict[int, dict], placed: Dict[str, tuple]) -> List[tuple]:
    """(group, channel, folder id) of each actor in a folder of its own group."""
    return [(g, ch, f) for ch, (g, f) in placed.items() if f in kept and kept[f]["group"] == g and not ch.startswith(PLACED)]


def _tree(conn: sqlite3.Connection) -> tuple:
    """({id: (group, parent, name, at, closed)}, {(group, channel): folder id}) as `conn` has them."""
    return ({r[0]: tuple(r[1:]) for r in conn.execute("SELECT id, gatherer, parent, name, at, closed FROM folders")},
            {(g, c): f for g, c, f in conn.execute("SELECT gatherer, channel, folder FROM filed")})


def _change_in_home(group: str, do):
    """`do(conn)` on the home's tree, copied into memory, and what it changed put in (module doc)."""
    copy_in()
    r = records()
    kept, placed, top = {fid: dict(f) for fid, f in r.folders.items()}, dict(r.placed), r.top
    conn = sqlite3.connect(":memory:", isolation_level=None)
    try:
        for statement in IN_GROUPS:
            if not statement.lstrip().upper().startswith("CREATE UNIQUE INDEX"):   # names are checked by the caller
                conn.execute(statement)
        conn.executemany("INSERT INTO folders (id, gatherer, parent, name, at, closed) VALUES (?, ?, ?, ?, ?, ?)",
                         [(f["id"], str(f["group"]), f["parent"], str(f["name"]), f["at"] or _now(), f["closed"])
                          for f in kept.values()])
        conn.execute("DELETE FROM sqlite_sequence WHERE name = 'folders'")               # an id is never used again
        conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('folders', ?)", (max([top, *kept]),))
        conn.executemany("INSERT INTO filed (gatherer, channel, folder, at) VALUES (?, ?, ?, '')", _filed(kept, placed))
        before = _tree(conn)
        conn.execute("BEGIN")
        got = do(conn)
        conn.execute("COMMIT")
        after = _tree(conn)
    finally:
        conn.close()
    events = [folder_event(fid, after[0].get(fid)) for fid in sorted(set(before[0]) | set(after[0]))
              if before[0].get(fid) != after[0].get(fid)]
    events += [placed_event(g, c, after[1].get((g, c))) for g, c in sorted(set(before[1]) | set(after[1]))
               if before[1].get((g, c)) != after[1].get((g, c))]
    put(group, events)
    return got


def change_in_group(group: str, do):
    """`do(conn)` on a connection holding the folders in groups as tables (`folders`, `filed`: IN_GROUPS), in a
    transaction of its own, rolled back if it raises -> what it answers: the home's one database's records changed as
    it changed them (`_change_in_home`), else the agent layer's database's tables."""
    if merged():
        return _change_in_home(group, do)
    return _transaction(IN_GROUPS, do)


def in_groups() -> Dict[str, dict]:
    """{group: {folders: [{id, parent, name, closed}] (by name, whatever its case), filed: {channel: folder id}}}, of
    every group with a folder: {} when there is none yet -- the records' in the home's one database (module doc)."""
    if merged():
        copy_in()
        r = records()
        found: Dict[str, dict] = {}
        for f in sorted(r.folders.values(), key=lambda f: (str(f["group"]), str(f["name"]).lower(), str(f["name"]))):
            found.setdefault(str(f["group"]), {"folders": [], "filed": {}})["folders"].append(
                {"id": f["id"], "parent": f["parent"], "name": f["name"], "closed": f["closed"]})
        for g, ch, f in _filed(r.folders, r.placed):
            found.setdefault(g, {"folders": [], "filed": {}})["filed"][ch] = f
        return found
    conn = _reading()
    if conn is None:
        return {}
    try:
        if not _has(conn, "folders"):
            return {}
        found = {}
        closed = "closed" if "closed" in _columns(conn, "folders") else "NULL"   # read before a write added it
        for fid, g, parent, name, shut in conn.execute(f"SELECT id, gatherer, parent, name, {closed} FROM folders "
                                                       "ORDER BY gatherer, lower(name), name"):
            found.setdefault(g, {"folders": [], "filed": {}})["folders"].append(
                {"id": fid, "parent": parent, "name": name, "closed": shut})
        if _has(conn, "filed"):
            for g, c, fid in conn.execute("SELECT gatherer, channel, folder FROM filed ORDER BY at"):
                found.setdefault(g, {"folders": [], "filed": {}})["filed"][c] = fid
        return found
    finally:
        conn.close()


def places() -> Dict[str, Tuple[str, Optional[int]]]:
    """{group: (the group it is placed in, its folder or None)} of each group placed in another group's folder, as the
    records have them ("" for one at the list's top again); {} before the home's one database."""
    if not merged():
        return {}
    r = records()
    return {k[len(PLACED):]: v for k, v in r.placed.items() if k.startswith(PLACED)}


def changed() -> Dict[str, float]:
    """{group: when its folders, or what is filed in them, last changed} (Records' `changed`); {} before the home's one
    database."""
    return dict(records().changed) if merged() else {}


def copy_in() -> None:
    """The agent layer's database's folders and filed actors -- a home's from before it was merged -- copied into the
    home's one database as records, once (module doc). An actor whose channel has a folder there already, or is in
    another group there now, is left as the records have it. Each record's id is the copy's, so a copy made twice
    keeps nothing new."""
    path = agents_database()
    if path in _copied or not os.path.exists(path):
        return
    conn = _writing(*IN_GROUPS, MARKED)
    try:
        if conn.execute(f"SELECT 1 FROM {COPIED} LIMIT 1").fetchone() is not None:
            _copied.add(path)
            return
        rows = conn.execute("SELECT id, gatherer, parent, name, at, closed FROM folders").fetchall()
        filed = conn.execute("SELECT gatherer, channel, folder FROM filed").fetchall()
    finally:
        conn.close()
    r = records()
    by: Dict[str, List[dict]] = {}
    for fid, g, parent, name, at, closed in rows:
        if fid not in r.folders:
            by.setdefault(g, []).append(folder_event(fid, (g, parent, name, at, closed), tag="copied"))
    known = {row[0] for row in rows}
    for g, ch, fid in filed:
        now, there = r.placed.get(ch, (g, None))
        if fid in known and now == g and there is None:
            by.setdefault(g, []).append(placed_event(g, ch, fid, tag="folder-copied"))
    for g, events in by.items():
        put(g, events)
    if by and getattr(_once, "held", None) is not None:
        _once.held[0] = None                         # (within a `one_read`: read again, with the copy)
    _transaction((MARKED,), lambda c: c.execute(f"INSERT INTO {COPIED} (at) VALUES (?)", (_now(),)))
    _copied.add(path)


def ensure() -> None:
    """At the platform's start: the tables made, if not yet -- and, in the home's one database, the agent layer's
    database's folders copied there (`copy_in`)."""
    _writing(*IN_GROUPS, MARKED).close()
    if merged():
        try:
            copy_in()
        except (FolderError, sqlite3.Error) as exc:     # tried again at the first read
            print(f"platform: folders not copied into the home's database yet: {exc}", file=sys.stderr, flush=True)


# ---- the folders above groups (the agent layer's database)

def of_groups() -> dict:
    """{folders: [{id, parent, name}] (by name, whatever its case), filed: {group: folder id}}, read-only: both empty
    while none is kept."""
    got: dict = {"folders": [], "filed": {}}
    conn = _reading()
    if conn is None:
        return got
    try:
        if not _has(conn, "gatherer_folders"):
            return got
        for fid, parent, name in conn.execute("SELECT id, parent, name FROM gatherer_folders ORDER BY lower(name), name"):
            got["folders"].append({"id": fid, "parent": parent, "name": name})
        if _has(conn, "gatherers_filed"):
            for g, fid in conn.execute("SELECT gatherer, folder FROM gatherers_filed ORDER BY at"):
                got["filed"][g] = fid
    finally:
        conn.close()
    return got


def change_of_groups(do):
    """`do(conn)` on the folders above groups (`gatherer_folders`, `gatherers_filed`: OF_GROUPS), in a transaction of
    its own (BEGIN IMMEDIATE), rolled back if it raises."""
    return _transaction(OF_GROUPS, do)


def merged_away(group: str) -> None:
    """The group `group` merged into another: gone from the folders above groups."""
    def do(conn):
        conn.execute("DELETE FROM gatherers_filed WHERE gatherer = ?", (group,))
    change_of_groups(do)


# ---- which coordinator agent is over which part of the list

def overs() -> Dict[str, str]:
    """{agent: the node it is over} of each coordinator agent over one of its own ("all", "groups:<id>",
    "folder:<id>"); one not named is over its group's: {} while none is."""
    conn = _reading()
    if conn is None:
        return {}
    try:
        if not _has(conn, "sessions") or "over" not in _columns(conn, "sessions"):
            return {}
        return {sid: over for sid, over in conn.execute(
            "SELECT session_id, over FROM sessions WHERE role = 'coordinator' AND ifnull(over, '') != ''")}
    finally:
        conn.close()


def app_agents() -> Dict[str, Tuple[str, str]]:
    """{agent: (app, instance)} of each agent the agent layer kept attached to an app's instance before the attachments
    were the platform's (step 20c's phase 5): its table's `app` and `app_instance` -- or, a row from before those, its
    role as JSON ({"app", "key"}, or {"<name>": key}) -- columns the agent layer neither reads nor writes since. Read once
    at the platform's start into the app host's own records (own_agents.py's `taken_in`); step 21's home move drops
    them. {} for none."""
    from .. import own_agents
    conn = _reading()
    if conn is None:
        return {}
    try:
        if not _has(conn, "sessions"):
            return {}
        cols = _columns(conn, "sessions")
        out: Dict[str, Tuple[str, str]] = {}
        if {"app", "app_instance"} <= set(cols):
            out.update({sid: (app, inst) for sid, app, inst in conn.execute(
                "SELECT session_id, app, app_instance FROM sessions WHERE ifnull(app, '') != '' "
                "AND ifnull(app_instance, '') != ''")})
        for sid, said in conn.execute("SELECT session_id, role FROM sessions WHERE role LIKE '{%'"):
            got = own_agents.role_of(said)
            if got is not None:
                out.setdefault(sid, got)
        return out
    finally:
        conn.close()


def set_over(agents: Iterable[str], over: Optional[str]) -> None:
    """The coordinator agents `agents` over the node `over` from now on (None: their group's)."""
    agents = list(agents)
    if not agents:
        return

    def do(conn):
        conn.execute(f"UPDATE sessions SET over = ? WHERE session_id IN ({', '.join('?' * len(agents))})",
                     (over, *agents))
    _transaction((), do)
