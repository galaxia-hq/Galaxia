"""A long session's Chat view, read again: what is kept of its earlier turns (files.py's `_Carry`), of the reducer's memory
(chat_view.py's `replayed`) and of its newest facts (data.py's `_newest`) makes what a read from the start makes -- as
the session grows, as an event of an earlier turn changes it (a late result, a withdrawal), and in the recorded runs
replayed with a source late -- and the view and the files give the latest turns alone, the earlier by their numbers."""
import contextlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe"))
import chat_replay  # noqa: E402

from agent_layer.log import chat_view, data, files  # noqa: E402


def setUpModule():
    unittest.enterModuleContext(chat_replay.own_home())


def same(a, b) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


@contextlib.contextmanager
def steps(tail: int = 1, step: int = 1):
    """What is kept moved on every turn but the latest `tail`: the carry made and used in short runs too."""
    was = files.TAIL_TURNS, files.STEP_TURNS
    files.TAIL_TURNS, files.STEP_TURNS = tail, step
    try:
        yield
    finally:
        files.TAIL_TURNS, files.STEP_TURNS = was


def fresh_copy(conn: sqlite3.Connection, folder: str) -> sqlite3.Connection:
    """The database of `conn` copied to a file of its own: nothing the agent layer kept is of it."""
    fd, path = tempfile.mkstemp(suffix=".db", dir=folder)
    os.close(fd)
    os.remove(path)
    conn.execute("VACUUM INTO ?", (path,))
    got = sqlite3.connect(path)
    got.row_factory = sqlite3.Row
    return got


class LongSession(unittest.TestCase):
    """A made-up session of ~150 turns (tests/probe/long_session.py), stored a part at a time."""

    @classmethod
    def setUpClass(cls):
        import long_session
        from ag.ag_harness import home as ag_home
        from ag.ag_harness.store import paths
        from agent_layer.api import where
        cls.tmp = tempfile.mkdtemp(prefix="chat-long-")
        home = os.path.join(cls.tmp, "made")
        was = paths.AG_HOME, paths.TRACE_DIR, where.home()
        try:                                               # (made by ag's code, pointed at it while it is made)
            cls.made = long_session.build(home, events=9000, per_turn=60, seed=3, say=lambda *_: None)
        finally:
            paths.AG_HOME, paths.TRACE_DIR = was[:2]
            ag_home._HOMES.clear()
            where.point_at(was[2])
        cls.whole = sqlite3.connect(os.path.join(home, "ag", "context.db"))      # ag's, in the Galaxia home
        cls.top = cls.whole.execute("SELECT max(row_id) FROM events").fetchone()[0]

    @classmethod
    def tearDownClass(cls):
        cls.whole.close()
        shutil.rmtree(cls.tmp, True)

    def setUp(self):
        self.path = os.path.join(self.tmp, f"{self.id().split('.')[-1]}.db")
        self.whole.execute("VACUUM INTO ?", (self.path,))
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("CREATE TEMP TABLE later AS SELECT * FROM events WHERE row_id > ?", (self.top // 3,))
        self.conn.execute("DELETE FROM events WHERE row_id > ?", (self.top // 3,))
        self.conn.commit()
        self.channel, self.cwd = self.made["channel"], self.made["cwd"]
        self.key = (next(r[2] for r in self.conn.execute("PRAGMA database_list") if r[1] == "main"), self.channel,
                    self.cwd)                          # (what is kept is by the database's file as SQLite names it)

    def tearDown(self):
        self.conn.close()
        files.forget()
        files.disk_forget()
        chat_view.forget()
        data.forget_newest()

    def grow(self, to: int) -> None:
        """The session's rows up to row `to` stored, in order, as ag stores them."""
        self.conn.execute("INSERT INTO events SELECT * FROM later WHERE row_id <= ? AND row_id > "
                          "(SELECT max(row_id) FROM events) ORDER BY row_id", (to,))
        self.conn.commit()

    def check(self, turn=None):
        kept = files.files_of(self.conn, self.channel, turn, self.cwd)
        whole = files.files_of(self.conn, self.channel, turn, self.cwd, keep=False)
        self.assertTrue(same(kept, whole), f"turn {turn}: {len(kept['turns'])} turns kept, {len(whole['turns'])} read")
        return kept

    def test_kept_reads_make_what_a_read_from_the_start_makes_as_it_grows(self):
        for k in range(1, 11):
            self.grow(self.top // 3 + k * (self.top - self.top // 3) // 10)
            got = self.check()
            self.check(len(got["turns"]) - 2)                  # one of the latest, read again
        key = self.key
        carry = files._KEPT[key]
        self.assertGreater(len(carry.heads), 100)              # the earlier turns kept
        self.assertLess(len(got["turns"]) - len(carry.heads), files.TAIL_TURNS + files.STEP_TURNS + 1)
        self.check(3)                                          # an earlier turn: read from the start, the same
        self.assertIs(files._KEPT[key], carry)                 # and what is kept left as it was

    def test_a_kept_read_reads_only_what_came_after(self):
        self.check()
        self.grow(self.top)
        self.check()
        carry = files._KEPT[self.key]
        events = []
        real = files._events

        def counted(*a, **k):
            for e in real(*a, **k):
                events.append(e)
                yield e
        files._events = counted
        try:
            files.files_of(self.conn, self.channel, None, self.cwd)
        finally:
            files._events = real
        mine = self.conn.execute("SELECT count(*) FROM events WHERE p_channel = ?", (self.channel,)).fetchone()[0]
        self.assertTrue(events and all(e[0] is None or e[0] >= carry.row for e in events))
        self.assertLess(len(events), mine / 5)

    def test_a_late_result_of_an_earlier_call_is_read_from_the_start(self):
        self.grow(self.top)
        got = self.check()
        carry = files._KEPT[self.key]
        call = next(iter(carry.ids))
        out = self.conn.execute("SELECT * FROM events WHERE p_call_id = ? AND p_kind = 'tool_result'", (call,)).fetchone()
        cols = [c for c in out.keys() if c != "row_id"]
        payload = json.loads(out["payload_json"])
        payload["content"][0]["content"] = "a late output"
        self.conn.execute(f"INSERT INTO events ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                          [json.dumps(payload) if c == "payload_json" else out["event_id"] + ":late" if c == "event_id"
                           else out[c] for c in cols])
        self.conn.commit()
        self.check()
        self.assertIsNot(files._KEPT[self.key], carry)   # made again
        self.assertEqual(len(got["turns"]), len(self.check()["turns"]))

    def test_an_earlier_event_withdrawn_is_read_from_the_start(self):
        self.grow(self.top)
        self.check()
        carry = files._KEPT[self.key]
        # a reminder (an agent's own message is shown though withdrawn: AGENTS_OWN)
        row = self.conn.execute("SELECT row_id FROM events WHERE p_channel = ? AND p_kind = 'environment' AND row_id < ? "
                                "ORDER BY row_id DESC LIMIT 1", (self.channel, carry.row)).fetchone()[0]
        self.conn.execute("INSERT INTO _withdrawn (row_id, read_id, withdrawn_at) VALUES (?, NULL, ?)",
                          (row, "2026-10-01T17:00:00+00:00"))
        self.conn.commit()
        self.check()
        self.assertNotEqual(files._KEPT[self.key].left_out, carry.left_out)

    @staticmethod
    def restart():
        """The agent layer started again: nothing it kept in memory, what it kept on disk there."""
        files._KEPT.clear()
        files._GIT.clear()
        chat_view._REPLAYS.clear()
        chat_view._SAVED.clear()
        chat_view._FAILED.clear()
        data.forget_newest()

    def read_rows(self, fn):
        """What `fn` returns, and the rows of the events it read."""
        rows, real = [], files._events

        def counted(*a, **k):
            for e in real(*a, **k):
                rows.append(e[0])
                yield e
        files._events = counted
        try:
            return fn(), [r for r in rows if r is not None]
        finally:
            files._events = real

    def test_what_is_kept_holds_across_a_restart_with_the_session_grown_meanwhile(self):
        self.grow(self.top // 3 + (self.top - self.top // 3) // 2)
        self.check()
        chat_view.view(self.conn, self.channel)
        carry = files._KEPT[self.key]
        self.restart()
        self.grow(self.top)                                    # the session went on while the agent layer was down
        kept, rows = self.read_rows(lambda: files.files_of(self.conn, self.channel, None, self.cwd))
        self.assertGreaterEqual(min(rows), carry.row)          # read on from what was kept
        self.assertTrue(same(kept, files.files_of(self.conn, self.channel, None, self.cwd, keep=False)))
        self.assertGreaterEqual(files._KEPT[self.key].ids, carry.ids)
        self.restart()
        view = chat_view.view(self.conn, self.channel)
        conn = fresh_copy(self.conn, self.tmp)                 # the view made from the start: the same
        try:
            self.assertTrue(same(chat_view.view(conn, self.channel), view))
        finally:
            chat_replay.forget(conn)
            conn.close()
        self.restart()
        was = list(files._FORMAT)
        files._FORMAT[:] = ["other code"]                      # kept by other code: read from the start
        try:
            _, rows = self.read_rows(lambda: files.files_of(self.conn, self.channel, None, self.cwd))
        finally:
            files._FORMAT[:] = was
        self.assertLess(min(rows), carry.row)
        self.restart()
        files.files_of(self.conn, self.channel, None, self.cwd)  # kept again, by this code
        self.restart()
        row = files.disk_kept(self.conn, "files", self.key)[0]
        self.conn.execute("UPDATE events SET inserted_at = '2026-10-25 09:00:00' WHERE row_id = ?", (row,))
        self.conn.commit()                                     # the database made again: its row kept up to another
        self.assertIsNone(files.disk_kept(self.conn, "files", self.key))

    def test_an_earlier_turn_s_files_are_read_from_the_mark_before_it_to_the_one_after(self):
        was = files.MARK_TURNS
        files.MARK_TURNS = 10
        self.addCleanup(setattr, files, "MARK_TURNS", was)
        self.grow(self.top // 2)
        self.check()
        self.grow(self.top)
        n = len(self.check()["turns"])
        carry = files._KEPT[self.key]
        self.assertGreater(len(carry.marks), 10)
        mine = self.conn.execute("SELECT count(*) FROM events WHERE p_channel = ?", (self.channel,)).fetchone()[0]
        for k in (0, 2, 7, n // 3, n // 2, len(carry.heads) - 1, n - 2):
            kept, rows = self.read_rows(lambda: files.files_of(self.conn, self.channel, k, self.cwd))
            self.assertTrue(same(kept, files.files_of(self.conn, self.channel, k, self.cwd, keep=False)), f"turn {k}")
            self.assertLess(len(rows), mine / 5, f"turn {k}")    # the turns around it, and the latest
        self.assertIs(files._KEPT[self.key], carry)            # what is kept left as it was
        self.restart()                                         # and as kept on disk, after a restart
        k = n // 2
        kept, rows = self.read_rows(lambda: files.files_of(self.conn, self.channel, k, self.cwd))
        self.assertTrue(same(kept, files.files_of(self.conn, self.channel, k, self.cwd, keep=False)))
        self.assertLess(len(rows), mine / 5)

    def test_the_view_and_the_files_give_the_latest_turns_and_the_earlier_by_their_numbers(self):
        self.grow(self.top)
        whole = files.files_of(self.conn, self.channel, None, self.cwd, keep=False)["turns"]
        view = chat_view.view(self.conn, self.channel)
        n = len(whole)
        self.assertEqual((view["turns_from"], view["turns_count"], len(view["turns"])), (n - files.WINDOW, n, files.WINDOW))
        pages = []
        for at in range(0, n, 37):
            got = chat_view.view(self.conn, self.channel, turns_from=at, turns_to=at + 37)
            self.assertEqual(got["turns_from"], at)
            pages += got["turns"]
        self.assertEqual([t["n"] for t in pages], list(range(n)))
        self.assertEqual([t["text"] for t in pages], [t["text"] for t in whole])
        self.assertEqual(pages[-files.WINDOW:], view["turns"])
        conn = fresh_copy(self.conn, self.tmp)                 # the view made from the start: the same
        try:
            self.assertTrue(same(chat_view.view(conn, self.channel), view))
        finally:
            chat_replay.forget(conn)
            conn.close()

    def test_the_reducer_s_kept_memory_steps_as_a_replay_from_the_start(self):
        from agent_layer.state import follow
        for k in range(1, 6):
            self.grow(self.top // 3 + k * (self.top - self.top // 3) // 5)
            kept = chat_view.replayed(self.conn, self.channel)
            self.assertEqual(kept, follow.replayed(self.conn, {self.channel})[self.channel])

    def test_a_channel_s_newest_facts_kept_are_those_read_again(self):
        types = ["model_call", "user_message", "file_touched"]
        for k in range(1, 6):
            self.grow(self.top // 3 + k * (self.top - self.top // 3) // 5)
            for n in (1, 7, 500):
                kept = data._newest(self.conn, self.channel, types, n)
                for by_type in (False, True):                  # read first by the channel's index, and by the types'
                    data.forget_newest(self.key[0])
                    with unittest.mock.patch.object(data, "NEWEST_BY_TYPE", 0 if by_type else data.NEWEST_BY_TYPE):
                        self.assertEqual([tuple(r) for r in kept],
                                         [tuple(r) for r in data._newest(self.conn, self.channel, types, n)])
            data._newest(self.conn, self.channel, types, 7)
        self.assertEqual(data._harness(self.conn, self.channel), "claude")


    def test_what_data_reads_on_is_what_a_read_from_the_start_finds_as_it_grows(self):
        """What data.py keeps of a channel and reads on by rows -- its newest event of the conversation (`replies`),
        each of its events of a type (`_rows_of`: its failed calls, its user's messages) -- and so `replies`,
        `withdrawn_reads`, `taken_back` and `sent_again`."""
        tables = data._tables(self.conn)
        first = self.conn.execute("SELECT min(row_id) FROM events WHERE p_channel = ? AND p_kind = 'user'",
                                  (self.channel,)).fetchone()[0]

        def reads():
            rec = data.record_of(self.conn, self.channel)
            return [data.replies(self.conn, self.channel), data.withdrawn_reads(self.conn, self.channel, tables, []),
                    data.taken_back(self.conn, self.channel, tables, rec, 1e10),
                    data.sent_again(self.conn, self.channel, first or 0, "anything"),
                    data._rows_of(self.conn, self.channel, "user_message"), data._conversation_since(self.conn, self.channel)[0]]
        for k in range(1, 8):
            self.grow(self.top // 3 + k * (self.top - self.top // 3) // 7)
            self.conn.execute("INSERT INTO events (inserted_at, event_type_id, payload_json, tokens, p_channel, p_answer_id) "
                              "SELECT '2026-10-24 08:00:00', event_type_id, ?, 1, ?, ? FROM event_types "
                              "WHERE name = 'reply_part'", (json.dumps({"type": "text", "text": f"part {k}"}), self.channel,
                                                           f"answer-{k}"))
            self.conn.commit()                                 # (an answer as it comes, after the conversation's newest)
            kept = reads()
            for by_type in (False, True):                      # read first by the channel's index, and by type
                data.forget_newest(self.key[0])
                with unittest.mock.patch.object(data, "NEWEST_BY_TYPE", 0 if by_type else data.NEWEST_BY_TYPE):
                    self.assertTrue(same(kept, reads()), f"step {k}, by type {by_type}")
        self.assertTrue(kept[0])


class InStretches(LongSession):
    """LongSession's, its first read made a stretch of rows at a time (files.py's `_chunked`): the same -- and never all
    its events read at once."""

    def setUp(self):
        super().setUp()
        was = files.CHUNK_ROWS
        files.CHUNK_ROWS = 600
        self.addCleanup(setattr, files, "CHUNK_ROWS", was)

    def test_a_first_read_holds_a_stretch_of_the_session_at_a_time(self):
        self.grow(self.top)
        whole = files.files_of(self.conn, self.channel, None, self.cwd, keep=False)
        reads, real = [], files._events

        def counted(*a, **k):
            reads.append(0)
            for e in real(*a, **k):
                reads[-1] += 1
                yield e
        files._events = counted
        try:
            kept = files.files_of(self.conn, self.channel, None, self.cwd)
        finally:
            files._events = real
        self.assertTrue(same(kept, whole))
        self.assertGreater(len(reads), 5)
        self.assertLess(max(reads), sum(reads) / 4)


class ConversationSince(unittest.TestCase):
    """A channel's newest event of the conversation (data.py's `_conversation_since`), first read, where the database
    holds many rows of another channel: an actor just started -- no conversation yet, its records alone -- found to have
    none without the rows of every channel back to the database's first read (what kept a new actor's pane "Loading…",
    its message box not there, for seconds on a big home); one whose conversation lies further back than SINCE_BACK rows,
    by its own index; a long channel, back by the rows' order -- each what a read of every row finds."""

    setUpClass = classmethod(LongSession.setUpClass.__func__)
    tearDownClass = classmethod(LongSession.tearDownClass.__func__)
    tearDown, grow = LongSession.tearDown, LongSession.grow
    NEW = "0b0b0b0b-0000-4000-8000-00000000000a"

    def add(self, channel: str, kind: str) -> int:
        """A row of type `kind` for `channel`, a copy of the long session's newest of that type, after every row -> its
        row's id."""
        row = self.conn.execute("SELECT e.* FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
                                "WHERE t.name = ? ORDER BY e.row_id DESC LIMIT 1", (kind,)).fetchone()
        cols = [c for c in row.keys() if c != "row_id"]
        values = dict(zip(cols, (row[c] for c in cols)), p_channel=channel,
                      event_id=f"{channel}-{kind}-{self.conn.execute('SELECT count(*) FROM events').fetchone()[0]}")
        got = self.conn.execute(f"INSERT INTO events ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                                tuple(values.values())).lastrowid
        self.conn.commit()
        return got

    def read_whole(self, channel: str) -> int:
        """Its newest event of the conversation, by every row of the database."""
        told = f"e.event_type_id NOT IN (SELECT event_type_id FROM event_types WHERE name IN ({data.TOLD_SQL}))"
        got = self.conn.execute(f"SELECT max(e.row_id) FROM events e WHERE ifnull(+e.p_channel, '') = ? AND "
                                f"{data.NOT_RECORD} AND {told}", (channel,)).fetchone()[0]
        return got or 0

    def steps(self, channel: str):
        """`_conversation_since` of `channel`, read first (nothing kept) -> (what it found, the steps SQLite took for it,
        in thousands)."""
        data.forget_newest()
        n = [0]
        self.conn.set_progress_handler(lambda: n.__setitem__(0, n[0] + 1), 1000)
        try:
            since, _ = data._conversation_since(self.conn, channel)
        finally:
            self.conn.set_progress_handler(None, 0)
        return since, n[0]

    def setUp(self):
        LongSession.setUp(self)
        self.grow(self.top)
        self.rows = self.conn.execute("SELECT count(*) FROM events").fetchone()[0]
        was = data.SINCE_BACK
        data.SINCE_BACK = 200                          # (the long session's rows many times that)
        self.addCleanup(setattr, data, "SINCE_BACK", was)
        self.said = next(t for (t,) in self.conn.execute(  # a type of the conversation the long session has
            "SELECT DISTINCT t.name FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            "WHERE e.p_channel = ? ORDER BY t.name", (self.channel,)) if t not in data.RECORDS + data.APP_RECORDS
            and t not in data.TOLD and "." not in t)

    def test_an_actor_just_started_is_found_to_have_none_without_reading_every_row(self):
        self.add(self.NEW, "model_call")                  # its records alone (as an actor just made has: session_made)
        since, steps = self.steps(self.NEW)
        self.assertEqual(since, 0)
        n = [0]                                           # what reading every row back to the first takes
        self.conn.set_progress_handler(lambda: n.__setitem__(0, n[0] + 1), 1000)
        self.assertEqual(self.read_whole(self.NEW), 0)
        self.conn.set_progress_handler(None, 0)
        self.assertGreater(n[0], 20, f"{self.rows} rows read in {n[0]}k steps: too few to tell")
        self.assertLess(steps, n[0] / 10, f"{steps}k steps, of {n[0]}k reading every row")

    def test_one_whose_conversation_is_further_back_is_found_by_its_own_index(self):
        said = self.add(self.NEW, self.said)               # its conversation, then the long session's many rows
        for _ in range(3):
            self.add(self.channel, self.said)
        self.conn.execute("CREATE TEMP TABLE more AS SELECT * FROM events WHERE p_channel = ? ORDER BY row_id DESC "
                          "LIMIT 500", (self.channel,))
        self.conn.execute("UPDATE more SET event_id = event_id || '-again'")
        self.conn.execute("INSERT INTO events (inserted_at, event_id, event_type_id, payload_json, tokens, text, counted, "
                          "p_channel) SELECT inserted_at, event_id, event_type_id, payload_json, tokens, text, counted, "
                          "p_channel FROM more")
        self.conn.commit()
        self.add(self.NEW, "model_call")                   # then a record of its own: its newest row
        since, _ = self.steps(self.NEW)
        self.assertEqual((since, self.read_whole(self.NEW)), (said, said))

    def test_a_long_channel_s_is_what_every_row_says_either_way(self):
        whole = self.read_whole(self.channel)
        self.assertGreater(whole, 0)
        for long in (False, True):                          # read by its own index, and back by the rows' order
            with unittest.mock.patch.object(data, "NEWEST_BY_TYPE", 0 if long else data.NEWEST_BY_TYPE):
                self.assertEqual(self.steps(self.channel)[0], whole, f"long {long}")
        self.add(self.channel, "model_call")                # its records after its conversation: the same
        for long in (False, True):
            with unittest.mock.patch.object(data, "NEWEST_BY_TYPE", 0 if long else data.NEWEST_BY_TYPE):
                self.assertEqual(self.steps(self.channel)[0], whole, f"long {long}, a record after")


class RecordedRuns(unittest.TestCase):
    """The recorded runs replayed (chat_replay.py), what is kept moving on every turn: each view, made on what was
    kept, is the one made from the start (a copy of the database, of which nothing is kept)."""

    def test_each_moment_s_view_is_the_one_made_from_the_start(self):
        tmp = tempfile.mkdtemp(prefix="chat-long-runs-")
        self.addCleanup(shutil.rmtree, tmp, True)
        with steps():
            for name in chat_replay.names():
                run = chat_replay.load(name)
                for late in ({}, {"record": 0.4}):
                    with self.subTest(name, late=late):
                        for m in chat_replay.moments(run, late=late):
                            session = (m.session or {}).get("session")
                            kept = chat_view.view(m.conn, run["channel"], session, m.at)
                            conn = fresh_copy(m.conn, tmp)
                            try:
                                anew = chat_view.view(conn, run["channel"], session, m.at)
                            finally:
                                chat_replay.forget(conn)       # (kept of the copy: let go of, not of the replay's)
                                conn.close()
                            self.assertTrue(same(kept, anew), f"{name} at {m.at}")


if __name__ == "__main__":
    unittest.main()
