"""The log service's clients of before (step 22.3, for one release): processes started before the log service took
utils/rpc's frames (log.json) -- an agent service, context workers, a platform, a job not yet started again when the
log service is -- speak its JSON lines of before (log 1): one request a line, `{"id": n, "op": ..., ...}`, no hello,
each answered by a line with its id. They are answered on the same socket, by the same service, in their own lines.

    sniffed(sock, frames, lines)   a connection told apart by its first line, on a thread of its own: a hello is the
                                   request protocol's (handed to `frames`, rpc's server adopting it), anything else
                                   lines (`lines`)
    Lines(service, sock, buffered) one connection of lines, served as the service of before served it: its requests
                                   read in order, a write queued on its database and answered once committed (in the
                                   order they are ready), a read answered at once, `ping`, `stats`, and `follow`:
                                   {"following": true}, then {"id": the follow's, "change": {...}} after each commit
                                   (the connection closed where the follower falls too far behind: it follows again)

Standard library, galaxia.core and galaxia.utils alone.
"""

import json
import socket
import threading
from typing import Any, Callable, Dict, Optional, Tuple, cast

from galaxia.utils.rpc import frames

CHUNK = 1 << 18
LIMIT = 1 << 30                     # the longest line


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


def sniffed(sock: socket.socket, frames_: Callable[[socket.socket, bytes], None],
            lines: Callable[[socket.socket, bytes], None]) -> None:
    """A connection told apart by its first line, on a thread of its own (module doc)."""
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
    threading.Thread(target=tell, name="log-sniff", daemon=True).start()


class Lines:
    """One connection of lines (module doc), served by `service` (service.py's Service)."""

    def __init__(self, service: Any, sock: socket.socket, buffered: bytes = b""):
        self.service, self.sock = service, sock
        self.buf = bytearray(buffered)
        self.sending = threading.Lock()
        self.closed = False

    def start(self) -> "Lines":
        threading.Thread(target=self.run, name="log-lines", daemon=True).start()
        return self

    def send(self, obj: Optional[Dict[str, Any]]) -> bool:
        if obj is None:
            self.closed = True
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return False
        try:
            line = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8") + b"\n"
        except (TypeError, ValueError) as exc:
            line = json.dumps({"id": obj.get("id"), "error": f"the answer is not JSON: {exc}"}).encode() + b"\n"
        with self.sending:
            if self.closed:
                return False
            try:
                self.sock.sendall(line)
                return True
            except OSError:
                self.closed = True
                return False

    def _lines(self):
        start = 0
        while True:
            at = self.buf.find(b"\n", start)
            if at >= 0:
                line = bytes(self.buf[:at])
                del self.buf[:at + 1]
                start = 0
                yield line
                continue
            if len(self.buf) > LIMIT:
                return
            start = len(self.buf)
            chunk = self.sock.recv(CHUNK)
            if not chunk:
                if self.buf.strip():
                    yield bytes(self.buf)
                return
            self.buf += chunk

    def run(self) -> None:
        try:
            for raw in self._lines():
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    req = json.loads(raw)
                except ValueError as exc:
                    self.send({"id": None, "error": f"not JSON: {exc}"})
                    continue
                if not isinstance(req, dict):
                    self.send({"id": None, "error": "not an object"})
                    continue
                self.handle(cast(Dict[str, Any], req))
        except (OSError, ValueError):
            pass
        finally:
            self.closed = True
            try:
                self.sock.close()
            except OSError:
                pass

    def handle(self, req: Dict[str, Any]) -> None:
        from .service import Refused
        rid = req.get("id")

        def reply(result: Dict[str, Any]) -> None:
            self.send(dict(result, id=rid))
        op = req.get("op")
        try:
            if op == "ping":
                reply(self.service.ping())
            elif op == "stats":
                reply(self.service.counts())
            elif op == "follow":
                follower = self.service.follower()
                reply({"following": True})
                threading.Thread(target=self._follow, args=(follower, rid), name="log-follower",
                                 daemon=True).start()
            elif op in ("open", "declare", "insert", "withdraw", "counts"):
                self.service.submit(op, req, reply)
            elif op in ("body", "query"):
                reply(self.service.read(op, req))
            else:
                raise Refused(f"no op {op!r}")
        except Refused as exc:
            reply({"error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - this request's alone
            reply({"error": f"{type(exc).__name__}: {exc}"})

    def _follow(self, follower: Any, rid: Any) -> None:
        while not follower.gone and not self.closed:
            for change in follower.take(1.0):
                if not self.send({"id": rid, "change": change}):
                    follower.end()
                    break
        self.send(None)                                 # (closes the connection: it follows again)
