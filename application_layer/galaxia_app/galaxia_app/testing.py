"""A fake Galaxia, for an app's own unit tests: the app run in the test's process against an in-memory dashboard that
serves every call of definition.py, checks each against the app's manifest as the dashboard does (capabilities.py),
and records what the app did. The two talk over the protocol itself, through pipes, so what passes here is what goes
over an app's stdin and stdout.

    with FakeGalaxia(Notepad, folder="path/to/notepad") as fake:     # its app.toml read: what it may call
        inst = fake.open(folder="/tmp/x")                           # its `open` handler, as the dashboard opens one
        fake.attach(inst, "c1")                                     # an agent attached: its `attached` handler
        result = fake.tool(inst, "add", {"text": "hi"}, caller="c1")   # {content, isError}
        fake.request(inst, "GET", "count")                         # a Response (its stream, if it answered one;
                                                                    # its file's real path, if it served one)
        fake.rows, fake.told, fake.notices, fake.sent, fake.calls  # what it did

What it drives, each one of the app's handlers (definition.HANDLERS): open, close, sleep, folded, attach / detach,
tool, request, guard, scheduled, takes_over, native. What it records, as the app made each call:

    calls       [(call, args)]: every call, in order, its instance as its id; `refused`: those refused, and why
    rows        the events inserted, each {row_id, type, payload, text, properties, at}
    told        [(instance id, message)]: panels.tell
    notices     [{id, instance, title, text, key, show, where}]: notices.send; `cleared`: notices.clear's
    sent        [(channel, text)]: agents.send; `answered`, `interrupted`, `started` the same for theirs

What it answers is set on it: `states` (agents.state, by channel; `set_state` tells agents.states), `transcripts`
(agents.transcript: by channel, a list of {row_id, type, parts}), `actors` (agents.list(all=True)), `harnesses`
(agents.harnesses: Claude Code's alone, unless set), `panels` (panels.count, by instance id), `data` (data.folder; a
temporary folder by default). docs.* are refused unless `docs` is given: an
object with the methods definition names (listing, about, ...), called with the call's arguments.

FakeDashboard is the dashboard's side alone, for anything else that plays it: the conformance check (conformance.py)
serves an app's process with it."""

import os
import secrets
import shutil
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Tuple, Union

from . import capabilities, definition
from .app import App, Instance, Response, Session, connect
from .errors import GalaxiaError, Invalid, NotFound, Refused
from .manifest import CONTEXT_TYPES, HOST_RECORDS, Manifest, load
from .protocol import GALAXIA, VERSION, Connection, Incoming, Stream, Streamed, refusal


def hello(calls: Optional[List[str]] = None) -> dict:
    """The dashboard's hello: its protocol, and the calls it serves (every backend call of definition's, by default)."""
    served = sorted(c.name for c in definition.CALLS.values() if c.where != definition.PANEL) if calls is None else calls
    return {"protocol": VERSION, "calls": list(served)}


class FakeDashboard:
    """The dashboard's side, in memory (module doc). `manifest`: the app's, whose capabilities each call is checked
    against (None: every call allowed)."""

    def __init__(self, name: str, manifest: Optional[Manifest] = None, data: Optional[str] = None,
                 docs: Any = None, group: str = "group"):
        self.name, self.manifest, self.docs, self.group = name, manifest, docs, group
        self.conn: Optional[Connection] = None
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.instances: Dict[str, Instance] = {}
        self.attached: Dict[str, List[str]] = {}
        self.calls: List[Tuple[str, dict]] = []
        self.refused: List[Tuple[str, str]] = []
        self.rows: List[dict] = []
        self.told: List[Tuple[str, Any]] = []
        self.notices: List[dict] = []
        self.cleared: List[Tuple[str, str]] = []
        self.sent: List[Tuple[str, str]] = []
        self.answered: List[Tuple[str, str, dict]] = []
        self.interrupted: List[str] = []
        self.started: List[dict] = []
        self.states: Dict[str, dict] = {}
        self.transcripts: Dict[str, List[dict]] = {}
        self.actors: List[dict] = []
        self.harnesses: List[dict] = [{"name": "claude", "label": "Claude Code"}]
        self.panels: Dict[str, int] = {}
        self._data, self._own_data = data, data is None
        self._version = 0

    # -- the connection

    def connect(self, reader: Any, writer: Any, calls: Optional[List[str]] = None) -> Connection:
        """This dashboard answering an app over `reader` and `writer`: the hellos (the app's first), then served."""
        conn = Connection(reader, writer, GALAXIA, serve=self.serve, name=f"fake galaxia for {self.name}")
        self.conn = conn
        conn.exchange(hello(calls), first=False,
                      check=lambda theirs: refusal(VERSION, theirs.get("protocol"), str(theirs.get("app") or "the app"),
                                                   "this Galaxia"))
        return conn.start()

    def ask(self, handler: str, args: dict, timeout: Optional[float] = 30.0) -> Any:
        """One of the app's handlers called, as the dashboard calls it."""
        if self.conn is None:
            raise GalaxiaError("not connected")
        return self.conn.request(handler, args, timeout)

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
        if self._own_data and self._data:
            shutil.rmtree(self._data, ignore_errors=True)

    # -- serving the app's calls

    def serve(self, call: str, args: dict, incoming: Incoming) -> Any:
        inst = self._instance(args["instance"]) if "instance" in args else None
        attached = list(self.attached.get(inst.id, ())) if inst else []
        if call not in definition.CALLS or definition.CALLS[call].where == definition.PANEL:
            raise NotFound(f"{call}: not a call the backend makes")
        with self.lock:
            self.calls.append((call, {**{k: v for k, v in args.items() if k != "instance"},
                                      **({"instance": inst.id} if inst else {})}))
        try:
            if self.manifest is not None:
                capabilities.check(self.manifest, call, args, attached, definition.BACKEND)
            else:
                capabilities.arguments(definition.CALLS[call], args)
        except Refused as exc:
            with self.lock:
                self.refused.append((call, str(exc)))
            raise
        part, what = call.split(".", 1)
        if part == "docs":
            return self._docs(what, args)
        return getattr(self, f"_{part}_{what}")(inst, args, incoming)

    def _instance(self, d: Any) -> Instance:
        iid = d.get("id") if isinstance(d, dict) else None
        with self.lock:
            got = self.instances.get(str(iid))
        if got is None:
            raise NotFound(f"{iid}: no open instance of {self.name}")
        return got

    def _agent(self, channel: str, inst: Optional[Instance]) -> dict:
        state = self._state(channel)
        return {"channel": channel, "name": state.get("name") or channel, "avatar": None,
                "folder": inst.folder if inst else None, "status": state.get("status")}

    def _state(self, channel: str) -> dict:
        return {"status": "idle", "turn_over": True, "asking": None, "failing": None, "stopped": None,
                "name": channel, **self.states.get(channel, {})}

    def _agents_attached(self, inst, args, _):
        return list(self.attached.get(inst.id, ()))

    def _agents_list(self, inst, args, _):
        mine = [self._agent(c, inst) for c in self.attached.get(inst.id, ())]
        return mine + ([a for a in self.actors if a.get("channel") not in self.attached.get(inst.id, ())]
                       if args.get("all") else [])

    def _agents_harnesses(self, inst, args, _):
        return [dict(h) for h in self.harnesses]

    def _agents_attach(self, inst, args, _):
        self.attach(inst, str(args["channel"]))

    def _agents_detach(self, inst, args, _):
        self.detach(inst, str(args["channel"]))

    def _agents_state(self, inst, args, _):
        return self._state(str(args["channel"]))

    def _agents_states(self, inst, args, incoming):
        def channels():
            mine = list(self.attached.get(inst.id, ()))
            return mine + ([a["channel"] for a in self.actors if a.get("channel") not in mine] if args.get("all") else [])

        def items():
            seen: Dict[str, dict] = {}
            while not incoming.cancelled.is_set():
                with self.lock:
                    now = {c: self._state(c) for c in channels()}
                for c, state in now.items():
                    if seen.get(c) != state:
                        seen[c] = state
                        yield {"channel": c, "state": state}
                with self.changed:
                    self.changed.wait(0.5)
        return Streamed(items(), cancel=self._ring)

    def _agents_send(self, inst, args, _):
        with self.lock:
            self.sent.append((str(args["channel"]), str(args["text"])))
        return {"channel": args["channel"]}

    def _agents_answer(self, inst, args, _):
        with self.lock:
            self.answered.append((str(args["channel"]), str(args["call"]), dict(args["choice"])))

    def _agents_interrupt(self, inst, args, _):
        with self.lock:
            self.interrupted.append(str(args["channel"]))

    def _agents_transcript(self, inst, args, _):
        after = int(args.get("after") or 0)
        return {"items": [i for i in self.transcripts.get(str(args["channel"]), []) if int(i.get("row_id", 0)) > after]}

    def _agents_start(self, inst, args, _):
        channel = f"agent-{len(self.started) + 1}"
        with self.lock:
            self.started.append({"channel": channel, **{k: v for k, v in args.items() if k != "instance"}})
        if args.get("attach", True) is not False:
            self.attach(inst, channel)
        return channel

    def _events_read(self, inst, args, _):
        return self._rows(inst, [str(t) for t in args["types"]], int(args.get("after") or 0), args.get("channel"),
                          int(args.get("limit") or 500))

    def _rows(self, inst: Instance, types: List[str], after: int, channel: Optional[str], limit: int) -> List[dict]:
        with self.lock:
            out = []
            for r in self.rows:
                p = r["properties"]
                own = r["type"].startswith(self.name + ".") or r["type"] in HOST_RECORDS or r["type"] in CONTEXT_TYPES
                if r["type"] not in types or r["row_id"] <= after or (own and p.get("instance") != inst.id):
                    continue
                if channel is not None and p.get("channel") != channel:
                    continue
                out.append(dict(r))
            return out[:max(1, limit)]

    def _events_subscribe(self, inst, args, incoming):
        types, after = [str(t) for t in args["types"]], int(args.get("after") or 0)

        def items():
            last = after
            while not incoming.cancelled.is_set():
                for r in self._rows(inst, types, last, None, 10_000):
                    last = max(last, r["row_id"])
                    yield r
                with self.changed:
                    if not any(r["row_id"] > last for r in self.rows):
                        self.changed.wait(0.5)
        return Streamed(items(), cancel=self._ring)

    def _events_insert(self, inst, args, _):
        channel = args.get("channel")
        if channel is not None and channel not in self.attached.get(inst.id, ()):
            raise Refused(f"{channel}: not an agent attached to this instance")
        made = []
        for e in args["events"]:
            if not isinstance(e, dict) or not isinstance(e.get("type"), str) or "payload" not in e:
                raise Invalid(f"not an event: {str(e)[:120]}")
            made.append(e)
        with self.changed:
            for e in made:
                self.rows.append({"row_id": len(self.rows) + 1, "type": e["type"], "payload": e["payload"],
                                  "text": e.get("text"), "at": time.time(),
                                  "properties": {**(e.get("properties") or {}), "app": self.name,
                                                 "instance": inst.id, **({"channel": channel} if channel else {})}})
            self.changed.notify_all()

    def _tools_call(self, inst, args, _):
        tool = str(args["tool"])
        if self.manifest is not None:
            t = self.manifest.tool(tool)
            if t is None:
                raise NotFound(f"{tool}: not a tool of {self.manifest.label}")
            if t.handled_by == "panel":
                raise Refused(f"{tool}: its panel answers it, and the fake Galaxia has no panel")
        return self.ask("tool", {"instance": inst.to_dict(), "tool": tool, "args": dict(args.get("args") or {}),
                                 "caller": {"gatherer": inst.gatherer}})

    def _notices_send(self, inst, args, _):
        nid = secrets.token_hex(6)
        with self.lock:
            self.notices.append({"id": nid, "instance": inst.id, "title": args["title"], "text": args.get("text") or "",
                                 "key": args.get("key"),
                                 "show": ["ag"] if args.get("show") is None else list(args["show"]),   # []: listed only
                                 "where": args.get("where")})
        return nid

    def _notices_clear(self, inst, args, _):
        with self.lock:
            self.cleared.append((inst.id, str(args["which"])))

    def _docs(self, what: str, args: dict) -> Any:
        if self.docs is None:
            raise Refused("the fake Galaxia has no shared files: give it `docs`")
        fn = getattr(self.docs, what, None)
        if fn is None:
            raise NotFound(f"docs.{what}: the fake's `docs` has no such method")
        return fn(**{k: v for k, v in args.items() if k != "instance"})

    def _panels_tell(self, inst, args, _):
        with self.lock:
            self.told.append((inst.id, args["message"]))

    def _panels_count(self, inst, args, _):
        return int(self.panels.get(inst.id, 0))

    def _instances_list(self, inst, args, _):
        with self.lock:
            return [i.to_dict() for i in self.instances.values()]

    def _data_folder(self, inst, args, _):
        if self._data is None:
            self._data = tempfile.mkdtemp(prefix=f"galaxia-{self.name}-data-")
        os.makedirs(self._data, exist_ok=True)
        return self._data

    def served_file(self, inst: Optional[Instance], named: dict) -> str:
        """The real path of the file a request's answer names (Response.file_at), if the app may serve it, as the
        dashboard checks it (capabilities.served_file): under its data folder, the instance's folder, its own folder,
        or (docs) the root it names. Refused, NotFound."""
        folders = [self._data_folder(None, {}, None), inst.folder if inst is not None else None,
                   self.manifest.folder if self.manifest is not None else None]
        if self.manifest is None:
            from .manifest import parse
            m = parse({"name": self.name, "capabilities": {"docs": self.docs is not None}})
        else:
            m = self.manifest
        return capabilities.served_file(m, named, folders)

    def _ring(self) -> None:
        with self.changed:
            self.changed.notify_all()

    # -- driving the app, as the dashboard does

    def open(self, folder: Optional[str] = None, args: Optional[dict] = None, gatherer: Optional[str] = None,
             instance_id: Optional[str] = None) -> Instance:
        """A new instance, opened by its `open` handler -> it, its title and data the app's."""
        made = Instance(id=instance_id or secrets.token_hex(8), app=self.name, gatherer=gatherer or self.group,
                        folder=os.path.realpath(folder) if folder else None)
        with self.lock:
            self.instances[made.id] = made
            self.attached.setdefault(made.id, [])
        got = Instance.from_dict(self.ask("open", {"instance": made.to_dict(), "args": dict(args or {})}))
        made = Instance(**{**made.to_dict(), "title": got.title, "data": dict(got.data)})
        with self.lock:
            self.instances[made.id] = made
        return made

    def close_instance(self, inst: Instance) -> None:
        self.ask("close", {"instance": inst.to_dict()})
        with self.lock:
            self.instances.pop(inst.id, None)
            self.attached.pop(inst.id, None)

    def attach(self, inst: Instance, channel: str) -> None:
        with self.lock:
            mine = self.attached.setdefault(inst.id, [])
            if channel in mine:
                return
            mine.append(channel)
        self._ring()
        self.ask("attached", {"instance": inst.to_dict(), "channel": channel})

    def detach(self, inst: Instance, channel: str) -> None:
        with self.lock:
            if channel not in self.attached.get(inst.id, []):
                return
            self.attached[inst.id].remove(channel)
        self._ring()
        self.ask("detached", {"instance": inst.to_dict(), "channel": channel})

    def set_state(self, channel: str, **state: Any) -> None:
        """An agent's state as agents.state answers it, and agents.states tells."""
        with self.changed:
            self.states[channel] = {**self.states.get(channel, {}), **state}
            self.changed.notify_all()


class FakeGalaxia:
    """An app (an App, or its class) run against a FakeDashboard in this process (module doc). `folder`: the app's,
    whose app.toml says its name and what it may call (or `manifest`, read already); `calls`: what the fake says it
    serves in its hello (`galaxia.has`); `timeout`: how long each call the test makes waits."""

    def __init__(self, app: Union[App, type], folder: Optional[str] = None, manifest: Optional[Manifest] = None,
                 name: Optional[str] = None, data: Optional[str] = None, docs: Any = None,
                 calls: Optional[List[str]] = None, timeout: float = 30.0):
        if manifest is None and folder is not None:
            manifest = load(folder)
        self.app = app() if isinstance(app, type) else app
        name = name or (manifest.name if manifest is not None else type(self.app).__name__.lower())
        self.dashboard = FakeDashboard(name, manifest, data, docs)
        self.timeout = timeout
        a_r, d_w = os.pipe()
        d_r, a_w = os.pipe()
        app_in, app_out = os.fdopen(a_r, "rb"), os.fdopen(a_w, "wb")
        dash_in, dash_out = os.fdopen(d_r, "rb"), os.fdopen(d_w, "wb")
        got: Dict[str, Any] = {}

        def connecting() -> None:
            try:
                got["session"] = connect(self.app, app_in, app_out, name)
            except BaseException as exc:  # noqa: BLE001 - the test is told
                got["error"] = exc
        t = threading.Thread(target=connecting, name=f"fake-{name}-app", daemon=True)
        t.start()
        try:
            self.dashboard.connect(dash_in, dash_out, calls)
        except GalaxiaError:
            t.join(timeout)
            if "error" in got:
                raise got["error"]
            raise
        t.join(timeout)
        if "error" in got:
            self.dashboard.close()
            raise got["error"]
        self.session: Session = got["session"]
        self.galaxia = self.session.galaxia

    def __getattr__(self, name: str) -> Any:
        return getattr(self.__dict__["dashboard"], name)       # what it recorded, and what it answers with

    # -- the app's handlers

    def open(self, folder: Optional[str] = None, args: Optional[dict] = None, gatherer: Optional[str] = None) -> Instance:
        return self.dashboard.open(folder, args, gatherer)

    def close(self, inst: Optional[Instance] = None) -> None:
        """`inst` closed (its `close` handler); none given, the whole fake: the app's connection ends, `stop` called."""
        if inst is not None:
            return self.dashboard.close_instance(inst)
        self.dashboard.close()
        if self.session.conn is not None:
            self.session.conn.wait(self.timeout)
            self.session.conn.close()
        self.app.stop()

    def sleep(self, inst: Instance) -> None:
        self.dashboard.ask("sleep", {"instance": inst.to_dict()}, self.timeout)

    def folded(self, inst: Instance, was: str, title: str = "") -> None:
        self.dashboard.ask("folded", {"instance": inst.to_dict(), "was": was, "title": title or was}, self.timeout)

    def tool(self, inst: Instance, tool: str, args: Optional[dict] = None,
             caller: Union[None, str, dict] = None) -> dict:
        """Its tool called: by the agent `caller` (a channel), or the user (None) -> {content, isError}. A tool it
        doesn't have, or a refusal its handler raised: the error, raised."""
        who = {"channel": caller, "gatherer": inst.gatherer} if isinstance(caller, str) else dict(caller or {})
        return self.dashboard.ask("tool", {"instance": inst.to_dict(), "tool": tool, "args": dict(args or {}),
                                           "caller": who}, self.timeout)

    def text(self, inst: Instance, tool: str, args: Optional[dict] = None, caller: Union[None, str, dict] = None) -> str:
        """A tool's answer as its text (the error's, for an error result)."""
        got = self.tool(inst, tool, args, caller)
        return "\n".join(c.get("text", "") for c in got.get("content") or [] if c.get("type") == "text")

    def request(self, inst: Optional[Instance], method: str = "GET", path: str = "",
                query: Optional[Dict[str, str]] = None, body: bytes = b"") -> Response:
        """Its panel's request -> its Response; a streamed one with `stream`, its items as they come ((name, value)
        for events, bytes for chunks)."""
        got = self.dashboard.ask("request", {**({"instance": inst.to_dict()} if inst else {}), "method": method,
                                             "path": path, "query": {"_here": "1", **(query or {})}, "body": body},
                                 self.timeout)
        if not isinstance(got, Stream):
            if isinstance(got.get("file"), dict):        # a file the dashboard serves: checked as it checks one
                named = dict(got["file"])
                named["path"] = self.dashboard.served_file(inst, named)
                return Response(int(got["status"]), b"", dict(got.get("headers") or {}), file=named)
            return Response(int(got["status"]), bytes(got.get("body") or b""), dict(got.get("headers") or {}))
        head = next(got)
        r = Response(int(head.get("status", 200)), b"", dict(head.get("headers") or {}))
        events = r.is_events()
        r.stream = ((i["event"], i["data"]) if events else i for i in got)
        return r

    def guard(self, inst: Instance, path: str, caller: Union[None, str, dict] = None) -> Optional[str]:
        who = {"channel": caller, "gatherer": inst.gatherer} if isinstance(caller, str) else dict(caller or {})
        return self.dashboard.ask("guard", {"instance": inst.to_dict(), "path": path, "caller": who}, self.timeout)

    def scheduled(self, schedule: str, due: Optional[float] = None) -> Optional[float]:
        return self.dashboard.ask("scheduled", {"schedule": schedule, "due": time.time() if due is None else due},
                                  self.timeout)

    def takes_over(self, inst: Instance) -> int:
        return int(self.dashboard.ask("takes_over", {"instance": inst.to_dict()}, self.timeout))

    def native(self) -> Stream:
        """The desktop app's link: a stream both ways -- `send(text)` to the app, iterate what it sends."""
        return self.dashboard.ask("native", {}, self.timeout)

    def events(self, kind: Optional[str] = None) -> List[dict]:
        """The payloads of the events it inserted (of type `kind`)."""
        with self.dashboard.lock:
            return [r["payload"] for r in self.dashboard.rows if kind is None or r["type"] == kind]

    def __enter__(self) -> "FakeGalaxia":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


__all__ = ["FakeGalaxia", "FakeDashboard", "hello"]
