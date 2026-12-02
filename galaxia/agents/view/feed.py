"""Knowing when the home changed, the moment it does: what `/api/stream` waits on.

    Hub        the open streams, each watching a group's channel (and the home); `ring` marks
               the ones a change concerns and wakes them, counts it (`version`: the home one read
               serves every stream until the next), and tells what changed (`on_change`: the
               actors kept between reads of the home, home.py's `Kept`)
    LogFollower  the log service's `follow` (galaxia/core/log/service.py), where the home runs one: each
               commit's new events, revived, withdrawn and counted rung on the hub as "events" and "counts" of
               the group their writer named, as the doorbell rang them before
    ContextFollower  the context side's feed (galaxia/agents/context/feed.py), followed on the home's context server:
               what is written of the context side's database -- a read logged ("read"), its counts, a session
               claimed ("open"), the policy's builds, tasks and boundary checks -- and the context model's calls ("llm")
    Fallback   every FALLBACK_SECONDS, the time of the call log's folder: rung on a change;
               and every RECORD_SECONDS, each actor whose failed call would count as given up by now, with
               no word of it (`wake_at`), rung once then; and every PROCESS_SECONDS, each actor whose process the
               home last saw running (`watch_processes`), rung once it has ended -- an end nothing writes of

A message only says that something changed; the stream reads what from the database. So a
lost message delays an update and never makes one wrong. Standard library and galaxia.core only."""

import json
import os
import socket
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple, cast

from galaxia.agents.model.plain import is_object
from galaxia.agents.model.agent import GroupId

from galaxia.core import home
from galaxia.utils.processes import recorded

FALLBACK_SECONDS = 5.0
RECORD_SECONDS = 1.0
PROCESS_SECONDS = 2.0
HEARD_SECONDS = 2 * FALLBACK_SECONDS   # a group ag told of a change this lately: its files' change was told of
_WAKES: Dict[Tuple[str, str], float] = {}           # (group, channel) -> when to ring it
_RUNNING: Dict[Tuple[str, str], Tuple[Any, ...]] = {}         # (group, channel) -> its process seen running: (pid, started)
_RECORDS_LOCK = threading.Lock()


def group_key(group: Optional[GroupId]) -> str:
    """The gatherer's directory name, as ag names it (a message names the gatherer as ag was given it)."""
    return os.path.basename(home.group_dir(group or ""))


class Watch:
    """One open stream: what it shows -- the home, the actor picked (`gatherer`, `channel`), and the page's
    other actors (`also`: [(group, channel)], its other panes) -- and what has changed since it last looked."""

    def __init__(self, group: Optional[GroupId], channel: Optional[str], also: Iterable[Tuple[str, str]] = ()):
        self.group = group_key(group) if group else None
        self.channel = channel
        self.also = [(group_key(g), c) for g, c in also]
        self.wake = threading.Event()
        self.home = self.agent = True               # a new stream sends them all at once
        self.others: Set[int] = set(range(len(self.also)))
        self.wake.set()

    def take(self) -> Tuple[bool, bool, Set[int]]:
        """(home changed, agent changed, which of `also` changed: their indexes) since the last take, cleared."""
        self.wake.clear()
        got = self.home, self.agent, self.others
        self.home, self.agent, self.others = False, False, set()
        return got


class Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.watches: Set[Watch] = set()
        self.on_llm: Optional[Callable[[], None]] = None     # the call log changed (the server's cache)
        self.on_change: Optional[Callable[..., None]] = None   # an actor's data: (group, channel, what, row)
        self.version = 0                                     # the home's changes rung: one more each
        self.heard: Dict[str, float] = {}                    # group -> when ag last told of a change of it
        self.listeners: List[Any] = []                            # each told the group of every change (`listen`)

    def listen(self, fn: Callable[[Optional[str]], None]) -> None:
        """`fn(gatherer)` on every change rung (None: any gatherer): the apps' host follows its instances' events so."""
        self.listeners.append(fn)

    def watch(self, group: Optional[GroupId], channel: Optional[str], also: Iterable[Tuple[str, str]] = ()) -> Watch:
        w = Watch(group, channel, also)
        with self.lock:
            self.watches.add(w)
        return w

    def drop(self, w: Watch) -> None:
        with self.lock:
            self.watches.discard(w)

    def shown(self) -> Set[Any]:
        """The actors the open streams show: {(gatherer, channel)}, the gatherer as ag names its directory."""
        with self.lock:
            watches = list(self.watches)
        return {(w.group, w.channel) for w in watches if w.group and w.channel} | {a for w in watches for a in w.also}

    def ring(self, group: Optional[GroupId], channel: Optional[str] = None, what: str = "",
             row: Optional[int] = None) -> None:
        """Something of `gatherer` changed (None: unknown, every group), for `channel` (None:
        unknown, every channel): every stream's home, and the streams watching it. `what` "llm": the
        call log, which the home does not show; "list": a change no actor need be read again for -- what
        the home shows besides its actors' data (sessions started here, what the reader hid or saved);
        "file": the group's files changed (the Fallback's) -- told of already, if ag told of a change of
        it lately, with the channel; else what ag wrote (galaxia/agents/context/notify.py's, with its `row`), or "" (the
        platform's)."""
        if what == "llm" and self.on_llm:
            self.on_llm()
        g = group_key(group) if group else None
        concerns: Callable[[Optional[str], Optional[str]], bool] = \
            lambda wg, wc: (g is None or g == wg) and (channel is None or channel == wc)   # noqa: E731
        now = time.time()
        if g and what not in ("", "file", "llm", "list"):
            self.heard[g] = now
        told = what == "file" and g is not None and now - self.heard.get(g, 0.0) < HEARD_SECONDS
        if what not in ("llm", "list") and not told and self.on_change:
            self.on_change(g, channel, what, row)            # before the count: a stream that reads it, reads this
        if what not in ("llm", "list"):
            for fn in self.listeners:
                fn(g)
        with self.lock:
            watches = list(self.watches)
            if what != "llm":
                self.version += 1
        for w in watches:
            w.home = True
            if w.group is not None and concerns(w.group, w.channel):
                w.agent = True
            w.others.update(i for i, (wg, wc) in enumerate(w.also) if concerns(wg, wc))
            w.wake.set()


class LogFollower:
    """The log service's feed (module doc), rung on `hub` from a thread of its own until `close()`; each time it follows
    again (the service restarted), every group rung once: what was written meanwhile is read. `ok`: whether the
    home names a log service to follow (GALAXIA_LOG_SOCKET)."""

    def __init__(self, hub: Hub, path: Optional[str] = None):
        from galaxia.core.clients import log as log_client
        self.hub = hub
        self.path = path or log_client.socket_of()
        self.ok = bool(self.path)
        self.lost = False
        self.feed = log_client.follow(self.path, self._change, self._lost) if self.path else None

    def _change(self, c: Dict[str, Any]) -> None:
        if self.lost:
            self.lost = False
            self.hub.ring(None)                          # followed again: whatever was written meanwhile
        tag = _obj(c.get("tag"))
        group = tag.get("gatherer") if isinstance(tag.get("gatherer"), str) else None
        props = _obj(c.get("properties"))
        channel = props.get("channel") if isinstance(props.get("channel"), str) else None
        kind = c.get("kind")
        if kind in ("rows", "revived", "withdrawn"):
            self.hub.ring(group, channel, "events", c.get("row") if isinstance(c.get("row"), int) else None)
        elif kind == "counts":
            self.hub.ring(group, channel, "counts")

    def _lost(self, why: str) -> None:
        self.lost = True

    def close(self) -> None:
        if self.feed is not None:
            self.feed.close()


class ContextFollower:
    """The context side's feed (galaxia/agents/context/feed.py), followed on the home's context server: each change
    told rung on `hub`, from a thread of its own until `close()` -- {"group", "what", "properties": {"channel"},
    "row"}: a read logged, its counts, a session claimed ("open"), the policy's builds, tasks and boundary checks, a
    context source's events, the context model's calls ("llm"). While no context server answers (it restarts; none on a
    test's home) it tries again every RETRY seconds; what is written meanwhile is read at the next change, or the
    fallback's check."""

    RETRY = 1.0

    def __init__(self, hub: Hub):
        self.hub = hub
        self.closed = False
        self.sock: Optional[socket.socket] = None
        self.path = home.context_socket(home.galaxia())
        threading.Thread(target=self._run, name="context-follower", daemon=True).start()

    def _run(self) -> None:
        while not self.closed:
            try:
                self._follow()
            except OSError:
                pass
            if not self.closed:
                time.sleep(self.RETRY)

    def _follow(self) -> None:
        if not os.path.exists(self.path):
            return
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock = sock
        try:
            sock.settimeout(2.0)
            sock.connect(self.path)
            sock.sendall(json.dumps({"id": 1, "op": "follow"}).encode() + b"\n")
            sock.settimeout(None)
            reader = sock.makefile("rb")
            for raw in reader:
                if self.closed:
                    return
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                said = msg.get("changed") if is_object(msg) else None
                if not is_object(said):
                    continue
                props = _obj(said.get("properties"))
                self.hub.ring(said.get("group") if isinstance(said.get("group"), str) else None,
                              props.get("channel") if isinstance(props.get("channel"), str) else None,
                              str(said.get("what") or ""), said.get("row") if isinstance(said.get("row"), int) else None)
        finally:
            self.sock = None
            try:
                sock.close()
            except OSError:
                pass

    def close(self) -> None:
        self.closed = True
        sock = self.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def _stat(path: str):
    try:
        s = os.stat(path)
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def wake_at(found: Dict[Tuple[str, str], float]) -> None:
    """The actors to ring at a time of their own, from now on in place of those before: {(group, channel): when}
    -- whose status changes then with nothing written (the reducer's `due`: a failed call given up, a turn gone
    stale)."""
    with _RECORDS_LOCK:
        _WAKES.clear()
        _WAKES.update(found)


def watch_processes(found: Dict[Tuple[str, str], Tuple[Any, ...]]) -> None:
    """The actors whose process the home saw running, from now on in place of those before: {(group, channel): (pid,
    started)} -- rung once it has ended (galaxia/utils/processes/recorded.py's `alive` False), which nothing writes of."""
    with _RECORDS_LOCK:
        _RUNNING.clear()
        _RUNNING.update(found)


def files() -> Dict[Optional[str], Any]:
    """What the fallback compares: the call log's folder (a new file changes its time), and the home's two databases,
    each with its -wal: the log (log.db) and the context side's (agents/context.db), every group's since step 21 --
    the log service's feed tells of every event, the context side's of every other write, and this finds what neither
    told (the context server restarting, or none running: a write the context side's feed could not tell), within
    FALLBACK_SECONDS. A change of a database rings every group (hub.ring's None)."""
    seen: Dict[Optional[str], Any] = {None: _stat(home.llm_log_dir())}
    for db in (home.home_db(), home.context_db(home.HOME)):
        seen[db] = (_stat(db), _stat(db + "-wal"))
    return seen


class Fallback:
    """Every `seconds`, `files()` compared with the last: each gatherer that changed rung on `hub`."""

    def __init__(self, hub: Hub, seconds: float = FALLBACK_SECONDS):
        self.hub, self.seconds = hub, seconds
        self.stop = threading.Event()
        self.last = files()
        threading.Thread(target=self._run, name="ag-fallback", daemon=True).start()
        threading.Thread(target=self._records, name="ag-records", daemon=True).start()

    def check(self) -> None:
        now = files()
        for name in set(now) | set(self.last):
            if now.get(name) != self.last.get(name):
                if name is None:
                    self.hub.ring(None, None, "llm")
                else:
                    self.hub.ring(None, what="file")          # (a database: which group's, it does not say)
        self.last = now

    def check_records(self) -> None:
        with _RECORDS_LOCK:
            due = [k for k, when in _WAKES.items() if when <= time.time()]
            for k in due:
                del _WAKES[k]
        for group, channel in due:
            self.hub.ring(group, channel)

    def check_processes(self) -> None:
        with _RECORDS_LOCK:
            running = list(_RUNNING.items())
        ended = [k for k, (pid, started) in running if cast(Any, recorded).alive(pid, started) is False]   # (untyped there)
        with _RECORDS_LOCK:
            for k in ended:
                _RUNNING.pop(k, None)
        for group, channel in ended:
            self.hub.ring(group, channel)

    def _records(self) -> None:
        asked = 0.0
        while not self.stop.wait(RECORD_SECONDS):
            try:
                self.check_records()
                if time.time() - asked >= PROCESS_SECONDS:
                    asked = time.time()
                    self.check_processes()
            except Exception:  # noqa: BLE001 - never stop watching
                pass

    def _run(self) -> None:
        while not self.stop.wait(self.seconds):
            try:
                self.check()
            except Exception:  # noqa: BLE001 - never stop watching
                pass

    def close(self) -> None:
        self.stop.set()


def _obj(value: Any) -> Dict[str, Any]:
    """`value` where it is a JSON object, else {} (store/log.py's `obj`: this module imports none of the store)."""
    return value if is_object(value) else {}
