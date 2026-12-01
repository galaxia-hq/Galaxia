"""Where the list's folders are kept: the platform's own database (galaxia.db, through store.py), read and written by
this module alone -- everything else of the platform's folders asks it. (Until step 21 they were where the agent layer
had kept them: the log's `folder`, `filed` and `group` records, and tables of the agent layer's database; step 21's
one-time home move carried each item's latest into these tables, and `sessions.over` into coordinator_over.py's.)

    folders           the folders in groups: {id, group_name, parent, name, at, closed} -- `id` never used again (the
                      table's AUTOINCREMENT: its sqlite_sequence the highest ever kept, gone or not), `parent` None at
                      its group's top, `closed` when it was closed (None: open). No two beside each other share a name,
                      whatever its case: the callers check it (in_groups.py's `_beside`), as they did of the records
    filed             each actor in a folder of its group: {group_name, channel, folder, at} -- one row an actor (an
                      actor at its group's top has none); read only where its folder is there, in its group
    placed            each other item of the list, by its key: an app's instance ("app:<id>", as the list has it) in a
                      group's folder, or at its top (folder NULL: the row still names the group it shows under); a
                      whole GROUP ("group:<name>", an actor on its own's too, `self:<channel>`) placed in a folder of
                      another group (folder NULL: that group's top), keeping its own group -- back at the list's top,
                      no row
    folders_changed   when what each group holds of the list last changed (seconds): its folders, or what is filed in
                      them -- the home's `changed` of a group is the later of this and the agent layer's
    gatherer_folders, gatherers_filed   the folders above groups, and the groups in them (of_groups.py)

The internal shapes groups.py writes are those the records had: `records()` (Records: the folders, where each item is,
the highest folder id, when each group changed) and `put(group, events)` -- a folder's, an actor's (`group`) or an
item's (`filed`) change, each as its record was (`folder_event`, `group_event`, `filed_event`), put in at once, in one
transaction. A change of a group's folders made as tables (`change_in_group`: `folders`, `filed`) is made on a copy of
them in memory, and what it changed put in so.

What the agent layer tells of (store.py, application_side.py) reaches these tables as each says: an actor moved to
another group leaves its folder (at its new group's top, as the agent layer's record of a move said: groups.py files it
after); an app's instance moved, its row the other group's; a group merged away, its actors' rows gone, its `changed`
and its place among the folders of groups dropped; its folders, its apps' rows and the groups placed in it left as they
are -- groups.py's `merge`, which reads them after the agent layer's merge, makes them the other group's, under a folder
of their own, as it made the records."""

import contextlib
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .. import store
from .errors import FolderError

FOLDER, GROUP, FILED = "folder", "group", "filed"
APP = "app:"                    # an app's instance in a folder (the list's item), kept in `placed`
PLACED = "group:"               # a group placed in another group's folder, kept in `placed`

IN_GROUPS = ("folders", "filed", "placed", "folders_changed")
OF_GROUPS = ("gatherer_folders", "gatherers_filed")


def _folders_merged(conn: sqlite3.Connection, group: str, to: str) -> None:
    """A group merged away: its folders left as they are -- groups.py's `merge` makes them `to`'s, under a folder of
    their own (a merge the list did not make leaves them under the group gone, which no one lists)."""


def _filed_moved(conn: sqlite3.Connection, group: str, to: str, actors: Sequence[str]) -> None:
    """Actors moved to another group: out of their folders, at the new group's top (groups.py files them after)."""
    conn.executemany("DELETE FROM filed WHERE channel = ?", [(a,) for a in actors])


def _placed_merged(conn: sqlite3.Connection, group: str, to: str) -> None:
    """A group merged away: its apps' rows and the groups placed in its folders left as they are -- groups.py's
    `merge` carries them into `to`'s, as it reads them after the agent layer's merge."""


def _filed_merged(conn: sqlite3.Connection, group: str, to: str) -> None:
    """A group merged away: its actors out of its folders (groups.py's `merge` files them in `to`'s after)."""
    conn.execute("DELETE FROM filed WHERE group_name = ?", (group,))


store.table("folders", """CREATE TABLE IF NOT EXISTS folders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT NOT NULL,
    parent     INTEGER,
    name       TEXT NOT NULL,
    at         TEXT NOT NULL,
    closed     TEXT
)""", merged=_folders_merged)
store.table("filed", """CREATE TABLE IF NOT EXISTS filed (
    group_name TEXT NOT NULL,
    channel    TEXT NOT NULL,
    folder     INTEGER NOT NULL,
    at         TEXT NOT NULL,
    PRIMARY KEY (group_name, channel)
)""", actor="channel", on_move=_filed_moved, merged=_filed_merged)
store.table("placed", """CREATE TABLE IF NOT EXISTS placed (
    item       TEXT PRIMARY KEY,
    group_name TEXT NOT NULL,
    folder     INTEGER,
    at         TEXT NOT NULL
)""", actor="item", merged=_placed_merged)
store.table("folders_changed", """CREATE TABLE IF NOT EXISTS folders_changed (
    group_name TEXT PRIMARY KEY,
    at         REAL NOT NULL
)""", merged=store.DROP)
store.table("gatherer_folders", """CREATE TABLE IF NOT EXISTS gatherer_folders (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    parent INTEGER,
    name   TEXT NOT NULL,
    at     TEXT NOT NULL
)""", "CREATE UNIQUE INDEX IF NOT EXISTS gatherer_folders_named ON gatherer_folders (ifnull(parent, 0), name COLLATE NOCASE)")
store.table("gatherers_filed", """CREATE TABLE IF NOT EXISTS gatherers_filed (
    group_name TEXT PRIMARY KEY,
    folder     INTEGER NOT NULL,
    at         TEXT NOT NULL
)""", merged=store.DROP)


def _now() -> str:
    """Now (ISO, UTC), by time.time(): the clock an actor's activity is told by, which a folder's `closed` is compared with."""
    return datetime.fromtimestamp(time.time(), timezone.utc).isoformat()


# ---- the folders in groups, and what is filed in them

@dataclass
class Records:
    """What the list holds (module doc): the folders there are, where each item is -- an actor in a folder, an app's
    instance, a group placed in another's folder: (its group, its folder or None) -- the highest folder id ever kept
    (gone or not: the next is made above it), and when what each group holds of the list last changed."""
    folders: Dict[int, dict] = field(default_factory=dict)
    placed: Dict[str, Tuple[str, Optional[int]]] = field(default_factory=dict)
    top: int = 0
    changed: Dict[str, float] = field(default_factory=dict)


NONE = Records()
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
    """The list's records (Records), read-only: NONE while nothing is kept. A database or table not there yet is
    nothing read; any other error (the database locked past the store's timeout) is raised. Within `one_read`, the
    first read's."""
    held = getattr(_once, "held", None)
    if held is not None and held[0] is not None:
        return held[0]
    with store.reading() as conn:
        got = NONE if conn is None else _read(conn)
    if held is not None:
        held[0] = got
    return got


def _read(conn: sqlite3.Connection) -> Records:
    r = Records()
    if store.has(conn, "folders"):
        for fid, g, parent, name, at, closed in conn.execute(
                "SELECT id, group_name, parent, name, at, closed FROM folders ORDER BY id"):
            r.folders[fid] = {"id": fid, "group": g, "parent": parent, "name": name, "at": at, "closed": closed}
        seq = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'folders'").fetchone()
        r.top = max([int(seq[0]) if seq else 0, *r.folders])
    if store.has(conn, "filed"):
        for g, ch, f in conn.execute("SELECT group_name, channel, folder FROM filed ORDER BY at, rowid"):
            r.placed[ch] = (g, f)
    if store.has(conn, "placed"):
        for item, g, f in conn.execute("SELECT item, group_name, folder FROM placed ORDER BY at, rowid"):
            r.placed[item] = (g, f)
    if store.has(conn, "folders_changed"):
        r.changed = {g: float(at) for g, at in conn.execute("SELECT group_name, at FROM folders_changed")}
    return r


def folder_event(fid: int, row: Optional[tuple]) -> dict:
    """A folder's change: as it is now, `row` (group, parent, name, at, closed); None: deleted."""
    payload = ({"id": fid, "gone": True} if row is None else
               {"id": fid, "group": row[0], "parent": row[1], "name": row[2], "at": row[3], "closed": row[4]})
    return {"type": FOLDER, "payload": payload}


def filed_event(group: str, item: str, folder: Optional[int]) -> dict:
    """An app's instance, or a group placed in another's folder (`placed_event`), in `group`'s folder `folder` (a group
    placed in no group's, `group` "": back at the list's top)."""
    return {"type": FILED, "payload": {"item": item, "group": group, "folder": folder}}


def group_event(group: str, channel: str, folder: Optional[int]) -> dict:
    """An actor filed in its group's folder (None: its top)."""
    return {"type": GROUP, "properties": {"channel": channel}, "payload": {"group": group, "folder": folder}}


def placed_event(group: str, key: str, folder: Optional[int]) -> dict:
    """Where an item of the list is: an actor's (`group_event`), an app's or a group's (`filed_event`)."""
    return (filed_event if key.startswith((APP, PLACED)) else group_event)(group, key, folder)


def _changed(conn: sqlite3.Connection, groups: Iterable[str]) -> None:
    """`groups` changed now (folders_changed), in `conn`'s transaction."""
    now = time.time()
    conn.executemany("INSERT INTO folders_changed (group_name, at) VALUES (?, ?) "
                     "ON CONFLICT (group_name) DO UPDATE SET at = max(at, excluded.at)",
                     [(g, now) for g in sorted(set(groups)) if g])


def _apply(conn: sqlite3.Connection, event: dict, at: str, touched: set) -> None:
    kind, p = event["type"], event["payload"]
    if kind == FOLDER:
        fid = int(p["id"])
        if p.get("gone"):
            row = conn.execute("SELECT group_name FROM folders WHERE id = ?", (fid,)).fetchone()
            conn.execute("DELETE FROM folders WHERE id = ?", (fid,))
            touched.update([row[0]] if row else [])
            return
        conn.execute("INSERT INTO folders (id, group_name, parent, name, at, closed) VALUES (?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT (id) DO UPDATE SET group_name = excluded.group_name, parent = excluded.parent, "
                     "name = excluded.name, at = excluded.at, closed = excluded.closed",
                     (fid, str(p["group"]), p.get("parent"), str(p["name"]), p.get("at") or at, p.get("closed")))
        touched.add(str(p["group"]))
    elif kind == GROUP:
        channel, group, folder = str(event["properties"]["channel"]), str(p["group"]), p.get("folder")
        conn.execute("DELETE FROM filed WHERE channel = ?", (channel,))
        if folder is not None:
            conn.execute("INSERT INTO filed (group_name, channel, folder, at) VALUES (?, ?, ?, ?)",
                         (group, channel, int(folder), at))
        touched.add(group)
    elif kind == FILED:
        item, group, folder = str(p["item"]), str(p.get("group") or ""), p.get("folder")
        if not group:                                   # a group placed nowhere: at the list's top again
            conn.execute("DELETE FROM placed WHERE item = ?", (item,))
            return
        conn.execute("INSERT INTO placed (item, group_name, folder, at) VALUES (?, ?, ?, ?) "
                     "ON CONFLICT (item) DO UPDATE SET group_name = excluded.group_name, folder = excluded.folder, "
                     "at = excluded.at", (item, group, None if folder is None else int(folder), at))
        touched.add(group)
    else:
        raise ValueError(f"no such change of the list: {kind!r}")


def put(group: str, events: List[dict]) -> None:
    """`events` (folder_event, group_event, filed_event) put in, in one transaction: each group they touch changed now.
    `group` the group the change is made for (that of the records once, written as its). FolderError if they were not
    kept (the database locked past the store's timeout)."""
    if not events:
        return
    try:
        with store.transaction(*IN_GROUPS) as conn:
            touched: set = set()
            at = _now()
            for e in events:
                _apply(conn, e, at, touched)
            _changed(conn, touched)
    except sqlite3.Error as exc:
        raise FolderError(f"the platform couldn't save the change ({exc})") from None


#: The tables a change of a group's folders is made on (`change_in_group`): a copy of the list's, in memory.
AS_TABLES = (
    """CREATE TABLE folders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT NOT NULL,
    parent     INTEGER,
    name       TEXT NOT NULL,
    at         TEXT NOT NULL,
    closed     TEXT
)""",
    """CREATE TABLE filed (
    group_name TEXT NOT NULL,
    channel    TEXT NOT NULL,
    folder     INTEGER NOT NULL,
    at         TEXT NOT NULL,
    PRIMARY KEY (group_name, channel)
)""",
)


def _tree(conn: sqlite3.Connection) -> tuple:
    """({id: (group, parent, name, at, closed)}, {(group, key): folder id}) as `conn` has them."""
    return ({r[0]: tuple(r[1:]) for r in conn.execute("SELECT id, group_name, parent, name, at, closed FROM folders")},
            {(g, c): f for g, c, f in conn.execute("SELECT group_name, channel, folder FROM filed")})


def change_in_group(group: str, do):
    """`do(conn)` on a connection holding the folders in groups as tables (`folders`, `filed`: what is filed in them,
    actors and apps' instances alike), in a transaction of its own, rolled back if it raises -> what it answers: what it
    changed put in at once (`put`), as each item's change. A copy of the list's, in memory: so a change reads and writes
    them as tables, and what it changed is kept as the list keeps it. FolderError, and nothing kept, if it was not."""
    if not group:
        raise FolderError("which group?")
    r = records()
    kept, placed, top = {fid: dict(f) for fid, f in r.folders.items()}, dict(r.placed), r.top
    conn = sqlite3.connect(":memory:", isolation_level=None)
    try:
        for statement in AS_TABLES:
            conn.execute(statement)
        conn.executemany("INSERT INTO folders (id, group_name, parent, name, at, closed) VALUES (?, ?, ?, ?, ?, ?)",
                         [(f["id"], str(f["group"]), f["parent"], str(f["name"]), f["at"] or _now(), f["closed"])
                          for f in kept.values()])
        conn.execute("DELETE FROM sqlite_sequence WHERE name = 'folders'")               # an id is never used again
        conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('folders', ?)", (max([top, *kept]),))
        conn.executemany("INSERT INTO filed (group_name, channel, folder, at) VALUES (?, ?, ?, '')", _filed(kept, placed))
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


def _filed(kept: Dict[int, dict], placed: Dict[str, tuple]) -> List[tuple]:
    """(group, key, folder id) of each actor or app's instance in a folder of its own group: one whose folder is not
    there, or is another group's, is at its group's top."""
    return [(g, ch, f) for ch, (g, f) in placed.items() if f in kept and kept[f]["group"] == g and not ch.startswith(PLACED)]


def in_groups() -> Dict[str, dict]:
    """{group: {folders: [{id, parent, name, closed}] (by name, whatever its case), filed: {channel: folder id}}}, of
    every group with a folder: {} when there is none yet."""
    r = records()
    found: Dict[str, dict] = {}
    for f in sorted(r.folders.values(), key=lambda f: (str(f["group"]), str(f["name"]).lower(), str(f["name"]))):
        found.setdefault(str(f["group"]), {"folders": [], "filed": {}})["folders"].append(
            {"id": f["id"], "parent": f["parent"], "name": f["name"], "closed": f["closed"]})
    for g, ch, f in _filed(r.folders, r.placed):
        found.setdefault(g, {"folders": [], "filed": {}})["filed"][ch] = f
    return found


def places() -> Dict[str, Tuple[str, Optional[int]]]:
    """{group: (the group it is placed in, its folder or None)} of each group placed in another group's folder."""
    return {k[len(PLACED):]: v for k, v in records().placed.items() if k.startswith(PLACED)}


def changed() -> Dict[str, float]:
    """{group: when its folders, or what is filed in them, last changed} (Records' `changed`)."""
    return dict(records().changed)


# ---- the folders above groups

def of_groups() -> dict:
    """{folders: [{id, parent, name}] (by name, whatever its case), filed: {group: folder id}}, read-only: both empty
    while none is kept."""
    got: dict = {"folders": [], "filed": {}}
    with store.reading() as conn:
        if conn is None or not store.has(conn, "gatherer_folders"):
            return got
        for fid, parent, name in conn.execute("SELECT id, parent, name FROM gatherer_folders ORDER BY lower(name), name"):
            got["folders"].append({"id": fid, "parent": parent, "name": name})
        if store.has(conn, "gatherers_filed"):
            for g, fid in conn.execute("SELECT group_name, folder FROM gatherers_filed ORDER BY at"):
                got["filed"][g] = fid
    return got


def change_of_groups(do):
    """`do(conn)` on the folders above groups (`gatherer_folders`, `gatherers_filed`), in a transaction of its own
    (BEGIN IMMEDIATE), rolled back if it raises."""
    with store.transaction(*OF_GROUPS) as conn:
        return do(conn)


def merged_away(group: str) -> None:
    """The group `group` merged into another: gone from the folders above groups."""
    change_of_groups(lambda conn: conn.execute("DELETE FROM gatherers_filed WHERE group_name = ?", (group,)))


# ---- which coordinator agent is over which part of the list

def overs() -> Dict[str, str]:
    """{agent: the node it is over} of each coordinator agent over one of its own (coordinator_over.py's)."""
    from .. import coordinator_over
    return coordinator_over.overs()


def set_over(agents: Iterable[str], over: Optional[str]) -> None:
    """The coordinator agents `agents` over the node `over` from now on (None: their group's): coordinator_over.py's."""
    from .. import coordinator_over
    coordinator_over.set_over(agents, over)
