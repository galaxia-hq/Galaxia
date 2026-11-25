"""An app's backend, written with the `galaxia` object (definition.py): the object, the handlers an app registers on it,
and `run`, which runs an app as its own process over its stdin and stdout (protocol.py).

    class Notepad(App):
        def start(self, galaxia):
            galaxia.tools.handle("add", self.add)
            galaxia.agents.on_attached(self.attached)

        def add(self, here, args, caller):           # here: galaxia.at(the instance the call is on)
            here.events.insert([{"type": "notepad.added", "payload": {"text": args["text"]}}])
            here.panels.tell({"said": "kept"})
            return "kept"

    run(Notepad)          # or: python -m galaxia_app.run backend:Notepad

The object (`Galaxia`, given to `App.start`):

    galaxia.at(instance)              the view bound to one instance (`Here`): the calls the panel's bound object has
                                      -- agents, events, tools, notices, docs -- and the backend's panels.*, each
                                      `<part>.<what>(...)` as definition.CALLS names it, its parameters in order
    galaxia.instances.list()          the app's open instances, in every group
    galaxia.data.folder()             its own folder: <home>/apps/<name>/data
    galaxia.has("agents.interrupt")   whether the dashboard serves that call (its hello's list)
    galaxia.app, galaxia.protocol     its name; the protocol version the dashboard speaks

A call blocks until it is answered; its failure raises `Refused`, `NotFound`, `Gone`, `Invalid` (errors.py), or a
GalaxiaError of another kind. A call answered by a stream (definition's `stream`: agents.states, events.subscribe,
docs.open) returns a `Stream`: iterate it, `close()` it when done.

The handlers, each mapped to one of definition.HANDLERS (REGISTERED), each called in a thread of its own:

    galaxia.tools.handle(name, fn)          fn(here, args, caller) -> a ToolResult, or text, or JSON  ("tool")
    galaxia.agents.on_attached(fn)          fn(here, channel)                                         ("attached")
    galaxia.agents.on_detached(fn)          fn(here, channel)                                         ("detached")
    galaxia.edits.guard(fn)                 fn(here, path, caller) -> why not, or None               ("guard")
    galaxia.schedules.on(name, fn)          fn(due) -> seconds until a retry, or None                 ("scheduled")
    galaxia.instances.on_open(fn)           fn(here, args) -> {title?, data?} or None                 ("open")
    galaxia.instances.on_close(fn)          fn(here)                                                  ("close")
    galaxia.instances.on_sleep(fn)          fn(here)                                                  ("sleep")
    galaxia.instances.on_folded(fn)         fn(here, was, title)                                      ("folded")
    galaxia.requests.handle(fn)             fn(here or None, Request) -> a Response (or text, JSON,
                                            bytes); Response.events / Response.chunks: a stream;
                                            Response.file_at: a file the dashboard serves, ranges too  ("request")
    galaxia.native.on_link(fn)              fn(link) -> what takes each message (text; None: the end)
                                            from the desktop app, or None to decline it               ("native")
    galaxia.takes_over(fn)                  fn(instance) -> how much it wants an instance of an app
                                            its manifest `replaces`                                   ("takes_over")

Requests arriving before `start` has returned wait for it. A handler that raises a GalaxiaError answers with it (a tool's
reaches its agent as an error result); any other exception too, as an error of kind "error", its traceback in the
app's log (stderr).

`run` holds the app's clock behind the computer's when CLOCK_ENV says by how much (a test harness's fixed clock). It
keeps the protocol's stdout to itself: once it has the real one, file descriptor 1 is the log (stderr), and
`sys.stdout` with it, so a stray print -- the app's, a library's, a child process's -- lands in the log rather than in
the protocol. Its stdin is the protocol's alone too (fd 0 is then /dev/null). Standard library only."""

import inspect
import json
import os
import queue
import sys
import threading
import traceback
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Union

from . import definition
from .errors import GalaxiaError, Gone, Invalid, NotFound, Refused
from .protocol import APP, VERSION, Connection, Incoming, Stream, Streamed, refusal

__version__ = "0.1.0"
LIBRARY = f"galaxia_app {__version__}"
#: The calls of the unbound object: what is the app's, not one instance's.
UNBOUND = ("instances.list", "data.folder")
#: Each registration on the object, and the handler of definition.HANDLERS it is.
REGISTERED = {
    "tools.handle": "tool", "agents.on_attached": "attached", "agents.on_detached": "detached",
    "edits.guard": "guard", "schedules.on": "scheduled", "instances.on_open": "open", "instances.on_close": "close",
    "instances.on_sleep": "sleep", "instances.on_folded": "folded", "requests.handle": "request",
    "native.on_link": "native", "takes_over": "takes_over",
}
NAME_ENV = "GALAXIA_APP"          # the app's name, which the dashboard starts it with
#: Seconds the app's clock is behind the computer's: a test harness's fixed clock (application_layer.testing.serve,
#: whose dashboard runs at its test home's time), which an app's process started by that dashboard keeps too.
CLOCK_ENV = "GALAXIA_CLOCK_BEHIND"


# ---------------------------------------------------------------- what handlers are given and answer


@dataclass(frozen=True)
class Instance:
    """One opened copy of the app: `id` the dashboard's, `gatherer` its group, `folder` what it works on (an app with
    one per folder); `title` and `data` the app's own (what `on_open` sets); `name` what the user called it."""
    id: str
    app: str = ""
    gatherer: str = ""
    folder: Optional[str] = None
    title: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    name: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Any) -> "Instance":
        if isinstance(d, Instance):
            return d
        if not isinstance(d, dict) or not isinstance(d.get("id"), str):
            raise Invalid(f"not an instance: {str(d)[:120]}")
        return cls(id=d["id"], app=str(d.get("app") or ""), gatherer=str(d.get("gatherer") or ""),
                   folder=d.get("folder"), title=str(d.get("title") or ""), data=dict(d.get("data") or {}),
                   name=str(d.get("name") or ""))


@dataclass(frozen=True)
class Caller:
    """Who made a tool call: an agent, by its channel (its group, harness, the folder it works in); or the user, from
    the app's panel (`channel` None)."""
    channel: Optional[str] = None
    gatherer: Optional[str] = None
    harness: Optional[str] = None
    folder: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Any) -> "Caller":
        d = d if isinstance(d, dict) else {}
        return cls(channel=d.get("channel"), gatherer=d.get("gatherer"), harness=d.get("harness"),
                   folder=d.get("folder"))


@dataclass
class ToolResult:
    """A tool call's answer, as MCP's `tools/call` gives one: content items, and whether the agent should read it as
    an error."""
    content: List[dict]
    is_error: bool = False

    @classmethod
    def text(cls, text: str) -> "ToolResult":
        return cls([{"type": "text", "text": text}])

    @classmethod
    def error(cls, text: str) -> "ToolResult":
        return cls([{"type": "text", "text": text}], is_error=True)

    @classmethod
    def json(cls, value: Any) -> "ToolResult":
        return cls([{"type": "text", "text": json.dumps(value, ensure_ascii=False, indent=1)}])

    @classmethod
    def image(cls, data: bytes, mime_type: str = "image/png") -> "ToolResult":
        import base64                                   # MCP's own form: base64 in the content
        return cls([{"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": mime_type}])

    @classmethod
    def of(cls, got: Any) -> "ToolResult":
        """What a tool handler returned, as a result: a ToolResult; MCP's {content, isError}; text; None ("done");
        anything else JSON."""
        if isinstance(got, ToolResult):
            return got
        if isinstance(got, dict) and isinstance(got.get("content"), list):
            return cls(list(got["content"]), bool(got.get("isError", False)))
        if isinstance(got, str):
            return cls.text(got)
        if got is None:
            return cls.text("done")
        return cls.json(got)

    def to_dict(self) -> dict:
        return {"content": self.content, "isError": self.is_error}


@dataclass
class Request:
    """A request its panel made of the backend (/api/<path> on the app's origin): `query` holds the dashboard's own
    `_here` -- "1" when the page asking is on the dashboard's machine."""
    method: str
    path: str
    query: Dict[str, str] = field(default_factory=dict)
    body: bytes = b""

    def json(self) -> Any:
        return json.loads(self.body or b"null")

    def text(self) -> str:
        return (self.body or b"").decode("utf-8", "replace")


@dataclass
class Response:
    """The answer to a panel's request: a status, a body, headers -- or a stream (`events`: server-sent events, each
    item (name, JSON value); `chunks`: a body sent as each piece of bytes comes, a screen's frames say), relayed to the
    panel as it comes -- or a file on disk (`file_at`), which the dashboard serves itself, in the ranges asked for."""
    status: int = 200
    body: bytes = b""
    headers: Dict[str, str] = field(default_factory=dict)
    stream: Optional[Iterable[Any]] = None
    file: Optional[Dict[str, Any]] = None      # file_at's: {path, type, name, download, root}; the dashboard's real path

    @classmethod
    def json(cls, value: Any, status: int = 200) -> "Response":
        return cls(status, json.dumps(value).encode(), {"Content-Type": "application/json"})

    @classmethod
    def text(cls, text: str, status: int = 200, media_type: str = "text/plain; charset=utf-8") -> "Response":
        return cls(status, text.encode("utf-8"), {"Content-Type": media_type})

    @classmethod
    def events(cls, items: Iterable[Any], headers: Optional[Dict[str, str]] = None) -> "Response":
        """Server-sent events, each item (name, value) or {"event", "data"}, until the items end."""
        return cls(200, b"", {"Content-Type": "text/event-stream", **(headers or {})}, items)

    @classmethod
    def chunks(cls, items: Iterable[bytes], media_type: str = "application/octet-stream", status: int = 200,
               headers: Optional[Dict[str, str]] = None) -> "Response":
        """A body sent piece by piece, each item bytes, until the items end."""
        return cls(status, b"", {"Content-Type": media_type, **(headers or {})}, items)

    @classmethod
    def file_at(cls, path: str, media_type: str = "", filename: str = "", download: bool = False,
                headers: Optional[Dict[str, str]] = None, root: Optional[str] = None) -> "Response":
        """The file at `path` (absolute), served by the dashboard from disk -- in the ranges the page asks for (a video it
        seeks in, a large PDF), never through the app's stdout -- as `media_type` (guessed from its name when not
        given), inline, or (`download`) to be saved as `filename`. The dashboard serves only a regular file under the
        folders the app may serve: its data folder (`galaxia.data.folder()`), the instance's folder, the app's own
        folder; or, for an app asking `docs`, one under `root` (absolute), as the shared files reach it. Any other is
        refused (403); none there, 404. Protocol 1.1."""
        return cls(200, b"", dict(headers or {}), None, {"path": str(path), "type": media_type or "",
                                                         "name": filename or "", "download": bool(download),
                                                         **({"root": str(root)} if root else {})})

    @classmethod
    def of(cls, got: Any) -> "Response":
        """What a request handler returned, as a response: a Response; text; bytes; None (404); anything else JSON."""
        if isinstance(got, Response):
            return got
        if got is None:
            return cls(404, b"not found")
        if isinstance(got, str):
            return cls.text(got)
        if isinstance(got, (bytes, bytearray)):
            return cls(200, bytes(got), {"Content-Type": "application/octet-stream"})
        return cls.json(got)

    def is_events(self) -> bool:
        return any(k.lower() == "content-type" and v.split(";")[0].strip() == "text/event-stream"
                   for k, v in self.headers.items())


class Link:
    """The desktop app's link, given to `native.on_link`'s handler: `send(text)` a message to it (CDP, JSON text);
    `close()` the link ended from the app's side."""

    def __init__(self) -> None:
        self._out: "queue.Queue" = queue.Queue()
        self.closed = threading.Event()

    def send(self, text: str) -> None:
        if self.closed.is_set():
            raise Gone("the desktop app's link is closed")
        self._out.put(text)

    def close(self) -> None:
        if not self.closed.is_set():
            self.closed.set()
            self._out.put(None)

    def _items(self):
        while True:
            got = self._out.get()
            if got is None:
                return
            yield got


class App:
    """An app's backend: `start(galaxia)` registers its handlers on the object (called once, before any is used);
    `stop()` lets go of what it holds as its process ends."""

    galaxia: Optional["Galaxia"] = None

    def start(self, galaxia: "Galaxia") -> None:
        self.galaxia = galaxia

    def stop(self) -> None:
        pass


# ---------------------------------------------------------------- the object


def _signature(call: definition.Call) -> inspect.Signature:
    params = []
    for raw in call.params:
        name = raw.rstrip("?")
        params.append(inspect.Parameter(name, inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                        default=None if raw.endswith("?") else inspect.Parameter.empty))
    return inspect.Signature(params)


def _method(session: "Session", call: definition.Call, instance: Optional[Instance]) -> Callable[..., Any]:
    """`call` as a method: its parameters in definition's order, bound to `instance` (None: the app's own)."""
    sig = _signature(call)
    part, what = call.name.split(".", 1)

    def method(*args: Any, **kwargs: Any) -> Any:
        try:
            bound = sig.bind(*args, **kwargs)
        except TypeError as exc:
            raise Invalid(f"{call.name}: {exc}") from None
        given = {k: v for k, v in bound.arguments.items() if v is not None}
        if instance is not None:
            given["instance"] = {"id": instance.id, "gatherer": instance.gatherer}
        return session.call(call.name, given)
    method.__name__, method.__qualname__ = what, f"{part}.{what}"
    method.__doc__ = call.doc or call.name
    method.__signature__ = sig                        # what help() shows
    return method


class _Part:
    """One part of the object ("agents", "events", ...): its calls, each a method named for what follows the dot."""

    def __init__(self, session: "Session", part: str, instance: Optional[Instance]):
        self._session, self._part = session, part
        for call in definition.CALLS.values():
            p, what = call.name.split(".", 1)
            if p != part or call.where == definition.PANEL:
                continue
            if instance is None and call.name not in UNBOUND:
                setattr(self, what, _needs_instance(call))
            else:
                setattr(self, what, _method(session, call, instance))

    def _on(self, handler: str, fn: Callable, key: Optional[str] = None) -> Callable:
        if not callable(fn):
            raise Invalid(f"{handler}: a function, please")
        self._session.register(handler, fn, key)
        return fn


def _needs_instance(call: definition.Call) -> Callable[..., Any]:
    def method(*args: Any, **kwargs: Any) -> Any:
        raise Invalid(f"{call.name} is one instance's: galaxia.at(instance).{call.name}(...)")
    method.__name__, method.__doc__ = call.name.split(".", 1)[1], call.doc
    return method


class _Agents(_Part):
    def on_attached(self, fn: Callable[["Here", str], None]) -> Callable:
        """fn(here, channel): an agent attached to an instance -- tell it what it needs to know now."""
        return self._on("attached", fn)

    def on_detached(self, fn: Callable[["Here", str], None]) -> Callable:
        """fn(here, channel): an agent detached from an instance."""
        return self._on("detached", fn)


class _Tools(_Part):
    def handle(self, name: str, fn: Callable[["Here", dict, Caller], Any]) -> Callable:
        """fn(here, args, caller) answers the app's tool `name` (its own name, as its manifest says)."""
        return self._on("tool", fn, name)


class _Edits(_Part):
    def guard(self, fn: Callable[["Here", str, Caller], Optional[str]]) -> Callable:
        """fn(here, path, caller): an attached agent about to change `path` with its own tools -- why it must not
        (capability edit_guard), or None."""
        return self._on("guard", fn)


class _Schedules(_Part):
    def on(self, name: str, fn: Callable[[float], Optional[float]]) -> Callable:
        """fn(due) runs the manifest's [[schedules]] `name`, due at `due` (epoch seconds): seconds until a retry, or
        None when done."""
        return self._on("scheduled", fn, name)


class _Instances(_Part):
    def on_open(self, fn: Callable[["Here", dict], Optional[dict]]) -> Callable:
        """fn(here, args): a new instance -> {title?, data?}, what the app sets of it (None: nothing)."""
        return self._on("open", fn)

    def on_close(self, fn: Callable[["Here"], None]) -> Callable:
        return self._on("close", fn)

    def on_sleep(self, fn: Callable[["Here"], None]) -> Callable:
        """fn(here): its task closed -- the instance kept, nothing to run for it until it is used again."""
        return self._on("sleep", fn)

    def on_folded(self, fn: Callable[["Here", str, str], None]) -> Callable:
        """fn(here, was, title): the group `was` merged into the instance's -- what the app keeps per group carried."""
        return self._on("folded", fn)


class _Requests(_Part):
    def handle(self, fn: Callable[[Optional["Here"], Request], Any]) -> Callable:
        """fn(here or None, request): its panel's /api/<path> -> a Response (Response.events, Response.chunks:
        streamed to the panel as it comes)."""
        return self._on("request", fn)


class _Native(_Part):
    def on_link(self, fn: Callable[[Link], Optional[Callable[[Optional[str]], None]]]) -> Callable:
        """fn(link): the desktop app connected (capability native_view) -> what takes each message from it (None:
        the link ended), or None to decline it."""
        return self._on("native", fn)


_PARTS = {"agents": _Agents, "tools": _Tools, "edits": _Edits, "schedules": _Schedules, "instances": _Instances,
          "requests": _Requests, "native": _Native}


class Here:
    """The object bound to one instance (`galaxia.at(instance)`): `instance`, and each call of definition.CALLS for it
    (`here.agents.send(channel, text)`, `here.events.insert(events)`, `here.panels.tell(message)`, ...)."""

    def __init__(self, session: "Session", instance: Instance):
        self.instance = instance
        self.galaxia = session.galaxia
        for part in sorted({c.name.split(".", 1)[0] for c in definition.CALLS.values()
                            if c.where != definition.PANEL}):
            setattr(self, part, _Part(session, part, instance))

    def __repr__(self) -> str:
        return f"<galaxia.at({self.instance.id})>"


class Galaxia:
    """The `galaxia` object an app's backend is given (module doc)."""

    def __init__(self, session: "Session"):
        self._session = session
        self.app = session.name
        self.protocol = str(session.peer.get("protocol") or "")
        self._calls = frozenset(str(c) for c in session.peer.get("calls") or ())
        for part in sorted({c.name.split(".", 1)[0] for c in definition.CALLS.values()
                            if c.where != definition.PANEL} | set(_PARTS)):
            setattr(self, part, _PARTS.get(part, _Part)(session, part, None))

    def at(self, instance: Union[Instance, dict, str]) -> Here:
        """The object bound to `instance`: an Instance, its dict, or its id (one of `instances.list()`)."""
        if isinstance(instance, str):
            got = next((i for i in self.instances.list() if i.get("id") == instance), None)
            if got is None:
                raise NotFound(f"{instance}: no open instance of {self.app}")
            instance = got
        return Here(self._session, Instance.from_dict(instance))

    def has(self, call: str) -> bool:
        """Whether the dashboard serves `call` (its hello's list): a newer call, on an older dashboard, it may not."""
        return call in self._calls

    def takes_over(self, fn: Callable[[Instance], int]) -> Callable:
        """fn(instance): an instance of an app its manifest `replaces` (that app gone) -> how much it wants it (0: not
        at all; the default, 1)."""
        self._session.register("takes_over", fn)
        return fn


# ---------------------------------------------------------------- serving the dashboard


class Session:
    """An app connected: its connection, its handlers, and the object (`galaxia`)."""

    def __init__(self, app: App, name: str):
        self.app, self.name = app, name
        self.conn: Optional[Connection] = None
        self.peer: dict = {}
        self.galaxia: Optional[Galaxia] = None
        self.handlers: Dict[str, Any] = {"tool": {}, "scheduled": {}}
        self.started = threading.Event()
        self.failed: Optional[BaseException] = None
        self.timeout: Optional[float] = None             # how long a call waits for its answer (None: as long as it
                                                         # takes; the connection's end fails it)

    def register(self, handler: str, fn: Callable, key: Optional[str] = None) -> None:
        if key is None:
            self.handlers[handler] = fn
        else:
            self.handlers[handler][key] = fn

    def call(self, name: str, args: dict) -> Any:
        if self.conn is None:
            raise Gone(f"{name}: not connected")
        return self.conn.request(name, args, self.timeout)

    def at(self, d: Any) -> Here:
        return Here(self, Instance.from_dict(d))

    def serve(self, call: str, args: dict, incoming: Incoming) -> Any:
        """A handler of definition.HANDLERS, called by the dashboard (module doc)."""
        self.started.wait()
        if self.failed is not None:
            raise Gone(f"{self.name} failed to start: {self.failed}")
        h = self.handlers
        if call == "tool":
            fn = h["tool"].get(str(args.get("tool") or ""))
            if fn is None:
                raise NotFound(f"{args.get('tool')}: not a tool of {self.name}'s backend")
            got = fn(self.at(args.get("instance")), dict(args.get("args") or {}), Caller.from_dict(args.get("caller")))
            return ToolResult.of(got).to_dict()
        if call == "open":
            inst = Instance.from_dict(args.get("instance"))
            fn = h.get("open")
            got = fn(Here(self, inst), dict(args.get("args") or {})) if fn else None
            if isinstance(got, Instance):
                inst = got
            elif isinstance(got, dict):
                inst = Instance(**{**inst.to_dict(), **{k: v for k, v in got.items() if k in ("title", "data")}})
            elif got is not None:
                raise Invalid(f"open: answered {type(got).__name__}; an instance's {{title, data}}, or None")
            return inst.to_dict()
        if call in ("close", "sleep"):
            fn = h.get(call)
            if fn:
                fn(self.at(args.get("instance")))
            return None
        if call == "folded":
            fn = h.get("folded")
            if fn:
                fn(self.at(args.get("instance")), str(args.get("was") or ""), str(args.get("title") or ""))
            return None
        if call in ("attached", "detached"):
            fn = h.get(call)
            if fn:
                fn(self.at(args.get("instance")), str(args.get("channel") or ""))
            return None
        if call == "guard":
            fn = h.get("guard")
            got = fn(self.at(args.get("instance")), str(args.get("path") or ""), Caller.from_dict(args.get("caller"))) \
                if fn else None
            return str(got) if got else None
        if call == "scheduled":
            fn = h["scheduled"].get(str(args.get("schedule") or ""))
            if fn is None:
                return None
            got = fn(float(args.get("due") or 0))
            return float(got) if isinstance(got, (int, float)) and not isinstance(got, bool) else None
        if call == "takes_over":
            fn = h.get("takes_over")
            return int(fn(Instance.from_dict(args.get("instance"))) or 0) if fn else 1
        if call == "request":
            return self._request(args)
        if call == "native":
            return self._native(incoming)
        raise NotFound(f"{call}: not a handler of {self.name}'s")

    def _request(self, args: dict) -> Any:
        fn = self.handlers.get("request")
        here = self.at(args["instance"]) if args.get("instance") else None
        body = args.get("body") or b""
        req = Request(str(args.get("method") or "GET"), str(args.get("path") or ""),
                      {str(k): str(v) for k, v in (args.get("query") or {}).items()},
                      body if isinstance(body, bytes) else str(body).encode("utf-8"))
        r = Response.of(fn(here, req)) if fn else Response(404, b"not found")
        if r.file is not None:                    # the dashboard serves it from disk (Response.file_at)
            return {"status": int(r.status), "headers": dict(r.headers), "file": dict(r.file)}
        if r.stream is None:
            return {"status": int(r.status), "headers": dict(r.headers), "body": bytes(r.body or b"")}
        events = r.is_events()

        def items():
            yield {"status": int(r.status), "headers": dict(r.headers)}          # its head, first
            for item in r.stream:
                if not events:
                    yield bytes(item)
                elif isinstance(item, dict):
                    yield {"event": str(item.get("event") or "message"), "data": item.get("data")}
                else:
                    name, value = item
                    yield {"event": str(name), "data": value}
        return Streamed(items(), cancel=getattr(r.stream, "close", None))

    def _native(self, incoming: Incoming) -> Any:
        fn = self.handlers.get("native")
        if fn is None:
            raise NotFound(f"{self.name} takes no native link")
        link = Link()
        take = fn(link)
        if take is None:
            raise Refused(f"{self.name} declined the native link")

        def taking():
            try:
                for text in incoming.upstream():
                    take(text)
            finally:
                try:
                    take(None)
                finally:
                    link.close()
        threading.Thread(target=taking, name=f"galaxia-{self.name}-native", daemon=True).start()
        return Streamed(link._items(), cancel=link.close)


def connect(app: App, reader: Any, writer: Any, name: str) -> Session:
    """`app` connected to Galaxia over `reader` and `writer` (binary file objects): the hellos, its handlers
    registered by `app.start(galaxia)`, then its requests served. Refused: the protocol versions don't match (the
    reason said)."""
    s = Session(app, name)
    conn = Connection(reader, writer, APP, serve=s.serve, name=name)
    s.conn = conn
    s.peer = conn.exchange({"protocol": VERSION, "app": name, "library": LIBRARY}, first=True,
                           check=lambda theirs: refusal(VERSION, theirs.get("protocol"), "Galaxia", name))
    conn.start()
    s.galaxia = Galaxia(s)
    app.galaxia = s.galaxia
    try:
        app.start(s.galaxia)
    except BaseException as exc:
        s.failed = exc
        traceback.print_exc(file=sys.stderr)
        s.started.set()
        conn.close()
        raise
    s.started.set()
    return s


def app_name(default: str = "") -> str:
    """The app's name: what the dashboard started it with, else its manifest's (app.toml where it runs), else
    `default`."""
    if os.environ.get(NAME_ENV):
        return os.environ[NAME_ENV]
    try:
        from .manifest import load
        return load(os.getcwd()).name
    except Exception:  # noqa: BLE001 - none there: the default
        return default


_STDIO: Optional[tuple] = None
_HELD = False


def held_clock() -> None:
    """time.time held behind the computer's clock by CLOCK_ENV's seconds, when it says some: a test harness's dashboard
    on its fixed clock starts its apps' processes so, and each then reads the same time as it. Once; before the app's
    module is imported (`python -m galaxia_app.run` does it first), so a default taken from time.time is the held
    one too."""
    global _HELD
    behind = os.environ.get(CLOCK_ENV)
    if _HELD or not behind:
        return
    import time
    real, shift = time.time, float(behind)
    time.time = lambda: real() - shift
    _HELD = True


def take_stdio() -> tuple:
    """The process's real stdin and stdout, the protocol's from now on -> (reader, writer); fd 1 (and `sys.stdout`) the
    log, fd 0 /dev/null. Once: taken again, the same pair. `python -m galaxia_app.run` takes them before it imports the
    app's module, so what that prints as it is imported is the log's too."""
    global _STDIO
    if _STDIO is None:
        sys.stdout.flush()
        out_fd, in_fd = os.dup(1), os.dup(0)
        os.dup2(2, 1)                                # fd 1 the log from now on: nothing printed reaches the protocol
        null = os.open(os.devnull, os.O_RDONLY)
        os.dup2(null, 0)
        os.close(null)
        sys.stdout = sys.stderr
        _STDIO = (os.fdopen(in_fd, "rb"), os.fdopen(out_fd, "wb"))
    return _STDIO


def run(app: Union[App, type], name: Optional[str] = None) -> None:
    """`app` (an App, or its class) run as an app's process: its stdin and stdout the protocol's, its log stderr
    (module doc); it returns as its process should end -- the dashboard gone, or the protocols' majors differing (said
    on stderr, exit status 3) -- `app.stop()` called first."""
    reader, writer = take_stdio()
    held_clock()
    obj = app() if isinstance(app, type) else app
    label = name or app_name(type(obj).__name__.lower())
    try:
        session = connect(obj, reader, writer, label)
    except Refused as exc:
        print(f"{label}: {exc}", file=sys.stderr, flush=True)
        sys.exit(3)
    except GalaxiaError as exc:
        print(f"{label}: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
    except BaseException:
        sys.exit(1)
    session.conn.wait()
    try:
        obj.stop()
    finally:
        sys.stderr.flush()


__all__ = ["App", "Galaxia", "Here", "Instance", "Caller", "ToolResult", "Request", "Response", "Link", "Session",
           "Stream", "connect", "run", "take_stdio", "held_clock", "app_name", "CLOCK_ENV", "UNBOUND", "REGISTERED",
           "LIBRARY", "__version__"]
