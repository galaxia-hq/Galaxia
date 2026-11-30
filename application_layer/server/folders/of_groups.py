"""The folders the reader keeps GROUPS in, above them in the list: only to organise it -- the platform's own, kept where
they were until step 21 (kept.py), so every Galaxia platform on this home shows the same ones. A group in one is the
same group: its actors, what they share, its name, its hiding (hiding.py) are as they were. With none, the list is as
it was without them: every group at its top. Whom a coordinator agent over one coordinates is its scope, which the
platform sets after the folders (coordinators.py).

Apart from in_groups.py's, which keep a group's ACTORS (the group their top): those are a group's own, these the
home's, holding groups -- and nothing else: no actor is filed in one, none is started in one, none is counted on one.

`stored()` -- {folders: [{id, parent, name}], filed: {group: folder id}}:

    id          its number (never used again)
    parent      the folder it is in; None: the list's top
    name        unique among the folders beside it, whatever its case; never holding "/" (in_groups.py's rule)
    filed       each group in a folder (none: at the list's top), by its name (the reader's title for it, titles.py, is
                apart: renamed so, it stays where it is)

A folder deleted, what was in it -- groups and folders -- moves up into the one it was in. A group merged into another
is gone from them (kept.py's `merged_away`)."""

import sqlite3
from datetime import datetime, timezone
from typing import Iterable, Optional

from . import kept
from .errors import FolderError
from .in_groups import folder_name


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def none() -> dict:
    return {"folders": [], "filed": {}}


def stored() -> dict:
    """{folders: [{id, parent, name}] (by name, whatever its case), filed: {group: folder id}}, read-only: both empty
    while none is kept."""
    return kept.of_groups()


# ---- changes: each in one transaction of its own (BEGIN IMMEDIATE), rolled back if it raises

def _change(do):
    return kept.change_of_groups(do)


def _folder(conn: sqlite3.Connection, fid) -> tuple:
    """(id, parent, name) of the folder `fid`; FolderError for none."""
    try:
        fid = int(fid)
    except (TypeError, ValueError):
        raise FolderError(f"no folder {fid!r}") from None
    row = conn.execute("SELECT id, parent, name FROM gatherer_folders WHERE id = ?", (fid,)).fetchone()
    if row is None:
        raise FolderError(f"no folder {fid}")
    return row


def _beside(conn: sqlite3.Connection, parent: Optional[int], name: str, but: Optional[int] = None) -> Optional[str]:
    """The name of a folder in `parent` (None: the top) already named `name`, whatever its case, but `but`."""
    row = conn.execute("SELECT name FROM gatherer_folders WHERE ifnull(parent, 0) = ? AND name = ? COLLATE NOCASE AND id != ?",
                       (parent or 0, name, but or 0)).fetchone()
    return row[0] if row else None


def _free(conn: sqlite3.Connection, parent: Optional[int], name: str, but: Optional[int] = None) -> None:
    other = _beside(conn, parent, name, but)
    if other is not None:
        raise FolderError(f'a folder named "{other}" is already there')


def make(name: str, parent: Optional[int] = None) -> int:
    """A new folder, empty, in `parent` (None: the list's top) -> its id. FolderError for no such parent, or one beside
    it already named so."""
    name = folder_name(name)

    def do(conn):
        if parent is not None:
            _folder(conn, parent)
        _free(conn, parent, name)
        return conn.execute("INSERT INTO gatherer_folders (parent, name, at) VALUES (?, ?, ?)", (parent, name, _now())).lastrowid
    return _change(do)


def rename(fid: int, to: str) -> None:
    """The folder named `to`, what is in it still in it. FolderError for no such folder, or one beside it named so."""
    to = folder_name(to)

    def do(conn):
        _, parent, _ = _folder(conn, fid)
        _free(conn, parent, to, but=int(fid))
        conn.execute("UPDATE gatherer_folders SET name = ? WHERE id = ?", (to, int(fid)))
    _change(do)


def move(fid: int, parent: Optional[int]) -> None:
    """The folder, and all in it, put in `parent` (None: the list's top). FolderError for no such folder, a folder put in
    itself or in one of its own, or one there named as it is."""
    def do(conn):
        _, _, name = _folder(conn, fid)
        if parent is not None:
            up = _folder(conn, parent)[0]
            while up is not None:                       # its own folders, up to the top
                if up == int(fid):
                    raise FolderError(f'"{name}" can\'t go in itself or in one of its own folders')
                up = conn.execute("SELECT parent FROM gatherer_folders WHERE id = ?", (up,)).fetchone()[0]
        _free(conn, parent, name, but=int(fid))
        conn.execute("UPDATE gatherer_folders SET parent = ? WHERE id = ?", (parent, int(fid)))
    _change(do)


def delete(fid: int) -> None:
    """The folder gone, what was in it -- its groups, its folders -- moved up into the one it was in. A folder moved up
    next to one of its name keeps its own, with " 2" (" 3", ...) after it, as in_groups.py's do."""
    def do(conn):
        _, parent, _ = _folder(conn, fid)
        for cid, cname in conn.execute("SELECT id, name FROM gatherer_folders WHERE parent = ?", (int(fid),)).fetchall():
            name, n = cname, 1
            while _beside(conn, parent, name, but=cid) is not None:
                n += 1
                name = f"{cname} {n}"
            conn.execute("UPDATE gatherer_folders SET parent = ?, name = ? WHERE id = ?", (parent, name, cid))
        if parent is None:
            conn.execute("DELETE FROM gatherers_filed WHERE folder = ?", (int(fid),))
        else:
            conn.execute("UPDATE gatherers_filed SET folder = ? WHERE folder = ?", (parent, int(fid)))
        conn.execute("DELETE FROM gatherer_folders WHERE id = ?", (int(fid),))
    _change(do)


def file(groups: Iterable[str], folder: Optional[int]) -> None:
    """The groups (by name) put in `folder` (None: the list's top). FolderError for none named, or no such folder."""
    names = [g for g in dict.fromkeys(str(g or "").strip() for g in groups) if g]
    if not names:
        raise FolderError("which gatherers?")

    def do(conn):
        if folder is None:
            conn.executemany("DELETE FROM gatherers_filed WHERE gatherer = ?", [(g,) for g in names])
            return
        fid, at = _folder(conn, folder)[0], _now()
        conn.executemany("INSERT INTO gatherers_filed (gatherer, folder, at) VALUES (?, ?, ?) "
                         "ON CONFLICT (gatherer) DO UPDATE SET folder = excluded.folder, at = excluded.at",
                         [(g, fid, at) for g in names])
    _change(do)
