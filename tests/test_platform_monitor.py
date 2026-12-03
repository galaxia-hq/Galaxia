# Dies with the Python server: its own internals (tests/platform_conformance/sorted.py; DESIGN.md, "Step 15", 6.2).
"""The Monitor's cards of every actor (application_layer/server/monitor.py): each actor's latest turn made small for its
card -- what it was asked, what it is doing now, its newest calls, what it said last, how many files it worked on of
each kind -- read for several actors at once (the system tier's home.monitor: tests/test_galaxia_shell.py)."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.core import home as platform_home  # noqa: E402
from application_layer.server import monitor  # noqa: E402
import chat_backend  # noqa: E402
from test_platform_files import asked, call, result, said, thought  # noqa: E402


class MonitorTest(unittest.TestCase):
    """Gatherer `g` of the test's own: c1 at work in its second turn, c2 done."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = platform_home.point_at(self.tmp.name)   # Galaxia's home; ag's its ag/
        self.addCleanup(setattr, platform_home, "HOME", self.saved)
        self.host = chat_backend.Host()                  # (a turn's files: Chat's backend's, its pages read here)
        os.makedirs(os.path.join(platform_home.HOME, "groups"))
        open(os.path.join(platform_home.HOME, "groups", "g.toml"), "w").close()
        self.db = os.path.join(platform_home.HOME, "log.db")
        conn = sqlite3.connect(self.db)
        conn.executescript("""CREATE TABLE event_types (event_type_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
            CREATE TABLE events (row_id INTEGER PRIMARY KEY, inserted_at TEXT NOT NULL, event_id TEXT, event_type_id INTEGER NOT NULL,
              payload_json TEXT NOT NULL, tokens INTEGER NOT NULL, text TEXT, counted INTEGER, p_channel);""")
        conn.close()
        self.add("c1", asked("look at a.py"), said("It returns 1."),
                 asked("make g return 3"), thought("Read it, then edit."),
                 call("r1", "Read", {"file_path": "/w/a.py"}), result("r1", "1\tdef g():\n2\t    return 2"),
                 call("e1", "Edit", {"file_path": "/w/a.py", "old_string": "    return 2", "new_string": "    return 3"}), result("e1", "ok"),
                 call("s1", "Bash", {"command": "cat > /tmp/x/scratch.txt <<'EOF'\nx\nEOF", "description": "Note it"}), result("s1", ""),
                 call("t1", "Bash", {"command": "python3 -m unittest", "description": "Run the tests"}), result("t1", "FAILED", True),
                 said("A test fails; fixing it."),
                 call("g1", "Grep", {"pattern": "def g", "path": "/w"}), result("g1", "/w/a.py:1:def g():"),
                 call("t2", "Bash", {"command": "python3 -m unittest", "description": "Run the tests again"}))
        self.add("c2", asked("hello"), said("Hi! " + "word " * 200))

    def add(self, channel, *events):
        conn = sqlite3.connect(self.db)
        for typ, payload in events:
            got = conn.execute("SELECT event_type_id FROM event_types WHERE name = ?", (typ,)).fetchone()
            tid = got[0] if got else conn.execute("INSERT INTO event_types (name, created_at) VALUES (?, '')", (typ,)).lastrowid
            conn.execute("INSERT INTO events (inserted_at, event_type_id, payload_json, tokens, p_channel) VALUES "
                         "('2026-10-26 08:00:00', ?, ?, 1, ?)", (tid, json.dumps(payload), channel))
        conn.commit()
        conn.close()

    def test_an_actor_at_work(self):
        got = monitor.actor(self.host, "g", "c1", "/w")
        self.assertEqual((got["turns"], got["asked"], got["more"]), (2, "make g return 3", 0))
        self.assertEqual(got["now"], {"kind": "call", "text": "Run the tests again"})
        self.assertEqual(got["said"], "A test fails; fixing it.")          # the last it said in this turn
        self.assertEqual(got["calls"], 6)
        self.assertEqual(got["steps"], [                                    # its newest, oldest first
            {"text": "Note it", "running": False, "error": False},
            {"text": "Run the tests", "running": False, "error": True},
            {"text": "Grep def g", "running": False, "error": False},
            {"text": "Run the tests again", "running": True, "error": False}])
        self.assertEqual(got["files"], {"read": 1, "edit": 1})            # not the temporary file, nor the search's hit
        self.assertEqual(got["work"]["doing"], "test")

    def test_an_actor_done_and_one_with_nothing_yet(self):
        got = monitor.actor(self.host, "g", "c2")
        self.assertIsNone(got["now"])
        self.assertTrue(got["said"].startswith("Hi! word") and got["said"].endswith("…"))
        self.assertLessEqual(len(got["said"]), monitor.SAID_CHARS + 1)
        self.assertEqual((got["steps"], got["calls"], got["files"]), ([], 0, {}))
        self.assertEqual(monitor.actor(self.host, "g", "nobody"), {"turns": 0})

    def test_several_at_once_each_named(self):
        got = monitor.actors(self.host, [("g", "c1", "/w"), ("g", "c2", ""), ("g", "nobody", "")])
        self.assertEqual([(a["gatherer"], a["channel"]) for a in got], [("g", "c1"), ("g", "c2"), ("g", "nobody")])
        self.assertEqual(got[1]["asked"], "hello")
        self.assertEqual(got[2]["turns"], 0)


if __name__ == "__main__":
    unittest.main()
