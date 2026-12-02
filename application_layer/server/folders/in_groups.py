"""The folders the reader keeps a group's actors in: the list's tree, the group its top -- the platform's own (DESIGN.md,
"Folders out"), kept in its database (kept.py), so every Galaxia platform on this home shows the same
ones. Folders only organise the list: what a group's actors share of one another's context is the group's, whatever
folder each is in -- and whom a coordinator agent coordinates is its scope, which the platform sets after the folders
(coordinators.py).

The tree, as `of(group)` and `stored()` give it -- {folders: [{id, parent, name, closed}], filed: {channel: folder id}}:

    id          its number (never used again)
    parent      the folder it is in; None: the group's top level
    name        unique among the folders beside it, whatever its case; never holding "/", which joins a folder's
                name to those it is in into its PATH (`Harnesses/Codex`), as `galaxia actors` names a folder
    closed      when it was CLOSED (ISO, UTC; None: open) -- by `close`, with every folder in it, at once
    filed       each actor in a folder (none: at its group's top), by the channel it was filed as: its own, or the id
                the platform started it under (a Codex session's from before `ag --channel`, renamed to its
                thread's) -- the page and `galaxia actors` find it by either, as they find saved.py's bookmark

A change is made on a connection holding the tree as tables (kept.py's `change_in_group`: `folders`, `filed`), in one
transaction. Saving an actor (saved.py's bookmark) is apart from this: saved or not, an actor is in its folder; a saved
one, once closed, is listed in its folder's "saved" line, not with the closed ones. A folder deleted, what was in it --
actors and folders -- moves up into the one it was in.

A folder CLOSED (`close`): every actor in it, at any depth -- and the coordinator agent over it or a folder in it --
closed as the list's x closes one (AgentAPI's `stop`; one that never started, `discard`ed), its bookmark taken off
(saved.py) -- then it, and every folder in it, marked closed. The list shows a closed folder in its parent's "closed"
line, with its actors, for as long as nothing in it is open again (an actor in it used since). Reopened (`reopen`), it
and the folders in it are open again, its actors as they are. Putting an actor or a folder in a closed folder, or
making one there, reopens it, and the closed folders it is in."""

import sqlite3
import time
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from galaxia.agents.model.agent import COORDINATOR
from galaxia.agents.model.errors import AgentAPIError

from . import kept
from .errors import FolderError

FOLDER_CHARS = 60               # the longest name a folder takes
TOP = ("", "/", "top")          # what names the group's top level, where a folder is asked for by path
APP, PLACED = kept.APP, kept.PLACED
CLOSED = "closed"               # an agent closed (AgentAPI's StatusCode)

__all__ = ["FolderError", "FOLDER_CHARS", "TOP", "APP", "PLACED", "folder_name", "stored", "of", "places", "make",
           "rename", "move", "delete", "file", "mark", "reopen", "close", "path", "find", "find_or_make"]


def folder_name(text) -> str:
    """A folder's name as given, its spaces made one and its ends trimmed; FolderError for none, or one with "/"."""
    name = " ".join(str(text or "").split())[:FOLDER_CHARS].strip()
    if not name:
        raise FolderError("a folder needs a name")
    if "/" in name:
        raise FolderError(f'"{name}": folder names can\'t contain "/"')
    return name


def _now() -> str:
    """Now (ISO, UTC), by time.time(): the clock an actor's activity is told by, which a folder's `closed` is compared with."""
    return datetime.fromtimestamp(time.time(), timezone.utc).isoformat()


def stored() -> Dict[str, dict]:
    """{group: {folders: [{id, parent, name, closed}] (by name, whatever its case), filed: {channel: folder id}}}, of
    every group with a folder: {} when there is none yet."""
    try:
        return kept.in_groups()
    except (FolderError, sqlite3.Error) as exc:
        import sys
        print(f"platform: folders not read: {exc}", file=sys.stderr, flush=True)
        return {}


def of(group: str) -> dict:
    """`stored()` of one group: {folders, filed}, both empty for a group with none."""
    return stored().get(group) or {"folders": [], "filed": {}}


def places() -> Dict[str, dict]:
    """Each group placed in another group's folder: {group: {in: that group, folder: its folder's id, or None for its
    top (a folder gone since: its top too)}}. {} when none is."""
    try:
        placed = kept.places()
        if not placed:
            return {}
        folders = kept.records().folders
    except sqlite3.Error:
        return {}
    return {g: {"in": into, "folder": f if f in folders and folders[f]["group"] == into else None}
            for g, (into, f) in placed.items() if into}


# ---- changes: each in one transaction, its group's folders after

def _change(group: str, do):
    if not group:
        raise FolderError("which gatherer?")
    return kept.change_in_group(group, do)


def _folder(conn: sqlite3.Connection, group: str, fid) -> tuple:
    """(id, parent, name) of the folder `fid` of `group`; FolderError for none."""
    try:
        fid = int(fid)
    except (TypeError, ValueError):
        raise FolderError(f"no folder {fid!r}") from None
    row = conn.execute("SELECT id, parent, name FROM folders WHERE id = ? AND group_name = ?", (fid, group)).fetchone()
    if row is None:
        raise FolderError(f"no folder {fid} in {group}")
    return row


def _beside(conn: sqlite3.Connection, group: str, parent: Optional[int], name: str, but: Optional[int] = None) -> Optional[str]:
    """The name of a folder in `parent` (None: the top) already named `name`, whatever its case, but `but`."""
    row = conn.execute("SELECT name FROM folders WHERE group_name = ? AND ifnull(parent, 0) = ? AND name = ? COLLATE NOCASE "
                       "AND id != ?", (group, parent or 0, name, but or 0)).fetchone()
    return row[0] if row else None


def _opened(conn: sqlite3.Connection, fid: Optional[int]) -> None:
    """The folder `fid`, something put in it, open -- and the folders it is in (module doc); None: the top."""
    seen = set()
    while fid is not None and fid not in seen:
        seen.add(fid)
        conn.execute("UPDATE folders SET closed = NULL WHERE id = ? AND closed IS NOT NULL", (fid,))
        row = conn.execute("SELECT parent FROM folders WHERE id = ?", (fid,)).fetchone()
        fid = row[0] if row else None


def _inside(conn: sqlite3.Connection, fid: int) -> List[int]:
    """The folder `fid` and every folder in it, at any depth: their ids."""
    out, todo = [], [int(fid)]
    while todo:
        f = todo.pop()
        if f in out:
            continue
        out.append(f)
        todo.extend(r[0] for r in conn.execute("SELECT id FROM folders WHERE parent = ?", (f,)))
    return out


def make(group: str, name: str, parent: Optional[int] = None) -> int:
    """A new folder, empty, in `parent` (None: the group's top) -> its id. FolderError for no such parent, or one
    beside it already named so."""
    name = folder_name(name)

    def do(conn):
        if parent is not None:
            _folder(conn, group, parent)
            _opened(conn, int(parent))
        other = _beside(conn, group, parent, name)
        if other is not None:
            raise FolderError(f'a folder named "{other}" is already there')
        return conn.execute("INSERT INTO folders (group_name, parent, name, at) VALUES (?, ?, ?, ?)",
                            (group, parent, name, _now())).lastrowid
    return _change(group, do)


def rename(group: str, fid: int, to: str) -> None:
    """The folder named `to`, what is in it still in it. FolderError for no such folder, or one beside it named so."""
    to = folder_name(to)

    def do(conn):
        _, parent, _ = _folder(conn, group, fid)
        other = _beside(conn, group, parent, to, but=int(fid))
        if other is not None:
            raise FolderError(f'a folder named "{other}" is already there')
        conn.execute("UPDATE folders SET name = ? WHERE id = ?", (to, int(fid)))
    _change(group, do)


def move(group: str, fid: int, parent: Optional[int]) -> None:
    """The folder, and all in it, put in `parent` (None: the group's top). FolderError for no such folder, a folder
    put in itself or in one of its own, or one there named as it is."""
    def do(conn):
        _, _, name = _folder(conn, group, fid)
        if parent is not None:
            up = _folder(conn, group, parent)[0]
            while up is not None:                       # its own folders, up to the top
                if up == int(fid):
                    raise FolderError(f'"{name}" can\'t go in itself or in one of its own folders')
                up = conn.execute("SELECT parent FROM folders WHERE id = ?", (up,)).fetchone()[0]
        other = _beside(conn, group, parent, name, but=int(fid))
        if other is not None:
            raise FolderError(f'a folder named "{other}" is already there')
        conn.execute("UPDATE folders SET parent = ? WHERE id = ?", (parent, int(fid)))
        _opened(conn, None if parent is None else int(parent))
    _change(group, do)


def delete(group: str, fid: int) -> None:
    """The folder gone, what was in it -- its actors, its folders -- moved up into the one it was in (module doc). A
    folder moved up next to one of its name keeps its own, with " 2" (" 3", ...) after it."""
    def do(conn):
        _, parent, _ = _folder(conn, group, fid)
        for cid, cname in conn.execute("SELECT id, name FROM folders WHERE parent = ?", (int(fid),)).fetchall():
            name, n = cname, 1
            while _beside(conn, group, parent, name, but=cid) is not None:
                n += 1
                name = f"{cname} {n}"
            conn.execute("UPDATE folders SET parent = ?, name = ? WHERE id = ?", (parent, name, cid))
        if parent is None:
            conn.execute("DELETE FROM filed WHERE folder = ?", (int(fid),))
        else:
            conn.execute("UPDATE filed SET folder = ? WHERE folder = ?", (parent, int(fid)))
        conn.execute("DELETE FROM folders WHERE id = ?", (int(fid),))
    _change(group, do)


def file(group: str, channels: Iterable[str], folder: Optional[int]) -> None:
    """The actors (by the channels they are filed as, or would be) put in `folder` (None: the group's top).
    FolderError for no such folder."""
    channels = [c for c in dict.fromkeys(str(c or "").strip() for c in channels) if c]
    if not channels:
        raise FolderError("which actors?")

    def do(conn):
        if folder is None:
            conn.executemany("DELETE FROM filed WHERE group_name = ? AND channel = ?", [(group, c) for c in channels])
            return
        fid = _folder(conn, group, folder)[0]
        at = _now()
        conn.executemany("INSERT INTO filed (group_name, channel, folder, at) VALUES (?, ?, ?, ?) "
                         "ON CONFLICT (group_name, channel) DO UPDATE SET folder = excluded.folder, at = excluded.at",
                         [(group, c, fid, at) for c in channels])
        _opened(conn, fid)
    _change(group, do)


def mark(group: str, fid: int, closed: bool) -> List[int]:
    """The folder and every folder in it marked closed now (`closed`) or open -> their ids. FolderError for no such
    folder. Its actors are `close`'s."""
    def do(conn):
        _folder(conn, group, fid)
        ids, at = _inside(conn, fid), _now() if closed else None
        conn.executemany("UPDATE folders SET closed = ? WHERE id = ?", [(at, i) for i in ids])
        return ids
    return _change(group, do)


def reopen(group: str, fid: int) -> None:
    """The folder open again, and the folders in it (module doc): its actors as they are."""
    mark(group, fid, False)


def _within(tree: dict, ids: set, a: dict) -> Optional[str]:
    """The channel the actor `a` (the home's) is filed as, if in one of the folders `ids` (its own, or the id the
    platform started it under, as the page finds it); None: in none of them."""
    filed, s = tree.get("filed") or {}, a.get("session") or {}
    at = a["channel"] if a["channel"] in filed else s.get("started_as") if s.get("started_as") in filed else None
    return at if at is not None and filed[at] in ids else None


def close(group: str, fid: int, agents, home: dict, saved, overs: Dict[str, str]) -> List[dict]:
    """The folder CLOSED (module doc): every actor in it, at any depth -- as `home` (the agent layer's, AgentAPI's
    `home_agents`, read now) has them -- closed through `agents` (AgentAPI), its bookmark taken off (`saved`, saved.py:
    `stored()` and `choose`); and the coordinator agents over it or a folder in it (`overs`: {agent: its node}); then
    it, and every folder in it, marked closed. -> the actors in it left open, each {channel, why}: one no process of
    the platform's runs for (a terminal outside it has it, say), or one whose end failed. FolderError for no such
    folder."""
    tree = of(group)
    try:
        want = int(fid)
    except (TypeError, ValueError):
        raise FolderError(f"no folder {fid!r}") from None
    if not any(f["id"] == want for f in tree["folders"]):
        raise FolderError(f"no folder {fid} in {group}")
    ids = {want}
    while True:                                        # every folder in it, at any depth
        more = {f["id"] for f in tree["folders"] if f["parent"] in ids} - ids
        if not more:
            break
        ids |= more
    g = next((x for x in home.get("gatherers") or [] if x.get("name") == group), {"agents": []})
    kept_marks, left = (saved.stored() or {}).get(group) or {}, []
    over = {f"folder:{i}" for i in ids}                # a coordinator agent over it, or a folder in it: closed with it
    for a in g.get("agents") or []:
        crew = a.get("role") == COORDINATOR
        if (overs.get(a["channel"]) not in over) if crew else _within(tree, ids, a) is None:
            continue
        s = a.get("session") or {}
        for key in {a["channel"], s.get("started_as")} & set(kept_marks):
            saved.choose(group, key, False)            # its bookmark off: closed, it goes with the closed ones
        if a.get("status") == CLOSED:
            continue
        sid = s.get("session_id")
        try:
            if sid and (s.get("terminal") or s.get("pid") or s.get("kept") or s.get("turns")):   # turns: one that
                #                                       ran, its process gone -- AgentAPI's `stop` records its end
                agents.stop(sid)
            elif sid and not a.get("events") and not a.get("reads"):
                agents.discard(sid)                     # never started: nothing of it kept, as the list's x does
            else:
                left.append({"channel": a["channel"], "why": "the platform isn't running it"})
        except AgentAPIError as exc:
            left.append({"channel": a["channel"], "why": str(exc)})
    for key in [c for c, f in (tree.get("filed") or {}).items() if f in ids and c in kept_marks]:
        saved.choose(group, key, False)                 # saved, not in the home now: off too
    mark(group, want, True)
    return left


# ---- folders by path, as `galaxia actors` names them

def path(tree: dict, fid: Optional[int]) -> Optional[str]:
    """The folder `fid`'s path in `of()`'s `tree` (`Harnesses/Codex`); None for none, or no such folder."""
    by = {f["id"]: f for f in tree.get("folders") or []}
    names, seen = [], set()
    while fid in by and fid not in seen:
        seen.add(fid)
        names.append(by[fid]["name"])
        fid = by[fid]["parent"]
    return "/".join(reversed(names)) or None


def path_names(text: str) -> List[str]:
    return [folder_name(p) for p in str(text or "").strip().strip("/").split("/")]


def find(group: str, where: str) -> Optional[int]:
    """The folder of `group` at the path `where` (its names, whatever their case), None for the top (TOP); FolderError
    for no such folder."""
    if str(where or "").strip().lower() in TOP:
        return None
    tree, parent = of(group), None
    for part in path_names(where):
        hit = next((f for f in tree["folders"] if f["parent"] == parent and f["name"].lower() == part.lower()), None)
        if hit is None:
            raise FolderError(f'no folder "{where.strip().strip("/")}" in {group}')
        parent = hit["id"]
    return parent


def find_or_make(group: str, where: str) -> Optional[int]:
    """`find`, the folders of the path that are not there made: the folder's id (None: the top)."""
    if str(where or "").strip().lower() in TOP:
        return None
    parent = None
    for part in path_names(where):
        tree = of(group)
        hit = next((f for f in tree["folders"] if f["parent"] == parent and f["name"].lower() == part.lower()), None)
        parent = hit["id"] if hit else make(group, part, parent)
    return parent
