"""An app's pollers (its manifest's [[pollers]]): what Galaxia gives ag as one of its poller sources (pyproject.toml's
entry point `ag.pollers`, application_layer/installer/finding.py's `ag_pollers`), so that every gatherer of the home
runs an installed app's pollers, once, and none once the app is gone -- entries of ag's own catalog, as `<app>.<name>`,
built as any is and checked against the policy as any is."""

import os
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ag.ag_harness import home as ag_home  # noqa: E402
from ag.ag_harness.home import Home  # noqa: E402
from ag.ag_harness.store import paths  # noqa: E402
from application_layer.installer import finding  # noqa: E402

TICKETS = '''
from ag.ag_interface import Event, Poller


class TicketPoller(Poller):
    outputs = ("context_stream",)

    def __init__(self, ticket, cwd=""):
        self.ticket, self.cwd = ticket, cwd
        self.name = f"tickets:{ticket}"

    def poll(self, since, types):
        return []
'''


class AppPollerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "ag")          # ag's home: a Galaxia home's ag/
        self.saved = paths.TRACE_DIR, paths.AG_HOME
        paths.AG_HOME, paths.TRACE_DIR = self.root, os.path.join(self.root, "gatherers")
        ag_home._HOMES.clear()
        self.h = Home(self.root)
        self.folder = os.path.join(self.tmp.name, "apps", "tickets_app")   # installed in that Galaxia home
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "app.toml"), "w") as fh:
            fh.write(textwrap.dedent('''
                name = "tickets_app"
                label = "Tickets"
                version = "1"

                [[pollers]]
                name = "inbox"
                file = "inbox.py"
                class = "TicketPoller"
                args = { ticket = "77" }
            '''))
        with open(os.path.join(self.folder, "inbox.py"), "w") as fh:
            fh.write(TICKETS)

    def tearDown(self):
        paths.TRACE_DIR, paths.AG_HOME = self.saved
        ag_home._HOMES.clear()
        self.tmp.cleanup()

    def test_galaxia_is_one_of_ag_s_poller_sources(self):
        """Galaxia installed (pip install -e .), ag finds its entry point."""
        self.assertIn(("galaxia", finding.ag_pollers), ag_home.poller_sources())

    def test_an_app_s_poller_is_in_the_catalog_under_its_app_s_name(self):
        self.assertEqual(finding.ag_pollers(self.root),
                         {"tickets_app": {"tickets_app.inbox": {"class": "TicketPoller", "args": {"ticket": "77"},
                                                                "file": os.path.join(self.folder, "inbox.py")}}})
        self.h.ensure()
        spec = self.h.pollers()["tickets_app.inbox"]
        self.assertEqual((spec.cls, spec.args, spec.file), ("TicketPoller", {"ticket": "77"},
                                                            os.path.join(self.folder, "inbox.py")))
        self.assertEqual(self.h.problems(), [])

    def test_an_ag_home_that_is_not_a_galaxia_home_s_has_none_of_its_apps(self):
        """ag's home named otherwise -- the user's own ag's, ~/.ag -- is no Galaxia home's ag/: none of the apps of the
        folder it is in."""
        self.assertEqual(finding.ag_pollers(os.path.join(self.tmp.name, ".ag")), {})
        self.assertEqual(finding.ag_pollers(self.tmp.name), {})

    def test_every_gatherer_runs_an_installed_app_s_pollers_until_it_is_gone(self):
        self.h.ensure()
        self.h.gatherer("demo")
        pollers = lambda: [type(p).__name__ for p in self.h.gatherer_pollers("demo", "/w")]   # noqa: E731
        self.assertEqual(pollers(), ["FileChangePoller", "TicketPoller"])             # installed: on in every gatherer
        os.remove(os.path.join(self.folder, "app.toml"))                             # uninstalled: built again, without
        self.assertEqual(pollers(), ["FileChangePoller"])


if __name__ == "__main__":
    unittest.main()
