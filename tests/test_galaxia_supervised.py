"""`galaxia start` / `stop` / `restart` / `status` on a home the supervisor runs (galaxia/cli/supervised.py;
DESIGN.md, "Steps 16-21", 3.3), end to end on a scratch home, the stub in every harness's place: the supervisor runs the
agent service and the web server, the agent service the context service (a pool); an agent's terminal is the
supervisor's, so the agent service restarts without ending it -- its terminal taken back, its screen drawn whole again before anything is
typed into it -- as the web server does; `galaxia stop` leaves the agents running, `galaxia stop --all` ends everything,
no process left. `--platform ts|python` (step 15.10): the web server switched between the Python platform and the
TypeScript one and back, its agents going on (PlatformChoiceTest). The test's supervisor is started with its standard input this process's pipe, so it ends with the
test even where the test is killed; its process group is killed at the end all the same."""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.testing.home import build  # noqa: E402
from galaxia.core import home as homes  # noqa: E402
from galaxia.core.clients import supervisor as sv  # noqa: E402
from application_layer.testing.system import System  # noqa: E402
import page_calls  # noqa: E402


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def until(test, wait=20.0):
    end = time.time() + wait
    while time.time() < end:
        got = test()
        if got:
            return got
        time.sleep(0.05)
    return test()


class Stream:
    """A session's terminal as the Terminal view reads it -- the system tier's agents.terminal, on the page's own
    connection (GET /api/terminal until step 15.0) -- read on a thread: its bytes as they come."""

    def __init__(self, url: str, sid: str):
        self.data, self.cond = b"", threading.Condition()
        port = int(url.rstrip("/").rsplit(":", 1)[1])
        threading.Thread(target=self._read, args=(port, sid), daemon=True).start()

    def _read(self, port: int, sid: str) -> None:
        try:
            with System(port, timeout=300) as page:
                stream = page.call("agents.terminal", {"channel": sid, "cols": 0, "rows": 0})["stream"]
                while True:
                    got = page.item(stream)
                    if "data" not in got:
                        return
                    with self.cond:
                        self.data += bytes(got["data"])
                        self.cond.notify_all()
        except (OSError, ValueError, KeyError, TimeoutError, ConnectionError):
            pass

    def has(self, needle: bytes, start: int = 0, wait: float = 15.0) -> bool:
        end = time.time() + wait
        with self.cond:
            while self.data.find(needle, start) < 0:
                left = end - time.time()
                if left <= 0:
                    return False
                self.cond.wait(left)
            return True


class Supervised(unittest.TestCase):
    """A scratch home's supervisor, started with the test, and the `galaxia` command on it (the tests' own: below)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gx-sup-")            # (short: the sockets are in the home)
        self.home = os.path.join(self.tmp, "h")
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)
        build(self.home, "g", cwd=self.work)
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}/"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GALAXIA_SUPERVISOR", "GALAXIA_AGENT",
                                                                             "GALAXIA_PLATFORM", "GALAXIA_CONTEXT"))}
        self.env.update(GALAXIA_HOME=self.home, GALAXIA_STUB_HARNESS="1",
                        GALAXIA_APPS_INDEX="", PYTHONPATH=ROOT)
        self.env.pop("GALAXIA_AGENT_API", None)
        self.env.pop("GALAXIA_DAEMON_STOPS_WITH_PLATFORM", None)
        self.supervisor = sv.start(self.home, watch_stdin=True, env=self.env)   # ended with this test, whatever

    def tearDown(self):
        self.galaxia("stop", "--all", check=False)
        if self.supervisor.poll() is None:
            try:
                self.supervisor.stdin.close()
                self.supervisor.wait(20)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if self.supervisor.poll() is None:
            os.killpg(self.supervisor.pid, signal.SIGKILL)
            self.supervisor.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def galaxia(self, *args, check=True) -> subprocess.CompletedProcess:
        got = subprocess.run([sys.executable, "-P", "-m", "galaxia.cli.platform", "--home", self.home, *args],
                             cwd=self.work, capture_output=True, text=True, timeout=180, env=self.env)
        if check:
            self.assertEqual(got.returncode, 0, got.stderr)
        return got

    def http(self, method: str, path: str, body=None):
        port = int(self.url.rstrip("/").rsplit(":", 1)[1])
        if (method, path) == ("GET", "/api/sessions"):        # as the home lists them (the route went in step 15.0)
            return page_calls.sessions(port)
        if method == "POST" and path in ("/api/terminal", "/api/terminal/input", "/api/send", "/api/stop"):
            code, got = page_calls.ask(port, path, body or {})  # an agent's pane's: the system tier's since step 15.0
            if code != 200:
                raise AssertionError(f"{path}: {code} {got!r}")
            return got
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path.lstrip("/"), data=data, method=method,
                                     headers={"content-type": "application/json"} if data else {})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
        return json.loads(raw) if raw else {}

    def held(self) -> dict:
        client = sv.connect(self.home)
        try:
            return {p["name"]: p for p in client.list()}
        finally:
            client.close()

    def start(self, *also: str) -> None:
        self.galaxia("start", "--port", str(self.port), "--no-open", "--no-build", "--no-first-run", *also)

    def terminal(self) -> tuple:
        sid = self.http("POST", "/api/sessions", {"gatherer": "g", "cwd": self.work, "harness": "claude"})["session_id"]
        self.http("POST", "/api/terminal", {"session_id": sid, "cols": 100, "rows": 30})
        stream = Stream(self.url, sid)
        self.assertTrue(stream.has(b"standing in"))
        return sid, stream

    def agent_pid(self, sid: str) -> int:
        return next(p["pid"] for p in self.held().values() if (p.get("labels") or {}).get("session") == sid)


class SupervisedTest(Supervised):
    """start, stop, restart and status, each part of what runs (module doc)."""

    def test_the_log_service_restarts_alone_and_its_writers_go_on(self):
        """Step 19: `galaxia restart --log` starts the log service again, the rest left running; the agent service
        follows it again, and an event stored after is told to the agent's stream as before."""
        self.start()
        before = self.held()["log"]["pid"]
        self.galaxia("restart", "--log")
        procs = self.held()
        self.assertNotEqual(procs["log"]["pid"], before)
        self.assertEqual(procs["log"]["state"], "running")
        from galaxia.core.clients import log as log_client
        self.assertTrue(log_client.ping(homes.log_socket(self.home)))
        self.assertTrue(all(procs[n]["state"] == "running" for n in ("agents", "web", "context")))
        self.assertEqual(os.path.realpath(self.http("GET", "/api/home").get("home")), os.path.realpath(self.home))

    def test_the_supervisor_runs_the_platform_and_holds_the_agents_terminals(self):
        self.start()
        procs = self.held()
        self.assertEqual({n for n in procs if not n.startswith(("p", "app-"))},       # (app-<name>: the platform's
                         {"log", "agents", "web", "context", "source-file_activity",     # apps' backends, step 23)
                          "machines"} |                                                   # (core's machines: 23.1)
                         {f"context.{n}" for n in range(1, 5)})                      # (the context pool's: 22.2)
        self.assertTrue(all(procs[n]["owner"] == "web" for n in procs if n.startswith("app-")))   # (the platform's own)
        self.assertTrue(all(procs[n]["state"] == "running" for n in ("log", "agents", "web", "context")))
        self.assertTrue(os.path.exists(homes.context_socket(self.home)))
        self.assertTrue(os.path.exists(homes.log_socket(self.home)))          # the home's one writer of events
        sid, stream = self.terminal()
        kept = len(stream.data)
        self.http("POST", "/api/terminal/input", {"session_id": sid, "data": "q"})
        self.assertTrue(stream.has(b"[got q]", kept))
        listed = next(p for p in self.held().values() if (p.get("labels") or {}).get("session") == sid)
        self.assertEqual((listed["terminal"], listed["owner"], listed["labels"]["kind"]), (True, "agents", "terminal"))
        status = self.galaxia("status").stdout
        self.assertIn("supervisor:    pid", status)
        self.assertIn("1 running (1 terminals", status)

    def test_the_agent_service_restarts_without_ending_an_agent(self):
        self.start()
        sid, stream = self.terminal()
        pid, service = self.agent_pid(sid), self.held()["agents"]["pid"]
        kept = len(stream.data)
        said = self.galaxia("restart", "--agents").stderr
        self.assertIn("its agents went on", said)
        self.assertNotEqual(self.held()["agents"]["pid"], service)
        # a message sent at once goes in once its screen is drawn whole again: the stub draws it at each resize
        self.http("POST", "/api/send", {"session_id": sid, "text": "after the restart"})
        self.assertTrue(stream.has(b"after the restart", kept))          # the page's stream went on through it
        resized = stream.data.find(b"[resized", kept)
        self.assertGreaterEqual(resized, 0)
        self.assertLess(resized, stream.data.find(b"after the restart", kept))
        self.assertEqual(self.agent_pid(sid), pid)                      # the same process: never ended
        session = next(s for s in self.http("GET", "/api/sessions") if s["session_id"] == sid)
        self.assertEqual(session["status"], "terminal")
        with open(os.path.join(self.home, "agents", "logs", f"{sid}.log")) as fh:
            log = fh.read()
        self.assertIn("taken back after the agent service restarted", log)
        self.assertNotIn("terminal exited", log)

    def test_an_end_while_the_agent_service_was_away_is_recorded_as_it_starts_again(self):
        self.start()
        sid, stream = self.terminal()
        client = sv.connect(self.home)
        try:
            client.stop("agents")                                       # (the service away, not started again)
            client.wait("agents", 30)
            name = next(p["name"] for p in client.list() if (p.get("labels") or {}).get("session") == sid)
            client.input(name, b"\x04")                                 # Ctrl-D: the stub ends meanwhile
            self.assertEqual(client.wait(name, 20), 0)
            client.restart("agents")
        finally:
            client.close()
        session = until(lambda: next((s for s in self.http("GET", "/api/sessions") if s["session_id"] == sid
                                      and s["status"] == "stopped"), None))
        self.assertIsNotNone(session)
        self.assertFalse([p for p in self.held().values() if (p.get("labels") or {}).get("session") == sid])

    def test_galaxia_restart_restarts_the_web_server_alone(self):
        self.start()
        sid, _ = self.terminal()
        pid, service, web = self.agent_pid(sid), self.held()["agents"]["pid"], self.held()["web"]["pid"]
        self.galaxia("restart")
        procs = self.held()
        self.assertNotEqual(procs["web"]["pid"], web)
        self.assertEqual((procs["agents"]["pid"], self.agent_pid(sid)), (service, pid))
        self.assertTrue(any(s["session_id"] == sid for s in self.http("GET", "/api/sessions")))

    def test_stop_leaves_the_agents_and_stop_all_ends_everything(self):
        self.start()
        sid, _ = self.terminal()
        pid = self.agent_pid(sid)
        self.assertIn("its agents go on running", self.galaxia("stop").stderr)
        self.assertEqual(self.held()["web"]["state"], "exited")
        os.kill(pid, 0)                                                 # still running
        self.start()                                                    # the web server again, on the same supervisor
        self.assertEqual(self.agent_pid(sid), pid)
        pids = [p["pid"] for p in self.held().values()]
        self.galaxia("stop", "--all")
        self.supervisor.wait(30)
        for p in pids:
            with self.assertRaises(ProcessLookupError):
                os.kill(p, 0)
        self.assertIsNone(sv.running(self.home))
        self.assertFalse(os.path.exists(homes.supervisor_socket(self.home)))

    def test_a_headless_agent_goes_on_through_a_restart_too(self):
        with open(os.path.join(self.home, "config.toml"), "a") as fh:
            fh.write('\n[agents]\nchat = "headless"\n')
        self.start()
        sid = self.http("POST", "/api/sessions", {"gatherer": "g", "cwd": self.work, "harness": "claude"})["session_id"]

        def turns():
            return next(s for s in self.http("GET", "/api/sessions") if s["session_id"] == sid)
        self.http("POST", "/api/send", {"session_id": sid, "text": "one"})
        self.assertTrue(until(lambda: turns()["turns"] >= 1 and turns()["status"] == "idle"), turns())
        pid = self.agent_pid(sid)
        listed = next(p for p in self.held().values() if (p.get("labels") or {}).get("session") == sid)
        self.assertEqual((listed["terminal"], listed["labels"]["kind"]), (False, "headless"))
        self.galaxia("restart", "--agents")
        self.http("POST", "/api/send", {"session_id": sid, "text": "two"})
        self.assertTrue(until(lambda: turns()["turns"] >= 2 and turns()["status"] == "idle"), turns())
        self.assertEqual(self.agent_pid(sid), pid)                      # the same process: its next turn its own

    def test_the_context_service_restarts_alone(self):
        """`galaxia restart --context`: its pool's front and workers started again on the code on disk, the rest left
        running."""
        self.start()
        sid, _ = self.terminal()
        held = self.held()
        pid = self.agent_pid(sid)
        before = {n: held[n]["pid"] for n in held if n == "context" or n.startswith("context.")}
        self.assertEqual(len(before), 5)
        self.assertIn("the context service runs again", self.galaxia("restart", "--context").stderr)
        now = self.held()
        self.assertTrue(all(now[n]["pid"] != before[n] and now[n]["state"] == "running" for n in before), now)
        from galaxia.utils import rpc
        self.assertTrue(until(lambda: rpc.ping(homes.context_socket(self.home))))
        self.assertEqual(self.agent_pid(sid), pid)
        self.assertEqual(self.held()["agents"]["pid"], held["agents"]["pid"])

    def test_start_refuses_beside_an_agent_daemon_outside_a_supervisor(self):
        self.galaxia("stop", "--all")
        self.supervisor.wait(30)
        from galaxia.agents.service import files as wire
        daemon = subprocess.Popen([sys.executable, "-P", "-m", "galaxia.agents.service", "--home", self.home,
                                   "--no-live-updates"], env=self.env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            self.assertTrue(until(lambda: wire.running(self.home)))
            got = self.galaxia("start", "--port", str(self.port), "--no-open", "--no-build", check=False)
            self.assertEqual(got.returncode, 1)
            self.assertIn("outside a supervisor", got.stderr)
            self.assertIsNone(sv.running(self.home))
        finally:
            wire.stop(self.home)
            daemon.wait(30)

    def test_a_copied_home_never_starts_a_real_harness(self):
        self.galaxia("stop", "--all")
        self.supervisor.wait(30)
        with open(os.path.join(self.home, homes.COPY_MARK), "w") as fh:
            json.dump({"of": "a real home"}, fh)
        self.env["GALAXIA_STUB_HARNESS"] = "0"                          # told to run the real one: refused all the same
        self.supervisor = sv.start(self.home, watch_stdin=True, env=self.env)
        self.start()
        sid, stream = self.terminal()
        self.assertIn(b"the stub, standing in for claude", stream.data)


def _ts_problem() -> str:
    """Why the TypeScript platform cannot run here (no Node 22.13, its bundle not built), or ""."""
    from galaxia.cli import supervised
    return supervised.ts_problem(build=False) or ""


class PlatformChoiceTest(Supervised):
    """Which platform the web service runs (galaxia/cli/supervised.py: `--platform`, config.toml's [platform] server,
    a trial kept): switched from the Python one to the TypeScript one and back by `galaxia restart --web --platform`,
    an agent's terminal going on through both -- the same process, typed into through each platform -- a panel of an
    instance opened before connecting again at once, and `galaxia status` saying which; config.toml's choice at a start; a wrong one refused; `galaxia start --out` on either."""

    def setUp(self):
        why = _ts_problem()
        if why:
            self.skipTest(why)
        super().setUp()
        for k in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):   # (`galaxia apps install` in an agent's shell asks
            self.env.pop(k, None)                                  # its user first: this test's is no agent's)

    def platform_now(self) -> tuple:
        labels = self.held()["web"].get("labels") or {}
        return labels.get("platform"), labels.get("platform_by")

    def panel(self, instance: str):
        """A panel of Notepad's `instance`, connected on its app's port (ConnectionError: refused)."""
        import types
        from application_layer.testing import Panel
        with open(os.path.join(self.home, "app_ports.json")) as fh:
            port = int(json.load(fh)["notepad"])
        return Panel(port=port, origin=f"http://127.0.0.1:{port}", timeout=20,
                     instance=types.SimpleNamespace(gatherer="g", id=instance, app="notepad"))

    def test_restart_switches_the_platform_and_back_its_agents_going_on(self):
        self.start("--platform", "python")                             # (the Python one by name: the default is TS)
        self.assertEqual(self.platform_now(), ("python", "--platform"))
        self.galaxia("apps", "install", os.path.join(ROOT, "tests", "apps", "notepad"), "--yes")
        instance = self.http("POST", "/api/apps/open", {"app": "notepad", "gatherer": "g", "folder": self.work})["id"]
        self.panel(instance).close()
        sid, stream = self.terminal()
        pid, service, web = self.agent_pid(sid), self.held()["agents"]["pid"], self.held()["web"]["pid"]
        said = self.galaxia("restart", "--web", "--platform", "ts").stderr
        self.assertIn("the TypeScript platform in the Python platform's place", said)
        self.assertEqual(self.platform_now(), ("ts", "--platform"))
        self.assertNotEqual(self.held()["web"]["pid"], web)
        self.assertEqual((self.held()["agents"]["pid"], self.agent_pid(sid)), (service, pid))
        self.assertIn("the TypeScript platform (--platform)", self.galaxia("status").stdout)
        self.panel(instance).close()        # (its group read as its panel connects: the first ask of it here)
        stream = Stream(self.url, sid)                                  # the page's stream again, on the new platform
        self.assertTrue(stream.has(b"standing in"))
        kept = len(stream.data)
        self.http("POST", "/api/terminal/input", {"session_id": sid, "data": "t"})
        self.assertTrue(stream.has(b"[got t]", kept))
        self.galaxia("restart", "--web")                                # (an update's restart: the trial kept)
        self.assertEqual(self.platform_now(), ("ts", "--platform"))
        self.galaxia("stop")
        self.start()                                                    # (and a stop and start)
        self.assertEqual(self.platform_now(), ("ts", "--platform"))
        self.galaxia("restart", "--web", "--platform", "python")
        self.assertEqual(self.platform_now(), ("python", "--platform"))
        self.assertEqual(self.agent_pid(sid), pid)
        stream = Stream(self.url, sid)
        self.assertTrue(stream.has(b"standing in"))
        kept = len(stream.data)
        self.http("POST", "/api/terminal/input", {"session_id": sid, "data": "p"})
        self.assertTrue(stream.has(b"[got p]", kept))
        self.assertIn("the Python platform (--platform)", self.galaxia("status").stdout)

    def test_config_names_the_platform_and_a_wrong_one_is_refused(self):
        with open(os.path.join(self.home, "config.toml"), "a") as fh:
            fh.write('\n[platform]\nserver = "ts"\n')
        self.start()
        self.assertEqual(self.platform_now(), ("ts", "config"))
        self.assertEqual(os.path.realpath(self.http("GET", "/api/home")["home"]), os.path.realpath(self.home))
        got = self.galaxia("start", "--port", str(self.port), "--no-open", "--no-build", "--platform", "python",
                           check=False)
        self.assertEqual(got.returncode, 1)
        self.assertIn("galaxia restart --web --platform python", got.stderr)
        got = self.galaxia("restart", "--web", "--platform", "rust", check=False)
        self.assertNotEqual(got.returncode, 0)
        got = self.galaxia("restart", "--agents", "--platform", "ts", check=False)
        self.assertIn("--platform is the web server's", got.stderr)
        self.galaxia("stop")
        with open(os.path.join(self.home, "config.toml"), "a") as fh:
            fh.write('\n')
        text = open(os.path.join(self.home, "config.toml")).read().replace('server = "ts"', 'server = "go"')
        with open(os.path.join(self.home, "config.toml"), "w") as fh:
            fh.write(text)
        got = self.galaxia("start", "--port", str(self.port), "--no-open", "--no-build", check=False)
        self.assertEqual(got.returncode, 1)
        self.assertIn("[platform] server = 'go': one of python, ts", got.stderr)

    def test_out_on_either_platform(self):
        self.start()
        self.assertEqual(self.platform_now(), ("ts", "default"))      # (step 15.11: the TypeScript one by default)
        for platform in ("python", "ts"):
            out = os.path.join(self.tmp, f"{platform}.html")
            got = self.galaxia("start", "--out", out, "--no-build", "--platform", platform)
            self.assertIn(f"wrote {out}", got.stdout)
            with open(out, encoding="utf-8") as fh:
                self.assertIn("window.AG_SNAPSHOT = {", fh.read())


if __name__ == "__main__":
    unittest.main()
