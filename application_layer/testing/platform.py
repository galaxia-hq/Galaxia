"""A platform on the test's home (home.py) -- Galaxia's server, run as `galaxia start` runs it: by the home's
supervisor, beside the home's log service and agent service, each a process of its own -- with the given app
folders installed and no other (Galaxia's index of apps read as empty, GALAXIA_APPS_INDEX: nothing reaches the apps'
repositories), as an app's own tests run it. The test reaches it only as anything else does -- over HTTP: the page's
routes, each app's own origin, an app panel's connection (panel.py) -- and, for what no such route gives, through its
control routes (/_test/...), which the server answers only when the harness starts it so (README.md, "The control
routes"). So any server -- Python's now, one in another language later (GALAXIA_TEST_SERVER) -- passes or fails the
same tests.

    with Platform(apps=["path/to/my-app"]) as d:      # in a HomeBase test: its home is the one served
        inst = d.open("my_app", "g", folder)           # an instance opened, as the page opens one (galaxia_app's Instance)
        d.get("/api/apps")                             # the platform's own routes, as its page asks them (JSON)
        d.system().value("agents.state", {...})        # its system tier's calls, on the page's own connection
        d.sessions()                                   # the sessions it started, as its home lists them
        d.stream("/api/stream?gatherer=g&channel=c1")  # one of its streams of server-sent events: .next("chat")
        d.app_get("my_app", inst, "count")             # its backend's /api/<path>, on its own origin
        d.tool("my_app", inst, "add", {"text": "x"})   # its tool, called as agent c1 (caller=None: the user, its panel)
        d.panel_tool("my_app", inst, "picked", {})     # a tool its panel answers, called as agent c1 (a Panel answers)
        d.set_settings("my_app", color="blue")         # its settings, as the Apps page sets them
        d.instances("g", "my_app"); d.agents_of(inst)  # its open instances, and the agents attached to one
        d.in_task(inst, "c1")                          # the instance put in agent c1's task (c1 may use it then)
        d.events("my_app", inst, ["my_app.added"])     # its events, as it may read them (its records written first)
        d.guard("g", "c1", path)                       # what its edit guard says of c1 changing `path` (None: nothing)
        d.backend_pid("my_app")                        # its backend's process (started, if it was not)
        d.data_folder("my_app")                        # its data folder in the home, as data.folder() answers it
        s = d.schedules(); s.tick(at)                  # its [[schedules]] run as the platform runs them, at `at`
        d.adopt_actors(rows)                           # actors an older version of the app started, adopted
        d.desktop_token()                              # what the desktop app connects to /api/desktop with

Stopped -- its supervisor, and with it its server, its apps' processes, the agent service and its agents, the log
service -- by `close()`, or leaving the `with`, or (`d.within(test)`) before the HomeBase test's home goes; and,
whatever happens to the test's process, once that process is gone (the supervisor watches its standard input). What
the server says on its output is kept in a file (`log`, the home's logs/platform.log) and shown once it stops."""

import atexit
import http.client
import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
from typing import Any, Callable, Iterable, List, Optional, Tuple, Union

from galaxia_app import Instance

from .apps import installed

#: The command that starts the server under test, as shell words (the harness's flags follow it): one in another language,
#: say. None set: this Python's `-P -m application_layer.server` (`server_command`). The supervisor runs it as the
#: home's web service, in place of the Python one (core/services' Service `command`).
SERVER_ENV = "GALAXIA_TEST_SERVER"
APPS_PATH_ENV = "GALAXIA_APPS_PATH"           # the folders apps are found in, besides the home's own (the installer's)
INDEX_ENV = "GALAXIA_APPS_INDEX"         # Galaxia's index of apps read from this file instead ("": none)
START_WAIT = 60.0                        # seconds the server has to listen
STOP_WAIT = 30.0                         # and to stop, its apps with it, before it is killed
#: The root this harness is in (the folder holding application_layer): put first on the server's PYTHONPATH, so the
#: server is this Galaxia's, whatever else is installed.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: What the server says as it starts, not shown: where it listens, and that its page is not built (the Python tests
#: need none) or older than frontend/.
QUIET = ("platform: http", "galaxia: the platform's page")

_RUNNING: set = set()                    # the platforms not stopped yet: stopped as the test's process ends


@atexit.register
def _stop_all() -> None:
    for d in list(_RUNNING):
        d.close()


#: What has the platform's agents run the stub in place of every harness (galaxia/agents/execution/harnesses/stub/): a test's
#: platform starts no real harness, nor resumes a real session -- unless the test set it to a stand-in of its own.
STUB_ENV = "GALAXIA_STUB_HARNESS"


def server_command() -> List[str]:
    """How the server under test is started (SERVER_ENV), before the harness's flags (README.md, "The server")."""
    said = os.environ.get(SERVER_ENV, "").strip()
    if said:
        return shlex.split(said)
    return [sys.executable, "-P", "-m", "application_layer.server"]


def supervised(home: str, port: int, passed: List[str], live_updates: bool = False,
               clock_behind: Optional[float] = None, env: Optional[dict] = None) -> Tuple[subprocess.Popen, dict]:
    """The home's supervisor, started here and ended with this process (its standard input this one's pipe), running
    what `galaxia start` runs (galaxia/cli/supervised.py) -- the log service, the agent service (its agents, their
    terminals held there; `live_updates`: as a platform of anyone's has it, else a test's) and the web server under
    test (SERVER_ENV's command, if set), given `passed` -- each on the test's clock (`clock_behind`), the web server's
    end ending everything -> (the supervisor's process, the web server's spec: its `log`). Not waited for: the caller
    waits for the web server as it knows how (a ready file, the page's answer)."""
    from galaxia.cli import supervised as declared
    from galaxia.core.clients import supervisor as sv
    env = dict(env if env is not None else server_env(), **{declared.STOPS_WITH_PLATFORM: "1"})
    cwd = os.getcwd()
    proc = sv.start(home, watch_stdin=True, env=env)
    try:
        client = sv.connect(home)
        try:
            if not declared.log_service(client, home, env, cwd):
                raise RuntimeError(f"the test's log service did not answer: {os.path.join(home, 'logs')}")
            agents = declared.agents_spec(home, env, cwd, live_updates)
            if clock_behind:
                agents["argv"] += ["--clock-behind", repr(float(clock_behind))]
            client.start(agents)
            said = os.environ.get(SERVER_ENV, "").strip()
            web = declared.web_spec(home, env, cwd, "127.0.0.1", port, passed,
                                    command=shlex.split(said) if said else None)
            client.start(web)
        finally:
            client.close()
    except BaseException:
        _end(proc)
        raise
    return proc, web


def _end(proc: subprocess.Popen, home: str = "") -> None:
    """A supervisor started here ended: the web server stopped first (`home`'s: its apps with it, while the services
    it talks to still answer), then the supervisor's standard input closed (it stops everything else it runs, then
    itself), waited for, else killed with everything it runs."""
    if home and proc.poll() is None:
        from galaxia.cli.supervised import WEB
        from galaxia.core.clients import supervisor as sv
        try:
            client = sv.connect(home)
            try:
                client.stop(WEB, STOP_WAIT)
                client.wait(WEB, STOP_WAIT)
            finally:
                client.close()
        except Exception:                               # (gone already, or not answering: the supervisor's end does it)
            pass
    try:
        if proc.stdin is not None:
            proc.stdin.close()
    except OSError:
        pass
    try:
        proc.wait(STOP_WAIT)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        proc.wait()


_FOUND: dict = {}                        # PYTHONPATH -> where Python finds application_layer then (-P: no working
                                         # directory on its path)


def server_env() -> dict:
    """The environment the server is started in: the test's own -- what it passes on to its apps, which a test of an
    app compares with its own -- with this harness's root first on PYTHONPATH only where Python's server would not find
    this Galaxia without it (a test run from a checkout that is not installed): nothing added for an installed Galaxia.
    Asked as the server runs, with no working directory on its path (-P): in this checkout, it is not found there."""
    env = dict(os.environ)
    if env.get(SERVER_ENV, "").strip():
        return env
    key = env.get("PYTHONPATH", "")
    if key not in _FOUND:
        try:
            _FOUND[key] = subprocess.run(
                [sys.executable, "-P", "-c", "import os, application_layer as a; "
                                       "print(os.path.dirname(os.path.dirname(os.path.abspath(a.__file__))))"],
                env=env, capture_output=True, text=True, timeout=60).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            _FOUND[key] = ""
    if not _FOUND[key] or os.path.realpath(_FOUND[key]) != os.path.realpath(ROOT):
        env["PYTHONPATH"] = os.pathsep.join(p for p in (ROOT, env.get("PYTHONPATH", "")) if p)
    return env


def ended_left(home: str) -> None:
    """What a test's home still runs once its platform has stopped -- its supervisor (galaxia start's: every process of
    it, its agents among them), an agent daemon the platform started (socket mode) -- stopped, waited for, and killed if
    it does not end: a test leaves nothing running. Only a home in the temporary folder, a test's."""
    if not home or not os.path.realpath(home).startswith(os.path.realpath(tempfile.gettempdir()) + os.sep):
        return
    from galaxia.agents.service import files as agent_service
    from galaxia.core.clients import supervisor as sv
    pid = sv.running(home)
    if pid:
        try:
            client = sv.connect(home)
            client.shutdown()
            client.close()
        except sv.Refused:
            pass
        end = time.time() + STOP_WAIT
        while sv.running(home) and time.time() < end:
            time.sleep(0.05)
        if sv.running(home) and pid > 0:
            try:
                os.killpg(pid, signal.SIGKILL)
            except OSError:
                pass
    if agent_service.running(home):
        agent_service.stop(home)


class Platform:
    """(module doc) `apps`: app folders installed (GALAXIA_APPS_PATH); `live_updates`: its streams woken by the home's
    changes, not by their keep-alive alone, and what the server does as it starts with them (apps' actors adopted, their
    schedules run as they come due); `home`: Galaxia's home it serves (none given: GALAXIA_HOME, a HomeBase test's --
    never one outside the computer's temporary folder: a test's server never serves the user's own home);
    `clock_behind`: its clock, and its apps', held that many seconds behind the computer's (none: the computer's).
    Galaxia's index is read as none, unless the test names one (GALAXIA_APPS_INDEX set already); `first_run`: the
    home's first run made as `galaxia start` makes it -- the index's defaults installed in the background (none: as a
    test's platform, never); `agents_live`: the agent service's live updates apart from the server's (none: as
    `live_updates`) -- the agent layer following the log and keeping what it read, as anyone's does, under a server
    that runs nothing of its own (the clone comparison's, step 15.10)."""

    def __init__(self, apps: Iterable[str] = (), live_updates: bool = False, home: Optional[str] = None,
                 clock_behind: Optional[float] = None, first_run: bool = False, agents_live: Optional[bool] = None):
        self.home = home or os.environ.get("GALAXIA_HOME") or ""
        if not self.home:
            raise ValueError("Platform: no home -- a HomeBase test's (GALAXIA_HOME), or `home`")
        if home is None and not os.path.realpath(self.home).startswith(os.path.realpath(tempfile.gettempdir()) + os.sep):
            raise ValueError(f"Platform: GALAXIA_HOME ({self.home}) is not a test's home (one in a temporary folder: "
                             "HomeBase's); give `home` to serve another")
        self._closed = True
        self._origins: dict = {}
        given = {APPS_PATH_ENV: installed(list(apps)),             # the test's environment the server's: what it
                 INDEX_ENV: os.environ.get(INDEX_ENV, ""),          # passes on to its apps, the test sees too
                 STUB_ENV: os.environ.get(STUB_ENV) or "1"}
        self._was = {k: os.environ.get(k) for k in given}           # put back as they were, these alone, as it stops
        os.environ.update(given)
        self._dir = tempfile.mkdtemp(prefix="galaxia-test-server-")
        ready = os.path.join(self._dir, "address")
        passed = ["--no-build", "--first-run" if first_run else "--no-first-run",
                  "--live-updates" if live_updates else "--no-live-updates",
                  "--ready-file", ready, "--test-control",
                  *(["--clock-behind", repr(float(clock_behind))] if clock_behind else [])]
        self.log = os.path.join(self.home, "logs", "platform.log")
        try:
            self.proc, web = supervised(self.home, 0, passed, live_updates if agents_live is None else agents_live,
                                        clock_behind)
        except BaseException:
            self._undo()
            ended_left(self.home)
            shutil.rmtree(self._dir, ignore_errors=True)
            raise
        self.log = web["log"]
        self._closed = False
        _RUNNING.add(self)
        try:
            self.url = self._listening(ready)
            self.pid = self._web_pid()
        except BaseException:
            self.close()
            raise
        self.port = int(self.url.rsplit(":", 1)[1])

    def _listening(self, ready: str) -> str:
        """Its address, once it listens (its --ready-file)."""
        end = time.time() + START_WAIT
        while not os.path.exists(ready):
            if self.proc.poll() is not None:
                raise RuntimeError(f"the server under test ended before it listened (its supervisor with it):\n"
                                   f"{self.said()[-4000:]}")
            if time.time() > end:
                raise TimeoutError(f"the server under test did not listen in {START_WAIT:g} s:\n{self.said()[-4000:]}")
            time.sleep(0.02)
        with open(ready, encoding="utf-8") as fh:
            return fh.read().strip()

    def _web_pid(self) -> int:
        """The web server's process id, as its supervisor lists it."""
        from galaxia.cli.supervised import WEB
        from galaxia.core.clients import supervisor as sv
        client = sv.connect(self.home)
        try:
            listed = next((p for p in client.list() if p["name"] == WEB), None)
        finally:
            client.close()
        if not listed or not listed.get("pid"):
            raise RuntimeError(f"the server under test is not listed by its supervisor: {listed!r}")
        return int(listed["pid"])

    @property
    def host(self) -> Any:
        raise AttributeError("Platform.host is gone: the server runs in a process of its own, reached over HTTP alone "
                             "(application_layer/testing/README.md says what replaces each of its calls)")

    @property
    def closed(self) -> bool:
        return self._closed

    def said(self) -> str:
        """What the server has said on its output so far."""
        try:
            with open(self.log, encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    def within(self, test: Any) -> "Platform":
        """Closed before a HomeBase test's home goes (its `before_home_goes`)."""
        test.before_home_goes(self.close)
        return self

    def close(self) -> None:
        """The server stopped, and its apps with it: its supervisor's standard input closed (it stops what it runs,
        the server as a SIGTERM stops it, then itself), waited for (STOP_WAIT), else killed with all it runs. What the
        server said shown, if it said more than where it listens and how its page is built (QUIET)."""
        if self._closed:
            return
        self._closed = True
        _RUNNING.discard(self)
        try:
            _end(self.proc, self.home)
        finally:
            self._undo()
            ended_left(self.home)
            said = [line for line in self.said().splitlines() if not line.startswith(QUIET)]
            if any(line.strip() for line in said):
                print("-- the server under test said:\n" + "\n".join(said), file=sys.stderr)
            shutil.rmtree(self._dir, ignore_errors=True)

    def _undo(self) -> None:
        for k, v in self._was.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._was = {}

    def __enter__(self) -> "Platform":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- the platform's own routes, as its page asks them

    def ask(self, method: str, path: str, body: Any = None, port: Optional[int] = None,
            headers: Optional[dict] = None) -> Tuple[int, Any, dict]:
        """(status, its answer -- JSON parsed, else bytes -- its headers) of a request to the platform (or `port`)."""
        port = port or self.port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        raw = body if isinstance(body, (bytes, bytearray)) else (json.dumps(body).encode() if body is not None else None)
        conn.request(method, path, raw, {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json",
                                         **(headers or {})})
        r = conn.getresponse()
        data = r.read()
        got_headers = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        if "json" in got_headers.get("content-type", ""):
            data = json.loads(data or b"null")
        return r.status, data, got_headers

    def get(self, path: str) -> Any:
        status, got, _ = self.ask("GET", path)
        if status >= 400:
            raise AssertionError(f"GET {path}: {status} {got!r}")
        return got

    def post(self, path: str, body: Any = None) -> Any:
        status, got, _ = self.ask("POST", path, body if body is not None else {})
        if status >= 400:
            raise AssertionError(f"POST {path}: {status} {got!r}")
        return got

    def system(self, timeout: float = 30.0) -> Any:
        """The page's own connection to it (/_galaxia/ws: system.py's System), for its system tier's calls -- what
        no route answers: `with d.system() as s: s.value("agents.send", {...})`."""
        from .system import System
        return System(self.port, self.url, timeout)

    def sessions(self) -> List[dict]:
        """The sessions the platform started -- each agent's `session` as its home lists it (GET /api/home), every
        group's and those on their own."""
        home = self.get("/api/home")
        agents = [a for g in home.get("gatherers") or [] for a in g.get("agents") or []]
        agents += [a for a in home.get("alone") or [] if isinstance(a, dict)]
        return [a["session"] for a in agents if isinstance(a.get("session"), dict)]

    def stream(self, path: str, port: Optional[int] = None, timeout: float = 30.0) -> "Stream":
        """One of its streams of server-sent events -- the page's (/api/stream?gatherer=&channel=: `home`, `agent`,
        `chat`) -- open, read as they come: `next(name)`; `close()`."""
        return Stream(port or self.port, path, timeout)

    # -- the apps

    def origin(self, app: str) -> str:
        """App `app`'s panel's origin: http://127.0.0.1:<its own port> (GET /api/apps)."""
        if app not in self._origins:
            for a in self.get("/api/apps")["apps"]:
                self._origins[a["name"]] = a["origin"]
            if app not in self._origins:
                raise AssertionError(f"{app}: not an app this platform has")
        return self._origins[app]

    def open(self, app: str, group: str, folder: Optional[str] = None, channel: Optional[str] = None) -> Instance:
        """An instance of `app` in `group`, opened as the page opens one (POST /api/apps/open) -- in agent `channel`'s
        task, where opening it with an agent puts it there -- as galaxia_app's Instance (its id, app, gatherer, folder,
        title, ...)."""
        got = self.post("/api/apps/open", {"app": app, "gatherer": group, "folder": folder,
                                           **({"channel": channel} if channel else {})})
        return Instance.from_dict(got)

    def instances(self, group: str = "g", app: Optional[str] = None) -> List[Instance]:
        """The group's open instances (of `app`), as the page lists them (GET /api/apps?gatherer=)."""
        got = self.get(f"/api/apps?gatherer={urllib.parse.quote(group)}")["instances"]
        return [Instance.from_dict(i) for i in got if app is None or i.get("app") == app]

    def agents_of(self, instance: Instance) -> List[str]:
        """The agents attached to the instance -- those that may use it, for an app whose access is "task" -- as the
        page lists them (GET /api/apps?gatherer=)."""
        got = self.get(f"/api/apps?gatherer={urllib.parse.quote(instance.gatherer)}")
        return list((got.get("attached") or {}).get(instance.id) or [])

    def app_ask(self, app: str, instance: Optional[Instance], method: str, path: str, body: Any = None,
                headers: Optional[dict] = None, origin: Optional[str] = None) -> Tuple[int, Any, dict]:
        """Its backend's /api/<path> for `instance` (None: none), on the app's own origin, as its panel asks it."""
        port = int(self.origin(app).rsplit(":", 1)[1])
        where = f"/api/w/{instance.gatherer}/{instance.id}/{path}" if instance is not None else f"/api/{path}"
        return self.ask(method, where, body, port, {"Origin": origin if origin is not None else self.origin(app),
                                                     **(headers or {})})

    def app_get(self, app: str, instance: Optional[Instance], path: str, headers: Optional[dict] = None) -> Any:
        status, got, _ = self.app_ask(app, instance, "GET", path, headers=headers)
        if status >= 400:
            raise AssertionError(f"{app} GET {path}: {status} {got!r}")
        return got

    def tool(self, app: str, instance: Instance, tool: str, args: Optional[dict] = None,
             caller: Optional[str] = "c1", panel: Optional[str] = None, folder: Optional[str] = None,
             wait: Optional[float] = None) -> dict:
        """Its tool `tool` called as agent `caller` -- one that may use the instance; None: the user, from its panel
        (`panel`: that panel's id) -- as the tools' gateway calls it (`folder`: the agent's folder): MCP's result,
        {content, isError}. A tool its panel answers waits for an open panel's answer (panel_tool); `wait`: how long
        one of its panels is waited for to be open (the server's own, 30 s, by default). POST /_test/call."""
        return self.post("/_test/call", {"app": app, "gatherer": instance.gatherer, "instance": instance.id,
                                         "tool": tool, "args": dict(args or {}), "caller": caller, "panel": panel,
                                         "folder": folder, **({"wait": wait} if wait is not None else {})})

    def panel_tool(self, app: str, instance: Instance, tool: str, args: Optional[dict] = None, caller: str = "c1",
                   wait: Optional[float] = None) -> dict:
        """A tool its panel answers (`handled_by = "panel"`), called as agent `caller`: asked of the instance's open
        panels -- a browser's, or a Panel of the test's answering it (`p.handle("panel_tool", fn)` and `with
        p.serving():`) -- the first answer MCP's result, {content, isError}. `wait`: how long a panel is waited for (the
        server's own, 30 s, by default)."""
        return self.tool(app, instance, tool, args, caller, wait=wait)

    def set_settings(self, app: str, **values: Any) -> dict:
        """Its settings set as the Apps page sets them (POST /api/apps/settings): checked, kept, its backend and its
        open panels told -> all of them now. AssertionError: refused."""
        return self.post("/api/apps/settings", {"app": app, "settings": values})["settings"]

    def in_task(self, instance: Instance, channel: str) -> bool:
        """The instance put in the task of agent `channel` -- as the page's Attach does (POST /api/apps/attach): the
        agent put in the app's task, the app in the agent's if it is in none -- so that agent may use it (an app whose
        access is "task") -> whether it is attached now. An app every agent of the group uses is in no task: False."""
        status, got, _ = self.ask("POST", "/api/apps/attach", {"gatherer": instance.gatherer, "instance": instance.id,
                                                              "channel": channel})
        if status == 409:
            return False
        if status >= 400:
            raise AssertionError(f"POST /api/apps/attach: {status} {got!r}")
        return channel in self.agents_of(instance)

    def events(self, app: str, instance: Instance, types: Iterable[str], channel: Optional[str] = None,
               after: int = 0, limit: int = 500) -> List[dict]:
        """The instance's events of `types` after row `after` (`channel`: that agent's alone), as the app may read them
        (GET /api/apps/events), its records handed to be written so far written first (`flush`): each {row_id, type,
        payload, text, at, properties}."""
        self.flush()
        query = urllib.parse.urlencode({"app": app, "gatherer": instance.gatherer, "instance": instance.id,
                                        "types": ",".join(types), "after": after, "limit": limit,
                                        **({"channel": channel} if channel else {})})
        return self.get(f"/api/apps/events?{query}")["events"]

    def flush(self) -> None:
        """The apps' records the server was handed to write so far, written (POST /_test/flush)."""
        self.post("/_test/flush")

    def guard(self, group: str, channel: str, path: str) -> Optional[str]:
        """What the apps say to agent `channel` of `group` about to change `path` with its harness's own edit tools, as
        its guard asks (POST /api/apps/guard): why it may not (an app it is attached to refuses it), else None."""
        query = urllib.parse.urlencode({"gatherer": group, "channel": channel})
        return self.post(f"/api/apps/guard?{query}", {"path": path}).get("deny")

    def backend_pid(self, app: str) -> Optional[int]:
        """Its backend's process id, the backend started if it was not (POST /_test/backend); None: one in the
        server's own process."""
        return self.post("/_test/backend", {"app": app})["pid"]

    def data_folder(self, app: str) -> str:
        """Its data folder in the home, made, as galaxia.data.folder() answers it: <home>/apps/<app>/data (the
        home's layout: the installer's `data_folder`)."""
        from application_layer.installer import installing
        return installing.data_folder(self.home, app)

    def schedules(self, groups: Iterable[str] = ("g",), clock: Union[None, float, Callable[[], float]] = None) -> Any:
        """Its apps' [[schedules]], as the platform runs them, looked at by the test alone, afresh (POST
        /_test/schedules): `.tick(at)` looks at time `at` (seconds since the epoch) and runs each one due then, before
        it answers -> the names run ("<app>/<schedule>"); `.state[name]` is what it keeps of each ({"last": {"at", "ok",
        ...}}). Its first look only notes the time: each runs from its next time on. `groups`: the groups whose
        instances it reads first; `clock`: the time now, or what tells it (the test home's NOW)."""
        s = Schedules(self, clock)
        self.post("/_test/schedules", {"groups": list(groups), "now": s.now()})
        return s

    def adopt_actors(self, rows: Iterable[dict]) -> None:
        """Actors an app started before it was the app it is now -- each a session as the agent layer lists it
        ({session_id, gatherer, cwd, role}: its role naming the app and its instance, `{"<app>": "<instance id>"}`) --
        attached to that instance, as the platform does as it starts (POST /_test/adopt)."""
        self.post("/_test/adopt", {"rows": list(rows)})

    def desktop_token(self) -> str:
        """What the desktop app proves itself with as it connects to the platform's /api/desktop: the home's token,
        <home>/desktop-token, which it reads from the home (made, as the server makes it, if there is none
        yet) -- for a test playing the desktop app's link to an app asking `native_view`."""
        path = os.path.join(self.home, "run", "desktop-token")                     # the server's layout of the home (README)
        try:
            with open(path, encoding="utf-8") as fh:
                token = fh.read().strip()
            if token:
                return token
        except OSError:
            pass
        os.makedirs(os.path.dirname(path), exist_ok=True)
        token = secrets.token_urlsafe(32)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(token)
        return token


class Stream:
    """A stream of server-sent events (Platform.stream), read as they come; a context manager that closes it."""

    def __init__(self, port: int, path: str, timeout: float = 30.0):
        self.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        self.conn.request("GET", path, headers={"Host": f"127.0.0.1:{port}", "Accept": "text/event-stream"})
        self.r = self.conn.getresponse()
        if self.r.status != 200:
            said = self.r.read()
            self.close()
            raise AssertionError(f"GET {path}: {self.r.status} {said!r}")

    def next(self, name: Optional[str] = None) -> Tuple[str, Any]:
        """The next event -- of `name`, those before it passed over -- as (its name, its data: JSON parsed, else its
        text). EOFError: the stream ended; a socket timeout: none came in the stream's `timeout`."""
        while True:
            event, data = "message", []
            while True:
                line = self.r.readline()
                if not line:
                    raise EOFError("the stream ended")
                line = line.decode("utf-8").rstrip("\r\n")
                if not line:
                    if data:
                        break
                    event = "message"
                    continue
                if line.startswith(":"):                 # a keep-alive
                    continue
                field, _, value = line.partition(":")
                value = value[1:] if value.startswith(" ") else value
                if field == "event":
                    event = value
                elif field == "data":
                    data.append(value)
            text = "\n".join(data)
            try:
                value = json.loads(text)
            except ValueError:
                value = text
            if name is None or event == name:
                return event, value

    def close(self) -> None:
        import socket
        try:                                             # what reads it woken first: closing alone waits for its read
            self.conn.sock.shutdown(socket.SHUT_RDWR)
        except (AttributeError, OSError):
            pass
        self.conn.close()

    def __enter__(self) -> "Stream":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class Schedules:
    """The apps' schedules a test looks at (Platform.schedules)."""

    def __init__(self, d: Platform, clock: Union[None, float, Callable[[], float]] = None):
        from .home import NOW
        self.d = d
        self.clock = NOW if clock is None else clock

    def now(self) -> float:
        return float(self.clock() if callable(self.clock) else self.clock)

    def tick(self, at: float) -> List[str]:
        """One look at time `at`: each run due then done -> their names."""
        return self.d.post("/_test/schedules/tick", {"at": at, "now": self.now()})["ran"]

    @property
    def state(self) -> dict:
        """What it keeps of each schedule, now: {"<app>/<schedule>": {ran, pending, retry_at, last}}."""
        return self.d.get("/_test/schedules")["state"]


__all__ = ["Platform", "Schedules", "Stream", "server_command", "server_env", "SERVER_ENV", "STUB_ENV"]
