"""The platform's History view: a gatherer's history, light, with its tasks, searched, and the events picked as one
transcript -- what the model is given, what is exported -- as Chat's backend lays them out (apps/chat/backend/src/
history/, run in Node: tests/chat_history.py) of the agent layer's general reads (galaxia/agents/view/group.py,
tasks.py, parts.py) through the system tier, as the platform answers it; ag asked to build an actor's history
(galaxia/agents/runtime/builds.py); and `ag home complete`, how AgentAPI's `complete` asks the Gatherer's model, as a
policy does. (What the model made, the History view's records, are Chat's backend's too, tested with it:
tests/test_app_chat.py.)"""
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.runtime import builds  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
from galaxia.agents.view import parts  # noqa: E402


def said(role, text):
    return {"role": role, "content": [{"type": "text", "text": text}]}


EVENTS = [   # (channel, type, payload, text)
    ("c1", "context", said("system", "You are Claude Code."), None),
    ("c1", "user_message", said("user", "deploy the site"), "deploy the site"),
    ("c1", "tool_call", {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                                           "input": {"command": "make deploy"}}]}, None),
    ("c1", "tool_output", {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                                        "content": "deployed ```fenced``` ok"}]}, None),
    ("c1", "agent_message", said("assistant", "Deployed with make deploy."), "Deployed with make deploy."),
    ("c2", "user_message", said("user", "what is the weather"), "what is the weather"),
    ("c1", "user_message", said("user", "now roll it back"), "now roll it back"),
    ("c1", "agent_message", said("assistant", "Rolled back."), "Rolled back."),
]


class HistoryBase(unittest.TestCase):
    """Gatherer g: actor c1 in two turns, ag's two tasks over them; actor c2 with one message."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = platform_home.point_at(self.tmp.name)   # Galaxia's home; ag's its ag/
        self.addCleanup(platform_home.point_at, self.saved)
        self.agents = LocalAgentAPI(AgentParts(sessions=None, hub=None))      # the history calls need no session
        os.makedirs(os.path.join(platform_home.HOME, "gatherers", "g"))
        conn = sqlite3.connect(os.path.join(platform_home.HOME, "gatherers", "g", "context.db"))
        conn.executescript("""CREATE TABLE event_types (event_type_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
            CREATE TABLE events (row_id INTEGER PRIMARY KEY, inserted_at TEXT NOT NULL, event_id TEXT, event_type_id INTEGER NOT NULL,
              payload_json TEXT NOT NULL, tokens INTEGER NOT NULL, text TEXT, counted INTEGER, p_channel);
            CREATE TABLE tasks (channel_key TEXT NOT NULL, task_index INTEGER NOT NULL, name TEXT NOT NULL, description TEXT,
              first_row INTEGER NOT NULL, last_row INTEGER NOT NULL, tokens INTEGER, retention_json TEXT,
              PRIMARY KEY (channel_key, task_index));""")
        types = {}
        for ch, typ, payload, text in EVENTS:
            if typ not in types:
                types[typ] = conn.execute("INSERT INTO event_types (name, created_at) VALUES (?, '')", (typ,)).lastrowid
            conn.execute("INSERT INTO events (inserted_at, event_type_id, payload_json, tokens, text, p_channel) "
                         "VALUES ('2026-10-24T10:00:00+00:00', ?, ?, 5, ?, ?)", (types[typ], json.dumps(payload), text, ch))
        conn.executemany("INSERT INTO tasks VALUES ('c1', ?, ?, ?, ?, ?, 10, '{}')",
                         [(0, "Deploy", "Deploying the site", 1, 5), (1, "Roll back", "Undoing it", 7, 8)])
        conn.commit()
        conn.close()


@unittest.skipUnless(shutil.which("node"), "Chat's backend runs on Node")
class HistoryTest(HistoryBase):
    @classmethod
    def setUpClass(cls):
        import chat_history
        cls.h = chat_history.History(LocalAgentAPI(AgentParts(sessions=None, hub=None)))
        cls.Refused = chat_history.Refused

    @classmethod
    def tearDownClass(cls):
        cls.h.close()

    def test_the_outline_is_every_event_light_with_its_tasks(self):
        got = self.h.outline("g")
        self.assertEqual([e["row_id"] for e in got["events"]], list(range(1, 9)))
        self.assertEqual(got["events"][1], {"row_id": 2, "channel": "c1", "type": "user_message", "tokens": 5,
                                            "at": got["events"][1]["at"], "text": "deploy the site"})
        self.assertEqual([a["call"] for a in self.h.asked], ["agents.group_events", "agents.tasks"])   # the view's
        conn = sqlite3.connect(os.path.join(platform_home.HOME, "gatherers", "g", "context.db"))
        conn.executescript("CREATE TABLE cleaned_messages (row_id INTEGER PRIMARY KEY, text TEXT NOT NULL, build_id INTEGER);"
                           "INSERT INTO cleaned_messages VALUES (2, 'deploy it', 1);")
        conn.commit()
        conn.close()
        self.assertEqual(self.h.outline("g")["events"][1]["text"], "deploy it")   # a request as ag cleaned it
        self.assertEqual([t["name"] for t in got["tasks"]], ["Deploy", "Roll back"])
        self.assertEqual(got["events"][2]["text"], "make deploy")             # a call: what it is for (a shell call with no description: its command), not its JSON
        mine = self.h.outline("g", "c1", after=4)
        self.assertEqual([e["row_id"] for e in mine["events"]], [5, 7, 8])
        self.assertEqual({e["channel"] for e in mine["events"]}, {"c1"})
        self.assertFalse(mine["more"])
        self.assertEqual(self.h.outline("nope"), {"error": "no database for gatherer 'nope'"})

    def test_each_actor_s_build_and_its_messages_since(self):
        builds_now = self.h.outline("g")["builds"]
        self.assertEqual(builds_now, {"c1": {"since": 2}, "c2": {"since": 1}})      # no builds: every user message
        conn = sqlite3.connect(os.path.join(platform_home.HOME, "gatherers", "g", "context.db"))
        conn.executescript("""CREATE TABLE _builds (build_id INTEGER PRIMARY KEY, channel_key TEXT, status TEXT, started_at REAL,
            finished_at REAL, through_row INTEGER, open_from_row INTEGER, ranking_json TEXT, parallel_mark INTEGER, error TEXT, reason TEXT);
            INSERT INTO _builds VALUES (1, 'c1', 'ready', 1, 2, 5, 2, '[]', 0, NULL, 'asked');
            INSERT INTO _builds VALUES (2, 'c1', 'ready', 3, 4, 8, 8, '[]', 0, NULL, 'join');""")   # a join: not counted
        conn.commit()
        conn.close()
        got = self.h.outline("g", "c1")["builds"]["c1"]
        self.assertEqual((got["since"], got["status"], got["reason"], got["build_id"]), (1, "ready", "asked", 1))

    def test_search_finds_words_and_what_only_the_payload_holds(self):
        hits = self.h.search("g", None, "ROLL")["hits"]
        self.assertEqual([h["row_id"] for h in hits], [7, 8])                 # any case: "roll it back", "Rolled back."
        self.assertEqual(hits[0]["snippet"], "now roll it back")
        self.assertEqual([h["row_id"] for h in self.h.search("g", "c1", "make deploy")["hits"]], [3, 5])   # 3: in its input
        self.assertEqual(self.h.search("g", "c2", "deploy")["hits"], [])
        self.assertEqual(self.h.search("g", None, "100%")["hits"], [])        # % is a character, not a wildcard
        self.assertEqual(self.h.search("g", None, "  "), {"hits": [], "more": False})

    def test_the_picked_events_as_one_transcript_given_the_model(self):
        job = self.h.complete("g", [[2, 5], 6, 8], "Sum it up.", "Summarize it.", "platform-summary")
        about = {k: job[k] for k in ("messages", "turns", "channels", "dirs", "tokens")}
        self.assertEqual(about, {"messages": 6, "turns": 3, "channels": ["c1", "c2"], "dirs": [], "tokens": 30})
        self.assertEqual((job["gatherer"], job["purpose"], job["rows"], job["running"]),
                         ("g", "platform-summary", [[2, 6], [8, 8]], True))
        asked = self.h.prompts[-1]
        self.assertEqual((asked["instruction"], asked["purpose"], asked["group"]), ("Sum it up.", "platform-summary", "g"))
        self.assertNotIn("channel", asked)                                    # two agents' events: put to neither
        text = asked["prompt"]
        self.assertEqual(job["prompt_tokens"], len(text) // 4)
        self.assertTrue(text.startswith("Summarize it.\n\n# The history\n\n# Session c1"))
        self.assertLess(text.index("# Session c1"), text.index("## Task 1: Deploy"))
        self.assertLess(text.index("### Turn 1"), text.index("**User:**\n\ndeploy the site"))
        self.assertIn("**Tool call** `Bash`:\n\n```\nmake deploy\n```", text)
        self.assertIn("````\ndeployed ```fenced``` ok\n````", text)           # a fence longer than the output's own
        self.assertIn("## Task 2: Roll back\n\nUndoing it\n\n### Turn 2", text)
        self.assertLess(text.index("Rolled back."), text.index("# Session c2"))  # an actor's events together
        self.h.complete("g", [[7, 8]], "Sum it up.")
        self.assertEqual(self.h.prompts[-1]["channel"], "c1")                  # one agent's events: put to it too
        for picked, why in (([], "nothing picked. Pick some of the history first."),
                            ([[1, 10 ** 9]], "at most 200,000 events at once"),
                            (["x"], "rows are the events' row numbers, or [first, last] runs of them")):
            with self.subTest(picked=picked), self.assertRaises(self.Refused) as refused:
                self.h.complete("g", picked, "Sum it up.")
            self.assertEqual((refused.exception.kind, refused.exception.message), ("refused", why))

    def test_export_as_markdown_or_as_the_events_stored(self):
        now = time.mktime((2026, 11, 29, 16, 5, 0, 0, 0, -1))
        md = self.h.export("g", [1, 2], "md", now)
        self.assertEqual(md["name"], "history-g-20261129-1605.md")
        self.assertIn("You are Claude Code.", md["text"])
        self.assertTrue(md["text"].endswith("deploy the site\n"))
        got = self.h.export("g", [[1, 2]], "json", now)
        self.assertEqual(got["name"], "history-g-20261129-1605.json")
        js = json.loads(got["text"])
        self.assertEqual([e["type"] for e in js["events"]], ["context", "user_message"])
        self.assertEqual(js["events"][1]["payload"]["content"][0]["text"], "deploy the site")
        self.assertEqual(got["text"], json.dumps(js, ensure_ascii=False, indent=1))      # as Python writes it
        with self.assertRaises(self.Refused) as refused:
            self.h.export("g", [1], "pdf")
        self.assertEqual((refused.exception.kind, refused.exception.message), ("invalid", "a format of md or json"))


class ViewTest(HistoryBase):
    def test_a_build_is_ag_s_to_start(self):
        class Done:
            returncode, stdout, stderr = 0, '{"few": 4}\n', ""
        with unittest.mock.patch.object(builds.subprocess, "run", return_value=Done()) as run, \
                unittest.mock.patch.object(builds.sessions, "home_command", return_value=["home"]):
            self.assertEqual(builds.build("g", "c1"), {"few": 4})
        self.assertEqual(run.call_args[0][0], ["home", "build", "g", "--properties", '{"channel": "c1"}', "--min-messages", "10"])
        with self.assertRaises(builds.BuildError):
            builds.build("g", "")

    def test_one_event_as_the_transcript_shows_it(self):
        got = parts.event_parts("g", 3)
        self.assertEqual([{k: p[k] for k in ("kind", "id", "name", "input")} for p in got["parts"]],
                         [{"kind": "call", "id": "t1", "name": "Bash", "input": {"command": "make deploy"}}])
        self.assertEqual(got["parts"][0]["view"]["command"], "make deploy")                 # as its harness shows it
        self.assertIn("error", parts.event_parts("g", 99))


class CompleteTest(unittest.TestCase):
    """`ag home complete`: the Gatherer's model asked once, the prompt on stdin."""

    def setUp(self):
        from galaxia.agents.context.home import Home
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = Home(self.tmp.name)

    def run_it(self, stdin, *args, llm=None):
        from galaxia.agents.context.home import __main__ as cli
        out, err = io.StringIO(), io.StringIO()
        with unittest.mock.patch.object(sys, "stdin", io.StringIO(stdin)), unittest.mock.patch.object(sys, "stdout", out), \
                unittest.mock.patch.object(sys, "stderr", err), unittest.mock.patch.object(self.h, "llm", return_value=llm), \
                unittest.mock.patch.object(self.h, "model", return_value="m/x"):
            code = cli.cmd_complete(self.h, *args)
        return code, out.getvalue(), err.getvalue()

    def test_the_answer_or_why_there_is_none(self):
        class Echo:
            def complete(self, prompt, *, system, model, effort, timeout, purpose):
                self.asked = (prompt, system, model, effort, purpose)
                return "answer to " + prompt

        llm = Echo()
        code, out, _ = self.run_it("the prompt", "ask", "be brief", "", 30, True, llm=llm)
        self.assertEqual((code, json.loads(out)), (0, {"text": "answer to the prompt", "model": "m/x", "error": ""}))
        self.assertEqual(llm.asked, ("the prompt", "be brief", "m/x", "", "ask"))
        code, out, err = self.run_it("  ", "ask", "", "", 30, False, llm=llm)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no prompt", err)

        class Silent:
            def complete(self, prompt, **kw):
                return ""

        code, out, _ = self.run_it("x", "ask", "", "", 30, True, llm=Silent())
        self.assertEqual((code, json.loads(out)["error"]), (1, "the model answered nothing"))


if __name__ == "__main__":
    unittest.main()
