"""LocalAgentAPI's history calls (agent_layer/api/local/history.py): each answers what today's code does -- the reads of
a group's log (data.py, history.py, files.py), as the page reads them, a group with no log's error included -- the
group's model run over picked events as a job, and today's errors as AgentAPI's. The routes answer what the calls do."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.server import server  # noqa: E402
from agent_layer.log import data, files, history  # noqa: E402
from home_kit import home as dashboard_home  # noqa: E402
from agent_layer.api import NotFound, Refused  # noqa: E402
from agent_layer.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from test_dashboard import HomeBase  # noqa: E402
from test_dashboard_files import asked, call, result, said  # noqa: E402
from test_dashboard_history import HistoryBase  # noqa: E402


def local_api(calls=None) -> LocalAgentAPI:
    """LocalAgentAPI with no sessions: the history calls need none (`calls`: the Server's call log, if any)."""
    return LocalAgentAPI(AgentParts(sessions=None, hub=None, calls=calls))


class CallLog:
    """The Server's call log (server.py's `_Calls`), holding the calls given."""

    def __init__(self, calls):
        self.calls = calls

    def get(self):
        return self.calls


class AgentReadsTest(HomeBase):
    """One agent's reads of a home's gatherer g: c1 with reads, a build and tasks; c2 with an event."""

    def setUp(self):
        super().setUp()
        self.agents = local_api()

    def test_detail_is_data_s_agent_with_the_server_s_call_log(self):
        self.assertEqual(self.agents.detail("c1", group="g"), data.agent("g", "c1"))
        self.log_call("1-a-1-summarize.json", purpose="summarize", model="openai/gpt-4o-mini", seconds=1.0, error=None,
                      started="2000-01-01T00:00:00+00:00", usage={"prompt_tokens": 10, "completion_tokens": 1},
                      job={"gatherer": "g", "job": "build", "id": 1, "properties": {"channel": "c1"}})
        self.assertEqual(self.agents.detail("c1", group="g")["llm"]["total"]["calls"], 1)     # the log, read now
        kept = local_api(CallLog([]))                                                          # the Server's, as it has it
        self.assertEqual(kept.detail("c1", group="g"), data.agent("g", "c1", []))
        self.assertEqual(kept.detail("c1", group="g")["llm"]["total"]["calls"], 0)
        self.assertEqual(self.agents.detail("c1", group="nope"), {"error": "no database for gatherer 'nope'"})

    def test_a_read_item_by_item_or_by_kind(self):
        last = self.reads[-1]
        self.assertEqual(self.agents.read(last, group="g"), data.context("g", last))
        self.assertTrue(self.agents.read(last, group="g")["items"])
        self.assertEqual(self.agents.read_by_kind(last, group="g"), data.read("g", last))
        self.assertTrue(self.agents.read_by_kind(last, group="g")["groups"])
        self.assertIn("error", self.agents.read(last, group="nope"))

    def test_the_transcript_and_the_agent_s_own_history(self):
        everything = self.agents.transcript("c1", group="g")
        self.assertEqual(everything, data.transcript("g", "c1"))
        rows = [i["row_id"] for i in everything["items"]]
        self.assertEqual(self.agents.transcript("c1", group="g", after=rows[0]), data.transcript("g", "c1", after=rows[0]))
        self.assertEqual(self.agents.transcript("c1", group="g", before=rows[-1]),
                         data.transcript("g", "c1", before=rows[-1]))
        self.assertEqual(self.agents.agent_history("c1", 1, 5, group="g"), data.history("g", "c1", 1, 5))
        self.assertEqual(self.agents.agent_history("c1", 3, group="g"), data.history("g", "c1", 3))
        self.assertIn("error", self.agents.transcript("c1", group="nope"))


class GroupHistoryTest(HistoryBase):
    """A group's history: gatherer g, c1 in two turns with ag's two tasks, c2 with one message."""

    def test_the_outline_one_event_and_a_search(self):
        api = self.agents
        self.assertEqual(api.outline("g"), history.outline("g"))
        self.assertEqual(api.outline("g", agent="c1", after=4), history.outline("g", "c1", 4))
        self.assertEqual(api.event_parts(3, group="g"), history.event("g", 3))
        self.assertIn("error", api.event_parts(99, group="g"))
        self.assertEqual(api.search("g", "ROLL"), history.search("g", None, "ROLL"))
        self.assertEqual([h["row_id"] for h in api.search("g", "make deploy", agent="c1")["hits"]], [3, 5])
        self.assertEqual(api.search("g", "deploy", agent="c2"), {"hits": [], "more": False})

    def test_picked_events_as_one_transcript_or_as_stored(self):
        text = self.agents.history_text("g", [[2, 5], 6, 8])
        self.assertEqual(text, history.render("g", [[2, 5], 6, 8], None)[0])
        self.assertIn("# Session c2", text)
        stored = self.agents.stored_events("g", [[1, 2]])
        self.assertEqual([(e["row_id"], e["type"]) for e in stored], [(1, "context"), (2, "user_message")])
        self.assertEqual(stored[1]["payload"]["content"][0]["text"], "deploy the site")       # parsed
        self.assertEqual(stored[1]["at"], "2026-10-24T10:00:00+00:00")                       # as stored
        for picked in ([], [[1, 10 ** 9]], ["x"]):
            with self.subTest(picked=picked), self.assertRaises(Refused):
                self.agents.history_text("g", picked)
        with self.assertRaises(Refused):
            self.agents.stored_events("nope", [1])

    def test_a_build_is_ag_s_and_what_it_says_came_of_it(self):
        class Done:
            returncode, stdout, stderr = 0, '{"started": 7, "messages": 12}\n', ""
        with unittest.mock.patch.object(history.subprocess, "run", return_value=Done()) as run, \
                unittest.mock.patch.object(history.sessions, "ag_command", return_value=["ag"]):
            self.assertEqual(self.agents.build("c1", group="g"), {"started": 7, "messages": 12})
        self.assertEqual(run.call_args[0][0][:4], ["ag", "home", "build", "g"])
        with self.assertRaises(Refused) as refused:
            self.agents.build("", group="g")
        self.assertEqual(str(refused.exception), "which actor's history to build")
        with unittest.mock.patch.object(history.subprocess, "run", side_effect=OSError("no ag")), \
                unittest.mock.patch.object(history.sessions, "ag_command", return_value=["ag"]):
            with self.assertRaises(Refused) as refused:
                self.agents.build("c1", group="g")
        self.assertEqual(str(refused.exception), "could not run ag: no ag")

    def test_the_model_over_picked_events_is_a_job_with_its_answer_in_it(self):
        seen = {}

        class Answers:
            returncode = 0

            def __init__(self, argv, **kw):
                seen["argv"], seen["job"] = argv, json.loads(kw["env"]["AG_JOB"])

            def communicate(self, prompt, timeout=None):
                seen["prompt"] = prompt
                return json.dumps({"text": "It deployed.", "model": "m/x", "error": ""}), ""

        with unittest.mock.patch.object(history.subprocess, "Popen", Answers), \
                unittest.mock.patch.object(history.sessions, "ag_command", return_value=["ag"]):
            job_id = self.agents.complete("g", [[2, 5]], "Sum it up.", request="Summarize it.", purpose="dashboard-summary")
            done = self.agents.job(job_id, wait=10)
        self.assertEqual({k: done[k] for k in ("id", "running", "model", "output", "error", "rows", "messages", "channels")},
                         {"id": job_id, "running": False, "model": "m/x", "output": "It deployed.", "error": "",
                          "rows": [[2, 5]], "messages": 4, "channels": ["c1"]})
        self.assertIsNotNone(done["finished"])
        self.assertEqual(seen["argv"][seen["argv"].index("--system") + 1], "Sum it up.")
        self.assertEqual(seen["argv"][seen["argv"].index("--purpose") + 1], "dashboard-summary")
        self.assertTrue(seen["prompt"].startswith("Summarize it.\n\n# The history\n\n# Session c1"))
        self.assertEqual(done["prompt_tokens"], len(seen["prompt"]) // 4)
        self.assertEqual(seen["job"], {"gatherer": "g", "job": "dashboard-summary", "id": job_id,
                                       "properties": {"channel": "c1"}})               # one agent's events: put to it
        with self.assertRaises(NotFound):
            self.agents.job("0123456789ab")
        self.agents.stop_job("0123456789ab")                                            # none: nothing to stop

    def test_a_job_stopped_says_so_and_too_much_is_refused(self):
        started, stopped = threading.Event(), threading.Event()

        class Waits:                                       # no pid: stopped by its own kill, not its process group's
            returncode = None

            def __init__(self, argv, **kw):
                started.set()

            def communicate(self, prompt, timeout=None):
                stopped.wait(10)
                return "", ""

            def kill(self):
                self.returncode = -15
                stopped.set()

        with unittest.mock.patch.object(history.subprocess, "Popen", Waits), \
                unittest.mock.patch.object(history.sessions, "ag_command", return_value=["ag"]):
            job_id = self.agents.complete("g", [6], "Sum it up.")
            self.assertTrue(started.wait(10))
            self.assertTrue(self.agents.job(job_id)["running"])
            for _ in range(100):                           # its process known once Popen returns
                self.agents.stop_job(job_id)
                if stopped.wait(0.05):
                    break
            done = self.agents.job(job_id, wait=10)
        self.assertEqual((done["running"], done["error"], done["channels"]), (False, "stopped", ["c2"]))
        with unittest.mock.patch.object(history, "PROMPT_CHARS", 10), self.assertRaises(Refused) as refused:
            self.agents.complete("g", [[1, 8]], "Sum it up.")
        self.assertIn("too much history for one call", str(refused.exception))
        with self.assertRaises(Refused):
            self.agents.complete("g", [], "Sum it up.")


class FilesCallsTest(unittest.TestCase):
    """An agent's files and a call's image, in a gatherer database of the test's own: c1 edited a file and read an
    image."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = dashboard_home.point_at(self.tmp.name)   # Galaxia's home; ag's its ag/
        self.addCleanup(setattr, dashboard_home, "HOME", self.saved)
        os.makedirs(os.path.join(dashboard_home.HOME, "gatherers", "g"))
        conn = sqlite3.connect(os.path.join(dashboard_home.HOME, "gatherers", "g", "context.db"))
        conn.executescript("""CREATE TABLE event_types (event_type_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
            CREATE TABLE events (row_id INTEGER PRIMARY KEY, inserted_at TEXT NOT NULL, event_id TEXT, event_type_id INTEGER NOT NULL,
              payload_json TEXT NOT NULL, tokens INTEGER NOT NULL, text TEXT, counted INTEGER, p_channel);""")
        image = ("tool_output", {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "i1", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgo="}}]}]})
        for at, (kind, payload) in enumerate([
                asked("fix b"), call("e1", "Edit", {"file_path": "/w/b.py", "old_string": "x = 1", "new_string": "x = 2"}),
                result("e1", "ok"), call("i1", "Read", {"file_path": "/w/shot.png"}), image, said("Fixed.")]):
            got = conn.execute("SELECT event_type_id FROM event_types WHERE name = ?", (kind,)).fetchone()
            type_id = got[0] if got else conn.execute("INSERT INTO event_types (name, created_at) VALUES (?, '')",
                                                      (kind,)).lastrowid
            conn.execute("INSERT INTO events (inserted_at, event_type_id, payload_json, tokens, p_channel) VALUES "
                         "(?, ?, ?, 1, 'c1')", (f"2026-10-24 09:00:{at:02d}", type_id, json.dumps(payload)))
        conn.commit()
        conn.close()
        self.image_row = 5
        self.agents = local_api()

    def test_files_and_changes_are_files_py_s(self):
        self.assertEqual(self.agents.files("c1", group="g", cwd="/w"), files.files("g", "c1", None, "/w"))
        self.assertEqual(self.agents.files("c1", group="g", turn=0), files.files("g", "c1", 0, ""))
        changed = self.agents.file_changes("c1", "/w/b.py", 0, group="g", cwd="/w")
        self.assertEqual(changed, files.changes("g", "c1", "/w/b.py", 0, "/w"))
        self.assertEqual([c["call"]["input"]["new_string"] for c in changed["changes"]], ["x = 2"])
        self.assertIn("error", self.agents.files("c1", group="nope"))

    def test_an_image_or_none(self):
        self.assertEqual(self.agents.image(self.image_row, "i1", group="g"), ("image/png", b"\x89PNG\r\n\x1a\n"))
        for row, call_id, group in ((self.image_row, "other", "g"), (1, "i1", "g"), (self.image_row, "i1", "nope")):
            with self.subTest(row=row, call_id=call_id, group=group), self.assertRaises(NotFound):
                self.agents.image(row, call_id, group=group)

    def test_the_routes_answer_what_the_calls_do(self):
        httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = f"http://127.0.0.1:{httpd.server_port}"
        got = urllib.request.urlopen(f"{url}/api/image?gatherer=g&row_id={self.image_row}&id=i1", timeout=10)
        self.assertEqual((got.headers["content-type"], got.read()), ("image/png", b"\x89PNG\r\n\x1a\n"))
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(f"{url}/api/image?gatherer=g&row_id={self.image_row}&id=other", timeout=10)
        self.assertEqual((caught.exception.code, caught.exception.read()), (404, b"no image"))
        self.assertEqual(json.load(urllib.request.urlopen(f"{url}/api/files?gatherer=g&channel=c1&cwd=/w", timeout=10)),
                         json.loads(json.dumps(files.files("g", "c1", None, "/w"))))
        changes = json.load(urllib.request.urlopen(
            f"{url}/api/files/changes?gatherer=g&channel=c1&path=/w/b.py&since=0&cwd=/w", timeout=10))
        self.assertEqual(len(changes["changes"]), 1)
        self.assertEqual(json.load(urllib.request.urlopen(f"{url}/api/event?gatherer=g&row_id=2", timeout=10)),
                         json.loads(json.dumps(history.event("g", 2))))
        build = urllib.request.Request(f"{url}/api/history/build", method="POST", headers={"Content-Type": "application/json"},
                                       data=json.dumps({"gatherer": "g", "channel": ""}).encode())
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(build, timeout=10)
        self.assertEqual((caught.exception.code, json.load(caught.exception)), (400, {"error": "which actor's history to build"}))


if __name__ == "__main__":
    unittest.main()
