"""A group's database read in place, its writes kept apart: what a read that must change nothing reads through
(the manager's `context_only`, for a harness's side call).

    Overlay(path, log)  a connection to the file, read only (`mode=ro`), the log (`log`: log.db) attached to it read only
                        as the context side's own connection has it, as the sqlite3 connection a policy is given:
                        a statement that writes a table of the file writes a copy of that table instead, made in the
                        connection's own temp schema at the first such write (`copy`: the table's rows, indexes and
                        triggers) and read from then on in its place -- SQLite looks a name up in temp first. The
                        copies go with the connection: close() throws them away. Nothing of the file is written.

Which tables a statement writes, SQLite says as it prepares it (`set_authorizer`), the triggers it would fire
included: a write to the file's is refused there, the tables it names are copied, and the statement runs again. A
read that writes nothing copies nothing, and costs what it reads -- where a copy of the whole file cost as much
memory as the file and seconds of the session's lane (30 s on a home of 3.6 GB). The file is read as the manager's
own connection reads it, statement by statement, as other connections write it.

The log's tables are never written by a side call: a policy writes events through no call of its interface (it
inserts none; its store makes items, logs reads, keeps its own tables), so what a side call writes is the context
side's alone, copied here. A write to the log (none is made) is refused, not copied: its tables are the log service's,
and a copy of `events` would be the whole log (DESIGN.md, "Steps 16-21", 8).
"""

import sqlite3
from typing import Callable, List, Optional
from urllib.parse import quote

#: What an authorizer is asked for a statement that writes a table's rows: the table its first argument.
WRITES = (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE)
TEMP = "temp"


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class Overlay:
    def __init__(self, path: str, log: Optional[str] = None, timeout: float = 8.0):
        self.conn = sqlite3.connect(f"file:{quote(path)}?mode=ro", uri=True, timeout=timeout)
        if log is not None:
            self.conn.execute("ATTACH DATABASE ? AS log", (f"file:{quote(log)}?mode=ro",))
        self.conn.execute("PRAGMA temp_store = MEMORY")             # the copies in memory, never in a file
        self.wanted: List[str] = []                                  # the file's tables a statement would write
        self.conn.set_authorizer(self._authorize)

    def _authorize(self, action, table, column, db, trigger) -> int:
        if action in WRITES and db not in (TEMP, "log"):
            self.wanted.append(table)
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    def _again(self, run: Callable, *args):
        """`run(*args)` -- one statement, or one for many rows -- with the tables it writes copied first: run,
        refused, the copies made, run again."""
        while True:
            self.wanted = []
            try:
                return run(*args)
            except sqlite3.DatabaseError:
                wanted = [t for t in dict.fromkeys(self.wanted) if not self.has_copy(t)]
                if not wanted:                   # refused for another reason, or by a table that cannot be copied
                    raise
                for table in wanted:
                    self.copy(table)

    def has_copy(self, table: str) -> bool:
        return self.conn.execute("SELECT 1 FROM temp.sqlite_master WHERE type = 'table' AND name = ?",
                                 (table,)).fetchone() is not None

    def copy(self, table: str) -> None:
        """A copy of the file's `table` in the temp schema, where its name finds it first: its definition, its rows,
        then its indexes and triggers. At once, or not at all: within a transaction the policy rolls back after,
        it goes too (`has_copy`, then, says to make it again).

        Raises:
            sqlite3.OperationalError: the file has no such table (a view: never written here).
        """
        found = self.conn.execute("SELECT sql FROM main.sqlite_master WHERE type = 'table' AND name = ?",
                                  (table,)).fetchone()
        if found is None or not (found[0] or "").startswith("CREATE TABLE"):
            raise sqlite3.OperationalError(f"{table}: no table of the database to copy; not written")
        rest = [sql if kind == "index" else sql.replace("CREATE TRIGGER", "CREATE TEMP TRIGGER", 1)
                for kind, sql in self.conn.execute("SELECT type, sql FROM main.sqlite_master WHERE tbl_name = ? AND "
                                                   "type IN ('index', 'trigger') AND sql IS NOT NULL ORDER BY type",
                                                   (table,))]
        self.conn.execute("SAVEPOINT overlay_copy")
        try:
            self.conn.execute(found[0].replace("CREATE TABLE", "CREATE TEMP TABLE", 1))
            self.conn.execute(f"INSERT INTO temp.{_quoted(table)} SELECT * FROM main.{_quoted(table)}")
            for sql in rest:                         # an index on the copy is made in the temp schema, with it
                self.conn.execute(sql)
        except BaseException:
            self.conn.execute("ROLLBACK TO overlay_copy")
            self.conn.execute("RELEASE overlay_copy")
            raise
        self.conn.execute("RELEASE overlay_copy")

    # the sqlite3 connection's own methods, as a policy and the store's operations use them
    def execute(self, sql: str, parameters=()):
        return self._again(self.conn.execute, sql, parameters)

    def executemany(self, sql: str, parameters):
        return self._again(self.conn.executemany, sql, list(parameters))     # listed: run again with every one

    def __getattr__(self, name: str):
        return getattr(self.conn, name)

    def __enter__(self):
        self.conn.__enter__()
        return self

    def __exit__(self, *exc):
        return self.conn.__exit__(*exc)

    def close(self) -> None:
        self.conn.close()
