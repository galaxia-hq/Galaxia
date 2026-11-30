"""The platform's folders a group's actors are kept in (application_layer/server/folders/in_groups.py) -- made, named,
moved, deleted, closed and reopened, found by path -- kept where they were (kept.py: here, a database per group, the agent
layer's database's tables)."""

import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.server import saved  # noqa: E402
from application_layer.server.folders import in_groups as folders, kept  # noqa: E402
from galaxia.agents.api import Refused  # noqa: E402
from galaxia.agents.store import home as platform_home  # noqa: E402


class FoldersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.was = platform_home.point_at(self.tmp.name)

    def tearDown(self):
        platform_home.point_at(self.was)
        self.tmp.cleanup()

    def names(self, gatherer="g"):
        """{path: [the channels in it]} of the gatherer, every folder's."""
        tree = folders.of(gatherer)
        out = {folders.path(tree, f["id"]): [] for f in tree["folders"]}
        for c, fid in sorted(tree["filed"].items()):
            out[folders.path(tree, fid)].append(c)
        return out

    def test_nothing_kept_is_nothing(self):
        self.assertEqual((folders.stored(), folders.of("g")), ({}, {"folders": [], "filed": {}}))

    def test_folders_in_folders_found_by_path_whatever_its_case(self):
        harnesses = folders.make("g", " Harnesses ")
        codex = folders.make("g", "Codex", harnesses)
        self.assertEqual(folders.find("g", "harnesses/CODEX"), codex)
        self.assertEqual(folders.find("g", "/Harnesses/Codex/"), codex)
        for top in ("", "/", "top", "TOP"):
            self.assertIsNone(folders.find("g", top))
        with self.assertRaisesRegex(folders.FolderError, 'no folder "Harnesses/Gemini" in g'):
            folders.find("g", "Harnesses/Gemini")
        gemini = folders.find_or_make("g", "harnesses/Gemini/Live")          # the folders not there made
        self.assertEqual(folders.path(folders.of("g"), gemini), "Harnesses/Gemini/Live")
        self.assertEqual(folders.find_or_make("g", "Harnesses/Codex"), codex)   # there already: itself
        self.assertEqual(folders.of("h"), {"folders": [], "filed": {}})        # another gatherer's: none of them
        self.assertEqual(folders.make("h", "Codex"), folders.find("h", "Codex"))

    def test_names_are_one_of_their_kind_beside_one_another(self):
        a = folders.make("g", "Paper")
        folders.make("g", "Notes", a)
        with self.assertRaisesRegex(folders.FolderError, 'a folder named "Paper" is already there'):
            folders.make("g", "PAPER")
        folders.make("g", "Notes")                                            # the same name elsewhere: fine
        with self.assertRaisesRegex(folders.FolderError, "needs a name"):
            folders.make("g", "  ")
        with self.assertRaisesRegex(folders.FolderError, "can't contain"):
            folders.make("g", "a/b")
        with self.assertRaisesRegex(folders.FolderError, "which gatherer"):
            folders.make("", "x")
        folders.rename("g", a, "paper")                                       # its own case: fine
        with self.assertRaisesRegex(folders.FolderError, 'a folder named "Notes" is already there'):
            folders.rename("g", a, "notes")
        self.assertEqual(sorted(self.names()), ["Notes", "paper", "paper/Notes"])

    def test_actors_filed_moved_and_out_again(self):
        a, b = folders.make("g", "A"), folders.make("g", "B")
        folders.file("g", ["c1", "c2", "c1", " "], a)
        self.assertEqual(self.names(), {"A": ["c1", "c2"], "B": []})
        folders.file("g", ["c2"], b)
        folders.file("g", ["c1"], None)                                       # at the top: no folder
        self.assertEqual(self.names(), {"A": [], "B": ["c2"]})
        with self.assertRaisesRegex(folders.FolderError, "which actors"):
            folders.file("g", [""], a)
        with self.assertRaisesRegex(folders.FolderError, f"no folder {a} in h"):
            folders.file("h", ["x"], a)                                       # another gatherer's folder

    def test_a_folder_moves_with_all_in_it_but_never_into_itself(self):
        a = folders.make("g", "A")
        b = folders.make("g", "B", a)
        c = folders.make("g", "C")
        folders.file("g", ["x"], b)
        folders.move("g", a, c)
        self.assertEqual(self.names(), {"C": [], "C/A": [], "C/A/B": ["x"]})
        for into in (a, b):
            with self.assertRaisesRegex(folders.FolderError, "can't go in itself"):
                folders.move("g", a, into)
        folders.make("g", "A")
        with self.assertRaisesRegex(folders.FolderError, 'a folder named "A" is already there'):
            folders.move("g", a, None)

    def test_a_deleted_folders_actors_and_folders_move_up_a_level(self):
        a = folders.make("g", "A")
        b = folders.make("g", "B", a)
        folders.make("g", "B")                                                # B at the top too: the moved one renamed
        folders.file("g", ["in-a"], a)
        folders.file("g", ["in-b"], b)
        folders.delete("g", a)
        self.assertEqual(self.names(), {"B": [], "B 2": ["in-b"]})
        self.assertNotIn("in-a", folders.of("g")["filed"])                     # at the top now
        top = folders.make("g", "T")
        inner = folders.make("g", "I", top)
        folders.file("g", ["deep"], inner)
        folders.delete("g", inner)
        self.assertEqual(self.names()["T"], ["deep"])                          # in the folder it was in
        with self.assertRaisesRegex(folders.FolderError, "no folder"):
            folders.delete("g", 9999)

    def test_a_folder_closed_with_the_folders_in_it_and_reopened(self):
        a = folders.make("g", "A")
        b = folders.make("g", "B", a)
        c = folders.make("g", "C")
        self.assertEqual(sorted(folders.mark("g", a, True)), sorted([a, b]))
        closed = {f["name"]: f["closed"] for f in folders.of("g")["folders"]}
        self.assertTrue(closed["A"] and closed["A"] == closed["B"])               # at once, with what is in it
        self.assertIsNone(closed["C"])
        folders.reopen("g", a)
        self.assertEqual({f["closed"] for f in folders.of("g")["folders"]}, {None})
        with self.assertRaisesRegex(folders.FolderError, "no folder"):
            folders.reopen("g", 9999)
        self.assertIsNotNone(c)

    def test_putting_something_in_a_closed_folder_reopens_it_and_the_closed_folders_it_is_in(self):
        a = folders.make("g", "A")
        b = folders.make("g", "B", a)
        other = folders.make("g", "Other")
        shut = lambda: {f["name"] for f in folders.of("g")["folders"] if f["closed"]}   # noqa: E731
        for put in (lambda: folders.file("g", ["c1"], b), lambda: folders.move("g", other, b),
                    lambda: folders.make("g", "New", b)):
            folders.mark("g", a, True)
            folders.mark("g", other, False)
            put()
            self.assertEqual(shut(), set())
        folders.mark("g", a, True)
        folders.file("g", ["c1"], None)                                           # taken out to the top: nothing opens
        folders.move("g", other, None)                                            # nor does it, closed with A
        self.assertEqual(shut(), {"A", "B", "New", "Other"})
        folders.delete("g", a)                                                    # what was in it, up: closed still
        self.assertEqual(shut(), {"B", "New", "Other"})

    def test_a_table_from_before_closed_is_given_it_every_folder_open(self):
        os.makedirs(os.path.dirname(kept.agents_database()))  # where they were kept: the agent layer's database
        conn = sqlite3.connect(kept.agents_database())
        conn.executescript("""
            CREATE TABLE folders (id INTEGER PRIMARY KEY AUTOINCREMENT, gatherer TEXT NOT NULL, parent INTEGER,
                                  name TEXT NOT NULL, at TEXT NOT NULL);
            CREATE TABLE filed (gatherer TEXT NOT NULL, channel TEXT NOT NULL, folder INTEGER NOT NULL, at TEXT NOT NULL,
                                PRIMARY KEY (gatherer, channel));
            INSERT INTO folders (gatherer, parent, name, at) VALUES ('g', NULL, 'Old', '2026-11-01T00:00:00+00:00');
        """)
        conn.close()
        self.assertEqual(folders.of("g")["folders"], [{"id": 1, "parent": None, "name": "Old", "closed": None}])
        folders.mark("g", 1, True)                                                # a change gives it the column
        self.assertTrue(folders.of("g")["folders"][0]["closed"])

    def test_closing_a_folder_closes_every_actor_in_it_takes_their_bookmarks_off_and_ends_its_terminals(self):
        a = folders.make("g", "A")
        b = folders.make("g", "B", a)
        elsewhere = folders.make("g", "Elsewhere")
        folders.file("g", ["running", "kept", "never", "outside", "done", "gone", "ran"], a)
        folders.file("g", ["codex-sid", "term"], b)
        folders.file("g", ["away"], elsewhere)
        for c in ("done", "gone", "running", "away"):
            saved.choose("g", c, True)

        class Started:                                                            # AgentAPI, as close uses it
            def __init__(self):
                self.did = []

            def stop(self, sid):
                self.did.append(("stop", sid))
                if sid == "running":
                    return {}
                if sid == "kept":
                    raise Refused("the platform has no process open for this session")
                return {}

            def discard(self, sid):
                self.did.append(("discard", sid))

        def actor(channel, status, **session):
            return {"channel": channel, "status": status, "events": 3, "reads": 2,
                    "session": {"session_id": channel, **session} if session is not None else None}
        home = {"gatherers": [{"name": "g", "agents": [
            actor("running", "running", pid=11),
            actor("kept", "idle", kept=1.0),
            {"channel": "never", "status": "idle", "events": 0, "reads": 0, "session": {"session_id": "never"}},
            {"channel": "outside", "status": "idle", "session": None},
            actor("ran", "idle", turns=1, ended=1.0),                            # its process gone, listed Idle
            actor("done", "closed"),
            actor("thread-1", "running", terminal=True, started_as="codex-sid"),
            actor("away", "running", pid=12),
            {"channel": "crew", "status": "running", "role": "coordinator", "session": {"session_id": "crew", "pid": 13}},
        ]}]}
        started = Started()
        left = folders.close("g", a, started, home, saved, {"crew": "folder:999"})   # the bookmarks: saved.py's
        self.assertEqual(started.did, [("stop", "running"), ("stop", "kept"), ("discard", "never"), ("stop", "ran"),
                                       ("stop", "thread-1")])
        self.assertEqual(left, [{"channel": "kept", "why": "the platform has no process open for this session"},
                                {"channel": "outside", "why": "the platform isn't running it"}])
        self.assertEqual(sorted(saved.stored()["g"]), ["away"])                   # in it -- "gone" too, not in the home
        self.assertEqual({f["name"] for f in folders.of("g")["folders"] if f["closed"]}, {"A", "B"})
        with self.assertRaisesRegex(folders.FolderError, "no folder"):
            folders.close("g", 9999, started, home, saved, {})
        with self.assertRaisesRegex(folders.FolderError, "no folder 'x'"):
            folders.close("g", "x", started, home, saved, {})


if __name__ == "__main__":
    unittest.main()


class FollowTest(unittest.TestCase):
    """Two `follow`s at once (a folder change's and the platform start's): the scopes of the later tree read stay --
    never an older read's set after a newer one's, which `_known` would keep until the scope changed again."""

    def test_the_later_tree_s_scope_is_the_one_left_set(self):
        import threading
        from unittest import mock
        from application_layer.server.folders import coordinators
        from galaxia.agents.api import COORDINATOR, Scope

        inside, done = threading.Event(), threading.Event()
        set_ = []

        class Agents:
            def sessions(self):
                return [{"session_id": "k", "role": COORDINATOR, "gatherer": "a", "created_at": "1"}]

            def scopes(self):
                return {}

            def set_scope(self, c, scope):
                if scope.label == "older":                   # the first read's: held until the second has set its own
                    inside.set()
                    done.wait(1.0)
                set_.append(scope.label)
                if scope.label == "newer":
                    done.set()

        class Read:
            def __init__(self, label):
                self.label = label

            def scope(self, node, nodes, member, mine=None):
                return Scope(groups=["a"], label=self.label)

            def path(self, node):
                return [node]

        reads = iter([Read("older"), Read("newer")])
        agents = Agents()
        with mock.patch.object(coordinators, "tree", lambda a: next(reads)), \
                mock.patch.object(coordinators.kept, "overs", lambda: {}), \
                mock.patch.object(coordinators.kept, "agents_database", lambda: "/no/such/agent.db"):
            first = threading.Thread(target=coordinators.follow, args=(agents,))
            first.start()
            self.assertTrue(inside.wait(5.0))
            second = threading.Thread(target=coordinators.follow, args=(agents,))
            second.start()
            first.join(10.0)
            second.join(10.0)
        self.assertEqual(set_, ["older", "newer"])            # one after the other: the newer read's left set
