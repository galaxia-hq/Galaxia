# Dies with the Python server: its own internals (tests/platform_conformance/sorted.py; DESIGN.md, "Step 15", 6.2).
"""Galaxia's own home (DESIGN.md, "As built (Galaxia's own home)"; application_layer/server/galaxia_home.py: its
layout): GALAXIA_HOME, else ~/.galaxia, or the one pointed at -- never AG_HOME nor ~/.ag -- one home since step 21, and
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
from galaxia.agents.service import files as agent_service, where  # noqa: E402
from application_layer.installer import finding, first_run, installing  # noqa: E402
from application_layer.server import galaxia_home, store  # noqa: E402
from galaxia.agents import db as agent_store  # noqa: E402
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
    def test_one_home_laid_out_as_step_21_s(self):
        h = self.home
        self.assertEqual((where.home(), where.ag_home(), home.GALAXIA, home.HOME), (h, h, h, h))
        self.assertEqual((home.group_file("g"), home.log_db(h), home.context_db(h)),
                         (f"{h}/groups/g.toml", f"{h}/log.db", f"{h}/agents/context.db"))
        self.assertEqual((galaxia_home.home(), store.path(), galaxia_home.settings_file(), galaxia_home.address_file(),
                          galaxia_home.token_file(), galaxia_home.logs_folder()),
                         (h, f"{h}/galaxia.db", f"{h}/app_settings.json", f"{h}/run/address.json",
                          f"{h}/run/desktop-token", f"{h}/logs"))
        self.assertEqual((finding.apps_dir(h), installing.data_path(h, "notes"), first_run.mark_path(h)),
                         (f"{h}/apps", f"{h}/apps/notes/data", f"{h}/first_run.json"))
        self.assertEqual((own.agent_folder(), agent_store.path(), own.coordinator_instructions_file()),
                         (f"{h}/agents", f"{h}/agents/agents.db", f"{h}/agents/coordinator.md"))
        self.assertEqual(agent_service.paths(h), {"socket": f"{h}/run/galaxia.sock", "lock": f"{h}/run/agents.lock",
                                         "pid": f"{h}/run/agents.pid", "log": f"{h}/logs/agents.log"})

    def test_the_agents_it_starts_are_told_its_home(self):
        from galaxia.agents.execution.runtime import sessions
        env = sessions.agent_env({"PATH": "/bin", "GALAXIA_HOME": "/the/user/s/other"})
        self.assertEqual(env["GALAXIA_HOME"], self.home)

    def test_the_home_read_names_galaxia_s_home(self):
        from galaxia.agents.knowledge.agents import home as view_home
        self.assertEqual(view_home.home([])["home"], self.home)                     # /api/home's, as the desktop app asks


class DefaultTest(unittest.TestCase):
    def where(self, env: dict) -> list:
        """Galaxia's home and ag's, as a process started in `env` has them (HOME a folder of the test's: ~ is it)."""
        user = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(user, ignore_errors=True))
        env = {k: v for k, v in os.environ.items() if k not in ("GALAXIA_HOME", "AG_HOME")} | env | {"HOME": user}
        got = subprocess.run([sys.executable, "-c", "from galaxia.agents.service import where; "
                              "print(where.home()); print(where.ag_home())"],
                             cwd=ROOT, env={**env, "PYTHONPATH": ROOT}, capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        return [p.replace(os.path.realpath(user), "~").replace(user, "~") for p in got.stdout.split()]

    def test_galaxia_home_else_dot_galaxia_never_ag_home(self):
        self.assertEqual(self.where({}), ["~/.galaxia", "~/.galaxia"])                       # one home (step 21)
        self.assertEqual(self.where({"AG_HOME": "/the/user/s/.ag"}), ["~/.galaxia", "~/.galaxia"])
        self.assertEqual(self.where({"GALAXIA_HOME": "/g/h", "AG_HOME": "/the/user/s/.ag"}), ["/g/h", "/g/h"])


class PlatformNamedTest(HomeTest):
    """The platform names where it listens in the home's run/address.json as it starts, and takes it back as it stops:
    where `galaxia actors` and agapps outside an agent find it (an agent's GALAXIA_PLATFORM first)."""

    def test_galaxia_s_clients_find_the_platform_the_home_names(self):
        from galaxia.cli import actors
        from galaxia.cli.pylib import agapps
        url = "http://127.0.0.1:54111"
        with unittest.mock.patch.dict(os.environ, {"GALAXIA_HOME": self.home}):
            os.environ.pop("GALAXIA_PLATFORM", None)
            self.assertEqual((actors.platform_url(), agapps.platform()), (None, None))
            self.assertEqual(galaxia_home.write_address(url + "/"), os.path.join(self.home, "run", "address.json"))
            self.assertEqual((actors.platform_url(), agapps.platform()), (url, url))
            os.environ["GALAXIA_PLATFORM"] = "http://127.0.0.1:54112/"               # the one that runs the agent: first
            self.assertEqual((actors.platform_url(), agapps.platform()), ("http://127.0.0.1:54112",) * 2)

if __name__ == "__main__":
    unittest.main()
