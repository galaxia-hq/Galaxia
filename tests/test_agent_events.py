"""An agent's events as AgentAPI's `events` answers them (DESIGN.md, "Step 11b: the plan";
galaxia/agents/knowledge/history/events.py): a page from a cursor, a range, some types, from its latest turns on; every
event once, in order, as rows are stored between pages; each body past the preview cut, where told, and fetched whole by
`event_body`; the events withdrawn and the model calls beside them; the first read of a long session its latest turns'
rows, whatever else the database holds -- and `agent_now`, the agent's record as the home lists it, through JSON as over
the socket."""
import dataclasses
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe"))

from joined import joined  # noqa: E402
from galaxia.agents.protocols.agent_api import AgentNow, ContextSize, EventPage, StatusCode  # noqa: E402
from galaxia.agents.model import status as status_words
from galaxia.agents.knowledge.agents import agent_records
from galaxia.agents.knowledge.history import parts as view_parts
from galaxia.agents.knowledge.history import events  # noqa: E402
from galaxia.agents.knowledge.agents import records as view_records  # noqa: E402
from galaxia.testing import HomeBase  # noqa: E402


def _channel_rows(conn, channel, upto=None):
    return [r for r, in conn.execute("SELECT row_id FROM events WHERE ifnull(p_channel, '') = ? AND row_id <= ? "
                                     "ORDER BY row_id", (channel, upto if upto is not None else 1 << 62))]


def _at(value, path):
    for step in path:
        value = value[step]
    return value


def _counter():
    """A count of SQLite's steps, and the progress handler that counts them."""
    count = [0]

    def tick():
        count[0] += 1
        return 0
    return count, tick


class LongSession(unittest.TestCase):
    """A made-up session of a few hundred turns (tests/probe/long_session.py), in a database it shares with the test
    home's two recorded actors -- and, for the first read's cost, a copy whose every row has another channel's beside
    it, as a real home's session does."""

    @classmethod
    def setUpClass(cls):
        import long_session
        from galaxia.agents.context import building as ag_home
        from galaxia.agents.context.store import paths
        from galaxia.agents.service import where
        cls.tmp = tempfile.mkdtemp(prefix="agent-events-")
        home = os.path.join(cls.tmp, "made")
        was = paths.HOME, paths.TRACE_DIR, where.home()
        try:                                               # (made by ag's code, pointed at it while it is made)
            cls.made = long_session.build(home, events=6000, per_turn=40, seed=5, say=lambda *_: None)
        finally:
            paths.HOME, paths.TRACE_DIR = was[:2]
            ag_home._HOMES.clear()
            where.point_at(was[2])
        cls.whole = os.path.join(home, "log.db")
        conn = sqlite3.connect(cls.whole)
        cls.top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0]
        conn.close()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def setUp(self):
        self.path = copied(self.whole, os.path.join(self.tmp, self.id().split('.')[-1]))
        self.conn = joined(self.path)
        self.channel = self.made["channel"]

    def tearDown(self):
        self.conn.close()
        agent_records.forget_newest()

    def held_back(self, after: int) -> None:
        """The rows after `after` taken out, kept to be stored again in order (`grow`)."""
        self.conn.execute("CREATE TEMP TABLE later AS SELECT * FROM events WHERE row_id > ?", (after,))
        self.conn.execute("DELETE FROM events WHERE row_id > ?", (after,))
        self.conn.commit()

    def grow(self, to: int) -> None:
        self.conn.execute("INSERT INTO events SELECT * FROM later WHERE row_id <= ? AND row_id > "
                          "(SELECT max(row_id) FROM events) ORDER BY row_id", (to,))
        self.conn.commit()

    def page(self, **kw) -> dict:
        got = events.page(self.conn, self.channel, **kw)
        EventPage.from_dict(json.loads(json.dumps(got)))   # (AgentAPI's type, through JSON)
        return got

    # -- the cursor

    def test_every_event_once_in_order_page_by_page_as_rows_are_stored(self):
        self.held_back(self.top // 4)
        seen, after = [], 0
        for k in range(1, 9):
            for _ in range(3):                             # a few pages, then more rows stored
                p = self.page(after=after, limit=97)
                self.assertFalse(p["remade"])
                self.assertEqual(p["first"], after + 1)
                seen += [e["row"] for e in p["events"]]
                self.assertTrue(all(e["agent"] == self.channel for e in p["events"]))
                self.assertLessEqual(p["next"], p["newest"])
                after = p["next"]
            self.grow(self.top // 4 + k * (self.top - self.top // 4) // 8)
        while True:
            p = self.page(after=after, limit=97)
            seen += [e["row"] for e in p["events"]]
            after = p["next"]
            if not p["more"]:
                break
        self.assertEqual(seen, _channel_rows(self.conn, self.channel))
        self.assertEqual(after, self.top)
        again = self.page(after=after)                     # nothing new: an empty page, the cursor where it was
        self.assertEqual((again["events"], again["next"], again["more"]), ([], after, False))

    def test_a_range_some_types_and_none_of_others(self):
        rows = _channel_rows(self.conn, self.channel)
        a, b = rows[len(rows) // 3], rows[len(rows) // 2]
        p = self.page(after=a, before=b, limit=events.MOST)
        self.assertEqual([e["row"] for e in p["events"]], [r for r in rows if a < r < b])
        self.assertEqual((p["next"], p["more"]), (b - 1, False))
        users = self.page(types=["user_message"], limit=events.MOST)
        self.assertEqual({e["type"] for e in users["events"]}, {"user_message"})
        self.assertEqual(len(users["events"]), self.conn.execute(
            "SELECT count(*) FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id WHERE "
            "t.name = 'user_message' AND e.p_channel = ?", (self.channel,)).fetchone()[0])
        rest = self.page(after=a, before=b, skip=["file_touched", "model_call"], limit=events.MOST)
        self.assertNotIn("file_touched", {e["type"] for e in rest["events"]})
        self.assertNotIn("model_call", {e["type"] for e in rest["events"]})
        self.assertEqual(len(rest["events"]) + len([e for e in p["events"] if e["type"] in ("file_touched",
                                                                                          "model_call")]),
                         len(p["events"]))
        self.assertEqual(self.page(types=["no_such_type"])["events"], [])
        part = self.page(after=a, before=b, limit=10)       # past its limit: `more`, read on from `next`
        self.assertTrue(part["more"])
        self.assertEqual(part["next"], part["events"][-1]["row"])

    def test_from_the_latest_turns_on(self):
        opens = events.openings(self.conn, self.channel)
        self.assertEqual(len(opens), self.made["turns"])     # each turn's message, no other
        p = self.page(turns=5, limit=events.MOST)
        self.assertEqual(p["first"], opens[-5])
        self.assertEqual(p["events"][0]["row"], opens[-5])
        self.assertEqual([e["row"] for e in p["events"]], [r for r in _channel_rows(self.conn, self.channel)
                                                           if r >= opens[-5]])
        self.assertEqual(p["next"], self.top)
        later = self.page(turns=5, after=opens[-2])         # a cursor later than the turns: from it
        self.assertEqual(later["first"], opens[-2] + 1)
        every = self.page(turns=len(opens) + 10, limit=events.MOST)   # more turns than it has: from the start
        self.assertEqual(len(every["events"]), len(_channel_rows(self.conn, self.channel)))

    # -- bodies

    def test_bodies_cut_to_the_preview_where_told_and_fetched_whole(self):
        rows = _channel_rows(self.conn, self.channel)
        span = dict(after=rows[200], before=rows[600], limit=events.MOST)
        cut = self.page(preview=60, **span)
        whole = self.page(preview=None, **span)
        stored = self.page(preview=None, stored=True, **span)
        self.assertEqual([e["row"] for e in cut["events"]], [e["row"] for e in whole["events"]])
        told = 0
        for c, w, s in zip(cut["events"], whole["events"], stored["events"]):
            self.assertEqual(w["cut"], [])
            if c["type"] == "reply_part":                       # an answer's piece as it came: that piece's parts
                piece = s["payload"]
                bare = [{k: v for k, v in p.items() if k not in ("label", "writes")} for p in w["parts"]]
                self.assertEqual(bare, view_parts.parts(piece["type"], json.dumps(piece["payload"]), piece["text"], None,
                                                  "claude"))
                self.assertTrue(w["parts"])
            elif events.is_record(c["type"]):
                self.assertEqual(c["parts"], [])
            else:
                self.assertTrue(w["parts"], c["type"])           # a conversation's: its parts, and only them
                self.assertEqual((w["text"], w["payload"]), (None, None))
                self.assertIsNotNone(s["payload"])
            for i, part in enumerate(c["parts"]):
                if events._words(part):                          # the words and the thinking: never cut
                    self.assertEqual(part, w["parts"][i])
            for k in c["cut"]:
                told += 1
                cut_value, whole_value = _at(c, k["path"]), _at(w if k["path"][0] == "parts" else s, k["path"])
                self.assertEqual(events.body(self.conn, self.channel, c["row"], k["path"]), whole_value)
                self.assertEqual(k["size"], len(whole_value))
                self.assertEqual(k["kept"], len(cut_value))
                self.assertLess(k["kept"], k["size"])
                if isinstance(cut_value, str):
                    self.assertEqual(cut_value, whole_value[:k["kept"]])
                for i, item in enumerate(cut_value if isinstance(cut_value, list) else ()):
                    if not any(x["path"][:len(k["path"]) + 1] == k["path"] + [i] for x in c["cut"]):
                        self.assertEqual(item, whole_value[i])      # (an item cut too is told on its own)
        self.assertGreater(told, 100)
        self.assertEqual(self.page(preview=0, **span), whole)                  # 0: none cut, as None
        with self.assertRaises(events.NoSuch):
            events.body(self.conn, self.channel, rows[200], ["parts", 99, "text"])
        with self.assertRaises(events.NoSuch):
            events.body(self.conn, "another", rows[200], [])

    # -- what changes in place, and the model calls

    def test_the_events_withdrawn_now_and_the_model_calls(self):
        rows = _channel_rows(self.conn, self.channel)
        self.assertEqual(self.page()["withdrawn"], [])
        self.conn.executemany("INSERT INTO _withdrawn (row_id, withdrawn_at, read_id) VALUES (?, ?, ?)",
                              [(rows[10], "2026-11-01T00:00:00+00:00", 3), (rows[11], "2026-11-01T00:00:00+00:00",
                                                                             None)])
        self.conn.commit()
        p = self.page(after=rows[-1])
        self.assertEqual([(w["row"], w["read"]) for w in p["withdrawn"]], [(rows[10], 3), (rows[11], None)])
        self.conn.execute("DELETE FROM _withdrawn WHERE row_id = ?", (rows[10],))   # sent again, as it was
        self.conn.commit()
        self.assertEqual([w["row"] for w in self.page(after=rows[-1])["withdrawn"]], [rows[11]])
        reads = self.conn.execute("SELECT read_id, row_id FROM _reads WHERE p_channel = ? ORDER BY read_id",
                                  (self.channel,)).fetchall()
        self.assertGreater(len(reads), 100)
        self.assertEqual(self.page()["reads"], [])           # not asked: none
        seen, after = [], 0
        while True:
            p = self.page(after=rows[-1], reads_after=after, limit=50)
            seen += [(r["id"], r["row"]) for r in p["reads"]]
            after = p["reads_next"]
            if not p["reads_more"]:
                break
        self.assertEqual(seen, [tuple(r) for r in reads])
        opens = events.openings(self.conn, self.channel)
        p = self.page(turns=3, reads_after=-1, limit=events.MOST)   # from the call before the page's first row
        before = [r for r in reads if r[1] < opens[-3]][-1]
        self.assertEqual(p["reads"][0]["id"], before[0])
        self.assertEqual([r["id"] for r in p["reads"]], [r[0] for r in reads if r[0] >= before[0]])

    def test_a_database_made_again_is_said(self):
        p = self.page(after=self.top + 50)
        self.assertTrue(p["remade"])
        self.assertEqual(p["events"], [])

    # -- the first read's cost

    def test_the_first_read_reads_its_latest_turns_whatever_else_the_database_holds(self):
        """A long session's first read (`turns`) reads its latest turns' rows: a small part of what a read of all of it
        does, and about the same where another channel wrote a row beside each of its rows (a real home's session:
        the channel's index read, not every row)."""
        def cost(conn, **kw):
            count, tick = _counter()
            conn.set_progress_handler(tick, 100)
            try:
                got = events.page(conn, self.channel, limit=events.MOST, **kw)
            finally:
                conn.set_progress_handler(None, 0)
            return count[0], got
        first, p = cost(self.conn, turns=6)
        whole, all_of_it = cost(self.conn)
        self.assertLess(len(p["events"]), len(all_of_it["events"]) / 5)
        self.assertLess(first, whole / 4, (first, whole))
        crowded = self.crowded()
        agent_records.forget_newest()
        among, q = cost(crowded, turns=6)
        crowded.close()
        self.assertEqual([e["type"] for e in q["events"]], [e["type"] for e in p["events"]])
        self.assertLess(among, first * 2, (among, first))

    def crowded(self) -> sqlite3.Connection:
        """A copy of the session's database with another channel's row beside each of its rows (row ids doubled)."""
        self.conn.commit()
        path = copied(self.path, os.path.join(self.tmp, "crowded"))
        conn = joined(path)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(events)")]
        rest = ", ".join(c for c in cols if c not in ("row_id", "event_id", "p_channel"))
        conn.execute("UPDATE events SET row_id = -row_id")
        conn.execute("UPDATE events SET row_id = -row_id * 2")
        conn.execute("UPDATE _reads SET row_id = row_id * 2")
        conn.execute(f"INSERT INTO events (row_id, event_id, p_channel, {rest}) SELECT row_id + 1, "
                     f"ifnull(event_id, '') || ':other', 'other', {rest} FROM events WHERE p_channel = ?",
                     (self.channel,))
        conn.commit()
        return conn


def copied(log: str, folder: str) -> str:
    """The home's two databases of the log `log` (log.db, and agents/context.db beside it: step 21's split) copied into
    `folder` as a home has them (made again if there) -> the copy's log."""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "agents"))
    home = os.path.dirname(log)
    for src, dst in ((log, os.path.join(folder, "log.db")),
                     (os.path.join(home, "agents", "context.db"), os.path.join(folder, "agents", "context.db"))):
        conn = sqlite3.connect(src)
        conn.execute("VACUUM INTO ?", (dst,))
        conn.close()
    return os.path.join(folder, "log.db")


class AgentNowTest(HomeBase):
    """The agent's record as the home lists it, as AgentAPI answers it through JSON (the loopback: what goes over the
    socket), the same as the home's own read of it; its events through JSON too."""

    def setUp(self):
        super().setUp()
        from galaxia.agents.protocols import loopback
        from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI
        self.local = LocalAgentAPI(AgentParts(sessions=None, hub=None))
        self.api = loopback.Loopback(self.local)

    def test_the_status_the_home_lists(self):
        home = self.local.home_agents()
        records = {a["channel"]: a for g in home["gatherers"] if g["name"] == "g" for a in g["agents"]}
        self.assertEqual(set(records), {"c1", "c2"})
        for channel, record in records.items():
            with self.subTest(channel):
                got = self.api.agent_now(channel, group="g")
                self.assertIsInstance(got, AgentNow)
                self.assertEqual(dataclasses.replace(got, v=0, context=ContextSize(), recap=None),
                                 view_records.now_of("g", record))           # (its state's own: of the Entry)
                self.assertEqual(got.status, record["status"])
                self.assertEqual(status_words.WORDS[got.code.value], got.status)     # its own code, the page's word of it
                self.assertEqual(record["state"]["code"], got.code.value)
        from galaxia.agents.model.errors import NotFound
        with self.assertRaises(NotFound):
            self.api.agent_now("nope", group="g")

    def test_its_status_says_the_events_it_came_of(self):
        """`as_of`, the row of the agent's newest event its state has stepped: a home read catches the state up first,
        so every event of the agent stored so far -- the newest of its page -- and the record's own say it too."""
        home = self.local.home_agents()
        records = {a["channel"]: a for g in home["gatherers"] if g["name"] == "g" for a in g["agents"]}
        for channel in ("c1", "c2"):
            with self.subTest(channel):
                page = self.api.events(channel, group="g", limit=1000)
                newest = max(e.row for e in page.events)
                self.assertEqual(self.api.agent_now(channel, group="g").as_of, newest)
                self.assertEqual(records[channel]["state"]["as_of"], newest)
        self.assertEqual(view_records.now_of("g", {"channel": "c9", "status": "idle"}).as_of, 0)   # one of before

    def test_a_record_from_before_records_carried_the_state(self):
        got = view_records.now_of("g", {"channel": "c9", "status": "asking", "session": {
            "queued": ["next"], "terminal": True, "box": "holds", "stopped_at": 5.0, "ended": 0}})
        self.assertEqual((got.code, got.queued, got.terminal.open, got.terminal.box, got.terminal.stopped_at),
                         (StatusCode.ASKING, ["next"], True, "holds", 5.0))

    def test_its_events_through_json(self):
        page = self.api.events("c2", group="g", turns=2, preview=80, reads_after=-1)
        self.assertIsInstance(page, EventPage)
        self.assertTrue(page.events)
        self.assertEqual(page.events[0].agent, "c2")
        whole = self.local.events("c2", group="g", turns=2, preview=None, stored=True)
        self.assertEqual([e.row for e in page.events], [e.row for e in whole.events])
        cut = next((e, k) for e in page.events for k in e.cut)
        self.assertEqual(self.api.event_body("c2", cut[0].row, cut[1].path, group="g"),
                         _at(next(e for e in whole.events if e.row == cut[0].row).to_dict(), cut[1].path))
        rest = self.api.events("c2", group="g", after=page.next)
        self.assertEqual((rest.events, rest.next), ([], page.next))


if __name__ == "__main__":
    unittest.main()
