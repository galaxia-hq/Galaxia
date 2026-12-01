"""The platform's local server: the page (frontend/, built into static/) and the JSON it reads, from the
context manager's home (the agent layer's view), read-only -- a FastAPI app (app.py, its routers in api/) run by uvicorn.
`python -m application_layer.server --routes` lists the routes, each with the first line of its handler's docstring.

The POSTs are the only writes, and only to the platform's own tables and records, the agents it
runs, the gatherers `ag new` makes, the builds and model calls `ag home build` and `ag home complete`
start, its own events the agent layer puts in (an actor's name), the harness's own store of a name
(naming.py), the files a History extract is saved as (where Claude Code reads them, once the reader has
seen them), ag's config.toml, and the files shared live as they are edited (livedocs.py: under the directory the
page names), and what its apps run and keep (app_host.py: a project's preview runs, its Execute button's)
-- besides the avatar the home gives an actor it has not seen before
(avatars.py), kept in the platform's own table:
the gatherers' databases are otherwise only read. They are taken from the platform's own page only
(app.py's `OwnPage`), and the server listens on localhost unless told otherwise.

`page(snapshot)` is the page itself, the libraries it renders markdown with (VENDOR: marked,
and DOMPurify to make what it makes safe) and draws terminals with (TERMINAL: xterm.js, its
fit and WebGL add-ons, and its stylesheet) inside it, never fetched; with a snapshot (views/home.py's) it
stands alone, its data inside it (`galaxia --out`), and no terminal: it has none to draw. Writing one
(`page`, `built`, `asset`) needs nothing of the server's: FastAPI and uvicorn are imported once one serves."""

import asyncio
import json
import os
import re
import socket
import sys
import threading
import time
from typing import Optional

from application_layer.installer.first_run import FirstRun

from galaxia.agents.api import AgentAPIError, client as agent_client, where

from .app_backend import AppError
from . import (access, app_agents, app_docs, app_host, app_notices, app_ports, app_requests, app_schedules,
               application_side, chat_turns, galaxia_home, livedocs, page_build, saved, sync, task_links, tool_gateway)
from . import folders
from .folders import actors as folder_actors, coordinators, kept as folders_kept
from .hub import AgentChanges, Hub, LogChanges
from .views import home as views_home

STATIC, INDEX = page_build.STATIC, page_build.INDEX   # frontend/'s build (vite.config.ts), built by page_build.py
BUILD = page_build.COMMAND
ASSET_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".map": "application/json",
               ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"}
_VENDOR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
VENDOR = [os.path.join(_VENDOR_DIR, n) for n in ("marked.min.js", "purify.min.js")]
TERMINAL = [os.path.join(_VENDOR_DIR, n) for n in ("xterm.js", "addon-fit.js", "addon-webgl.js", "xterm.css")]
_VENDOR_FILES = {"/vendor/" + os.path.basename(p): p for p in VENDOR + TERMINAL}
KEEPALIVE = 15.0            # the most a stream stays silent
COALESCE = 0.03             # after a wake, how long to wait for the rest of a burst (a call stores many events)
SHARED_SECONDS = 2.0        # a home read for one stream given to another woken by the same change: at most this old
MAX_BODY = 30_000_000       # the largest request body taken: a message, or an image pasted into one (an app's
                            # panel's, on its own origin: api/apps.py's APP_MAX_BODY)
MAX_ALSO = 8                # the most other actors one stream follows (the page shows at most 4 panes)
THREADS = 1000              # the most requests and stream waits at once, each in a thread, as http.server's had one each
STOP_SECONDS = 2.0          # how long a stop waits for requests still being answered (its streams end at once)
IDLE_SECONDS = 120          # how long a connection is kept open with nothing asked: a terminal's keys reuse it
MAX_HEAD = 1 << 20          # the largest request line and headers taken (a long query: the monitor's actors)
READ_TRIES = 3              # the most times a home is read again for a change of groups made across its read


def built() -> Optional[str]:
    """What is wrong with the page's build, said for a person: None, nothing (or no source here to compare it with)."""
    wrong = page_build.wrong()
    return wrong and f"{wrong}: run `{BUILD}` in the repository, then reload"


def asset(name: str) -> Optional[bytes]:
    """A file the page's build made (static/assets/<name>), or None: none such, or a name that leaves the folder."""
    if not re.fullmatch(r"[\w.-]+", name) or name.startswith("."):
        return None
    path = os.path.join(STATIC, "assets", name)
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        return fh.read()


def _in_script(code: str) -> str:
    """JavaScript to go inside a <script> of a page: nothing in it ends that script early -- a "</script" -- nor keeps
    the parser from ending it where it ends -- a "<!--", then a "<script", read as a script's own markup, make the next
    "</script>" not its end (the HTML parser's script data escapes) -- each written as JavaScript reads the same
    characters (they are in its strings, templates and patterns: a minifier writes them nowhere else)."""
    code = code.replace("</script", "<\\/script")
    return re.sub(r"<(?=!--|script)", r"\\x3C", code, flags=re.I)


def _inlined(text: str) -> str:
    """The page with its build's script and styles in it, not fetched: a snapshot is one file, opened with no server."""
    def script(m):
        code = (asset(m.group(1)) or b"").decode("utf-8")
        code = re.sub(r"\n//# sourceMappingURL=\S+\s*$", "\n", code)
        return '<script type="module">' + _in_script(code) + "</script>"

    def style(m):
        return "<style>" + (asset(m.group(1)) or b"").decode("utf-8").replace("</style", "<\\/style") + "</style>"

    text = re.sub(r'<script type="module" crossorigin src="/assets/([\w.-]+)"></script>', script, text)
    text = re.sub(r'<link rel="stylesheet" crossorigin href="/assets/([\w.-]+)">', style, text)
    return re.sub(r'<link rel="modulepreload"[^>]*>', "", text)


def side_snapshot() -> Optional[dict]:
    """The Sidebar's panel as a snapshot carries it (apps/sidebar/panel's snapshot build, dist/snapshot/: one script, the
    kit's fake galaxia in it, and one stylesheet), for the snapshot's page to make the list's frame of -- {html: its page,
    its stylesheet inside it; script: its script, to go inside it as a module} -- or None, not built (the snapshot then
    draws the page's own list)."""
    from application_layer.installer import finding
    out = os.path.join(finding.SHIPPED, "sidebar", "panel", "dist", "snapshot")
    try:
        with open(os.path.join(out, "snapshot.html"), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return None

    def read(name: str) -> str:
        if not re.fullmatch(r"[\w.-]+", name) or name.startswith("."):
            return ""
        with open(os.path.join(out, "assets", name), encoding="utf-8") as fh:
            return fh.read()

    scripts = []

    def script(m):
        scripts.append(_in_script(re.sub(r"\n//# sourceMappingURL=\S+\s*$", "\n", read(m.group(1)))))
        return ""

    def style(m):
        return "<style>" + read(m.group(1)).replace("</style", "<\\/style") + "</style>"

    text = re.sub(r'\s*<script type="module" crossorigin src="\./assets/([\w.-]+)"></script>', script, text)
    text = re.sub(r'<link rel="stylesheet" crossorigin href="\./assets/([\w.-]+)">', style, text)
    text = re.sub(r'<link rel="modulepreload"[^>]*>', "", text)
    return {"html": text, "script": scripts[0]} if len(scripts) == 1 else None


def page(snapshot: Optional[dict] = None) -> str:
    """The page; with `snapshot`, its data inside it, and all it needs in it -- the Sidebar's panel among it, to draw its
    list (side_snapshot). Not built: a page saying how."""
    if not os.path.exists(INDEX):
        return ("<!doctype html><meta charset=utf-8><title>Galaxia</title><p style=\"font: 14px system-ui; margin: 40px\">"
                f"Galaxia's page is not built here. In the repository, run <code>{BUILD}</code>, then reload. "
                "(ag from PyPI comes with it built.)</p>")
    with open(INDEX, encoding="utf-8") as fh:
        text = fh.read()
    scripts = []
    for path in VENDOR + (TERMINAL if snapshot is None else []):
        with open(path, encoding="utf-8") as fh:
            if path.endswith(".css"):
                scripts.append("<style>" + fh.read().replace("</style", "<\\/style") + "</style>")
            else:
                scripts.append("<script>" + _in_script(fh.read()) + "</script>")
    text = text.replace("<!--VENDOR-->", "\n".join(scripts), 1)
    if snapshot is None:
        return text
    side = side_snapshot()
    if side is not None:
        snapshot = {**snapshot, "side": side}
    embedded = json.dumps(snapshot).replace("<", "\\u003c")    # never ends the script it sits in, nor keeps it from ending
    return _inlined(text.replace("/*SNAPSHOT*/null", embedded, 1))


def _bind(address) -> socket.socket:
    """A socket listening at `address` (host, port; port 0: any free one), as http.server's bound it."""
    host, port = address
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name != "nt":      # Windows' SO_REUSEADDR would let this bind a port another program is listening on
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.listen(2048)
    except BaseException:
        sock.close()
        raise
    return sock


class Server:
    """The server: what wakes its streams (hub.py: its own changes, and the agent layer's as they come), the agent
    side -- the agents it runs, through AgentAPI, those of actors saved for later put away once left unused (saved.py's
    `Rest`) -- and the rest its routes share (app.py), all stopped with it. Bound at once (`server_port` known: port 0
    is any free one); served by `serve_forever()`, until `shutdown()` from another thread or an interrupt in its own
    (Ctrl-C, or a signal made one); `server_close()` stops it all."""

    def __init__(self, address, live_updates: bool = True, agents: str = agent_client.IN_PROCESS,
                 first_run: bool = False, test_control: bool = False, warm: bool = False):
        self.test_control = test_control                               # the test harness's routes (api/test_control.py)
        self.test_schedules = None                                     # the schedules a test looks at (the same)
        self.docs = livedocs.LiveDocs()                                # the files shared live (apps: app_docs.py)
        self.hub = Hub()                                               # every change rung: streams and apps wait on it
        # the agent side (DESIGN.md, stages 2-7): made by the agent layer, reached only through AgentAPI -- in this
        # process; each call through JSON with GALAXIA_AGENT_API=loopback (galaxia/agents/api/loopback.py); or, with
        # GALAXIA_AGENT_API=socket, over the socket of the home's agent daemon, which runs the agents and outlives the
        # platform (galaxia/agents/api/client.py: started if none runs). Given what the application contributes to each
        # agent at launch (the apps' tools), and the application's side, which its coordination reads and tells of
        # changes of groups (application_side.py). Its changes rung on the hub as they come (its `rings`).
        self.application = application_side.ApplicationSide()
        self.agent_api = agent_client.chosen(galaxia_home.home(), live_updates, contributions=tool_gateway.PROVIDER,
                                             application=self.application, default=agents)
        self.agent_changes = AgentChanges(self.hub, self.agent_api)
        self.rest = self.address_file = self.platform_file = None      # for server_close,
        self.app_host = self.app_ports = self._rows = None
        self.log_changes = None                                        # the log service's feed (hub.py), where one runs
        self.socket = self.app = self._uvicorn = self._done = self._failed = self.schedules = None
        self._lock = threading.Lock()
        self._shared, self._sharing = {"version": None, "at": 0.0, "value": None}, threading.Lock()
        self.notices = app_notices.Kept()       # the apps' open notifications, kept between reads of the home
        try:
            self.socket = _bind(address)
            self.server_address = self.socket.getsockname()[:2]
            self.server_port = self.server_address[1]
            self.app_ports = app_ports.Ports(listening=True)          # each app's panel on a port of its own
            self.app_host = app_host.AppHost(self.server_port,       # the apps (app_backend.py's): their backends, events
                                             agents=self.agent_api, ports=self.app_ports)
            self.app_host.docs = app_docs.HostDocs(self.docs, agents=self.agent_api, host=self.app_host)
            self.hub.listen(self.app_host.rung)                       # and instances
            if agent_client.mode(agents) in (agent_client.SOCKET, agent_client.SUPERVISED):
                self.app_host.log_service = True                      # its writes through the home's log service
                folders_kept.SERVICE = True                           # (the list's folders' too)
                self.log_changes = LogChanges(self.hub, galaxia_home.home())   # events as stored: the log service's
            self.app_host.hub = self.hub                              # (an agent's pane's stream: apps/pane.py)
            self.app_host.home_view = self.home_view                  # (its `actor`: the agent as the home lists it)
            from . import app                                          # FastAPI: only once one serves
            self.app = app.create(self)
        except BaseException:
            self.server_close()
            raise
        tool_gateway.HOST, tool_gateway.ORIGIN = self.app_host, f"http://127.0.0.1:{self.server_port}"   # the apps'
                                                                       # tools, for every session it starts
        self._rows = self.agent_api.sessions                          # the sessions' rows, for its modules below
        task_links.RING, task_links.ROWS = self.hub.ring, self._rows  # a task's agents: on its apps
        self.app_host.loaded_then = task_links.on_load
        self.app_host.attachable = task_links.attachable              # a gatherer's own agent: attached to no app
        access.HOST, access.LEAD, access.ROWS = self.app_host, tool_gateway.lead, self._rows   # who may
        self.app_host.may_use = access.may_use                        # use an app's instance, asked at every call; what
        self.app_host.changed = access.settle                         # an agent may use, settled as instances change
        tool_gateway.PLATFORM = self._platform_ls                   # the list as agents walk it (platform_ls)
        app_requests.RING = lambda: self.hub.ring(None, what="list")  # an agent's asking to install: the page told
        self.app_host.told = lambda g: self.hub.ring(g, what="list")  # an app's notifications: the home read again
        self.app_host.apps_changed = self.lists_changed               # an app installed or gone: its version, read
        self.app_host.first_run = FirstRun(self.app_host, galaxia_home.home(), self.lists_changed)   # the home's first run:
        if first_run:                                                 # the index's defaults installed, in the
            self.app_host.first_run.start()                           # background (galaxia's alone)
        self.app_host.agents = app_agents.Messenger(self.agent_api)  # an app's own messages to its agents
        app_agents.taken_in()                                         # the agents apps started, as kept before: the
        #                                                               platform's from its first read of the home
        self.docs.agents = self.agent_api                             # who changed which files, for the Files app
        if live_updates:                                              # an app's actors from before it was an app,
            threading.Thread(target=app_agents.adopt_all, args=(self.agent_api, self.app_host),   # attached to it
                             name="ag-apps-adopt", daemon=True).start()
        self.schedules = app_schedules.Schedules(self.app_host).start() if live_updates else None   # the apps'
                                                                       # [[schedules]], run as they come due
        if warm:                                                      # Chat's backend started with the platform, not
            threading.Thread(target=self._chat_started, name="ag-chat-backend", daemon=True).start()   # on first need
        self.agent_api.start_watching()                               # ag followed, now that its listeners are set
        self.rest = saved.Rest(self.agent_api, self.hub.shown)
        try:
            folders_kept.ensure()                                     # the list's folders' tables, where they are kept
        except Exception as exc:  # noqa: BLE001 - made at the first change all the same
            print(f"platform: the folders' tables not made yet: {exc}", file=sys.stderr, flush=True)
        if live_updates:                                              # every coordinator agent's scope, as the
            coordinators.follow_at_start(self.agent_api)              # folders have it now
        if live_updates:                     # where actors' `ag actors` reach it: its own, told; any other, by the file
            host = self.server_address[0]
            self.url = f"http://{'127.0.0.1' if host in ('', '0.0.0.0', '::') else host}:{self.server_port}"
            self.agent_api.serve_at(self.url)
            self.address_file = galaxia_home.write_address(self.url, host)
            self.platform_file = where.serving(self.url)               # and as ag finds it (<home>/ag/platform.json)

    def _chat_started(self) -> None:
        """Chat's backend started now (app_host.py's `backend`), so that the first pane after a restart waits for no
        process to start: it reads back the views it kept as it starts (apps/chat/backend: view/keep.ts's `warm`)."""
        try:
            if chat_turns.CHAT in self.app_host.apps:                 # (found: a system slot's too)
                self.app_host.backend(chat_turns.CHAT)
        except Exception as exc:  # noqa: BLE001 - started on first need after all, as before
            print(f"platform: Chat's backend not started with the platform ({exc})", file=sys.stderr, flush=True)
        try:                                     # and the home read once now, as the page would read it first: what
            self.home_view(False)                # each view's agent's status (agents.now) is read from
        except Exception as exc:  # noqa: BLE001 - read as the page reads it, then
            print(f"platform: the home not read as it started ({exc})", file=sys.stderr, flush=True)

    # -- what the routes share (api/)

    def _platform_ls(self, actor: str, where: str) -> str:
        """platform_ls for an actor (folders/actors.py's `tree_text`), its refusal an app tool's (AppError)."""
        try:
            return folder_actors.tree_text(self.agent_api, actor, where)
        except (AgentAPIError, ValueError) as exc:
            raise AppError(str(exc)) from None

    def lists_changed(self) -> None:
        """Every open page's list read again: what it shows of the reader's own choices changed (hiding, titles, saved,
        tasks). Rung on the hub agents' changes ring, until pages are sent patches by topic (stage 6)."""
        self.hub.ring(None, what="list")

    def home_view(self, woken: bool = False, versioned: bool = False):
        """The home as the page gets it (`read_home`). One read serves every stream woken by the same change
        (`woken`): read again only once another is rung (the hub's `version`), so a read begun after the ring
        that woke a stream has what it rang for -- not once for each stream open, which a change woke all of
        at once, each reading the whole home over the others'. Not one older than SHARED_SECONDS (a page
        opened long after the last change: what time changed since, the sessions' state). One at a time: a
        stream woken during a read waits for it, then has it, or reads again for a ring that came during it.
        `versioned`: the read as the streams send it (sync's `Version`: the hub's version it was read at, the home
        as JSON has it, its changes from the reads before made once for every stream), made once for the read."""
        shared = self._shared
        with self._sharing:
            if not (woken and shared["value"] is not None and shared["version"] == self.hub.version
                    and time.time() - shared["at"] < SHARED_SECONDS):
                version, at = self.hub.version, time.time()
                shared.update(version=version, at=at, value=self.read_home(), sent=None)
            if not versioned:
                return shared["value"]
            if shared.get("sent") is None:
                shared["sent"] = sync.Version(shared["version"], shared["value"])
            return shared["sent"]

    def read_home(self) -> dict:
        """The home as the page gets it: the agent layer's, with the application's own folded in (views/home.py:
        what the reader keeps of its groups and actors, the apps' notifications -- kept between reads, `notices`:
        app_notices.py's `Kept` -- the avatars); with the sessions' state, and what a new session starts from -- the harnesses it can run on here (sessions.py's `available`); and
        the user's home directory, which the page shows their directories under as ~. A name held for a session's
        terminal is typed there once its turn is over (the agent layer's, as it reads its part). Its agents as read
        before (home.py's `Kept`), where kept. With the group each open app is in (`app_groups`: app_host.py's
        `groups`) and every open instance, its agents attached (`instances`: `open_instances`, of the groups read so
        far -- every group's, once an app follows them: apps/home.py), which home.watch carries. Never in the middle of a change of groups: the agent
        layer reads its part with none half made (its sessions' rows, ag's records), and the reader's own and the apps'
        groups, which a change brings along once it has told the application, are read again (READ_TRIES at most) if
        one was told of during the read (application_side.py's `changes_told`) -- or a change of the list's folders was
        made during it (folders/__init__.py's `changes`)."""
        agents = self.agent_api
        for _ in range(READ_TRIES):
            told = (self.application.changes_told, folders.changes())
            got = views_home.home(agents, self.notices)
            got["app_groups"] = self.app_host.groups() if self.app_host is not None else {}
            got["instances"] = self.app_host.open_instances() if self.app_host is not None else {}
            if (self.application.changes_told, folders.changes()) == told:
                break
        return {**got, "cwd": os.getcwd(), **agents.start_options(), "home_dir": os.path.expanduser("~"),
                "app_requests": app_requests.pending(), "apps_version": getattr(self.app_host, "version", 0)}

    # -- serving: uvicorn, in a thread of its own

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        """Serves until `shutdown()` or an interrupt in this thread (KeyboardInterrupt: Ctrl-C, or what a signal
        handler raises), as http.server's did: uvicorn runs in a thread of its own, so the signals still reach this
        one -- where the main thread runs it, the caller's handlers (__main__.py's) -- and none of uvicorn's are set."""
        from . import app
        with self._lock:
            if self._uvicorn is not None or self.socket is None:
                raise RuntimeError("the platform's server serves already, or is closed")
            self._uvicorn, self._done = app.uvicorn_server(self.app), threading.Event()
            done = self._done
            threading.Thread(target=self._run, args=(self._uvicorn, done), name="ag-platform-server",
                             daemon=True).start()
        try:
            while not done.wait(poll_interval):
                pass
        finally:
            self._stop()
        if self._failed is not None:                                   # uvicorn's own failure: the caller's
            raise self._failed

    def _run(self, server, done: threading.Event) -> None:
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(self._serve(server))
        except BaseException as exc:  # noqa: BLE001 - raised again in serve_forever's thread
            self._failed = exc
        finally:
            try:
                _finish(loop)
            finally:
                done.set()

    async def _serve(self, server) -> None:
        import anyio.to_thread
        anyio.to_thread.current_default_thread_limiter().total_tokens = THREADS
        loop = asyncio.get_running_loop()
        apps = self.app_ports.serve(lambda sock: asyncio.run_coroutine_threadsafe(server.add_socket(sock), loop)) \
            if self.app_ports is not None else []           # the apps' panels' ports: those found so far, and each after
        await server.serve(sockets=[self.socket, *apps])

    def _stop(self) -> None:
        """uvicorn told to stop, and waited for: its streams ended, what is being answered given STOP_SECONDS."""
        server, done = self._uvicorn, self._done
        if server is None or done is None:
            return
        server.should_exit = True
        done.wait(STOP_SECONDS + 5)

    def shutdown(self) -> None:
        """`serve_forever()` stopped, from another thread: once it has, it returns."""
        self._stop()

    def server_close(self) -> None:
        """Everything stopped: uvicorn (if it still serves), the parts, the socket, the sessions' agents."""
        self._stop()
        for part in (self.rest, self.docs, self.schedules, self.test_schedules, self.app_host, self.app_ports,
                     self.log_changes):
            if part is not None:
                part.close()
        if tool_gateway.HOST is self.app_host:          # the gateway's no longer: no session is given a closed host's
            tool_gateway.HOST, tool_gateway.ORIGIN, tool_gateway.PLATFORM = None, "", None
        if access.HOST is self.app_host:
            access.HOST = None
        if self._rows is not None and task_links.ROWS is self._rows:   # its rows no longer read through its
            task_links.RING = task_links.ROWS = None                    # modules: its agents' connection may be
        if self._rows is not None and access.ROWS is self._rows:       # closed (over the socket)
            access.ROWS = None
        if self.address_file:
            galaxia_home.forget_address(self.address_file, self.url)
        if self.platform_file:
            where.stopped(self.url)
        if self.socket is not None:
            self.socket.close()
            self.socket = None
        self.agent_api.shutdown()


def _finish(loop: asyncio.AbstractEventLoop) -> None:
    """The server's event loop closed once uvicorn has stopped: what it still runs (a request answered in a thread
    that takes long) cancelled, and given a second; a thread still at work is left to end on its own."""
    rest = [t for t in asyncio.all_tasks(loop) if not t.done()]
    for t in rest:
        t.cancel()
    if rest:
        loop.run_until_complete(asyncio.wait(rest, timeout=1.0))
    if all(t.done() for t in rest):
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()


def serve(host: str = "127.0.0.1", port: int = 4200, live_updates: bool = True,
          agents: str = agent_client.IN_PROCESS, first_run: bool = False, test_control: bool = False,
          warm: bool = False) -> Server:
    """The server, bound and ready (`serve_forever()` runs it); `server_close()` stops it, its
    listener and its sessions' agents. Without `live_updates`, streams are woken by nothing but
    their keep-alive (and the sessions' own changes). `agents`: how it reaches its agents unless GALAXIA_AGENT_API says
    (galaxia/agents/api/client.py's `mode`): the platform's own process, over the home's daemon (__main__.py).
    `first_run`: the home's first run (the installer's first_run.py) -- the apps of Galaxia's index it starts with
    installed in the background, unless they were -- as `galaxia` serves; never a test's. `test_control`: the test
    harness's control routes (api/test_control.py), on a test's server alone. `warm`: Chat's backend started with it
    (`galaxia`'s), not on its first need."""
    return Server((host, port), live_updates, agents, first_run, test_control, warm)
