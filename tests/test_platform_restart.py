"""`galaxia restart` (galaxia/cli/restart.py): the home's platform, a real process on a scratch home, stopped and
started again where it was -- by a process of its own, which finishes even when the command's terminal closes under it --
or started when none runs; a pid the address file names but no platform of the home answers for is never stopped."""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.service import where  # noqa: E402
from application_layer.server import galaxia_home  # noqa: E402
from galaxia.cli import restart  # noqa: E402
from galaxia.utils.processes import running  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(check, timeout=60.0):
    until = time.time() + timeout
    while time.time() < until:
        got = check()
        if got:
            return got
        time.sleep(0.1)
    raise AssertionError(f"not so in {timeout} s")


class RestartTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = os.path.realpath(self.tmp.name)
        self.home, self.work = os.path.join(base, "home"), os.path.join(base, "work")   # Galaxia's home, ag's its ag/
        os.makedirs(self.work)
        self.addCleanup(where.point_at, where.point_at(self.home))
        self.children = []                     # the platforms the test started itself
        self.started = []                      # pids of those a restart started, to stop after the test

    def tearDown(self):
        for proc in self.children:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(20)
        for pid in {*self.started, self.address().get("pid")} - {p.pid for p in self.children}:
            if pid and running(pid):
                os.kill(pid, signal.SIGTERM)
                wait_for(lambda: not running(pid), 20)
        self.tmp.cleanup()

    def address(self) -> dict:
        try:
            with open(galaxia_home.address_file(), encoding="utf-8") as fh:
                return json.load(fh)
        except OSError:
            return {}

    def platform(self, port):
        """A platform of the scratch home on `port`, run from the scratch work folder: up once it answers."""
        proc = subprocess.Popen([sys.executable, "-m", "application_layer.server", "--home", self.home, "--port", str(port),
                                 "--no-open"], cwd=self.work,
                                env={**os.environ, "PYTHONPATH": REPO, "GALAXIA_AGENT_API": "in-process",
                                     "GALAXIA_APPS_INDEX": ""},               # its first run: nothing to install
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        self.children.append(proc)
        wait_for(lambda: galaxia_home.serves(f"http://127.0.0.1:{port}/", timeout=2))
        return proc

    def restart(self, *args):
        with unittest.mock.patch.dict(os.environ, {"PYTHONPATH": REPO, "GALAXIA_AGENT_API": "in-process",
                                                   "GALAXIA_APPS_INDEX": ""}):
            return restart.main(["--home", self.home, *args])

    def test_the_running_platform_is_stopped_and_started_again_where_it_was(self):
        port = free_port()
        old = self.platform(port)
        kept = self.address()
        self.assertEqual((kept["pid"], kept["cwd"], kept["host"]), (old.pid, self.work, "127.0.0.1"))
        self.assertEqual(self.restart(), 0)
        self.assertEqual(old.wait(5), 0)                              # stopped as Ctrl-C stops it, not killed
        new = self.address()
        self.assertNotEqual(new["pid"], old.pid)
        self.assertTrue(running(new["pid"]))
        self.assertEqual((new["url"], new["cwd"]), (f"http://127.0.0.1:{port}", self.work))   # where it was
        self.assertTrue(galaxia_home.serves(f"http://127.0.0.1:{port}/"))
        with open(os.path.join(galaxia_home.logs_folder(), restart.LOG), encoding="utf-8") as fh:
            self.assertIn(f"{restart.MARK} started again: http://127.0.0.1:{port}/ (pid {new['pid']}", fh.read())

    def test_the_restart_finishes_when_its_caller_is_killed_with_the_old_platform(self):
        port = free_port()
        old = self.platform(port)
        caller = subprocess.Popen([sys.executable, "-m", "galaxia.cli.platform", "restart", "--home", self.home],
                                  cwd=REPO, env={**os.environ, "PYTHONPATH": REPO, "GALAXIA_AGENT_API": "in-process",
                                                 "GALAXIA_APPS_INDEX": ""},   # as restart() has it: no first run's apps
                                  stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        wait_for(lambda: old.poll() is not None, 40)
        os.killpg(caller.pid, signal.SIGKILL)                 # as a terminal the old one ran closes, with its command
        caller.wait(5)
        new = wait_for(lambda: (a := self.address()).get("pid") not in (None, old.pid) and a)
        self.started.append(new["pid"])
        wait_for(lambda: galaxia_home.serves(f"http://127.0.0.1:{port}/", timeout=2))
        self.assertEqual(new["cwd"], self.work)

    def test_with_none_running_one_is_started(self):
        port = free_port()
        self.assertEqual(self.restart("--port", str(port)), 0)
        self.started.append(self.address()["pid"])
        self.assertTrue(galaxia_home.serves(f"http://127.0.0.1:{port}/"))

    def test_a_pid_the_file_names_is_left_alone_when_no_platform_of_the_home_answers_for_it(self):
        other = subprocess.Popen(["sleep", "60"])            # the file's pid, reused by another program
        self.addCleanup(other.kill)
        port = free_port()
        os.makedirs(os.path.dirname(galaxia_home.address_file()))
        with open(galaxia_home.address_file(), "w", encoding="utf-8") as fh:
            json.dump({"url": f"http://127.0.0.1:{port}", "pid": other.pid}, fh)
        self.assertEqual(restart.running(), (None, None))
        self.assertEqual(self.restart("--port", str(port)), 0)  # one started, the other program untouched
        self.started.append(self.address()["pid"])
        self.assertIsNone(other.poll())

    def test_a_platform_of_the_home_the_file_does_not_name_is_said_not_started_over(self):
        port = free_port()
        old = self.platform(port)
        os.remove(galaxia_home.address_file())                  # as another platform of the home, stopping, took it away
        self.assertEqual(self.restart("--port", str(port)), 1)
        self.assertIsNone(old.poll())
        self.assertFalse(os.path.exists(os.path.join(galaxia_home.logs_folder(), restart.LOG)))   # nothing was started

    def test_a_platform_older_than_the_file_s_cwd_is_started_in_its_process_s_directory(self):
        port = free_port()
        old = self.platform(port)
        with open(galaxia_home.address_file(), "w", encoding="utf-8") as fh:   # as written before it kept host and cwd
            json.dump({"url": f"http://127.0.0.1:{port}", "pid": old.pid}, fh)
        self.assertEqual(restart.where(restart.running()[0], None, None), ("127.0.0.1", port, self.work))

    def test_the_new_one_s_environment_is_not_an_actor_s(self):
        hooked = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:4113/h/g/l/1", "GALAXIA_AGENT": "a1", "CLAUDECODE": "1",
                  "GALAXIA_PLATFORM": "http://127.0.0.1:4200", "GALAXIA_STUB_HARNESS": "1"}
        from galaxia.agents.execution.runtime import launch           # (no ag of this Python's own put first on its PATH here)
        with unittest.mock.patch.dict(os.environ, hooked), unittest.mock.patch.object(launch, "own_ag", return_value=None):
            env = restart.environ()
        for name in ("ANTHROPIC_BASE_URL", "GALAXIA_AGENT", "CLAUDECODE", "GALAXIA_PLATFORM"):
            self.assertNotIn(name, env)
        self.assertEqual((env["GALAXIA_STUB_HARNESS"], env["GALAXIA_HOME"]), ("1", self.home))   # one home
        self.assertEqual(env["PATH"], os.environ["PATH"])

    def test_what_ties_a_process_to_an_actor_is_what_the_agent_layer_sets(self):
        """The names the agent service gives the application (service/environment.py) are those the runtime sets in each agent's
        environment and ag's commands read."""
        from galaxia.cli import actors
        from galaxia.agents.service import environment
        from galaxia.agents.execution.runtime import sessions
        from galaxia.agents.model.agent import Agent
        self.assertEqual((environment.ACTOR_VAR, environment.PLATFORM_VAR), (sessions.ACTOR_VAR, sessions.PLATFORM_VAR))
        self.assertIn(environment.ACTOR_VAR, actors.ACTOR_VARS)
        self.assertEqual(environment.PLATFORM_VAR, actors.PLATFORM_VAR)
        env = sessions.actor_env(Agent.from_session({"session_id": "a1", "harness": "claude"}), {"PATH": "/bin"})
        self.assertEqual(environment.without_agent(env), sessions.agent_env({"PATH": "/bin"}))


class CommandTest(unittest.TestCase):
    def test_its_help_says_what_it_does_and_runs_nothing(self):
        with unittest.mock.patch.object(restart, "running") as running, unittest.mock.patch("sys.stdout"), \
                self.assertRaises(SystemExit) as stopped:
            restart.main(["--help"])
        self.assertEqual(stopped.exception.code, 0)
        running.assert_not_called()


if __name__ == "__main__":
    unittest.main()
