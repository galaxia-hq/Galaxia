"""Chat's backend (apps/chat/backend: TypeScript, on @galaxia/app), built as such an app's is -- one file,
backend/dist/backend.mjs, its manifest's command `node backend/dist/backend.mjs` -- passes the conformance check, and
runs in a dashboard from the repository's apps/ (a source checkout's): its panel's routes answered for History's
records and the reader's own chat views, kept in its data folder, what the home kept of them before copied in -- from
actor-gatherer's dashboard's folder into Galaxia's by the server (galaxia_home.py), then into Chat's by its backend --
and a record running marked the dashboard's (the process that started the backend), one left by a dashboard that is gone
shown failed. The cases of the server's routes these replace (test_dashboard_history.py's RecordRoutesTest)."""
import json
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.testing import Dashboard, HomeBase  # noqa: E402
from galaxia_app import conformance  # noqa: E402
from node_apps import CHAT, CHAT_BACKEND, built  # noqa: E402

COMMAND = ["node", "backend/dist/backend.mjs"]
REC = {"id": "0123456789ab", "gatherer": "g", "kind": "summary", "status": "done", "output": "## Done", "created": 2}


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class ConformanceTest(unittest.TestCase):
    def test_chat_s_backend_conforms(self):
        built(CHAT_BACKEND)
        got = conformance.check(COMMAND, CHAT)
        self.assertTrue(all(passed for _, passed, _ in got), got)
        self.assertEqual([name for name, _, _ in got][:2], ["hello", "open"])
        self.assertIn("@galaxia/app", got[0][2])


class InADashboardTest(HomeBase):
    def setUp(self):
        super().setUp()
        built(CHAT_BACKEND)
        old = os.path.join(self.home, "dashboard")             # what actor-gatherer's dashboard kept, before Galaxia's
        _write(os.path.join(old, "extracts", "00000000abcd.json"), json.dumps({**REC, "id": "00000000abcd", "created": 1}))
        _write(os.path.join(old, "views", "mine.js"), "window.mine = 1;")
        self.d = Dashboard(apps=[CHAT]).within(self)
        self.inst = self.d.open("chat", "g", self.tmp.name)

    def ask(self, method, path, body=None):
        status, got, _ = self.d.app_ask("chat", self.inst, method, path, body)
        return status, got

    def test_its_panel_s_requests_name_no_instance(self):
        """Every agent's pane is Chat's panel, bound to no instance (the agent slot): its requests name none, and are
        answered all the same -- the records and the views are Chat's, not an instance's."""
        self.assertEqual(self.d.app_ask("chat", None, "POST", "records", {"record": REC})[:2], (200, REC))
        self.assertEqual(self.d.app_ask("chat", None, "GET", f"records/{REC['id']}")[:2], (200, REC))
        self.assertEqual(self.d.app_ask("chat", None, "GET", "views")[:2], (200, ["mine.js"]))
        self.assertEqual(self.d.app_ask("chat", None, "DELETE", f"records/{REC['id']}")[:2], (200, {"id": REC["id"]}))

    def test_history_s_records(self):
        self.assertEqual(self.ask("GET", "records?group=g"), (200, [{**REC, "id": "00000000abcd", "created": 1}]))  # copied
        self.assertEqual(self.ask("POST", "records", {"record": REC}), (200, REC))
        self.assertEqual(self.ask("GET", f"records/{REC['id']}"), (200, REC))
        self.assertEqual([r["id"] for r in self.ask("GET", "records?group=g")[1]], ["0123456789ab", "00000000abcd"])
        self.assertEqual(self.ask("DELETE", f"records/{REC['id']}"), (200, {"id": REC["id"]}))
        self.assertEqual(self.ask("GET", f"records/{REC['id']}"), (200, None))
        self.assertEqual(self.ask("GET", "records?group=h"), (200, []))
        status, got = self.ask("POST", "records", {"record": {**REC, "kind": "poem"}})
        self.assertEqual((status, got["error"]), (400, "invalid"))
        data = self.d.data_folder("chat")
        self.assertEqual(sorted(os.listdir(os.path.join(data, "records"))), ["00000000abcd.json"])
        self.assertTrue(os.path.isfile(os.path.join(self.home, "galaxia", "extracts", "00000000abcd.json")))   # its own

    def test_a_running_record_is_the_dashboard_s(self):
        status, kept = self.ask("POST", "records", {"record": {**REC, "status": "running", "created": time.time()}})
        self.assertEqual((status, kept["server"]), (200, self.d.pid))      # the dashboard that started the backend
        _write(os.path.join(self.d.data_folder("chat"), "records", "0123456789ac.json"),
               json.dumps({**REC, "id": "0123456789ac", "status": "running", "server": 2 ** 22 + 12345}))
        listed = {r["id"]: r for r in self.ask("GET", "records?group=g")[1]}
        self.assertEqual(listed["0123456789ab"]["status"], "running")
        self.assertEqual((listed["0123456789ac"]["status"], listed["0123456789ac"]["error"]),
                         ("failed", "the dashboard stopped before the model answered"))

    def test_the_reader_s_own_views(self):
        self.assertEqual(self.ask("GET", "views"), (200, ["mine.js"]))
        status, body, headers = self.d.app_ask("chat", self.inst, "GET", "views/mine.js")
        self.assertEqual((status, body, headers["content-type"]),
                         (200, b"window.mine = 1;", "text/javascript; charset=utf-8"))
        self.assertEqual(self.d.app_ask("chat", self.inst, "GET", "views/none.js")[0], 404)


if __name__ == "__main__":
    unittest.main()
