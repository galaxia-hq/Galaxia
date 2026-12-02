"""The platform, live: a stream (`/api/stream`) sends the home and the selected agent at once, then again each time
they change -- woken by the platform's hub (hub.py), which the agent layer's changes ring: ag's notifications
(feed.LogFollower, feed.ContextFollower), or, without them, a check of the files (feed.Fallback). The home is sent whole
once, then as the changes to it (application_layer/server/sync)."""
import json
import os
import socket
import sqlite3
import sys
import threading
import time
import unittest
import unittest.mock
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.context.store import operations as store  # noqa: E402
from application_layer.server import hub as application_hub, models, server, sync  # noqa: E402
from galaxia.agents.service.handlers.testing import parts as agent_parts  # noqa: E402
from galaxia.agents.knowledge.agents import home as view_home
from galaxia.agents.knowledge.agents import home_index  # noqa: E402
from galaxia.agents.knowledge import feed  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
from galaxia.utils.processes import recorded  # noqa: E402
from channels import ch  # noqa: E402
from scripted import user  # noqa: E402
from test_platform import HomeBase  # noqa: E402
import codex_items  # noqa: E402
from replies import answered  # noqa: E402
import socket_mode  # noqa: E402


class Events:
    """A stream's server-sent events, read as they come."""

    def __init__(self, port, query):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.sock.sendall(f"GET /api/stream{query} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
        self.fp = self.sock.makefile("rb")
        head = []
        while (line := self.fp.readline().decode().rstrip("\r\n")):
            head.append(line)
        assert " 200 " in head[0] and "content-type: text/event-stream" in [h.lower() for h in head], head

    def next(self, timeout=5.0):
        """(name, value) of the next event, skipping comments; None if none comes in `timeout`. (Sent in chunks: each
        chunk's size, and the line ending it, is no line of an event.)"""
        self.sock.settimeout(timeout)
        name, payload = None, []
        try:
            while True:
                line = self.fp.readline().decode()
                if not line:
                    return None
                line = line.rstrip("\n")
                if line.startswith("event: "):
                    name = line[7:]
                elif line.startswith("data: "):
                    payload.append(line[6:])
                elif line == "" and name:
                    return name, json.loads("\n".join(payload))
        except (socket.timeout, OSError):
            return None

    def until(self, test, timeout=5.0):
        """The first event `test` accepts, within `timeout`; None if none."""
        end = time.time() + timeout
        while time.time() < end:
            got = self.next(max(0.1, end - time.time()))
            if got and test(*got):
                return got
        return None

    def close(self):
        self.fp.close()
        self.sock.close()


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


class HubTest(unittest.TestCase):
    """The page's streams' hub, the platform's (application_layer/server/hub.py; the agent layer's knowledge/feed.py Hub,
    a change feed of its own with no stream since step 22.4c, rings it through AgentAPI's `rings`)."""

    def test_a_change_wakes_the_streams_it_concerns(self):
        hub = application_hub.Hub()
        c1, c2, other, none = hub.watch("g", "c1"), hub.watch("g", "c2"), hub.watch("h", "c1"), hub.watch(None, None)
        for w in (c1, c2, other, none):
            self.assertEqual(w.take(), (True, True, set()))    # a new stream: both at once
        hub.ring("g", "c1", "events")
        self.assertEqual([w.take()[:2] for w in (c1, c2, other, none)],
                         [(True, True), (True, False), (True, False), (True, False)])
        hub.ring("g", None, "events")                          # no channel: every channel of g
        self.assertEqual([w.take()[1] for w in (c1, c2, other)], [True, True, False])
        hub.ring(None)                                         # no gatherer: every one
        self.assertEqual([w.take()[1] for w in (c1, c2, other)], [True, True, True])
        hub.drop(c1)
        hub.ring("g", "c1")
        self.assertFalse(c1.wake.is_set())

    def test_a_stream_s_other_actors_are_woken_by_their_own_changes(self):
        hub = application_hub.Hub()
        w = hub.watch("g", "c1", [("g", "c2"), ("my gatherer", "c1")])
        self.assertEqual(w.take(), (True, True, {0, 1}))       # a new stream: all at once
        hub.ring("g", "c2", "events")
        self.assertEqual(w.take(), (True, False, {0}))
        hub.ring("my_gatherer", "c1")                          # its directory: my_gatherer
        self.assertEqual(w.take(), (True, False, {1}))
        hub.ring("g", None)                                    # no channel: every channel of g
        self.assertEqual(w.take(), (True, True, {0}))

    def test_a_gatherer_named_as_ag_was_given_it(self):
        hub = application_hub.Hub()
        w = hub.watch("my_gatherer", "c1")
        w.take()
        hub.ring("my gatherer", "c1")                          # its directory: my_gatherer
        self.assertTrue(w.take()[1])

    def test_the_agent_layer_s_feed_has_no_stream(self):
        self.assertFalse(hasattr(feed, "Watch") or hasattr(feed.Hub(), "watch"))   # the platform's alone

    def test_a_logged_call_resets_the_call_log_cache(self):
        hub, told = feed.Hub(), []
        hub.on_llm = lambda: told.append(1)
        hub.ring("g", "c1", "llm")
        hub.ring("g", "c1", "events")
        self.assertEqual(told, [1])


    def test_a_change_is_counted_and_told_of_its_actor(self):
        hub, told = feed.Hub(), []
        hub.on_change = lambda g, c, what, row: told.append((g, c))
        hub.ring("my gatherer", "c1", "events")
        self.assertEqual((hub.version, told), (1, [("my_gatherer", "c1")]))
        hub.ring(None, what="list")                            # the list's own: no actor to read again
        hub.ring(None, None, "llm")                            # the call log: not the home's, not counted
        self.assertEqual((hub.version, told), (2, [("my_gatherer", "c1")]))
        hub.ring("my_gatherer", what="file")                   # its files: what ag told of just now
        self.assertEqual((hub.version, told), (3, [("my_gatherer", "c1")]))
        hub.heard["my_gatherer"] -= feed.HEARD_SECONDS         # ag told of nothing lately: a change it did not tell of
        hub.ring("my_gatherer", what="file")
        hub.ring("h", what="file")
        self.assertEqual(told[1:], [("my_gatherer", None), ("h", None)])


def context_server(test: unittest.TestCase, home: str) -> None:
    """The home's context service, one process of it on the home's socket, run for `test` (stopped after it): the context
    side's feed reaches the platform through it (galaxia/agents/context/feed.py) -- a test's writes through the context
    side's store are told so, as ag's doorbell told of them before step 21."""
    import subprocess
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = platform_home.context_socket(home)
    platform_home.run(home, make=True)                        # (its socket's folder: the supervisor's to make, else ours)
    proc = subprocess.Popen([sys.executable, "-P", "-m", "galaxia.agents.context.service", "--home", home, "--socket", path],
                            cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env={**os.environ, "PYTHONPATH": repo})
    test.addCleanup(lambda: (proc.terminate(), proc.wait(10)))
    end = time.time() + 10
    while not os.path.exists(path) and time.time() < end:
        time.sleep(0.05)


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


class StreamTest(HomeBase):
    def start(self, live_updates=True):
        context_server(self, self.tmp.name)                    # what tells the platform of the context side's writes
        httpd = server.serve("127.0.0.1", 0, live_updates)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.serving(httpd)                               # stopped before the home goes
        return httpd

    def open(self, httpd, query):
        events = Events(httpd.server_port, query)
        self.addCleanup(events.close)
        return events

    def test_the_agent_and_home_at_once_then_each_change_as_it_is_stored(self):
        httpd = self.start()
        s = self.open(httpd, "?gatherer=g&channel=c1")
        first = [s.next()[0], s.next()[0]]
        self.assertEqual(first, ["agent", "home"])             # the agent first: one just picked waits for no other read
        top = store.high_water(self.m._conn("g"))
        self.m._context("g", top, ch("c1"))                    # a read: a new call on the chart
        got = s.until(lambda name, a: name == "agent" and len(a["reads"]) == 4, 2)
        self.assertIsNotNone(got)
        answered(self.m, "g", ch("c1"), [{"type": "agent_message", "payload": {"x": 1}, "text": "Done."}], "a1")
        got = s.until(lambda name, a: name == "agent" and a["pending"], 2)
        self.assertEqual(got[1]["pending"][-1]["text"], "Done.")

    def test_the_agent_comes_while_the_home_is_still_being_read(self):
        httpd = self.start()
        go, real = threading.Event(), httpd.home_view
        httpd.home_view = lambda *a, **k: go.wait(5) and real(*a, **k)  # a slow read of the home
        self.addCleanup(go.set)
        s = self.open(httpd, "?gatherer=g&channel=c1")
        self.assertEqual(s.next(2)[0], "agent")                         # while the home is still being read
        self.assertFalse(go.is_set())
        go.set()
        self.assertEqual(s.next(2)[0], "home")

    def test_a_pane_s_actor_comes_while_the_home_is_still_being_read(self):
        """A pane opened beside the actor shown (a task's other actors): its agent waits for no read of the whole home."""
        httpd = self.start()
        go, real = threading.Event(), httpd.home_view
        httpd.home_view = lambda *a, **k: go.wait(5) and real(*a, **k)  # a slow read of the home
        self.addCleanup(go.set)
        also = urllib.parse.quote(json.dumps([["g", "c2"]]))
        s = self.open(httpd, f"?gatherer=g&channel=c1&also={also}")
        self.assertEqual([s.next(2)[0] for _ in range(2)], ["agent", "actor"])   # while the home is still read
        self.assertFalse(go.is_set())
        go.set()
        self.assertEqual(s.next(2)[0], "home")

    def test_chat_s_view_of_an_actor_with_no_gatherer_yet_is_its_sends(self):
        import chat_backend                                      # (Chat's backend's view)
        self.assertEqual(chat_backend.of("none-yet", "c9")["current"]["state"], "idle")
        sent = {"sent": [{"cid": "p1", "text": "hello", "at": 100.0}, {"cid": "p2", "text": "and", "at": 101.0}]}
        got = chat_backend.of("none-yet", "c9", sent, now=103.0)
        self.assertEqual((got["turns"], got["current"]["state"], got["opening"]["cid"], got["opening"]["unseen"]),
                         ([], "opening", "p1", False))
        self.assertEqual([(w["cid"], w["how"]) for w in got["waiting"]], [("p2", "chat")])
        self.assertTrue(chat_backend.of("none-yet", "c9", sent, now=200.0)["opening"]["unseen"])

    def test_another_channel_s_change_sends_its_agent_nothing(self):
        httpd = self.start()
        s = self.open(httpd, "?gatherer=g&channel=c1")
        s.next(), s.next()                                       # home, agent
        codex_items.CodexItems(self.m).insert("g", user("for c2", 92), channel_id="c2")
        got = s.until(lambda name, v: True, 1)
        self.assertIn(got and got[0], ("home-patch", None))     # the home may change; c1 does not
        self.assertIsNone(s.until(lambda name, v: name == "agent", 0.5))

    def test_one_stream_for_a_page_s_panes_sends_each_actor_tagged(self):
        httpd = self.start()
        also = urllib.parse.quote(json.dumps([["g", "c2"], ["g", "nope"], "not a pair", ["", "c1"]]))
        s = self.open(httpd, f"?gatherer=g&channel=c1&also={also}")
        got = [s.next() for _ in range(4)]                     # home, the actor picked, and each other, at once
        self.assertEqual(sorted(n for n, _ in got), ["actor", "actor", "agent", "home"])
        actors = {v["channel"]: v for n, v in got if n == "actor"}
        self.assertEqual(set(actors), {"c2", "nope"})          # what is not a [gatherer, channel] is left out
        self.assertEqual(actors["c2"]["gatherer"], "g")
        self.assertIn("reads", actors["c2"]["agent"])
        codex_items.CodexItems(self.m).insert("g", user("for c2", 93), channel_id="c2")
        self.m._context("g", store.high_water(self.m._conn("g")), ch("c2"))   # a read: a new call on c2's chart
        got = s.until(lambda name, v: name in ("actor", "agent"), 3)
        self.assertEqual((got[0], got[1]["channel"]), ("actor", "c2"))   # c2's change: c2's, not c1's
        self.assertEqual(len(got[1]["agent"]["reads"]), 1)
        self.assertIsNone(s.until(lambda name, v: name == "agent", 0.5))

    def test_the_page_s_own_stream_leaves_chat_to_chat(self):
        # no `chat` (Chat's backend makes its view), and each other actor's agent
        httpd = self.start()
        also = urllib.parse.quote(json.dumps([["g", "c2"]]))
        s = self.open(httpd, f"?gatherer=g&channel=c1&also={also}")
        got = [s.next() for _ in range(3)]
        self.assertEqual(sorted(n for n, _ in got), ["actor", "agent", "home"])
        actor = next(v for n, v in got if n == "actor")
        self.assertEqual(sorted(actor), ["agent", "channel", "gatherer"])
        codex_items.CodexItems(self.m).insert("g", user("for c1", 94), channel_id="c1")
        self.assertIsNotNone(s.until(lambda name, v: name == "agent", 3))
        self.assertIsNone(s.until(lambda name, v: name == "chat", 0.5))
        # and agent=0 too (Details follows each agent itself): the home alone, no actor's event
        s = self.open(httpd, f"?gatherer=g&channel=c1&also={also}&agent=0")
        self.assertEqual(s.next()[0], "home")
        codex_items.CodexItems(self.m).insert("g", user("for c2", 95), channel_id="c2")
        self.assertIsNone(s.until(lambda name, v: name in ("chat", "agent", "actor"), 1.5))

    @socket_mode.in_process("the agent layer's hub, rung by hand")
    def test_one_read_of_the_home_for_every_stream_a_change_wakes(self):
        httpd = self.start()
        streams = [self.open(httpd, "") for _ in range(3)]
        for s in streams:
            self.assertEqual(s.next()[0], "home")
        with unittest.mock.patch.object(view_home, 'home', wraps=view_home.home) as home:
            self.m._conn("g").execute("UPDATE events SET inserted_at = '2030-01-01T00:00:00+00:00' "   # nothing told of it:
                                      "WHERE row_id = (SELECT max(row_id) FROM events)")
            self.m._conn("g").commit()
            agent_parts(httpd.agent_api).hub.ring("g", None, "events")                # rung by hand
            for s in streams:
                self.assertIsNotNone(s.until(lambda name, v: name == "home-patch", 3))
            self.assertEqual(home.call_count, 1)

    def test_the_home_whole_then_the_changes_to_it(self):
        """A page gets the home whole, with its version, then each change as the records that changed since the one
        before -- which make the new home from the one it has -- each patch's base the version sent before it."""
        httpd = self.start()
        s = self.open(httpd, "")
        name, first = s.next()
        self.assertEqual(name, "home")
        v = first.pop("v")
        codex_items.CodexItems(self.m).insert("g", user("one more", 93), channel_id="c1")
        name, patch = s.until(lambda name, value: name == "home-patch", 3)
        models.Stream.model_validate({"home-patch": patch})
        self.assertEqual(patch["base"], v)
        self.assertGreater(patch["v"], v)
        self.assertNotIn("put", json.dumps([c for c in patch["changes"] if c["kind"] != "agent"]))
        got = sync.apply(first, patch["changes"])
        events = {a["channel"]: a["events"] for a in got["gatherers"][0]["agents"]}
        self.assertEqual(events["c1"], 1 + {a["channel"]: a["events"] for a in first["gatherers"][0]["agents"]}["c1"])
        codex_items.CodexItems(self.m).insert("g", user("and one for c2", 94), channel_id="c2")
        name, then = s.until(lambda name, value: name == "home-patch", 3)
        self.assertEqual(then["base"], patch["v"])
        got = sync.apply(got, then["changes"])
        now = json.loads(json.dumps(httpd.home_view()))
        self.assertEqual({**got, "now": 0}, {**now, "now": 0})               # the home as the server has it now

    def test_a_page_that_can_t_apply_a_patch_gets_the_home_whole_again(self):
        """A page whose home is not a patch's base -- it missed one, or took a home of its own since -- opens its
        stream again: the new one sends the home whole, at its version now, the home the patch would have made."""
        httpd = self.start()
        s = self.open(httpd, "")
        _, first = s.next()
        codex_items.CodexItems(self.m).insert("g", user("one more", 93), channel_id="c1")
        _, patch = s.until(lambda name, value: name == "home-patch", 3)
        s.close()
        name, whole = self.open(httpd, "").next()
        self.assertEqual((name, whole.pop("v")), ("home", patch["v"]))
        made = sync.apply({k: v for k, v in first.items() if k != "v"}, patch["changes"])
        self.assertEqual({**whole, "now": 0}, {**made, "now": 0})

    @socket_mode.in_process("the agent layer's hub, rung by hand")
    def test_the_changes_are_made_once_for_every_stream_at_their_base(self):
        httpd = self.start()
        streams = [self.open(httpd, "") for _ in range(3)]
        bases = {s.next()[1]["v"] for s in streams}
        with unittest.mock.patch.object(sync.versions, "diff", wraps=sync.patch.diff) as made:
            self.m._conn("g").execute("UPDATE events SET inserted_at = '2030-01-01T00:00:00+00:00' "   # nothing told
                                      "WHERE row_id = (SELECT max(row_id) FROM events)")
            self.m._conn("g").commit()
            agent_parts(httpd.agent_api).hub.ring("g", None, "events")                # rung by hand
            patches = [s.until(lambda name, v: name == "home-patch", 3)[1] for s in streams]
        self.assertEqual(made.call_count, len(bases))                          # one read, one diff from each base
        self.assertEqual(len({json.dumps(p) for p in patches}), len(bases))

    def test_a_home_changed_by_time_alone_sends_nothing(self):
        httpd = self.start()
        s = self.open(httpd, "")
        self.assertEqual(s.next()[0], "home")
        with unittest.mock.patch.object(server, "SHARED_SECONDS", 0):
            httpd.hub.ring(None, what="list")                  # read again: nothing changed but when it was read
            self.assertIsNone(s.until(lambda name, v: name.startswith("home"), 1))

    def test_a_page_s_home_from_what_is_kept(self):
        httpd = self.start()
        get = lambda: json.loads(urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}/api/home").read())   # noqa: E731
        self.assertEqual(get()["gatherers"][0]["name"], "g")
        with unittest.mock.patch.object(home_index.Index, "_event", autospec=True) as read:
            got = get()
        self.assertEqual(read.call_count, 0)                   # nothing read again: nothing changed
        self.assertEqual({a["channel"] for a in got["gatherers"][0]["agents"]}, {"c1", "c2"})

    @socket_mode.in_process('data.home, counted')
    def test_a_page_opened_later_reads_the_home_again(self):
        httpd = self.start()
        self.assertEqual(self.open(httpd, "").next()[0], "home")
        with unittest.mock.patch.object(server, "SHARED_SECONDS", 0.2), \
                unittest.mock.patch.object(view_home, 'home', wraps=view_home.home) as home:
            time.sleep(0.3)                                    # nothing rung since: too old all the same
            self.assertEqual(self.open(httpd, "").next()[0], "home")
            self.assertEqual(home.call_count, 1)

    def test_a_stream_with_no_agent_sends_the_home(self):
        httpd = self.start()
        s = self.open(httpd, "")
        name, home = s.next()
        self.assertEqual((name, home["gatherers"][0]["name"]), ("home", "g"))

    @socket_mode.in_process("the agent layer's hub, rung by hand")
    def test_a_home_not_read_for_a_locked_database_leaves_the_stream_up(self):
        httpd = self.start()
        s = self.open(httpd, "")
        self.assertEqual(s.next()[0], "home")
        real, calls = type(httpd).read_home, []

        def first_locked(srv):
            calls.append(1)
            if len(calls) == 1:
                raise sqlite3.OperationalError("database is locked")
            return real(srv)
        with unittest.mock.patch.object(type(httpd), "read_home", first_locked), \
                unittest.mock.patch.object(server, "SHARED_SECONDS", 0):
            agent_parts(httpd.agent_api).hub.ring("g", None, "events")
            end = time.time() + 3
            while not calls and time.time() < end:          # read, and not read for the lock
                time.sleep(0.05)
            self.m._conn("g").execute("UPDATE events SET inserted_at = '2030-01-01T00:00:00+00:00' "   # a change since
                                      "WHERE row_id = (SELECT max(row_id) FROM events)")
            self.m._conn("g").commit()
            agent_parts(httpd.agent_api).hub.ring("g", None, "events")
            name, home = s.next(3)                          # the stream still up: the next event is the home read again
        self.assertEqual((name, len(calls)), ("home-patch", 2))

    def test_a_closed_page_s_stream_is_let_go(self):
        httpd = self.start()
        s = self.open(httpd, "?gatherer=g&channel=c1")
        s.next(), s.next()
        self.assertEqual(len(httpd.hub.watches), 1)
        s.close()
        end = time.time() + 5
        while httpd.hub.watches and time.time() < end:          # found at its next write
            httpd.hub.ring("g", "c1")
            time.sleep(0.1)
        self.assertEqual(len(httpd.hub.watches), 0)


if __name__ == "__main__":
    unittest.main()
