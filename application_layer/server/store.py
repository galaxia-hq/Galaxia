"""The application's own database, <home>/galaxia/galaxia.db (galaxia_home.py): the reader's records of groups and agents
-- saved.py's, seen.py's, avatars.py's, tasks.py's, hiding.py's, titles.py's tables -- apart from the agent layer's,
which keeps its own in its own folder of the home, which the application never opens.

Each table is declared once, by the module that keeps it (`table`): its statements (CREATE TABLE, its indexes), and what
becomes of its rows when what they name changes, as the agent layer tells the application (application_side.py):

    an actor moves to another group     a table with `actor` (the column naming an actor: its channel) has that actor's
                                        rows moved; `on_move`, a function of the table's own, does instead what it needs
    a group is merged into another      `merged`: MOVE (its rows to the other group's name), DROP (the group is gone:
                                        so are they), or a function of its own
    an actor is discarded               a table with `actor` loses its rows

and `tidy`, run after any of those has changed it. A table that names a group (a `gatherer` column) must say what a
merge does to it: there is no default, so one added later is decided, not forgotten.

A table is made when it is first written to (`write`, `transaction`), not before: seen.py tells "never kept" by its
absence. Read with `read()`, read-only, None while the file does not exist, and `has()`: a missing file or table is
nothing kept; any other error (the database locked past TIMEOUT seconds) is raised, never taken for nothing kept.

The file's schema has a version (PRAGMA user_version): SCHEMA_VERSION, what this code makes, each table as its
statement has it now. A change to a table later is a step of MIGRATIONS, {version: what it does to a file of the one
before} -- none yet -- run on a file of an older version as it is opened for a write, the tables it has then; a table
made later is made as its statement says.

`copy_in(old, new)`: the application's tables of the dashboard's own database copied into a new file, once
(galaxia_home.py's `copy_once`)."""

import importlib
import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple, Union
from urllib.request import pathname2url

from . import galaxia_home

TIMEOUT = 8                      # seconds a connection waits on another's lock before it raises
SCHEMA_VERSION = 1
#: version -> what it does to a file of the version before (its connection, in a transaction): none yet.
MIGRATIONS: Dict[int, Callable[[sqlite3.Connection], None]] = {}

MOVE, DROP = "move", "drop"
GROUP_COLUMN = re.compile(r"[(,]\s*gatherer\s+\w")       # a table's `gatherer` column, in its CREATE TABLE
Merged = Union[str, Callable[[sqlite3.Connection, str, str], None]]


@dataclass(frozen=True)
class Table:
    name: str
    statements: Tuple[str, ...]
    actor: Optional[str] = None                                   # the column naming an actor
    merged: Optional[Merged] = None
    on_move: Optional[Callable[[sqlite3.Connection, str, str, Sequence[str]], None]] = None
    tidy: Optional[Callable[[sqlite3.Connection, str], None]] = None


#: The modules of this package that declare tables: each imported before a move, a merge, a discard or a copy, so every
#: table is there, whatever the process has loaded so far (a test checks it is all of them).
MODULES = ("saved", "seen", "avatars", "tasks", "hiding", "titles", "home_instances")
TABLES: Dict[str, Table] = {}


def table(name: str, *statements: str, actor: Optional[str] = None, merged: Optional[Merged] = None, on_move=None,
          tidy=None) -> Table:
    """The table `name` declared (module doc) -> it. ValueError for one naming a group (a `gatherer` column) that does
    not say what a merge does to it."""
    if not statements or name not in statements[0]:
        raise ValueError(f"{name}: its CREATE TABLE first")
    if merged is None and GROUP_COLUMN.search(statements[0]):
        raise ValueError(f"{name} names a group: say what a merge does to its rows (merged=MOVE, DROP or a function)")
    if isinstance(merged, str) and merged not in (MOVE, DROP):
        raise ValueError(f"{name}: merged is MOVE, DROP or a function")
    t = Table(name, tuple(statements), actor, merged, on_move, tidy)
    TABLES[name] = t
    return t


def _declared() -> List[Table]:
    for module in MODULES:
        importlib.import_module(f"{__package__}.{module}")
    return list(TABLES.values())


def path() -> str:
    return galaxia_home.database()


def has(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def columns(conn: sqlite3.Connection, name: str) -> List[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({name})")]


def read(rows: bool = False) -> Optional[sqlite3.Connection]:
    """The database, read-only (`rows`: as sqlite3.Row); None while the file does not exist."""
    p = path()
    if not os.path.exists(p):
        return None
    conn = sqlite3.connect(f"file:{pathname2url(p)}?mode=ro", uri=True, timeout=TIMEOUT)
    if rows:
        conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def reading(rows: bool = False) -> Iterator[Optional[sqlite3.Connection]]:
    """`read()`, closed after."""
    conn = read(rows)
    try:
        yield conn
    finally:
        if conn is not None:
            conn.close()


def write(*tables: str, rows: bool = False, timeout: float = TIMEOUT) -> sqlite3.Connection:
    """The database for a change (autocommit; `transaction` for several statements as one): brought to SCHEMA_VERSION,
    and `tables` made, first; waiting `timeout` seconds at most on another's lock."""
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    conn = sqlite3.connect(p, timeout=timeout, isolation_level=None)
    if rows:
        conn.row_factory = sqlite3.Row
    try:
        _prepare(conn, tables)
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def transaction(*tables: str, rows: bool = False, timeout: float = TIMEOUT) -> Iterator[sqlite3.Connection]:
    """`write(*tables)` in a transaction of its own (BEGIN IMMEDIATE): committed at the end, rolled back if it raises."""
    conn = write(*tables, rows=rows, timeout=timeout)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _prepare(conn: sqlite3.Connection, tables: Iterable[str]) -> None:
    """On `conn` (autocommit): a file of an older schema brought to SCHEMA_VERSION (a new one marked with it), and the
    tables `tables` made, each that is not there yet."""
    wanted = [TABLES[t] for t in tables]
    if _version(conn) >= SCHEMA_VERSION and all(has(conn, t.name) for t in wanted):
        return
    conn.execute("BEGIN IMMEDIATE")                       # another process's, meanwhile: seen as done
    try:
        version = _version(conn)
        for step in range(version + 1, SCHEMA_VERSION + 1):
            if step in MIGRATIONS:
                MIGRATIONS[step](conn)
        if version < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        for t in wanted:
            if not has(conn, t.name):
                for statement in t.statements:
                    conn.execute(statement)
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


# -- what the agent layer tells of (application_side.py), each in the caller's transaction

def _tidy(conn: sqlite3.Connection, changed: Iterable[Table], *gatherers: str) -> None:
    """Each changed table's `tidy` for `gatherers`, once every table has changed: what one table's tidy reads of another
    (tasks.py's: `tasked` and `tasks`) is then as the change left it, whatever order the tables were declared in."""
    for t in changed:
        if t.tidy:
            for g in gatherers:
                t.tidy(conn, g)


def _present(conn: sqlite3.Connection) -> List[Table]:
    return [t for t in _declared() if has(conn, t.name)]


def move_actors(conn: sqlite3.Connection, gatherer: str, to: str, actors: Sequence[str]) -> None:
    """The rows of `actors` (channels, and app instances as "app:<id>") moved from the group `gatherer` to `to`, in every
    table that keeps any (module doc)."""
    if not actors:
        return
    marks = ", ".join("?" * len(actors))
    changed = []
    for t in _present(conn):
        if t.on_move:
            t.on_move(conn, gatherer, to, actors)
        elif t.actor:
            conn.execute(f"UPDATE {t.name} SET gatherer = ? WHERE gatherer = ? AND {t.actor} IN ({marks})",
                         (to, gatherer, *actors))
        else:
            continue
        changed.append(t)
    _tidy(conn, changed, gatherer, to)


def merge_group(conn: sqlite3.Connection, gatherer: str, to: str) -> None:
    """Every table's rows of the group `gatherer`, merged into `to`, as each says (module doc)."""
    changed = []
    for t in _present(conn):
        if t.merged == MOVE:
            conn.execute(f"UPDATE {t.name} SET gatherer = ? WHERE gatherer = ?", (to, gatherer))
        elif t.merged == DROP:
            conn.execute(f"DELETE FROM {t.name} WHERE gatherer = ?", (gatherer,))
        elif callable(t.merged):
            t.merged(conn, gatherer, to)
        else:
            continue
        changed.append(t)
    _tidy(conn, changed, to)


def discard_actor(conn: sqlite3.Connection, gatherer: str, actor: str) -> None:
    """Every row kept of the actor `actor` of `gatherer`, gone (module doc)."""
    changed = []
    for t in _present(conn):
        if t.actor:
            conn.execute(f"DELETE FROM {t.name} WHERE gatherer = ? AND {t.actor} = ?", (gatherer, actor))
            changed.append(t)
    _tidy(conn, changed, gatherer)


# -- what was kept before

def copy_in(old: str, new: str) -> List[str]:
    """The application's tables of the database `old` -- the dashboard's own, which the application kept them in
    before -- copied into a new file at `new`, read-only from `old`, in one read: each table there made as its statement
    says now, with every row, of the columns both have (one added since: NULL; one since dropped: left); a table's
    sequence (tasks' ids, never used again) carried on. -> the tables copied. Nothing when `new` is there already, or
    `old` keeps none of them. The file is made whole aside, then put in place."""
    if os.path.exists(new) or not os.path.isfile(old):
        return []
    tables = _declared()
    src = sqlite3.connect(f"file:{pathname2url(old)}?mode=ro", uri=True, timeout=TIMEOUT)
    tmp = f"{new}.{os.getpid()}.tmp"
    try:
        src.execute("BEGIN")                               # one read of them all
        there = [t for t in tables if has(src, t.name)]
        if not there:
            return []
        if os.path.exists(tmp):
            os.remove(tmp)
        dst = sqlite3.connect(tmp, isolation_level=None)
        try:
            dst.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            dst.execute("BEGIN IMMEDIATE")
            for t in there:
                for statement in t.statements:
                    dst.execute(statement)
                have = set(columns(src, t.name))
                both = [c for c in columns(dst, t.name) if c in have]
                dst.executemany(f"INSERT INTO {t.name} ({', '.join(both)}) VALUES ({', '.join('?' * len(both))})",
                                src.execute(f"SELECT {', '.join(both)} FROM {t.name}"))
            names = {t.name for t in there}
            for name, seq in (src.execute("SELECT name, seq FROM sqlite_sequence").fetchall()
                              if has(src, "sqlite_sequence") else []):
                if name in names and has(dst, "sqlite_sequence"):
                    if not dst.execute("UPDATE sqlite_sequence SET seq = max(seq, ?) WHERE name = ?",
                                       (seq, name)).rowcount:
                        dst.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (name, seq))
            dst.execute("COMMIT")
        except BaseException:
            if dst.in_transaction:
                dst.execute("ROLLBACK")
            raise
        finally:
            dst.close()
        os.replace(tmp, new)
        return [t.name for t in there]
    finally:
        src.rollback()
        src.close()
        if os.path.exists(tmp):
            os.remove(tmp)
