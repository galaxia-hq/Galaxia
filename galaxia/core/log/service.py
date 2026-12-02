"""The log service (DESIGN.md, "Steps 16-21", 3.2 and 3.3): the only writer of events, one per home, on a Unix socket,
`run/log.sock` (galaxia/core/home.py's `log_socket`). On the existing database files until step 21 makes them one
log.db: the home's one (ag/context.db), or a group's own where the home has none yet (core's home.py `log_db`). Every
event write of the home's processes comes here -- the context server's (each model call's new messages, in one
request), the agent service's (the runtime's facts), the platform's (apps' events, after its capability check) -- and
`follow` tells who follows what was written: the agent service's state, the platform's apps. Standard library and
galaxia.core alone.

    python -P -m galaxia.core.log.service --home <Galaxia's home> [--parent PID]

Started by `galaxia start` (and `galaxia restart`, and the agent service where none runs) through the supervisor
(`ensure`), which starts it again if it dies; an agent service that runs alone starts one of its own, ending with it
(--parent). While it is down, a writer's call fails at once (the clients' LogDown): the context server answers
{"error"} and builds nothing, the harness's own messages going through, logged; the agent service's writes retry.

WRITES, AND THE GROUP COMMIT. Each database has one connection and one thread that writes it. A write is queued there
and answered once committed -- so a writer reads its own writes the moment it is answered. The thread commits at once
when it is idle; otherwise, once a commit is done, it takes whatever queued meanwhile into the next, each request in a
savepoint of its own (one that fails is undone alone, and answered its error). A commit takes at most MAX_REQUESTS
requests, MAX_EVENTS events, and BOUND seconds of work: what is left waits for the next, so the write lock is never
held long -- the context server writes its own tables in the same file until step 21, and its reads' logging must
not wait behind a long commit. No request waits for others to come: a batch adds no delay of its own.

THE PROTOCOL (version PROTOCOL): JSON lines, each request {"id", "op", ...} answered {"id", ...} or {"id", "error"},
in the order they are ready, requests side by side. `db` is the database file, under the home.

    ping {}                          -> {pong, pid, protocol, schema}
    open {db, create?}               -> {created}       the file's events side made or upgraded; with `create`, the
                                                        file made where there is none, else "no database"
    declare {db, types, add?, also?, tag?} -> {types: {name: id}, new: [property]}   types declared ({"name", "properties":
                                        [{"name", "required"?, "identifies"?}]}), each new property a column of events
                                        and of each table of `also` (the context side's that carry properties), in the
                                        same transaction; the identity's index made again. `add`: properties given a
                                        column of their own, whatever type declares them
    insert {db, events, tag?, add_types?, bulk?, create?}
                                     -> {rows: [row or null], kept: [row]}     events, each {"type_id" | "type",
                                        "id"?, "payload_json" | "payload", "text"?, "tokens"?, "properties"?, "at"?,
                                        "stored"?}: stored in order unless stored already (the identity rule) -- one
                                        withdrawn and sent again is revived, its rows in `kept`; `stored`: one its
                                        writer found stored (no payload sent: revived alone); `tokens` the writer's
                                        count (none: schema.RULES' rough one); `at` when it happened (now by default).
                                        `add_types`: a type not declared is, with the properties its events carry,
                                        and a property an event carries is declared on its type (all optional) but
                                        those of `given`, the request's own for all its events.
                                        `bulk`: a history loaded at once, nothing revived (duplicates skipped). All or
                                        nothing: one event refused, none is stored
    withdraw {db, rows, read_id?, properties?, tag?}  -> {withdrawn}
    counts {db, counts: {event_id: tokens}, properties?, tag?}   -> {events}   the provider's counts (counted = 1)
    body {db, row}                   -> {row, type, event_id, payload_json, text, tokens, inserted_at, properties}
    query {db, after?, types?, match?, limit?, withdrawn?}   -> {rows: [...]}   raw paging: the rows after `after`, of
                                        those types (names), with those property values, oldest first (as `body`
                                        less payload_json), the withdrawn left out (the kept rule) unless asked
    follow {}                        -> {following: true}, then {"id": the follow's, "change": {db, kind, ...}} after
                                        each commit: "rows" (row: the last, first, count, properties, tag), "revived"
                                        and "withdrawn" (rows, properties, tag), "counts" (events, properties, tag),
                                        "types" (types, new: the properties added)
    stats {}                         -> {commits, requests, events, batch_max, lock_wait_max, lock_waits_slow, ...}

`tag` is the writer's own ({"gatherer": ...}), told back in `follow` alone.
"""

import argparse
import collections
import fcntl
import json
import os
import signal
import socket
import sqlite3
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from galaxia.core import home as homes
from galaxia.core.log import schema, store

PROTOCOL = 1
NAME = "log"                        # its name in the supervisor
LOG = "log-service.log"             # in the home's logs/
ENV = "GALAXIA_LOG_SOCKET"          # where its clients find it (galaxia/core/clients/log.py)
MAX_REQUESTS = 256                  # the most requests one commit takes
MAX_EVENTS = 20000                  # ... and events
BOUND = 0.05                        # once a commit's work has run this long, what is left waits for the next (seconds)
BUSY_MS = 8000                      # how long a commit waits for the write lock another writer holds
SLOW = 0.5                          # a commit (or a wait for the lock) this long is said in the log
FOLLOW_QUEUE = 10000                # changes a follower may be behind by: then it is let go (it follows again)
START_WAIT = 3.0                    # how long `ensure` waits for one it started to answer
STOP_WAIT = 15.0                    # how long the supervisor gives it to commit what it has, at its stop
LIMIT = 1 << 30                     # the longest line


def say(text: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} log service {os.getpid()}: {text}", flush=True)


class Refused(Exception):
    """A request that is not one, or names what is not there: answered {"error"}."""


# -------------------------------------------------------------------------------------------- one database's writer


class Pending:
    __slots__ = ("op", "req", "reply", "size", "queued")

    def __init__(self, op: str, req: dict, reply: Callable[[dict], None]):
        self.op, self.req, self.reply = op, req, reply
        events = req.get("events")
        self.size = len(events) if isinstance(events, list) else 1
        self.queued = time.monotonic()


class Database:
    """One file the service writes: its connection, its thread, what is queued for it (module doc)."""

    def __init__(self, service: "Service", path: str):
        self.service, self.path = service, path
        self.queue: "collections.deque[Pending]" = collections.deque()
        self.cond = threading.Condition()
        self.conn: Optional[sqlite3.Connection] = None
        self.spec: Optional[store.Spec] = None
        self.version: Optional[int] = None             # PRAGMA schema_version the spec was read at
        self.stopping = False
        self.made = False                               # it made the file (`open` says so once)
        self.thread = threading.Thread(target=self._run, name=f"log-writer {os.path.basename(path)}", daemon=True)
        self.thread.start()

    def submit(self, pending: Pending) -> None:
        with self.cond:
            if self.stopping:
                pending.reply({"error": "the log service is stopping"})
                return
            self.queue.append(pending)
            self.cond.notify()

    def stop(self) -> None:
        with self.cond:
            self.stopping = True
            self.cond.notify()

    def _connect(self, create: bool) -> sqlite3.Connection:
        if self.conn is None:
            if not os.path.exists(self.path):
                if not create:
                    raise Refused(f"no database {self.path}")
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                self.made = True
            conn = sqlite3.connect(self.path, timeout=BUSY_MS / 1000, isolation_level=None, check_same_thread=False)
            conn.execute(f"PRAGMA busy_timeout={BUSY_MS}")
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self.conn = conn
        return self.conn

    def _run(self) -> None:
        while True:
            with self.cond:
                while not self.queue and not self.stopping:
                    self.cond.wait()
                if not self.queue:
                    break
                batch: List[Pending] = []
                events = 0
                while self.queue and len(batch) < MAX_REQUESTS and events < MAX_EVENTS:
                    batch.append(self.queue.popleft())
                    events += batch[-1].size
            try:
                left = self._commit(batch)
            except Exception as exc:  # noqa: BLE001 - the thread never ends while the service runs: each answered
                say(f"a commit of {len(batch)} request(s) to {self.path} failed: {exc!r}")
                self._abandon(batch, f"not committed: {type(exc).__name__}: {exc}")
                left = []
            if left:
                with self.cond:
                    self.queue.extendleft(reversed(left))
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _abandon(self, batch: List[Pending], why: str) -> None:
        self.spec = None
        try:
            if self.conn is not None and self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        for p in batch:
            try:
                p.reply({"error": why})
            except Exception:  # noqa: BLE001
                pass

    def _commit(self, batch: List[Pending]) -> List[Pending]:
        """One transaction of `batch`'s requests, each in a savepoint: answered once committed -> those it left for the
        next (BOUND)."""
        stats = self.service.stats
        try:
            conn = self._connect(any(p.req.get("create") for p in batch))
        except (Refused, sqlite3.Error, OSError) as exc:
            for p in batch:
                p.reply({"error": str(exc)})
            return []
        asked = time.monotonic()
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as exc:
            waited = time.monotonic() - asked
            say(f"no write lock on {self.path} in {waited:.2f} s: {exc}; {len(batch)} request(s) refused")
            stats["lock_failures"] += 1
            for p in batch:
                p.reply({"error": f"the log's write lock: {exc}"})
            return []
        begun = time.monotonic()
        waited = begun - asked
        stats["lock_wait_max"] = max(stats["lock_wait_max"], waited)
        stats["lock_wait_total"] += waited
        if waited >= 0.1:
            stats["lock_waits_slow"] += 1
        if waited >= SLOW:
            say(f"waited {waited:.2f} s for {self.path}'s write lock")
        done: List[tuple] = []
        changes: List[dict] = []
        left: List[Pending] = []
        try:
            version = conn.execute("PRAGMA schema_version").fetchone()[0]
            if self.spec is None or version != self.version:     # (first, or another writer declared since)
                schema.create(conn)
                self.spec, self.version = store.spec(conn), conn.execute("PRAGMA schema_version").fetchone()[0]
            for i, p in enumerate(batch):
                if i and time.monotonic() - begun > BOUND:
                    left = batch[i:]
                    break
                conn.execute("SAVEPOINT request")
                try:
                    result, more = self._apply(conn, p)
                except Exception as exc:  # noqa: BLE001 - this request's alone
                    conn.execute("ROLLBACK TO request")
                    conn.execute("RELEASE request")
                    self.spec = store.spec(conn)        # (a declare undone: read again)
                    done.append((p, {"error": f"{type(exc).__name__}: {exc}" if not isinstance(exc, Refused)
                                     else str(exc)}))
                    continue
                conn.execute("RELEASE request")
                done.append((p, result))
                changes += more
            conn.execute("COMMIT")
        except (sqlite3.Error, schema.OutdatedDatabase) as exc:
            say(f"a commit of {len(batch)} request(s) to {self.path} failed: {exc}")
            self._abandon(batch, f"{type(exc).__name__}: {exc}" if isinstance(exc, schema.OutdatedDatabase)
                          else f"not committed: {exc}")
            return []
        self.version = conn.execute("PRAGMA schema_version").fetchone()[0] if self.spec is not None else None
        ran = time.monotonic() - begun
        stats["commits"] += 1
        stats["requests"] += len(done)
        stats["events"] += sum(p.size for p, _ in done if p.op == "insert")
        stats["batch_max"] = max(stats["batch_max"], len(done))
        stats["commit_max"] = max(stats["commit_max"], ran)
        stats["commit_total"] += ran
        if ran >= SLOW:
            say(f"a commit of {len(done)} request(s) to {self.path} took {ran:.2f} s")
        for p, result in done:
            p.reply(result)
        for c in changes:
            c["db"] = self.path
        if changes:
            self.service.publish(changes)
        return left

    # ---- the requests

    def _apply(self, conn: sqlite3.Connection, p: Pending):
        req, op = p.req, p.op
        tag = req.get("tag") if isinstance(req.get("tag"), dict) else {}
        props = req.get("properties") if isinstance(req.get("properties"), dict) else {}
        if op == "open":
            schema.create(conn)
            self.spec = store.spec(conn)
            made, self.made = self.made, False
            return {"created": made}, []
        if op == "declare":
            types = req.get("types")
            if not isinstance(types, list):
                raise Refused("no types")
            also = [t for t in req.get("also") or () if isinstance(t, str)]
            before = set(self.spec.names) if self.spec else set()
            add = [n for n in req.get("add") or () if isinstance(n, str)]
            if add:                                     # properties of no type yet (a column for each)
                store.add_properties(conn, add, also)
            ids = store.declare(conn, types, also)
            self.spec = store.spec(conn)
            new = [n for n in self.spec.names if n not in before]
            return {"types": ids, "new": new}, [{"kind": "types", "types": ids, "new": new, "tag": tag}]
        if op == "insert":
            return self._insert(conn, req, tag)
        if op == "withdraw":
            rows = req.get("rows")
            if not isinstance(rows, list):
                raise Refused("no rows")
            read_id = req.get("read_id") if isinstance(req.get("read_id"), int) else None
            n = store.withdraw(conn, rows, read_id)
            return {"withdrawn": n}, ([{"kind": "withdrawn", "rows": rows, "properties": props, "tag": tag}] if n else [])
        if op == "counts":
            counts = req.get("counts")
            if not isinstance(counts, dict):
                raise Refused("no counts")
            counts = {k: v for k, v in counts.items() if isinstance(k, str) and isinstance(v, int)
                      and not isinstance(v, bool) and v >= 0}
            n = store.set_counts(conn, props, counts)
            return {"events": n}, ([{"kind": "counts", "events": n, "properties": props, "tag": tag}] if n else [])
        raise Refused(f"no op {op!r}")

    def _add_types(self, conn: sqlite3.Connection, events: list, given: Sequence[str] = ()) -> None:
        """`add_types`: each event's type declared where it is not, with the properties its events carry, and a property
        an event carries of its own declared on its type -- all optional; one the request gave all its events (`given`)
        is not declared on a type that has the event (ag's `events_of` rule: refused where it does not declare it)."""
        sp = self.spec
        wanted: Dict[str, Dict[str, None]] = {}
        for e in events:
            name = e.get("type") if isinstance(e, dict) else None
            if not isinstance(name, str) or not name:
                continue
            own = e.get("properties") if isinstance(e.get("properties"), dict) else {}
            have = sp.types.get(sp.by_name[name], ("", {}))[1] if name in sp.by_name else None
            missing = [k for k, v in own.items() if isinstance(k, str) and v is not None
                       and (have is None or (k not in have and k not in given))]
            if have is None or missing:
                wanted.setdefault(name, {}).update(dict.fromkeys(missing))
        if wanted:
            store.declare(conn, [{"name": n, "properties": [{"name": k} for k in ps]} for n, ps in wanted.items()])
            self.spec = store.spec(conn)

    def _insert(self, conn: sqlite3.Connection, req: dict, tag: dict):
        events = req.get("events")
        if not isinstance(events, list):
            raise Refused("no events")
        if req.get("add_types"):
            self._add_types(conn, events, [g for g in req.get("given") or () if isinstance(g, str)])
        sp, bulk = self.spec, bool(req.get("bulk"))
        rows: List[Optional[int]] = []
        kept: List[int] = []
        made: Dict[str, dict] = {}
        changes: List[dict] = []
        for e in events:
            if not isinstance(e, dict):
                raise Refused(f"not an event: {str(e)[:120]}")
            type_id = e.get("type_id")
            if type_id is None and isinstance(e.get("type"), str):
                type_id = sp.by_name.get(e["type"])
                if type_id is None:
                    raise LookupError(f"no event type {e['type']!r} in this gatherer")
            own = e.get("properties") if isinstance(e.get("properties"), dict) else {}
            values = store.values(sp, type_id, own)
            event_id = e.get("id") or None
            if event_id is not None and not isinstance(event_id, str):
                raise TypeError(f"an event's id must be a string, not {event_id!r}")
            if not bulk and event_id and (e.get("stored") or store.stored(conn, sp, values, event_id)):
                back = store.revive(conn, sp, values, event_id)
                kept += back
                rows.append(None)
                if back:
                    changes.append({"kind": "revived", "rows": back, "properties": _set(own), "tag": tag})
                continue
            if e.get("stored"):
                rows.append(None)                       # (said stored, and not: nothing to store it with)
                continue
            raw = e.get("payload_json")
            if not isinstance(raw, str):
                if "payload" not in e:
                    raise Refused(f"an event with no payload: {str(e)[:120]}")
                raw = json.dumps(e["payload"], sort_keys=True, ensure_ascii=False)
            text = e.get("text") if isinstance(e.get("text"), str) else None
            tokens = e.get("tokens")
            if not isinstance(tokens, int) or isinstance(tokens, bool):
                tokens = store.rough_tokens(raw if text is None else text)
            at = e.get("at") if isinstance(e.get("at"), str) else store.now()
            row = store.insert_row(conn, sp.names, (at, event_id, type_id, raw, tokens, text, *values))
            rows.append(row)
            if row is not None:
                key = json.dumps(_set(own), sort_keys=True, default=str)
                c = made.get(key)
                if c is None:
                    c = made[key] = {"kind": "rows", "first": row, "row": row, "count": 0, "properties": _set(own),
                                     "tag": tag}
                c["row"], c["count"] = row, c["count"] + 1
        return {"rows": rows, "kept": kept}, changes + list(made.values())


def _set(properties: dict) -> dict:
    return {k: v for k, v in properties.items() if v is not None}


# -------------------------------------------------------------------------------------------- reads


_LOCAL = threading.local()


def _reader(path: str) -> sqlite3.Connection:
    conns = getattr(_LOCAL, "conns", None)
    if conns is None:
        conns = _LOCAL.conns = {}
    conn = conns.get(path)
    if conn is None:
        if not os.path.exists(path):
            raise Refused(f"no database {path}")
        from galaxia.core.log import query
        conn = conns[path] = query.connect(path)
    return conn


def _body(path: str, req: dict) -> dict:
    row = req.get("row")
    if not isinstance(row, int):
        raise Refused("no row")
    conn = _reader(path)
    names = schema.property_names(conn)
    r = conn.execute("SELECT e.row_id, t.name, e.event_id, e.payload_json, e.text, e.tokens, e.inserted_at"
                     + "".join(f", e.{schema.column(n)}" for n in names)
                     + " FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id WHERE e.row_id = ?",
                     (row,)).fetchone()
    if r is None:
        raise Refused(f"no row {row}")
    return {"row": r[0], "type": r[1], "event_id": r[2], "payload_json": r[3], "text": r[4], "tokens": r[5],
            "inserted_at": r[6], "properties": {n: v for n, v in zip(names, r[7:]) if v is not None}}


def _query(path: str, req: dict) -> dict:
    from galaxia.core.log import query
    conn = _reader(path)
    after = req.get("after") if isinstance(req.get("after"), int) else 0
    limit = req.get("limit") if isinstance(req.get("limit"), int) and req["limit"] > 0 else 500
    types = req.get("types") if isinstance(req.get("types"), list) else None
    match = req.get("match") if isinstance(req.get("match"), dict) else None
    rows = query.rows(conn, after=after, types=types, match=match, limit=min(limit, 5000),
                      withdrawn=bool(req.get("withdrawn")))
    return {"rows": rows}


# -------------------------------------------------------------------------------------------- the service


class Follower:
    def __init__(self, send: Callable[[dict], bool], request_id):
        self.send, self.id = send, request_id
        self.queue: "collections.deque[dict]" = collections.deque()
        self.cond = threading.Condition()
        self.gone = False
        threading.Thread(target=self._run, name="log-follower", daemon=True).start()

    def tell(self, changes: List[dict]) -> None:
        with self.cond:
            if len(self.queue) + len(changes) > FOLLOW_QUEUE:
                self.gone = True                       # too far behind: let go of (it follows again, reading all)
            else:
                self.queue.extend(changes)
            self.cond.notify()

    def _run(self) -> None:
        while True:
            with self.cond:
                while not self.queue and not self.gone:
                    self.cond.wait()
                if self.gone:
                    break
                changes = list(self.queue)
                self.queue.clear()
            for c in changes:
                if not self.send({"id": self.id, "change": c}):
                    self.gone = True
                    break
            if self.gone:
                break
        self.send(None)                                 # (closes the connection: it follows again)


class Service:
    def __init__(self, home: str):
        self.home = home
        self.real = os.path.realpath(home)
        self.databases: Dict[str, Database] = {}
        self.lock = threading.Lock()
        self.followers: List[Follower] = []
        self.stopping = threading.Event()
        self.started = time.time()
        self.stats: Dict[str, Any] = collections.defaultdict(float)
        for k in ("commits", "requests", "events", "batch_max", "lock_waits_slow", "lock_failures", "follows"):
            self.stats[k] = 0

    def database(self, req: dict) -> Database:
        path = req.get("db")
        if not isinstance(path, str) or not path:
            raise Refused("no db")
        path = os.path.abspath(path)
        if not os.path.realpath(path).startswith(self.real + os.sep):
            raise Refused(f"not a database of this home: {path}")
        with self.lock:
            db = self.databases.get(path)
            if db is None:
                db = self.databases[path] = Database(self, path)
            return db

    def publish(self, changes: List[dict]) -> None:
        with self.lock:
            followers = [f for f in self.followers if not f.gone]
            self.followers = followers
        for f in followers:
            f.tell(changes)

    def handle(self, req: dict, reply: Callable[[dict], None], send: Callable[[Optional[dict]], bool]) -> None:
        op = req.get("op")
        if op == "ping":
            reply({"pong": True, "pid": os.getpid(), "protocol": PROTOCOL, "schema": schema.VERSION})
        elif op == "stats":
            reply({**self.stats, "databases": sorted(self.databases), "followers": len(self.followers),
                   "up": time.time() - self.started})
        elif op == "follow":
            f = Follower(send, req.get("id"))
            with self.lock:
                self.followers.append(f)
            self.stats["follows"] += 1
            reply({"following": True})
        elif op in ("open", "declare", "insert", "withdraw", "counts"):
            self.database(req).submit(Pending(op, req, reply))
        elif op == "body":
            reply(_body(self.database(req).path, req))
        elif op == "query":
            reply(_query(self.database(req).path, req))
        else:
            raise Refused(f"no op {op!r}")

    def connection(self, sock: socket.socket) -> None:
        sending = threading.Lock()
        closed = [False]

        def send(obj: Optional[dict]) -> bool:
            if obj is None:
                closed[0] = True
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                return False
            try:
                line = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8") + b"\n"
            except (TypeError, ValueError) as exc:
                line = json.dumps({"id": obj.get("id"), "error": f"the answer is not JSON: {exc}"}).encode() + b"\n"
            with sending:
                if closed[0]:
                    return False
                try:
                    sock.sendall(line)
                    return True
                except OSError:
                    closed[0] = True
                    return False

        reader = sock.makefile("rb")
        try:
            while True:
                try:
                    raw = reader.readline(LIMIT)
                except (OSError, ValueError):
                    break
                if not raw:
                    break
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    req = json.loads(raw)
                except ValueError as exc:
                    send({"id": None, "error": f"not JSON: {exc}"})
                    continue
                if not isinstance(req, dict):
                    send({"id": None, "error": "not an object"})
                    continue
                rid = req.get("id")

                def reply(result: dict, rid=rid) -> None:
                    send(dict(result, id=rid))
                try:
                    self.handle(req, reply, send)
                except Refused as exc:
                    reply({"error": str(exc)})
                except Exception as exc:  # noqa: BLE001 - this request's alone
                    reply({"error": f"{type(exc).__name__}: {exc}"})
        finally:
            closed[0] = True
            try:
                reader.close()
                sock.close()
            except OSError:
                pass

    def stop(self) -> None:
        with self.lock:
            dbs = list(self.databases.values())
        for db in dbs:
            db.stop()
        for db in dbs:
            db.thread.join(STOP_WAIT)


def serve(home: str, parent: Optional[int] = None) -> int:
    from galaxia.core import lifeline
    run = homes.run(home, make=True)
    lock = open(homes.log_lock(home), "a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        say(f"another log service runs for {home}: not started")
        time.sleep(2.0)
        return 3
    path = homes.log_socket(home)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    before = os.umask(0o177)
    try:
        listener.bind(path)
    finally:
        os.umask(before)
    os.chmod(path, 0o600)
    listener.listen(512)                            # (the system caps it: somaxconn)
    listener.settimeout(0.25)                       # (a stop is seen within it)
    inode = os.stat(path).st_ino
    service = Service(home)
    stop = service.stopping
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: stop.set())
    lifeline.watch()
    if parent:
        def parent_gone() -> None:
            while os.getppid() == parent and not stop.is_set():
                time.sleep(1.0)
            stop.set()
        threading.Thread(target=parent_gone, name="log-parent", daemon=True).start()
    say(f"serving {path} for {home} (protocol {PROTOCOL}, read schema {schema.VERSION}): the home's one writer of events")
    while not stop.is_set():
        try:
            sock, _ = listener.accept()
        except socket.timeout:
            try:
                if os.stat(path).st_ino != inode or not os.path.isdir(run):
                    break
            except OSError:
                break                                   # its socket gone (its home removed): it ends
            continue
        except OSError:
            if stop.is_set():
                break
            continue
        sock.settimeout(None)
        threading.Thread(target=service.connection, args=(sock,), name="log-connection", daemon=True).start()
    say("stopping: what is queued committed first")
    listener.close()
    try:
        if os.stat(path).st_ino == inode:
            os.unlink(path)
    except OSError:
        pass
    service.stop()
    say(f"stopped ({service.stats['commits']:.0f} commits, {service.stats['requests']:.0f} requests)")
    return 0


# -------------------------------------------------------------------------------------------- started by its owners


def spec(home: str, env: Dict[str, str], cwd: str) -> Dict[str, Any]:
    """The supervisor's spec of the home's log service: restarted if it dies, stopped after every writer (stop_order)."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    env = dict(env)
    env["PYTHONPATH"] = os.pathsep.join([root] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep)
                                                  if p and p != root])
    env.pop(ENV, None)
    return {"name": NAME, "argv": [sys.executable, "-P", "-m", "galaxia.core.log.service", "--home", home],
            "env": env, "cwd": cwd, "restart": "always", "stop_order": 1, "stop_wait": STOP_WAIT,
            "log": os.path.join(homes.logs(home), LOG), "labels": {"kind": "log_service"}}


def ensure(client: Any, home: str, env: Dict[str, str], cwd: str, wait: float = START_WAIT) -> Optional[str]:
    """The home's log service started through the supervisor `client` reaches, unless it runs, and waited for until it
    answers (`wait` at most) -> what to say of it, or None where it ran already and answers."""
    from galaxia.core.clients import log as log_client
    path = homes.log_socket(home)
    listed = next((p for p in client.list() if p["name"] == NAME), None)
    started = ""
    if listed is None or listed["state"] == "exited":
        if listed is not None:
            client.collect(NAME)
        try:
            got = client.start(spec(home, env, cwd))
            started = f" (started, pid {got['pid']})"
        except Exception as exc:  # noqa: BLE001 - another client's (the owner's, a client sees its own alone)
            if "runs already" not in str(exc):
                raise
            if log_client.ping(path):
                return None
    elif log_client.ping(path):
        return None
    end = time.time() + wait
    while time.time() < end:
        if log_client.ping(path):
            return f"the log service answers at {path}{started}"
        time.sleep(0.05)
    return f"the log service did not answer at {path} in {wait:g} s{started}; its log: " \
           f"{os.path.join(homes.logs(home), LOG)}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m galaxia.core.log.service")
    ap.add_argument("--home", required=True, help="Galaxia's home")
    ap.add_argument("--parent", type=int, default=0, help="end once this process is no longer its parent")
    a = ap.parse_args(argv)
    return serve(os.path.abspath(os.path.expanduser(a.home)), a.parent or None)


if __name__ == "__main__":
    sys.exit(main())
