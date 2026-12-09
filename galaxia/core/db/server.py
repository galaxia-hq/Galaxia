"""The database service (DESIGN.md, step 38): the one process that opens the home's databases -- log.db,
agents/context.db, agents/agents.db, galaxia.db -- for every other process, which reads and writes them through it.
Served by the log service's process (galaxia/core/log/service.py: `start`, beside log.sock) on run/db.sock
(galaxia/core/home.py's `db_socket`), over utils/rpc; its interface db.json, its Python client client.py, the
platform's galaxia/platform/src/connections/services/db_client.ts. Standard library, galaxia.core and galaxia.utils alone.

SESSIONS. A client's `open` makes a session: one SQLite connection inside the service, read-only unless asked for
writing, with the other databases it joins across attached (the context side reads the log beside its own tables).
Its statements run one at a time, as SQLite runs them: many readers at once (WAL), one write transaction a database
at a time. A session belongs to the client's connection: when that ends, each of its sessions is closed, an open
transaction rolled back -- what keeps a client that crashed, or whose link dropped, from holding a lock.

THE WRITE LOCK, IN TURN. A write session's transaction -- a BEGIN, a SAVEPOINT that opens one, a write run on its own
-- first takes its database's turn: a queue, first come first served, waited for the session's `timeout` at most, then
"database is locked" (SQLite's own words, as a busy timeout says them today). The turn is the service's fairness
alone: SQLite's lock stays the rule, so processes that open the file themselves (older code, during an update) write
beside the service's sessions, waited for as SQLite waits (busy_timeout). No exclusive locking mode, no cache that
assumes the service is the only writer.

A TRANSACTION LEFT IDLE. A write transaction whose client sends nothing for IDLE_LIMIT seconds while another session
waits for the turn is rolled back, its client told at its next statement ({"rolled_back": why}). Never cut:
- a statement running, however long (a VACUUM, a migration's UPDATE, an index made): only a transaction idle between
  statements is;
- a transaction no other session waits for;
- a session opened `long` (its reason said: a migration, the list's conversion, a context build that holds its
  transaction across work of its own);
- a backup (`backup`): the service's own, no client transaction.

WRITES RECORDED, SO A RETRY NEVER WRITES TWICE. A write carries its client's id (`txid`): a transaction's, sent with
its BEGIN and its COMMIT, or a write run on its own (an INSERT, UPDATE, DELETE, REPLACE or WITH statement, run in a
transaction of its own). Where it changed anything, the id is written to the database's COMMITS table in the same
transaction, just before its COMMIT -- committed with it or not at all. A client that lost the answer (the service
died, the link dropped) asks `committed` once the service is back: it answers once no session still settles that id
(a statement still running finishes first, and one whose client hung up is rolled back rather than committed), from
the table. Kept KEEP_COMMITS seconds. A statement of another kind run on its own (CREATE, ALTER, a PRAGMA) is
retried as it is: schema statements are made to run twice (IF NOT EXISTS).

FOLLOWING. `follow` tells each commit to a database, whoever made it: a thread reads each database's
`PRAGMA data_version` every WATCH_TICK seconds (at once after a session's commit), which moves when any other
connection commits -- a session's, or another process's on the file.

    start(home, stopping)     the service on the home's db socket: its server and threads, until stopped (`stop()`)
    Beside(home, stop, said)  the same in the log service's process, never in the log's way: one that cannot
                              start said in the log and tried again every DB_RETRY seconds
    main()                    the service on its own, for every database under a folder: the test suite's
                              (`python -P -m galaxia.core.db.server --root F --socket S --parent P`)
    Service, Database, Session, Handlers
"""

import collections
import itertools
import os
import re
import sqlite3
import threading
import time
from typing import Any, Callable, Deque, Dict, Iterator, List, Optional, Sequence, Set, cast
from urllib.parse import quote

from galaxia.core import home as homes
from galaxia.core.db.overlay import Writes
from galaxia.core.db.sql import DML, ENDS, READS, keyword, savepoint_name, statements, value_in, value_out
from galaxia.utils import rpc
from galaxia.utils.rpc.link import Link

INTERFACE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db.json")
NAME = "db"
PAGE = 2000                     # rows an answer carries, at most, by default: the rest by `more`
MAX_CURSORS = 64                # cursors a session keeps open for `more`: past it, the oldest let go of
IDLE_LIMIT = 30.0               # seconds a write transaction may sit idle holding the turn while another waits
MONITOR_TICK = 1.0              # how often idle transactions are looked at
WATCH_TICK = 0.05               # how often each database's data_version is read
IDLE_TICK = 1.0                 # ... how often the watch wakes while no database is known yet (an idle service's cost)
KEEP_COMMITS = 86400.0          # how long a write's id is kept (seconds)
PRUNE_EVERY = 500               # ... the old ones deleted once every this many recorded
COMMITS = "_db_service_commits"
SETTLE_WAIT = 10.0              # how long `committed` waits for a session still settling the id, by default
DB_RETRY = 5.0                  # seconds between tries of a service that could not start beside the log (Beside)
#: A test's (the retry test): the service ends at that point of a commit -- "before_commit" or "after_commit" -- once,
#: while the file TEST_EXIT_MARK names exists (removed as it ends), so the service started again goes on.
TEST_EXIT, TEST_EXIT_MARK = "GALAXIA_DB_TEST_EXIT", "GALAXIA_DB_TEST_EXIT_MARK"

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def say(text: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} db service {os.getpid()}: {text}", flush=True)


def _test_exit(point: str) -> None:
    if os.environ.get(TEST_EXIT) != point:
        return
    mark = os.environ.get(TEST_EXIT_MARK)
    if not mark:
        return
    try:
        os.unlink(mark)
    except OSError:
        return
    say(f"a test's exit at {point}")
    os._exit(17)


# -------------------------------------------------------------------------------------------- values, both ways


def params_in(p: Any) -> Any:
    if p is None:
        return ()
    if isinstance(p, dict) and not (len(cast(Dict[str, Any], p)) == 1 and ("$b" in p or "$f" in p)):
        return {str(k).lstrip("$:@"): value_in(v) for k, v in cast(Dict[str, Any], p).items()}
    if isinstance(p, (list, tuple)):
        return [value_in(v) for v in cast(Sequence[Any], p)]
    raise rpc.Invalid(f"a statement's parameters are a list or an object, not {type(cast(object, p)).__name__}")


def rows_out(rows: Sequence[Sequence[Any]]) -> List[List[Any]]:
    return [[value_out(v) for v in r] for r in rows]


def refused(exc: sqlite3.Error) -> rpc.Refused:
    """An SQLite error as an answer says it: its class's name, its words, its error name where SQLite gives one."""
    details: Dict[str, Any] = {"sqlite": type(exc).__name__}
    name = getattr(exc, "sqlite_errorname", None)
    if name:
        details["errorname"] = name
    code = getattr(exc, "sqlite_errorcode", None)
    if isinstance(code, int):
        details["errorcode"] = code
    return rpc.Refused(str(exc), details)


def _uri(path: str, read_only: bool) -> str:
    return f"file:{quote(path)}" + ("?mode=ro" if read_only else "")


# -------------------------------------------------------------------------------------------- a database


class Database:
    """One file the service opens: its turn for writing, and what is known of its changes (module doc)."""

    def __init__(self, service: "Service", path: str):
        self.service, self.path = service, path
        self.cond = threading.Condition()
        self.holder: Optional["Session"] = None
        self.queue: Deque["Session"] = collections.deque()
        self.version = 0                                # this service's sightings of its changes
        self.watch: Optional[sqlite3.Connection] = None
        self.seen: Optional[int] = None                 # its data_version, as last read
        self.recorded = 0
        self.commits_ready = False                      # its writes' records' table known to be there

    def take(self, s: "Session", timeout: float) -> None:
        """The turn for `s`, waited for in order (`timeout` seconds at most: "database is locked")."""
        stats = self.service.stats
        with self.cond:
            if self.holder is s:
                return
            self.queue.append(s)
            asked = time.monotonic()
            end = asked + timeout
            try:
                while self.holder is not None or self.queue[0] is not s:
                    left = end - time.monotonic()
                    if left <= 0:
                        stats["turns_refused"] += 1
                        raise sqlite3.OperationalError("database is locked")
                    self.cond.wait(min(left, 1.0))
                self.holder = s
                s.holding_since = time.monotonic()
                waited = s.holding_since - asked
                stats["turns"] += 1
                stats["turn_wait_total"] += waited
                stats["turn_wait_max"] = max(stats["turn_wait_max"], waited)
            finally:
                try:
                    self.queue.remove(s)
                except ValueError:
                    pass
                self.cond.notify_all()

    def let_go(self, s: "Session") -> None:
        with self.cond:
            if self.holder is s:
                self.holder = None
                self.cond.notify_all()

    def waiting(self) -> int:
        with self.cond:
            return len(self.queue)

    def rang(self) -> None:
        """A session committed here: its followers told at once, not at the next tick."""
        self.service.rung.set()


# -------------------------------------------------------------------------------------------- a session


class Session:
    """One SQLite connection a client opened (module doc)."""

    def __init__(self, service: "Service", sid: int, db: Database, write: bool, attach: Sequence[Any], long: str,
                 timeout: float, name: str, overlay: bool = False):
        self.service, self.id, self.db, self.write, self.long, self.timeout, self.name = \
            service, sid, db, write, long, timeout, name
        if overlay and write:
            raise rpc.Invalid("an overlay session is read only: its writes go to copies (overlay.py)")
        self.lock = threading.Lock()                    # one statement at a time
        # (an overlay session's connection begins its transactions as sqlite3's legacy control does -- after a
        # statement is prepared, so the copies its writes make come before its transaction, as the context side's
        # own connection had them; its client sends no BEGIN of its own: client.py)
        self.conn = sqlite3.connect(_uri(db.path, not write), uri=True, timeout=timeout,
                                    isolation_level=cast(Any, "" if overlay else None), check_same_thread=False)
        try:
            self.conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
            for given in attach:
                a = cast(Dict[str, Any], given) if isinstance(given, dict) else {}
                alias = a.get("as")
                if not isinstance(a.get("db"), str) or not isinstance(alias, str) or not _IDENT.match(alias):
                    raise rpc.Invalid(f"an attachment is {{db, as, write?}}, `as` a name: not {given!r}")
                other = service.database(a["db"])
                self.conn.execute(f"ATTACH DATABASE ? AS {alias}", (_uri(other.path, not a.get("write")),))
            #: (step 38.4) its writes kept apart, in copies of the tables in its temp schema (overlay.py)
            self.overlay: Optional[Writes] = Writes(self.conn) if overlay else None
            if write and not db.commits_ready:         # (the writes' records' table made as the first write session
                self._commits_table()                   # opens, not at a first write: what a client reads of the
                db.commits_ready = True                 # file's schema then stays as it is: step 38.4)
        except BaseException:
            self.conn.close()
            raise
        self.cursors: "collections.OrderedDict[int, sqlite3.Cursor]" = collections.OrderedDict()
        self.made = itertools.count(1)
        self.txid: Optional[str] = None                 # the open transaction's id, its client's
        self.base = 0                                   # total_changes as it began
        self.opened_by: Optional[str] = None            # the savepoint that opened it
        self.holding = False                            # it holds its database's turn
        self.holding_since = 0.0
        self.busy = False                               # a statement of its runs now
        self.last = time.monotonic()                    # its last statement's end
        self.rolled_back: Optional[str] = None          # why the service rolled its transaction back: told once
        self.closed = False

    # -- running a statement

    def run(self, sql: str, params: Any, many: bool, script: bool, txid: Optional[str], page: int) -> Dict[str, Any]:
        conn = self.conn
        if script:
            return self._script(sql)
        kw = keyword(sql)
        if not conn.in_transaction:
            if kw in ("BEGIN", "SAVEPOINT"):
                return self._begin(sql, params, txid, kw, page)
            if self.write and kw in DML:
                return self._alone(sql, params, many, txid)
            if self.write and kw not in READS:          # a schema statement, a VACUUM, ...: the turn while it runs
                self._take()
                try:
                    out = self._answer(self._exec(sql, params, many), None)
                finally:
                    if not conn.in_transaction:
                        self._ended(None)
                return out
            return self._answer(self._exec(sql, params, many), page)
        ends = kw in ENDS or (kw == "RELEASE" and self.opened_by is not None
                              and savepoint_name(sql) == self.opened_by)
        if ends and self.write:
            if self.txid and conn.total_changes != self.base:
                self._record(self.txid, None, None)
            _test_exit("before_commit")
            if _hung_up():
                conn.execute("ROLLBACK")
                self._ended(None)
                raise rpc.Lost("its client hung up before its COMMIT: rolled back")
        try:
            cur = self._exec(sql, params, many)
            out = self._answer(cur, page)
        finally:
            if not conn.in_transaction:
                self._ended(None)
        if ends:
            _test_exit("after_commit")
        return out

    def _begin(self, sql: str, params: Any, txid: Optional[str], kw: str, page: int) -> Dict[str, Any]:
        conn = self.conn
        if self.write:
            self._take()
        try:
            cur = self._exec(sql, params, False)
        except BaseException:
            if not conn.in_transaction:
                self._ended(None)
            raise
        if conn.in_transaction:
            self.txid, self.base = txid, conn.total_changes
            self.opened_by = savepoint_name(sql) if kw == "SAVEPOINT" else None
            if txid:
                self.service.settling(txid, +1)
        else:
            self._ended(None)
        return self._answer(cur, page)

    def _alone(self, sql: str, params: Any, many: bool, txid: Optional[str]) -> Dict[str, Any]:
        """A write run on its own: a transaction of its own, its id recorded with its commit (module doc)."""
        conn = self.conn
        self._take()
        if txid:
            self.service.settling(txid, +1)
        changed = False
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                before = conn.total_changes
                out = self._answer(self._exec(sql, params, many), None)    # (every row, RETURNING's, before it ends)
                changed = conn.total_changes != before
                if txid and changed:
                    self._record(txid, out["rowcount"], out["lastrowid"])
                _test_exit("before_commit")
                if _hung_up():
                    raise rpc.Lost("its client hung up before its commit: rolled back")
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            _test_exit("after_commit")
        finally:
            if txid:
                self.service.settling(txid, -1)
            self._let_go()
        if changed:
            self.db.rang()
        out["changes"], out["in_transaction"] = conn.total_changes, conn.in_transaction
        return out

    def _script(self, sql: str) -> Dict[str, Any]:
        conn = self.conn
        if self.write and not self.holding:
            self._take()
        before = conn.total_changes
        try:
            for statement in statements(sql):           # (one by one in the session's own transaction: never the
                conn.execute(statement)                 # COMMIT executescript makes first -- a client wanting that,
        finally:                                        # Python's, sends it: client.py's script_of_cursor)
            if not conn.in_transaction:
                self._ended(None)
        if conn.total_changes != before:
            self.db.rang()
        return {"columns": None, "rows": [], "cursor": None, "rowcount": -1, "lastrowid": None,
                "changes": conn.total_changes, "in_transaction": conn.in_transaction}

    def _exec(self, sql: str, params: Any, many: bool) -> sqlite3.Cursor:
        if many:
            if not isinstance(params, list):
                raise rpc.Invalid("`many`: its parameters are a list of each statement's")
            rows = [params_in(p) for p in cast(List[Any], params)]
            if self.overlay is not None:
                return cast(sqlite3.Cursor, self.overlay.again(self.conn.executemany, sql, rows))
            return self.conn.executemany(sql, rows)
        # (none given -- not even an empty list -- bound as sqlite3 binds none: unbound marks read as NULL, what
        # an EXPLAIN of a statement with marks is asked with)
        args = (sql,) if params is None else (sql, params_in(params))
        if self.overlay is not None:
            return cast(sqlite3.Cursor, self.overlay.again(self.conn.execute, *args))
        return self.conn.execute(*args)

    def _answer(self, cur: sqlite3.Cursor, page: Optional[int]) -> Dict[str, Any]:
        cols = [d[0] for d in cur.description] if cur.description else None
        rows: List[Any] = []
        kept = None
        if cols is not None:
            if page is None:
                rows = cur.fetchall()
            else:
                rows = cur.fetchmany(max(1, page))
                if len(rows) >= max(1, page):
                    kept = self._keep(cur)
        return {"columns": cols, "rows": rows_out(rows), "cursor": kept, "rowcount": cur.rowcount,
                "lastrowid": cur.lastrowid, "changes": self.conn.total_changes,
                "in_transaction": self.conn.in_transaction}

    def _keep(self, cur: sqlite3.Cursor) -> int:
        cid = next(self.made)
        self.cursors[cid] = cur
        while len(self.cursors) > MAX_CURSORS:
            _, old = self.cursors.popitem(last=False)
            old.close()
        return cid

    def more(self, cid: int, page: int) -> Dict[str, Any]:
        cur = self.cursors.get(cid)
        if cur is None:
            raise rpc.Refused(f"no cursor {cid} in session {self.id}: read to its end, or let go of")
        rows = cur.fetchmany(max(1, page))
        more: Optional[int] = cid
        if len(rows) < max(1, page):
            self.cursors.pop(cid, None)
            cur.close()
            more = None
        return {"rows": rows_out(rows), "cursor": more}

    def forget(self, cid: int) -> None:
        cur = self.cursors.pop(cid, None)
        if cur is not None:
            cur.close()

    # -- the turn, the transaction's end, the record

    def _take(self) -> None:
        if not self.holding:
            self.db.take(self, self.timeout)
            self.holding = True

    def _let_go(self) -> None:
        if self.holding:
            self.holding = False
            self.db.let_go(self)

    def _ended(self, why: Optional[str]) -> None:
        """Its transaction over -- committed, rolled back by its client, or by the service (`why`)."""
        changed = self.conn.total_changes != self.base if self.txid is not None or self.holding else False
        if self.txid:
            self.service.settling(self.txid, -1)
        self.txid, self.opened_by = None, None
        self._let_go()
        if why:
            self.rolled_back = why
        if changed:
            self.db.rang()

    def _commits_table(self) -> None:
        """The writes' records' table (COMMITS), made where the file has none yet."""
        if self.conn.execute("SELECT 1 FROM main.sqlite_master WHERE type = 'table' AND name = ?",
                             (COMMITS,)).fetchone() is None:
            self.conn.execute(f"CREATE TABLE IF NOT EXISTS main.{COMMITS} (id TEXT PRIMARY KEY, at REAL NOT NULL, "
                              "rowcount INTEGER, lastrowid INTEGER)")

    def _record(self, txid: str, rowcount: Optional[int], lastrowid: Optional[int]) -> None:
        conn = self.conn
        conn.execute(f"CREATE TABLE IF NOT EXISTS main.{COMMITS} (id TEXT PRIMARY KEY, at REAL NOT NULL, "
                     "rowcount INTEGER, lastrowid INTEGER)")
        now = time.time()
        conn.execute(f"INSERT OR REPLACE INTO main.{COMMITS} VALUES (?, ?, ?, ?)", (txid, now, rowcount, lastrowid))
        self.db.recorded += 1
        self.service.stats["writes_recorded"] += 1
        if self.db.recorded % PRUNE_EVERY == 1:
            conn.execute(f"DELETE FROM main.{COMMITS} WHERE at < ?", (now - KEEP_COMMITS,))

    def roll_back_idle(self, why: str) -> bool:
        """Its transaction rolled back by the service (an idle one, holding the turn while others wait): False where a
        statement of its runs now (never cut) or it holds none."""
        if not self.lock.acquire(blocking=False):
            return False
        try:
            if self.busy or not self.holding or not self.conn.in_transaction:
                return False
            try:
                self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self._ended(why)
            return True
        finally:
            self.lock.release()

    def close(self) -> None:
        with self.lock:
            if self.closed:
                return
            self.closed = True
            for cur in self.cursors.values():
                try:
                    cur.close()
                except sqlite3.Error:
                    pass
            self.cursors.clear()
            try:
                if self.conn.in_transaction:
                    self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self._ended(None)
            self.conn.close()


def _hung_up() -> bool:
    request = rpc.current()
    return request is not None and request.stopped()


# -------------------------------------------------------------------------------------------- the service


class Follower:
    def __init__(self, paths: Optional[Set[str]]):
        self.paths = paths
        self.queue: Deque[Dict[str, Any]] = collections.deque()
        self.cond = threading.Condition()
        self.gone = False

    def tell(self, item: Dict[str, Any]) -> None:
        if self.paths is not None and item["db"] not in self.paths:
            return
        with self.cond:
            if len(self.queue) > 10000:
                self.gone = True
            else:
                self.queue.append(item)
            self.cond.notify()

    def take(self, wait: float) -> List[Dict[str, Any]]:
        with self.cond:
            if not self.queue and not self.gone:
                self.cond.wait(wait)
            items = list(self.queue)
            self.queue.clear()
            return items

    def end(self) -> None:
        with self.cond:
            self.gone = True
            self.cond.notify()


class Service:
    """The service's state (module doc)."""

    def __init__(self, home: str, stopping: threading.Event):
        self.home, self.stopping = home, stopping
        self.real = os.path.realpath(home)
        self.lock = threading.Lock()
        self.databases: Dict[str, Database] = {}
        self.sessions: Dict[int, Session] = {}
        self.ids = itertools.count(1)
        self.settled = threading.Condition()
        self._settling: Dict[str, int] = {}
        self.followers: List[Follower] = []
        self.rung = threading.Event()
        self.started = time.time()
        self._said: Dict[str, str] = {}                # what each of its threads last said of an error
        self.stats: Dict[str, Any] = collections.defaultdict(float)
        for k in ("sessions", "statements", "turns", "turns_refused", "rolled_back_idle", "writes_recorded",
                  "follows", "hung_up"):
            self.stats[k] = 0

    def database(self, path: Any) -> Database:
        if not isinstance(path, str) or not path:
            raise rpc.Invalid("no db")
        path = os.path.abspath(path)
        if not os.path.realpath(path).startswith(self.real + os.sep):
            raise rpc.Refused(f"not a database of this home ({self.home}): {path}")
        with self.lock:
            db = self.databases.get(path)
            if db is None:
                db = self.databases[path] = Database(self, path)
                self.rung.set()                         # (watched from now on)
            return db

    def open(self, db: str, write: bool, attach: Sequence[Any], long: str, timeout: float, name: str,
             overlay: bool = False) -> Session:
        d = self.database(db)
        sid = next(self.ids)
        s = Session(self, sid, d, write, attach, long, timeout, name, overlay)
        with self.lock:
            self.sessions[sid] = s
        self.stats["sessions"] += 1
        return s

    def closed(self, s: Session) -> None:
        s.close()
        with self.lock:
            self.sessions.pop(s.id, None)

    def hung_up(self, link: Link) -> None:
        """A client's connection ended: its sessions closed (on a thread: a statement of one may still run)."""
        sessions = cast(Dict[int, Session], link.data.pop("db_sessions", None) or {})
        if not sessions:
            return
        self.stats["hung_up"] += 1

        def close() -> None:
            for s in list(sessions.values()):
                self.closed(s)
        threading.Thread(target=close, name="db-hung-up", daemon=True).start()

    # -- writes being settled

    def settling(self, txid: str, by: int) -> None:
        with self.settled:
            n = self._settling.get(txid, 0) + by
            if n > 0:
                self._settling[txid] = n
            else:
                self._settling.pop(txid, None)
                self.settled.notify_all()

    def committed(self, db: str, txid: str, wait: float) -> Dict[str, Any]:
        d = self.database(db)
        end = time.monotonic() + max(0.0, wait)
        with self.settled:
            while self._settling.get(txid) and time.monotonic() < end:
                self.settled.wait(max(0.01, end - time.monotonic()))
            still = bool(self._settling.get(txid))
        row = None
        if os.path.exists(d.path):
            conn = sqlite3.connect(_uri(d.path, True), uri=True, timeout=8.0)
            try:
                row = conn.execute(f"SELECT rowcount, lastrowid FROM {COMMITS} WHERE id = ?", (txid,)).fetchone()
            except sqlite3.OperationalError as exc:
                if "no such table" not in str(exc):
                    raise
            finally:
                conn.close()
        return {"committed": row is not None, "rowcount": row[0] if row else None,
                "lastrowid": row[1] if row else None, "settling": still}

    # -- following

    def follow(self, dbs: Optional[Sequence[str]]) -> Iterator[Dict[str, Any]]:
        paths = {self.database(d).path for d in dbs} if dbs else None
        f = Follower(paths)
        with self.lock:
            self.followers.append(f)
            known = list(self.databases.values())
        self.stats["follows"] += 1
        request = rpc.current()
        try:
            for d in known:
                if paths is None or d.path in paths:
                    yield {"db": d.path, "version": d.version}
            while not f.gone and not self.stopping.is_set():
                items = f.take(1.0)
                if request is not None and request.stopped():
                    return
                yield from items
        finally:
            f.end()
            with self.lock:
                if f in self.followers:
                    self.followers.remove(f)

    def _publish(self, item: Dict[str, Any]) -> None:
        with self.lock:
            followers = list(self.followers)
        for f in followers:
            f.tell(item)

    def watch(self) -> None:
        """Each database's data_version read every WATCH_TICK (at once once rung): a change told (module doc). An
        error of its own said once and gone past: the thread never ends before the service does."""
        while not self.stopping.is_set():
            with self.lock:
                none = not self.databases
            self.rung.wait(IDLE_TICK if none else WATCH_TICK)     # (none known yet: rung as the first is)
            self.rung.clear()
            try:
                self._watch_once()
            except Exception as exc:  # noqa: BLE001 - never the log's trouble, nor the service's end
                self._said_once("watch", exc)

    def _said_once(self, where: str, exc: BaseException) -> None:
        said = f"{type(exc).__name__}: {exc}"
        if self._said.get(where) != said:
            self._said[where] = said
            say(f"its {where} thread met an error, and goes on: {said}")

    def _watch_once(self) -> None:
        with self.lock:
            dbs = list(self.databases.values())
        for d in dbs:
            try:
                if d.watch is None:
                    # (not before the file holds a database: a connection made on an empty file never sees a
                    # change made after -- what changed meanwhile is told as it is first read, below)
                    if not os.path.exists(d.path) or os.path.getsize(d.path) == 0:
                        continue
                    d.watch = sqlite3.connect(_uri(d.path, True), uri=True, timeout=1.0, check_same_thread=False)
                version = d.watch.execute("PRAGMA data_version").fetchone()[0]
            except (sqlite3.Error, OSError):
                if d.watch is not None:
                    d.watch.close()
                d.watch = None
                continue
            if d.seen is None:                      # (first read: what may have changed since it was known, told)
                d.seen = version
                d.version += 1
                self._publish({"db": d.path, "version": d.version})
            elif version != d.seen:
                d.seen = version
                d.version += 1
                self._publish({"db": d.path, "version": d.version})

    def monitor(self) -> None:
        """Idle write transactions holding a turn others wait for, rolled back (module doc); an error of its own said
        once and gone past."""
        while not self.stopping.wait(MONITOR_TICK):
            try:
                self._monitor_once()
            except Exception as exc:  # noqa: BLE001 - never the log's trouble, nor the service's end
                self._said_once("monitor", exc)

    def _monitor_once(self) -> None:
        with self.lock:
            dbs = list(self.databases.values())
        now = time.monotonic()
        for d in dbs:
            with d.cond:
                holder, waiting = d.holder, len(d.queue)
            if holder is None or not waiting or holder.long or holder.busy:
                continue
            idle = now - holder.last
            if idle < IDLE_LIMIT:
                continue
            why = (f"rolled back by the database service: this transaction held {os.path.basename(d.path)}'s write "
                   f"lock {idle:.0f} s with no statement while {waiting} other session(s) waited (the limit is "
                   f"{IDLE_LIMIT:g} s; a session opened `long` has none). Nothing of it was committed: run it "
                   f"again.")
            if holder.roll_back_idle(why):
                self.stats["rolled_back_idle"] += 1
                say(f"{why} (session {holder.id} {holder.name!r})")

    # -- the rest

    def backup(self, db: str, to: str) -> Dict[str, Any]:
        d = self.database(db)
        target = os.path.abspath(to)
        if not os.path.realpath(os.path.dirname(target)).startswith(self.real):
            raise rpc.Refused(f"a backup goes in this home ({self.home}): not {target}")
        src = sqlite3.connect(_uri(d.path, True), uri=True, timeout=8.0)
        try:
            dst = sqlite3.connect(target)
            try:
                src.backup(dst)
                pages = dst.execute("PRAGMA page_count").fetchone()[0]
            finally:
                dst.close()
        finally:
            src.close()
        return {"pages": pages}

    def check(self, db: str) -> Dict[str, Any]:
        d = self.database(db)
        conn = sqlite3.connect(_uri(d.path, True), uri=True, timeout=8.0)
        try:
            rows = [r[0] for r in conn.execute("PRAGMA quick_check").fetchall()]
        finally:
            conn.close()
        return {"ok": rows == ["ok"], "problems": [] if rows == ["ok"] else rows}

    def counts(self) -> Dict[str, Any]:
        with self.lock:
            sessions = len(self.sessions)
            dbs = {p: {"version": d.version, "waiting": len(d.queue), "held": d.holder is not None}
                   for p, d in self.databases.items()}
        return {**self.stats, "open_sessions": sessions, "databases": dbs, "followers": len(self.followers),
                "up": time.time() - self.started}

    def stop(self) -> None:
        with self.lock:
            sessions, self.sessions = list(self.sessions.values()), {}
            followers, self.followers = self.followers, []
            dbs = list(self.databases.values())
        for f in followers:
            f.end()
        for s in sessions:
            try:
                s.close()
            except Exception:  # noqa: BLE001 - each closed as it can be
                pass
        for d in dbs:
            if d.watch is not None:
                d.watch.close()
                d.watch = None


class Handlers:
    """db.json's ops (rpc's handlers): an SQLite error answered `refused` with {"sqlite": its class}."""

    def __init__(self, service: Service):
        self.service = service

    @staticmethod
    def _sessions() -> Dict[int, Session]:
        request = rpc.current()
        if request is None:
            return {}
        return cast(Dict[int, Session], request.link.data.setdefault("db_sessions", {}))

    def _session(self, session: int) -> Session:
        s = self._sessions().get(session)
        if s is None or s.closed:
            raise rpc.Refused(f"no session {session} on this connection: its connection to the database service "
                              "ended, or the service started again", {"lost": True})
        return s

    def open(self, db: str, write: bool = False, attach: Any = (), long: str = "", timeout: float = 8.0,
             name: str = "", overlay: bool = False) -> Dict[str, Any]:
        request = rpc.current()
        try:
            s = self.service.open(db, write, attach or (), long, float(timeout), name, bool(overlay))
        except sqlite3.Error as exc:
            raise refused(exc) from None
        if request is not None:
            self._sessions()[s.id] = s
        return {"session": s.id, "db": s.db.path, "write": s.write}

    def run(self, session: int, sql: str, params: Any = None, many: bool = False, script: bool = False,
            txid: Optional[str] = None, page: int = PAGE) -> Dict[str, Any]:
        s = self._session(session)
        with s.lock:
            if s.closed:
                raise rpc.Refused(f"session {session} is closed", {"lost": True})
            if s.rolled_back:
                why, s.rolled_back = s.rolled_back, None
                raise rpc.Refused(why, {"rolled_back": why})
            s.busy = True
            try:
                self.service.stats["statements"] += 1
                return s.run(sql, params, many, script, txid, page)
            except sqlite3.Error as exc:
                raise refused(exc) from None
            finally:
                s.busy = False
                s.last = time.monotonic()

    def more(self, session: int, cursor: int, page: int = PAGE) -> Dict[str, Any]:
        s = self._session(session)
        with s.lock:
            try:
                return s.more(cursor, page)
            except sqlite3.Error as exc:
                raise refused(exc) from None

    def forget(self, session: int, cursor: int) -> None:
        try:
            s = self._session(session)
        except rpc.Refused:
            return
        with s.lock:
            s.forget(cursor)

    def close(self, session: int) -> None:
        s = self._sessions().pop(session, None)
        if s is not None:
            self.service.closed(s)

    def committed(self, db: str, txid: str, wait: float = SETTLE_WAIT) -> Dict[str, Any]:
        try:
            return self.service.committed(db, txid, float(wait))
        except sqlite3.Error as exc:
            raise refused(exc) from None

    def follow(self, dbs: Optional[List[str]] = None) -> Iterator[Dict[str, Any]]:
        return self.service.follow(dbs)

    def backup(self, db: str, to: str) -> Dict[str, Any]:
        try:
            return self.service.backup(db, to)
        except sqlite3.Error as exc:
            raise refused(exc) from None

    def check(self, db: str) -> Dict[str, Any]:
        try:
            return self.service.check(db)
        except sqlite3.Error as exc:
            raise refused(exc) from None

    def stats(self) -> Dict[str, Any]:
        return self.service.counts()


_interface: Optional[rpc.Interface] = None


def interface() -> rpc.Interface:
    global _interface
    if _interface is None:
        _interface = rpc.Interface.load(INTERFACE_FILE)
    return _interface


class Running:
    """The service as `start` started it: `stop()` ends it -- its sessions closed, their transactions rolled back."""

    def __init__(self, service: Service, server: rpc.Server, path: str):
        self.service, self.server, self.path = service, server, path

    def stop(self, wait: float = 1.0) -> None:
        self.service.stopping.set()
        self.server.stop(wait)
        self.service.stop()


#: The files the service's process may hold open, at least: each session holds its database's file, its -wal and
#: -shm, and those of what it attaches -- the macOS default of 256 is met by a few dozen sessions (a test run's
#: hundreds of threads' connections, a busy home's workers): past it, "unable to open database file".
OPEN_FILES = 10240


def _more_files() -> None:
    """The process's limit of open files raised to OPEN_FILES (or its hard limit, if lower) -- once, as it serves."""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        want = OPEN_FILES if hard == resource.RLIM_INFINITY else min(OPEN_FILES, hard)
        if soft != resource.RLIM_INFINITY and soft < want:
            resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
    except (ImportError, ValueError, OSError):
        pass                                            # (as it was: said by SQLite when met)


def _serve(service: Service, path: str) -> Running:
    _more_files()
    server = rpc.Server(path, interface(), Handlers(service), name=NAME, on_closed=service.hung_up)
    server.start()
    for target, name in ((service.watch, "db-watch"), (service.monitor, "db-monitor")):
        threading.Thread(target=target, name=name, daemon=True).start()
    return Running(service, server, path)


def start(home: str, stopping: Optional[threading.Event] = None, path: Optional[str] = None) -> Running:
    """The database service for `home` on `path` (its db socket by default), answering from now on (module doc)."""
    service = Service(home, stopping or threading.Event())
    homes.run(home, make=True)
    path = path or homes.db_socket(home)
    running = _serve(service, path)
    say(f"serving {path} for {home} (db {interface().version})")
    return running


class Beside:
    """The service in the log service's process (galaxia/core/log/service.py), never in the log's way: started now,
    or -- where it cannot be (its socket not to be made, an error of its own) -- that said in the log (`said`) and
    tried again every DB_RETRY seconds while the log goes on; its own stop, set by `stop()` alone, so nothing of it
    ends the log. An error in a session is that session's answer (rpc's); one in its threads said and gone past."""

    def __init__(self, home: str, log_stopping: threading.Event, said: Callable[[str], None]):
        self.home, self.said = home, said
        self.stopping = threading.Event()               # its own: the log's stop is not handed to it
        self.log_stopping = log_stopping
        self.running: Optional[Running] = None
        self.lock = threading.Lock()
        self.last = ""
        if not self._try(first=True):
            threading.Thread(target=self._again, name="db-start", daemon=True).start()

    def _try(self, first: bool = False) -> bool:
        try:
            running = start(self.home, self.stopping)
        except Exception as exc:  # noqa: BLE001 - whatever it is, the log goes on
            why = f"{type(exc).__name__}: {exc}"
            if first or why != self.last:
                self.said(f"the database service could not start ({why}): the log goes on without it, and it is "
                          f"tried again every {DB_RETRY:g} s")
            self.last = why
            return False
        with self.lock:
            if self.stopping.is_set():                  # (stopped meanwhile)
                running.stop()
                return True
            self.running = running
        if not first:
            self.said("the database service started")
        return True

    def _again(self) -> None:
        while not self.stopping.wait(DB_RETRY) and not self.log_stopping.is_set():
            if self._try():
                return

    def stop(self) -> None:
        with self.lock:
            self.stopping.set()
            running, self.running = self.running, None
        if running is not None:
            try:
                running.stop()
            except Exception as exc:  # noqa: BLE001 - the log's stop goes on
                self.said(f"the database service's stop: {type(exc).__name__}: {exc}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """The service on its own, for every database under a folder -- the test suite's (tests/_suite_home): its homes are
    throwaway folders of the temporary folder, with no log service of their own, so one service serves them all.
    A home's own service is its log service's process's (`start`).

        python -P -m galaxia.core.db.server --root FOLDER --socket PATH [--parent PID]

    It ends on SIGTERM or SIGINT, and once the process `--parent` names is no longer its parent."""
    import argparse
    import signal
    a = argparse.ArgumentParser(prog="galaxia.core.db.server")
    a.add_argument("--root", required=True, help="the folder whose databases it serves")
    a.add_argument("--socket", required=True, help="the socket it serves on")
    a.add_argument("--parent", type=int, default=0, help="end once this process is no longer its parent")
    args = a.parse_args(argv)
    stopping = threading.Event()

    def stop(_sig: int, _frame: Any) -> None:
        stopping.set()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop)
    root = os.path.realpath(args.root)
    running = _serve(Service(root, stopping), args.socket)
    say(f"serving {args.socket} for every database under {root} (db {interface().version})")
    while not stopping.wait(0.5):
        if args.parent and os.getppid() != args.parent:
            break
    running.stop()
    try:
        os.unlink(args.socket)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
