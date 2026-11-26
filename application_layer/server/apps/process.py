"""An app's backend as a process of its own, over galaxia_interface's protocol on its stdin and stdout.

    AppProcess      the process: started when it is first needed, in the app's folder, on its own Python (its
                    environment's, else Galaxia's, with this Galaxia's galaxia_app on its path); restarted after it dies,
                    after a backoff (1 s, 2 s, ... a minute; back to 1 s once one has run a minute); stopped with the
                    dashboard (its stdin closed, then SIGTERM, then SIGKILL). Its stderr is its log, kept with what the
                    dashboard says of it (started, ended, restarting) at <home>/galaxia/apps/<name>/log, rotated past LOG_MAX
                    (log.1, log.2, ...). One whose protocol is another major is refused, said in its log, and not
                    started again.
    ProcessApp      the app as the host (app_host.py) holds a backend -- app_backend.py's App -- each method one of its
                    handlers asked over the connection (definition.HANDLERS), and each call it makes served by calls.py:
                    a panel's request answered with a stream relayed as it comes (server-sent events, or a chunked
                    body), or with a file on disk the server serves itself, ranges and all, once its path is checked
                    (`served`: capabilities.served_file); the desktop app's link a stream both ways, opened again once
                    a restarted process is up.

A handler's failure is an AppError of the status its kind says (refused 403, busy 409, not_found 404, invalid 400, gone
502), as an app in the dashboard's process raises one.

A request's answer that is a stream of frames (galaxia_app's Response.stream: its head's Content-Type definition.FRAMES,
each item {head, data}) is framed here, as galaxia_interface's frames.py frames one, and sent as a chunked body."""

import mimetypes
import os
import signal
import subprocess
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from galaxia_interface import definition, frames
from galaxia_interface.errors import GalaxiaError, Gone, Refused, error
from galaxia_interface.protocol import GALAXIA, VERSION, Connection, Incoming, Stream, refusal

from agent_layer.api.environment import without_agent
from application_layer.server.app_backend import App, AppError, Caller, Instance, Response, ToolResult
from application_layer.installer import finding, venvs

from .. import galaxia_home
from . import calls, capabilities

START_WAIT = 20.0               # seconds a started process has to say hello
CALL_WAIT = 300.0               # seconds a handler's answer is waited for (a tool call can take a while)
SCHEDULED_WAIT = 1800.0         # and a scheduled run's (a day's fetching)
STOP_WAIT = 5.0                 # seconds a process has to end once its stdin is closed, and again after SIGTERM
BACKOFF = (1.0, 2.0, 4.0, 8.0, 15.0, 30.0, 60.0)   # seconds before each restart, one after another
STEADY = 60.0                   # a process that ran this long restarts after the first again
LOG_MAX = 2_000_000             # bytes of an app's log before it is rotated
LOG_KEEP = 3                    # rotated logs kept: log.1 (the newest) to log.3
#: A failure's status, by its kind: the definition's (its `errors`), and a call's answer not waited for longer.
STATUS = {**{kind: e["status"] for kind, e in definition.ERRORS.items()}, "timeout": 504}
PANEL_QUERY = "_panel"          # the panel a request came from, as the server puts it in its query (api/apps.py)
PYTHONS = ("python", "python3")


def library_root() -> str:
    """The folder this Galaxia's galaxia_app is in: what a process on Galaxia's Python finds it by (PYTHONPATH)."""
    import galaxia_app
    return os.path.dirname(os.path.dirname(os.path.abspath(galaxia_app.__file__)))


def log_path(name: str) -> str:
    """App `name`'s log: in its folder of the home, <home>/galaxia/apps/<name>/log (the installer's finding: `apps_dir`)."""
    return os.path.join(finding.apps_dir(galaxia_home.home()), name, "log")


class Log:
    """An app's log (module doc): what its process writes on stderr, and the dashboard's lines about it."""

    def __init__(self, path: str, limit: int = LOG_MAX, keep: int = LOG_KEEP):
        self.path, self.limit, self.keep = path, limit, keep
        self.lock = threading.Lock()

    def write(self, data: bytes) -> None:
        with self.lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                if os.path.exists(self.path) and os.path.getsize(self.path) + len(data) > self.limit:
                    self._rotate()
                with open(self.path, "ab") as fh:
                    fh.write(data)
            except OSError:
                pass                                       # a log that can't be written loses a line, nothing else

    def say(self, text: str) -> None:
        self.write(f"--- galaxia {time.strftime('%Y-%m-%d %H:%M:%S')}: {text}\n".encode("utf-8"))

    def _rotate(self) -> None:
        for n in range(self.keep, 0, -1):
            older = f"{self.path}.{n}"
            if n == self.keep and os.path.exists(older):
                os.remove(older)
            newer = self.path if n == 1 else f"{self.path}.{n - 1}"
            if os.path.exists(newer):
                os.replace(newer, older)


def command_of(command: Sequence[str], folder: str) -> List[str]:
    """The manifest's command as it is run: its `python` the app's own environment's, else Galaxia's."""
    cmd = list(command)
    if cmd and cmd[0] in PYTHONS:
        cmd[0] = venvs.interpreter(folder)
    return cmd


def environment(name: str, folder: str, base: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """What an app's process is started with: the dashboard's environment less what would tie it to an agent's session
    -- a harness's session the dashboard was started in, an agent's own variables (agent_layer.api.environment's
    `without_agent`): the app, and what it starts (the Browser's Chrome), are the dashboard's own, not part of that
    session -- its name (GALAXIA_APP), unbuffered output; on Galaxia's Python, this Galaxia's galaxia_app first on its
    path; in an environment of its own, nothing of Galaxia's path (it has galaxia_app installed)."""
    env = without_agent(dict(os.environ if base is None else base))
    env.update({"GALAXIA_APP": name, "PYTHONUNBUFFERED": "1"})
    own = venvs.python(folder)
    if own is not None:
        for k in ("PYTHONPATH", "PYTHONHOME"):
            env.pop(k, None)
        env["VIRTUAL_ENV"] = os.path.dirname(os.path.dirname(own))
        env["PATH"] = os.pathsep.join([os.path.dirname(own), env.get("PATH", "")])
    else:
        env["PYTHONPATH"] = os.pathsep.join(p for p in (library_root(), env.get("PYTHONPATH", "")) if p)
    return env


class AppProcess:
    """One app's process (module doc). `serve(call, args, incoming)` answers what it asks; `told(why)` hears each time
    its connection ends."""

    def __init__(self, name: str, folder: str, command: Sequence[str],
                 serve: Callable[[str, dict, Incoming], Any], log: Optional[Log] = None,
                 env: Optional[Dict[str, str]] = None, calls_served: Optional[List[str]] = None):
        self.name, self.folder, self.command = name, folder, list(command)
        self.serve, self.env, self.calls_served = serve, env, calls_served
        self.label = ""                                # its manifest's, said in the hello (the app's `galaxia.label`)
        self.log = log or Log(log_path(name))
        self.lock = threading.Condition()
        self.conn: Optional[Connection] = None
        self.proc: Optional[subprocess.Popen] = None
        self.refused: Optional[str] = None             # its protocol another major: never started again
        self.why = ""                                  # why the last one ended, or failed to start
        self.starts = 0
        self.stopping = threading.Event()
        self._supervisor: Optional[threading.Thread] = None
        self.up: List[Callable[[], None]] = []          # told each time a process is up (the desktop link, again)

    # -- what the app is asked through

    def connection(self, wait: float = START_WAIT) -> Connection:
        """Its connection, the process started if it isn't (and waited for, through a restart's backoff, `wait`
        seconds at most). Gone: none came up; Refused: its protocol is another major."""
        end = time.time() + wait
        with self.lock:
            if self._supervisor is None and not self.stopping.is_set():
                self._supervisor = threading.Thread(target=self._supervise, name=f"galaxia-{self.name}-runs",
                                                    daemon=True)
                self._supervisor.start()
            while True:
                if self.refused:
                    raise Refused(self.refused)
                if self.conn is not None and not self.conn.closed.is_set():
                    return self.conn
                if self.stopping.is_set():
                    raise Gone(f"{self.name}'s backend is stopped")
                left = end - time.time()
                if left <= 0:
                    raise Gone(f"{self.name}'s backend is not running" + (f": {self.why}" if self.why else ""))
                self.lock.wait(min(left, 0.5))

    def request(self, handler: str, args: dict, timeout: Optional[float] = CALL_WAIT) -> Any:
        return self.connection().request(handler, args, timeout)

    def stop(self) -> None:
        """Stopped for good: its stdin closed, so it ends; else SIGTERM, else SIGKILL."""
        self.stopping.set()
        with self.lock:
            proc, conn = self.proc, self.conn
            self.lock.notify_all()
        if conn is not None:
            conn.close()
        if proc is not None:
            _end(proc)
        if self._supervisor is not None and self._supervisor is not threading.current_thread():
            self._supervisor.join(STOP_WAIT * 3)

    @property
    def pid(self) -> Optional[int]:
        return self.proc.pid if self.proc is not None else None

    # -- running it

    def _supervise(self) -> None:
        tries = 0
        while not self.stopping.is_set():
            began = time.time()
            self._run_once()
            if self.stopping.is_set() or self.refused:
                return
            tries = 0 if time.time() - began >= STEADY else tries
            delay = BACKOFF[min(tries, len(BACKOFF) - 1)]
            tries += 1
            self.log.say(f"restarting in {delay:g} s")
            if self.stopping.wait(delay):
                return

    def _run_once(self) -> None:
        cmd = command_of(self.command, self.folder)
        try:
            proc = subprocess.Popen(cmd, cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=self.env or environment(self.name, self.folder),
                                    start_new_session=True)
        except OSError as exc:
            self.why = f"{' '.join(cmd)}: {exc}"
            self.log.say(f"could not start: {self.why}")
            with self.lock:
                self.lock.notify_all()
            return
        self.starts += 1
        self.log.say(f"started: {' '.join(cmd)} (pid {proc.pid})")
        logging = threading.Thread(target=self._logging, args=(proc,), name=f"galaxia-{self.name}-log", daemon=True)
        logging.start()
        conn = Connection(proc.stdout, proc.stdin, GALAXIA, serve=self.serve, name=self.name)
        with self.lock:
            self.proc = proc
        said: Dict[str, Any] = {}

        def hello() -> None:
            try:
                said["peer"] = conn.exchange(
                    {"protocol": VERSION, "calls": self.calls_served or calls.served(), "app": self.name,
                     **({"label": self.label} if self.label else {})},
                    first=False, check=lambda theirs: refusal(VERSION, theirs.get("protocol"),
                                                              f"{self.name} (its galaxia_app)", "this Galaxia"))
            except GalaxiaError as exc:
                said["error"] = exc
        t = threading.Thread(target=hello, daemon=True)
        t.start()
        t.join(START_WAIT)
        if "peer" in said and not self.stopping.is_set():
            conn.start()
            self.why = ""
            self.log.say(f"connected: {said['peer'].get('library') or 'its library unnamed'}, "
                         f"protocol {said['peer'].get('protocol')}")
            with self.lock:
                self.conn = conn
                self.lock.notify_all()
            for up in list(self.up):
                threading.Thread(target=up, daemon=True).start()
        else:
            err = said.get("error")
            if isinstance(err, Refused):
                self.refused = str(err)
            self.why = str(err) if err else f"it said no hello within {START_WAIT:g} s"
            self.log.say(f"not connected: {self.why}")
            conn.close()
            _end(proc)
        code = proc.wait()
        conn.close()
        logging.join(2.0)
        for f in (proc.stdin, proc.stdout, proc.stderr):
            try:
                f.close()
            except (OSError, ValueError):
                pass
        if not self.why:
            self.why = f"it ended (exit status {code})"
        self.log.say(f"ended: exit status {code}")
        with self.lock:
            if self.proc is proc:
                self.proc = None
            if self.conn is conn:
                self.conn = None
            self.lock.notify_all()

    def _logging(self, proc: subprocess.Popen) -> None:
        try:
            while True:
                chunk = proc.stderr.read1(65536) if hasattr(proc.stderr, "read1") else proc.stderr.read(4096)
                if not chunk:
                    return
                self.log.write(chunk)
        except (OSError, ValueError):
            return


def _end(proc: subprocess.Popen) -> None:
    """A process ended: its stdin closed first (it ends by itself), then SIGTERM, then SIGKILL."""
    try:
        if proc.stdin is not None:
            proc.stdin.close()
    except (OSError, ValueError):
        pass
    try:
        proc.wait(STOP_WAIT)
        return
    except subprocess.TimeoutExpired:
        pass
    for sig, wait in ((signal.SIGTERM, STOP_WAIT), (signal.SIGKILL, None)):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            try:
                proc.send_signal(sig)
            except ProcessLookupError:
                return
        try:
            proc.wait(wait)
            return
        except subprocess.TimeoutExpired:
            continue


def _app_error(exc: GalaxiaError) -> AppError:
    return AppError(str(exc), STATUS.get(exc.kind, 500))


class ProcessApp(App):
    """An app in its own process, as the host holds a backend (module doc)."""

    def __init__(self, host: Any, name: str, folder: str, command: Sequence[str], label: str = ""):
        self._host_obj, self.name = host, name
        self.process = AppProcess(name, folder, command, self._serve,
                                  calls_served=calls.served(calls.system_of(host, name)))
        self.process.label = label

    def _serve(self, call: str, args: dict, incoming: Incoming) -> Any:
        try:
            return calls.serve(self._host_obj, self.name, call, args, incoming)
        except AppError as exc:
            raise error(calls.kind_of(exc), str(exc)) from None

    def _ask(self, handler: str, args: dict, timeout: Optional[float] = CALL_WAIT) -> Any:
        try:
            return self.process.request(handler, args, timeout)
        except GalaxiaError as exc:
            raise _app_error(exc) from None

    # -- app_backend.py's App

    def start(self, host: Any) -> None:
        self.host = host
        try:
            self.process.connection()                            # needed now: started, its hello waited for
        except GalaxiaError as exc:
            raise _app_error(exc) from None

    def stop(self) -> None:
        self.process.stop()

    def open(self, instance: Instance, args: dict) -> Instance:
        got = self._ask("open", {"instance": instance.to_dict(), "args": dict(args or {})})
        if not isinstance(got, dict):
            raise AppError(f"{self.name}: its open answered no instance", 502)
        return Instance(id=instance.id, app=instance.app, gatherer=instance.gatherer, folder=instance.folder,
                        title=str(got.get("title") or ""), data=dict(got.get("data") or {}), name=instance.name)

    def close(self, instance: Instance) -> None:
        self._ask("close", {"instance": instance.to_dict()})

    def sleep(self, instance: Instance) -> None:
        self._ask("sleep", {"instance": instance.to_dict()})

    def folded(self, instance: Instance, was: str, title: str) -> None:
        self._ask("folded", {"instance": instance.to_dict(), "was": was, "title": title})

    def attached(self, instance: Instance, channel: str) -> None:
        self._ask("attached", {"instance": instance.to_dict(), "channel": channel})

    def detached(self, instance: Instance, channel: str) -> None:
        self._ask("detached", {"instance": instance.to_dict(), "channel": channel})

    def call(self, instance: Instance, tool: str, args: dict, caller: Caller) -> ToolResult:
        got = self._ask("tool", {"instance": instance.to_dict(), "tool": tool, "args": dict(args or {}),
                                 "caller": caller.to_dict()})
        if not isinstance(got, dict) or not isinstance(got.get("content"), list):
            raise AppError(f"{tool}: {self.name} answered no tool result", 502)
        return ToolResult.from_dict(got)

    def guard(self, instance: Instance, path: str, caller: Caller) -> Optional[str]:
        got = self._ask("guard", {"instance": instance.to_dict(), "path": path, "caller": caller.to_dict()})
        return str(got) if got else None

    def scheduled(self, schedule: str, due: float) -> Optional[float]:
        got = self._ask("scheduled", {"schedule": schedule, "due": due}, SCHEDULED_WAIT)
        return float(got) if isinstance(got, (int, float)) and not isinstance(got, bool) else None

    def takes_over(self, instance: Instance) -> int:
        return int(self._ask("takes_over", {"instance": instance.to_dict()}) or 0)

    def command(self, name: str, target: Dict[str, Any]) -> Any:
        return self._ask("command", {"name": name, "target": dict(target)})

    def _tell(self, handler: str, args: dict) -> None:
        """A handler the app may not have (one older than it): asked only while its process is up, and its answer --
        or its failure, NotFound from an app that knows no such handler -- let be."""
        conn = self.process.conn
        if conn is None or conn.closed.is_set():
            return
        try:
            conn.request(handler, args, CALL_WAIT)
        except GalaxiaError:
            pass

    def panel_opened(self, instance: Instance, panel: str) -> None:
        self._tell("panel_opened", {"instance": instance.to_dict(), "panel": panel})

    def panel_closed(self, instance: Instance, panel: str) -> None:
        self._tell("panel_closed", {"instance": instance.to_dict(), "panel": panel})

    def settings_changed(self, settings: Dict[str, Any]) -> None:
        self._tell("settings_changed", {"settings": dict(settings)})

    def request(self, instance: Optional[Instance], method: str, path: str, query: Dict[str, str],
                body: bytes) -> Response:
        query = dict(query or {})
        panel = query.pop(PANEL_QUERY, None)
        got = self._ask("request", {**({"instance": instance.to_dict()} if instance else {}), "method": method,
                                    "path": path, "query": query, "body": bytes(body or b""),
                                    **({"panel": panel} if panel else {})})
        if not isinstance(got, Stream):
            if not isinstance(got, dict):
                raise AppError(f"{self.name}: its request answered no response", 502)
            headers = {str(k): str(v) for k, v in (got.get("headers") or {}).items()}
            if got.get("file") is not None:              # a file on disk, served by the server, ranges and all
                return served(self._host_obj, self.name, instance, got["file"], headers)
            body = got.get("body") or b""
            return Response(int(got.get("status") or 200), body if isinstance(body, bytes) else str(body).encode(),
                            headers)
        try:
            head = got.get(START_WAIT)
        except GalaxiaError as exc:
            raise _app_error(exc) from None
        if not isinstance(head, dict):
            got.close()
            raise AppError(f"{self.name}: its streamed answer had no status first", 502)
        headers = {str(k): str(v) for k, v in (head.get("headers") or {}).items()}
        kind = next((v.split(";")[0].strip() for k, v in headers.items() if k.lower() == "content-type"), "")
        events = kind == "text/event-stream"
        framed = kind == definition.FRAMES
        take = _taker(got, (lambda i: (str(i.get("event") or "message"), i.get("data"))) if events else
                      _framed if framed else (lambda i: i if isinstance(i, bytes) else str(i).encode()))
        if events:
            return Response.stream(take, got.close)
        return Response.chunked(take, got.close, int(head.get("status") or 200),
                                {**headers, "Cache-Control": "no-store"} if framed else headers)

    def native(self, send: Callable[[str], None], close: Callable[[], None]) -> Optional[Callable[[Optional[str]], None]]:
        """The desktop app's link (module doc): None if the app declines it (or isn't up)."""
        link: Dict[str, Any] = {"on": True, "stream": None}

        def open_it() -> bool:
            try:
                s = self.process.connection().request("native", {}, START_WAIT)
            except GalaxiaError:
                return False
            if not isinstance(s, Stream):
                return False
            link["stream"] = s
            threading.Thread(target=pump, args=(s,), name=f"galaxia-{self.name}-native", daemon=True).start()
            return True

        def pump(s: Stream) -> None:
            try:
                for text in s:
                    send(text if isinstance(text, str) else str(text))
            except GalaxiaError:
                pass                                         # its process gone: opened again once it is back up

        def again() -> None:
            if link["on"] and (link["stream"] is None or link["stream"].ended):
                open_it()

        if not open_it():
            return None
        self.process.up.append(again)

        def take(text: Optional[str]) -> None:
            s = link["stream"]
            if text is None:
                link["on"] = False
                if again in self.process.up:
                    self.process.up.remove(again)
                if s is not None:
                    s.close()
                return
            if s is not None and not s.ended:
                try:
                    s.send(text)
                except GalaxiaError:
                    pass
        return take


def served(host: Any, name: str, instance: Optional[Instance], named: Any, headers: Dict[str, str]) -> Response:
    """A file app `name` answered with (galaxia_app's Response.file_at), checked (capabilities.served_file), as the
    server serves one from disk (app_backend.py's Response.file_at: its ranges as asked for): its media type the app's, else
    guessed from its name."""
    real = capabilities.served_file(host, name, instance, named)
    shown = str(named.get("name") or "") or os.path.basename(real)
    kind = str(named.get("type") or "") or mimetypes.guess_type(shown)[0] or "application/octet-stream"
    return Response.file_at(real, kind, shown, bool(named.get("download")), headers)


def _framed(i: Any) -> bytes:
    """An item of an app's stream of frames ({head, data}), framed (galaxia_interface's frames.py)."""
    head, data = frames.item(i)
    return frames.encode(head, data)


def _taker(stream: Stream, conv: Callable[[Any], Any]) -> Callable[[float], Optional[list]]:
    """A stream's items as Response.stream takes them: `take(wait)` -> those come within `wait` ([] none; None: the
    end)."""
    def take(wait: float) -> Optional[list]:
        try:
            first = stream.get(wait)
            if first is Stream.EMPTY:
                return []
            if first is Stream.END:
                return None
            out = [conv(first)]
            while True:
                more = stream.get(0)
                if more is Stream.EMPTY or more is Stream.END:
                    return out
                out.append(conv(more))
        except GalaxiaError:
            return None
    return take


def is_process_app(m: Any) -> bool:
    """Whether the app's backend is a process of its own (its manifest's `[backend] command`)."""
    return bool(m.backend.command)


__all__ = ["AppProcess", "ProcessApp", "Log", "command_of", "environment", "library_root", "log_path", "is_process_app",
           "START_WAIT", "BACKOFF", "STEADY"]
