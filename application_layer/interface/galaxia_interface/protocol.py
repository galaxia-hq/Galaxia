"""The connection between an app's process and Galaxia: its stdin and stdout, both ways on the one pair. Either side
asks the other; the `galaxia` object's calls go one way and the app's handlers the other (definition.py).

Each message is one line of JSON. A message may say `"bytes": n`, and exactly n raw bytes follow its line -- never
base64: video frames, screenshots, uploads. Each bytes value in the message stands in its place as
`{"$bytes": [offset, length]}`, a slice of those n bytes (`pack`, `unpack`).

    {"hello": {"protocol": "1.0", "app", "library"}}       the app's first message
    {"hello": {"protocol": "1.0", "calls": [...]}}          Galaxia's answer: the calls it serves; with "refused"
                                                            when it refuses the app (another major)
    {"id", "call", "args"}                                  a request, either way
    {"reply": id, "value"}                                  its answer
    {"reply": id, "error": kind, "message"}                 or its failure (errors.py)
    {"event": name, "args"}                                 told, never answered; in order
    {"reply": id, "stream": true}                           an answer that is a stream: then its items,
    {"stream": id, "item"}                                  each as it comes,
    {"stream": id, "end": true}                             until its end
    {"stream": id, "error": kind, "message"}                or its failure
    {"cancel": id}                                          a stream no longer wanted, by either side

- **Ids** are each side's own: the app's odd, Galaxia's even, so an id names one request whichever side sends on it.
- **Both majors the same**, or both sides refuse, each saying so (`refusal`): a minor is only additions.
- **A stream may run both ways**: the side that asked sends `{"stream": id, "item"}` on it too (the desktop link), which
  the side answering takes as `Incoming.upstream`, until it sends `{"stream": id, "end": true}` (its items over) or
  cancels (the whole stream over). The side answering ends it for both with its own `end`.
- **Each request is answered in a thread of its own**, so a call back made while a call waits (the app asking Galaxia
  while Galaxia waits for its tool's answer) is answered meanwhile. Events are told in order, on a thread of their own.
- **The other side gone** -- its end of the pipe closed, the process dead -- fails every call waiting (`Gone`), ends
  every stream (`Gone`), and cancels every stream being answered.
- **`protocol.*` calls are the connection's own**, answered whatever the app is: `protocol.echo`, a two-way stream
  sending back each item it is sent (bytes too) until either side ends it -- what the conformance check streams with.

    Connection(reader, writer, side, serve, on_event, on_close)
        exchange(mine, first, check) -> theirs   the hellos, before `start`
        start()                                  its reader running
        request(call, args, timeout) -> value, or a Stream
        tell(event, args)
        close()
        serial                                   its number in this process: no other connection's
    Stream          an answer that is a stream: iterate it, `get(timeout)`, `send(item)` (two-way), `close()` (cancel)
    Streamed        what a side's `serve` returns to answer with a stream: its items, and what to do on a cancel
    Incoming        a request being answered: its id, call, `cancelled`, and `upstream` (the asker's items)

Standard library only."""

import itertools
import json
import queue
import sys
import threading
import traceback
from dataclasses import asdict, is_dataclass
from typing import Any, BinaryIO, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from .definition import PROTOCOL
from .errors import GalaxiaError, Gone, Invalid, NotFound, Refused, error

VERSION = "%d.%d" % PROTOCOL
APP, GALAXIA = "app", "galaxia"
_SERIALS = itertools.count(1)      # each connection's `serial`, in this process: none another's
BYTES = "$bytes"
MAX_LINE = 256 * 1024 * 1024       # the longest line read: past it, the other side is not speaking this protocol


# ---------------------------------------------------------------- values with bytes


def pack(value: Any) -> Tuple[Any, bytes]:
    """`value` as JSON can carry it, and the bytes it holds: each bytes value in it `{"$bytes": [offset, length]}`
    into the one blob that follows the message."""
    parts: List[bytes] = []
    size = 0

    def walk(v: Any) -> Any:
        nonlocal size
        if isinstance(v, (bytes, bytearray, memoryview)):
            b = bytes(v)
            parts.append(b)
            size += len(b)
            return {BYTES: [size - len(b), len(b)]}
        if isinstance(v, dict):
            return {str(k): walk(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [walk(x) for x in v]
        if is_dataclass(v) and not isinstance(v, type):
            return walk(v.to_dict() if hasattr(v, "to_dict") else asdict(v))
        return v
    out = walk(value)
    return out, b"".join(parts)


def unpack(value: Any, blob: bytes) -> Any:
    """`pack`'s value back: each `{"$bytes": [offset, length]}` the bytes it stands for."""
    def walk(v: Any) -> Any:
        if isinstance(v, dict):
            if len(v) == 1 and BYTES in v and isinstance(v[BYTES], list) and len(v[BYTES]) == 2:
                at, n = v[BYTES]
                return blob[at:at + n]
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        return v
    return walk(value)


def encode(message: dict) -> bytes:
    """A message as it goes: its line, and after it the bytes it holds (`"bytes": n`). TypeError: not JSON."""
    value, blob = pack(message)
    if blob:
        value["bytes"] = len(blob)
    line = json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return line + b"\n" + blob


def read_message(reader: BinaryIO) -> Optional[dict]:
    """The next message from `reader`, its bytes put back in place; None at the end. Invalid: not a message."""
    line = reader.readline(MAX_LINE + 1)
    if not line:
        return None
    if not line.endswith(b"\n"):
        if len(line) > MAX_LINE:
            raise Invalid("a line longer than the protocol allows")
        return None                                    # cut off mid-line: the other side is gone
    try:
        msg = json.loads(line)
    except ValueError:
        raise Invalid(f"not JSON: {line[:200]!r}") from None
    if not isinstance(msg, dict):
        raise Invalid(f"not a message: {line[:200]!r}")
    n = msg.pop("bytes", None)
    if n is None:                                      # (no bytes after it: its bytes values, if any, all empty)
        return unpack(msg, b"") if b'"' + BYTES.encode() + b'"' in line else msg
    if not isinstance(n, int) or n < 0:
        raise Invalid(f"bytes: {n!r}")
    blob = b""
    while len(blob) < n:
        got = reader.read(n - len(blob))
        if not got:
            return None
        blob += got
    return unpack(msg, blob)


def refusal(mine: str, theirs: Any, who: str, me: str) -> Optional[str]:
    """Why a side speaking protocol `mine` can't work with one speaking `theirs` (another major, or none), in the
    words both sides say; None: they can."""
    try:
        major = int(str(theirs).split(".", 1)[0])
    except ValueError:
        major = None
    if major is not None and major == int(mine.split(".", 1)[0]):
        return None
    return (f"{who} speaks Galaxia's app protocol {theirs or '(none)'} and {me} speaks {mine}: a different major "
            f"version, so they refuse each other. Update whichever is older (the dashboard, or the app's galaxia_app).")


# ---------------------------------------------------------------- streams


_END = object()


class Stream:
    """An answer that is a stream of items: iterate it (each item as it comes, until its end), or `get(timeout)`. It
    raises its failure where its items stop. `send(item)` sends one the other way (a two-way stream); `close()` says
    it is no longer wanted (`{"cancel"}`). A context manager: closed on leaving."""

    EMPTY = object()        # get(timeout): nothing came within it
    END = _END              # get(): the stream is over

    def __init__(self, conn: "Connection", sid: int):
        self._conn, self.id = conn, sid
        self._items: "queue.Queue" = queue.Queue()
        self.ended = False
        self._failed: Optional[GalaxiaError] = None

    def __iter__(self) -> Iterator[Any]:
        return self

    def __next__(self) -> Any:
        got = self.get(None)
        if got is _END:
            raise StopIteration
        return got

    def get(self, timeout: Optional[float] = None) -> Any:
        """The next item; `Stream.END` once it is over (its failure raised instead, if it failed); `Stream.EMPTY` if
        none came within `timeout` seconds."""
        try:
            got = self._items.get(timeout=timeout)
        except queue.Empty:
            return Stream.EMPTY
        if got is _END:
            self._items.put(_END)                       # over for every later get too
            if self._failed is not None:
                raise self._failed
        return got

    def send(self, item: Any) -> None:
        """An item the other way, on a stream that runs both ways. Gone: it is over."""
        if self.ended:
            raise Gone("the stream is over")
        self._conn._send({"stream": self.id, "item": item})

    def close(self) -> None:
        """No longer wanted: the other side told (`cancel`), and the items stop here."""
        if self._conn._forget_receiving(self.id):
            try:
                self._conn._send({"cancel": self.id})
            except GalaxiaError:
                pass
        self._end(None)

    def _put(self, item: Any) -> None:
        self._items.put(item)

    def _end(self, failed: Optional[GalaxiaError]) -> None:
        if not self.ended:
            self.ended = True
            self._failed = failed
            self._items.put(_END)

    def __enter__(self) -> "Stream":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


class Streamed:
    """What `serve` returns to answer with a stream: its `items` (any iterable, a generator say), sent as each comes;
    `cancel` called (from the connection's reader) when the asker cancels it or goes, so that a producer waiting on
    something can stop waiting."""

    def __init__(self, items: Iterable[Any], cancel: Optional[Callable[[], None]] = None):
        self.items, self.cancel = items, cancel


class Incoming:
    """A request being answered: its `id` and `call`; `cancelled`, set once the asker cancels it or goes; and
    `upstream`, the items the asker sends on it (a two-way stream), until it ends it."""

    def __init__(self, conn: "Connection", rid: int, call: str):
        self.conn, self.id, self.call = conn, rid, call
        self.cancelled = threading.Event()
        self._up: "queue.Queue" = queue.Queue()
        self._up_ended = False
        self.on_cancel: Optional[Callable[[], None]] = None

    def upstream(self, timeout: Optional[float] = None) -> Iterator[Any]:
        """The asker's items on this stream, as each comes, until it ends it or cancels (or the connection goes)."""
        while True:
            try:
                got = self._up.get(timeout=timeout)
            except queue.Empty:
                continue
            if got is _END:
                self._up.put(_END)
                return
            yield got

    def _up_put(self, item: Any) -> None:
        self._up.put(item)

    def _up_end(self) -> None:
        if not self._up_ended:
            self._up_ended = True
            self._up.put(_END)

    def _cancel(self) -> None:
        if self.cancelled.is_set():
            return
        self.cancelled.set()
        self._up_end()
        if self.on_cancel is not None:
            try:
                self.on_cancel()
            except Exception:  # noqa: BLE001 - a producer's trouble stopping is its own
                pass


# ---------------------------------------------------------------- the connection


def _close(f: Any) -> None:
    try:
        f.close()
    except (OSError, ValueError):
        pass


class _Waiting:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.value: Any = None
        self.error: Optional[GalaxiaError] = None


class Connection:
    """One side of the protocol over `reader` and `writer` (binary file objects). `side`: APP or GALAXIA (which ids
    are its own). `serve(call, args, incoming)` answers each request of the other side's -- a value, or `Streamed` --
    raising a GalaxiaError to refuse it; `on_event(name, args)` takes each event; `on_close(why)` is told once, when
    the connection is over."""

    def __init__(self, reader: BinaryIO, writer: BinaryIO, side: str,
                 serve: Optional[Callable[[str, dict, Incoming], Any]] = None,
                 on_event: Optional[Callable[[str, dict], None]] = None,
                 on_close: Optional[Callable[[str], None]] = None, name: str = ""):
        if side not in (APP, GALAXIA):
            raise ValueError(f"side: {APP} or {GALAXIA}")
        self._in, self._out = reader, writer
        self.side, self.name = side, name or side
        self.serial = next(_SERIALS)                     # this connection's, in this process (a restarted app's: new)
        self._ids = itertools.count(1 if side == APP else 2, 2)
        self._serve, self._on_event, self._on_close = serve, on_event, on_close
        self._writing = threading.Lock()
        self._tables = threading.Lock()
        self._waiting: Dict[int, _Waiting] = {}
        self._receiving: Dict[int, Stream] = {}
        self._serving: Dict[int, Incoming] = {}
        self._events: "queue.Queue" = queue.Queue()
        self.closed = threading.Event()
        self.why = ""
        self.peer: dict = {}
        self._reader: Optional[threading.Thread] = None

    # -- the hellos

    def exchange(self, mine: dict, first: bool, check: Optional[Callable[[dict], Optional[str]]] = None) -> dict:
        """The hellos: `mine` sent first (the app) or after the other's (Galaxia), which `check` reads -- what it says
        is why the other is refused, sent in my hello as `refused` (Galaxia's), or raised (the app's). -> theirs.
        Refused: either side refused."""
        if first:
            self._send({"hello": mine})
            theirs = self._hello()
            said = theirs.get("refused") or (check(theirs) if check else None)
            if said:
                self._lost(str(said))
                raise Refused(str(said))
            return theirs
        theirs = self._hello()
        said = check(theirs) if check else None
        self._send({"hello": {**mine, **({"refused": said} if said else {})}})
        if said:
            self._lost(said)
            raise Refused(said)
        return theirs

    def _hello(self) -> dict:
        try:
            msg = read_message(self._in)
        except (OSError, ValueError) as exc:
            msg, why = None, str(exc)
        else:
            why = "it ended before saying hello"
        if msg is None:
            self._lost(why)
            raise Gone(f"{self.name}: {why}")
        if not isinstance(msg.get("hello"), dict):
            self._lost("its first message was not a hello")
            raise Invalid(f"{self.name}: its first message was not a hello: {str(msg)[:200]}")
        self.peer = msg["hello"]
        return self.peer

    def start(self) -> "Connection":
        """Its reader and its events' thread running: requests served from now on."""
        self._reader = threading.Thread(target=self._reading, name=f"galaxia-{self.name}-reads", daemon=True)
        self._reader.start()
        threading.Thread(target=self._telling, name=f"galaxia-{self.name}-events", daemon=True).start()
        return self

    # -- asking

    def request(self, call: str, args: Optional[dict] = None, timeout: Optional[float] = None) -> Any:
        """`call` asked of the other side with `args`: its answer, or a Stream; its failure raised (errors.py). With
        `timeout`, a GalaxiaError of kind "timeout" after that many seconds (the request cancelled)."""
        if self.closed.is_set():
            raise Gone(f"{call}: {self.name} is closed ({self.why})")
        rid = next(self._ids)
        w = _Waiting()
        with self._tables:
            self._waiting[rid] = w
        try:
            self._send({"id": rid, "call": call, "args": args or {}})
        except GalaxiaError:
            with self._tables:
                self._waiting.pop(rid, None)
            raise
        if not w.done.wait(timeout):
            with self._tables:
                self._waiting.pop(rid, None)
            try:
                self._send({"cancel": rid})
            except GalaxiaError:
                pass
            raise GalaxiaError(f"{call}: no answer within {timeout:g} s", "timeout")
        if w.error is not None:
            raise w.error
        return w.value

    def tell(self, event: str, args: Optional[dict] = None) -> None:
        """An event, answered by nothing."""
        self._send({"event": event, "args": args or {}})

    def close(self) -> None:
        """Over from this side: the other side sees its input end, and every call waiting here fails (Gone)."""
        try:
            with self._writing:
                self._out.close()
        except (OSError, ValueError):
            pass
        self._lost("closed")

    def wait(self, timeout: Optional[float] = None) -> bool:
        """Whether it is over, waiting up to `timeout` for it."""
        return self.closed.wait(timeout)

    # -- sending

    def _send(self, message: dict) -> None:
        try:
            raw = encode(message)
        except (TypeError, ValueError) as exc:
            raise Invalid(f"not something the protocol carries: {exc}") from None
        with self._writing:
            if self.closed.is_set() and self.why:
                raise Gone(f"{self.name} is closed ({self.why})")
            try:
                self._out.write(raw)
                self._out.flush()
            except (OSError, ValueError) as exc:
                gone = f"the other side is gone ({exc.__class__.__name__})"
            else:
                return
        self._lost(gone)
        raise Gone(f"{self.name}: {gone}")

    def _forget_receiving(self, sid: int) -> bool:
        with self._tables:
            return self._receiving.pop(sid, None) is not None

    # -- reading

    def _reading(self) -> None:
        why = "the other side ended"
        while True:
            try:
                msg = read_message(self._in)
            except Invalid as exc:
                why = f"the other side broke the protocol: {exc}"
                break
            except (OSError, ValueError) as exc:
                why = f"its input failed: {exc}"
                break
            if msg is None:
                break
            try:
                self._take(msg)
            except Exception:  # noqa: BLE001 - one message's trouble ends nothing
                traceback.print_exc(file=sys.stderr)
        self._lost(why)
        _close(self._in)

    def _take(self, msg: dict) -> None:
        if "call" in msg and "id" in msg:
            rid, call = msg["id"], str(msg["call"])
            args = msg.get("args") if isinstance(msg.get("args"), dict) else {}
            inc = Incoming(self, rid, call)
            with self._tables:
                self._serving[rid] = inc
            threading.Thread(target=self._answer, args=(inc, args), name=f"galaxia-{self.name}-{call}",
                             daemon=True).start()
        elif "reply" in msg:
            with self._tables:
                w = self._waiting.pop(msg["reply"], None)
                if w is not None and msg.get("stream"):
                    w.value = self._receiving[msg["reply"]] = Stream(self, msg["reply"])
            if w is None:
                return
            if "error" in msg:
                w.error = error(str(msg.get("error") or "error"), str(msg.get("message") or ""))
            elif not msg.get("stream"):
                w.value = msg.get("value")
            w.done.set()
        elif "stream" in msg:
            sid = msg["stream"]
            with self._tables:
                s = self._receiving.get(sid)
                inc = self._serving.get(sid) if s is None else None
                if s is not None and ("end" in msg or "error" in msg):
                    self._receiving.pop(sid, None)
            if s is not None:
                if "item" in msg:
                    s._put(msg["item"])
                elif "error" in msg:
                    s._end(error(str(msg["error"]), str(msg.get("message") or "")))
                elif "end" in msg:
                    s._end(None)
            elif inc is not None:
                if "item" in msg:
                    inc._up_put(msg["item"])
                else:
                    inc._up_end()
        elif "cancel" in msg:
            sid = msg["cancel"]
            with self._tables:
                inc = self._serving.get(sid)
                s = self._receiving.pop(sid, None)
            if inc is not None:
                inc._cancel()
            if s is not None:
                s._end(None)
        elif "event" in msg:
            self._events.put((str(msg["event"]), msg.get("args") if isinstance(msg.get("args"), dict) else {}))

    def _telling(self) -> None:
        while True:
            got = self._events.get()
            if got is None:
                return
            if self._on_event is not None:
                try:
                    self._on_event(*got)
                except Exception:  # noqa: BLE001 - an event's trouble is its own
                    traceback.print_exc(file=sys.stderr)

    # -- answering

    def _answer(self, inc: Incoming, args: dict) -> None:
        try:
            try:
                if inc.call.startswith("protocol."):
                    value = self._protocol(inc)
                elif self._serve is None:
                    raise NotFound(f"{inc.call}: {self.name} answers no calls")
                else:
                    value = self._serve(inc.call, args, inc)
            except GalaxiaError as exc:
                return self._reply_error(inc.id, exc.kind, str(exc))
            except Exception as exc:  # noqa: BLE001 - a handler's bug is its call's failure, not the connection's
                traceback.print_exc(file=sys.stderr)
                return self._reply_error(inc.id, "error", f"{inc.call}: {type(exc).__name__}: {exc}")
            if isinstance(value, Streamed):
                return self._stream_out(inc, value)
            try:
                self._send({"reply": inc.id, "value": value})
            except Invalid as exc:
                self._reply_error(inc.id, "invalid", f"{inc.call}: its answer: {exc}")
        except GalaxiaError:
            pass                                               # gone meanwhile: nobody to answer
        finally:
            with self._tables:
                self._serving.pop(inc.id, None)

    def _reply_error(self, rid: int, kind: str, message: str) -> None:
        try:
            self._send({"reply": rid, "error": kind, "message": message})
        except GalaxiaError:
            pass

    def _stream_out(self, inc: Incoming, streamed: Streamed) -> None:
        inc.on_cancel = streamed.cancel
        if inc.cancelled.is_set() and streamed.cancel is not None:
            streamed.cancel()
        it = iter(streamed.items)
        try:
            self._send({"reply": inc.id, "stream": True})
            for item in it:
                if inc.cancelled.is_set() or self.closed.is_set():
                    return
                self._send({"stream": inc.id, "item": item})
            if not inc.cancelled.is_set():
                self._send({"stream": inc.id, "end": True})
        except GalaxiaError as exc:
            if not inc.cancelled.is_set() and not self.closed.is_set():
                try:
                    self._send({"stream": inc.id, "error": exc.kind, "message": str(exc)})
                except GalaxiaError:
                    pass
        except Exception as exc:  # noqa: BLE001 - a producer's bug ends its stream, not the connection
            traceback.print_exc(file=sys.stderr)
            try:
                self._send({"stream": inc.id, "error": "error", "message": f"{inc.call}: {type(exc).__name__}: {exc}"})
            except GalaxiaError:
                pass
        finally:
            close = getattr(it, "close", None)
            if close is not None:
                try:
                    close()
                except Exception:  # noqa: BLE001
                    pass

    def _protocol(self, inc: Incoming) -> Any:
        """The connection's own calls (module doc)."""
        if inc.call == "protocol.echo":
            return Streamed(inc.upstream())
        raise NotFound(f"{inc.call}: not a call of the protocol's")

    # -- the end

    def _lost(self, why: str) -> None:
        with self._tables:
            if self.closed.is_set():
                return
            self.why = why
            self.closed.set()
            waiting, self._waiting = self._waiting, {}
            receiving, self._receiving = self._receiving, {}
            serving = list(self._serving.values())
        gone = Gone(f"{self.name}: {why}")
        for w in waiting.values():
            w.error = gone
            w.done.set()
        for s in receiving.values():
            s._end(gone)
        for inc in serving:
            inc._cancel()
        self._events.put(None)
        with self._writing:
            _close(self._out)
        if self._reader is None:                           # never read: nothing else holds its input
            _close(self._in)
        if self._on_close is not None:
            try:
                self._on_close(why)
            except Exception:  # noqa: BLE001
                traceback.print_exc(file=sys.stderr)


__all__ = ["VERSION", "APP", "GALAXIA", "Connection", "Stream", "Streamed", "Incoming", "pack", "unpack", "encode",
           "read_message", "refusal"]
