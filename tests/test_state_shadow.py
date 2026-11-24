"""Shadow mode (agent_layer/state/shadow.py): the reducer's status of each agent set beside data.py's on each read of the
home, every disagreement kept as one JSON line in <home>/logs/state-shadow.log -- a lasting one once -- while what the
page reads is what data.py answers, unchanged; and a follower that fails leaves the dashboard going. Made-up sessions
throughout."""

import copy
import io
import json
import os
import sys
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_layer.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from agent_layer.log import data, tail  # noqa: E402
from agent_layer.state import follow, live, shadow  # noqa: E402
from home_kit import home as dashboard_home  # noqa: E402
from test_state_follow import HomeTest  # noqa: E402


def marked(home, channel, status):
    """`home` (data.py's) with the agent `channel`'s status said to be `status`: a disagreement made."""
    home = copy.deepcopy(home)
    for g in home["gatherers"]:
        for a in g["agents"]:
            if a["channel"] == channel:
                a["status"] = status
    return home


class CompareTest(HomeTest):
    def setUp(self):
        super().setUp()
        self.some_agents()
        self.follower = follow.Follower(keep=False)
        self.now = time.time()
        self.follower.catch_up(self.now)
        self.bounds = {s: self.follower.at_row(s) for s in tail.sources()}
        self.home = data.home([])
        self.shadow = shadow.Shadow(self.follower)

    def compare(self, home, later=0.0):
        return self.shadow.compare(home, self.bounds, self.now + later)

    @unittest.mock.patch.object(shadow, "RELOG_SECONDS", 3.0)
    def test_a_lasting_disagreement_is_kept_once(self):
        self.assertEqual(self.compare(self.home), [])                    # they agree
        wrong = marked(self.home, "over", "running")
        line, = self.compare(wrong)
        self.assertEqual((line["agent"], line["group"], line["state"], line["today"]), ("over", "g", "idle", "running"))
        self.assertEqual(line["row"], self.follower.tracked("over").memory["row"])
        self.assertEqual(line["read_to"], self.follower.at_row("g"))
        self.assertEqual(line["today_reasons"]["status"], "running")
        self.assertTrue(line["state_reasons"]["turn_over"])
        self.assertEqual(self.compare(wrong, 1), [])                     # lasting: kept once
        self.assertEqual(len(self.compare(wrong, 4)), 1)                 # and again, after long
        self.assertEqual([x["today"] for x in self.compare(marked(self.home, "over", "asking"), 5)], ["asking"])
        self.assertEqual(self.compare(self.home, 6), [])                 # over: forgotten
        self.assertEqual(len(self.compare(wrong, 7)), 1)

    def test_an_agent_the_reducer_read_past_the_homes_read_is_not_compared(self):
        wrong = marked(self.home, "over", "running")
        before = self.follower.tracked("over").memory["row"] - 1
        self.assertEqual(self.shadow.compare(wrong, {"g": before}, self.now), [])

    def test_esc_is_data_pys_idle_with_stopped(self):
        stopped = self.agents()["stopped"]
        self.assertEqual((stopped["status"], stopped["stopped"]["kind"]), (data.IDLE, "interrupted"))
        self.assertEqual(shadow.today(stopped).value, "stopped")

    def test_each_read_offered_is_compared_once_the_follower_caught_up(self):
        wrong = marked(self.home, "over", "running")
        self.shadow.offer(wrong, self.bounds)
        self.shadow.check()
        self.shadow.offer(wrong, self.bounds)
        self.shadow.check()
        with open(os.path.join(dashboard_home.HOME, "logs", shadow.LOG), encoding="utf-8") as fh:
            lines = [json.loads(x) for x in fh]
        self.assertEqual([(x["agent"], x["state"], x["today"]) for x in lines], [("over", "idle", "running")])


class LifecycleTest(HomeTest):
    """The dashboard's own: the follower started as it starts watching, compared at each home read."""

    def watching(self):
        api = LocalAgentAPI(AgentParts(sessions=None, hub=live.Hub(), live_updates=True))
        api.start_watching()
        self.addCleanup(api.shutdown)
        return api

    def logged(self, wait=10.0, until=lambda lines: bool(lines)):
        path = os.path.join(dashboard_home.HOME, "logs", shadow.LOG)
        end = time.time() + wait
        while True:
            lines = []
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    lines = [json.loads(x) for x in fh]
            if until(lines) or time.time() > end:
                return lines
            time.sleep(0.05)

    def settled(self, api):
        """Once the follower has read the log to its end and compared what it was offered."""
        end = time.time() + 10
        while (not api.state_follower.caught_up or api.state_shadow.pending is not None) and time.time() < end:
            time.sleep(0.02)

    def test_the_pages_answers_are_data_pys_unchanged(self):
        self.some_agents()
        api = self.watching()
        real, read = data.home, []

        def reading(*args, **kwargs):
            read.append(real(*args, **kwargs))
            return read[-1]

        with unittest.mock.patch.object(data, "home", side_effect=reading):
            got = api.home_agents()
        self.assertIs(got, read[0])                                       # what data.py answered, as it was
        plain = data.home([])
        self.assertEqual([(a["channel"], a["status"], sorted(a)) for g in got["gatherers"] for a in g["agents"]],
                         [(a["channel"], a["status"], sorted(a)) for g in plain["gatherers"] for a in g["agents"]])
        self.settled(api)
        self.assertEqual(self.logged(wait=0.5), [])                      # they agree

    def test_a_disagreement_reaches_the_log_once(self):
        self.some_agents()
        api = self.watching()
        real = data.home
        with unittest.mock.patch.object(data, "home", side_effect=lambda *a, **k: marked(real(*a, **k), "over", "running")):
            for _ in range(3):
                api.home_agents()
                self.settled(api)
        lines = self.logged()
        self.assertEqual([(x["agent"], x["group"], x["state"], x["today"]) for x in lines], [("over", "g", "idle", "running")])

    def test_a_follower_that_fails_leaves_the_dashboard_going(self):
        self.some_agents()
        said = io.StringIO()
        with unittest.mock.patch.object(tail, "sources", side_effect=RuntimeError("the log is unreadable")), \
                unittest.mock.patch("sys.stderr", said):
            api = self.watching()
            got = api.home_agents()
            api.state_follower.wake()
            end = time.time() + 10
            while "not followed" not in said.getvalue() and time.time() < end:
                time.sleep(0.02)
        self.assertEqual({a["channel"] for g in got["gatherers"] for a in g["agents"]}, set(self.agents()))
        self.assertIn("state: the log not followed", said.getvalue())
        self.assertEqual(self.logged(wait=0.2), [])

    def test_a_follower_that_cannot_start_leaves_the_dashboard_going(self):
        self.some_agents()
        with unittest.mock.patch.object(follow.Follower, "start", side_effect=RuntimeError("no threads")), \
                unittest.mock.patch("sys.stderr", io.StringIO()) as said:
            api = self.watching()
        self.assertIsNone(api.state_follower)
        self.assertIn("state not followed", said.getvalue())
        self.assertEqual({a["channel"] for g in api.home_agents()["gatherers"] for a in g["agents"]}, set(self.agents()))


if __name__ == "__main__":
    unittest.main()
