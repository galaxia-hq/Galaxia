"""Galaxia's data its own (DESIGN.md, "The end", step 13): what the application keeps is in <home>/galaxia/
(application_layer/server/galaxia_home.py), and what the agent layer keeps in its own folder there,
<home>/galaxia/agent_layer/ (home_kit/own.py); and ag finds Galaxia's dashboard by the address it keeps there."""
import json
import os
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent_layer.api import where  # noqa: E402
from application_layer.server import galaxia_home  # noqa: E402


class HomeTest(unittest.TestCase):
    """A home of the test's own, the agent layer (and so the application) pointed at it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "ag")
        self.was = where.point_at(self.home)
        self.addCleanup(where.point_at, self.was)
        self.addCleanup(self.tmp.cleanup)

    def own(self, *parts):
        return os.path.join(self.home, "galaxia", *parts)


class AgFindsGalaxiaTest(HomeTest):
    """Galaxia's copy of ag finds Galaxia's dashboard by the address it keeps in its own folder (galaxia_home's
    `write_address`) -- `ag actors` and agapps outside an agent (no AG_DASHBOARD), `ag home merge`'s check that nothing
    uses the home -- never by actor-gatherer's, <home>/dashboard/address.json, which names its own dashboard."""

    def test_ag_reads_the_address_galaxia_writes_and_not_actor_gatherer_s(self):
        from ag.ag_harness.store import merge, paths
        from ag.cli import actors
        from ag.cli.pylib import agapps
        from application_layer.testing.home import point_at
        self.addCleanup(setattr, paths, "TRACE_DIR", paths.TRACE_DIR)
        self.addCleanup(setattr, paths, "AG_HOME", paths.AG_HOME)
        point_at(self.home)                                                     # ag's paths too (merge's)
        os.makedirs(os.path.join(self.home, "dashboard"))
        with open(os.path.join(self.home, "dashboard", "address.json"), "w") as fh:   # actor-gatherer's dashboard's
            json.dump({"url": "http://127.0.0.1:4200", "pid": os.getpid()}, fh)
        with unittest.mock.patch.dict(os.environ, {"AG_HOME": self.home}):
            os.environ.pop("AG_DASHBOARD", None)
            self.assertIsNone(actors.dashboard_url())
            self.assertIsNone(agapps.dashboard())
            self.assertEqual(merge.busy(), [f"the dashboard (pid {os.getpid()})"])   # but merging sees every dashboard
            self.assertEqual(galaxia_home.write_address("http://127.0.0.1:54111/"), self.own("address.json"))
            self.assertEqual(actors.dashboard_url(), "http://127.0.0.1:54111")
            self.assertEqual(agapps.dashboard(), "http://127.0.0.1:54111")
            self.assertEqual(merge.busy(), [f"the dashboard (pid {os.getpid()})"])
            os.environ["AG_DASHBOARD"] = "http://127.0.0.1:54112/"               # the one that runs the agent: first
            self.assertEqual(actors.dashboard_url(), "http://127.0.0.1:54112")
            self.assertEqual(agapps.dashboard(), "http://127.0.0.1:54112")


if __name__ == "__main__":
    unittest.main()
