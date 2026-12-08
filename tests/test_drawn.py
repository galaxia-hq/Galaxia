"""Chat's turns read from the end (step 36, "Chat reads what it shows"; galaxia/agents/knowledge/history/drawn.py):
the rows that start an agent's turns are those Chat's view starts them at, and the latest turn read from its tail -- its
start, its newest events and what of the rest Chat draws whole, the rest outlined -- passed over by Chat's own pass
(tests/chat_backend.py's "outline") is the turn read whole: the same replies, kinds, types, calls and counts, each text
outlined as its digest, and none of them a step Chat draws. At every moment of every recorded run (tests/chat_runs,
tests/esc_runs: an Esc, a message taken back, a subagent) and along a long made-up session as it grows."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe"))

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
import chat_backend  # noqa: E402
import chat_replay  # noqa: E402
from galaxia.agents.knowledge.history import drawn, events  # noqa: E402
from galaxia.agents.protocols.agent_api import EventPage  # noqa: E402

#: The records Chat's backend reads whole (keep.ts's UNCUT).
UNCUT = ["chat_sent", "message_queued", "message_sent", "message_withdrawn", "session_file", "asked", "ask_settled",
         "task_started", "task_ended", "call_failed", "actor_message", "delivered", "chat_stored"]


def setUpModule():
    unittest.enterModuleContext(chat_replay.own_home())


def outlined_apart(whole, tail, path="turn", out=None):
    """What differs between the turn read whole and from its tail -- but a text outlined as its digest -- and the paths of
    the texts outlined: (differences, outlined)."""
    out = out if out is not None else ([], [])
    if isinstance(whole, dict) and isinstance(tail, dict):
        for k in sorted(set(whole) | set(tail)):
            if k not in whole or k not in tail:
                out[0].append(f"{path}.{k}: only {'the tail' if k in tail else 'whole'}")
            else:
                outlined_apart(whole[k], tail[k], f"{path}.{k}", out)
    elif isinstance(whole, list) and isinstance(tail, list):
        if len(whole) != len(tail):
            out[0].append(f"{path}: {len(whole)} whole, {len(tail)} from the tail")
        for k, (a, b) in enumerate(zip(whole, tail)):
            outlined_apart(a, b, f"{path}[{k}]", out)
    elif isinstance(tail, str) and tail.startswith(drawn.DIGEST):
        if isinstance(whole, str) and drawn.digest(whole) == tail:
            out[1].append(path)
        else:
            out[0].append(f"{path}: the digest of another text")
    elif whole != tail and not (isinstance(whole, (int, float)) and isinstance(tail, (int, float)) and whole == tail):
        out[0].append(f"{path}: {str(whole)[:60]!r} whole, {str(tail)[:60]!r} from the tail")
    return out


def mini_steps(replies):
    """The replies a minimized pane's card draws of the latest turn (the panel's mini/model.ts): its last message, and
    of its messages, reports and peers' before it the latest MINI_STEPS (10)."""
    said = [k for k, r in enumerate(replies) if r.get("kind") == "text" and str(r.get("text") or "").strip()]
    final = said[-1] if said else -1
    steps = [k for k in range(len(replies)) if k != final and (k in said or replies[k].get("kind") in ("report", "peer"))]
    return set(steps[-10:]) | ({final} if final >= 0 else set())


def drawn_steps(replies, kinds):
    """The replies the panel's laid.ts draws outside the + -- each persistent message, the last message where it gave
    no type, and the latest LATEST_SHOWN (2) steps at the turn's end -- of the steps of `kinds` (None: every kind)."""
    steps = [k for k, r in enumerate(replies) if (kinds is None or r.get("kind") in kinds)
             and not (r.get("kind") == "thinking" and not "".join(r.get("texts") or [r.get("text") or ""]).strip())]
    texts = [k for k in steps if replies[k].get("kind") == "text"]
    last = texts[-1] if texts else None
    mains = [k for k in texts if replies[k].get("message_type") == "persistent_message"
             or (k == last and not replies[k].get("message_type"))]
    if not mains:
        return set(steps[-2:])
    after = [k for k in steps if k > mains[-1]]
    before = [k for k in steps if k < mains[-1] and (len(mains) < 2 or k > mains[-2])]
    return set(mains) | set(after[-2:] if after else before[-2:])


class Parity:
    """The checks, of a backend that keeps the agent's view read fresh (`be`) and the database it read (`conn`)."""

    def starts_apart(self, be, conn, channel, at, session=None):
        view = be.view(conn, channel, session, at, mode="fresh", start=0, stop=1 << 30)
        return [t.get("row_id") for t in view.get("turns") or []], [r for r, _ in drawn.starts(conn, channel)]

    def tail_apart(self, be, conn, channel, steps=drawn.TAIL):
        """(differences, drawn steps outlined, the page) of the latest turn read from its tail of `steps` newest events
        (the view kept already)."""
        page = chat_backend.page(conn, channel, {"tail": steps, "uncut": UNCUT, "reads_after": -1})
        got = be.request(conn, channel, {"op": "outline", "page": page})
        if not got or got.get("whole") is None:
            return [], [], page
        diff, _ = outlined_apart(got["whole"], got["tail"])
        replies = got["tail"].get("replies") or []
        whole = got["whole"].get("replies") or []
        shown = {"default": drawn_steps(whole, {"text", "thinking"}), "every switch": drawn_steps(whole, None),
                 "minimized": mini_steps(whole)}
        bad = [(name, k) for name, ks in shown.items() for k in sorted(ks)
               if k < len(replies) and drawn.DIGEST in json.dumps(replies[k])]
        return diff, bad, page


@unittest.skipUnless(shutil.which("node"), "Chat's backend runs on Node")
class RecordedRuns(unittest.TestCase, Parity):
    @classmethod
    def setUpClass(cls):
        cls.backend = chat_backend.Backend()

    @classmethod
    def tearDownClass(cls):
        cls.backend.close()

    def test_at_each_moment_the_turns_start_where_the_view_starts_them_and_the_latest_reads_the_same_from_its_tail(self):
        runs = moments = 0
        for name, path in [(n, None) for n in chat_replay.names()] + sorted(chat_replay.recordings("esc_runs").items()):
            if path is None:
                run = chat_replay.load(name)
            else:
                with open(path) as fh:
                    run = json.load(fh)
            self.backend.forget(run["channel"])
            runs += 1
            for k, m in enumerate(chat_replay.moments(run)):
                moments += 1
                with self.subTest(name, moment=k):
                    session = (m.session or {}).get("session")
                    want, got = self.starts_apart(self.backend, m.conn, run["channel"], m.at, session)
                    self.assertEqual(got, want)
                    diff, bad, _ = self.tail_apart(self.backend, m.conn, run["channel"])
                    self.assertEqual(diff, [])
                    self.assertEqual(bad, [])
                self.backend.forget(run["channel"])
        self.assertGreater(runs, 5)
        self.assertGreater(moments, runs)
        print(f"({runs} runs, {moments} moments)", file=sys.stderr)


@unittest.skipUnless(shutil.which("node"), "Chat's backend runs on Node")
class LongSession(unittest.TestCase, Parity):
    """A made-up session of a few hundred turns, read as it grows."""

    @classmethod
    def setUpClass(cls):
        import long_session
        from galaxia.agents.context import building as ag_home
        from galaxia.agents.context.store import paths
        from galaxia.agents.service import where
        cls.tmp = tempfile.mkdtemp(prefix="drawn-")
        home = os.path.join(cls.tmp, "made")
        was = paths.HOME, paths.TRACE_DIR, where.home()
        try:                                               # (made by ag's code, pointed at it while it is made)
            cls.made = long_session.build(home, events=4000, per_turn=60, seed=3, say=lambda *_: None)
        finally:
            paths.HOME, paths.TRACE_DIR = was[:2]
            ag_home._HOMES.clear()
            where.point_at(was[2])
        cls.conn = sqlite3.connect(os.path.join(home, "log.db"))
        cls.conn.row_factory = sqlite3.Row
        cls.channel = cls.made["channel"]
        cls.backend = chat_backend.Backend()

    @classmethod
    def tearDownClass(cls):
        cls.backend.close()
        cls.conn.close()
        shutil.rmtree(cls.tmp, True)

    def test_every_turn_starts_where_the_view_starts_it(self):
        want, got = self.starts_apart(self.backend, self.conn, self.channel, 2e9)
        self.assertGreater(len(want), 20)
        self.assertEqual(got, want)

    def test_the_latest_turn_reads_the_same_from_its_tail_however_short(self):
        starts = [r for r, _ in drawn.starts(self.conn, self.channel)]
        self.backend.view(self.conn, self.channel, None, 2e9, mode="fresh")
        for steps in (drawn.TAIL, 8, 1):
            with self.subTest(steps=steps):
                diff, bad, page = self.tail_apart(self.backend, self.conn, self.channel, steps)
                self.assertEqual((diff, bad), ([], []))
        self.assertEqual(page["first"], starts[-1])
        self.assertEqual(page["turn_count"], len(starts))
        self.assertGreater(len(page["outline"]), 0)                  # (a turn longer than its tail)

    def test_the_page_holds_each_event_of_the_turn_once_and_every_result_s_call(self):
        page = events.page(self.conn, self.channel, tail=10, openings=True)
        EventPage.from_dict(json.loads(json.dumps(page)))            # (AgentAPI's type, through JSON)
        rows = [e["row"] for e in page["events"]] + [o["row"] for o in page["outline"]]
        self.assertEqual(len(rows), len(set(rows)))
        self.assertEqual(page["events"][0]["row"], page["first"])
        whole = events.page(self.conn, self.channel, after=page["first"] - 1, skip=list(drawn.SKIP), limit=5000)
        conv = [e["row"] for e in whole["events"] if not events.is_record(e["type"])]
        self.assertEqual(sorted(rows), conv)
        calls = {p["id"] for e in page["events"] for p in e["parts"] if p.get("kind") == "call"}
        results = {p["id"] for e in page["events"] for p in e["parts"] if p.get("kind") == "result" and p.get("id")}
        self.assertLessEqual(results, calls)
        self.assertEqual([o["row"] for o in page["openings"]], [r for r, _ in drawn.starts(self.conn, self.channel)])
        self.assertTrue(all(o["outline"] for o in page["outline"]))


class Digests(unittest.TestCase):
    def test_texts_the_passes_take_for_one_have_one_digest(self):
        self.assertEqual(drawn.digest("  ok \n"), drawn.digest("ok"))
        self.assertNotEqual(drawn.digest("ok"), drawn.digest("ok."))
        self.assertEqual(drawn.digest(" \n"), "")
        self.assertEqual(drawn.digest(None), None)
        self.assertTrue(drawn.digest("ok").startswith(drawn.DIGEST))


if __name__ == "__main__":
    unittest.main()
