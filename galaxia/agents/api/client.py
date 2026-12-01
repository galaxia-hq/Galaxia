"""AgentAPI over the agent layer's socket (DESIGN.md, "The socket"): the application as a client of the home's agent
daemon (galaxia/agents/service.py), which runs the agents and outlives the platform.

    mode(default)       how the platform reaches its agents: GALAXIA_AGENT_API if set -- "socket", "in-process"
                        or "loopback" -- else `default` (the platform's own process passes "socket": __main__.py;
                        a Server made otherwise, as the tests make them, "in-process"; the supervisor's web server,
                        "supervised": over the socket, its agent service the supervisor's -- waited for, never
                        started here)
    chosen(home, live_updates, contributions, application, default)
                        the AgentAPI of that mode: over the home's daemon's socket ("socket"), in this process
                        ("in-process"), or in it through JSON ("loopback")
    SocketAgentAPI(home, services, live_updates)
                        AgentAPI over `<home>/agent.sock`: connected at once -- the daemon started, detached, if none
                        runs -- and again whenever the connection ends while it is open (the daemon restarted), its
                        services registered each time. Its `rings` go on across connections: one change of everything
                        first on each (the daemon may be another), then the daemon's. `shutdown()` ends its connection
                        and feeds, not the daemon -- unless STOPS_WITH_PLATFORM is set and no other connection is left
                        to it.
    start_daemon(home, live_updates)
                        `python -P -m galaxia.agents.service --home H`, detached: in a session of its own, its output in
                        its log, so it outlives the process that started it

The services are the application's (callbacks.py): {"contributions": its ContributionsProvider, "application": its
Application}, each answered here as the daemon calls it. An implementation with a `tell_through(tell)` is handed
`tell(call, **args)`, which sends the daemon that event of its service while connected (the contributions' `listed`).
"""

import atexit
import functools
import os
import socket
import subprocess
import sys
import threading
import time
import weakref
from typing import Any, Dict, Iterator, Optional

from . import callbacks, loopback, wire
from .calls import Calls
from galaxia.agents.model.errors import AgentAPIError, Gone, Refused
from galaxia.agents.model.plain import typed
from . import types as wire_types   # (Ring, named as a feed's item: by its module, so a process of an older tree that
#                                     loads this module at the update finds what it imports)

ENV = loopback.ENV                  # GALAXIA_AGENT_API: how the platform reaches its agents, over its default (`mode`)
SOCKET, IN_PROCESS, LOOPBACK, SUPERVISED = "socket", "in-process", loopback.LOOPBACK, "supervised"
MODES = (SOCKET, IN_PROCESS, LOOPBACK, SUPERVISED)
WAIT = "wait"               # SocketAgentAPI's `start`: none started here, one waited for (the supervisor starts it)
STOPS_WITH_PLATFORM = "GALAXIA_DAEMON_STOPS_WITH_PLATFORM"   # "1": the daemon stops when its last platform does
                                                               # (the tests' scratch homes)
START_WAIT = 60.0           # how long a daemon started here has to listen
CONNECT_WAIT = 30.0         # how long a call waits for the daemon to be connected again, before it is refused
READY_WAIT = 120.0          # how long the daemon may take to tell what it queued while no application was connected
RETRY = 0.2                 # between tries to connect
#: The calls that only read, asked again on the next connection when the one they were asked on ends before they are
#: answered -- the agent service restarted under them (its agents go on in the supervisor): a terminal's output, a
#: page of events, an agent's now, the home, what a stream reads as it goes on. (A call that changes something is not
#: asked twice: it may have been done.)
READS = frozenset({
    "agents", "state", "agent_now", "detail", "harnesses", "models", "output", "output_after", "events",
    "event_body", "event", "transcript", "read", "group_events", "tasks", "find", "picked_events", "image",
    "app_events", "config", "whoami", "home_records",
    "session", "sessions", "scopes", "covering", "merge_plan", "move_plan",
    "agent_history", "event_parts", "job", "read_by_kind", "stored_events", "group_names",
    "has_calls", "runs_under", "writers", "home_agents", "listening", "snapshot",
    "start_options"})
ASKED_AGAIN = 3             # how many times a read is asked again so


#: the clients not ended yet (`_OPEN`, below): ended as the process exits, where STOPS_WITH_PLATFORM has their
#: daemons stopped then


@atexit.register
def _end_all() -> None:
    if os.environ.get(STOPS_WITH_PLATFORM, "") not in ("", "0"):
        for api in list(_OPEN):
            api._end()


def mode(default: str = IN_PROCESS) -> str:
    """How the platform reaches its agents: GALAXIA_AGENT_API, if set, else `default` (module doc). ValueError for a
    value that is none of MODES."""
    said = os.environ.get(ENV, "").strip().lower()
    if said and said not in MODES:
        raise ValueError(f"{ENV}={said!r}: one of {', '.join(MODES)}")
    return said or default


def chosen(home: str, live_updates: bool, contributions=None, application=None, default: str = IN_PROCESS):
    """The AgentAPI the platform reaches its agents by (module doc): over the socket, the application's services
    registered with the daemon -- what it contributes at launch, and its side."""
    chose = mode(default)
    if chose in (SOCKET, SUPERVISED):
        return SocketAgentAPI(home, {"contributions": contributions, "application": application},
                              live_updates=live_updates, start=WAIT if chose == SUPERVISED else True)
    from . import local
    return loopback.chosen(local.build(live_updates, contributions, application))


def start_daemon(home: str, live_updates: bool = True) -> subprocess.Popen:
    """The home's daemon started, detached (module doc): from the code this process runs (the folder galaxia is in
    first on its PYTHONPATH), in this process's working directory and environment -- that directory not on its path
    (-P), which may hold another ag's packages (a `galaxia start` in a checkout of actor-group's)."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([root] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p])
    env["GALAXIA_HOME"] = home                        # as its --home: Galaxia's, ag's in it
    log = wire.paths(home)["log"]
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "ab") as out:
        started = subprocess.Popen(
            [sys.executable, "-P", "-m", "galaxia.agents.service", "--home", home]
            + ([] if live_updates else ["--no-live-updates"]),
            stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env, cwd=os.getcwd(),
            start_new_session=True, close_fds=True)
    threading.Thread(target=started.wait, name="agent-daemon-reaped", daemon=True).start()   # no zombie once it ends
    return started


def _log_tail(home: str, lines: int = 8) -> str:
    try:
        with open(wire.paths(home)["log"], encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-lines:]).strip()
    except OSError:
        return ""


_OPEN = weakref.WeakSet()


class SocketAgentAPI(Calls):
    """AgentAPI over the home's daemon's socket (module doc): the generated calls (calls.py's `Calls`), each answered by
    `_call`. Its own words are private: every public name is a call (loopback.CALLS), as through the loopback."""

    def __init__(self, home: str, services: Optional[Dict[str, Any]] = None, live_updates: bool = True,
                 start: bool = True):
        self._home = os.path.abspath(home)
        self._services = {name: made for name, made in (services or {}).items() if made is not None}
        unknown = sorted(set(self._services) - set(callbacks.SERVICES))
        if unknown:
            raise ValueError(f"no such service to register: {', '.join(unknown)}")
        self._live_updates, self._start = live_updates, start
        self._changed = threading.Condition()
        self._link: Optional[wire.Link] = None
        self._ended = self._reconnecting = False
        self._why = "not connected yet"
        self._served_at: Optional[str] = None
        for name, made in self._services.items():
            tell_through = getattr(made, "tell_through", None)
            if callable(tell_through):
                tell_through(functools.partial(self._tell, name))
        link = self._open()
        with self._changed:
            self._link = link
        _OPEN.add(self)

    # -- AgentAPI's calls

    def _call(self, name: str, arguments: Dict[str, Any]):
        if name == "shutdown":
            return self._end()
        if name == "rings":
            return self._rings(arguments.get("since"))
        if name == "serve_at":
            self._served_at = arguments.get("url")          # told again on each connection
        for again in range(ASKED_AGAIN, -1, -1):
            try:
                got = self._connected().call("agents", name, arguments)
                break
            except wire.Lost:
                if not again or name not in READS or self._ended:
                    raise
        kind = loopback.answer_type(name)
        if isinstance(got, wire.Feed):
            return self._items(got, kind)
        return typed(kind, got)

    @staticmethod
    def _items(feed: wire.Feed, kind: Any) -> Iterator[Any]:
        try:
            for item in feed:
                yield typed(kind, item)
        finally:
            feed.close()

    def _rings(self, since: Optional[int]) -> Iterator["wire_types.Ring"]:
        """The daemon's changes, across connections: each of its changes after the version it said it was at as it was
        connected -- after one change of everything at that version, on every connection but the first, where only
        when `since` is not that version (None: from now on, whatever it is)."""
        first = True
        while not self._ended:
            try:
                link = self._connected()
            except AgentAPIError:
                continue                                    # still away: wait again, unless ended
            at = int(link.hello.get("version") or 0)
            if not first or since not in (None, at):
                yield wire_types.Ring(v=at)
            first = False
            feed = None
            try:
                feed = link.call("agents", "rings", {"since": at})
                for item in feed:
                    yield typed(wire_types.Ring, item)
            except wire.Lost:
                pass
            finally:
                if isinstance(feed, wire.Feed):
                    feed.close()
            link.closed.wait()                              # its end: the daemon going, then connected again

    # -- the connection

    def _connected(self) -> wire.Link:
        """The connection now, waited for (CONNECT_WAIT) while it is being made again. Refused: none."""
        end = time.time() + CONNECT_WAIT
        with self._changed:
            while self._link is None or self._link.closed.is_set():
                if self._ended:
                    raise Refused("this platform's connection to the agent layer is closed")
                left = end - time.time()
                if left <= 0:
                    raise Refused(f"the agent layer's daemon for {self._home} is not reachable ({self._why}); its "
                                  f"log: {wire.paths(self._home)['log']}")
                self._changed.wait(min(left, 1.0))
            return self._link

    def _open(self) -> wire.Link:
        """A connection to the daemon, its hello exchanged, its services registered, and what it queued told: the
        daemon started if none runs (`start`). Mismatch: it speaks another protocol. Refused: it cannot be reached."""
        sock = self._reach()
        link = wire.Link(sock, serve=self._serve, tell=self._told, closed_then=self._lost, name="agent-client")
        mine = wire.hello(side="application", home=self._home, services=sorted(self._services))
        theirs = link.greet(mine)
        why = theirs.get("refused") or wire.refusal(theirs, mine)
        if why:
            link.close(why)
            raise wire.Mismatch(why)
        link.hello = theirs
        link.start()
        end = time.time() + READY_WAIT
        while not link.ready.wait(0.1):
            if link.closed.is_set() or time.time() > end:
                link.close("the daemon did not say it was ready")
                raise Refused(f"the agent layer's daemon for {self._home} did not say it was ready: {link.why}")
        if self._served_at:
            link.call("agents", "serve_at", {"url": self._served_at})
        return link

    def _reach(self) -> socket.socket:
        """The daemon's socket, connected: the daemon started (detached) where none runs, and waited for -- but not once
        this client has ended, nor, connecting again, for a home since removed."""
        path = wire.paths(self._home)["socket"]
        started, end = None, time.time() + START_WAIT
        while True:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                sock.connect(path)
                return sock
            except (FileNotFoundError, ConnectionRefusedError) as exc:
                sock.close()
                why = exc
            except OSError as exc:                          # the path too long for a socket, ...
                sock.close()
                raise Refused(f"can't reach the agent layer's daemon at {path}: {exc}") from None
            if not self._start or self._ended:
                raise Refused(f"no agent layer's daemon runs for {self._home} ({why})")
            if self._start == WAIT:                         # the supervisor's to start: waited for
                if time.time() > end:
                    raise Refused(f"the agent service for {self._home} did not listen in {START_WAIT:g}s; its log: "
                                  f"{wire.paths(self._home)['log']}")
                time.sleep(RETRY)
                continue
            if self._link is not None and not os.path.exists(wire.paths(self._home)["lock"]):
                raise Gone(f"the home {self._home} is gone (its daemon's lock with it): no daemon started for it")
            if wire.running(self._home) is None and (started is None or started.poll() is not None):
                if started is not None and started.returncode not in (0, wire.ALREADY_RUNS):
                    tail = _log_tail(self._home)
                    raise Refused(f"the agent layer's daemon for {self._home} did not start"
                                  + (f":\n{tail}" if tail else ""))
                started = start_daemon(self._home, self._live_updates)     # (again, where another ran as it started)
            if time.time() > end:
                raise Refused(f"the agent layer's daemon for {self._home} did not listen in {START_WAIT:g}s; its log: "
                              f"{wire.paths(self._home)['log']}")
            time.sleep(RETRY)

    def _lost(self, link: wire.Link) -> None:
        """A connection ended: made again, in a thread of its own, unless this one was ended."""
        with self._changed:
            if link is not self._link or self._ended:
                return
            self._why = link.why
            self._changed.notify_all()
            if self._reconnecting:
                return
            self._reconnecting = True
        print(f"platform: the agent layer's daemon went away ({link.why}): connecting again", file=sys.stderr,
              flush=True)
        threading.Thread(target=self._reconnect, name="agent-client-reconnect", daemon=True).start()

    def _reconnect(self) -> None:
        said = None
        while not self._ended:
            try:
                link = self._open()
            except (AgentAPIError, OSError) as exc:
                if str(exc) != said:
                    said = str(exc)
                    print(f"platform: not connected to the agent layer's daemon yet: {exc}", file=sys.stderr,
                          flush=True)
                with self._changed:
                    self._why = str(exc)
                time.sleep(2.0 if isinstance(exc, (wire.Mismatch, Gone)) else RETRY)
                continue
            with self._changed:
                ended = self._ended
                if not ended:
                    self._link, self._reconnecting = link, False
                    self._changed.notify_all()
            if ended:                                   # ended meanwhile: left as `_end` leaves it
                self._leave(link)
                return
            print(f"platform: connected to the agent layer's daemon again (pid {link.hello.get('pid')})",
                  file=sys.stderr, flush=True)
            return

    def _end(self) -> None:
        """This connection ended, and its feeds; the daemon goes on -- but for STOPS_WITH_PLATFORM, where it is stopped
        once no other connection is left to it."""
        with self._changed:
            if self._ended:
                return
            self._ended = True
            link = self._link
            self._changed.notify_all()
        if link is not None:
            self._leave(link)

    def _leave(self, link: wire.Link) -> None:
        """The connection `link` closed, as the client ends: the daemon stopped with it (STOPS_WITH_PLATFORM) if it
        leaves no other connection to it."""
        alone = False
        if not link.closed.is_set() and os.environ.get(STOPS_WITH_PLATFORM, "") not in ("", "0") \
                and not link.hello.get("supervised"):        # (the supervisor's: it ends with the platform there)
            try:
                alone = link.call("daemon", "leave", {}, wait=10.0) == 0      # no other connection left
            except AgentAPIError:
                alone = False
        link.close("the platform closed its connection")
        if alone:
            wire.stop(self._home)

    def _daemon(self, call: str) -> Any:
        """One of the daemon's own calls (galaxia/agents/service.py's service "daemon"), not AgentAPI's."""
        return self._connected().call("daemon", call, {})

    # -- what the daemon calls of the application

    def _serve(self, service: str, call: str, args: Dict[str, Any]) -> Any:
        made = self._services.get(service)
        if made is None:
            raise AgentAPIError(f"the application registered no service {service!r}")
        return callbacks.serve(service, made, call, args)

    def _told(self, service: str, call: str, args: Dict[str, Any]) -> None:
        self._serve(service, call, args)

    def _tell(self, service: str, call: str, **args) -> None:
        """An event of the service's sent the daemon (`tell_through`), while connected: dropped while not."""
        link = self._link
        if link is None or link.closed.is_set() or self._ended:
            return
        try:
            link.event(service, call, args)
        except AgentAPIError:
            pass
