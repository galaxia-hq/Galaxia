"""An app whose backend is written in TypeScript, on @galaxia/app (frontend/packages/app): Memo, Notepad's backend
ported (tests/apps/memo), built as such an app is -- one file, dist/backend.mjs, its manifest's command `node
dist/backend.mjs` -- passes the conformance check, and runs in a dashboard as a Python app does: its instance opened,
its tool called as the user and as an agent, its events stored, its panel's requests answered -- JSON, a file the
dashboard serves, a stream of frames and one of server-sent events relayed -- its settings told, its clock the
dashboard's; and it installs from a folder with nothing installed for it."""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.installer import installing  # noqa: E402
from application_layer.testing import Dashboard, HomeBase  # noqa: E402
from galaxia_app import conformance  # noqa: E402
from galaxia_interface import frames  # noqa: E402
from node_apps import MEMO, built  # noqa: E402


class ConformanceTest(unittest.TestCase):
    def test_memo_conforms(self):
        got = conformance.check(["node", "dist/backend.mjs"], built(MEMO))
        self.assertEqual([(name, passed) for name, passed, _ in got],
                         [("hello", True), ("open", True), ("tool add", True), ("request", True), ("stream", True),
                          ("panels", True), ("commands", True), ("refusal", True), ("close", True)], got)
        self.assertIn("@galaxia/app", got[0][2])


class InADashboardTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.d = Dashboard(apps=[built(MEMO)], clock_behind=86400).within(self)
        self.inst = self.d.open("memo", "g", self.tmp.name, channel="c1")

    def test_its_tool_its_events_and_its_requests(self):
        self.assertEqual(self.inst.title, os.path.basename(self.tmp.name))
        got = self.d.tool("memo", self.inst, "add", {"text": "milk"}, caller="c1")
        self.assertEqual(got["content"][0]["text"], "kept: milk", got)
        self.d.tool("memo", self.inst, "add", {"text": "bread"}, caller=None)          # the user, from its panel
        kept = self.d.events("memo", self.inst, ["memo.added"])
        self.assertEqual([(e["payload"]["text"], e["properties"]["by"]) for e in kept],
                         [("milk", "c1"), ("bread", "user")])
        self.assertEqual(self.d.app_get("memo", self.inst, "count"), {"notes": 2, "panels": 0})
        status, body, _ = self.d.app_ask("memo", self.inst, "GET", "export")              # a file the dashboard serves
        self.assertEqual((status, body), (200, b"- milk\n- bread\n"))
        status, body, _ = self.d.app_ask("memo", self.inst, "GET", "peek?path=/etc/hosts")
        self.assertEqual(status, 403)                                                     # none it may serve
        status, body, headers = self.d.app_ask("memo", self.inst, "GET", "frames?n=2")
        reader = frames.Reader()
        self.assertEqual(reader.feed(body), [({"n": 0}, b"\x00"), ({"n": 1}, b"\x00\x01"), ({"done": True}, None)])
        status, body, _ = self.d.app_ask("memo", self.inst, "GET", "ticks?n=2")
        self.assertEqual(body.decode().count("event: tick"), 2, body)
        status, got, _ = self.d.app_ask("memo", self.inst, "POST", "remind", {"after": "soon"})
        self.assertEqual((status, got["error"]), (400, "invalid"))

    def test_its_settings_and_its_clock(self):
        self.assertEqual(self.d.app_ask("memo", self.inst, "POST", "remind", {"text": "x"})[1], {"in": 5})
        self.d.set_settings("memo", remind_after="30")
        self.assertEqual(self.d.app_ask("memo", self.inst, "POST", "remind", {"text": "x"})[1], {"in": 30})
        told = self.d.app_get("memo", self.inst, "told")
        self.assertEqual(os.path.realpath(told["home"]), os.path.realpath(self.home))
        self.assertAlmostEqual(told["now"], time.time() - 86400, delta=60)              # the dashboard's clock


class InstalledTest(HomeBase):
    def test_it_installs_from_a_folder_with_nothing_installed_for_it_and_runs(self):
        st = installing.stage(self.home, built(MEMO))
        m = installing.install(self.home, st.id)
        self.assertEqual(sorted(os.listdir(m.folder)), [".ag-installed.json", ".gitignore", "app.toml", "build.mjs",
                                                        "dist", "package.json", "panel", "src", "tsconfig.json"])
        got = conformance.check(["node", "dist/backend.mjs"], m.folder)                  # its one file, alone
        self.assertTrue(all(passed for _, passed, _ in got), got)


if __name__ == "__main__":
    unittest.main()
