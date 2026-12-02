"""The browser tests' home (web_home.py) still builds, and its merged form (--merged) too: a change to how ag stores a
session, or merges a home, or to what the platform reads of it, shows here first, before the browser tests
(frontend/compositor/e2e/) fail on a page with nothing in it."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import web_home  # noqa: E402
from galaxia.agents.context import building as ag_home  # noqa: E402
from galaxia.agents.context.store import paths  # noqa: E402
from application_layer.server.folders import in_groups as folders  # noqa: E402
from galaxia.agents.knowledge.agents import home as view_home
from galaxia.core import home as platform_home  # noqa: E402


class WebHomeTest(unittest.TestCase):
    def setUp(self):
        self.saved = paths.TRACE_DIR, paths.HOME, platform_home.GALAXIA
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        paths.TRACE_DIR, paths.HOME = self.saved[:2]
        platform_home.point_at(self.saved[2])
        ag_home._HOMES.clear()
        self.tmp.cleanup()

    def test_each_actor_is_stored_at_the_fixed_time_its_turn_over(self):
        web_home.build(os.path.join(self.tmp.name, "home"))
        g, = view_home.home([])["gatherers"]
        self.assertEqual(g["name"], web_home.GATHERER)
        agents = {a["channel"]: a for a in g["agents"]}
        self.assertEqual(set(agents), {c for c, *_ in web_home.ACTORS})
        for channel, harness, *_ in web_home.ACTORS:
            a = agents[channel]
            with self.subTest(harness=harness):
                self.assertEqual(a["harness"], harness)
                self.assertEqual(a["status"], "idle")
                self.assertGreater(a["events"], 20)
                self.assertTrue(web_home.AT <= a["last"] < web_home.AT + 600, a["last"])
        claude = agents[web_home.ACTORS[0][0]]
        self.assertEqual(claude["name"]["text"], "Parser fixes")
        self.assertTrue(claude["recap"]["text"].startswith("Fixed the CSV parser"))

    def test_merged_the_home_is_one_database_with_a_second_group_of_its_own_actors(self):
        # (--merged): lab's actors stored beside demo's, then ag's own merge -- each group listing its own actors, lab's
        # Codex actor in its folder, the home one database (what lets actors move between groups)
        web_home.build(os.path.join(self.tmp.name, "home"))
        with contextlib.redirect_stdout(io.StringIO()):               # (ag home merge's word on what it copies)
            web_home.merge_lab()
        self.assertTrue(paths.merged())
        h = view_home.home([])
        self.assertTrue(h["merged"])
        listed = {g["name"]: {a["channel"]: a for a in g["agents"]} for g in h["gatherers"]}
        self.assertEqual({g: set(a) for g, a in listed.items()},
                         {web_home.GATHERER: {c for c, *_ in web_home.ACTORS},
                          web_home.LAB: {c for c, *_ in web_home.LAB_ACTORS}})
        for channel, harness, _, name, _ in web_home.LAB_ACTORS:
            a = listed[web_home.LAB][channel]
            with self.subTest(harness=harness):
                self.assertEqual((a["harness"], a["name"]["text"]), (harness, name))
                self.assertGreater(a["events"], 20)
        tree = folders.of(web_home.LAB)
        reviews, = tree["folders"]
        self.assertEqual(reviews["name"], web_home.LAB_FOLDER)
        self.assertEqual(tree["filed"], {web_home.LAB_ACTORS[1][0]: reviews["id"]})


if __name__ == "__main__":
    unittest.main()
