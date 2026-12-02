"""The context service's clients of before (step 22.2, for one release): processes started before the service took
galaxia/agents/protocols/context.json's frames -- pi's and opencode's plugins inside running harnesses, a hook relay not
started again, a job or a command mid-run -- speak the JSON lines of the context server of before: one request a line,
`{"id": n, "op": ..., "gatherer": ..., ...}`, no hello, each answered by a line with its id (`changed` and its `follow`
their own). They are answered on the same socket, by the same workers in the same lanes, in their own lines.

    python -P -m galaxia.agents.context.legacy --declared JSON
                        the context service's pool front (core/services' front.py, Pool.front): a connection whose first
                        line is a hello is the request protocol's; any other is lines (`Lines`)
    Lines(sock, buffered, deliver, ...)
                        one connection of lines: each request made a request of the protocol's -- `gatherer` taken as
                        `group`, routed by it, its body passed on as it came (the head rewritten, a history never
                        parsed: HEAD) -- and handed on (`deliver`: the front's routing, or a server's own); each answer
                        made a line again, the client's id in it
    serve_stdio(server) the lines on stdin and stdout, for the context server of before (its router started a worker per
                        group, `python -m galaxia.agents.context.worker`, over stdio): galaxia/agents/context/worker/;
                        what writing an answer raised (stdout gone) raised once what was read is answered
    serve_alone(home)   the context service in one process, lines and frames both: what the context server of before
                        runs as, where its supervisor starts it again by its old spec (galaxia/agents/context/server.py),
                        until the agent service or `galaxia restart --context` puts the declared service in its place

An answer is today's: the op's value with `"id"`; an error `{"id", "error": <its words>}` (an exception's type first, as
the server of before said it); `follow` answered `{"id", "following": true}`, then `{"changed": {...}}` a change.
"""

import itertools
import json
import os
import re
import socket
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, cast

from galaxia.core.services.front import Front, main as front_main
from galaxia.utils import rpc
from galaxia.utils.rpc import frames

#: A request as the clients of before write it, id, op and group first (ag_client.py's, ag_client.ts's): its head
#: rewritten -- `"id": n, "op": "x", "gatherer": "g"` to `"group": "g"` -- the rest passed on unread.
HEAD = re.compile(rb'^\{\s*"id"\s*:\s*(-?\d+)\s*,\s*"op"\s*:\s*"([A-Za-z_]+)"\s*,\s*"gatherer"\s*:\s*'
                  rb'("(?:[^"\\]|\\.)*")\s*(?=[,}])')
CHUNK = 1 << 18
HUB = "home"                       # the change feed's key (context.json's `follow` and `changed`)
#: What a `changed` of before says: told on as it came.
CHANGE_KEYS = ("v", "group", "what", "properties", "row", "at")
HELLO = {"protocol": frames.PROTOCOL, "lines": True}


def is_hello(line: bytes) -> bool:
    """Whether a connection's first line is the request protocol's hello (else it is lines)."""
    if len(line) > frames.HEADER_LIMIT:
        return False
    try:
        header: Any = json.loads(line)
    except ValueError:
        return False
    return isinstance(header, dict) and cast(Dict[str, Any], header).get("op") == "hello"


def first_line(sock: socket.socket, limit: int = frames.HEADER_LIMIT + 1) -> Tuple[bytes, Optional[int]]:
    """What the connection sent until its first line ends -- or `limit` bytes with none (no hello) -- and where that
    line ends (None: it ended before a line did)."""
    got = bytearray()
    while True:
        at = got.find(b"\n")
        if at >= 0:
            return bytes(got), at
        if len(got) >= limit:
            return bytes(got), len(got)
        chunk = sock.recv(CHUNK)
        if not chunk:
            return bytes(got), None
        got += chunk


def request_of(line: bytes) -> Tuple[Optional[Dict[str, Any]], Optional[bytes], Optional[Dict[str, Any]]]:
    """A line of before as a request of the protocol's: (its header -- `op`, `key`, the client's `id` as `theirs`,
    `tell` -- its body), or what to answer at once instead (third: a ping, a line that is not one, no group)."""
    found = HEAD.match(line)
    if found:
        theirs, op, group = int(found.group(1)), found.group(2).decode(), found.group(3)
        if op == "ping":
            return None, None, {"id": theirs, "pong": True}
        try:
            key: Any = json.loads(group)
        except ValueError:
            key = None
        if isinstance(key, str) and key:
            return {"op": op, "key": key, "theirs": theirs}, b'{"group":' + group + line[found.end():], None
    try:
        parsed: Any = json.loads(line)
    except ValueError as exc:
        return None, None, {"id": None, "error": f"not JSON: {exc}"}
    if not isinstance(parsed, dict):
        return None, None, {"id": None, "error": "not an object"}
    request = cast(Dict[str, Any], parsed)
    theirs, op = request.pop("id", None), request.pop("op", None)
    if op == "ping":
        return None, None, {"id": theirs, "pong": True}
    if op == "follow":
        return {"op": "follow", "key": HUB, "theirs": theirs}, frames.dumps({"hub": HUB}), None
    if op == "changed":
        said = {k: request[k] for k in CHANGE_KEYS if k in request and request[k] is not None}
        said.setdefault("what", "")
        return {"op": "changed", "key": HUB, "tell": True, "theirs": None}, frames.dumps(said), None
    group = request.pop("gatherer", None)
    if "group" not in request:
        request["group"] = group
    if not isinstance(request.get("group"), str) or not request["group"]:
        return None, None, {"id": theirs, "error": "no gatherer"}
    if not isinstance(op, str):
        return None, None, {"id": theirs, "error": f"no op {op!r}"}
    return {"op": op, "key": request["group"], "theirs": theirs}, frames.dumps(request), None


def words(header: frames.Header) -> str:
    """An error's words, as the server of before said them: an exception's type first."""
    message = str(header.get("message") or header.get("error") or "error")
    details: Any = header.get("details")
    raised = cast(Dict[str, Any], details).get("raised") if isinstance(details, dict) else None
    return f"{raised}: {message}" if raised else message


def line_of(theirs: Any, header: frames.Header, body: bytes) -> Optional[bytes]:
    """A message of the protocol's as the line of before that answers request `theirs` (None: none goes out)."""
    if "error" in header:
        return json.dumps({"id": theirs, "error": words(header)}, ensure_ascii=False).encode("utf-8")
    if header.get("feed"):
        return json.dumps({"id": theirs, "following": True}).encode()
    if header.get("item"):
        return b'{"changed":' + (body or b"null") + b"}"
    if header.get("end"):
        return None
    mark = b'"id":' + json.dumps(theirs).encode()
    if not body or body == b"{}" or body == b"null":
        return b"{" + mark + b"}"
    if body[:1] == b"{":
        return body[:-1] + b"," + mark + b"}"
    return b"{" + mark + b',"value":' + body + b"}"


class Lines:
    """One connection of lines (module doc): quacks as rpc's Link where its requests are handed on (`deliver(self,
    header, body)`: `send`, `close`, `closed`, `data`); `gone(self)` told once it has ended."""

    def __init__(self, sock: Optional[socket.socket], buffered: bytes,
                 deliver: Callable[["Lines", frames.Header, bytes], None], gone: Callable[[Any], None],
                 data: Optional[Dict[str, Any]] = None, name: str = "lines", out: Optional[Any] = None,
                 reader: Optional[Any] = None):
        self.sock, self.deliver, self.gone, self.name = sock, deliver, gone, name
        self.buf = bytearray(buffered)
        self.out, self.reader = out, reader            # (stdio: its streams, no socket)
        self.data: Dict[str, Any] = {"hello": dict(HELLO), "pending": {}, "own": {}, **(data or {})}
        self.closed = threading.Event()
        self.why = ""
        self.broken: Optional[Exception] = None          # what writing an answer raised (stdio: stdout gone)
        self._writing = threading.Lock()
        self._ids = itertools.count(1)
        self._theirs: Dict[int, Any] = {}               # its own id -> the client's
        self._lock = threading.Lock()

    def start(self) -> "Lines":
        threading.Thread(target=self.run, name=f"{self.name}-read", daemon=True).start()
        return self

    # -- reading

    def _fill(self) -> bool:
        if self.reader is not None:
            chunk = self.reader.read1(CHUNK) if hasattr(self.reader, "read1") else self.reader.read(CHUNK)
        elif self.sock is not None:
            chunk = self.sock.recv(CHUNK)
        else:
            chunk = b""
        if not chunk:
            return False
        self.buf += chunk
        return True

    def lines(self):
        start = 0
        while True:
            at = self.buf.find(b"\n", start)
            if at >= 0:
                line = bytes(self.buf[:at])
                del self.buf[:at + 1]
                start = 0
                yield line
                continue
            start = len(self.buf)
            if not self._fill():
                if self.buf.strip():
                    yield bytes(self.buf)
                return

    def run(self) -> None:
        why = "the client closed the connection"
        try:
            for raw in self.lines():
                raw = raw.strip()
                if raw:
                    self.take(raw)
                if self.broken is not None:
                    break
        except (OSError, ValueError) as exc:
            why = f"the connection broke: {exc}"
        finally:
            if self.out is not None:                    # stdin ended: what was read is still answered on stdout
                self.gone(self)
            else:
                self.close(why)

    def take(self, raw: bytes) -> None:
        header, body, now = request_of(raw)
        if now is not None:
            self.write(json.dumps(now, ensure_ascii=False).encode("utf-8"))
            return
        assert header is not None and body is not None
        own = next(self._ids)
        theirs = header.pop("theirs")
        if not header.get("tell"):
            with self._lock:
                self._theirs[own] = theirs
        header["id"] = own
        self.deliver(self, header, body)

    # -- writing: as rpc's Link

    def send(self, header: frames.Header, body: bytes = b"") -> None:
        own = header.get("id")
        last = not (header.get("feed") or header.get("item"))
        with self._lock:
            theirs = self._theirs.get(own) if isinstance(own, int) else None
            if last and isinstance(own, int):
                self._theirs.pop(own, None)
        line = line_of(theirs, header, body)
        if line is not None:
            self.write(line)

    def write(self, line: bytes) -> None:
        if self.closed.is_set():
            raise rpc.Lost(self.why or "the connection has ended")
        try:
            with self._writing:
                if self.out is not None:
                    self.out.write(line + b"\n")
                    self.out.flush()
                elif self.sock is not None:
                    self.sock.sendall(line + b"\n")
        except (OSError, ValueError) as exc:
            self.broken = self.broken or exc
            self.close(f"the connection broke: {exc}")
            raise rpc.Lost(self.why) from None

    def close(self, why: str = "closed") -> None:
        with self._lock:
            if self.closed.is_set():
                return
            self.closed.set()
            self.why = why
        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
        try:
            self.gone(self)
        except Exception:  # noqa: BLE001
            pass


def sniffed(sock: socket.socket, frames_: Callable[[socket.socket, bytes], None],
            lines: Callable[[socket.socket, bytes], None]) -> None:
    """A connection told apart by its first line, on a thread of its own: the protocol's (a hello) to `frames_`, any
    other to `lines` -- each given what was read of it."""
    def tell() -> None:
        try:
            sock.settimeout(None)
            got, at = first_line(sock)
        except OSError:
            sock.close()
            return
        if at is None and not got.strip():
            sock.close()
            return
        if at is not None and is_hello(got[:at]):
            frames_(sock, got)
        else:
            lines(sock, got)
    threading.Thread(target=tell, name="context-sniff", daemon=True).start()


# -------------------------------------------------------------------------------------------- the pool's front


class ContextFront(Front):
    """The context service's pool front (module doc): core's, taking lines too."""

    def accepted(self, sock: socket.socket, buffered: bytes = b"") -> None:
        sniffed(sock, lambda s, got: Front.accepted(self, s, got), self._lines)

    def _lines(self, sock: socket.socket, got: bytes) -> None:
        conn = Lines(sock, got, self._deliver, self.client_gone, name=f"{self.name}-lines")
        with self.lock:
            self.links.add(cast(Any, conn))
        conn.start()

    def _deliver(self, conn: Lines, header: frames.Header, body: bytes) -> None:
        self.route(cast(Any, conn), header, body)


def front(declared: Dict[str, Any], supervisor: Any) -> Front:
    return ContextFront(declared, supervisor)


# -------------------------------------------------------------------------------------------- one process


def server(factory: Optional[Callable[[str], Any]] = None, home: Optional[str] = None, own: bool = True,
           ops: Optional[Any] = None, environment: Optional[bool] = None) -> rpc.Server:
    """The context service's ops (or `ops`), in their lanes, as a server not listening (what `serve_stdio` and
    `serve_alone` hand their requests to). `own`: as service.py's `make`'s (False: a test's process)."""
    from galaxia.agents.context import service
    from galaxia.agents.context.ops import ContextLanes
    from galaxia.agents.context.store import connection
    from galaxia.core import home as homes
    from galaxia.core.services.process import Started
    handlers: Any = ops if ops is not None else \
        service.make(Started(home or homes.galaxia_home(), "", None), factory, own=own, environment=environment)
    lanes = ContextLanes(handlers, service.interface())
    made = rpc.Server("", service.interface(), handlers, lanes=lanes, name="context", thread_end=connection.release)
    handlers.served(made, lanes)
    return made


def serve_stdio(made: rpc.Server, reader: Any, out: Any) -> int:
    """The lines read of `reader` (stdin's bytes), answered on `out` (module doc), until it ends; then every request
    answered."""
    ended = threading.Event()
    conn = Lines(None, b"", made.incoming, lambda c: ended.set(), name="context-stdio", out=out, reader=reader)
    conn.run()
    end = time.monotonic() + 600.0
    while not made.lanes.idle() and time.monotonic() < end:
        time.sleep(0.005)
    made.threads.close()                               # (its threads' database connections let go of)
    while made.threads.alive and time.monotonic() < end:
        time.sleep(0.005)
    if conn.broken is not None:
        raise conn.broken                              # (stdout gone: its reader of before is)
    return 0


def serve_alone(home: str, path: str) -> int:
    """The context service in this one process, on `path` (module doc): until its socket is gone or it is stopped."""
    import signal
    from galaxia.core import lifeline
    made = server(home=home)
    made.path = path                                   # (listened on here, not by it: each connection told apart first)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    before = os.umask(0o177)
    try:
        sock.bind(path)
    finally:
        os.umask(before)
    os.chmod(path, 0o600)
    sock.listen(512)
    sock.settimeout(0.25)
    made.inode = os.stat(path).st_ino
    stop = threading.Event()

    def stopped(signum: int, frame: Any) -> None:
        stop.set()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, stopped)
    lifeline.watch()

    def lines(s: socket.socket, got: bytes) -> None:
        Lines(s, got, made.incoming, made.ended, name="context-lines").start()
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} context service (alone) {os.getpid()}: serving {path} for {home}",
          flush=True)
    while not stop.is_set() and not made.gone():
        try:
            conn, _ = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        sniffed(conn, lambda s, got: made.adopt(s, got) and None, lines)
    sock.close()
    made.stop(10.0)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    return front_main(argv, make=front)


if __name__ == "__main__":
    sys.exit(main())

