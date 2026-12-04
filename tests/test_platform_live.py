"""The agent layer's side of the platform, live: what rings its hub -- the context side's notifications
(feed.ContextFollower), or, without them, a check of the files (feed.Fallback) -- and the home's agents kept between its
reads (home_index.py). (The Python server's streams and their patches went with it, step 15.12a: the platform's are
its own tests' and the conformance suite's.)"""
import os
import sys
import threading
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.knowledge.agents import home as view_home
from galaxia.agents.knowledge.agents import home_index  # noqa: E402
from galaxia.agents.knowledge import feed  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
from galaxia.utils.processes import recorded  # noqa: E402
from channels import ch  # noqa: E402
from scripted import user  # noqa: E402
from test_platform import HomeBase  # noqa: E402
import codex_items  # noqa: E402


class Rung(feed.Hub):
    """The agent layer's hub, each change rung on it kept, (group, channel, what): what goes out to the platform's hub
    (service/handlers/rings.py's RingsHub keeps them so for AgentAPI's `rings`)."""

    def __init__(self):
        super().__init__()
        self.rung: list = []
        self.more = threading.Event()

    def ring(self, group, channel=None, what="", row=None):
        super().ring(group, channel, what, row)
        self.rung.append((group, channel, what))
        self.more.set()

    def take(self) -> list:
        got, self.rung = self.rung, []
        self.more.clear()
        return got


class ContextFeedTest(HomeBase):
    def test_the_context_side_s_changes_reach_the_hub_through_the_context_server(self):
        """The context side's feed (galaxia/agents/context/feed.py): a change told to the home's context service, which
        tells its followers -- the agent service's ContextFollower rings the hub. In place of ag's doorbell (step 21)."""
        import subprocess
        from galaxia.agents.context import feed as context_feed
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = platform_home.context_socket(self.tmp.name)
        platform_home.run(self.tmp.name, make=True)
        proc = subprocess.Popen([sys.executable, "-P", "-m", "galaxia.agents.context.service", "--home", self.tmp.name,
                                 "--socket", path], cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env={**os.environ, "PYTHONPATH": repo})
        self.addCleanup(lambda: (proc.terminate(), proc.wait(10)))
        end = time.time() + 10
        while not os.path.exists(path) and time.time() < end:
            time.sleep(0.05)
        hub = Rung()
        follower = feed.ContextFollower(hub)
        self.addCleanup(follower.close)
        end = time.time() + 10
        while not hub.more.is_set() and time.time() < end:     # (the follower connects on its own thread)
            context_feed.changed("g", "read", {"channel": "c1"}, 7, home=self.tmp.name)
            hub.more.wait(0.2)
        self.assertIn(("g", "c1", "read"), hub.take())
        self.assertFalse(context_feed.changed("g", "read", home=os.path.join(self.tmp.name, "none")))   # no server: told none


class FallbackTest(HomeBase):
    def test_a_write_with_no_notification_is_found_by_the_files(self):
        """A write no feed told of (no context server running: a test's home, one restarting) is found by the home's
        databases' times and sizes: every group rung."""
        hub = Rung()
        fallback = feed.Fallback(hub, seconds=3600)            # checked by hand
        self.addCleanup(fallback.close)
        fallback.check()
        self.assertEqual(hub.take(), [])                       # nothing changed
        self.m._conn("g").execute("UPDATE events SET tokens = tokens + 1 WHERE row_id = 1")
        self.m._conn("g").commit()
        fallback.check()
        self.assertIn((None, None, "file"), hub.take())        # every group: which, a database does not say

    def test_a_call_logged_with_no_notification_is_found_by_its_folder(self):
        hub, reset = Rung(), []
        hub.on_llm = lambda: reset.append(1)                   # the call log's cache
        fallback = feed.Fallback(hub, seconds=3600)            # checked by hand
        self.addCleanup(fallback.close)
        fallback.check()
        self.assertEqual(hub.take(), [])                       # nothing changed
        os.makedirs(platform_home.llm_log_dir(), exist_ok=True)   # the call log
        fallback.check()
        self.assertEqual((hub.take(), reset, hub.version), ([(None, None, "llm")], [1], 0))   # not the home's: not counted


class KeptTest(HomeBase):
    """The home's agents kept between its reads (home.py's `Kept`: home_index.py): what was written since read at each
    read, by row id -- never the home whole again -- and what changes in place learnt as it does."""

    def setUp(self):
        super().setUp()
        self.kept = view_home.Kept()
        self.folded = unittest.mock.patch.object(home_index.Index, "_event", autospec=True,
                                                 side_effect=home_index.Index._event)
        self.events = self.folded.start()
        self.addCleanup(self.folded.stop)

    def home(self):
        """The home, kept between reads -- the same as `_agents` reads every agent whole."""
        got = view_home.home([], self.kept)
        whole = view_home.home([])
        self.assertEqual([g["agents"] for g in got["gatherers"]], [g["agents"] for g in whole["gatherers"]])
        return got

    def read(self):
        """How many events the reads since folded in."""
        n, _ = self.events.call_count, self.events.reset_mock()
        return n

    def c(self, got, channel):
        return next(a for a in got["gatherers"][0]["agents"] if a["channel"] == channel)

    def test_read_whole_once_then_only_what_was_written_since(self):
        self.home()
        whole = self.read()
        self.assertGreater(whole, 20)
        self.home()
        self.assertEqual(self.read(), 0)                       # nothing changed: nothing read
        codex_items.CodexItems(self.m).insert("g", user("one more", 94), channel_id="c2")
        got = self.home()                                      # told of nothing: a notification lost
        self.assertEqual(self.c(got, "c2")["last_user_message"], "one more")
        self.assertLess(self.read(), 5)
        self.kept.changed("g", None)                           # a write naming no channel, or no gatherer: the same
        self.kept.changed(None, None)
        self.home()
        self.assertEqual(self.read(), 0)

    def test_a_read_s_sizes_counted_after_its_call_are_read_again_when_told(self):
        self.home()
        self.m.record_real_tokens("g", self.reads[-1], 12345)  # ag's "counts": in place, the read named
        self.kept.changed("g", None, "counts", self.reads[-1])
        self.assertEqual(self.c(self.home(), "c1")["real_tokens"], 12345)
        self.m.record_real_tokens("g", self.reads[-1], 777)    # naming its channel, or nothing: the newest reads'
        self.kept.changed("g", "c1", "counts")
        self.assertEqual(self.c(self.home(), "c1")["real_tokens"], 777)
        self.m.record_real_tokens("g", self.reads[-1], 778)
        self.kept.changed("g", None, "counts")
        self.assertEqual(self.c(self.home(), "c1")["real_tokens"], 778)

    def test_a_message_withdrawn_and_sent_again(self):
        self.home()
        conn = self.m._conn("g")
        row = conn.execute("SELECT max(e.row_id) FROM events e JOIN event_types t USING (event_type_id) "
                           "WHERE t.name = 'user_message' AND e.p_channel = 'c1'").fetchone()[0]
        self.m.withdraw("g", ch("c1"), [row])                  # taken back: the one before it is the newest
        withdrawn = self.c(self.home(), "c1")["last_user_message"]
        self.assertNotEqual(withdrawn, "the next request")
        conn.execute("DELETE FROM _withdrawn WHERE row_id = ?", (row,))   # sent again as it was
        conn.commit()
        self.assertEqual(self.c(self.home(), "c1")["last_user_message"], "the next request")

    def test_tasks_saved_in_place(self):
        self.home()
        conn = self.m._conn("g")
        conn.execute("INSERT INTO tasks (channel_key, task_index, name, first_row, last_row) VALUES ('c2', 0, 't', 1, 2)")
        conn.commit()
        self.assertEqual(self.c(self.home(), "c2")["tasks"], 1)

    def test_a_process_that_ends_with_no_word_is_rung_and_read_again(self):
        from galaxia.agents import db
        from galaxia.agents.execution.runtime import claims       # (execution's, in agents.db: step 22.5b)
        with db.transaction(claims.TABLE) as held:
            held.execute("INSERT INTO claims (session, pid, pid_started, opened_at, opened_by, yields) "
                         "VALUES ('c2', 4242, 'boot:1', '2026-10-29T00:00:00+00:00', 'call', 0)")   # holding c2 open
        conn = self.m._conn("g")
        conn.execute("UPDATE _reads SET pid = 4343, pid_started = 'boot:2' WHERE read_id = ?", (self.reads[-1],))
        conn.commit()                                          # and the process of c1's newest call
        running = {(4242, "boot:1"): True, (4343, "boot:2"): True}
        alive = lambda pid, started, start_unreadable=None: running.get((pid, started))   # noqa: E731 - as /proc says
        with unittest.mock.patch.object(recorded, "alive", alive):
            self.addCleanup(feed.watch_processes, {})
            got = self.home()
            self.assertEqual((self.c(got, "c2")["holder"], self.c(got, "c2")["alive"]), ({"pid": 4242, "by": "call"}, True))
            hub = Rung()
            fallback = feed.Fallback(hub, seconds=3600)        # checked by hand
            self.addCleanup(fallback.close)
            self.assertEqual(self.c(got, "c1")["alive"], True)
            fallback.check_processes()
            self.assertEqual(hub.take(), [])                   # still running: nothing rung
            running[(4242, "boot:1")] = running[(4343, "boot:2")] = False   # they end; nothing writes of it
            fallback.check_processes()
            self.assertEqual(sorted(hub.take()), [("g", "c1", ""), ("g", "c2", "")])   # rung: the home read again
            got = self.home()
            self.assertNotIn("holder", self.c(got, "c2"))
            self.assertEqual(self.c(got, "c1")["alive"], False)

    def test_a_database_made_again_is_read_from_its_start(self):
        self.home()
        conn = self.m._conn("g")
        from galaxia.agents import db as agent_store
        reader = agent_store.group_db("g")                     # the log, as the home reads it: its index's
        self.addCleanup(reader.close)
        index = home_index.of(reader)
        conn.execute("UPDATE events SET event_id = 'another' WHERE row_id = ?", (index.mark[0],))
        conn.commit()
        self.read()
        self.home()
        self.assertGreater(self.read(), 20)                    # not the file it read: every row again

    def test_kept_in_agent_db_and_read_on_from_there_after_a_restart(self):
        with unittest.mock.patch.object(home_index, "KEEP", True):
            self.home()
            home_index.save_all()
            codex_items.CodexItems(self.m).insert("g", user("after the snapshot", 95), channel_id="c2")
            self.read()
            with unittest.mock.patch.dict(home_index._indexes, clear=True):   # another process: none indexed yet
                got = self.home()
                self.assertEqual(self.c(got, "c2")["last_user_message"], "after the snapshot")
                self.assertLess(self.read(), 5)                # what came after the snapshot, alone

    def test_the_copies_are_the_caller_s(self):
        got = view_home.home([], self.kept)
        got["gatherers"][0]["agents"][0]["status"] = "changed"
        self.assertNotEqual(view_home.home([], self.kept)["gatherers"][0]["agents"][0]["status"], "changed")


if __name__ == "__main__":
    unittest.main()
