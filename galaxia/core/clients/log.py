"""The log service's Python client (galaxia/core/log/service.py: its protocol): one connection a process shares, its
requests side by side, each answered by id; and `follow`, a feed on a connection of its own. Standard library and
galaxia.core alone.

    ENV                  GALAXIA_LOG_SOCKET: where a process of a home with a log service finds it -- set by the
                         processes that run under one (the agent service, the context server, the web server), and
                         inherited by what they start. Unset: no log service (ag on its own writes its file itself)
    socket_of(env)       the socket the environment names, or None
    shared(path)         the process's client of the service at `path` (one each)
    Client(path)         .call(op, timeout=, **args) -> the answer; LogDown where the service cannot be reached or went
                         away before it answered (fast: CONNECT_WAIT), LogRefused where it answered an error
    follow(path, on_change, on_lost)   a thread that follows the service: each change told, `on_lost(why)` when the
                         feed ends (the service restarted: follow again; `Feed.close` ends it)
    ping(path)           whether a service answers there
"""

import itertools
import json
import os
import socket
import threading
import time
from typing import Any, Callable, Dict, Mapping, Optional

ENV = "GALAXIA_LOG_SOCKET"
CONNECT_WAIT = 0.5          # how long a connect may take: a service down is told at once, never waited for
CALL_WAIT = 60.0            # how long a call waits for its answer (a commit waits for the write lock: 8 s at most)


class LogDown(RuntimeError):
    """The log service could not be reached, or went away before it answered: nothing known to be written."""


class LogRefused(RuntimeError):
    """The log service refused the request, in its own words."""


def socket_of(env: Optional[Mapping[str, str]] = None) -> Optional[str]:
    env = os.environ if env is None else env
    return (env.get(ENV) or "").strip() or None


def ping(path: str, timeout: float = 1.0) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall(b'{"id": 0, "op": "ping"}\n')
            return b"pong" in s.recv(4096)
    except OSError:
        return False


class Client:
    def __init__(self, path: str, connect_wait: float = CONNECT_WAIT):
        self.path, self.connect_wait = path, connect_wait
        self.lock = threading.Lock()
        self.sock: Optional[socket.socket] = None
        self.waiting: Dict[int, tuple] = {}           # id -> (the socket it was sent on, [event, answer])
        self.ids = itertools.count(1)

    def _connect(self) -> socket.socket:
        if self.sock is not None:
            return self.sock
        end = time.monotonic() + self.connect_wait
        while True:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(self.connect_wait)
            try:
                s.connect(self.path)
                break
            except (ConnectionRefusedError, BlockingIOError) as exc:    # its backlog full, or not listening (yet):
                s.close()                                              # asked again, within CONNECT_WAIT
                if time.monotonic() >= end:
                    raise LogDown(f"the log service does not answer at {self.path}: {exc}") from None
                time.sleep(0.01)
            except OSError as exc:                                     # (no socket at all: told at once)
                s.close()
                raise LogDown(f"the log service does not answer at {self.path}: {exc}") from None
        s.settimeout(None)
        self.sock = s
        threading.Thread(target=self._read, args=(s,), name="log-client", daemon=True).start()
        return s

    def _read(self, s: socket.socket) -> None:
        reader = s.makefile("rb")
        try:
            for raw in reader:
                try:
                    answer = json.loads(raw)
                except ValueError:
                    continue
                with self.lock:
                    got = self.waiting.pop(answer.get("id"), None) if isinstance(answer, dict) else None
                if got is not None:
                    got[1][1] = answer
                    got[1][0].set()
        except (OSError, ValueError):
            pass
        finally:
            with self.lock:
                if self.sock is s:
                    self.sock = None
                left = {rid: got for rid, got in self.waiting.items() if got[0] is s}
                for rid in left:
                    del self.waiting[rid]
            try:
                s.close()
            except OSError:
                pass
            for _, w in left.values():
                w[0].set()                                 # (no answer: LogDown)

    def call(self, op: str, timeout: float = CALL_WAIT, **args: Any) -> dict:
        rid = next(self.ids)
        w = [threading.Event(), None]
        line = json.dumps({"id": rid, "op": op, **args}, ensure_ascii=False).encode("utf-8") + b"\n"
        with self.lock:
            s = self._connect()
            self.waiting[rid] = (s, w)
            try:
                s.sendall(line)
            except OSError as exc:
                self.waiting.pop(rid, None)
                self.sock = None
                try:
                    s.close()
                except OSError:
                    pass
                raise LogDown(f"the log service went away: {exc}") from None
        if not w[0].wait(timeout):
            with self.lock:
                self.waiting.pop(rid, None)
            raise LogDown(f"the log service did not answer {op} in {timeout:g} s")
        answer = w[1]
        if answer is None:
            raise LogDown(f"the log service went away before it answered {op}")
        if "error" in answer:
            raise LogRefused(str(answer["error"]))
        return answer

    def close(self) -> None:
        with self.lock:
            s, self.sock = self.sock, None
        if s is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)
                s.close()
            except OSError:
                pass


_SHARED: Dict[str, Client] = {}
_SHARED_LOCK = threading.Lock()


def shared(path: str) -> Client:
    with _SHARED_LOCK:
        c = _SHARED.get(path)
        if c is None:
            c = _SHARED[path] = Client(path)
        return c


class Feed:
    """`follow`'s: a thread on a connection of its own, each change told as it comes (module doc)."""

    def __init__(self, path: str, on_change: Callable[[Dict[str, Any]], None], on_lost: Callable[[str], None],
                 again: float = 0.5):
        self.path, self.on_change, self.on_lost, self.again = path, on_change, on_lost, again
        self.closed = threading.Event()
        self.sock: Optional[socket.socket] = None
        self.following = threading.Event()             # set while it follows
        self.thread = threading.Thread(target=self._run, name="log-follow", daemon=True)
        self.thread.start()

    def _once(self) -> str:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(CONNECT_WAIT)
        try:
            s.connect(self.path)
            s.settimeout(None)
            self.sock = s
            s.sendall(b'{"id": 1, "op": "follow"}\n')
            reader = s.makefile("rb")
            for raw in reader:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("following"):
                    self.following.set()
                elif isinstance(msg.get("change"), dict):
                    try:
                        self.on_change(msg["change"])
                    except Exception:  # noqa: BLE001 - one change's trouble never ends the feed
                        pass
                elif "error" in msg:
                    return str(msg["error"])
            return "the log service ended the feed"
        except OSError as exc:
            return f"the log service does not answer at {self.path}: {exc}"
        finally:
            self.following.clear()
            self.sock = None
            try:
                s.close()
            except OSError:
                pass

    def _run(self) -> None:
        while not self.closed.is_set():
            why = self._once()
            if self.closed.is_set():
                break
            try:
                self.on_lost(why)
            except Exception:  # noqa: BLE001
                pass
            self.closed.wait(self.again)

    def close(self) -> None:
        self.closed.set()
        s = self.sock
        if s is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def follow(path: str, on_change: Callable[[Dict[str, Any]], None], on_lost: Callable[[str], None] = lambda why: None) -> Feed:
    return Feed(path, on_change, on_lost)


def wait_for(path: str, seconds: float) -> bool:
    """Whether a service comes to answer at `path` within `seconds`."""
    end = time.time() + seconds
    while time.time() < end:
        if ping(path):
            return True
        time.sleep(0.05)
    return False
