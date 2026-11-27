"""A panel's own connection to the dashboard: one WebSocket per panel, on its app's own origin (its port, app_ports.py),
at PATH -- `/_galaxia/ws?gatherer=<its group>&instance=<its instance's id>` -- over which its `galaxia` object's calls
go, and its handlers' calls come. Only what acts on the page in front of the user (`galaxia.ui`) goes through the page
around the panel instead, by postMessage (frontend/compositor/src/features/apps/host.ts).

Its messages are galaxia_interface's protocol, as an app's backend speaks it over its stdin and stdout (protocol.py):
each message one text frame of JSON; one holding bytes says `"bytes": n`, each bytes value in it `{"$bytes": [offset,
length]}`, and the next frame, binary, is those n bytes. Ids are each side's own: the panel's odd, the dashboard's even.

    from the panel
      {"hello": {"protocol", "library"}}            first
      {"id", "call", "args"}                        a call of its object (where "both"), ui.on_message (a stream),
                                                    or requests.stream {path, query}: its backend's Response.stream
                                                    for the instance, its items {head, data} (`_frames`)
      {"reply": id, "value"}, {"reply": id, "error": kind, "message"}   its answer to a handler's call
      {"cancel": id}                                a stream it no longer wants
    to the panel
      {"hello": {"protocol", "calls", "conn", "origin"}}   or {"hello": {"protocol", "refused"}}, and closed;
                                                    `origin` the dashboard's own (galaxia.origin)
      {"reply": id, "value"}, {"reply": id, "error": kind, "message"}
      {"reply": id, "stream": true}, then {"stream": id, "item"}..., {"stream": id, "end": true} or its "error"
      {"id", "call": handler, "args"}               a handler's call: `panel_tool`, a tool its panel answers (the
                                                    host's ask_panel); `intent`, `link`, `notice_opened`, the page's
                                                    (POST /api/apps/handle: `deliver`)

Each call is checked and served by the one function an app's backend's calls go through too -- apps/calls.py's `serve`,
side "panel", which checks it first (apps/capabilities.py's `check`) -- in a thread of its own, so calls are answered
side by side. (ProtocolSocket is the connection, speaking the protocol; PanelSocket a panel's; the page's own,
page_socket.py's PageSocket, the compositor's.) Its docs.* calls are those of an editor of the shared files of its own (`serve`'s `seat`: the
connection's), as a page is one: apart from its backend's and from any other panel's. The connection follows its
instance as a panel does (the host's `subscribe`, with its messages): a tool its panel answers becomes a `panel_tool` call, and what its backend tells
its panels (`panels.tell`) an item of each `ui.on_message` stream.

The checks, before it is accepted: it came in on an app's own port (api/apps.py's `Origins` hands it here), its Host
names this machine, its Origin is that app's own (a page elsewhere may open a WebSocket to any server, but says where
it is), and the query names an instance of that app open in its group -- or names none, for an agent pane's or a new
tab's page: a first party app's whose manifest's `[panel] slot` is "agent" or "new_tab" (`agent_pane`: a panel for each
agent pane; the Launcher's), bound to no instance. Else it is closed unaccepted (the page sees it fail)."""

import asyncio
import itertools
import json
import logging
import queue
import secrets
import threading
from typing import Any, Collection, Dict, List, Optional

import anyio
from starlette.websockets import WebSocket, WebSocketDisconnect

from application_layer.server.app_backend import AppError, Instance
from galaxia_interface import definition    # (after application_layer: its __init__ puts galaxia_interface on the path)
from galaxia_interface import frames
from galaxia_interface.protocol import Streamed, pack, unpack

from application_layer.installer.finding import first_party

from ..apps import calls, capabilities
from .common import named_here

log = logging.getLogger(__name__)
PATH = "/_galaxia/ws"
VERSION = "%d.%d" % definition.PROTOCOL
HANDLERS_FROM_PAGE = ("intent", "link", "notice_opened", "drop")   # what the page asks of a panel (`deliver`)
DROP_WAIT = 5.0                 # seconds a panel has to say whether it took what was dropped on it (1.4)
TELL_WAIT = 1.0                                              # seconds a wait on the instance's messages lasts
#: The panel's calls the connection answers itself: what its backend tells its panels, and its backend's stream of
#: frames for this instance (`requests.stream` {path, query}: galaxia.stream over the panel's connection, not an HTTP
#: request of its own, so a panel's streams hold none of the six connections a browser keeps to its app's origin).
LOCAL = ("ui.on_message", "requests.stream")
#: Each open connection, by its id (`conn`): what the page names when it hands its panel a handler's call.
OPEN: Dict[str, "PanelSocket"] = {}
_open_lock = threading.Lock()


class Incoming:
    """A call being answered, as `serve` reads it (galaxia_interface's protocol.Incoming): `cancelled` once the panel
    cancels it or goes; no items from the panel on it (`upstream`)."""

    def __init__(self, rid: Any, call: str):
        self.id, self.call = rid, call
        self.cancelled = threading.Event()
        self.on_cancel = None

    def upstream(self, timeout: Optional[float] = None):
        return iter(())


def served(system: Collection[str] = ()) -> List[str]:
    """The calls a panel makes over its connection: the definition's for both sides, and those it answers itself --
    and the system tier's for both sides of the system capabilities `system` (calls.py's system_of: those a panel of
    an app of Galaxia's own may use)."""
    mine = [c for c in definition.SYSTEM.values() if c.capability in system]
    return sorted({c.name for c in (*definition.CALLS.values(), *mine) if c.where == definition.BOTH} | set(LOCAL))


# ---------------------------------------------------------------- the connection


class ProtocolSocket:
    """A connection speaking the protocol over a WebSocket (module doc), in the server's event loop: its hellos, its
    messages and their bytes, and its calls -- each served in a thread of its own by calls.py's `serve`, checked as
    `who` makes it (an app's name, or a capabilities.Principal: the compositor's), side "panel". What a panel's adds
    (PanelSocket) and the page's (page_socket.py's PageSocket) are its hooks: the calls its hello lists (`calls`), what
    it does as it opens and as it ends (`begin`, `end`), what a call is served with (`bound`), the calls it answers
    itself (`answer_here`), and what it follows meanwhile (`follow`)."""

    def __init__(self, ws: WebSocket, host: Any, who: Any, seat: str):
        self.ws, self.host, self.who = ws, host, who
        self.id = secrets.token_hex(8)
        self.seat = f"{seat}:{self.id}"                      # an editor of the shared files of its own, as a page is
        self.loop = asyncio.get_running_loop()
        self.sending = asyncio.Lock()
        self.ids = itertools.count(2, 2)                     # the dashboard's own: even
        self.asked: Dict[int, "asyncio.Future"] = {}         # its handlers' calls, waiting for the other side's answer
        self.streams: Dict[int, Any] = {}                    # each stream it answers: what cancels it
        self.over = threading.Event()

    # -- its hooks

    def calls(self) -> List[str]:
        """The calls its hello lists: those served over it."""
        raise NotImplementedError

    def hello_more(self) -> dict:
        """What its hello says besides its protocol, its calls and its id."""
        return {}

    def begin(self) -> None:
        """Its hellos exchanged, before its own is sent."""

    def end(self) -> None:
        """It is over: what it held let go."""

    def bound(self, args: dict) -> dict:
        """What a call of its is served with: its args, and what the way it came adds."""
        return args

    async def answer_here(self, rid: Any, call: str, args: dict) -> bool:
        """A call it answers itself, answered: whether `call` was one."""
        return False

    async def follow(self) -> None:
        """What it follows while it is open, in a task of its own."""

    # -- sending

    async def send(self, message: dict) -> None:
        value, blob = pack(message)
        if blob:
            value["bytes"] = len(blob)
        text = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        async with self.sending:                             # a message and its bytes together
            await self.ws.send_text(text)
            if blob:
                await self.ws.send_bytes(blob)

    def send_soon(self, message: dict) -> None:
        """`send`, from any thread; dropped once the connection is over."""
        if not self.over.is_set():
            asyncio.run_coroutine_threadsafe(self._send_quietly(message), self.loop)

    async def _send_quietly(self, message: dict) -> None:
        try:
            await self.send(message)
        except Exception:                                    # noqa: BLE001 - the other side went meanwhile
            pass

    async def ask(self, call: str, args: dict) -> "asyncio.Future":
        """A handler's call to the other side: the future of its answer."""
        rid = next(self.ids)
        got = self.loop.create_future()
        self.asked[rid] = got
        await self.send({"id": rid, "call": call, "args": args})
        return got

    # -- receiving

    async def receive(self) -> Optional[dict]:
        """The next message, its bytes in place; None once the other side is gone."""
        got = await self.ws.receive()
        if got["type"] == "websocket.disconnect":
            return None
        text = got.get("text")
        if text is None:
            return {}                                        # bytes with no message: not the protocol's
        try:
            message = json.loads(text)
        except ValueError:
            return {}
        if not isinstance(message, dict):
            return {}
        n = message.pop("bytes", 0)
        if isinstance(n, int) and n > 0:
            raw = await self.ws.receive()
            if raw["type"] == "websocket.disconnect":
                return None
            message = unpack(message, raw.get("bytes") or b"")
        elif '"$bytes"' in text:                             # bytes values all empty: no frame after it
            message = unpack(message, b"")
        return message

    async def run(self) -> None:
        try:
            hello = await self.receive()
        except (WebSocketDisconnect, RuntimeError):
            return
        if hello is None:                                    # gone before its hello
            return
        theirs = str((hello.get("hello") or {}).get("protocol") or "")
        if theirs.split(".")[0] != VERSION.split(".")[0]:
            try:
                await self.send({"hello": {"protocol": VERSION, "refused": f"the dashboard speaks protocol {VERSION}, "
                                           f"the {self.what} {theirs or 'none'}: reload the {self.what}"}})
                await self.ws.close(code=1002)
            except (WebSocketDisconnect, RuntimeError):
                pass
            return
        try:
            self.begin()
            await self.send({"hello": {"protocol": VERSION, "calls": self.calls(), "conn": self.id,
                                       **self.hello_more()}})
            async with anyio.create_task_group() as tasks:
                tasks.start_soon(self.follow)
                while True:
                    m = await self.receive()
                    if m is None:
                        break
                    if "call" in m and "id" in m:
                        tasks.start_soon(self._answer, m["id"], str(m["call"]), m.get("args") or {})
                    elif "reply" in m:
                        waiting = self.asked.pop(m["reply"], None)
                        if waiting is not None and not waiting.done():
                            waiting.set_result(m)
                    elif "cancel" in m:
                        self._cancel(m["cancel"])
                tasks.cancel_scope.cancel()
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            self._close()

    what = "connection"                                      # as its refusal names it

    def _close(self) -> None:
        self.over.set()
        self.end()
        for rid in list(self.streams):
            self._cancel(rid)
        for waiting in self.asked.values():
            if not waiting.done():
                waiting.set_result({"error": "gone", "message": f"the {self.what} went"})

    def _cancel(self, rid: Any) -> None:
        cancel = self.streams.pop(rid, None)
        if callable(cancel):
            try:
                cancel()
            except Exception:                                # noqa: BLE001 - its own failure
                log.exception("cancelling %s", rid)

    # -- a call of the other side's

    async def _answer(self, rid: Any, call: str, args: dict) -> None:
        try:
            await self._answering(rid, call, args)
        except (WebSocketDisconnect, RuntimeError):         # the other side went before its answer: none to send
            pass

    async def _answering(self, rid: Any, call: str, args: dict) -> None:
        if await self.answer_here(rid, call, args):
            return
        c = definition.CALLS.get(call) or definition.SYSTEM.get(call)     # (a system call: checked as every call)
        if c is None or c.where != definition.BOTH:
            where = "the page's (postMessage)" if call.startswith("ui.") else "no call a panel makes"
            await self.send({"reply": rid, "error": "not_found", "message": f"{call}: {where}"})
            return

        incoming = Incoming(rid, call)
        bound = self.bound(args)
        panel = self.id if isinstance(self, PanelSocket) else None
        try:
            got = await anyio.to_thread.run_sync(lambda: calls.serve(self.host, self.who, call, bound, incoming,
                                                                     side=definition.PANEL, seat=self.seat,
                                                                     panel=panel))
        except AppError as exc:
            await self.send({"reply": rid, "error": calls.kind_of(exc), "message": str(exc)})
            return
        except Exception as exc:                             # noqa: BLE001 - a call's failure is its answer
            log.exception("%s", call)
            await self.send({"reply": rid, "error": "error", "message": f"{call} failed: {type(exc).__name__}"})
            return
        if not isinstance(got, Streamed):
            await self.send({"reply": rid, "value": got})
            return

        def cancel() -> None:
            incoming.cancelled.set()
            for fn in (incoming.on_cancel, got.cancel):
                if callable(fn):
                    fn()
        self.streams[rid] = cancel
        await self.send({"reply": rid, "stream": True})
        await anyio.to_thread.run_sync(self._stream, rid, got, abandon_on_cancel=True)

    def _stream(self, rid: Any, got: Streamed) -> None:
        """A stream's items sent as they come, in a thread, until they end, the other side cancels it or goes."""
        try:
            for item in got.items:
                if rid not in self.streams or self.over.is_set():
                    return
                self.send_soon({"stream": rid, "item": item})
            if rid in self.streams:
                self.send_soon({"stream": rid, "end": True})
        except AppError as exc:
            self.send_soon({"stream": rid, "error": calls.kind_of(exc), "message": str(exc)})
        finally:
            self.streams.pop(rid, None)

    async def answer_of(self, handler: str, args: dict) -> Any:
        """A handler's call whose answer is waited for (a drop: whether the panel took it): its value; its failure an
        AppError."""
        got = await (await self.ask(handler, args))
        if not isinstance(got, dict) or got.get("error"):
            raise AppError(f"{handler}: {(got or {}).get('message') or 'refused'}", 409)
        return got.get("value")

    async def told(self, handler: str, args: dict) -> None:
        """A handler's call that answers nothing (an intent, a link, a notice clicked): asked, its answer not waited
        for."""
        try:
            await self.ask(handler, args)
        except Exception:                                    # noqa: BLE001 - the other side went
            pass


class PanelSocket(ProtocolSocket):
    """One panel's connection (module doc): an instance's, its app's; what its backend tells its panels followed. An
    agent pane's or a new tab's page's (its app's manifest's `[panel] slot` "agent" or "new_tab", a first party app's:
    UNBOUND_SLOTS) is bound to no instance: its calls made as the compositor's are, bound to one only where they name
    one -- the pane's calls name their agent -- and no instance's messages followed."""

    what = "panel"

    def __init__(self, ws: WebSocket, host: Any, app: str, instance: Optional[Instance]):
        who: Any = app
        if instance is None:
            m = host.hosted(app).manifest
            who = capabilities.Principal(app, m, first_party(m), instanced=False)
        super().__init__(ws, host, who, f"panel:{app}")
        self.app, self.instance = app, instance
        client = (ws.scope.get("client") or ("", 0))[0]
        self.here = client in ("127.0.0.1", "::1", "localhost")    # the host's own machine (api/apps.py's LOOPBACK)
        self.messages: List[int] = []                        # its ui.on_message streams
        self.sub = self.leave = None
        self.closed_then = None                              # its backend told it is gone (panels.on_close)

    def calls(self) -> List[str]:
        return served(calls.system_of(self.host, self.app))

    def hello_more(self) -> dict:
        """The dashboard's own origin (`origin`), as the panel names this host: where what the page shows is served --
        an actor's avatar, an app's mark (galaxia.origin)."""
        name = (self.ws.headers.get("host") or "127.0.0.1").rsplit(":", 1)[0] or "127.0.0.1"
        return {"origin": f"http://{name}:{self.host.port}"}

    def begin(self) -> None:
        with _open_lock:
            OPEN[self.id] = self
        if self.instance is None:                            # an agent pane's: no instance to follow, nor its backend's
            return
        self.sub, self.leave = self.host.subscribe(self.app, self.instance, [], 0, True)
        self.closed_then = self.host.panel_opened(self.instance, self.id)     # its backend told (panels.on_open)

    def end(self) -> None:
        with _open_lock:
            OPEN.pop(self.id, None)
        if self.leave is not None:
            self.leave()
        if self.closed_then is not None:
            self.closed_then()
        if self.sub is not None:
            self.sub.queue.put(None)

    def bound(self, args: dict) -> dict:
        if self.instance is None:
            return args
        return {**args, "instance": {"id": self.instance.id, "gatherer": self.instance.gatherer}}

    def _cancel(self, rid: Any) -> None:
        if rid in self.messages:
            self.messages.remove(rid)
        super()._cancel(rid)

    async def answer_here(self, rid: Any, call: str, args: dict) -> bool:
        if call == "requests.stream":
            await self._frames(rid, args)
            return True
        if call != "ui.on_message":
            return False
        self.messages.append(rid)
        self.streams[rid] = None
        await self.send({"reply": rid, "stream": True})
        return True

    async def _frames(self, rid: Any, args: dict) -> None:
        """Its backend's stream of frames for the instance (Response.stream, as GET /api/<path> on its origin answers
        it), each frame an item {head, data} -- what galaxia.stream reads over HTTP otherwise -- the request named as
        this panel's (Request.panel), from this machine (`_here`) as the socket is."""
        path, query = args.get("path"), args.get("query") or {}
        if not isinstance(path, str) or not isinstance(query, dict):
            await self.send({"reply": rid, "error": "invalid", "message": "requests.stream: {path, query}"})
            return
        q = {**{str(k): str(v) for k, v in query.items() if v is not None},
             "gatherer": self.instance.gatherer, "instance": self.instance.id, "_here": "1" if self.here else "0",
             "_panel": self.id}
        try:
            r = await anyio.to_thread.run_sync(self.host.request, self.app, self.instance, "GET",
                                               path.lstrip("/"), q, b"")
        except AppError as exc:
            await self.send({"reply": rid, "error": calls.kind_of(exc), "message": str(exc)})
            return
        kind = next((v.split(";")[0].strip() for k, v in (r.headers or {}).items() if k.lower() == "content-type"), "")
        if r.status >= 400 or r.chunks is None or kind != definition.FRAMES:
            if r.chunks is not None and r.chunks[1] is not None:
                r.chunks[1]()
            if r.events is not None and r.events[1] is not None:
                r.events[1]()
            why = r.body.decode("utf-8", "replace")[:200] if r.status >= 400 else "its answer is no stream of frames"
            await self.send({"reply": rid, "error": calls.kind_of(r.status if r.status >= 400 else 400),
                             "message": f"{path}: {why}"})
            return
        take, close = r.chunks
        over = threading.Event()

        def items():
            reader = frames.Reader()
            try:
                while not over.is_set():
                    got = take(TELL_WAIT)
                    if got is None:
                        return
                    for piece in got:
                        for head, data in reader.feed(piece):
                            yield {"head": head, "data": data}
            finally:
                if close is not None:
                    close()

        got = Streamed(items(), cancel=over.set)
        self.streams[rid] = over.set
        await self.send({"reply": rid, "stream": True})
        await anyio.to_thread.run_sync(self._stream, rid, got, abandon_on_cancel=True)

    # -- what the instance's backend tells its panels

    async def follow(self) -> None:
        if self.sub is not None:
            await anyio.to_thread.run_sync(self._follow, abandon_on_cancel=True)

    def _follow(self) -> None:
        """The instance's messages, in a thread: a tool its panel answers asked of it (`panel_tool`), what its
        backend tells its panels to each ui.on_message stream; the host's own word on its agents left to the page."""
        while not self.over.is_set():
            try:
                got = self.sub.queue.get(timeout=TELL_WAIT)
            except queue.Empty:
                continue
            if got is None:
                return
            name, value = got
            if name != "message":
                continue
            if isinstance(value, dict) and value.get("ag") == "call":
                asyncio.run_coroutine_threadsafe(self._tool(value), self.loop)
            elif isinstance(value, dict) and value.get("ag") == "instance":
                continue
            else:
                for rid in list(self.messages):
                    self.send_soon({"stream": rid, "item": value})

    async def _tool(self, value: dict) -> None:
        """A tool its panel answers, asked of the panel: its answer the host's (`answer_panel`), the first of its
        panels' to come."""
        args = {"tool": value.get("tool"), "args": value.get("args") or {}, "caller": value.get("caller") or {}}
        try:
            got = await (await self.ask("panel_tool", args))
        except Exception:                                    # noqa: BLE001 - the panel went
            return
        result = got.get("value") if "value" in got else {
            "content": [{"type": "text", "text": str(got.get("message") or "failed")}], "isError": True}
        if not (isinstance(result, dict) and isinstance(result.get("content"), list)):     # (not waited on for nothing)
            result = {"content": [{"type": "text", "text": f"{args['tool']}: its panel answered no tool result"}],
                      "isError": True}
        try:
            await anyio.to_thread.run_sync(self.host.answer_panel, self.instance, str(value.get("id")), result)
        except AppError:
            pass                                             # answered by another of its panels first


def settings_changed(app: str, settings: dict) -> None:
    """App `app`'s settings changed: each of its open panels told (its `settings_changed` handler)."""
    with _open_lock:
        mine = [s for s in OPEN.values() if s.app == app]
    for s in mine:
        asyncio.run_coroutine_threadsafe(s.told("settings_changed", {"settings": dict(settings)}), s.loop)


def opened(app: str, instance: str, conn: str) -> bool:
    """Whether `conn` is the id of a panel of `app`'s instance `instance` open now: what a request naming its panel
    (api/apps.py, X-Galaxia-Panel) is taken as coming from."""
    with _open_lock:
        s = OPEN.get(conn)
    return s is not None and s.app == app and s.instance is not None and s.instance.id == instance


def deliver(conn: str, app: str, instance: str, handler: str, args: dict) -> Any:
    """A handler's call the page asks of its panel (an intent, a link to something in the app, one of its notices
    clicked; 1.4, something dropped on it: whether it took it, waited for), on the panel's connection `conn` -- one of
    `app`'s instance `instance`'s. AppError: no such panel."""
    if handler not in HANDLERS_FROM_PAGE:
        raise AppError(f"{handler}: not a handler the page calls", 403)
    with _open_lock:
        s = OPEN.get(conn)
    if s is None or s.app != app or (s.instance.id if s.instance is not None else "") != instance:
        raise AppError(f"{conn}: no such panel open", 404)
    if handler == "drop":
        try:
            return asyncio.run_coroutine_threadsafe(s.answer_of(handler, args), s.loop).result(DROP_WAIT)
        except Exception as exc:  # noqa: BLE001 - not taken: said so
            raise AppError(f"{app}'s panel did not take the drop: {exc}", 502) from None
    asyncio.run_coroutine_threadsafe(s.told(handler, args), s.loop)
    return None


async def serve(scope, receive, send, host: Any, app: str, instance: Optional[Instance]) -> None:
    """The panel's connection, accepted once its checks are made (api/apps.py's `Origins` made them): `instance` None,
    an agent pane's (`admitted`)."""
    ws = WebSocket(scope, receive, send)
    await ws.accept()
    await PanelSocket(ws, host, app, instance).run()


async def refuse(scope, receive, send) -> None:
    await send({"type": "websocket.close", "code": 1008})


class Admitted:
    """A connection let in: the instance it is bound to -- None, an agent pane's (`agent_pane`)."""

    def __init__(self, instance: Optional[Instance]):
        self.instance = instance


#: The places of the screen's own whose panels are bound to no instance: every agent's pane (Chat's), a new tab's page
#: (the Launcher's) -- the page's own parts, of no group, making their calls as the compositor's are.
UNBOUND_SLOTS = ("agent", "new_tab")


def agent_pane(host: Any, app: str) -> bool:
    """Whether `app`'s panels are bound to no instance: its manifest's `[panel] slot` is one of UNBOUND_SLOTS (a system
    slot: a panel for each agent pane; a new tab's page), and it is first party."""
    try:
        m = host.hosted(app).manifest
    except AppError:
        return False
    return m.slot in UNBOUND_SLOTS and first_party(m)


def admitted(scope, host: Any, srv: Any, app: str) -> Optional[Admitted]:
    """What a connection to `app`'s port is bound to, if its checks pass (module doc) -- the instance its query names,
    or, an agent pane's (`agent_pane`) naming none, none; None if not."""
    from starlette.datastructures import Headers, QueryParams
    headers = Headers(scope=scope)
    if not named_here(headers.get("host"), srv) or headers.get("origin") != host.origin(app):
        return None
    q = QueryParams(scope.get("query_string") or b"")
    if not q.get("instance") and agent_pane(host, app):
        return Admitted(None)
    try:
        return Admitted(host.instance(q.get("gatherer", ""), q.get("instance", ""), app))
    except AppError:
        return None
