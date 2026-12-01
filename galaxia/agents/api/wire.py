"""The agent layer's socket (DESIGN.md, "The socket"): JSON lines over a Unix socket, both ways on one connection. The
application calls AgentAPI of the agent layer's daemon (galaxia/agents/service.py) through it (client.py), and the daemon
calls back what the application registered (callbacks.py): its contributions and its side.

    Link(sock, serve, tell)     one connection, as either side holds it: its requests, their answers, feeds and events
    Feed                        a feed's items as they come, from the other side
    Lost                        the connection ended before an answer came (a Refused)
    Mismatch                    the two sides speak different protocols (PROTOCOL_VERSION): they refuse each other
                                (`refusal` says why, the same on both sides)
    paths(home)                 where a home's daemon is: its socket, lock, pid file and log (the socket of a home
                                whose path is too long for one in the temporary folder: SOCKET_MAX)
    running(home)               the pid of the home's daemon, if one runs (it holds the lock)
    stop(home)                  the home's daemon stopped (SIGTERM, then SIGKILL), waited for

Messages, a JSON object a line:

    {"hello": {"protocol": N, ...}}                     each side's first: the application's, then the daemon's,
                                                        with "refused" (why) if it refuses the application
    {"ready": true}                                     the daemon's, once it has told the application what it
                                                        queued while none was connected (callbacks.py)
    {"id": n, "service": s, "call": c, "args": {...}}   a request, answered by the replies of its id
    {"reply": n, "value": v}                            its answer
    {"reply": n, "error": kind, "message", "details"}   its error, errors.py's form; one the other side did not mean to
                                                        raise also says the type it "raised"
    {"reply": n, "feed": true}                          a feed (an answer that is an iterator): then
    {"reply": n, "item": v}                             each item as it comes, until
    {"reply": n, "end": true}                           its end, or an error as above
    {"cancel": n}                                       the feed of request n no longer wanted
    {"event": c, "service": s, "args": {...}}           a call that is answered by nothing

A request's id is the asker's own: each side numbers its requests, and "reply" names the asker's. Either side asks:
the application asks the service "agents" (AgentAPI), and the daemon the services the application registered. Each
value goes as model/plain.py's `plain` makes it -- dataclasses as objects (a Union's tagged), enums as their values, tuples as
lists, bytes as base64 text -- and the side that takes it makes it its declared type again (`typed`): the caller its
answer, the one called its arguments. A dict whose keys are not text is refused (TypeError), as through the loopback.

Each request is answered in a thread of its own, so that a call back made while a call waits -- the application asked
of its side while the daemon answers its call -- is answered meanwhile. Events are told in a thread of their own, in
the order they came. A feed served ends at its next item once cancelled (its iterator cannot be woken before).
Standard library only, but for AgentAPI's errors and types.
"""

import collections.abc
import fcntl
import hashlib
import itertools
import json
import os
import queue
import signal
import socket
import tempfile
import threading
import time
from typing import Any, Callable, Dict, Iterator, Optional

from galaxia.agents.model.errors import AgentAPIError, Refused
from .protocol import PROTOCOL_VERSION
from galaxia.agents.model.plain import PLAIN_TYPES, plain

SOCKET, LOCK, PID, LOG = "agent.sock", "agent-daemon.lock", "agent-daemon.pid", os.path.join("logs", "agent-daemon.log")
HELLO_WAIT = 30.0           # how long a side waits for the other's hello (the daemon accepts once built)
STOP_WAIT = 30.0            # how long `stop` gives the daemon to end its agents and itself, before SIGKILL
KILL_WAIT = 5.0
ALREADY_RUNS = 3            # a daemon's exit code when another holds its home's lock
SOCKET_MAX = 104            # sun_path's size on macOS (Linux: 108), its NUL among them: a path this long won't bind


class Lost(Refused):
    """The connection ended before the answer came: the daemon (or the application) went away."""


class Mismatch(Refused):
    """The application and the daemon speak different protocols (PROTOCOL_VERSION), and refuse each other."""


# -------------------------------------------------------------------------------------------- a home's daemon


def paths(home: str) -> Dict[str, str]:
    """Where a home's daemon is: {socket, lock, pid, log}, each a file in the home -- but the socket of a home whose
    real path is too long for one (SOCKET_MAX) in the system's temporary folder, named by a hash of that path, so the
    daemon and every application of the home find the same one, however each spells the home's path."""
    sock, real = os.path.join(home, SOCKET), os.path.realpath(home)
    if len(os.fsencode(os.path.join(real, SOCKET))) >= SOCKET_MAX:
        key = hashlib.sha256(os.fsencode(real)).hexdigest()[:16]
        sock = os.path.join(tempfile.gettempdir(), f"galaxia-{key}.sock")
    elif len(os.fsencode(sock)) >= SOCKET_MAX:     # a long spelling of a short path: the same file, by the short one
        sock = os.path.join(real, SOCKET)
    return {"socket": sock, "lock": os.path.join(home, LOCK), "pid": os.path.join(home, PID),
            "log": os.path.join(home, LOG)}


def running(home: str) -> Optional[int]:
    """The pid of the home's daemon, if one runs: one holds the home's lock (the pid file says which); else None."""
    where = paths(home)
    try:
        fd = os.open(where["lock"], os.O_RDONLY)
    except OSError:
        return None
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            pass                                           # held: a daemon runs
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)
            return None
    finally:
        os.close(fd)
    try:
        with open(where["pid"], encoding="utf-8") as fh:
            return int(json.load(fh)["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None                                        # held, the pid not written yet


def stop(home: str, wait: float = STOP_WAIT) -> Optional[int]:
    """The home's daemon stopped: told to (SIGTERM) -- it ends its agents and itself -- and killed if it is still there
    after `wait` seconds. -> its pid, or None: none ran."""
    pid = running(home)
    if pid is None:
        return None
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return pid
    end = time.time() + wait
    while time.time() < end and running(home) == pid:
        time.sleep(0.05)
    if running(home) == pid:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        end = time.time() + KILL_WAIT
        while time.time() < end and running(home) == pid:
            time.sleep(0.05)
    return pid


def refusal(daemon: dict, application: dict) -> Optional[str]:
    """Why the daemon and an application refuse each other, said the same by both, from their hellos; None: they
    speak the same protocol."""
    if daemon.get("protocol") == application.get("protocol"):
        return None
    home = daemon.get("home") or application.get("home") or "its home"
    return (f"the agent layer's daemon for {home} (pid {daemon.get('pid')}) speaks its protocol "
            f"{daemon.get('protocol')!r}, the platform (pid {application.get('pid')}) protocol "
            f"{application.get('protocol')!r}: they refuse each other. Start the agent service again on the same code "
            f"(galaxia restart --agents, under the supervisor: its agents go on; else python -m galaxia.agents.service "
            f"--home {home} --stop, which ends its agents, then start the platform again)")


def hello(**more) -> dict:
    """A side's hello: its protocol, and what else it says of itself."""
    return {"protocol": PROTOCOL_VERSION, "pid": os.getpid(), **more}


# -------------------------------------------------------------------------------------------- values


def _text_keys(value: Any, where: str) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{where}: a dict's key {key!r} is not text, as JSON's must be")
            if type(item) not in PLAIN_TYPES:              # (a value JSON holds as it is: nothing in it to look at)
                _text_keys(item, where)
    elif isinstance(value, list):
        for item in value:
            if type(item) not in PLAIN_TYPES:
                _text_keys(item, where)


def made_plain(value: Any, where: str) -> Any:
    """`value` as JSON takes it (model/plain.py's `plain`); TypeError for a dict keyed by what is not text."""
    made = plain(value)
    _text_keys(made, where)
    return made


def failure(exc: BaseException) -> Dict[str, Any]:
    """An error as it goes: errors.py's form, and the type of one the agent layer did not mean to raise."""
    if isinstance(exc, AgentAPIError) and not isinstance(exc, Lost):
        return exc.to_dict()
    return {"error": AgentAPIError.kind, "message": str(exc), "details": {}, "raised": type(exc).__name__}


# -------------------------------------------------------------------------------------------- one connection


class Feed:
    """A feed's items, raw (as JSON has them), as they come from the other side. `close()`: no longer wanted."""

    def __init__(self, link: "Link", number: int, replies: "queue.Queue"):
        self._link, self._number, self._replies = link, number, replies
        self.done = False

    def __iter__(self) -> "Feed":
        return self

    def __next__(self) -> Any:
        if self.done:
            raise StopIteration
        got = self._replies.get()
        if "item" in got:
            return got["item"]
        self._finish()
        if "lost" in got:
            raise Lost(got["lost"])
        if "error" in got:
            raise AgentAPIError.from_dict(got)
        raise StopIteration                                # its end

    def close(self) -> None:
        if not self.done:
            self._finish()
            try:
                self._link.send({"cancel": self._number})
            except Lost:
                pass

    def _finish(self) -> None:
        self.done = True
        self._link.forget(self._number)


class Link:
    """One connection (module doc). `serve(service, call, args)`: what the other side asks, answered (an iterator: a
    feed); `tell(service, call, args)`: an event it sends; `closed_then(link)`: told once it ends, either way. Its
    hello is exchanged first (`greet`, `greeted`), then `start()` reads the rest."""

    def __init__(self, sock: socket.socket, serve: Optional[Callable[[str, str, dict], Any]] = None,
                 tell: Optional[Callable[[str, str, dict], None]] = None,
                 closed_then: Optional[Callable[["Link"], None]] = None, name: str = "agent-link"):
        self._sock = sock
        self._lines = sock.makefile("rb")
        self._writing = threading.Lock()
        self._numbers = itertools.count(1)
        self._waiting: Dict[int, "queue.Queue"] = {}      # my requests not answered yet (a feed's, until its end)
        self._serving: Dict[int, threading.Event] = {}    # the other side's feeds I serve: set when cancelled
        self._state = threading.Lock()
        self._events: "queue.Queue" = queue.Queue()
        self.serve, self.tell, self.closed_then, self.name = serve, tell, closed_then, name
        self.closed = threading.Event()
        self.ready = threading.Event()                     # the daemon said {"ready": true}
        self.why = ""
        self.hello: Dict[str, Any] = {}                    # the other side's, once greeted
        self._reading = False                              # its reader started: it closes its lines as it ends

    # -- the hellos

    def greet(self, mine: dict, wait: float = HELLO_WAIT) -> dict:
        """The application's: its hello sent, the daemon's read -> it."""
        self.send({"hello": mine})
        return self.greeted(wait)

    def greeted(self, wait: float = HELLO_WAIT) -> dict:
        """The other side's hello, read (Lost: none came in `wait` seconds)."""
        self._sock.settimeout(wait)
        try:
            got = self._receive()
        except (OSError, ValueError) as exc:
            self.close(f"no hello: {exc}")
            raise Lost(f"no hello from the other side: {exc}") from None
        finally:
            if not self.closed.is_set():
                self._sock.settimeout(None)
        if not isinstance(got, dict) or not isinstance(got.get("hello"), dict):
            self.close("no hello")
            raise Lost("the other side said no hello: not the agent layer's socket")
        return got["hello"]

    def start(self) -> "Link":
        self._reading = True
        threading.Thread(target=self._read, name=f"{self.name}-read", daemon=True).start()
        threading.Thread(target=self._tell_events, name=f"{self.name}-events", daemon=True).start()
        return self

    # -- asking the other side

    def call(self, service: str, call: str, args: Dict[str, Any], wait: Optional[float] = None) -> Any:
        """`call` of the other side's `service`: its answer, raw (as JSON has it), or a Feed of its items. Raises its
        error (AgentAPIError), Lost if the connection ends first, or no answer came in `wait` seconds."""
        number, replies = self._ask()
        try:
            self.send({"id": number, "service": service, "call": call,
                       "args": made_plain(args, f"{service}.{call}'s arguments")})
            try:
                got = replies.get(timeout=wait)
            except queue.Empty:
                raise Lost(f"{service}.{call}: no answer in {wait:g}s") from None
        except BaseException:
            self.forget(number)
            raise
        if got.get("feed"):
            return Feed(self, number, replies)
        self.forget(number)
        if "lost" in got:
            raise Lost(got["lost"])
        if "error" in got:
            raise AgentAPIError.from_dict(got)
        return got.get("value")

    def event(self, service: str, call: str, args: Dict[str, Any]) -> None:
        """`call` of the other side's `service`, answered by nothing. Lost: the connection has ended."""
        self.send({"event": call, "service": service, "args": made_plain(args, f"{service}.{call}'s arguments")})

    def _ask(self):
        with self._state:
            if self.closed.is_set():
                raise Lost(self.why)
            number, replies = next(self._numbers), queue.Queue()
            self._waiting[number] = replies
        return number, replies

    def forget(self, number: int) -> None:
        with self._state:
            self._waiting.pop(number, None)

    # -- the connection

    def send(self, message: dict) -> None:
        line = (json.dumps(message, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
        with self._writing:
            if self.closed.is_set():
                raise Lost(self.why)
            try:
                self._sock.sendall(line)
            except OSError as exc:
                self.close(f"the connection broke: {exc}")
                raise Lost(self.why) from None

    def _receive(self) -> Optional[dict]:
        line = self._lines.readline()
        return json.loads(line) if line else None

    def _read(self) -> None:
        why = "the other side closed the connection"
        try:
            while True:
                message = self._receive()
                if message is None:
                    break
                self._take(message)
        except (OSError, ValueError) as exc:
            why = f"the connection broke: {exc}"
        finally:
            self.close(why)
            self._lines.close()

    def _take(self, message: dict) -> None:
        if "reply" in message:
            with self._state:
                replies = self._waiting.get(message["reply"])
            if replies is not None:
                replies.put(message)
        elif "id" in message:
            threading.Thread(target=self._answer, args=(message,), name=f"{self.name}-{message.get('call')}",
                             daemon=True).start()
        elif "cancel" in message:
            with self._state:
                cancelled = self._serving.get(message["cancel"])
            if cancelled is not None:
                cancelled.set()
        elif "event" in message:
            self._events.put(message)
        elif message.get("ready"):
            self.ready.set()

    def _tell_events(self) -> None:
        while True:
            message = self._events.get()
            if message is None:
                return
            if self.tell is None:
                continue
            try:
                self.tell(message.get("service"), message.get("event"), message.get("args") or {})
            except Exception as exc:  # noqa: BLE001 - an event has no one to answer: said, and the next told
                print(f"{self.name}: the event {message.get('service')}.{message.get('event')} failed: {exc!r}",
                      flush=True)

    def _answer(self, message: dict) -> None:
        number = message["id"]
        where = f"{message.get('service')}.{message.get('call')}"
        try:
            if self.serve is None:
                raise AgentAPIError("this side answers no calls")
            value = self.serve(message.get("service"), message.get("call"), message.get("args") or {})
            if not isinstance(value, collections.abc.Iterator):
                answer = {"reply": number, "value": made_plain(value, f"{where}'s answer")}
        except Exception as exc:  # noqa: BLE001 - every error goes back, as its JSON
            self._reply({"reply": number, **failure(exc)})
            return
        if isinstance(value, collections.abc.Iterator):
            self._feed(number, value, where)
        else:
            self._reply(answer)

    def _reply(self, message: dict) -> None:
        try:
            self.send(message)
        except Lost:
            pass
        except (TypeError, ValueError) as exc:             # not JSON (allow_nan): an error instead
            self._reply({"reply": message["reply"], **failure(exc)})

    def _feed(self, number: int, items: Iterator, where: str) -> None:
        cancelled = threading.Event()
        with self._state:
            self._serving[number] = cancelled
            if self.closed.is_set():
                cancelled.set()
        try:
            self.send({"reply": number, "feed": True})
            for item in items:
                if cancelled.is_set():
                    break
                self.send({"reply": number, "item": made_plain(item, f"{where}'s item")})
                if cancelled.is_set():
                    break
            else:
                self.send({"reply": number, "end": True})
        except Lost:
            pass
        except Exception as exc:  # noqa: BLE001
            self._reply({"reply": number, **failure(exc)})
        finally:
            with self._state:
                self._serving.pop(number, None)
            close = getattr(items, "close", None)
            if close is not None:
                close()

    def close(self, why: str = "closed") -> None:
        """The connection ended: every answer still awaited Lost, every feed served cancelled, the other side's
        events no longer told, and `closed_then` told."""
        with self._state:
            if self.closed.is_set():
                return
            self.closed.set()
            self.why = why
            waiting = list(self._waiting.values())
            serving = list(self._serving.values())
        for replies in waiting:
            replies.put({"lost": why})
        for cancelled in serving:
            cancelled.set()
        self._events.put(None)
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._sock.close()
        if not self._reading:
            self._lines.close()
        if self.closed_then is not None:
            self.closed_then(self)
