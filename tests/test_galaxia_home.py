"""Galaxia's own home (DESIGN.md, "As built (Galaxia's own home)"; application_layer/server/galaxia_home.py: its
layout): GALAXIA_HOME, else ~/.galaxia, or the one pointed at -- never GALAXIA_HOME nor ~/.galaxia -- ag's home its ag/, and
everything Galaxia keeps at its top: the application's database and files, the apps, the agent layer's own folder, the
daemon's files; the agents it starts told both; and the platform named where ag finds it, <home>/ag/platform.json, as it
serves."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from galaxia.agents.api import where, wire  # noqa: E402
from application_layer.installer import finding, first_run, installing  # noqa: E402
from application_layer.server import galaxia_home, store  # noqa: E402
from galaxia.agents.store import db as agent_store  # noqa: E402
from galaxia.core import home  # noqa: E402
from galaxia.core import home as own  # noqa: E402


class HomeTest(unittest.TestCase):
    """A Galaxia home of the test's own, the agent layer (and so the application) pointed at it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        self.was = where.point_at(self.home)
        self.addCleanup(where.point_at, self.was)
        self.addCleanup(self.tmp.cleanup)


class LayoutTest(HomeTest):
    def test_ag_s_home_is_its_ag_and_everything_galaxia_keeps_is_at_its_top(self):
        h = self.home
        self.assertEqual((where.home(), where.ag_home(), home.GALAXIA, home.HOME), (h, f"{h}/ag", h, f"{h}/ag"))
        self.assertEqual(home.group_dir("g"), f"{h}/ag/gatherers/g")                        # ag's, in its ag/
        self.assertEqual((galaxia_home.home(), store.path(), galaxia_home.settings_file(), galaxia_home.address_file(),
                          galaxia_home.token_file(), galaxia_home.logs_folder()),
                         (h, f"{h}/galaxia.db", f"{h}/app_settings.json", f"{h}/address.json", f"{h}/desktop-token",
                          f"{h}/logs"))
        self.assertEqual((finding.apps_dir(h), installing.data_path(h, "notes"), first_run.mark_path(h)),
                         (f"{h}/apps", f"{h}/apps/notes/data", f"{h}/first_run.json"))
        self.assertEqual((own.agent_folder(), agent_store.path(), own.coordinator_instructions_file()),
                         (f"{h}/agent_layer", f"{h}/agent_layer/agent.db", f"{h}/agent_layer/gatherer_agent.md"))
        self.assertEqual(wire.paths(h), {"socket": f"{h}/agent.sock", "lock": f"{h}/agent-daemon.lock",
                                         "pid": f"{h}/agent-daemon.pid", "log": f"{h}/logs/agent-daemon.log"})

    def test_the_agents_it_starts_are_told_both_homes(self):
        from galaxia.agents.runtime import sessions
        env = sessions.agent_env({"PATH": "/bin", "GALAXIA_HOME": "/the/user/s/.ag"})
        self.assertEqual((env["GALAXIA_HOME"], env["GALAXIA_HOME"]), (self.home, f"{self.home}/ag"))

    def test_the_home_read_names_galaxia_s_home(self):
        from galaxia.agents.view import home as view_home
        self.assertEqual(view_home.home([])["home"], self.home)                     # /api/home's, as the desktop app asks


class DefaultTest(unittest.TestCase):
    def where(self, env: dict) -> list:
        """Galaxia's home and ag's, as a process started in `env` has them (HOME a folder of the test's: ~ is it)."""
        user = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(user, ignore_errors=True))
        env = {k: v for k, v in os.environ.items() if k not in ("GALAXIA_HOME", "GALAXIA_HOME")} | env | {"HOME": user}
        got = subprocess.run([sys.executable, "-c", "from galaxia.agents.api import where; "
                              "print(where.home()); print(where.ag_home())"],
                             cwd=ROOT, env={**env, "PYTHONPATH": ROOT}, capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        return [p.replace(os.path.realpath(user), "~").replace(user, "~") for p in got.stdout.split()]

    def test_galaxia_home_else_dot_galaxia_never_ag_home(self):
        self.assertEqual(self.where({}), ["~/.galaxia", "~/.galaxia/ag"])
        self.assertEqual(self.where({"GALAXIA_HOME": "/the/user/s/.ag"}), ["~/.galaxia", "~/.galaxia/ag"])
        self.assertEqual(self.where({"GALAXIA_HOME": "/g/h", "GALAXIA_HOME": "/the/user/s/.ag"}), ["/g/h", "/g/h/ag"])


class PlatformNamedTest(HomeTest):
    """The platform names itself in ag's home, where ag finds it (ag's platform.py: <ag home>/platform.json) --
    `galaxia actors` and agapps outside an agent, `ag home merge`'s check that nothing uses the home -- and takes it back as
    it stops; ag reads nothing of Galaxia's own files (address.json)."""

    def test_ag_finds_the_platform_galaxia_names_and_nothing_else(self):
        from galaxia.agents.context.store import merge, paths
        from galaxia.cli import actors
        from galaxia.cli.pylib import agapps
        from application_layer.testing.home import point_at
        self.addCleanup(setattr, paths, "TRACE_DIR", paths.TRACE_DIR)
        self.addCleanup(setattr, paths, "GALAXIA_HOME", paths.HOME)
        point_at(self.home)                                                     # ag's paths too (merge's)
        url = "http://127.0.0.1:54111"
        with unittest.mock.patch.dict(os.environ, {"GALAXIA_HOME": where.ag_home()}):
            os.environ.pop("GALAXIA_PLATFORM", None)
            self.assertEqual(galaxia_home.write_address(url + "/"), os.path.join(self.home, "address.json"))
            self.assertEqual((actors.platform_url(), agapps.platform(), merge.busy()), (None, None, []))   # its own
            self.assertEqual(where.serving(url), os.path.join(self.home, "ag", "platform.json"))
            self.addCleanup(where.stopped, url)
            self.assertEqual((actors.platform_url(), agapps.platform()), (url, url))
            self.assertEqual(merge.busy(), [f"the platform at {url} (pid {os.getpid()})"])
            os.environ["GALAXIA_PLATFORM"] = "http://127.0.0.1:54112/"               # the one that runs the agent: first
            self.assertEqual((actors.platform_url(), agapps.platform()), ("http://127.0.0.1:54112",) * 2)
            where.stopped(url)
            self.assertFalse(os.path.exists(os.path.join(self.home, "ag", "platform.json")))

    def test_a_platform_serving_names_itself_and_takes_it_back_as_it_stops(self):
        from application_layer.server import server
        with unittest.mock.patch.dict(os.environ, {"GALAXIA_APPS_INDEX": ""}):
            httpd = server.serve("127.0.0.1", 0, live_updates=True)
        try:
            with open(os.path.join(self.home, "ag", "platform.json"), encoding="utf-8") as fh:
                said = json.load(fh)
            self.assertEqual((said["url"], said["pid"]), (httpd.url, os.getpid()))
            with open(galaxia_home.address_file(), encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["url"], httpd.url)
        finally:
            httpd.server_close()
        self.assertFalse(os.path.exists(os.path.join(self.home, "ag", "platform.json")))
        self.assertFalse(os.path.exists(galaxia_home.address_file()))


if __name__ == "__main__":
    unittest.main()
