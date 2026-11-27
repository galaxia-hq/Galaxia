"""The Launcher (apps/launcher: Galaxia's first party app of the new_tab slot, a new tab's page) in a dashboard: found
where Galaxia keeps its own (finding.SHIPPED) on any home, first party, listed with its slot and offered to no one; its
panel's connection bound to no instance -- as an agent pane's is: the page's own part, of no group -- its calls of the
system tier made as the compositor's are (the home followed, an actor started), and none it does not ask; an app of no
such slot connecting with no instance refused."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.installer import finding  # noqa: E402
from application_layer.testing import Dashboard, HomeBase, Panel  # noqa: E402
from galaxia_interface.manifest import load  # noqa: E402

LAUNCHER = os.path.join(finding.SHIPPED, "launcher")
NOTEPAD = os.path.join(ROOT, "tests", "apps", "notepad")


class ManifestTest(unittest.TestCase):
    def test_a_new_tab_s_page_asking_what_it_calls(self):
        m = load(LAUNCHER)
        self.assertEqual((m.name, m.slot, m.panel), ("launcher", "new_tab", "panel/dist/index.html"))
        self.assertTrue(finding.first_party(m))
        caps = {c for c, on in m.to_dict()["capabilities"].items() if on}
        self.assertEqual(caps, {"home", "organize", "chat", "layout", "notifications"})


class InADashboardTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.d = Dashboard(apps=[NOTEPAD]).within(self)

    def test_found_listed_with_its_slot_and_offered_to_no_one(self):
        listed = {a["name"]: a for a in self.d.get("/api/apps?gatherer=g")["apps"]}
        launcher = listed["launcher"]
        self.assertEqual((launcher["slot"], launcher["first_party"]), ("new_tab", True))
        self.assertRegex(launcher["origin"], r"^http://127\.0\.0\.1:\d+$")
        catalog = self.d.get("/api/apps/catalog")
        self.assertNotIn("launcher", [a["name"] for a in catalog["installed"]])

    def test_its_panel_bound_to_no_instance_calls_the_system_tier_as_the_page_does(self):
        p = Panel(self.d, "launcher", None, timeout=20)
        self.addCleanup(p.close)
        served = set(p.hello["hello"]["calls"])
        self.assertTrue({"home.watch", "apps.list", "agents.create", "folders.file", "apps.open", "apps.start",
                         "agents.send"} <= served, served)
        self.assertFalse({"config.read", "apps.catalog", "contributions.watch"} & served)   # none it doesn't ask
        self.assertFalse({"layout.show", "layout.new_tab", "notify.say"} & served)      # the page's, not the connection's
        home = p.call("home.read", {"topics": ["gatherers", "harnesses"]})["value"]
        self.assertEqual(set(home), {"gatherers", "harnesses", "now"})
        self.assertIn("g", [g["name"] for g in home["gatherers"]])
        self.assertEqual(p.call("config.read").get("error"), "not_found")                 # (none served it)
        instances = self.d.get("/api/apps?gatherer=g")["instances"]
        self.assertNotIn("launcher", [i["app"] for i in instances])                       # none opened for it

    def test_an_app_of_no_such_slot_naming_no_instance_is_refused(self):
        with self.assertRaises(ConnectionError):
            Panel(self.d, "notepad", None, timeout=10)


if __name__ == "__main__":
    unittest.main()
