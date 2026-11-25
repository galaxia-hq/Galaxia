"""A panel's own connection to the dashboard, by hand, for an app's tests: what its panel's `Galaxia.connect()` opens --
a WebSocket on the app's own origin (/_galaxia/ws), speaking galaxia_app's protocol -- so a test makes the calls its
panel makes, as its panel: checked as a panel's are, each connection an editor of the shared files of its own
(docs.open, docs.edit, docs.aware, docs.hold).

    with Panel(d, "my_app", inst) as p:                 # d: a Dashboard (dashboard.py); inst: an instance it opened
        got = p.call("docs.open", {"path": f, "root": d, "client": 1})     # {"stream": its id}
        init = p.item(got["stream"], "init")            # a stream's next item of that name (`name` of {name, value})
        p.call("docs.edit", {"path": f, "root": d, "update": b"..."})      # {"value": ...}, or {"error", "message"}

Bytes go as the protocol carries them: each bytes value of a message `{"$bytes": [offset, length]}` in it, the bytes
in a binary frame after it. What comes that is not the answer waited for (a stream's items, a handler's call of the
dashboard's) is kept, for `item` and `next`. Uses wsproto, a dependency of the dashboard's."""

import itertools
import json
import socket
import time
from collections import deque
from typing import Any, Optional, Tuple

PATH = "/_galaxia/ws"


def _pack(value: Any) -> Tuple[Any, bytes]:
    blob = bytearray()

    def walk(v: Any) -> Any:
        if isinstance(v, (bytes, bytearray, memoryview)):
            at = len(blob)
            blob.extend(bytes(v))
            return {"$bytes": [at, len(v)]}
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [walk(x) for x in v]
        return v
    return walk(value), bytes(blob)


def _unpack(value: Any, blob: bytes) -> Any:
    if isinstance(value, dict):
        if set(value) == {"$bytes"} and isinstance(value["$bytes"], list) and len(value["$bytes"]) == 2:
            at, n = value["$bytes"]
            return blob[at:at + n]
        return {k: _unpack(v, blob) for k, v in value.items()}
    if isinstance(value, list):
        return [_unpack(v, blob) for v in value]
    return value


class Panel:
    """A panel of `app`'s instance `instance`, connected to dashboard `d` (a Dashboard) -- or, `port` and `origin`
    given, to any dashboard -- its hellos exchanged (module doc). `timeout`: how long each wait is."""

    def __init__(self, d: Any = None, app: str = "", instance: Any = None, port: Optional[int] = None,
                 origin: Optional[str] = None, timeout: float = 10.0):
        from wsproto import ConnectionType, WSConnection
        from wsproto.events import Request
        from galaxia_app import PROTOCOL_VERSION
        origin = origin or d.origin(app)
        port = port or int(origin.rsplit(":", 1)[1])
        self.timeout = timeout
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.ws = WSConnection(ConnectionType.CLIENT)
        query = f"gatherer={instance.gatherer}&instance={instance.id}"
        self.sock.sendall(self.ws.send(Request(host=f"127.0.0.1:{port}", target=f"{PATH}?{query}",
                                               extra_headers=[(b"origin", origin.encode())])))
        self.got: deque = deque()
        self.kept: list = []
        self.text, self.blob, self.held = "", b"", None
        self.accepted: Optional[bool] = None
        self.closed: Optional[int] = None
        self.ids = itertools.count(1, 2)                  # the panel's ids: odd
        self._until(lambda: self.accepted is not None or self.closed is not None)
        if not self.accepted:
            raise ConnectionError(f"{app}'s panel's connection was refused")
        self.say({"hello": {"protocol": PROTOCOL_VERSION, "library": "galaxia-testing"}})
        self.hello = self.next()

    # -- the wire

    def _until(self, done) -> None:
        from wsproto.events import AcceptConnection, BytesMessage, CloseConnection, Ping, RejectConnection, TextMessage
        while not done():
            try:
                data = self.sock.recv(1 << 20)
            except OSError:
                data = b""
            self.ws.receive_data(data or None)
            for ev in self.ws.events():
                if isinstance(ev, AcceptConnection):
                    self.accepted = True
                elif isinstance(ev, RejectConnection):
                    self.accepted = False
                elif isinstance(ev, TextMessage):
                    self.text += ev.data
                    if ev.message_finished:
                        m, self.text = json.loads(self.text), ""
                        if isinstance(m, dict) and m.get("bytes"):
                            self.held = m
                        else:
                            self.got.append(m)
                elif isinstance(ev, BytesMessage):
                    self.blob += bytes(ev.data)
                    if ev.message_finished:
                        m, blob, self.held, self.blob = self.held, self.blob, None, b""
                        if m is not None:
                            m.pop("bytes", None)
                            self.got.append(_unpack(m, blob))
                elif isinstance(ev, Ping):
                    self.sock.sendall(self.ws.send(ev.response()))
                elif isinstance(ev, CloseConnection):
                    self.closed = ev.code
                    return
            if not data:
                self.closed = self.closed or -1
                return

    def say(self, message: dict) -> None:
        """A message sent as it is, its bytes values carried as the protocol carries them."""
        from wsproto.events import BytesMessage, TextMessage
        value, blob = _pack(message)
        if blob:
            value = {**value, "bytes": len(blob)}
        self.sock.sendall(self.ws.send(TextMessage(data=json.dumps(value))))
        if blob:
            self.sock.sendall(self.ws.send(BytesMessage(data=blob)))

    def next(self) -> Optional[dict]:
        """The next message (one kept first); None once the connection is gone."""
        if self.kept:
            return self.kept.pop(0)
        self._until(lambda: self.got or self.closed is not None)
        return self.got.popleft() if self.got else None

    # -- calls

    def call(self, name: str, args: Optional[dict] = None) -> dict:
        """`name` called with `args` (its instance implied), as the panel calls it: {"value": its answer}, {"stream":
        its id} for a stream, or {"error": its kind, "message": why}."""
        n = next(self.ids)
        self.say({"id": n, "call": name, "args": args or {}})
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            self._until(lambda: self.got or self.closed is not None)
            if not self.got:
                raise ConnectionError(f"{name}: the panel's connection closed")
            m = self.got.popleft()
            if isinstance(m, dict) and m.get("reply") == n:
                if m.get("error"):
                    return {"error": m["error"], "message": m.get("message", "")}
                return {"stream": n} if m.get("stream") else {"value": m.get("value")}
            self.kept.append(m)
        raise TimeoutError(f"{name}: no answer in {self.timeout} s")

    def item(self, stream: int, name: Optional[str] = None) -> Any:
        """The stream's next item -- of `name`, for a stream of {name, value} items (docs.open's): its value --
        what else came meanwhile kept."""
        def mine(m: Any) -> bool:
            return isinstance(m, dict) and m.get("stream") == stream and "item" in m and \
                (name is None or (m["item"] or {}).get("name") == name)
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            found = next((m for m in self.kept if mine(m)), None)
            if found is not None:
                self.kept.remove(found)
                return found["item"]["value"] if name is not None else found["item"]
            self._until(lambda: self.got or self.closed is not None)
            if not self.got:
                break
            self.kept.append(self.got.popleft())
        raise AssertionError(f"stream {stream}: no {name or 'item'}")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self) -> "Panel":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


__all__ = ["Panel"]
