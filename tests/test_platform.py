"""`galaxia` (application_layer.server): what it reads from a home -- its gatherers and agents,
one agent over time, what a read held, the Gatherer's own model calls -- and the page,
served on localhost or written with its data inside it."""
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.context.manager import Manager  # noqa: E402
from galaxia.agents.context.store import operations as store  # noqa: E402
from galaxia.agents.context.store import paths  # noqa: E402
from galaxia.agents.context.policies.proactive_context_manager import ProactiveContextManager  # noqa: E402
from galaxia.agents.context.policies.proactive_context_manager.db import tables  # noqa: E402
from application_layer.server import livedocs, saved, server  # noqa: E402
from application_layer.server.views import home as views_home  # noqa: E402
from galaxia.agents.coordination import actors as coordination
from galaxia.agents.view import actors as view_actors  # noqa: E402
from galaxia.agents.coordination import watches as crew_watches  # noqa: E402
from galaxia.agents.store import log as agent_log
from galaxia.agents.view import events as view_events
from galaxia.agents.view import home as view_home
from galaxia.agents.view import parts as view_parts
from galaxia.agents.view import reads as view_reads
from galaxia.agents.runtime import sessions  # noqa: E402
from galaxia.agents.view import feed  # noqa: E402
from galaxia.agents.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.store import db as dstore  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
import page_source  # noqa: E402
from channels import ch  # noqa: E402
from scripted import PREAMBLE, ScriptedLLM, agent, conversation, long_turn, user  # noqa: E402
from test_platform_store import old_branch_rows  # noqa: E402
import codex_items  # noqa: E402
from replies import answered, insert, turn  # noqa: E402
from galaxia.agents.context.calls import records  # noqa: E402
from galaxia.agents.context.calls.migrate import shape_of  # noqa: E402


class HomeBase(unittest.TestCase):
    """A home of the test's own, with gatherer `g`: agent c1 with a history, reads (one
    with the provider's count and the harness's limit) and a build; agent c2 with events only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = paths.TRACE_DIR, paths.AG_HOME
        paths.AG_HOME = os.path.join(self.tmp.name, "ag")
        paths.TRACE_DIR = os.path.join(paths.AG_HOME, "gatherers")
        self.saved_home = platform_home.point_at(self.tmp.name)            # the platform reads the same home: ag's
        self.ag_home = paths.AG_HOME                                        # in its ag/
        self.hosts = []                                   # apps' hosts a test makes: closed in tearDown
        self.stops = []                                   # what a test serves on the home: stopped in tearDown
        os.makedirs(os.path.join(paths.TRACE_DIR, "g"))
        with open(os.path.join(paths.TRACE_DIR, "g", "gatherer.toml"), "w") as fh:
            fh.write('policy = "proactive_context_manager"\n')
        self.policy = ProactiveContextManager(codex_items.FORMAT, ScriptedLLM(),
                                              options={"min_context_tokens": 0, "sync_seconds": 0, "require_smaller": False})
        self.m = Manager(self.policy)
        self.m.init("g")
        items = codex_items.CodexItems(self.m)
        turn(self.m, "g", ch("c1"), "codex")                                 # its hook recorded its call, and the harness
        turn(self.m, "g", ch("c2"), "codex")
        for item in PREAMBLE + conversation(4) + long_turn(2, start=50):
            items.insert("g", item, channel_id="c1")
        self.reads = []
        for limit in (None, 244800):
            ctx, read_id = self.m._context("g", store.high_water(self.m._conn("g")), ch("c1"), limit)
            self.reads.append(read_id)
        self.m.record_real_tokens("g", self.reads[0], 9999)
        self.build_id = tables.create_build(self.m._conn("g"), "c1")
        self.policy.build("g", ch("c1"), self.build_id)
        items.insert("g", user("the next request", 90), channel_id="c1")   # a new turn: the build is taken
        self.reads.append(self.m._context("g", store.high_water(self.m._conn("g")), ch("c1"), 244800)[1])
        items.insert("g", PREAMBLE[0], channel_id="c2")

    def tearDown(self):
        # Before the home goes: what writes in it stopped -- a platform the test serves, its apps' backends (an app
        # in its own process among them), the hosts' writes of what they were handed. Stopped only in the cleanups,
        # which run after tearDown, they would write in the home while it is being removed.
        for stop in reversed(getattr(self, "stops", [])):
            stop()
        for h in getattr(self, "hosts", []):              # apps' hosts (app_host.py): written, and their backends
            h.close()                                     # stopped (once: a server's close closes its own too)
        paths.TRACE_DIR, paths.AG_HOME = self.saved
        platform_home.point_at(self.saved_home)
        self.tmp.cleanup()

    def before_home_goes(self, fn) -> None:
        """`fn` -- what stops something that writes in the test's home -- run before the home goes (tearDown), or, the
        test failing before its tearDown (in setUp), in the cleanups. Once, whichever comes first."""
        done = []

        def once():
            if not done:
                done.append(True)
                fn()
        self.stops.append(once)
        self.addCleanup(once)

    def serving(self, httpd) -> None:
        """A platform the test serves on its home (server.serve, its serve_forever started): shut down and closed
        before the home goes."""
        self.before_home_goes(lambda: (httpd.shutdown(), httpd.server_close()))

    def log_call(self, name, **record):
        os.makedirs(os.path.join(paths.AG_HOME, "logs", "llm"), exist_ok=True)
        with open(os.path.join(paths.AG_HOME, "logs", "llm", name), "w") as fh:
            json.dump(record, fh)


class DataTest(HomeBase):
    def test_the_home_lists_each_gatherer_s_agents_with_their_state(self):
        h = view_home.home()
        (g,) = h["gatherers"]
        self.assertEqual((g["name"], g["policy"]), ("g", "proactive_context_manager"))
        agents = {a["channel"]: a for a in g["agents"]}
        self.assertEqual(set(agents), {"c1", "c2"})
        c1 = agents["c1"]
        self.assertEqual((c1["reads"], c1["limit_tokens"], c1["harness"]), (3, 244800, "codex"))
        self.assertEqual(c1["last_user_message"], "the next request")        # what it was last asked
        self.assertIsNone(c1["recap"])
        insert(self.m, "g", ch("c1"), [records.recap("An older recap.")])
        insert(self.m, "g", ch("c1"), [records.recap("Counting rows; next, the columns.")])
        c1 = next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c1")
        self.assertEqual(c1["recap"]["text"], "Counting rows; next, the columns.")   # its newest recap
        self.assertTrue(c1["recap"]["at"])
        self.assertEqual(c1["last_user_message"], "the next request")        # a recap is not a message
        self.assertIsNone(c1["name"])
        insert(self.m, "g", ch("c1"), [records.name("Count rows", "codex")])
        time.sleep(0.002)
        insert(self.m, "g", ch("c1"), [records.name("Count the rows", "codex")])
        c1 = next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c1")
        self.assertEqual(c1["name"], {"text": "Count the rows", "by": "codex"})   # the newest it was given
        time.sleep(0.002)
        insert(self.m, "g", ch("c1"), [records.name("Rows", "user")])
        time.sleep(0.002)
        insert(self.m, "g", ch("c1"), [records.name("Count rows again", "codex")])
        c1 = next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c1")
        self.assertEqual(c1["name"], {"text": "Rows", "by": "user"})              # the user's, over a newer one
        self.assertTrue(c1["running"])                      # read just now
        self.assertFalse(agents["c2"]["running"] and agents["c2"]["reads"])
        created = [a["created"] for a in g["agents"]]                      # in place: newest created first,
        self.assertEqual(created, sorted(created, reverse=True))          # whatever happened since
        self.assertEqual(g["created"], min(created))

    def test_the_home_reads_every_event_a_fixed_number_of_times_however_many_agents(self):
        """Each agent's events found by ag's index on the channel, not by a scan of them all: by the bare column,
        a home of 64 agents in a 425 MB file took 2 s, every update."""
        def scans():
            run, connect = [], dstore.group_db

            def traced(gatherer):
                conn = connect(gatherer)
                if conn is not None:
                    conn.set_trace_callback(run.append)
                return conn
            with unittest.mock.patch.object(dstore, "group_db", traced):
                view_home.home()
            conn = sqlite3.connect(paths.db_path("g"))
            try:
                return sum(any(d.split(" USING")[0] in ("SCAN events", "SCAN e", "SCAN e2")
                               for *_, d in conn.execute("EXPLAIN QUERY PLAN " + sql))
                           for sql in run if sql.lstrip().upper().startswith("SELECT"))
            finally:
                conn.close()
        two = scans()
        items = codex_items.CodexItems(self.m)
        for c in ("c3", "c4", "c5"):
            items.insert("g", PREAMBLE[0], channel_id=c)
        self.assertEqual(scans(), two)

    def test_an_agent_over_time(self):
        a = view_reads.agent("g", "c1", [])
        self.assertEqual([r["read_id"] for r in a["reads"]], self.reads)
        first, second, third = a["reads"]
        self.assertEqual((first["real_tokens"], first["limit_tokens"], second["limit_tokens"]), (9999, None, 244800))
        self.assertTrue(all(r["est_tokens"] and r["sent_tokens"] >= r["est_tokens"] for r in a["reads"]))
        self.assertEqual([r["rebuild"] for r in a["reads"]], [False, False, True])   # the third took the build
        self.assertEqual(a["rebuilds"], 1)
        self.assertEqual(a["builds"][0]["build_id"], self.build_id)
        self.assertGreaterEqual(len(a["tasks"]), 2)
        self.assertEqual(third["tasks"], sum(1 for t in a["tasks"] if t["started"] <= third["at"]))
        self.assertTrue(all(t["started"] for t in a["tasks"]))

    def test_every_call_s_tokens_added_up_by_kind(self):
        a = view_reads.agent("g", "c1", [])
        u = a["usage"]
        self.assertEqual(u["tokens"], sum(r["sent_tokens"] for r in a["reads"]))    # each message once per call
        self.assertEqual(u["calls"], 3)
        self.assertEqual(u["real_tokens"], 9999)
        groups = {e["group"] for e in u["entries"]}
        self.assertTrue({"Recent history", "Kept from before the cut", "ag's sections"} <= groups)

    def test_a_call_s_count_is_as_ag_kept_it_then(self):
        before = view_reads.agent("g", "c1", [])["reads"]
        conn = sqlite3.connect(paths.db_path("g"))
        kept = dict(conn.execute("SELECT read_id, sent_tokens FROM _reads WHERE p_channel = 'c1'"))
        conn.execute("UPDATE events SET tokens = 0, counted = 1 WHERE p_channel = 'c1'")   # sizes set since
        conn.commit()
        conn.close()
        after = view_reads.agent("g", "c1", [])["reads"]
        self.assertEqual([r["recorded_tokens"] for r in after], [kept[r["read_id"]] for r in after])
        self.assertEqual([r["recorded_tokens"] for r in after], [r["recorded_tokens"] for r in before])
        self.assertTrue(all(r["recorded_tokens"] for r in after))
        self.assertLess(after[-1]["sent_tokens"], before[-1]["sent_tokens"])               # the breakdown, as now

    def test_a_file_from_before_reads_had_sizes_still_has_ag_s_count(self):
        conn = sqlite3.connect(paths.db_path("g"))
        conn.executescript("ALTER TABLE _reads DROP COLUMN est_tokens; ALTER TABLE _reads DROP COLUMN real_tokens; "
                           "ALTER TABLE _reads DROP COLUMN limit_tokens;")
        conn.close()
        reads = view_reads.agent("g", "c1", [])["reads"]
        self.assertTrue(all(r["sent_tokens"] > 0 and r["est_tokens"] is None and r["real_tokens"] is None for r in reads))
        conn = sqlite3.connect(paths.db_path("g"))
        conn.executescript("ALTER TABLE _reads DROP COLUMN sent_tokens;")
        conn.close()
        reads = view_reads.agent("g", "c1", [])["reads"]
        self.assertTrue(all(r["recorded_tokens"] is None and r["sent_tokens"] > 0 for r in reads))   # not kept: now's
        c1 = next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c1")
        self.assertEqual((c1["reads"], c1["real_tokens"]), (3, None))
        self.assertGreater(c1["sent_tokens"], 0)

    def test_what_a_read_held(self):
        r = view_reads.read("g", self.reads[-1])
        groups = {g["group"]: g for g in r["groups"]}
        self.assertIsNotNone(r["cut"])                           # made from the build: the history was cut
        self.assertIn("Recent history", groups)
        self.assertIn("Kept from before the cut", groups)         # the preamble
        self.assertIn("ag's sections", groups)                   # the build's sections
        self.assertEqual(sum(g["tokens"] for g in r["groups"]),
                         view_reads.agent("g", "c1", [])["reads"][-1]["sent_tokens"])   # what the chart plots

    def test_the_context_item_by_item(self):
        c = view_reads.context("g", self.reads[-1])
        self.assertEqual([i["position"] for i in c["items"]], list(range(len(c["items"]))))     # in order
        self.assertEqual(c["tokens"], view_reads.agent("g", "c1", [])["reads"][-1]["sent_tokens"])
        groups = [i["group"] for i in c["items"]]
        self.assertIn("ag's sections", groups)
        self.assertTrue(all(i["text"] for i in c["items"] if i["group"] == "ag's sections"))   # the section's text
        self.assertEqual(c["basis"], str(self.build_id))
        old = view_parts.TEXT_CHARS
        view_parts.TEXT_CHARS = 5
        try:
            clipped = view_reads.context("g", self.reads[-1])["items"]
        finally:
            view_parts.TEXT_CHARS = old
        self.assertTrue(all(len(i["text"]) <= 5 for i in clipped) and any(i["clipped"] for i in clipped))

    def test_a_pending_answer_is_the_agent_s_latest_activity(self):
        c1 = lambda: next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c1")   # noqa: E731
        before = c1()["last"]
        time.sleep(0.01)
        reply = {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}
        answered(self.m, "g", {"channel": "c1"}, [{"type": "agent_message", "payload": reply, "text": "Done."}], "msg_1")
        self.assertGreater(c1()["last"], before)                                  # the turn's answer: something new to look at
        self.assertEqual(next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c2")["last"],
                         next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c2")["last_event"])

    def test_a_side_call_storing_the_reply_is_no_activity_of_the_agent_s(self):
        """Claude Code's recap, or prompt suggestion, stores the conversation's events -- the reply that ended
        the turn among them, which was pending -- minutes after it came. The agent's latest activity stays
        when the reply came (kept on its read), so a reader who has looked since does not see it Finished
        again; nor does its status change."""
        c1 = lambda: next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c1")   # noqa: E731
        reply = agent("Done.", 91)
        answered(self.m, "g", {"channel": "c1"}, [{"type": "message", "payload": reply, "text": "Done."}],
                 "msg_1", "end_turn", read_id=self.reads[-1])
        before = c1()
        time.sleep(0.01)
        codex_items.CodexItems(self.m).insert("g", reply, channel_id="c1")      # the side call: stored, so no longer pending
        after = c1()
        self.assertGreater(after["last_event"], before["last"])
        self.assertEqual((after["last"], after["status"], after["turn_over"]),     # when the reply came
                         (before["last"], before["status"], before["turn_over"]))

    def test_an_agent_whose_read_log_stayed_behind_is_active_as_of_its_answer(self):
        """`ag home merge` copies a gatherer's events into the home's database, not its read log: an agent of it has
        its answer there but no read. Its latest activity stays when the answer came -- not its newest event, stored
        after it -- so a reader who looked at it since does not see it Finished again."""
        c1 = lambda: next(a for a in view_home.home()["gatherers"][0]["agents"] if a["channel"] == "c1")   # noqa: E731
        reply = agent("Done.", 91)
        answered(self.m, "g", {"channel": "c1"}, [{"type": "message", "payload": reply, "text": "Done."}],
                 "msg_1", "end_turn", read_id=self.reads[-1])
        before = c1()
        time.sleep(0.01)
        codex_items.CodexItems(self.m).insert("g", reply, channel_id="c1")      # the answer's events, stored after it
        conn = sqlite3.connect(paths.db_path("g"))
        conn.execute(f"DELETE FROM _reads WHERE {agent_log.CHANNEL} = 'c1'")         # the read log left behind
        conn.commit()
        conn.close()
        after = c1()
        self.assertEqual(after["reads"], 0)
        self.assertGreater(after["last_event"], before["last"])
        self.assertEqual(after["last"], before["last"])                          # when the answer came

    def test_the_pending_answer_follows_the_latest_context(self):
        self.assertEqual(view_reads.agent("g", "c1", [])["pending"], [])                 # the last call carried all of it
        reply = {"role": "assistant", "content": [{"type": "text", "text": "There are 42 rows."}]}
        answered(self.m, "g", {"channel": "c1"}, [{"type": "agent_message", "payload": reply, "text": "There are 42 rows."},
                                                   {"type": "agent_reasoning", "payload": {"content": [
                                                       {"type": "thinking", "thinking": "count them"}]}}], "msg_1")   # no text: its words
        got = view_reads.agent("g", "c1", [])["pending"]
        self.assertEqual([(i["group"], i["name"], i["text"]) for i in got],
                         [("Pending", "agent_message", "There are 42 rows."), ("Pending", "agent_reasoning", "count them")])
        self.assertGreater(got[0]["tokens"], 0)
        self.assertEqual(view_reads.agent("g", "c2", [])["pending"], [])                 # another channel's: not this one's
        codex_items.CodexItems(self.m).insert("g", agent("There are 42 rows.", 92), channel_id="c1")   # the next call carried it
        self.assertEqual(view_reads.agent("g", "c1", [])["pending"], [])

    def test_what_came_after_the_latest_read_follows_it(self):
        self.assertEqual(view_reads.agent("g", "c1", [])["after_read"], [])           # the latest read has all of it
        reply = {"role": "assistant", "content": [{"type": "text", "text": "Checking."}]}
        answered(self.m, "g", {"channel": "c1"}, [{"type": "agent_message", "payload": reply, "text": "Checking."}], "msg_1")
        self.assertEqual([i["text"] for i in view_reads.agent("g", "c1", [])["after_read"]], ["Checking."])   # pending alone
        items = codex_items.CodexItems(self.m)
        items.insert("g", agent("All done.", 91), channel_id="c1")             # a side call stored the answer, logged no read
        got = view_reads.agent("g", "c1", [])
        self.assertEqual(got["pending"], [])
        after = got["after_read"]
        self.assertEqual([i["group"] for i in after], [view_reads.AFTER_READ])
        self.assertIn("All done.", after[0]["text"])
        self.assertGreater(after[0]["row_id"], got["reads"][-1]["row_id"])
        answered(self.m, "g", {"channel": "c1"}, [{"type": "agent_message", "payload": reply, "text": "Next."}], "msg_2")
        self.assertEqual([i["group"] for i in view_reads.agent("g", "c1", [])["after_read"]],
                         [view_reads.AFTER_READ, view_reads.PENDING])                       # by time: the stored one, then pending
        self.assertEqual(view_reads.agent("g", "c2", [])["after_read"], [])           # another channel's: not this one's
        items.insert("g", agent("Next.", 93), channel_id="c1")                  # the next call carried it
        self.reads.append(self.m._context("g", store.high_water(self.m._conn("g")), ch("c1"), 244800)[1])
        self.assertEqual(view_reads.agent("g", "c1", [])["after_read"], [])           # a new read: in its context now

    def test_a_stretch_of_the_agent_s_own_history(self):
        tasks = view_reads.agent("g", "c1", [])["tasks"]
        first = tasks[0]
        h = view_reads.history("g", "c1", first["first_row"], first["last_row"])
        rows = [i["row_id"] for i in h["items"]]
        self.assertEqual((rows[0], rows[-1]), (first["first_row"], first["last_row"]))
        self.assertEqual(rows, sorted(rows))
        since = view_reads.history("g", "c1", tasks[-1]["last_row"] + 1)                 # after the last task: to the end
        self.assertTrue(all(i["row_id"] > tasks[-1]["last_row"] for i in since["items"]))
        self.assertEqual(view_reads.history("g", "c2", 1)["items"][0]["name"], "context")   # only the channel's own
        reply = {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}
        answered(self.m, "g", {"channel": "c1"}, [{"type": "agent_message", "payload": reply, "text": "Done."}], "msg_2")
        self.assertEqual(view_reads.history("g", "c1", tasks[-1]["last_row"] + 1)["items"][-1]["text"], "Done.")   # to the end: the pending answer last
        self.assertNotIn("Done.", [i["text"] for i in view_reads.history("g", "c1", first["first_row"], first["last_row"])["items"]])

    def test_the_conversation_as_the_transcript_shows_it(self):
        everything = view_events.transcript("g", "c1")
        rows = [i["row_id"] for i in everything["items"]]
        self.assertEqual(rows, sorted(rows))
        self.assertTrue(all(i["parts"] for i in everything["items"]))
        self.assertFalse(everything["earlier"])
        self.assertTrue(everything["newest"])
        with unittest.mock.patch.object(view_events, 'TRANSCRIPT_ITEMS', 3):
            newest = view_events.transcript("g", "c1")                                 # the newest few, and earlier ones said
            self.assertEqual([i["row_id"] for i in newest["items"]], rows[-3:])
            self.assertTrue(newest["earlier"])
            before = view_events.transcript("g", "c1", before=rows[-3])
            self.assertEqual([i["row_id"] for i in before["items"]], rows[-6:-3])
            self.assertFalse(before["newest"])
            after = view_events.transcript("g", "c1", after=rows[0])                  # a page after a row: not the newest yet
            self.assertEqual([i["row_id"] for i in after["items"]], rows[1:4])
            self.assertFalse(after["newest"])
        reply = {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}
        answered(self.m, "g", {"channel": "c1"}, [{"type": "agent_message", "payload": reply, "text": "Done."}], "msg_2")
        since = view_events.transcript("g", "c1", after=rows[-1])                      # nothing stored since: the pending answer
        self.assertEqual(since["items"], [{"row_id": None, "type": "agent_message", "at": since["items"][0]["at"],
                                           "parts": [{"kind": "text", "role": "assistant", "text": "Done."}]}])
        self.assertNotIn(None, [i["row_id"] for i in view_events.transcript("g", "c1", before=rows[-1])["items"]])
        self.assertIn("error", view_events.transcript("nope", "c1"))

    def test_the_gatherer_s_calls_go_to_the_agent_by_job_or_by_time(self):
        build = view_reads.agent("g", "c1", [])["builds"][0]
        self.log_call("1-a-1-summarize.json", purpose="summarize", model="openai/gpt-4o-mini",
                      started="2000-01-01T00:00:00+00:00", usage={"prompt_tokens": 1000, "completion_tokens": 100},
                      seconds=1.0, error=None, job={"gatherer": "g", "job": "build", "id": 1, "properties": {"channel": "c1"}})
        self.log_call("2-b-1-rank.json", purpose="rank", model="codex/gpt-5.5", seconds=2.0, error=None,
                      started=time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(build["started"])),
                      usage={"input_tokens": 50, "output_tokens": 5})
        self.log_call("3-c-1-rank.json", purpose="rank", model="codex/gpt-5.5", seconds=2.0, error="boom",
                      started="2000-01-01T00:00:00+00:00", usage={})          # no job, outside every build
        llm = view_reads.agent("g", "c1")["llm"]
        by = {p["purpose"]: p for p in llm["by_purpose"]}
        self.assertEqual((by["summarize"]["calls"], by["rank"]["calls"]), (1, 1))
        self.assertEqual((by["rank"]["tokens_in"], by["rank"]["unpriced"]), (50, 1))   # a CLI model: no price
        self.assertEqual(view_reads.agent("g", "c2")["llm"]["total"]["calls"], 0)


class ReadableTest(unittest.TestCase):
    def test_the_words_of_an_event_ag_keeps_no_text_for(self):
        pi = {"api": "x", "role": "assistant", "content": [{"type": "thinking", "thinking": "Plan it."},
                                                             {"type": "text", "text": ""}]}
        self.assertEqual(agent_log.readable(json.dumps(pi)), "Plan it.")
        self.assertEqual(agent_log.readable(json.dumps({"role": "assistant", "content": [{"type": "text", "text": ""}]})), "")
        codex = {"type": "reasoning", "summary": [{"type": "summary_text", "text": "Checking."}], "encrypted_content": "zz"}
        self.assertEqual(agent_log.readable(json.dumps(codex)), "Checking.")
        self.assertEqual(agent_log.readable('{"a": 1}'), '{"a": 1}')                 # no blocks: the payload itself


def drawn(*args, **kw):
    """data.parts, less how each call is shown and what its result's harness said of the run (their own tests)."""
    return [{k: v for k, v in p.items() if k not in ("action", "view", "shown", "exit", "took")} for p in view_parts.parts(*args, **kw)]


class PartsTest(unittest.TestCase):
    """Each harness's events as the transcript's parts, read by its channel's harness's rules: the same parts whoever
    wrote them."""

    def test_claude_code_s_blocks(self):
        call = {"role": "assistant", "content": [{"type": "thinking", "thinking": "Look first.", "signature": "s"},
                                                 {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}]}
        self.assertEqual(drawn("tool_call", json.dumps(call), None, harness="claude"),
                         [{"kind": "thinking", "text": "Look first."},
                          {"kind": "call", "id": "t1", "name": "Bash", "input": {"command": "ls"}}])
        out = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                                            "content": [{"type": "text", "text": "no such file"}, {"type": "image"}]}]}
        self.assertEqual(drawn("tool_output", json.dumps(out), None, harness="claude"),
                         [{"kind": "result", "id": "t1", "error": True, "text": "no such file\n[image]"}])
        said = {"role": "assistant", "content": [{"type": "text", "text": "**Done.**"}]}
        self.assertEqual(drawn("agent_message", json.dumps(said), None, harness="claude"), [{"kind": "text", "role": "assistant", "text": "**Done.**"}])
        system = {"role": "system", "content": [{"type": "text", "text": "env"}]}
        self.assertEqual(drawn("context", json.dumps(system), "env", harness="claude"),     # as its rules read it
                         [{"kind": "note", "name": "context", "text": "env", "said": {"kind": "environment", "detail": {}}}])

    def test_codex_s_items(self):
        call = {"type": "function_call", "name": "shell", "arguments": json.dumps({"command": ["ls"]}), "call_id": "c1"}
        self.assertEqual(drawn("tool_call", json.dumps(call), None, harness="codex"),
                         [{"kind": "call", "id": "c1", "name": "shell", "input": {"command": ["ls"]}}])
        out = {"type": "function_call_output", "call_id": "c1", "output": "a\nb"}
        self.assertEqual(drawn("tool_output", json.dumps(out), None, harness="codex"), [{"kind": "result", "id": "c1", "error": False, "text": "a\nb"}])
        patch = {"type": "custom_tool_call", "name": "apply_patch", "input": "*** Begin Patch", "call_id": "c2"}
        self.assertEqual(drawn("tool_call", json.dumps(patch), None, harness="codex")[0]["input"], "*** Begin Patch")
        said = {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Done."}]}
        self.assertEqual(drawn("agent_message", json.dumps(said), None, harness="codex"), [{"kind": "text", "role": "assistant", "text": "Done."}])
        hidden = {"type": "reasoning", "summary": [], "encrypted_content": "zz"}
        self.assertEqual(drawn("agent_reasoning", json.dumps(hidden), None, harness="codex"), [{"kind": "thinking", "text": ""}])

    def test_the_same_view_for_every_harness_from_what_its_rules_read(self):
        image = {"role": "user", "content": [{"type": "image", "source": {"type": "base64", "data": "x"}}]}
        self.assertEqual(drawn("user_message", json.dumps(image), None, harness="claude"),      # Part.attachment
                         [{"kind": "note", "name": "image", "text": "[image]"}])
        script = {"type": "custom_tool_call", "call_id": "x1", "name": "exec",
                  "input": 'await tools.exec_command({cmd: "ls"}); await tools.apply_patch("*** Begin Patch")'}
        self.assertEqual([(c["name"], c["input"], c["view"]["shape"]) for c in           # ToolCall.calls, each as shown
                          view_parts.parts("tool_call", json.dumps(script), None, harness="codex")[0]["calls"]],
                         [("exec_command", {"cmd": "ls"}, "shell"), ("apply_patch", "*** Begin Patch", "patch")])
        thought = {"role": "model", "parts": [{"text": "hmm", "thought": True}]}
        self.assertEqual(drawn("agent_reasoning", json.dumps(thought), None, harness="antigravity"),
                         [{"kind": "thinking", "text": "hmm"}])
        # a row stored as the user's under older rules is the harness's own once its rules say so
        withheld = {"role": "user", "content": [{"type": "text", "text": "Your response above was stopped by a safety "
                    "classifier — this is not a tool or API error. The rest of it was withheld, and tool calls in it that had "
                    "not finished did not run. Do not produce that content again, even reworded."}]}
        got = drawn("user_message", json.dumps(withheld), None, harness="claude")
        self.assertEqual((got[0]["kind"], got[0]["said"]["kind"]), ("note", "retry_note"))

    def test_each_call_shown_by_its_shape_and_each_result_less_its_harness_s_lines(self):
        claude = {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Edit", "input": {
            "file_path": "/w/a.py", "old_string": "x", "new_string": "y"}}]}
        [call] = view_parts.parts("tool_call", json.dumps(claude), None, harness="claude")
        self.assertEqual((call["action"], call["view"]), ("edit", {"shape": "edit", "title": "Update", "path": "/w/a.py",
                                                                  "all": False, "edits": [{"old": "x", "new": "y"}]}))
        agy = {"role": "model", "parts": [{"functionCall": {"id": "t", "name": "edit_file", "args": {
            "Path": "/w/a.py", "Target": "x", "Replacement": "y"}}}]}
        self.assertEqual(view_parts.parts("tool_call", json.dumps(agy), None, harness="antigravity")[0]["view"],
                         {"shape": "edit", "title": "Update", "path": "/w/a.py", "edits": [{"old": "x", "new": "y"}]})
        failed = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "is_error": True, "content":
                  "Exit code 2\nls: x: No such file\nShell cwd was reset to /w"}]}
        [r] = view_parts.parts("tool_output", json.dumps(failed), None, harness="claude")
        self.assertEqual((r["shown"], r["exit"]), ("ls: x: No such file", "2"))
        ran = {"type": "function_call_output", "call_id": "c", "output": "Wall time: 0.2 seconds\nProcess exited with code 0\n"
                                                                        "Output:\nhi\n"}
        [r] = view_parts.parts("tool_output", json.dumps(ran), None, harness="codex")
        self.assertEqual((r["shown"], r["exit"], r["took"]), ("hi\n", "0", "0.2 seconds"))

    def test_a_note_says_what_its_rules_read_of_it(self):
        report = {"type": "agent_message", "author": "/root/count_a", "content": [{"type": "input_text",
                  "text": "Message Type: FINAL_ANSWER\nTask name: count\nSender: /root/count_a\nPayload:\n391"}]}
        said = view_parts.parts("context", json.dumps(report), None, harness="codex")[0].get("said")
        self.assertEqual(said, {"kind": "agent_report", "detail": {"between": True, "from": "/root/count_a", "text": "391"}})
        bare = {"role": "user", "content": [{"type": "text", "text": "Draw it plainly.\n\nARGUMENTS: a bar chart"}]}
        self.assertEqual(view_parts.parts("context", json.dumps(bare), None, harness="claude")[0]["said"]["kind"], "user")
        said = view_parts.parts("context", json.dumps(bare), None, harness="claude", kind="skill")[0]["said"]   # as stored
        self.assertEqual(said, {"kind": "skill", "detail": {"name": "", "args": "a bar chart", "instructions": "Draw it plainly."}})
        skill = {"role": "user", "content": [{"type": "text", "text": "Base directory for this skill: /s/greet\n\nSay hi."}]}
        self.assertEqual(view_parts.parts("context", json.dumps(skill), None)[0]["said"]["kind"], "skill")   # its harness not known

    def test_an_unknown_shape_shows_its_words_and_long_text_is_clipped(self):
        self.assertEqual(view_parts.parts("user_message", json.dumps({"info": {}, "text": "x"}), "hello"),
                         [{"kind": "text", "role": "user", "text": "hello"}])
        long = {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Write",
                                                  "input": {"content": "x" * (view_parts.TEXT_CHARS + 10)}}]}
        got = view_parts.parts("tool_call", json.dumps(long), None)[0]["input"]["content"]
        self.assertTrue(got.startswith("x" * view_parts.TEXT_CHARS) and got.endswith("(10 more characters)"))


class HarnessTest(unittest.TestCase):
    """Which harness an agent from before its hook recorded its calls ran on, from its events' shape: what copying an
    older gatherer's tables into records records (migrate.py's `shape_of`)."""

    def test_each_harness_s_events(self):
        user = {"role": "user", "content": [{"type": "text", "text": "hi"}]}       # pi and Claude Code alike
        cases = {
            "codex": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}],
            "claude": [user, {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}]}],
            "pi": [user, {"role": "assistant", "api": "google-generative-ai", "content": [{"type": "toolCall", "name": "read"}]}],
            "opencode": [{"info": {"role": "user", "sessionID": "ses_1"}, "parts": []}],
        }
        for harness, payloads in cases.items():
            self.assertEqual(shape_of(payloads), harness, harness)
        self.assertIsNone(shape_of([user]))                 # a lone user message tells nothing


def snapshot() -> dict:
    """What `galaxia --out` writes inside the page (views/home.py's `snapshot`)."""
    return views_home.snapshot(LocalAgentAPI(AgentParts(sessions=None, hub=None)))


@unittest.skipUnless(os.path.exists(server.INDEX), "the page is not built: python -m application_layer.server.page_build")
class PageTest(HomeBase):
    def test_a_snapshot_stands_alone(self):
        text = server.page(snapshot())
        self.assertNotIn("/*SNAPSHOT*/null", text)
        self.assertNotIn('src="/assets/', text)                            # its script and styles inside it
        self.assertEqual(len(re.findall(r'^\s*<script type="module">', text, re.M)), 1)   # (its own code, inlined, may
        #                                                                  # say it in a string: the Sidebar's frame's)
        embedded = text.split("window.AG_SNAPSHOT = ", 1)[1].split(";</script>", 1)[0]
        snap = json.loads(embedded.replace("<\\/", "</"))
        self.assertIn("g\u0000c1", snap["agents"])
        self.assertIn(f"g\u0000{self.reads[-1]}", snap["reads"])     # the last read's contents, inside
        self.assertIn(f"g\u0000{self.reads[-1]}", snap["contexts"])

    @unittest.skipUnless(server.side_snapshot(), "the Sidebar's panel is not built for a snapshot")
    def test_a_snapshot_carries_the_sidebar(self):
        """Its list the Sidebar's: the Sidebar's snapshot build inside it (SNAPSHOT.side), its stylesheet in its page,
        its one script beside it, never closing what it goes in."""
        text = server.page(snapshot())
        snap = json.loads(text.split("window.AG_SNAPSHOT = ", 1)[1].split(";</script>", 1)[0].replace("<\\/", "</"))
        side = snap["side"]
        self.assertIn('<aside id="agents">', side["html"])
        self.assertIn("<style>", side["html"])
        self.assertNotIn("<script", side["html"])
        self.assertNotIn("</script", side["script"])
        self.assertIn("AG_SNAPSHOT_HOST", side["script"])

    def test_the_page_carries_its_markdown_libraries(self):
        text = server.page()
        self.assertNotIn("<!--VENDOR-->", text)
        self.assertIn("marked v15", text)
        self.assertIn("DOMPurify", text)
        self.assertEqual(len(re.findall(r"^<script>", text, re.M)), 6)          # the two libraries, xterm.js and its fit and WebGL add-ons, the snapshot's line
        self.assertRegex(text, r'<script type="module" crossorigin src="/assets/[\w.-]+\.js">')   # then the page's own
        self.assertIn(".xterm-helper-textarea", text)                       # xterm.js's stylesheet

    def test_a_snapshot_has_no_terminal(self):
        text = server.page(snapshot())
        self.assertEqual(len(re.findall(r"^<script>", text, re.M)), 3)    # the two libraries, the snapshot's line (the page's
        #                                                                  # own code, inlined, may say "<script>" in a string)
        self.assertNotIn(".xterm-helper-textarea", text)

    def test_the_build_s_files_are_served_and_nothing_beside_them(self):
        name = re.search(r'src="/assets/([\w.-]+\.js)"', server.page()).group(1)
        self.assertTrue(server.asset(name))
        self.assertIsNone(server.asset("../index.html"))
        self.assertIsNone(server.asset(".hidden"))
        self.assertIsNone(server.asset("no-such.js"))

    def test_a_snapshot_cannot_close_its_script(self):
        text = server.page({"home": {"x": "</script><script>alert(1)</script>"}})
        self.assertEqual(text.count("</script>"), server.page({}).count("</script>"))

    def test_each_harness_as_harness_kit_describes_it_and_the_page_names_none(self):
        from galaxia.agents import harnesses
        info = view_home.home()["harness_info"]
        self.assertEqual(set(info), set(harnesses.HARNESSES))
        self.assertEqual(info["codex"]["label"], "Codex")
        self.assertTrue(info["claude"]["mark"].startswith("<svg"))
        self.assertEqual([n for n, i in info.items() if i["runs"]], harnesses.runnable())
        self.assertFalse(info["codex"]["fullscreen"])
        self.assertEqual(info["claude"]["stopped"]["lead"], "⎿")
        snap = server.page(snapshot()).split("window.AG_SNAPSHOT = ", 1)[1].split(";</script>", 1)[0]
        self.assertIn("harness_info", json.loads(snap.replace("<\\/", "</"))["home"])       # a snapshot's, too
        page = page_source.script()
        for gone in ("const HARNESS =", "BADGES", "ANTIGRAVITY_ARCH", "CHAT_HARNESSES", "STOPPED_SAYS", '!== "codex"'):
            self.assertNotIn(gone, page)                  # each harness's look and screen: harness_kit's

    def test_the_server_answers_the_page_and_its_data(self):
        httpd = server.serve("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.serving(httpd)                               # stopped before the home goes
        url = f"http://127.0.0.1:{httpd.server_port}"
        get = lambda path: urllib.request.urlopen(url + path, timeout=10)  # noqa: E731
        self.assertIn("<title>Galaxia</title>", get("/").read().decode())     # the page, built or saying how to build it
        self.assertIn(b"marked v15", get("/vendor/marked.min.js").read(300))   # a vendored script, on its own
        self.assertEqual(json.load(get("/api/home"))["gatherers"][0]["name"], "g")
        self.assertEqual(len(json.load(get("/api/agent?gatherer=g&channel=c1"))["reads"]), 3)
        self.assertTrue(json.load(get(f"/api/read?gatherer=g&read_id={self.reads[0]}"))["groups"])
        self.assertTrue(json.load(get(f"/api/context?gatherer=g&read_id={self.reads[0]}"))["items"])
        self.assertTrue(json.load(get("/api/history?gatherer=g&channel=c1&from=1&to=5"))["items"])
        self.assertTrue(json.load(get("/api/transcript?gatherer=g&channel=c1"))["items"])
        self.assertTrue(json.load(get("/api/transcript?gatherer=g&channel=c1&after=1"))["items"])
        self.assertIn("turns", json.load(get("/api/files?gatherer=g&channel=c1")))
        with self.assertRaises(urllib.error.HTTPError) as caught:
            get("/api/read?gatherer=g&read_id=x")
        self.assertEqual(caught.exception.code, 404)

    def test_a_home_with_agent_branches_from_before_opens_and_keeps_their_tables_as_they_were(self):
        old_branch_rows("projects", gatherer="g", path="/w/repo", remote=None, added=1.0)
        old_branch_rows("branches", session_id="c1", gatherer="g", project="/w/repo", worktree="/w/repo-worktrees/ag-c1",
                        branch="ag/c1", start="abc", approve=1, created=1.0)
        old_branch_rows("branch_files", session_id="c1", path="a.py", base="x = 1\n", held='{"k": "file"}')

        def tables():
            conn = sqlite3.connect(dstore.path())
            try:
                return {t: sorted(conn.execute(f"SELECT * FROM {t}")) for t in ("projects", "branches", "branch_files")}
            finally:
                conn.close()
        before = tables()
        httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.serving(httpd)                               # stopped before the home goes
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}/api/home", timeout=30) as r:
            home = json.load(r)
        [g] = [g for g in home["gatherers"] if g["name"] == "g"]
        self.assertIn("c1", [a["channel"] for a in g["agents"]])
        self.assertNotIn("branches", home)
        self.assertEqual(tables(), before)                # not read, moved or dropped: another platform's, if any

    def test_the_page_installs_as_an_app_with_its_icons(self):
        httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.serving(httpd)                               # stopped before the home goes
        url = f"http://127.0.0.1:{httpd.server_port}"
        get = lambda path: urllib.request.urlopen(url + path, timeout=10)  # noqa: E731
        size = lambda png: (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big"))  # noqa: E731
        r = get("/manifest.webmanifest")
        self.assertEqual(r.headers["content-type"], "application/manifest+json")
        app = json.load(r)
        self.assertEqual((app["name"], app["start_url"], app["display"]), ("Galaxia", "/", "standalone"))
        for icon in app["icons"]:                         # each there, a PNG of the size it says
            r = get(icon["src"])
            png = r.read()
            self.assertEqual((r.headers["content-type"], png[:8]), ("image/png", b"\x89PNG\r\n\x1a\n"))
            self.assertEqual("%dx%d" % size(png), icon["sizes"])
        kinds = {(i["purpose"], i["sizes"]) for i in app["icons"]}
        self.assertTrue({("any", "192x192"), ("any", "512x512"), ("maskable", "512x512")} <= kinds)  # Chrome's install
        self.assertEqual(size(get("/icons/apple-touch-icon.png").read()), (180, 180))
        for other in ("/icons/..", "/icons/logo.py", "/icons/%2e%2e%2fapi%2fpage.py"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                get(other)
            self.assertEqual(caught.exception.code, 404)
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        with open(os.path.join(root, "frontend", "compositor", "index.html")) as fh:
            head = fh.read().split("</head>")[0]
        self.assertIn('<link rel="manifest" href="/manifest.webmanifest">', head)
        self.assertIn('<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">', head)
        with open(os.path.join(root, "frontend", "desktop", "icon.png"), "rb") as fh:   # the desktop app's, in the Dock
            self.assertEqual(size(fh.read(24)), (1024, 1024))


class StopTest(HomeBase):
    """A platform stopped (`server_close`) is stopped: what its parts' threads have under way -- a look at the files
    open live, at the saved actors, at the watches -- ended before it returns, so none of it reaches the home after, as
    the home is removed."""

    def test_each_part_s_close_returns_once_its_look_under_way_has_ended(self):
        started = sessions.Sessions()
        self.addCleanup(started.close)
        closing = threading.Event()
        under_way: dict = {}
        looking: dict = {}                                # each part's thread, at its look

        def held(name, step):                             # a look begun, still going on as its part closes
            def look(*args, **kwargs):
                looking[name] = threading.current_thread()
                under_way.setdefault(name, threading.Event()).set()
                if closing.wait(10):
                    time.sleep(0.2)
                return step(*args, **kwargs)
            return look
        patches = [unittest.mock.patch.object(livedocs.LiveDocs, "look", held("live-docs", livedocs.LiveDocs.look)),
                   unittest.mock.patch.object(saved.Rest, "check", held("ag-rest", saved.Rest.check)),
                   unittest.mock.patch.object(saved, "REST_CHECK", 0.01),
                   unittest.mock.patch.object(coordination.Coordination, "check",
                                              held("ag-watches", coordination.Coordination.check)),
                   unittest.mock.patch.object(crew_watches, 'WATCH_CHECK', 0.01)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        docs = livedocs.LiveDocs(poll=0.01)
        parts = [docs, saved.Rest(LocalAgentAPI(AgentParts(sessions=started, hub=feed.Hub())), lambda: set()),
                 coordination.Coordination(started, watch=True, records=view_actors.Records())]
        try:
            for name in ("live-docs", "ag-rest", "ag-watches"):
                self.assertTrue(under_way.setdefault(name, threading.Event()).wait(10), name)
        finally:
            closing.set()
            for part in parts:
                part.close()
        self.assertEqual([name for name, t in looking.items() if t.is_alive()], [])


class CommandTest(HomeBase):
    def waits_for_what_it_starts(self):
        """Every process the test starts from here on -- `ag` starts ag's migrations of the home's
        gatherers in the background (galaxia/cli/main.py's `migrations`: `ag home migrate`, writing its log in the home) --
        waited for before the home goes: one still writing there as the home is removed fails its removal (Directory
        not empty)."""
        started = []

        class Recorded(subprocess.Popen):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                started.append(self)
        patch = unittest.mock.patch("subprocess.Popen", Recorded)
        patch.start()

        def ended():
            patch.stop()
            for process in started:
                try:
                    process.wait(timeout=120)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        self.before_home_goes(ended)

    def test_out_writes_the_page_and_a_bad_argument_is_refused(self):
        from application_layer.server.__main__ import main as platform_main
        self.waits_for_what_it_starts()
        out = os.path.join(self.tmp.name, "d.html")
        with unittest.mock.patch.dict(os.environ, {"GALAXIA_HOME": platform_home.GALAXIA}):   # the test's home
            self.assertEqual(platform_main(["--home", platform_home.GALAXIA, "--out", out]), 0)
            with open(out) as fh:
                self.assertIn('"g\\u0000c1"', fh.read())
            with unittest.mock.patch("sys.stderr"), self.assertRaises(SystemExit) as refused:
                platform_main(["--bogus"])
        self.assertEqual(refused.exception.code, 2)

    def test_galaxia_is_the_platform_s_own_command(self):
        """`galaxia`, the console script Galaxia installs, is the platform's command (application_layer/cli: `galaxia
        start` the server's main, `python -m application_layer.server`); `ag`, the other, is ag's (its package, ag/,
        Galaxia's since step 16, until step 21), which starts no platform."""
        import tomllib
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "pyproject.toml"), "rb") as fh:
            scripts = tomllib.load(fh)["project"]["scripts"]
        self.assertEqual(scripts, {"galaxia": "galaxia.cli.platform:main", "ag": "galaxia.cli.main:main"})

    def run_platform(self, *args):
        """application_layer.server's main on this home, its server stopped at once: (its exit code, the URLs it opened).
        Its agents in its own process (--agents in-process): by default it starts the home's agent daemon, which
        outlives it -- still writing in the home as the test removes it ("Directory not empty")."""
        from application_layer.server.__main__ import main as platform_main
        with unittest.mock.patch.dict(os.environ, {"DISPLAY": ":0", "GALAXIA_APPS_INDEX": ""}), \
                unittest.mock.patch("sys.stderr"), \
                unittest.mock.patch.object(server.Server, "serve_forever", side_effect=KeyboardInterrupt), \
                unittest.mock.patch("webbrowser.open", return_value=True) as opened:
            code = platform_main(["--home", platform_home.GALAXIA, "--agents", "in-process", *args])
        return code, [c.args[0] for c in opened.call_args_list]

    def test_open_opens_the_page_once_it_listens_and_only_then(self):
        code, urls = self.run_platform("--port", "0", "--open")
        self.assertEqual(code, 0)
        self.assertRegex(urls[0], r"^http://127\.0\.0\.1:\d+/$")
        self.assertEqual(self.run_platform("--port", "0"), (0, []))

    def test_open_on_a_port_taken_opens_the_platform_there_if_it_is_this_homes(self):
        httpd = server.serve("127.0.0.1", 0, live_updates=False)          # this home's, running already
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.serving(httpd)                               # stopped before the home goes
        port = httpd.server_port
        self.assertEqual(self.run_platform("--port", str(port), "--open"), (0, [f"http://127.0.0.1:{port}/"]))
        import http.server
        other = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)   # not a platform
        threading.Thread(target=other.serve_forever, daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        self.assertEqual(self.run_platform("--port", str(other.server_port), "--open"), (1, []))


if __name__ == "__main__":
    unittest.main()
