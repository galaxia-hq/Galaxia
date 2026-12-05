"""The home's index (galaxia/agents/knowledge/agents/home_index.py) on a home made up as tests/probe/big_home.py makes
one, small: a group of 40 actors (and the seed's two) -- one long session, a few middling, most short, some at work --
in the home's one database. Each read of the index is the SQL read of every agent (`_agents`) to the field, after each
of a few rounds of writes to random actors, and what a read costs is what was written since: as many rows folded in as
were written, none when nothing was."""
import contextlib
import dataclasses
import io
import json
import os
import random
import sys
import tempfile
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "probe"))

import big_home  # noqa: E402
from galaxia.agents.knowledge.agents import placement
from galaxia.agents.knowledge.agents import agents as view_agents
from galaxia.agents.knowledge.agents import home as view_home
from galaxia.agents.knowledge.agents import home_index  # noqa: E402
from galaxia.agents import db as store  # noqa: E402
from galaxia.agents.knowledge.agents import home_reads  # noqa: E402


def started_by(by, event_id, subagent=None):
    """The agent layer's record of who started an agent (service/actors.py's `_started_by`): and, step 26's, whether
    as its subagent."""
    return {"type": "started_by", "id": event_id,
            "payload": {"by": by, **({} if subagent is None else {"subagent": subagent, "stay": False})}}


class BigHomeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from galaxia.agents.context.store import paths
        from galaxia.agents.service import where
        cls.tmp = tempfile.TemporaryDirectory()
        cls.saved = paths.TRACE_DIR, paths.HOME, where.home()
        home = os.path.join(cls.tmp.name, "home")
        cls.env = unittest.mock.patch.dict(os.environ, {"GALAXIA_HOME": home})
        cls.env.start()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cls.made = big_home.build(home, actors=40, long=1, long_events=6000, medium=4,
                                      medium_events=800, short_events=200, others=1, say=lambda *_: None)

    @classmethod
    def tearDownClass(cls):
        from galaxia.agents.context.store import paths
        from galaxia.agents.service import where
        paths.TRACE_DIR, paths.HOME, home = cls.saved
        where.point_at(home)
        cls.env.stop()
        cls.tmp.cleanup()

    def setUp(self):
        fresh = unittest.mock.patch.dict(home_index._indexes, clear=True)   # each test's index made anew
        fresh.start()
        self.addCleanup(fresh.stop)

    def read(self, only=None):
        """(the index's agents of the big group, the SQL read's, how many events the index folded in)."""
        conn = store.group_db(self.made["group"])
        try:
            only = placement.members(conn, self.made["group"]) if only is None else only
            with unittest.mock.patch.object(home_index.Index, "_event", autospec=True,
                                            side_effect=home_index.Index._event) as folded:
                mine = home_index.of(conn).agents(conn, only, time.time())
            mine = [dataclasses.replace(a, watch=None) for a in mine]
            return mine, home_reads.agents_of(conn, time.time(), only), folded.call_count
        finally:
            conn.close()

    def write(self, rnd, n):
        """`n` events stored as ag's hooks store them, each of a random actor of the big group: a message, an answer, a
        user's message, a recap or a name, now and then a model call -- or who started it (`started_by`, the agent
        layer's record)."""
        from galaxia.agents.execution.harnesses import records
        asks = []
        for i in range(n):
            channel = rnd.choice(self.made["channels"])
            kind = rnd.choice(["agent_message", "user_message", "recap", "name", "reply", "started_by"])
            if kind == "recap":
                events = [records.recap(f"recap {i}")]
            elif kind == "name":
                events = [records.name(f"name {i}", rnd.choice(["user", "claude"]))]
            elif kind == "reply":
                events = [records.reply_end(f"answer-{i}", "end_turn")]
            elif kind == "started_by":
                events = [started_by(f"lead-{i}", f"w{i}-{time.time()}", rnd.choice([None, False, True]))]
            else:
                events = [{"type": kind, "id": f"w{i}-{time.time()}", "payload": {"text": f"said {i}"}, "text": f"said {i}"}]
            asks.append({"op": "insert", "id": i, "gatherer": self.made["group"], "properties": {"channel": channel},
                         "events": events})
        self.serve(asks)

    def serve(self, asks):
        """The inserts `asks` made, as ag's hooks make them."""
        from context_lines import serve
        from context_lines import server_for
        with contextlib.redirect_stderr(io.StringIO()):
            serve(server_for(), [json.dumps(a) for a in asks], io.StringIO())

    def test_the_index_is_the_sql_read_and_reads_what_was_written_since(self):
        mine, theirs, folded = self.read()
        self.assertEqual(len(mine), 42)                    # (and the seed's two)
        self.assertEqual(mine, theirs)
        self.assertGreater(folded, 10000)                  # the first read: every row, once
        self.assertEqual(self.read()[2], 0)                # nothing written: nothing read
        rnd = random.Random(7)
        for _ in range(3):
            self.write(rnd, 25)
            mine, theirs, folded = self.read()
            self.assertEqual(mine, theirs)
            self.assertEqual(folded, 25)                   # what was written, alone

    def test_who_started_an_agent_is_its_newest_started_by_record(self):
        """Step 26: the agent layer's `started_by` record in an agent's channel, as `galaxia actors new` writes it -- the
        newest one's `by`, and whether as a subagent, in the index and the SQL read alike; and on the home's record of it.
        One started here with no message yet (of its session's row alone) has it too."""
        one, other = self.made["channels"][:2]
        self.serve([{"op": "insert", "id": i, "gatherer": self.made["group"], "properties": {"channel": ch},
                     "events": [started_by(by, f"s{i}", subagent)]}
                    for i, (ch, by, subagent) in enumerate(((one, "lead-1", None), (one, "lead-2", True),
                                                            ("fresh-1", "lead-3", True)))])
        mine, theirs, _ = self.read()
        self.assertEqual(mine, theirs)
        by = {a.channel: (a.started_by, a.subagent) for a in mine}
        self.assertEqual((by[one], by[other]), (("lead-2", True), (None, False)))
        self.assertNotIn("fresh-1", by)                 # records alone: no agent of the list until its first message
        from galaxia.agents.model.agent import Agent, Listed
        fresh = Listed(agent=Agent(id="fresh-1", group=self.made["group"], harness="claude", cwd="/w",
                                   permission_mode="auto", created_at="2026-12-04T00:00:00+00:00"))
        records = {a["channel"]: a for a in view_home.group_agents(self.made["group"], [fresh])}
        self.assertEqual((records[one]["started_by"], records["fresh-1"]["started_by"]), ("lead-2", "lead-3"))
        self.assertEqual((records[one].get("subagent"), records["fresh-1"].get("subagent")), (True, True))
        self.assertNotIn("started_by", records[other])
        self.assertNotIn("subagent", records[other])

    def test_some_agents_alone(self):
        self.read()
        some = set(self.made["long"] + self.made["channels"][-3:])
        mine, theirs, _ = self.read(some)
        self.assertEqual(mine, theirs)
        self.assertEqual({a.channel for a in mine}, some)

    def test_a_read_of_the_home_written_to_and_read_by_another_meanwhile_reads_on(self):
        """A read of the home that opened its database, then waited while rows were written and another read caught
        the index up past them, reads on from there: never from the start, as from a snapshot older than the index,
        which its check takes for a database made again (a read transaction begun before the index's lock)."""
        kept = view_home.Kept()
        view_home.home([], kept)
        real, rnd, once = view_home._Reading.placement, random.Random(3), []

        def meanwhile(reading):                            # as the read has its database open
            got = real(reading)
            if not once:
                once.append(1)
                self.write(rnd, 5)
                view_home.home([], kept)                        # another read: the index caught up past them
            return got
        with unittest.mock.patch.object(view_home._Reading, "placement", meanwhile), \
                unittest.mock.patch.object(home_index.Index, "_reset", autospec=True,
                                           side_effect=home_index.Index._reset) as reset:
            view_home.home([], kept)
        self.assertEqual((once, reset.call_count), ([1], 0))
        self.assertEqual(self.read()[2], 0)                # and nothing left to fold in


if __name__ == "__main__":
    unittest.main()
