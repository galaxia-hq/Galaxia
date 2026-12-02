"""The supervisor's Python client (its protocol: galaxia/core/supervisor/supervisor.py's module doc), and how a home's
supervisor is found and started. Standard library only.

    running(home)              the pid of the home's supervisor, if one runs (it holds run/supervisor.lock)
    start(home, ...)           one started for the home, detached (a session of its own), its log in logs/; waited for
                               until it listens
    connect(home, token=None)  a Client of it: as the owner (its token file), or as the process this one is
                               (GALAXIA_SUPERVISOR_TOKEN, given to a process the supervisor started with "client": true)
    supervised()               the supervisor this process was started by, from its environment: (socket, token), or
                               None
    Client                     one connection, its requests answered side by side (a thread reads the answers); a
                               request refused raises Refused, the connection lost Gone
    use(client) / current()    the client this process holds its processes through (the agent service's), or None:
                               what starts an agent, a hook server or the context server asks it
    OWN                        the variables a supervised process is told its supervisor by: never passed on to what
                               it starts (an agent's harness, a hook server) -- the token is that process's own
"""

import fcntl
import itertools
import json
import os
import socket
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from galaxia.core import home as homes

SUPERVISOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),      # galaxia/core/
                          "supervisor", "supervisor.py")
START_WAIT = 20.0               # how long a supervisor started here has to listen
CALL_WAIT = 30.0                # how long a request waits for its answer (an `output` that waits: that, and this more)
LOG = "supervisor.log"          # in the home's logs/
OWN = ("GALAXIA_SUPERVISOR", "GALAXIA_SUPERVISOR_TOKEN", "GALAXIA_SUPERVISOR_PID")

_current: Optional["Client"] = None


def use(client: Optional["Client"]) -> None:
    global _current
    _current = client


def current() -> Optional["Client"]:
    client = _current
    return client if client is not None and client.lost is None else None


def without_own(env: Dict[str, str]) -> Dict[str, str]:
    """`env` less what tells a process its supervisor (OWN): what a supervised process passes on to what it starts."""
    return {k: v for k, v in env.items() if k not in OWN}


class Refused(Exception):
    """The supervisor refused a request: what it said."""


class Gone(Refused):
    """The connection to the supervisor ended (it ended, or was never there)."""


def running(home: str) -> Optional[int]:
    """The pid of the home's supervisor, if one runs: one holds its lock (its pid file says which); else None."""
    lock = os.path.join(homes.run(home), "supervisor.lock")
    try:
        fd = os.open(lock, os.O_RDONLY)
    except OSError:
        return None
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)
            return None
    finally:
        os.close(fd)
    try:
        with open(homes.supervisor_pid(home), encoding="utf-8") as fh:
            return int(json.load(fh)["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return -1                                    # held, its pid not written yet


def start(home: str, watch_stdin: bool = False, env: Optional[Dict[str, str]] = None,
          log: Optional[str] = None) -> subprocess.Popen:
    """The home's supervisor started, detached -- a session of its own, its output in `log` (<home>/logs/
    supervisor.log) -- and waited for until it listens. With `watch_stdin` its standard input is a pipe of the
    returned process's: it ends once that closes (the starter gone: a test's). RuntimeError where it does not start."""
    home = os.path.abspath(home)
    log = log or os.path.join(homes.logs(home), LOG)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    homes.run(home, make=True)
    with open(log, "ab") as out:
        proc = subprocess.Popen([sys.executable, "-I", "-S", SUPERVISOR, "--home", home]
                                + (["--watch-stdin"] if watch_stdin else []),
                                stdin=subprocess.PIPE if watch_stdin else subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, cwd=home, env=env if env is not None else dict(os.environ),
                                start_new_session=True, close_fds=True)
    end = time.time() + START_WAIT
    while time.time() < end:
        if proc.poll() is not None:
            if proc.returncode == 3 and running(home):
                return proc                          # another started meanwhile: that one serves
            raise RuntimeError(f"the supervisor ended ({proc.returncode}) before it listened; see {log}")
        if running(home) == proc.pid and os.path.exists(homes.supervisor_socket(home)):
            return proc
        time.sleep(0.02)
    raise RuntimeError(f"the supervisor did not listen in {START_WAIT:g} s; see {log}")


def supervised(env: Optional[Dict[str, str]] = None) -> Optional[Tuple[str, str]]:
    env = os.environ if env is None else env
    sock, token = env.get("GALAXIA_SUPERVISOR"), env.get("GALAXIA_SUPERVISOR_TOKEN")
    return (sock, token) if sock and token else None


def connect(home: str, token: Optional[str] = None) -> "Client":
    """A client of the home's supervisor, as the owner: `token`, else its token file's. Gone where none runs."""
    if token is None:
        try:
            with open(homes.supervisor_token(home), encoding="utf-8") as fh:
                token = fh.read().strip()
        except OSError as exc:
            raise Gone(f"no supervisor runs for {home} ({exc})") from None
    return Client(homes.supervisor_socket(home), token)


class Client:
    """One connection to a supervisor, said hello to. Thread-safe: each request waits for its own answer."""

    def __init__(self, path: str, token: str, on_lost: Optional[Callable[[str], None]] = None,
                 connect_wait: float = 2.0):
        self.path, self.on_lost = path, on_lost
        self._ids = itertools.count(1)
        self._lock = threading.Lock()                # what waits, and the socket's writes
        self._waiting: Dict[int, list] = {}          # id -> [event, answer, bytes]
        self._lost: Optional[str] = None
        end = time.time() + connect_wait
        while True:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                sock.connect(path)
                break
            except OSError as exc:
                sock.close()
                if time.time() >= end:
                    raise Gone(f"no supervisor at {path}: {exc}") from None
                time.sleep(0.05)
        self._sock = sock
        self._reader = threading.Thread(target=self._read, name="supervisor-client", daemon=True)
        self._reader.start()
        self.hello = self.call("hello", token=token)

    # -- requests

    def call(self, op: str, data: bytes = b"", fds: Sequence[int] = (), _wait: float = CALL_WAIT,
             **args: Any) -> Dict[str, Any]:
        """`op` with `args` (and `data`, its bytes; `fds`, descriptors sent with it) -> its answer, with "_bytes"
        where it brought some, waited for up to `_wait` s. Refused: what the supervisor said; Gone: the connection
        lost, or no answer in time."""
        rid = next(self._ids)
        message = dict(args, id=rid, op=op)
        if data:
            message["bytes"] = len(data)
        line = json.dumps(message, separators=(",", ":")).encode() + b"\n" + bytes(data)
        slot = [threading.Event(), None, b""]
        with self._lock:
            if self._lost is not None:
                raise Gone(self._lost)
            self._waiting[rid] = slot
            try:
                if fds:
                    sent = socket.send_fds(self._sock, [line], list(fds))
                    line = line[sent:]
                if line:
                    self._sock.sendall(line)
            except OSError as exc:
                self._waiting.pop(rid, None)
                raise Gone(f"the supervisor's connection: {exc}") from None
        if not slot[0].wait(_wait):
            with self._lock:
                self._waiting.pop(rid, None)
            raise Gone(f"no answer to {op} in {_wait:g} s")
        answer = slot[1]
        if answer is None:
            raise Gone(self._lost or "the connection ended")
        if "error" in answer:
            raise Refused(answer["error"])
        if slot[2]:
            answer["_bytes"] = slot[2]
        return answer

    def _read(self) -> None:
        buf = bytearray()
        why = "the supervisor closed the connection"
        try:
            while True:
                at = buf.find(b"\n")
                while at < 0:
                    chunk = self._sock.recv(65536)
                    if not chunk:
                        raise EOFError
                    buf += chunk
                    at = buf.find(b"\n")
                answer = json.loads(bytes(buf[:at]))
                del buf[:at + 1]
                n = int(answer.get("bytes") or 0)
                while len(buf) < n:
                    chunk = self._sock.recv(max(65536, n - len(buf)))
                    if not chunk:
                        raise EOFError
                    buf += chunk
                data = bytes(buf[:n])
                del buf[:n]
                with self._lock:
                    slot = self._waiting.pop(answer.get("id"), None)
                if slot is not None:
                    slot[1], slot[2] = answer, data
                    slot[0].set()
        except (EOFError, OSError, ValueError) as exc:
            if not isinstance(exc, EOFError):
                why = f"the supervisor's connection: {exc}"
        with self._lock:
            self._lost = self._lost or why
            waiting, self._waiting = self._waiting, {}
        for slot in waiting.values():
            slot[0].set()
        if self.on_lost is not None:
            try:
                self.on_lost(self._lost)
            except Exception:  # noqa: BLE001 - a callback's own trouble
                pass

    @property
    def lost(self) -> Optional[str]:
        return self._lost

    def close(self) -> None:
        with self._lock:
            self._lost = self._lost or "closed"
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._sock.close()

    # -- the ops

    def start(self, spec: Dict[str, Any], fds: Sequence[int] = ()) -> Dict[str, Any]:
        return self.call("start", spec=spec, fds=fds)

    def list(self) -> List[Dict[str, Any]]:
        return self.call("list")["processes"]

    def output(self, name: str, after: int, wait: float = 0.0,
               most: Optional[int] = None) -> Tuple[bytes, int, int, bool, Optional[int]]:
        """(bytes, start, end, reset, code): what `name` printed after `after` (module doc's `output`)."""
        got = self.call("output", name=name, after=after, wait=wait, _wait=wait + CALL_WAIT,
                        **({"max": most} if most else {}))
        return got.get("_bytes", b""), got["start"], got["end"], got["reset"], got.get("code")

    def input(self, name: str, data: bytes) -> None:
        if data:
            self.call("input", data=data, name=name)

    def close_input(self, name: str) -> None:
        self.call("close_input", name=name)

    def resize(self, name: str, cols: int, rows: int) -> None:
        self.call("resize", name=name, cols=cols, rows=rows)

    def size(self, name: str) -> Tuple[int, int]:
        got = self.call("size", name=name)
        return got["cols"], got["rows"]

    def signal(self, name: str, sig: str, group: bool = True) -> None:
        self.call("signal", name=name, signal=sig, group=group)

    def label(self, name: str, labels: Dict[str, Any]) -> None:
        self.call("label", name=name, labels=labels)

    def stop(self, name: str, wait: Optional[float] = None) -> None:
        self.call("stop", name=name, **({"wait": wait} if wait is not None else {}))

    def wait(self, name: str, timeout: float) -> Optional[int]:
        """Its exit code once it has exited, waited for up to `timeout` s; None: not in time."""
        return self.call("wait", name=name, timeout=timeout, _wait=timeout + CALL_WAIT).get("code")

    def restart(self, name: str, spec: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.call("restart", name=name, **({"spec": spec} if spec else {}))

    def collect(self, name: str) -> Optional[int]:
        return self.call("collect", name=name).get("code")

    def shutdown(self) -> None:
        self.call("shutdown")
