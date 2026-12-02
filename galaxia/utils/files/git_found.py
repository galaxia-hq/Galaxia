"""What git did to files, as the reader of a database of agents' records found it -- the calls that ran git so as to
change files, the files they changed, the work trees they made -- kept: in this process, and on disk, in a database the
reader hands in (`Kept`; the agent layer's: agents.db). Finding them reads every file record of the database (every one
in the home's one database: about ten seconds on a home of a few GB), so a reader started again takes what was kept and
reads on from where it was kept up to. Only a cache: with nothing kept, the database is read from its start.

What is found is the reader's to find (the agents' view: galaxia/agents/knowledge/history/calls.py's `git`, which reads
the records and hands what it found here, as it hands who.py the file records), and so is what a row of its database is
(its `mark`): this module knows neither the log nor agents -- a database by its path, its rows by their numbers, and
what was found at each.

    git(db, top, find, mark, kept)   what git did to files in the database `db` up to its row `top`: {calls, changed,
                                     trees} -- what is held of it, read on by `find` from the row it was read up to
    forget(db)                       what is held of a database in this process, forgotten
    load, save                       what is kept of a database on disk, read and written

Table `git_read`, one row per database read:

    db     its path
    last   the row of its `events` read up to
    mark   what that row was (`mark`: when it was stored, its type, its channel). Not the same row now: the database
           was replaced at that path, and is read again from its start
    rules  RULES, when it was read. Other rules now: it is read again from its start

Table `git_found`, what was found in it, one row per thing, read back in the order of the record it was found in:

    db, row_id      the database and its record
    kind            CALL: a call that ran git so as to change files (`call`, `at`, `session`); CHANGED: a file such a
                    call changed (`path`, `how`: created, modified or deleted, `call`, `at`, `session`); TREE: a work
                    tree a call made (`path`: its root, `call`, `at`, `session`)
    call            the call's id
    at              when its record was stored (seconds)
    session         the session (channel) it was found in

Both made in the reader's database at their first write. Written by whichever reader reads on: several may run on one
home, and a row found twice is kept once. It names no group and no actor, so a move, a merge or a discard leaves it as
it is: it follows the database's records, which those do not change. Standard library only."""
import sqlite3
import threading
from contextlib import AbstractContextManager
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol, Tuple

#: Raised when what the reader finds changes -- runs_git's rules, what it reads of a record: everything kept is found
#: again, once, with the new rules.
RULES = 1
CALL, CHANGED, TREE = "call", "changed", "tree"
#: Rows read on with nothing found are kept as read at most this many behind: a reader started again reads them again.
KEEP_ROWS = 5000
#: Seconds a write waits for another's on the reader's database: past it, what was found waits for the next read's.
WAIT = 0.5

#: (row_id, kind, call, at, session, path, how): one thing found, as kept and as `git` takes it.
Found = Tuple[int, str, str, Optional[float], str, Optional[str], Optional[str]]
#: The reader's finding: (`last`, `top`, the ids of the calls found so far to run git) -> what was found in the rows
#: after `last` up to `top`, in the order of their rows.
Find = Callable[[int, int, Iterable[str]], List[Found]]
#: What the database's row `row_id` is now (the reader's: when it was stored, its type, its channel); None: no such row.
Mark = Callable[[int], Optional[str]]

#: Nothing found: what `git` has of a database with no file records.
NO_GIT: Dict[str, Any] = {"calls": {}, "changed": {}, "trees": []}

TABLES = ("""CREATE TABLE IF NOT EXISTS git_read (
    db    TEXT PRIMARY KEY,
    last  INTEGER NOT NULL,
    mark  TEXT NOT NULL,
    rules INTEGER NOT NULL
)""", """CREATE TABLE IF NOT EXISTS git_found (
    db      TEXT NOT NULL,
    row_id  INTEGER NOT NULL,
    kind    TEXT NOT NULL,
    call    TEXT NOT NULL,
    at      REAL,
    session TEXT NOT NULL,
    path    TEXT,
    how     TEXT,
    PRIMARY KEY (db, row_id, kind, call)
) WITHOUT ROWID""")


class Kept(Protocol):
    """Where what was found is kept on disk: the reader's database, the two tables made in it at their first write."""

    def reading(self) -> AbstractContextManager[Optional[sqlite3.Connection]]:
        """The database, read-only, closed after; None while there is none."""
        ...

    def writing(self, timeout: float) -> AbstractContextManager[sqlite3.Connection]:
        """The database in a transaction of its own (BEGIN IMMEDIATE), waiting `timeout` seconds at most on another's
        lock: committed at the end, rolled back if it raises."""
        ...


def _has(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def load(kept: Kept, db: str, mark: Mark) -> Tuple[int, List[Found]]:
    """What is kept of the database `db` (`mark`: what its rows are now): (the row it was read up to, what was found in
    it, in the order of its records) -- (0, []): nothing kept, or what is kept is of a database replaced since, or of
    other rules (module doc)."""
    with kept.reading() as conn:
        if conn is None or not _has(conn, "git_read") or not _has(conn, "git_found"):
            return 0, []
        r = conn.execute("SELECT last, mark, rules FROM git_read WHERE db = ?", (db,)).fetchone()
        if r is None or r[2] != RULES or r[0] <= 0 or mark(r[0]) != r[1]:
            return 0, []
        return r[0], conn.execute("SELECT row_id, kind, call, at, session, path, how FROM git_found "
                                  "WHERE db = ? AND row_id <= ? ORDER BY row_id", (db, r[0])).fetchall()


def save(kept: Kept, db: str, last: int, found: List[Found], fresh: bool, mark: Mark) -> bool:
    """Keep what was found in the database `db` up to its row `last` (`mark`: what its rows are now) -- `fresh`: in
    place of whatever is kept of it, else with it. False: not kept now (the reader's database locked by another's
    write past WAIT seconds, or row `last` gone), for the caller to keep with the next."""
    m = mark(last)
    if m is None:
        return False
    try:
        with kept.writing(WAIT) as w:
            for statement in TABLES:
                w.execute(statement)
            if fresh:
                w.execute("DELETE FROM git_found WHERE db = ?", (db,))
                w.execute("DELETE FROM git_read WHERE db = ?", (db,))
            w.executemany("INSERT OR IGNORE INTO git_found (db, row_id, kind, call, at, session, path, how) "
                          "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [(db, *f) for f in found])
            w.execute("INSERT INTO git_read (db, last, mark, rules) VALUES (?, ?, ?, ?) ON CONFLICT (db) DO UPDATE "
                      "SET last = excluded.last, mark = excluded.mark, rules = excluded.rules "
                      "WHERE excluded.last > git_read.last", (db, last, m, RULES))
    except sqlite3.OperationalError:
        return False
    return True


class _Held:
    """What `git` has of one database, in this process: what it found up to row `last`; `waiting`, of that, found
    since row `kept` (what is kept on disk up to), not kept yet -- `fresh`: in place of what is kept."""

    def __init__(self, last: int = 0, found: Iterable[Tuple[Any, ...]] = (), fresh: bool = True):
        self.got: Dict[str, Any] = {"calls": {}, "changed": {}, "trees": []}
        self.last = self.kept = last
        self.waiting: List[Found] = []
        self.fresh = fresh
        for f in found:
            _take(self.got, f)


_HELD: Dict[str, _Held] = {}   # a database's path -> what `git` has of it
_LOCK = threading.Lock()


def _take(got: Dict[str, Any], f: Tuple[Any, ...]) -> None:
    """One thing found (Found) taken into what `git` has (`got`)."""
    _, kind, cid, at, session, path, how = f
    if kind == CALL:
        got["calls"][cid] = (at, session)
    elif kind == CHANGED:
        got["changed"].setdefault(path, []).append((at, session, cid, how))
    elif kind == TREE:
        got["trees"].append({"root": path, "call": cid, "at": at})


def git(db: str, top: int, find: Find, mark: Mark, kept: Kept) -> Dict[str, Any]:
    """What git did to files in the database `db` (its path) up to its row `top`: {calls: {id: (when stored, session)}
    -- the calls that ran git so as to change a checkout's files; changed: {path: [(when, session, call, how)]} -- the
    files they changed, and how (created, modified, deleted); trees: [{root, call, at}] -- the work trees `git worktree
    add` made} -- what is held of it in this process, else what is kept (`load`), read on by the reader (`find`) from
    the row it was read up to, and what it found kept with the rest (`save`). A database whose newest row is older
    than the one read up to was made again since: read from its start."""
    with _LOCK:
        held = _HELD.get(db)
        if held is None:                             # not read in this process: as kept
            last, found = load(kept, db, mark)
            held = _HELD[db] = _Held(last, found, fresh=not last)
        if top < held.last:                          # not the database read before: made again since
            held = _HELD[db] = _Held()
        if top == held.last:
            return held.got
        found = find(held.last, top, held.got["calls"])
        for f in found:
            _take(held.got, f)
        held.last = top
        held.waiting += found
        if held.waiting or held.fresh or top - held.kept >= KEEP_ROWS:
            if save(kept, db, top, held.waiting, held.fresh, mark):
                held.waiting, held.fresh, held.kept = [], False, top
        return held.got


def forget(db: Optional[str] = None) -> None:
    """What is held in this process of the database `db` (None: of every one) forgotten, so that it is read again as
    kept: a reader that put rows in below the newest it read (a replay's), or a test's reader started again."""
    with _LOCK:
        if db is None:
            _HELD.clear()
        else:
            _HELD.pop(db, None)
