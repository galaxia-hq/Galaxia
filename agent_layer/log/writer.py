"""Events put in a group's log with ag's own code, in this process (DESIGN.md, "The agent layer": `log`'s `insert`, the
one way anything writes to the log): what `ag home insert` does, without running ag as a command -- a quarter of a
second a batch before, most of it a Python starting, seconds on a busy machine. What the application gives the agent
layer to write (AgentAPI's `insert`) and what the agent layer writes of its own (an agent's name: naming.py; what the
platform did -- a message sent from Chat, an answer, keys typed: actions.py; the runtime's facts, its groups' and
folders' records) alike.

    insert(group, events, properties, types)   the events put in `group`'s log, each with `properties` and its own
                                               (an event's own `properties`, the call's winning), the `types` (each
                                               {name, properties: [{name, required, identifies}]}, as ag takes them)
                                               declared first -> each event's row (None: stored already). NoLog: the
                                               group has no log yet; NotWritten: ag refused, in its own words
    put(group, events, properties, types, then)   the same, not waited for: in its place in the order, `then(rows,
                                               error)` called once it is done (on the writing thread: what it does is
                                               short, and never waits on another insert); `group` may be a function
                                               that says it, asked on the writing thread (what it reads is not the
                                               caller's to wait for)
    NO_LOG                                     the words of NoLog, as `ag home insert` says them

As `ag home insert` does it (ag/ag_harness/home/__main__.py's `cmd_insert`), with ag's code at the home the agent layer
keeps to (agent_layer/api/where.py; ag's paths pointed at it meanwhile, as the command was run with AG_HOME): the
group's log there or NoLog (none is made: a name misspelled would make one), ag's manager of the group as its config
says, the types declared, the events made as ag's server makes an insert's (`Server.events_of`: a type the group does
not have added, the properties an event carries declared on its type), each stored in its own transaction and the
doorbell rung after it (ag's `notify`, which the agent layer's own listener hears as it heard the command's) -- or,
where the home runs a log service (GALAXIA_LOG_SOCKET: the agent service names it), each insert's events stored there
in one request, its `follow` telling of them (ag's store/log.py), tried again while it is down (`_write`, RETRY_FOR).
What JSON would not carry is refused (ValueError), as the command's arguments were JSON.

Every insert of the process is done on one thread (`_writing`), one at a time in the order asked, the caller waiting
for it (WAIT at most) -- or not, `put`'s: ag keeps a connection per thread, and that thread's are let go after each
insert, so nothing of ag's database is held open between them -- a migration, `ag home merge`, a test's home removed.
One asked on the writing thread itself (from a `then`) is done there and then.
"""

import json
import os
import queue
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from home_kit import home

NO_LOG = "no database for gatherer"     # what `ag home insert` said of a group with no log yet
WAIT = 120.0                            # how long a caller waits for its insert: then NotWritten, and one not begun yet
                                        # is not done
RETRY_FOR = 30.0                        # how long an insert is tried again while the log service is down (restarting)


class NoLog(LookupError):
    """The group has no log yet: its first agent's first event makes it."""


class NotWritten(Exception):
    """ag refused the insert (its words), or it could not be done."""


Then = Callable[[List[Optional[int]], Optional[BaseException]], None]


class _Insert:
    def __init__(self, root: str, group: str, events: list, properties: dict, types: list,
                 then: Optional[Then] = None):
        self.root, self.group, self.events, self.properties, self.types = root, group, events, properties, types
        self.then = then
        self.done = threading.Event()
        self.rows: List[Optional[int]] = []
        self.error: Optional[BaseException] = None
        self.dropped = False                # its caller stopped waiting before it began


_asked: "queue.Queue[_Insert]" = queue.Queue()
_thread: Optional[threading.Thread] = None
_starting = threading.Lock()


def _asking(group: str, events, properties, types, then: Optional[Then] = None) -> _Insert:
    try:                                    # as JSON carries them, as the command was given them
        given = json.loads(json.dumps([list(events), dict(properties or {}), list(types)]))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"not JSON: {exc}") from None
    return _Insert(home.HOME, group, *given, then=then)


def insert(group: str, events: Sequence[Dict[str, Any]], properties: Optional[Dict[str, Any]] = None,
           types: Sequence[Dict[str, Any]] = ()) -> List[Optional[int]]:
    """The events put in the group's log (module doc)."""
    asked = _asking(group, events, properties, types)
    if threading.current_thread() is _thread:     # asked from a `then`: here and now, not behind itself
        _run(asked)
    else:
        _start()
        _asked.put(asked)
    if not asked.done.wait(WAIT):
        asked.dropped = True
        raise NotWritten(f"{group}'s events not written in {WAIT:g} s")
    if asked.error is not None:
        raise asked.error
    return asked.rows


def put(group: Any, events: Sequence[Dict[str, Any]], properties: Optional[Dict[str, Any]] = None,
        types: Sequence[Dict[str, Any]] = (), then: Optional[Then] = None) -> None:
    """The events put in the group's log in their place in the order, not waited for: `then(rows, error)` once done
    (module doc). ValueError at once for what JSON would not carry."""
    asked = _asking(group, events, properties, types, then)
    _start()
    _asked.put(asked)


def _start() -> None:
    global _thread
    with _starting:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_writing, name="agent-log-writer", daemon=True)
            _thread.start()


def _writing() -> None:
    while True:
        asked = _asked.get()
        if asked.dropped:
            asked.done.set()
            continue
        _run(asked)


def _run(asked: _Insert) -> None:
    """One insert done, its waiter told, its `then` called."""
    try:
        if callable(asked.group):
            asked.group = asked.group()
        asked.rows = _write(asked)
    except NoLog as exc:
        asked.error = exc
    except Exception as exc:  # noqa: BLE001 - ag's refusal, or anything else of it: the caller's to hear
        asked.error = NotWritten(str(exc) or type(exc).__name__)
    finally:
        asked.done.set()
    if asked.then is not None:
        try:
            asked.then(asked.rows, asked.error)
        except Exception as exc:  # noqa: BLE001 - its own trouble, never the writer's
            print(f"agent layer: what came after an insert of {asked.group}'s failed: {exc!r}", file=sys.stderr,
                  flush=True)


def _write(asked: _Insert) -> List[Optional[int]]:
    """One insert, on the writing thread (`_write_once`), tried again while the home's log service is down -- being
    restarted -- for RETRY_FOR seconds at most: the runtime's facts wait for it, in their order, never lost to a
    restart of it."""
    from ag.ag_harness.store import log as events_log
    end, wait = time.monotonic() + RETRY_FOR, 0.05
    while True:
        try:
            return _write_once(asked)
        except events_log.LogDown:
            if time.monotonic() + wait > end:
                raise
            time.sleep(wait)
            wait = min(wait * 2, 1.0)


def _write_once(asked: _Insert) -> List[Optional[int]]:
    """One insert, on the writing thread, as `ag home insert` does it (module doc)."""
    from ag.ag_harness.home import home as ag_home
    from ag.ag_harness.server import Server
    from ag.ag_harness.store import paths, schema
    from ag.ag_interface import EventType, Property
    with _ag_at(asked.root):
        if not os.path.exists(paths.db_path(asked.group)):
            raise NoLog(f"{NO_LOG} {asked.group}")
        declared = [_event_type(t, EventType, Property) for t in asked.types]
        try:
            manager = ag_home(asked.root).manager(asked.group)
            manager.init(asked.group)
            for t in declared:
                manager.add_event_type(asked.group, t)
            return manager.insert_events(asked.group, Server.events_of(manager, asked.group, asked.events,
                                                                       asked.properties))[0]
        finally:
            schema.release()                # this thread's connections: none held between inserts


def _ag_at(root: str):
    """ag's paths at the home `root` while the insert is done (ag's store's `paths.at`): what it reads and writes, and
    the doorbell it rings, that home's -- as AG_HOME pointed the command at it; one thread's at a time, so the
    runtime's launches, which ask ag's code too, never find the writer's home moved under them."""
    from ag.ag_harness.store import paths
    return paths.at(root)


def _event_type(t: Any, event_type, prop):
    """ag's EventType of a type as `insert` is given it: {name, properties: [{name, required?, identifies?}]}."""
    if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not t["name"]:
        raise NotWritten(f"not an event type: {str(t)[:120]}")
    props = t.get("properties") or []
    if not isinstance(props, list) or not all(isinstance(p, dict) and isinstance(p.get("name"), str) for p in props):
        raise NotWritten(f"{t['name']}: properties are a list of {{name, required?, identifies?}}")
    return event_type(t["name"], tuple(prop(p["name"], required=bool(p.get("required")),
                                            identifies=bool(p.get("identifies"))) for p in props))
