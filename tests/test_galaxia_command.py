"""`galaxia`, the platform's one command (application_layer/cli): its help says what each command does, the platform's;
`galaxia home` names the homes; with no platform running, `status` says so, `stop` has none to stop and ag's commands
are not run; and a real platform on the test's home, started by `galaxia start` (its supervisor, the agent service and
the web server), is found by `status`, named where ag finds it (<home>/run/address.json), asked through ag's own
commands (`galaxia apps list`, `galaxia tasks`), and stopped by `galaxia stop`, its files taken back."""
import json
import os
import socket
import subprocess
import sys
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.testing import HomeBase  # noqa: E402


def galaxia(*args, env=None, timeout=120) -> subprocess.CompletedProcess:
    """`galaxia <args>`, as its console script runs it (this checkout's), in the test's environment."""
    return subprocess.run([sys.executable, "-m", "galaxia.cli.platform", *args], cwd=ROOT, capture_output=True,
                          text=True, timeout=timeout, env={**os.environ, "PYTHONPATH": ROOT, **(env or {})})


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class HelpTest(unittest.TestCase):
    def test_it_says_its_commands_and_names_itself_the_platform(self):
        got = galaxia("--help")
        self.assertEqual(got.returncode, 0, got.stderr)
        for command in ("galaxia [start]", "galaxia stop", "galaxia restart", "galaxia status", "galaxia apps",
                        "galaxia actors | tasks | groups", "galaxia home"):
            self.assertIn(command, got.stdout)
        self.assertIn("platform", got.stdout)
        self.assertNotIn("dashboard", got.stdout.lower())                 # its name before, never
        self.assertIn("the platform", galaxia("stop", "--help").stdout)
        self.assertIn("platform", galaxia("restart", "--help").stdout)
        got = galaxia("nonesuch")
        self.assertEqual((got.returncode, got.stderr.split(":")[0]), (2, "galaxia"))


class OnAHomeTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.extra = {"GALAXIA_APPS_INDEX": ""}             # no first run's installs

    def address_file(self) -> str:
        """Where the platform serving the home says it listens (core's home.py's `address_file`)."""
        return os.path.join(self.home, "run", "address.json")

    def serves(self, url: str) -> bool:
        """Whether the server at `url` (ending in "/") is the platform of the test's home: its /api/home says so."""
        try:
            with urllib.request.urlopen(url + "api/home", timeout=2) as answer:
                return os.path.realpath(json.load(answer).get("home") or "") == os.path.realpath(self.home)
        except (OSError, ValueError, AttributeError):
            return False

    def test_home_names_galaxia_s_home(self):
        got = galaxia("--home", self.home, "home")
        self.assertEqual([line.split("\t")[0] for line in got.stdout.splitlines()], [self.home])    # one home (step 21)
        got = galaxia("home", env={"GALAXIA_HOME": self.home, "AG_HOME": "/the/user/s/.ag"})     # never AG_HOME
        self.assertEqual(got.stdout.split("\t")[0], self.home)

    def test_with_none_running_status_says_so_stop_has_none_and_ag_s_commands_are_not_run(self):
        got = galaxia("status")
        self.assertEqual(got.returncode, 1)
        self.assertIn("platform:      not running", got.stdout)
        got = galaxia("stop")
        self.assertEqual((got.returncode, got.stderr.strip()), (0, f"galaxia: no platform runs on {self.home}"))
        got = galaxia("actors", "--as", "c1")
        self.assertEqual(got.returncode, 1)
        self.assertIn(f"no platform runs on {self.home}", got.stderr)
        self.assertEqual(galaxia("actors", "--help").returncode, 0)          # its help, all the same

    def test_ag_s_commands_run_this_python_s_ag_in_a_checkout_of_another(self):
        """`galaxia actors` in a folder holding another ag's package (a checkout of actor-gatherer's): this Python's
        ag runs, as its console script would be run there (-P: no working directory on its path), not that one."""
        other = os.path.join(self.tmp.name, "other")
        imported = os.path.join(self.tmp.name, "imported.log")
        os.makedirs(os.path.join(other, "ag", "cli"))
        for part in (("__init__.py",), ("cli", "__init__.py"), ("cli", "__main__.py")):
            with open(os.path.join(other, "ag", *part), "w") as fh:
                fh.write(f"open({imported!r}, 'a').write(__file__ + '\\n')\nraise SystemExit(7)\n")
        own = subprocess.run([sys.executable, "-E", "-P", "-m", "galaxia.cli", "actors", "--help"], cwd=self.tmp.name,
                             capture_output=True, text=True, timeout=60)
        got = subprocess.run([sys.executable, "-P", "-m", "galaxia.cli.platform", "actors", "--help"], cwd=other,
                             capture_output=True, text=True, timeout=120, env={**os.environ, "PYTHONPATH": ROOT})
        self.assertEqual((got.returncode, got.stdout), (0, own.stdout), got.stderr)
        self.assertFalse(os.path.exists(imported), "the other ag ran")

    def test_a_platform_started_is_found_asked_through_ag_and_stopped(self):
        port = free_port()
        self.before_home_goes(lambda: galaxia("stop", "--all", env=self.extra))   # its supervisor, and all it runs
        got = galaxia("start", "--port", str(port), "--no-open", "--no-build", "--no-first-run", env=self.extra,
                      timeout=180)                                          # returns once the platform answers
        self.assertEqual(got.returncode, 0, got.stderr)
        url = f"http://127.0.0.1:{port}"
        self.assertTrue(self.serves(url + "/"))
        with open(self.address_file(), encoding="utf-8") as fh:               # run/address.json: by which it is found
            said = json.load(fh)
        self.assertEqual(said["url"], url)
        got = galaxia("status")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        self.assertIn(f"platform:      {url} (pid {said['pid']})", got.stdout)
        got = galaxia("apps", "list")                                             # `galaxia apps list --all`, on this home
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("Settings", got.stdout)
        got = galaxia("tasks", "--as", "c1")                       # `galaxia tasks`, as an actor of the home: the platform
        self.assertIn("c1: not an actor this", got.stdout + got.stderr)  # asked, which runs none of them (it answers)
        got = galaxia("stop")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn(f"stopped the platform at {url}/; its agents go on running", got.stderr)
        self.assertFalse(self.serves(url + "/"))
        self.assertFalse(os.path.exists(self.address_file()))


if __name__ == "__main__":
    unittest.main()
