"""An app's backend, written with the `galaxia` object (definition.py): a plain program that connects, registers its
handlers on the object, and runs -- over its stdin and stdout (protocol.py), as the dashboard starts it.

    from galaxia_app import connect

    def setup(galaxia):                               # what a test gives FakeGalaxia too
        @galaxia.tools.handle("add")
        def add(here, args, caller):                  # here: galaxia.at(the instance the call is on)
            here.events.insert([{"type": "notepad.added", "payload": {"text": args["text"]}}])
            here.panels.tell({"said": "kept"})
            return "kept"

    if __name__ == "__main__":
        galaxia = connect()                           # the hello; the same object for every later connect()
        setup(galaxia)
        galaxia.run()                                 # served until the dashboard closes the connection
        ...                                           # (what follows: its cleanup)

Its manifest's command runs it: `["python", "-m", "notepad.backend"]`. A process the dashboard starts is marked
(NAME_ENV); importing galaxia_app in it takes the protocol's stdin and stdout at once (`take_stdio`), so a print -- even
as a module is imported -- lands in the log; its children inherit neither the pipes nor the mark. `connect()` in a
process the dashboard did not start raises, saying so (test it with galaxia_app.testing's FakeGalaxia).

DEPRECATED, until the apps written so have moved: an `App` subclass, its `start(galaxia)` registering, run by
`run(App)` or `python -m galaxia_app.run module:Class`, its `stop()` called as the process ends.

The object (`Galaxia`: `connect()`'s, or the one given to `App.start`), each part a class of calls.py's -- generated
from the definition, each call a typed method -- and of parts.py's (its registrations, and the library's own calls):

    galaxia.at(instance)              the view bound to one instance (`Here`): the calls the panel's bound object has
                                      -- agents, events, tools, notices, docs, settings -- and the backend's panels.*,
                                      each `<part>.<what>(...)` as definition.CALLS names it, its parameters in order;
                                      and here.agents.tell(text, channel?) (a context_stream to its agents), and
                                      here.events.on(types, fn) (fn(here, event) for each as it comes)
    galaxia.instances.list()          the app's open instances, in every group
    galaxia.data.folder()             its own folder: <home>/apps/<name>/data; data.home() the home's (1.2)
    galaxia.settings.get()            its [[settings]], as the user set them (1.2)
    galaxia.events.on(types, fn)      fn(here, event) for each event of each open instance, as it comes (1.2)
    galaxia.has("agents.interrupt")   whether the dashboard serves that call (its hello's list)
    galaxia.app, galaxia.label, galaxia.protocol     its name and label; the protocol version the dashboard speaks
    galaxia.run()                     its handlers served until the dashboard closes the connection

A call blocks until it is answered; its failure raises `Refused`, `NotFound`, `Gone`, `Invalid` (errors.py), or a
GalaxiaError of another kind. A call answered by a stream (definition's `stream`: agents.states, events.subscribe,
docs.open) returns a `Stream`: iterate it, `close()` it when done.

The handlers, each mapped to one of definition.HANDLERS (REGISTERED), each called in a thread of its own -- each
registration also a decorator, giving back the function (`@galaxia.tools.handle("add")`, `@galaxia.agents.on_attached`,
`@galaxia.requests.get("count")`):

    galaxia.tools.handle(name, fn)          fn(here, args, caller) -> a ToolResult, or text, or JSON  ("tool")
    galaxia.agents.on_attached(fn)          fn(here, channel)                                         ("attached")
    galaxia.agents.on_detached(fn)          fn(here, channel)                                         ("detached")
    galaxia.edits.guard(fn)                 fn(here, path, caller) -> why not, or None               ("guard")
    galaxia.schedules.on(name, fn)          fn(due) -> seconds until a retry, or None                 ("scheduled")
    galaxia.instances.on_open(fn)           fn(here, args) -> {title?, data?} or None                 ("open")
    galaxia.instances.on_close(fn)          fn(here)                                                  ("close")
    galaxia.instances.on_sleep(fn)          fn(here)                                                  ("sleep")
    galaxia.instances.on_folded(fn)         fn(here, was, title)                                      ("folded")
    galaxia.requests.get(path, fn)          fn(here, query, **values) -> JSON, or a Response; .post(path, fn):
                                            fn(here, body, **values) (raw=True: the body's bytes); .route(method,
                                            path, fn): "notes/<n>" a segment, "<rest...>" the rest; GalaxiaErrors
                                            answered by kind                                          ("request")
    galaxia.requests.handle(fn)             fn(here or None, Request) -> a Response (or text, JSON,
                                            bytes), for what no route takes; Response.events / .chunks /
                                            .stream (frames): a stream; Response.file_at: a file the
                                            dashboard serves, ranges too                              ("request")
    galaxia.panels.on_open(fn)              fn(here, panel): a panel of the instance connected        ("panel_opened")
    galaxia.panels.on_close(fn)             fn(here, panel): that panel gone                           ("panel_closed")
    galaxia.settings.on_change(fn)          fn(settings): the user changed its settings               ("settings_changed")
    galaxia.native.on_link(fn)              fn(link) -> what takes each message (text; None: the end)
                                            from the desktop app, or None to decline it               ("native")
    galaxia.takes_over(fn)                  fn(instance) -> how much it wants an instance of an app
                                            its manifest `replaces`                                   ("takes_over")

A handler's call arriving before `galaxia.run()` (an App's: before its `start` has returned) waits for it: what the
program registers first is all there. A handler that raises a GalaxiaError answers with it (a tool's reaches its agent
as an error result); any other exception too, as an error of kind "error", its traceback in the app's log (stderr).

`connect()` holds the app's clock behind the computer's when CLOCK_ENV says by how much (a test harness's fixed clock).
The protocol's stdout is its own: once it has the real one, file descriptor 1 is the log (stderr), and `sys.stdout`
with it, so a stray print -- the app's, a library's, a child process's -- lands in the log rather than in the protocol.
Its stdin is the protocol's alone too (fd 0 is then /dev/null). Standard library only."""

import json
import os
import queue
import sys
import threading
import traceback
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Union, overload

from . import calls, definition, frames, parts
from .errors import GalaxiaError, Gone, Invalid, NotFound, Refused
from .protocol import APP, VERSION, Connection, Incoming, Stream, Streamed, refusal

__version__ = "0.1.0"
LIBRARY = f"galaxia_app {__version__}"
#: The calls of the unbound object: what is the app's, not one instance's (calls.py's, from the definition).
UNBOUND = calls.UNBOUND
#: Each registration on the object, and the handler of definition.HANDLERS it is.
REGISTERED = {
    "tools.handle": "tool", "agents.on_attached": "attached", "agents.on_detached": "detached",
    "edits.guard": "guard", "schedules.on": "scheduled", "instances.on_open": "open", "instances.on_close": "close",
    "instances.on_sleep": "sleep", "instances.on_folded": "folded", "requests.handle": "request",
    "native.on_link": "native", "takes_over": "takes_over", "panels.on_open": "panel_opened",
    "panels.on_close": "panel_closed", "settings.on_change": "settings_changed",
}
#: A route's failure, by its kind, as the status the panel's request is answered with ({"error": kind, "message"}).
STATUS = {"invalid": 400, "refused": 403, "not_found": 404, "busy": 409}
#: What the dashboard puts in a request's query itself, left out of what a GET route is given.
HOST_QUERY = ("_here", "_panel", "gatherer", "instance")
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
    the app's panel (`channel` None) -- `panel` (1.2) that panel's id, as panels.on_open gave it, where it says."""
    channel: Optional[str] = None
    gatherer: Optional[str] = None
    harness: Optional[str] = None
    folder: Optional[str] = None
    panel: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        if d.get("panel") is None:
            d.pop("panel", None)                  # (a caller from no panel says nothing of one, as before 1.2)
        return d

    @classmethod
    def from_dict(cls, d: Any) -> "Caller":
        d = d if isinstance(d, dict) else {}
        return cls(channel=d.get("channel"), gatherer=d.get("gatherer"), harness=d.get("harness"),
                   folder=d.get("folder"), panel=d.get("panel"))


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
    `_here` -- "1" when the page asking is on the dashboard's machine; `panel` (1.2), the panel that asked, its id as
    panels.on_open gave it (None: a request that names none -- a URL in an <img>, a link)."""
    method: str
    path: str
    query: Dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    panel: Optional[str] = None

    def json(self) -> Any:
        return json.loads(self.body or b"null")

    def text(self) -> str:
        return (self.body or b"").decode("utf-8", "replace")


class _StreamOrItems:
    """`Response.stream`: on the class, the factory of a response that is a stream of frames (`Response.stream(items)`,
    1.2); on a response, its items when it is streamed (any kind: events, chunks, frames), else None."""

    @overload
    def __get__(self, obj: None, cls: type) -> Callable[..., "Response"]: ...

    @overload
    def __get__(self, obj: "Response", cls: type) -> Optional[Iterable[Any]]: ...

    def __get__(self, obj: Any, cls: Any = None) -> Any:
        if obj is None:
            return _frames_of.__get__(cls, type(cls))
        return obj.__dict__.get("_stream")

    def __set__(self, obj: "Response", value: Optional[Iterable[Any]]) -> None:
        obj.__dict__["_stream"] = value


def _frames_of(cls: type, items: Iterable[Any], status: int = 200,
               headers: Optional[Dict[str, str]] = None) -> "Response":
    """A stream of frames to the panel (its `galaxia.stream(path)`), until the items end: each item (head, data) -- a
    JSON object and bytes, or None -- or a head alone. The platform frames them (frames.py); the panel reads each
    {head, data} as it comes, over a connection of its own (never its panel's calls'). Protocol 1.2."""
    return cls(status, b"", {"Content-Type": definition.FRAMES, **(headers or {})}, items)


class _JsonOrParsed:
    """`Response.json`: on the class, the factory of a JSON answer (`Response.json(value, status)`); on a response, its
    body read as JSON (`fake.request(...).json()`, as a test reads one)."""

    def __get__(self, obj: Any, cls: Any = None) -> Any:
        if obj is None:
            return _json_of.__get__(cls, type(cls))
        return lambda: json.loads(obj.body or b"null")


def _json_of(cls: type, value: Any, status: int = 200) -> "Response":
    """`value` as JSON, its status `status`."""
    return cls(status, json.dumps(value).encode(), {"Content-Type": "application/json"})


class Response:
    """The answer to a panel's request: a status, a body, headers -- or a stream (`events`: server-sent events, each
    item (name, JSON value); `chunks`: a body sent as each piece of bytes comes, a screen's frames say; `stream`
    (1.2): frames, each {head, data}), relayed to the panel as it comes -- or a file on disk (`file_at`), which the
    dashboard serves itself, in the ranges asked for."""

    stream = _StreamOrItems()

    def __init__(self, status: int = 200, body: bytes = b"", headers: Optional[Dict[str, str]] = None,
                 stream: Optional[Iterable[Any]] = None, file: Optional[Dict[str, Any]] = None):
        self.status, self.body, self.headers = status, body, dict(headers or {})
        self.stream = stream
        self.file = file                        # file_at's: {path, type, name, download, root}

    def __repr__(self) -> str:
        return f"<Response {self.status} {self.headers.get('Content-Type', '')}>"

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, Response) and (self.status, self.body, self.headers, self.stream, self.file) == \
            (other.status, other.body, other.headers, other.stream, other.file)

    json = _JsonOrParsed()

    @classmethod
    def text(cls, text: str, status: int = 200, media_type: str = "text/plain; charset=utf-8") -> "Response":
        return cls(status, text.encode("utf-8"), {"Content-Type": media_type})

    @classmethod
    def error(cls, kind: str, message: str, status: Optional[int] = None) -> "Response":
        """A refusal as a route answers one: {"error": kind, "message"}, its status by kind (STATUS; else 500)."""
        return cls.json({"error": kind, "message": message}, status or STATUS.get(kind, 500))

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

    def _kind(self) -> str:
        return next((v.split(";")[0].strip() for k, v in self.headers.items() if k.lower() == "content-type"), "")

    def is_events(self) -> bool:
        return self._kind() == "text/event-stream"

    def is_frames(self) -> bool:
        """Whether it is a stream of frames (Response.stream)."""
        return self._kind() == definition.FRAMES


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
    """DEPRECATED (a plain program: `connect()`, `galaxia.run()`): an app's backend as a class -- `start(galaxia)`
    registers its handlers on the object (called once, before any is used); `stop()` lets go of what it holds as its
    process ends. Kept, and run as it was (`run`, `python -m galaxia_app.run module:Class`), until the apps written so
    have moved."""

    galaxia: Optional["Galaxia"] = None

    def start(self, galaxia: "Galaxia") -> None:
        self.galaxia = galaxia

    def stop(self) -> None:
        pass


# ---------------------------------------------------------------- the object


class Here(calls.HereParts):
    """The object bound to one instance (`galaxia.at(instance)`): `instance`, and each call of definition.CALLS for it
    (`here.agents.send(channel, text)`, `here.events.insert(events)`, `here.panels.tell(message)`, ...) -- calls.py's
    Here<Part> classes -- and the library's own: `here.agents.tell(text)`, `here.events.on(types, fn)`."""

    def __init__(self, session: "Session", instance: Instance):
        self.instance = instance
        self.galaxia = session.galaxia
        self._make_parts(session, instance)

    def __repr__(self) -> str:
        return f"<galaxia.at({self.instance.id})>"


class Galaxia(calls.GalaxiaParts):
    """The `galaxia` object an app's backend is given (module doc): calls.py's Galaxia<Part> classes -- the app's own
    calls and the handlers it registers -- and `at`, `has`, `takes_over`."""

    def __init__(self, session: "Session"):
        self._session = session
        self.app = session.name
        self.label = session.label
        self.protocol = str(session.peer.get("protocol") or "")
        self._calls = frozenset(str(c) for c in session.peer.get("calls") or ())
        self._make_parts(session, None)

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
        at all; the default, 1). A decorator too."""
        self._session.register("takes_over", fn)
        return fn

    def run(self) -> None:
        """Its handlers served -- those it registered; a call that came before now, waiting for it, answered first --
        until the dashboard closes the connection (or the dashboard goes): then it returns, and what follows it in the
        program is its cleanup."""
        s = self._session
        s.started.set()
        if s.conn is not None:
            s.conn.wait()
        with s.lock:
            followers, each = list(s.followers), list(s.each)
        for f in (*followers, *each):
            f.close()


# ---------------------------------------------------------------- serving the dashboard


class Session:
    """An app connected: its connection, its handlers, and the object (`galaxia`)."""

    def __init__(self, app: App, name: str):
        self.app, self.name = app, name
        self.label = name
        self.conn: Optional[Connection] = None
        self.peer: dict = {}
        self.galaxia: Optional[Galaxia] = None
        self.handlers: Dict[str, Any] = {"tool": {}, "scheduled": {}}
        self.routes: List[parts.Route] = []                  # requests.route's, in the order registered
        self.followers: List[parts.Follower] = []            # events.on's, each one instance's
        self.each: List[parts.Each] = []                     # galaxia.events.on's: each open instance followed
        self.lock = threading.RLock()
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

    def up(self) -> bool:
        """Whether its connection to the dashboard is up."""
        return self.conn is not None and not self.conn.closed.is_set()

    def at(self, d: Any) -> Here:
        here = Here(self, Instance.from_dict(d))
        self._seen(here.instance)
        return here

    def _seen(self, instance: Instance) -> None:
        """An instance the app learnt of (a handler's call named it): followed by each `galaxia.events.on`."""
        with self.lock:
            each = list(self.each)
        for e in each:
            e.seen(instance)

    def _gone(self, instance_id: str) -> None:
        """An instance closed: nothing of it followed any more."""
        with self.lock:
            fs = [f for f in self.followers if f.instance.id == instance_id]
            each = list(self.each)
        for f in fs:
            f.close()
        for e in each:
            e.gone(instance_id)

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
            if self.each:                                               # followed once the dashboard keeps it
                later = threading.Timer(0.2, self._seen, args=(inst,))
                later.daemon = True
                later.start()
            return inst.to_dict()
        if call in ("close", "sleep"):
            fn = h.get(call)
            try:
                if fn:
                    fn(Here(self, Instance.from_dict(args.get("instance"))))
            finally:
                if call == "close":
                    self._gone(str((args.get("instance") or {}).get("id") or ""))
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
        if call in ("panel_opened", "panel_closed"):
            fn = h.get(call)
            here = self.at(args.get("instance"))
            if fn:
                fn(here, str(args.get("panel") or ""))
            return None
        if call == "settings_changed":
            fn = h.get("settings_changed")
            if fn:
                fn(dict(args.get("settings") or {}))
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
        here = self.at(args["instance"]) if args.get("instance") else None
        body = args.get("body") or b""
        panel = args.get("panel")
        req = Request(str(args.get("method") or "GET"), str(args.get("path") or ""),
                      {str(k): str(v) for k, v in (args.get("query") or {}).items()},
                      body if isinstance(body, bytes) else str(body).encode("utf-8"),
                      str(panel) if isinstance(panel, str) and panel else None)
        r = self._routed(here, req)
        if r is None:
            fn = self.handlers.get("request")
            r = Response.of(fn(here, req)) if fn else Response(404, b"not found")
        if r.file is not None:                    # the dashboard serves it from disk (Response.file_at)
            return {"status": int(r.status), "headers": dict(r.headers), "file": dict(r.file)}
        if r.stream is None:
            return {"status": int(r.status), "headers": dict(r.headers), "body": bytes(r.body or b"")}
        events, framed, stream = r.is_events(), r.is_frames(), r.stream

        def items():
            yield {"status": int(r.status), "headers": dict(r.headers)}          # its head, first
            for item in stream:
                if framed:                                                      # (raw bytes over the protocol)
                    head, data = frames.item(item)
                    yield {"head": head, "data": data}
                elif not events:
                    yield bytes(item)
                elif isinstance(item, dict):
                    yield {"event": str(item.get("event") or "message"), "data": item.get("data")}
                else:
                    name, value = item
                    yield {"event": str(name), "data": value}
        return Streamed(items(), cancel=getattr(stream, "close", None))

    def _routed(self, here: Optional[Here], req: Request) -> Optional[Response]:
        """The request answered by the route its path and method are (requests.route), if one is; None: none is."""
        with self.lock:
            routes = list(self.routes)
        found = [(r, v) for r in routes for v in [r.match(req.path)] if v is not None]
        if not found:
            return None
        route, values = next(((r, v) for r, v in found if r.method == req.method.upper()), (None, None))
        if route is None:
            if self.handlers.get("request") is not None:
                return None                       # (its other methods are the handler's)
            allowed = ", ".join(sorted({r.method for r, _ in found}))
            return Response.error("invalid", f"{req.method} {req.path}: not a method it takes ({allowed})", 405)
        if req.method.upper() in ("GET", "HEAD"):
            data: Any = {k: v for k, v in req.query.items() if k not in HOST_QUERY}
        elif route.raw:
            data = req.body
        else:
            try:
                data = json.loads(req.body) if req.body.strip() else {}
            except ValueError:
                return Response.error("invalid", f"{req.path}: its body is not JSON")
        try:
            got = route.fn(here, data, **values, **({"request": req} if route.takes_request else {}))
        except GalaxiaError as exc:
            return Response.error(exc.kind, str(exc))
        except Exception as exc:  # noqa: BLE001 - a route's bug is its request's 500, its traceback in the log
            traceback.print_exc(file=sys.stderr)
            return Response.error("error", f"{req.path}: {type(exc).__name__}: {exc}", 500)
        return got if isinstance(got, Response) else Response.json(got)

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


def _session(app: Any, reader: Any, writer: Any, name: str) -> Session:
    """A Session over `reader` and `writer`: the hellos, the object made; then, `app` an App, its `start(galaxia)`, or
    a function, `app(galaxia)` -- its handlers registered, its calls served from then on; None (`connect()`'s), its
    calls served once its program says `galaxia.run()`. Refused: the protocol versions don't match (the reason said)."""
    s = Session(app if isinstance(app, App) else None, name)
    conn = Connection(reader, writer, APP, serve=s.serve, name=name)
    s.conn = conn
    s.peer = conn.exchange({"protocol": VERSION, "app": name, "library": LIBRARY}, first=True,
                           check=lambda theirs: refusal(VERSION, theirs.get("protocol"), "Galaxia", name))
    s.label = str(s.peer.get("label") or "") or app_label(name)
    conn.start()
    s.galaxia = Galaxia(s)
    if app is None:
        return s
    try:
        if isinstance(app, App):
            app.galaxia = s.galaxia
            app.start(s.galaxia)
        else:
            app(s.galaxia)
    except BaseException as exc:
        s.failed = exc
        traceback.print_exc(file=sys.stderr)
        s.started.set()
        conn.close()
        raise
    s.started.set()
    return s


_PROCESS: Optional[Galaxia] = None
_PROCESS_LOCK = threading.Lock()


@overload
def connect() -> Galaxia: ...


@overload
def connect(app: Any, reader: Any, writer: Any, name: str) -> Session: ...


def connect(app: Any = None, reader: Any = None, writer: Any = None, name: Optional[str] = None) -> Any:
    """`connect()`: this process's `galaxia` object -- the first call says hello to the dashboard over the process's
    stdin and stdout; every later one, from any module or thread, gives the same object. Its handlers are served once
    the program says `galaxia.run()`. GalaxiaError (kind "not_started"): a process the dashboard did not start. The
    dashboard refusing it (another major): said on stderr, and the process ends (exit status 3).

    `connect(app, reader, writer, name)` (an App, or a function given the object): the Session over those -- what
    FakeGalaxia connects an app with."""
    if app is not None or reader is not None:
        return _session(app, reader, writer, str(name or ""))
    global _PROCESS
    with _PROCESS_LOCK:
        if _PROCESS is not None:
            return _PROCESS
        label = _STARTED_AS or os.environ.get(NAME_ENV) or ""
        if not label:
            raise GalaxiaError("not started by Galaxia: run it from the dashboard, or test it with galaxia_app.testing "
                               "(FakeGalaxia)", "not_started")
        reader, writer = take_stdio()
        held_clock()
        try:
            _PROCESS = _session(None, reader, writer, label).galaxia
        except Refused as exc:
            print(f"{label}: {exc}", file=sys.stderr, flush=True)
            sys.exit(3)
        except GalaxiaError as exc:
            print(f"{label}: {exc}", file=sys.stderr, flush=True)
            sys.exit(1)
        return _PROCESS


def app_name(default: str = "") -> str:
    """The app's name: what the dashboard started it with, else its manifest's (app.toml where it runs), else
    `default`."""
    if _STARTED_AS or os.environ.get(NAME_ENV):
        return _STARTED_AS or os.environ[NAME_ENV]
    try:
        from .manifest import load
        return load(os.getcwd()).name
    except Exception:  # noqa: BLE001 - none there: the default
        return default


def app_label(default: str = "") -> str:
    """The app's label: its manifest's (app.toml where it runs), else `default` (its name)."""
    try:
        from .manifest import load
        return load(os.getcwd()).label or default
    except Exception:  # noqa: BLE001 - none there: the default
        return default


_STDIO: Optional[tuple] = None
_HELD = False
_STARTED_AS: Optional[str] = None           # the name the dashboard started it with (NAME_ENV), taken with the pipes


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
    log, fd 0 /dev/null; the protocol's pipes held on descriptors its children do not inherit, and the dashboard's mark
    (NAME_ENV) taken out of its environment, which they do -- a child that imports galaxia_app is no app. Once: taken
    again, the same pair. Importing galaxia_app in a process the dashboard started takes them, so what is printed as a
    module is imported is the log's too."""
    global _STDIO, _STARTED_AS
    if _STDIO is None:
        _STARTED_AS = os.environ.pop(NAME_ENV, None) or _STARTED_AS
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
    """DEPRECATED (`connect()`, `galaxia.run()`): `app` (an App, or its class) run as an app's process: its stdin and
    stdout the protocol's, its log stderr (module doc); it returns as its process should end -- the dashboard gone, or
    the protocols' majors differing (said on stderr, exit status 3) -- `app.stop()` called first. Its object is the
    process's: `connect()` gives it too."""
    global _PROCESS
    reader, writer = take_stdio()
    held_clock()
    obj = app() if isinstance(app, type) else app
    label = name or app_name(type(obj).__name__.lower())
    try:
        session = _session(obj, reader, writer, label)
        _PROCESS = session.galaxia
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
           "Stream", "connect", "run", "take_stdio", "held_clock", "app_name", "app_label", "CLOCK_ENV", "UNBOUND",
           "REGISTERED", "STATUS", "LIBRARY", "__version__"]
