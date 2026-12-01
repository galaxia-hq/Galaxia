"""The hook servers a harness's launch starts (Claude Code's, codex's, agy's: a harness class's `hook`): ag's hook
server (galaxia/agents/context/hook_server/hook_server.py) running the harness's hook, `python -m
galaxia.agents.context.hook_server.hook_server --hook <its hook> --port P --upstream U`, each relaying to one upstream,
detached so that it outlives the run that started it and later runs share it: one per harness kind and upstream, on
the first free port from the harness's `port` setting.

Each is recorded in <home>/hook_server/<port>.json (<home> the context manager's: its pid, port, upstream and hook),
its output in <home>/logs/hook_servers/<port>.log. A run finds the live one with its hook and upstream, or starts one.
A record that is not one of these (an older ag's, which named a module to run, `setup`) is not read: its server is
neither found nor stopped here.

Where this process holds its processes through the supervisor (the agent service: galaxia/core/clients/supervisor.py's
`current`), a hook server is the supervisor's (its record's `supervised`, its name there): started again if it dies --
writing its own pid into its record as it starts (GALAXIA_HOOK_RECORD) -- found while its port answers, and stopped
through the supervisor alone. Its clients reach the home's context server (GALAXIA_CONTEXT_SOCKET, in what it runs in).
"""

import base64
import json
import os
import signal
import socket
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from galaxia.core.clients import supervisor as sv

from .launching import REPO, LaunchError
from galaxia.utils.processes import running

#: What a hook server runs: ag's, given the harness's hook.
SERVER = "galaxia.agents.context.hook_server.hook_server"
RECORD_ENV = "GALAXIA_HOOK_RECORD"     # a supervised hook server's record: it writes its pid there as it starts


@dataclass
class HookServer:
    port: int
    pid: int
    upstream: str
    hook: str                       # the hook it runs, e.g. galaxia.agents.harnesses.codex.hook:CodexHook
    log_dir: str = ""
    options: Dict[str, str] = field(default_factory=dict)   # its --option KEY=VALUE, e.g. the adaptor
    trace_root: str = ""            # its --trace-root: every model call traced there (hook_server/trace.py)
    supervised: str = ""            # its name in the supervisor that runs it, if one does (module doc)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def config_part(folder: str) -> str:
    """A hook server URL's part naming the harness's own folder for a run (its config folder, where the hook finds its
    record of each session): /c/<the path, base64url-encoded, unpadded> -- the hook server's `config_of` reads it."""
    return "/c/" + base64.urlsafe_b64encode(folder.encode()).decode().rstrip("=")


def _detached(breakaway: bool = True) -> dict:
    """Popen's options for a process that outlives the run that started it. POSIX: a session of its own.
    Windows ignores start_new_session; there it gets no console (so closing the terminal, or Ctrl-C in it, does
    not end it), a process group of its own and, with `breakaway`, leaves the job ag runs in: the launcher pip
    installs as ag.exe puts its python in a job that is killed when ag.exe exits."""
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        if breakaway:
            flags |= subprocess.CREATE_BREAKAWAY_FROM_JOB
        return {"creationflags": flags}
    return {"start_new_session": True}


def _listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


class HookServers:
    """The hook servers ag started under the home `home`."""

    def __init__(self, home: str):
        self.home = home
        from galaxia.core import home as homes
        self.directory = homes.hook_records(home)                   # the records (run/hook_servers/)
        self.logs = os.path.join(home, "agents", "logs", "hook_servers")    # their output

    def log(self, port: int) -> str:
        return os.path.join(self.logs, f"{port}.log")

    def running(self) -> List[HookServer]:
        """The hook servers ag started that are still running; the records of
        the others are removed."""
        found = []
        d = self.directory
        if not os.path.isdir(d):
            return found
        for name in sorted(os.listdir(d)):
            if not name.endswith(".json"):
                continue
            p = os.path.join(d, name)
            try:
                with open(p, encoding="utf-8") as fh:
                    server = HookServer(**json.load(fh))
            except (OSError, ValueError, TypeError):
                continue
            if running(server.pid) or (server.supervised and _listening(server.port)):
                found.append(server)                  # (a supervised one started again: its pid is being rewritten)
            else:
                os.remove(p)
        return found


    def of(self, hook: str) -> List[HookServer]:
        """The running hook servers one harness's `hook` started. Every harness's are recorded in the same directory,
        so a launcher's `ag status` and `ag stop` take only these."""
        return [s for s in self.running() if s.hook == hook]

    def status(self, hook: str) -> List[str]:
        """`ag status`: `hook`'s hook servers, one line each."""
        return [f"hook server :{s.port}  pid {s.pid}  -> {s.upstream}"
                + (f"  logs {s.log_dir}" if s.log_dir else "")
                + f"  output {self.log(s.port)}"
                for s in self.of(hook)]

    def serving(self, hook: str, upstream: str, port: int, dry_run: bool, looped: str, log_dir: str = "",
                options: Optional[Dict[str, str]] = None, **start) -> Tuple[str, bool]:
        """A launcher's hook server for `hook` relaying to `upstream` -> (its URL, whether it runs): in a dry run, the
        one found, else where one would start (`port`), none started; otherwise the one found or started (`start`'s
        other arguments: trace_root, thread_headers). LaunchError (`looped`, what to say) when `upstream` is itself a
        hook server ag started -- the harness pointed at one already -- or when it does not start."""
        if dry_run:
            found = self.find(hook, upstream, log_dir, options, start.get("trace_root", ""))
            return (found.url, True) if found else (f"http://127.0.0.1:{port}", False)
        if any(upstream == s.url for s in self.running()):
            raise LaunchError(looped)
        try:
            return self.start(hook, upstream, port, log_dir, options, **start).url, True
        except RuntimeError as exc:
            raise LaunchError(str(exc)) from exc

    def stop_all(self, hook: str) -> List[str]:
        """`ag stop`: `hook`'s hook servers stopped, one line each -- but one the home's supervisor runs, which only
        that supervisor stops (`galaxia stop --all`), where this process is not its client."""
        stopped = []
        for s in self.of(hook):
            if s.supervised and sv.current() is None:
                stopped.append(f"the hook server :{s.port} (-> {s.upstream}) is the supervisor's: galaxia stop --all "
                               f"stops it")
                continue
            self.stop(s)
            stopped.append(f"stopped the hook server :{s.port} (-> {s.upstream})")
        return stopped

    def find(self, hook: str, upstream: str, log_dir: str = "",
             options: Optional[Dict[str, str]] = None, trace_root: str = "") -> Optional[HookServer]:
        for server in self.running():
            if (server.hook, server.upstream, server.log_dir, server.options, server.trace_root) == \
                    (hook, upstream, log_dir, dict(options or {}), trace_root) and _listening(server.port):
                return server
        return None


    def start(self, hook: str, upstream: str, port: int, log_dir: str = "",
              options: Optional[Dict[str, str]] = None, timeout: float = 15.0,
              trace_root: str = "", thread_headers: Sequence[str] = ("thread-id", "session-id")) -> HookServer:
        """The live hook server `hook` runs, relaying to `upstream`, started if
        there is none. With `trace_root`, it traces every model call there, each under the thread
        the first of `thread_headers` it carries names (codex's, by default)."""
        options = dict(options or {})
        server = self.find(hook, upstream, log_dir, options, trace_root)
        if server:
            return server
        taken = {s.port for s in self.running()}
        while port in taken or not _free(port):
            port += 1
        os.makedirs(self.directory, exist_ok=True)
        os.makedirs(self.logs, exist_ok=True)
        log = self.log(port)
        argv = [os.environ.get("GALAXIA_PYTHON") or sys.executable, "-m", SERVER, "--hook", hook, "--port", str(port),
                "--upstream", upstream]
        if log_dir:
            argv += ["--log-dir", log_dir]
        if trace_root:
            argv += ["--trace-root", trace_root, *[x for h in thread_headers for x in ("--thread-header", h)]]
        argv += [x for k, v in options.items() for x in ("--option", f"{k}={v}")]
        env = {**os.environ, "GALAXIA_HOME": self.home,
               "PYTHONPATH": os.pathsep.join(p for p in (REPO, os.environ.get("PYTHONPATH")) if p)}
        client = sv.current()
        if client is not None:
            return self._supervised(client, argv, env, port, upstream, hook, log_dir, options, trace_root, timeout)
        with open(log, "ab") as out:
            try:
                proc = subprocess.Popen(argv, cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                        stderr=subprocess.STDOUT, **_detached())
            except PermissionError:          # Windows: a job that may not be left
                proc = subprocess.Popen(argv, cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                        stderr=subprocess.STDOUT, **_detached(breakaway=False))
        server = HookServer(port, proc.pid, upstream, hook, log_dir, options, trace_root)
        with open(os.path.join(self.directory, f"{port}.json"), "w", encoding="utf-8") as fh:
            json.dump(asdict(server), fh)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if proc.poll() is not None:
                os.remove(os.path.join(self.directory, f"{port}.json"))
                raise RuntimeError(f"the hook server did not start (exit {proc.returncode}); "
                                   f"the end of {log}:\n{_tail(log)}")
            if _listening(port):
                return server
            time.sleep(0.1)
        raise RuntimeError(f"the hook server did not listen on :{port} within {timeout:.0f}s; see {log}")


    def _supervised(self, client, argv, env, port, upstream, hook, log_dir, options, trace_root,
                    timeout: float) -> HookServer:
        """The hook server started by the supervisor (module doc), recorded, and waited for until it listens."""
        name, record = f"hook-{port}", os.path.join(self.directory, f"{port}.json")
        env = dict(sv.without_own(env), **{RECORD_ENV: record})
        try:
            got = client.start({"name": name, "argv": argv, "env": env, "cwd": REPO, "restart": "always",
                                "log": self.log(port),
                                "labels": {"kind": "hook_server", "hook": hook, "upstream": upstream, "port": port}})
        except sv.Refused as exc:
            raise RuntimeError(f"the supervisor did not start the hook server: {exc}") from None
        server = HookServer(port, got["pid"], upstream, hook, log_dir, options, trace_root, supervised=name)
        with open(record, "w", encoding="utf-8") as fh:
            json.dump(asdict(server), fh)
        deadline = time.time() + timeout
        while time.time() < deadline:
            listed = next((p for p in client.list() if p["name"] == name), None)
            if listed is None or listed["state"] == "exited":
                try:
                    os.remove(record)
                    client.collect(name)
                except (OSError, sv.Refused):
                    pass
                raise RuntimeError(f"the hook server did not start (exit {listed and listed['code']}); "
                                   f"the end of {self.log(port)}:\n{_tail(self.log(port))}")
            if _listening(port):
                return server
            time.sleep(0.05)
        raise RuntimeError(f"the hook server did not listen on :{port} within {timeout:.0f}s; see {self.log(port)}")

    def stop(self, server: HookServer) -> None:
        if server.supervised:                 # the supervisor's: stopped there, or not at all
            client = sv.current()
            if client is not None:
                try:
                    client.stop(server.supervised)
                    client.wait(server.supervised, 10.0)
                    client.collect(server.supervised)
                except sv.Refused:
                    pass
            try:
                os.remove(os.path.join(self.directory, f"{server.port}.json"))
            except FileNotFoundError:
                pass
            return
        try:
            os.kill(server.pid, signal.SIGTERM)
        except OSError:                      # gone already (on Windows a bare OSError, not ProcessLookupError)
            pass
        for _ in range(50):
            if not running(server.pid):
                break
            time.sleep(0.1)
        try:
            os.remove(os.path.join(self.directory, f"{server.port}.json"))
        except FileNotFoundError:
            pass


def _tail(path: str, n: int = 15) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-n:])
    except OSError:
        return ""
