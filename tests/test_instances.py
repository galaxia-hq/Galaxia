"""Several Galaxia instances of one server (DESIGN.md, step 43, I1; galaxia/agents/execution/runtime/instances.py):
each instance kept, by its home's id; every agent kept with the instance that started it, those of before taken as the
first instance's; only an agent's own instance holds and drives it -- another's registry refuses it, naming the
instance that runs it, and never makes a runner (so never a process) for it; what a process from before left running is
stopped at a start only where it was this instance's. Every test on a server's folder and two instance homes of its own
(core's home.py `point_at`), never the user's."""

import os
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, ROOT)
sys.path.insert(0, TESTS)

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one

from galaxia.agents import db  # noqa: E402
from galaxia.agents.execution.runtime import agents, instances  # noqa: E402
from galaxia.agents.execution.runtime.errors import SessionError  # noqa: E402
from galaxia.agents.model.agent import Agent, RunPhase  # noqa: E402
from galaxia.core import home as homes  # noqa: E402
from galaxia.core.machines.found import home_id  # noqa: E402


def agent(aid: str, status: RunPhase = RunPhase.STOPPED) -> Agent:
    return Agent(id=aid, group="g", started_in="g", harness="claude", cwd="/tmp", permission_mode="auto",
                 created_at="2026-12-09T00:00:00+00:00", status=status)


class Split(unittest.TestCase):
    """A server's folder and instance homes A and B, each with data.json naming it; the agent layer pointed at A."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gx-instances-")
        self.addCleanup(self.tmp.cleanup)
        self.server = os.path.join(self.tmp.name, "srv")
        self.a, self.b = os.path.join(self.tmp.name, "a"), os.path.join(self.tmp.name, "b")
        homes.mark_server(self.server)
        for h in (self.a, self.b):
            os.makedirs(h)
            homes.point_data(h, self.server)
        self.saved = homes.point_at(self.a)
        self.addCleanup(homes.point_at, self.saved)
        was = agents.own_instance
        self.addCleanup(setattr, agents, "OWN", was)
        agents.own_instance = None

    def at(self, home):
        homes.point_at(home)
        return instances.register(home)


class RegisterTest(Split):
    def test_each_instance_kept_by_its_homes_id_in_the_servers_database(self):
        ia = self.at(self.a)
        ib = self.at(self.b)
        self.assertEqual((ia, ib), (home_id(self.a), home_id(self.b)))
        self.assertNotEqual(ia, ib)
        self.assertEqual([r["id"] for r in instances.every()], [ia, ib])          # the first first
        self.assertEqual(instances.get(ia)["home"], self.a)
        self.assertEqual(instances.get(ib)["name"], "b")
        self.assertTrue(os.path.exists(os.path.join(self.server, "agents", "agents.db")))
        self.assertFalse(os.path.exists(os.path.join(self.a, "agents", "agents.db")))
        again = self.at(self.a)                                                    # a restart: the same row
        self.assertEqual(again, ia)
        self.assertEqual(len(instances.every()), 2)
        self.assertEqual(instances.every()[0]["id"], ia)                           # still the first

    def test_the_agents_of_before_are_the_first_instances(self):
        agents.add(agent("old-1"))                                                 # (no instance registered yet)
        agents.add(agent("old-2"))
        self.assertIsNone(agents.instance_of("old-1"))
        ia = self.at(self.a)
        self.assertEqual(agents.instance_of("old-1"), ia)
        self.assertEqual(agents.instance_of("old-2"), ia)
        self.at(self.b)                                                            # a second: takes none of them
        self.assertEqual(agents.instance_of("old-1"), ia)

    def test_an_agent_is_kept_with_the_instance_that_started_it(self):
        ia = self.at(self.a)
        agents.add(agent("of-a"))
        ib = self.at(self.b)
        agents.add(agent("of-b"))
        self.assertEqual(agents.instance_of("of-a"), ia)
        self.assertEqual(agents.instance_of("of-b"), ib)
        self.assertTrue(agents.mine("of-b"))
        self.assertFalse(agents.mine("of-a"))
        self.assertTrue(agents.mine("not-kept"))                                   # (one to take in: adopt)

    def test_a_whole_home_is_its_own_only_instance_as_before(self):
        whole = os.path.join(self.tmp.name, "w")
        os.makedirs(whole)
        homes.point_at(whole)
        agents.add(agent("w-1"))
        iw = instances.register(whole)
        self.assertEqual(agents.instance_of("w-1"), iw)
        self.assertTrue(agents.mine("w-1"))
        self.assertEqual([r["id"] for r in instances.every()], [iw])


class HoldTest(Split):
    def test_another_instances_agent_is_refused_and_no_runner_made(self):
        from galaxia.agents.execution.runtime.registry import Sessions
        self.at(self.a)
        agents.add(agent("of-a"))
        self.at(self.b)
        registry = Sessions()
        with self.assertRaises(SessionError) as got:
            registry._runner("of-a")
        said = str(got.exception)
        self.assertIn("of-a", said)
        self.assertIn("another Galaxia instance of this server", said)
        self.assertIn(f"a, at {self.a}", said)
        self.assertNotIn("of-a", registry.runners)
        with self.assertRaises(SessionError):
            registry.terminal("of-a")                                              # (the page's commands: refused)
        with self.assertRaises(SessionError):
            registry.send("of-a", "hello")
        self.assertNotIn("of-a", registry.runners)

    def test_what_a_start_finds_left_running_is_stopped_only_where_it_was_its_own(self):
        self.at(self.a)
        agents.add(agent("of-a", RunPhase.TERMINAL))
        self.at(self.b)
        agents.add(agent("of-b", RunPhase.TERMINAL))
        stopped, known = agents.left_running([])                                   # B's start, holding nothing
        self.assertEqual(stopped, ["of-b"])
        self.assertEqual(agents.get("of-a").status, RunPhase.TERMINAL)             # A's: A's to say
        self.assertEqual(known, {"of-a", "of-b"})


if __name__ == "__main__":
    unittest.main()
