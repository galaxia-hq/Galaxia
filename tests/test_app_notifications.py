"""Notifications (apps/notifications: DESIGN.md, "The end", step 6), Galaxia's first party app of the screen's corner:
its manifest is first party -- asking the system tier's capabilities it uses, its panel the corner's, its reader's
choices its [[settings]] -- and every home finds it (the installer's finding.SHIPPED), never offered to the reader's
menus, the Apps page or agents, though listed with its slot for the page to draw it; and it can't be uninstalled."""
import os
import sys
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.installer import finding, installing  # noqa: E402
from application_layer.testing import Dashboard, HomeBase  # noqa: E402
from galaxia_interface.manifest import load  # noqa: E402

FOLDER = os.path.join(ROOT, "apps", "notifications")


class ManifestTest(unittest.TestCase):
    def test_first_party_in_the_corner(self):
        m = load(FOLDER)
        self.assertTrue(finding.first_party(m))
        self.assertEqual((m.name, m.slot, m.panel), ("notifications", "corner", "panel/dist/index.html"))
        asked = {c for c in ("home", "layout", "notifications", "contributions", "chat", "organize", "config",
                             "manage_apps", "notify", "actors") if getattr(m.capabilities, c)}
        self.assertEqual(asked, {"home", "layout", "notifications", "contributions"})
        self.assertEqual([(s.name, s.type, s.default) for s in m.settings],
                         [("actors", "boolean", True), ("system", "boolean", True)])

    def test_every_home_finds_it(self):
        with unittest.mock.patch.dict(os.environ, {finding.PATH_ENV: ""}):
            found, broken = finding.find(os.path.join(ROOT, "no-such-home"))
        self.assertIn("notifications", found)
        self.assertNotIn(FOLDER, broken)
        self.assertEqual(finding.origin(FOLDER, os.path.join(ROOT, "no-such-home")), "galaxia")


class InADashboardTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.d = Dashboard().within(self)

    def test_listed_for_the_page_never_offered(self):
        listed = {a["name"]: a for a in self.d.get("/api/apps")["apps"]}
        self.assertEqual((listed["notifications"]["slot"], listed["notifications"]["first_party"]), ("corner", True))
        catalog = self.d.get("/api/apps/catalog")
        self.assertNotIn("notifications", [a["name"] for a in catalog["installed"]])      # (the Apps page's)
        from application_layer.server import tool_gateway
        if tool_gateway.HOST is not None:                                                  # (in this process: none)
            self.assertNotIn("notifications", [m.name for m in tool_gateway.on("g")])

    def test_never_uninstalled(self):
        with self.assertRaisesRegex(installing.InstallError, "comes with Galaxia"):
            installing.uninstall(self.home, "notifications", FOLDER)


if __name__ == "__main__":
    unittest.main()
