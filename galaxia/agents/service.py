"""`python -m galaxia.agents.service [--home H] [--no-live-updates] [--stop]`: the agent service, the agent layer in its
own process (DESIGN.md, "The daemon"; "Steps 16-21", 3.3), so that restarting the platform leaves its agents running --
and, under the supervisor, so that restarting it leaves them running too.

SUPERVISED (`galaxia start`: the supervisor started it, with "client": its GALAXIA_SUPERVISOR and token): its agents'
terminals and headless processes are the supervisor's (galaxia/agents/runtime/drivers/held.py), as are the context service
(galaxia/agents/context/service.py: ensured here, through the supervisor, unless it runs) and the hook servers its
launches start. On SIGTERM it lets go of its agents -- none ended, no end recorded -- and ends; the supervisor starts it
again, and it takes back what the supervisor held meanwhile (the registry's `reattach`: each terminal read from its
ring, drawn whole again before anything is typed into it). It ends too once the supervisor is gone (its lifeline,
galaxia/core/lifeline.py, or its connection), its agents gone with it. A home marked as a copy (galaxia/core/home.py's
COPY_MARK) has the stub stand in for every harness here, whatever the environment says.
ALONE (a test's, `python -m galaxia.agents.service` by hand, the platform starting one where it finds none): it holds
its agents itself, and its end ends them, as below.

It builds the agent side (`build`, below: the one place the agent layer's parts are made and wired) with the application's callbacks made over the socket
(Remote: each call made of the application connected, or as callbacks.py's rule says while none is), follows ag
(`start_watching`), and serves AgentAPI on `<home>/agent.sock` (mode 0600; `<home>` Galaxia's: ag's is <home>/ag) in the
socket's protocol (galaxia/agents/api/ wire.py) to the applications that connect -- the platform, through
galaxia/agents/api/client.py, which starts it, detached, when none runs. It holds the agents' processes and their
terminals.

    one per home      it holds `<home>/agent-daemon.lock` (flock) while it runs, and writes its pid in
                      `<home>/agent-daemon.pid`; a second one for the home exits at once, saying which runs
    its log           `<home>/logs/agent-daemon.log`: what it says, and its output and errors
    its end           SIGTERM (or SIGINT, SIGHUP), `--stop`, or its socket or its lock gone (its home removed -- the
                      socket of a home at a long path is in the temporary folder: wire.py's `paths` -- or replaced): its
                      connections closed, the agent side shut down -- every agent's process ended, as the platform's
                      end did before -- its socket and pid file removed. The platform's going does not end it.

THE WIRING: `build` makes the agent side's parts and hands them to one another -- the one place in the agent layer
where that is done (tests/test_layers.py) -- and `start_watching` and `shutdown` start and stop what follows ag, and
flip the process's switches (actions.py's `keep`, home_index.py's `keep`); the daemon runs them, and so does a platform
with the agent layer in its own process (api/local's `build`, `start_watching`, `shutdown`). No part finds another
through a module's global: each is given what it reads of the others (coordination its records of agents, the
runtime what a coordinator agent is told, each read of the home the state follower and the application's titles).

What it answers itself, of AgentAPI's: `start_watching` (it follows ag from its start: nothing more), `serve_at` (where
the newest application that said so serves: where agents' `galaxia actors` reach it) and `shutdown` (refused: it stops as
above). And, of its own service "daemon": `leave`, the connection asking no longer counted, how many others are
left answered (a platform that stops the daemon with it, as the tests' do, stops it only when none is); `version`,
how far its `rings` have gone (the tests' `testing.version`).
"""

import argparse
import fcntl
import functools
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import io
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple, cast

from galaxia.utils import processes

if TYPE_CHECKING:
    from galaxia.agents.api import wire
    from galaxia.agents.api.local import AgentParts, LocalAgentAPI
    from galaxia.agents.model.ports import Application, ContributionsProvider

LOCK_WAIT = 2.0             # how long a starting daemon tries for the home's lock (another may only be looking at it)
STOPS_WITH_PLATFORM = "GALAXIA_DAEMON_STOPS_WITH_PLATFORM"   # the tests': "1", stopped with its last platform
ALONE_GRACE = 5.0           # how long such a daemon waits for a platform to connect again before it stops
CALL_BACK_WAIT = 120.0      # how long a call back waits for the application's answer, before it is taken as away
SOCKET_CHECK = 2.0          # how often it looks that its socket is still its own
MISSING = object()


def say(text: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} agent daemon {os.getpid()}: {text}", flush=True)


class Connection:
    """One connection: its link, and what its application said of itself."""

    def __init__(self):
        self._link: Optional["wire.Link"] = None
        self.pid: Optional[int] = None
        self.services: Set[str] = set()            # the services it registered: an application, if any
        self.url: Optional[str] = None             # where it serves (`serve_at`)

    @property
    def link(self) -> "wire.Link":
        """Its link: set as it is made (`_greet`), before anything reads it."""
        if self._link is None:
            raise RuntimeError("a connection with no link yet")
        return self._link

    @link.setter
    def link(self, link: "wire.Link") -> None:
        self._link = link


class Remote:
    """A service the application registered (galaxia/agents/api/callbacks.py), as the agent layer calls it: each call
    made of the newest application connected; with none, as the call's rule says (the daemon's `call_back`)."""

    def __init__(self, daemon: "Daemon", service: str):
        self._daemon, self._service = daemon, service

    def __getattr__(self, call: str) -> Any:
        from galaxia.agents.api import callbacks
        if call.startswith("_") or call not in callbacks.calls(self._service):
            raise AttributeError(f"{self._service} has no call {call!r}")
        return functools.partial(self._daemon.call_back, self._service, call)


class RemoteContributions(Remote):
    """The application's contributions: `launch` a call back; `listed` answered here, from what the application told
    of its tool servers' listings (the event `listed`: each server by its url)."""

    def listed(self, session: Dict[str, Any], server: Any) -> Optional[float]:
        return self._daemon.listed.get(server.url)


class Daemon:
    def __init__(self, home: str, live_updates: bool = True):
        from galaxia.agents.api import wire
        self.home, self.live_updates = home, live_updates
        self.where = wire.paths(home)
        self.stopping = threading.Event()
        self.lock = threading.Lock()                # the connections, the queue, the last answers
        self.attaching = threading.Lock()           # one application told what was queued at a time
        self.connections: List[Connection] = []     # every one open, oldest first
        self.applications: List[Connection] = []    # those that registered services, told what was queued: newest last
        self.queued: List[Tuple[str, str, Dict[str, Any]]] = []   # call backs made while none was connected, in order
        self.last: Dict[Tuple[str, str, str], Any] = {}          # each read's last answer, by its arguments
        self.listed: Dict[str, float] = {}          # when each of the application's tool servers (by url) last listed
        self.local: Optional["LocalAgentAPI"] = None
        self.listener: Optional[socket.socket] = None
        self.inode: Optional[int] = None
        self.lock_inode: Optional[int] = None       # its lock's, in the home: gone with the home, wherever its socket is
        self.started = time.time()
        self.supervisor = None                      # the supervisor's client, where one started it (`_supervised`)
        self.own_log = None                         # the log service it started itself, running alone (`_log_service`)
        self.sources = None                         # the context sources' host (`_sources`), under a supervisor

    def _supervised(self) -> None:
        """Under the supervisor that started it (module doc): its client, used by every driver and launch of this
        process; the context service ensured through it (core/services); its lifeline watched; a copied home's stub."""
        from galaxia.core import home as homes, lifeline
        from galaxia.core.clients import supervisor as sv
        if homes.is_copy(self.home) and os.environ.get("GALAXIA_STUB_HARNESS", "").strip() in ("", "0"):
            os.environ["GALAXIA_STUB_HARNESS"] = "1"
            say("this home is a copy (copy.json): the stub stands in for every harness")
        given = sv.supervised()
        if given is None:
            return
        self.supervisor = sv.Client(given[0], given[1], on_lost=self._supervisor_lost)
        sv.use(self.supervisor)
        lifeline.watch()
        self._log_service()
        from galaxia.agents.context import service as context_service
        try:
            said = context_service.ensure(self.home, self.supervisor)
        except Exception as exc:  # noqa: BLE001 - never in the way of the agents: its clients answer {"error"}
            said = f"the context service was not started: {exc!r}"
        if said:
            say(said)
        say(f"supervised (supervisor pid {self.supervisor.hello.get('pid')}): its agents held there")

    def _log_service(self) -> None:
        """The home's log service (galaxia/core/log/service.py): through the supervisor, unless it runs (`galaxia start`
        starts it first); or, where this service runs alone, one of its own, ending with it -- unless one answers for the
        home already. Its socket then named in this process's environment, which its writes (galaxia/core/log/writer.py)
        and what it starts -- the context server, the hook servers, the harnesses and the context code's commands --
        go by (ag's store/log.py)."""
        from galaxia.core import home as homes
        from galaxia.core.clients import log as log_client
        from galaxia.core.log import service as log_service
        path = homes.log_socket(self.home)
        if self.supervisor is not None:
            from galaxia.core.clients import supervisor as sv
            said = log_service.ensure(self.supervisor, self.home, sv.without_own(dict(os.environ)), self.home)
        elif log_client.ping(path):
            said = f"the log service answers at {path} (another's)"
        else:
            spec = log_service.spec(self.home, dict(os.environ), self.home)
            os.makedirs(os.path.dirname(spec["log"]), exist_ok=True)
            with open(spec["log"], "ab") as out:
                self.own_log = subprocess.Popen(spec["argv"] + ["--parent", str(os.getpid())], env=spec["env"],
                                                cwd=spec["cwd"], stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                                start_new_session=True)
            said = (f"the log service answers at {path} (its own, pid {self.own_log.pid})"
                    if log_client.wait_for(path, log_service.START_WAIT) else
                    f"the log service it started (pid {self.own_log.pid}) did not answer at {path}; its log: "
                    f"{spec['log']}")
        os.environ[log_client.ENV] = path
        if said:
            say(said)

    def _sources(self) -> None:
        """The context sources (galaxia/agents/context/sources/hosting.py): under the supervisor, each started through it
        unless it runs, and hosted here -- what they ask answered, their watches handed to them (the view's feed)."""
        if self.supervisor is None:
            return
        from galaxia.agents.context.sources.hosting import Hosting
        from galaxia.agents.view.watched import Feed
        from galaxia.core.clients import supervisor as sv
        try:
            self.sources = Hosting(self.home, Feed(self.home), say=say, env=lambda: sv.without_own(dict(os.environ)))
            self.sources.start()
        except Exception as exc:  # noqa: BLE001 - never in the way of the agents
            say(f"context sources not hosted: {exc!r}")

    def _supervisor_lost(self, why: str) -> None:
        if not self.stopping.is_set():
            say(f"the supervisor's connection ended ({why}): its agents are gone with it; stopping")
            self.stopping.set()

    # -- its life

    def run(self) -> None:
        self._listen()                              # bound first, while nothing else runs (its umask); accepted later
        self._supervised()                          # its agents the supervisor's, where one started it
        if self.supervisor is None:
            self._log_service()                     # (under one: as it took its client)
        self.local = build(self.live_updates,      # (the application's services, called back: proxies of their Protocols)
                           contributions=cast("ContributionsProvider", RemoteContributions(self, "contributions")),
                           application=cast("Application", Remote(self, "application")))
        if self.supervisor is not None:
            taken = self.local.parts.sessions.reattach()
            if taken:
                say(f"took back {len(taken)} agent(s) the supervisor held: {', '.join(t[:8] for t in taken)}")
        self.local.start_watching()
        self._sources()
        say(f"serving {self.where['socket']} for {self.home} (live updates: {self.live_updates}; ag followed by "
            f"{self.local.listening()})")
        threading.Thread(target=self._accept, name="agent-daemon-accept", daemon=True).start()
        threading.Thread(target=self._watch_socket, name="agent-daemon-socket", daemon=True).start()
        try:
            while not self.stopping.wait(1.0):
                pass
        finally:
            self._stop()

    def _listen(self) -> None:
        path = self.where["socket"]
        try:
            os.unlink(path)                         # a daemon's before, ended: this one holds the lock
        except FileNotFoundError:
            pass
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        before = os.umask(0o177)
        try:
            listener.bind(path)
        finally:
            os.umask(before)
        os.chmod(path, 0o600)
        listener.listen(64)
        self.listener, self.inode = listener, os.stat(path).st_ino
        try:
            self.lock_inode = os.stat(self.where["lock"]).st_ino
        except OSError:
            self.lock_inode = None                  # (none taken: a daemon made by a test)

    def _watch_socket(self) -> None:
        while not self.stopping.wait(SOCKET_CHECK):
            try:
                ours = os.stat(self.where["socket"]).st_ino == self.inode
                if ours and self.lock_inode is not None:
                    ours = os.stat(self.where["lock"]).st_ino == self.lock_inode
            except OSError:
                ours = False
            if not ours:
                say("its socket or its lock is gone (its home removed, or another took its place): stopping")
                self.stopping.set()

    def _stop(self) -> None:
        if self.supervisor is not None and self.local is not None:
            say("stopping: its connections closed, its agents left to the supervisor")
            self.local.parts.sessions.detach()      # none ended, no end recorded: the next one takes them back
        else:
            say("stopping: its connections closed, its agents ended")
        if self.listener is not None:
            self.listener.close()
        try:
            if os.stat(self.where["socket"]).st_ino == self.inode:
                os.unlink(self.where["socket"])
        except OSError:
            pass
        with self.lock:
            connections = list(self.connections)
        for connection in connections:
            connection.link.close("the agent layer's daemon stopped")
        if self.sources is not None:                # (their processes the supervisor's: left running)
            self.sources.close()
        if self.local is not None:
            self.local.shutdown()
        if self.supervisor is not None:
            self.supervisor.on_lost = None
            self.supervisor.close()                 # its readers let go (held.py's Detached)
        if self.own_log is not None:                # its own log service: what it has committed, then ended
            self.own_log.terminate()
            try:
                self.own_log.wait(15)
            except subprocess.TimeoutExpired:
                self.own_log.kill()
        say("stopped")

    # -- the connections

    def _accept(self) -> None:
        listener = self.listener
        if listener is None:
            return
        while not self.stopping.is_set():
            try:
                sock, _ = listener.accept()
            except OSError:
                if self.stopping.is_set():
                    return
                time.sleep(0.1)
                continue
            threading.Thread(target=self._greet, args=(sock,), name="agent-daemon-hello", daemon=True).start()

    def _greet(self, sock: socket.socket) -> None:
        from galaxia.agents.api import callbacks, wire
        connection = Connection()
        link = wire.Link(sock, serve=functools.partial(self._serve, connection),
                         tell=functools.partial(self._told, connection),
                         closed_then=functools.partial(self._gone, connection), name="agent-daemon")
        connection.link = link
        try:
            theirs = link.greeted()
        except wire.Lost as exc:
            say(f"a connection said no hello: {exc}")
            return
        connection.pid = theirs.get("pid")
        mine = wire.hello(side="agent layer", home=self.home, version=self._api()._version(),  # pyright: ignore[reportPrivateUsage] started=self.started,
                          supervised=self.supervisor is not None)
        why = wire.refusal(mine, theirs)
        if why:
            say(f"refused: {why}")
            try:
                link.send({"hello": {**mine, "refused": why}})
            except wire.Lost:
                pass
            link.close(why)
            return
        link.hello = theirs
        connection.services = {str(s) for s in theirs.get("services") or ()} & set(callbacks.SERVICES)
        with self.lock:
            self.connections.append(connection)
        try:
            link.send({"hello": mine})
        except wire.Lost:
            self._gone(connection, link)
            return
        link.start()
        say(f"{'an application' if connection.services else 'a client'} connected (pid {connection.pid}; its services: "
            f"{', '.join(sorted(connection.services)) or 'none'})")
        if connection.services and not self._attach(connection):
            return
        try:
            link.send({"ready": True})
        except wire.Lost:
            pass

    def _attach(self, connection: Connection) -> bool:
        """The application told, in order, what was called back while none was connected; then the one called back
        from now on. False: it went away meanwhile (what it was not told stays queued)."""
        from galaxia.agents.api import AgentAPIError, wire
        with self.attaching:
            told = 0
            while True:
                with self.lock:
                    if not self.queued:
                        if connection.link.closed.is_set():
                            return False
                        self.applications.append(connection)
                        break
                    service, call, arguments = self.queued.pop(0)
                try:
                    connection.link.call(service, call, arguments, wait=CALL_BACK_WAIT)
                    told += 1
                except wire.Lost:
                    with self.lock:
                        self.queued.insert(0, (service, call, arguments))
                    return False
                except AgentAPIError as exc:
                    say(f"{service}.{call}, told as the application connected, was refused: {exc}")
            if told:
                say(f"told the application the {told} call(s) back made while none was connected")
                self._api().parts.hub.ring(None, what="list")       # its pages read their home again
        self._platform_url()
        return True

    def _gone(self, connection: Connection, link: "wire.Link", why: Optional[str] = None) -> None:
        """A connection ended, or said it leaves (`leave`): no longer counted, nor called back."""
        with self.lock:
            if connection not in self.connections:
                return
            self.connections.remove(connection)
            was_application = connection in self.applications
            if was_application:
                self.applications.remove(connection)
        say(f"{'an application' if was_application else 'a client'} left (pid {connection.pid}: {why or link.why})")
        self._platform_url()
        if os.environ.get(STOPS_WITH_PLATFORM, "") not in ("", "0") and self.supervisor is None:
            # tests' daemons: stopped with their last platform, even one killed without leaving (under the
            # supervisor, the supervisor ends everything with the platform: `ends_all`)
            threading.Timer(ALONE_GRACE, self._stop_if_alone).start()

    def _stop_if_alone(self) -> None:
        """Stopped where no connection came back within ALONE_GRACE (STOPS_WITH_PLATFORM's daemons only)."""
        with self.lock:
            alone = not self.connections
        if alone and not self.stopping.is_set():
            say(f"no platform connected for {ALONE_GRACE:g}s ({STOPS_WITH_PLATFORM}): stopping")
            self.stopping.set()

    def _api(self) -> "LocalAgentAPI":
        """The agent layer it serves (made as it starts, before it listens)."""
        if self.local is None:
            raise RuntimeError("the agent layer is not made yet")
        return self.local

    def _application(self) -> Optional[Connection]:
        """The newest application connected, its connection not ended."""
        with self.lock:
            return next((c for c in reversed(self.applications) if not c.link.closed.is_set()), None)

    def _platform_url(self) -> None:
        """Where agents' `galaxia actors` reach the platform: the newest application's that said where it serves (none
        left: the last one's, where a platform started again would serve)."""
        with self.lock:
            urls = [c.url for c in self.applications if c.url]
        if urls and self.local is not None:
            self.local.serve_at(urls[-1])

    # -- what an application asks

    def _serve(self, connection: Connection, service: str, call: str, args: Dict[str, Any]) -> Any:
        from galaxia.agents.api import AgentAPIError, Refused, loopback
        if service == "daemon":
            if call == "leave":                     # this connection gone from here on: how many others are left
                self._gone(connection, connection.link, why="it left")
                with self.lock:
                    return len(self.connections)
            if call == "version":                   # the agent side's count of changes: how far its `rings` have gone
                return self._api()._version()  # pyright: ignore[reportPrivateUsage] - the agent side's own count
            raise AgentAPIError(f"the daemon has no call {call!r}")
        if service != "agents":
            raise AgentAPIError(f"the daemon serves no service {service!r}")
        if call not in loopback.CALLS:
            raise AgentAPIError(f"no call {call!r}")
        arguments = loopback.arguments(call, args)
        if call == "start_watching":
            return None                             # ag followed since the daemon started
        if call == "shutdown":
            raise Refused("the agent layer's daemon stops with SIGTERM, or python -m galaxia.agents.service --stop")
        if call == "serve_at":
            connection.url = arguments.get("url")
            self._platform_url()
            return None
        return getattr(self.local, call)(**arguments)

    def _told(self, connection: Connection, service: str, call: str, args: Dict[str, Any]) -> None:
        from galaxia.agents.api import callbacks
        known = callbacks.SERVICES.get(service)
        if known is None or call not in known.told:
            say(f"an event no one takes: {service}.{call}")
            return
        arguments = callbacks.arguments(known.told[call].kinds(), args)
        if (service, call) == ("contributions", "listed"):
            self.listed[arguments["url"]] = float(arguments["at"])

    # -- calling the application back

    def call_back(self, service: str, call: str, *args: Any, **kwargs: Any) -> Any:
        """`call` of the application's `service` (callbacks.py), made of the newest application connected; with none,
        or should it go away before it answers, as the call's rule says."""
        from galaxia.agents.api import Refused, callbacks, wire
        from galaxia.agents.model.plain import typed
        known = callbacks.SERVICES[service]
        declared = callbacks.declared(service, call)
        arguments = declared.bind(args, kwargs)
        rule = known.away.get(call, callbacks.NOTHING)
        kind = declared.returns
        while True:
            connection = self._application()
            if connection is None:
                break
            try:
                got = connection.link.call(service, call, arguments, wait=CALL_BACK_WAIT)
            except wire.Lost as exc:
                if connection.link.closed.is_set():
                    say(f"{service}.{call}: the application went away before it answered ({exc})")
                    continue                        # another may be connected still
                say(f"{service}.{call}: the application did not answer ({exc})")
                if rule != callbacks.LAST:          # connected, but not answering: not to be queued for it
                    raise Refused(f"the application did not answer {service}.{call} in {CALL_BACK_WAIT:g}s") from None
                break
            if rule == callbacks.LAST:
                with self.lock:
                    self.last[self._key(service, call, arguments)] = got
            return typed(kind, got)
        return self._away(service, call, arguments, rule, kind)

    def _away(self, service: str, call: str, arguments: Dict[str, Any], rule: str, kind: Any) -> Any:
        from galaxia.agents.api import Refused, callbacks
        from galaxia.agents.model.plain import plain, typed
        known = callbacks.SERVICES[service]
        if rule == callbacks.QUEUE:
            with self.lock:
                if not any(not c.link.closed.is_set() for c in self.applications):
                    self.queued.append((service, call, arguments))
                    return None
            return self.call_back(service, call, **arguments)     # one connected meanwhile: told now
        if rule == callbacks.LAST:
            with self.lock:
                got = self.last.get(self._key(service, call, arguments), MISSING)
            if got is not MISSING:
                return typed(kind, got)
            return typed(kind, plain(getattr(known.absent, call)(**arguments)))   # (the wire's, as an application's)
        if rule == callbacks.REFUSE:
            raise Refused(f"no application is connected to the agent layer's daemon to {call.replace('_', ' ')}")
        say(f"{service}.{call}: no application connected: as with none")
        return typed(kind, plain(getattr(known.absent, call)(**arguments)))

    @staticmethod
    def _key(service: str, call: str, arguments: Dict[str, Any]) -> Tuple[str, str, str]:
        from galaxia.agents.api import wire
        return service, call, json.dumps(wire.made_plain(arguments, f"{service}.{call}"), sort_keys=True)


# -------------------------------------------------------------------------------------------- the process



# ---------------------------------------------------------------- the agent side: its parts made and wired

def build(live_updates: bool, contributions: Optional["ContributionsProvider"] = None,
          application: Optional["Application"] = None) -> "LocalAgentAPI":
    """The agent side, made and wired (DESIGN.md, "Step 19b": service.py builds the parts and wires them), a LocalAgentAPI
    over it -- here, the one place a part is handed another: the hub every change is rung on (api/local/rings.py), the
    Gatherer's call log read at most every so often (the view's reads.py CallLog), the home's agents kept between
    reads (the view's home.py Kept: told what changes in place, when live), the agents started from the platform (the
    runtime's registry: each given at launch what the application contributes -- `contributions`,
    galaxia/agents/model/ports.py; None, nothing -- and a coordinator agent what its role tells it,
    coordination's scopes.py `instructions`), and coordination, which reads the application's records and tells it of
    changes of groups through `application`, its side (galaxia/agents/model/ports.py; None: the agent layer
    alone), and reads agents from the view (its Records: the home's records, each read given the state follower once
    it runs and the application's titles of groups). Nothing is started that follows ag: `start_watching` does. The
    daemon builds one (Daemon's `run`); a platform with the agent layer in its own process does (api/client.py's
    in-process mode, through api/local's `build`). What the application gives and takes is AgentAPI's wire types,
    the parts the domain's: each mapped as it crosses (api/local/ports.py)."""
    from galaxia.agents.api.local import AgentParts, LocalAgentAPI
    from galaxia.agents.api.local.ports import ApplicationPort, ContributionsPort
    from galaxia.agents.api.local.rings import RingsHub
    from galaxia.agents.coordination import actors as coordination, scopes
    from galaxia.agents.model.ports import NoApplication
    from galaxia.agents.runtime import sessions
    from galaxia.agents.view import actors as view_actors, home as view_home, reads as view_reads
    calls, hub = view_reads.CallLog(), RingsHub()       # each change rung kept for the application's hub (`rings`)
    hub.on_llm = calls.changed
    known = view_home.Kept() if live_updates else None                # told what changes in place
    hub.on_change = known.changed if known else None                  # by ag's notifications
    application = ApplicationPort(application) if application is not None else NoApplication()
    contributions = ContributionsPort(contributions) if contributions is not None else None   # (ports.py: the domain's)
    started = sessions.Sessions(on_change=hub.ring,                   # a session's state: its group's streams
                                contributions=contributions,
                                on_discarded=application.agent_discarded,   # the application's own rows of it
                                instructions=scopes.instructions)            # what a coordinator agent is told
    parts = AgentParts(sessions=started, hub=hub, known=known, calls=calls, live_updates=live_updates,
                       application=application)
    records = view_actors.Records(lambda: view_home.Given(follower=parts.follower, titles=application.group_titles))
    parts.coordination = coordination.Coordination(started, hub.ring, watch=live_updates, application=application,
                                           records=records)
    return LocalAgentAPI(parts)


def start_watching(parts: "AgentParts") -> None:
    """The agent side `parts` (api/local/parts.py's AgentParts, `build`'s) following ag, where it is live: the
    reader's actions and the runtime's facts kept in the gatherers (actions.py's `keep`), the home's index kept in
    agent.db (home_index.py's `keep`), the runtime's facts of its start and of every session from before facts were
    kept, the log service's feed of events (feed.py's
    LogFollower), the context side's feed for what is not the events' (ContextFollower), the fallback check (Fallback), the state
    follower each read of the home takes its agents' states from (state/follow.py's Follower: should it not start,
    each read works them out itself) -- and the home's agents read once, now, so a page's first read waits less."""
    from galaxia.agents.runtime import actions
    from galaxia.agents.harnesses import registry
    from galaxia.agents.state.follow import Follower
    from galaxia.agents.view import feed
    from galaxia.agents.view import home as view_home, home_index
    if not parts.live_updates:
        return
    parts.keeps_actions = not actions.keep(True)                     # (as it was before: put back at `shutdown`)
    parts.keeps_index = not home_index.keep(True)
    if parts.sessions is not None:                  # the runtime's facts: those of its start first, and every
        parts.sessions.record_stopped_at_start()    # session's from before facts were kept, once
        parts.sessions.keep_facts_of_all_once()
    parts.log_follower = feed.LogFollower(parts.hub)
    parts.listener = feed.ContextFollower(parts.hub)
    parts.fallback = feed.Fallback(parts.hub)
    try:
        parts.follower = Follower(keep=True, version=lambda: parts.hub.version,   # (the reducer handed each
                                  info=registry.info).start(parts.hub)            # harness's info: DESIGN.md, 20c)
    except Exception as exc:  # noqa: BLE001 - never in the platform's way
        parts.follower = None
        print(f"platform: state not followed: {exc!r}", file=sys.stderr, flush=True)
    if parts.known is not None:
        given = view_home.Given(follower=parts.follower, titles=parts.application.group_titles)
        threading.Thread(target=lambda: view_home.home([], parts.known, (), given), name="ag-home-first",
                         daemon=True).start()


def shutdown(parts: "AgentParts") -> None:
    """Everything `start_watching` started stopped, the switches it turned put back, the registry closed."""
    from galaxia.agents.runtime import actions
    from galaxia.agents.view import home_index
    for part in (parts.log_follower, parts.listener, parts.fallback, parts.coordination, parts.follower):
        if part is not None:
            part.close()
    parts.follower = None
    if hasattr(parts.hub, "rings"):                 # its feeds ended (rings.py)
        parts.hub.close()
    if parts.keeps_actions:
        actions.keep(False)
    if parts.keeps_index:
        home_index.save_all()
        home_index.keep(False)
    if parts.sessions is not None:
        parts.sessions.close()


def _locked(path: str, pid_path: str) -> Optional[int]:
    """The home's lock taken (its fd, held while the daemon runs), or None: another daemon holds it -- at once where
    its pid file names a process that runs (`pid_path`); held otherwise, it is tried again for LOCK_WAIT (one only
    looking at it, or a daemon that has not written its pid yet). Not waited for while another daemon runs: one
    started beside it would take the lock once that one stopped, and run on after a `--stop`."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    end = time.time() + LOCK_WAIT
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except BlockingIOError:
            if time.time() > end or _another_runs(pid_path):
                os.close(fd)
                return None
            time.sleep(0.05)


def _another_runs(pid_path: str) -> bool:
    """Whether the pid file `pid_path` names a process that runs, not this one."""
    try:
        with open(pid_path, encoding="utf-8") as fh:
            pid = int(json.load(fh)["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return pid != os.getpid() and cast(Any, processes).running(pid)   # (the supervisor's library: untyped there)


def _log_to(path: str) -> None:
    """Its output and errors, and every process it starts that does not say otherwise, into its log."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    sys.stdout.flush()
    sys.stderr.flush()
    os.dup2(fd, 1)
    os.dup2(fd, 2)
    os.close(fd)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(line_buffering=True)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m galaxia.agents.service",
                                 description="The agent layer in its own process: it runs the agents, and serves "
                                             "AgentAPI to the platform on <home>/agent.sock.")
    ap.add_argument("--home", help="Galaxia's home (default: GALAXIA_HOME, or ~/.galaxia); ag's is its ag/")
    ap.add_argument("--live-updates", action=argparse.BooleanOptionalAction, default=True,
                    help="follow ag's notifications (--no-live-updates: not, as a platform served without them)")
    ap.add_argument("--stop", action="store_true", help="stop the home's daemon (its agents end), and wait for it")
    ap.add_argument("--clock-behind", type=float, default=0.0, metavar="SECONDS",
                    help="its clock held this many seconds behind the machine's: a test home's, served at the time "
                         "its sessions say (application_layer/testing/serve.py)")
    args = ap.parse_args(argv)
    if args.clock_behind:
        real = time.time
        time.time = lambda: real() - args.clock_behind
    home = os.path.abspath(os.path.expanduser(args.home or os.environ.get("GALAXIA_HOME") or "~/.galaxia"))
    os.environ["GALAXIA_HOME"] = home               # before the agent layer's and ag's modules read them, and in all
    os.environ["GALAXIA_HOME"] = home    # it starts: ag's home is Galaxia's (the store's home.py)
    from galaxia.agents.api import wire
    if args.stop:
        pid = wire.stop(home)
        print(f"agent daemon: {'stopped the one of ' + home + f' (pid {pid})' if pid else 'none runs for ' + home}",
              file=sys.stderr)
        return 0
    where = wire.paths(home)
    os.makedirs(home, exist_ok=True)
    lock = _locked(where["lock"], where["pid"])
    if lock is None:
        print(f"agent daemon: one runs already for {home} (pid {wire.running(home)})", file=sys.stderr)
        return wire.ALREADY_RUNS
    try:
        with open(where["pid"], "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "started": time.time(), "protocol": wire.hello()["protocol"],
                       "socket": where["socket"], "home": home}, fh)
        _log_to(where["log"])
        from galaxia.agents.api.where import point_at
        point_at(home)
        daemon = Daemon(home, args.live_updates)
        for name in ("SIGTERM", "SIGINT", "SIGHUP"):
            signal.signal(getattr(signal, name), lambda signum, frame: daemon.stopping.set())
        say(f"started on {home} (protocol {wire.hello()['protocol']})")
        from galaxia.agents.harnesses import launching
        for problem in launching.config_problems(home):   # no agent of it starts until it is fixed
            say(f"no agent of this harness can start: {problem}")
        daemon.run()
        return 0
    finally:
        try:
            with open(where["pid"], encoding="utf-8") as fh:
                ours = json.load(fh).get("pid") == os.getpid()
            if ours:
                os.unlink(where["pid"])
        except (OSError, ValueError):
            pass
        fcntl.flock(lock, fcntl.LOCK_UN)
        os.close(lock)


if __name__ == "__main__":
    sys.exit(main())
