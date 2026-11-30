"""Organization through AgentAPI (galaxia/agents/api/local/organization.py): groups made, moved, merged and split, the
folders in a group and the folders of groups -- each done with today's groups.py, folders.py, gatherer_folders.py and
group_admin.py -- and the routes of api/home.py, which call them, answering as they did before."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ag.ag_harness.store import paths  # noqa: E402
from application_layer.server import application_side, saved, server, task_links, tasks, titles  # noqa: E402
from application_layer.server.apps import organize  # noqa: E402
from galaxia.agents.coordination import folders, gatherer_folders, group_admin, groups  # noqa: E402
from galaxia.agents.log import data  # noqa: E402
from galaxia.agents.runtime import sessions  # noqa: E402
from galaxia.agents.state import live  # noqa: E402
from galaxia.agents.store import home as platform_home  # noqa: E402
from galaxia.agents.api import Invalid, Refused  # noqa: E402
from galaxia.agents.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.api.local.testing import version as agent_version  # noqa: E402
# test_platform_groups.GroupsTest's home -- groups a (c1, c3) and b (c2) in the home's one database -- borrowed by its
# methods: the class itself is not named in this module, so its own tests run in theirs only
import test_platform_groups  # noqa: E402
import socket_mode  # noqa: E402


class FoldersCallsTest(unittest.TestCase):
    """The folders calls on a home of the test's own, its folders in agent.db (a database per group): LocalAgentAPI
    over a real hub, so a command's version is the count of what it rang."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(platform_home.point_at, platform_home.point_at(tmp.name))   # Galaxia's home; ag's its ag/
        top = platform_home.HOME
        for module, name, value in ((paths, "AG_HOME", top), (paths, "TRACE_DIR", os.path.join(top, "gatherers"))):
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, value)
        self.hub = live.Hub()
        self.started = mock.Mock()
        self.api = LocalAgentAPI(AgentParts(sessions=self.started, hub=self.hub,
                                            application=application_side.ApplicationSide()))

    def rung(self, call, times=1):
        """`call()`'s answer, checked to have rung every page's list `times` times."""
        before = self.hub.version
        got = call()
        self.assertEqual(self.hub.version, before + times)
        return got

    def refused(self, call, why="", kind=Refused):
        """`call()` refused as `kind`, saying `why`, and nothing rung."""
        before = self.hub.version
        with self.assertRaisesRegex(kind, why):
            call()
        self.assertEqual(self.hub.version, before)

    def test_a_folder_in_a_group_made_named_moved_and_deleted(self):
        paper = self.rung(lambda: self.api.make_folder("group:g", "  Paper   revisions ", group="g"))
        figures = self.api.make_folder(f"folder:{paper}", "Figures", group="g")
        self.assertEqual(folders.of("g")["folders"],
                         [{"id": figures, "parent": paper, "name": "Figures", "closed": None},
                          {"id": paper, "parent": None, "name": "Paper revisions", "closed": None}])
        self.assertEqual(self.rung(lambda: self.api.rename_folder(f"folder:{figures}", "Plots", group="g")),
                         self.hub.version)
        self.assertEqual(folders.path(folders.of("g"), figures), "Paper revisions/Plots")
        self.rung(lambda: self.api.move_folder(f"folder:{figures}", "group:g", group="g"))      # at the group's top
        self.assertEqual(folders.path(folders.of("g"), figures), "Plots")
        self.api.move_folder(f"folder:{paper}", f"folder:{figures}", group="g")
        self.assertEqual(folders.path(folders.of("g"), paper), "Plots/Paper revisions")
        self.assertEqual(self.rung(lambda: self.api.delete_folder(f"folder:{figures}", group="g")), self.hub.version)
        self.assertEqual(folders.of("g")["folders"], [{"id": paper, "parent": None, "name": "Paper revisions",
                                                       "closed": None}])          # what was in it: up a level
        self.assertEqual(self.api.folders_in_groups(), folders.stored())

    def test_today_s_refusals_are_refused_and_ring_nothing(self):
        paper = self.api.make_folder("group:g", "Paper", group="g")
        for call, why in ((lambda: self.api.make_folder("group:g", "paper", group="g"),
                           'a folder named "Paper" is already there'),
                          (lambda: self.api.make_folder("group:g", "a/b", group="g"), "can't contain"),
                          (lambda: self.api.make_folder("group:", "x"), "which gatherer"),
                          (lambda: self.api.rename_folder(f"folder:{paper}", "x", group="h"), f"no folder {paper} in h"),
                          (lambda: self.api.reopen_folder("folder:x", group="g"), "no folder 'x'"),
                          (lambda: self.api.move_folder(f"folder:{paper}", f"folder:{paper}", group="g"),
                           "can't go in itself"),
                          (lambda: self.api.file([], None, group="g"), "which actors"),
                          (lambda: self.api.delete_folder("folder:9999", group="g"), "no folder 9999 in g")):
            with self.subTest(why):
                self.refused(call, why)
        self.assertEqual([f["name"] for f in folders.of("g")["folders"]], ["Paper"])

    def test_a_node_a_call_does_not_take_is_invalid(self):
        paper = self.api.make_folder("group:g", "Paper", group="g")
        work = self.api.make_folder("all", "Work")
        for call in (lambda: self.api.make_folder("agent:c1", "x"),
                     lambda: self.api.make_folder("group:h", "x", group="g"),               # a folder of g's, in h?
                     lambda: self.api.rename_folder("group:g", "x"),
                     lambda: self.api.move_folder(f"folder:{paper}", "all", group="g"),
                     lambda: self.api.move_folder(f"groups:{work}", "group:g"),
                     lambda: self.api.close_folder(f"groups:{work}"),
                     lambda: self.api.file(["c1"], f"groups:{work}"),
                     lambda: self.api.file([], f"folder:{paper}", group="g", groups=["g"])):
            with self.subTest():
                self.refused(call, kind=Invalid)

    def test_agents_and_apps_filed_in_a_folder_of_their_group_and_at_its_top(self):
        paper = self.api.make_folder("group:g", "Paper", group="g")
        self.assertEqual(self.rung(lambda: self.api.file(["c1", "app:b1"], f"folder:{paper}", group="g")),
                         self.hub.version)
        self.assertEqual(folders.of("g")["filed"], {"c1": paper, "app:b1": paper})
        self.api.file(["c1"], None, group="g")
        self.api.file(["app:b1"], "group:g")                                    # its top, by its node
        self.assertEqual(folders.of("g")["filed"], {})

    def test_a_folder_closed_closes_what_the_home_has_in_it_until_reopened(self):
        paper = self.api.make_folder("group:g", "Paper", group="g")
        self.api.file(["c1", "c2"], f"folder:{paper}", group="g")
        saved.choose("g", "c1", True)
        self.started.list.return_value = rows = [{"session_id": "c1"}]
        home = {"gatherers": [{"name": "g", "agents": [
            {"channel": "c1", "status": "running", "session": {"session_id": "c1", "terminal": True}},
            {"channel": "c2", "status": "idle", "session": None}]}]}               # not the platform's
        with mock.patch.object(data, "home", return_value=home) as read:
            left = self.rung(lambda: self.api.close_folder(f"folder:{paper}", group="g"))
        read.assert_called_once_with(rows, None)                               # read afresh: its sessions, its records
        self.started.stop.assert_called_once_with("c1")
        self.assertEqual(left, [{"channel": "c2", "why": "the platform isn't running it"}])
        self.assertEqual(saved.stored(), {})                                    # its bookmark off
        self.assertIsNotNone(folders.of("g")["folders"][0]["closed"])
        self.assertEqual(self.rung(lambda: self.api.reopen_folder(f"folder:{paper}", group="g")), self.hub.version)
        self.assertIsNone(folders.of("g")["folders"][0]["closed"])
        with mock.patch.object(data, "home", return_value=home):
            self.refused(lambda: self.api.close_folder("folder:9999", group="g"), "no folder 9999 in g")

    def test_folders_of_groups_and_the_groups_in_them(self):
        work = self.rung(lambda: self.api.make_folder("all", " Work "))
        old = self.api.make_folder(f"groups:{work}", "Old")
        self.assertEqual(self.rung(lambda: self.api.file([], f"groups:{old}", groups=["g", "h"])), self.hub.version)
        self.assertEqual(gatherer_folders.stored()["filed"], {"g": old, "h": old})
        self.api.file([], "all", groups=["h"])                                  # at the list's top again
        self.api.rename_folder(f"groups:{old}", "Earlier")
        with self.assertRaisesRegex(Refused, '"Work" can\'t go in itself'):
            self.api.move_folder(f"groups:{work}", f"groups:{old}")
        self.api.move_folder(f"groups:{old}", "all")
        self.assertEqual(self.api.folders_of_groups(), {"folders": [{"id": old, "parent": None, "name": "Earlier"},
                                                                    {"id": work, "parent": None, "name": "Work"}],
                                                        "filed": {"g": old}})
        self.api.delete_folder(f"groups:{old}")                                 # its group: at the top
        self.assertEqual(self.api.folders_of_groups(), gatherer_folders.stored())
        self.assertEqual(gatherer_folders.stored(), {"folders": [{"id": work, "parent": None, "name": "Work"}],
                                                     "filed": {}})
        for call, why in ((lambda: self.api.make_folder("all", "work"), 'a folder named "Work" is already there'),
                          (lambda: self.api.file([], "all"), "which gatherers"),
                          (lambda: self.api.delete_folder("groups:9999"), "no folder 9999")):
            with self.subTest(why):
                self.refused(call, why)


class GroupsCallsTest(unittest.TestCase):
    """The groups calls in the home's one database, its records put in by ag here (test_platform_groups.py's home)."""

    merged_home = test_platform_groups.GroupsTest
    home_set_up, insert, members, made, events = (merged_home.setUp, merged_home.insert, merged_home.members,
                                                   merged_home.made, merged_home.events)

    def setUp(self):
        self.home_set_up()
        self.hub = live.Hub()
        self.api = LocalAgentAPI(AgentParts(sessions=mock.Mock(), hub=self.hub, application=self.groups.application))

    def making(self):
        """`ag new`, as it makes a group here (its config)."""
        return mock.patch.object(sessions, "new_gatherer", side_effect=self.made)

    rung, refused = FoldersCallsTest.rung, FoldersCallsTest.refused

    def test_a_group_made_by_its_name_or_named_after_a_title(self):
        with self.making():
            self.assertEqual(self.rung(lambda: self.api.make_group("fresh"), 0), {"group": "fresh", "title": "fresh"})
            shelf = gatherer_folders.make("Shelf")
            made = self.rung(lambda: self.api.make_group("  Paper   figures ", as_title=True, under=f"groups:{shelf}"))
            self.assertEqual(made, {"group": "Paper_figures", "title": "Paper figures"})
            self.assertEqual(self.api.make_group("b", as_title=True), {"group": "b_2", "title": "b"})
        self.assertEqual(titles.stored(), {"Paper_figures": "Paper figures", "b_2": "b"})
        self.assertEqual(gatherer_folders.stored()["filed"], {"Paper_figures": shelf})
        self.assertIn("fresh", data.gatherer_names())
        for call, why in ((lambda: self.api.make_group("a"), "there is a gatherer a already"),
                          (lambda: self.api.make_group("a b"), "a gatherer name can only contain"),
                          (lambda: self.api.make_group("a/b", as_title=True), "can't contain"),
                          (lambda: self.api.make_group("x", as_title=True, under="groups:999"), "no folder of groups 999")):
            with self.subTest(why):
                self.refused(call, why)
        for call in (lambda: self.api.make_group("x", under=f"groups:{shelf}"),
                     lambda: self.api.make_group("x", as_title=True, under="folder:1")):
            with self.subTest():
                self.refused(call, kind=Invalid)

    def test_agents_moved_to_another_group_with_their_folder_the_plan_first(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c3"], work)
        inbox = folders.make("b", "Inbox")
        plan = self.rung(lambda: self.api.move_plan(["c1"], "b", source="a"), 0)
        self.assertEqual(plan, self.groups.plan("a", "b", ["c1"]))
        self.assertEqual((plan["actors"], plan["after"]), (["c1"], {"a": 1, "b": 2}))
        moved = self.rung(lambda: self.api.move(["c1"], "b", source="a", to_folder=f"folder:{inbox}"))
        self.assertEqual(moved, {"actors": ["c1"], "apps": [], "joined": {}, "from": "a", "to": "b"})
        self.assertEqual((self.members("a"), self.members("b"), folders.of("b")["filed"]),
                         (["c3"], ["c1", "c2"], {"c1": inbox}))
        self.assertEqual(self.api.move([], "b", source="a", folder=f"folder:{work}")["actors"], ["c3"])
        self.assertEqual({f["name"]: f["parent"] for f in folders.of("b")["folders"]}, {"Inbox": None, "Work": None})
        self.refused(lambda: self.api.move(["c1"], "b", source="b"), "already in b")
        for call in (lambda: self.api.move(["c1"], "a"), lambda: self.api.move_plan(["c1"], "a"),
                     lambda: self.api.move(["c1"], "a", source="b", to_folder=f"groups:{work}")):
            with self.subTest():
                self.refused(call, kind=Invalid)

    def test_a_group_placed_in_another_s_folder_then_merged_back_into_it(self):
        work = folders.make("a", "Work")
        placed = self.rung(lambda: self.api.place_group("b", "a", to_folder=f"folder:{work}"))
        self.assertEqual(placed, {"group": "b", "in": "a", "folder": work})
        self.assertEqual(self.api.places(), groups.places())
        self.assertEqual(self.api.places(), {"b": {"in": "a", "folder": work}})
        self.refused(lambda: self.api.merge_groups("b", None, to_folder=f"folder:{work}"), kind=Invalid)
        merged = self.rung(lambda: self.api.merge_groups("b", None))            # back into the group it is placed in
        self.assertEqual((merged["group"], merged["actors"], self.members("a")), ("a", ["c2"], ["c1", "c2", "c3"]))
        self.assertEqual(next(f["parent"] for f in folders.of("a")["folders"] if f["id"] == merged["folder"]), work)
        self.assertEqual(self.api.places(), {})
        self.refused(lambda: self.api.merge_groups("a", None), "isn't in another group's folder")

    def test_a_group_merged_into_another_s_folder_the_plan_first(self):
        inbox = folders.make("b", "Inbox")
        plan = self.rung(lambda: self.api.merge_plan("a", "b", to_folder=f"folder:{inbox}"), 0)
        self.assertEqual(plan, self.groups.merge_plan("a", "b", inbox))
        self.assertEqual((plan["folder"], plan["actors"]), ("a", 2))
        merged = self.rung(lambda: self.api.merge_groups("a", "b", to_folder=f"folder:{inbox}"))
        self.assertEqual((merged["group"], merged["name"], merged["actors"]), ("b", "a", ["c1", "c3"]))
        self.assertEqual(next(f["parent"] for f in folders.of("b")["folders"] if f["id"] == merged["folder"]), inbox)
        self.assertEqual((data.gatherer_names(), self.members("b")), (["b"], ["c1", "c2", "c3"]))
        self.refused(lambda: self.api.merge_groups("b", "nope"), "no group 'nope'")

    def test_a_group_of_its_own_made_of_a_folder_or_of_one_agent(self):
        work = folders.make("a", "Work")
        figures = folders.make("a", "Figures", work)
        folders.file("a", ["c3"], figures)
        with self.making():
            made = self.rung(lambda: self.api.split_group("a", [], None, folder=f"folder:{figures}", here=True))
        self.assertEqual((made["group"], made["actors"], made["in"], made["folder"]), ("Figures", ["c3"], "a", work))
        self.assertEqual(self.api.places(), {"Figures": {"in": "a", "folder": work}})                    # where it was
        with self.making():
            made = self.api.split_group("a", [], None, folder=f"folder:{work}")
        self.assertEqual(made, {"group": "Work", "actors": [], "apps": [], "from": "a"})
        alone = self.rung(lambda: self.api.split_group("a", ["c1"], None))
        self.assertEqual(alone, {"group": "self:c1", "actors": ["c1"], "apps": [], "from": "a", "in": None,
                                 "folder": None})
        self.assertEqual((self.members("a"), self.members("self:c1")), ([], ["c1"]))
        self.refused(lambda: self.api.split_group("a", ["zz"], None), "a has no actor zz")
        for call in (lambda: self.api.split_group("a", ["c1"], "mine"),
                     lambda: self.api.split_group("a", ["c1"], None, folder=f"folder:{work}"),
                     lambda: self.api.split_group("a", [], None),
                     lambda: self.api.split_group("a", ["c1", "c3"], None)):
            with self.subTest():
                self.refused(call, kind=Invalid)

    def test_a_group_put_in_a_folder_of_groups_leaves_another_group_s_folder(self):
        shelf = gatherer_folders.make("Shelf")
        self.api.place_group("b", "a")
        self.api.file([], f"groups:{shelf}", groups=["b"])
        self.assertEqual((self.api.places(), gatherer_folders.stored()["filed"]), ({}, {"b": shelf}))

    def test_ag_groups_said_and_rung_once_done(self):
        listed = self.rung(lambda: self.api.groups_op({"op": "list"}), 0)
        self.assertEqual((listed["said"][0], listed["done"]), ("Groups: each shares context within itself only.", False))
        self.assertEqual(listed, group_admin.manage({"op": "list"}, self.groups.application))
        self.assertTrue(self.rung(lambda: self.api.groups_op({"op": "rename", "group": "a", "title": "Lab"}))["done"])
        self.assertEqual(titles.stored(), {"a": "Lab"})
        self.refused(lambda: self.api.groups_op({"op": "nope"}), "no command 'nope'")


class RoutesTest(unittest.TestCase):
    """api/home.py's routes through a platform served on that home: each answers as it did, from AgentAPI."""

    merged_home = test_platform_groups.GroupsTest
    home_set_up, insert, made = merged_home.setUp, merged_home.insert, merged_home.made

    def setUp(self):
        self.home_set_up()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        quiet = mock.patch.object(task_links, "RING", lambda *args, **kwargs: None)   # the app host's own rings, as
        quiet.start()                                   # it first reads a group's records: not a route's, not counted
        self.addCleanup(quiet.stop)

    def post(self, path, body, rings=1):
        """(status, answer) of the POST, checked to have rung every page's list `rings` times (None: not counted) --
        none for a refusal."""
        self.assertTrue(self.httpd.agent_changes.caught_up(agent_version(self.httpd.agent_api)))
        before = self.httpd.hub.version
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                got = r.status, json.load(r)
        except urllib.error.HTTPError as exc:
            got = exc.code, json.load(exc)
        if rings is not None:                           # the agent layer's rings reach the server's hub as they come
            self.assertTrue(self.httpd.agent_changes.caught_up(agent_version(self.httpd.agent_api)))
            self.assertEqual(self.httpd.hub.version - before, rings if got[0] == 200 else 0, (path, body))
        return got

    def change(self, body, rings=1):
        """(status, answer) of a change of groups as the system tier's groups.* calls make it (apps/organize.py's
        `group_change`: its route went with the page's list), a mistake answered as a route answers one (400, {error})
        -- checked to have rung every page's list `rings` times, as post's are."""
        self.assertTrue(self.httpd.agent_changes.caught_up(agent_version(self.httpd.agent_api)))
        before = self.httpd.hub.version
        try:
            got = 200, json.loads(json.dumps(organize.group_change(self.httpd.agent_api, body)))
        except (ValueError, Invalid, Refused) as exc:
            got = 400, {"error": str(exc)}
        if rings is not None:
            self.assertTrue(self.httpd.agent_changes.caught_up(agent_version(self.httpd.agent_api)))
            self.assertEqual(self.httpd.hub.version - before, rings if got[0] == 200 else 0, body)
        return got

    @socket_mode.in_process("actions.insert, faked to run in this process (GroupsTest's)")
    def test_groups_moved_placed_split_and_merged(self):
        work, inbox = folders.make("a", "Work"), folders.make("b", "Inbox")
        folders.file("a", ["c3"], work)
        code, plan = self.change({"gatherer": "a", "to": "b", "channels": ["c1"], "do": "plan"}, rings=0)
        self.assertEqual((code, plan), (200, self.groups.plan("a", "b", ["c1"])))
        code, got = self.change({"gatherer": "a", "to": "b", "channels": ["c1"], "into": inbox, "do": "move"})
        self.assertEqual((code, got), (200, {"moved": {"actors": ["c1"], "apps": [], "joined": {}, "from": "a", "to": "b"},
                                             "folders": folders.stored(), "tasks": tasks.stored()}))
        self.assertEqual(got["folders"]["b"]["filed"], {"c1": inbox})
        code, got = self.change({"gatherer": "b", "channel": "c1", "here": True, "do": "alone"})
        self.assertEqual((code, list(got), got["alone"]["group"], got["alone"]["folder"]),
                         (200, ["alone", "folders", "tasks", "places"], "self:c1", inbox))
        self.assertEqual(got["places"], {"self:c1": {"in": "b", "folder": inbox}})
        code, got = self.change({"gatherer": "b", "to": "a", "into": work, "do": "place"})
        self.assertEqual((code, got), (200, {"placed": {"group": "b", "in": "a", "folder": work},
                                             "places": groups.places(), "gatherer_folders": gatherer_folders.stored()}))
        code, got = self.change({"gatherer": "b", "do": "above"})
        self.assertEqual((code, list(got), got["merged"]["group"]), (200, ["merged", "folders", "tasks", "places"], "a"))
        self.assertEqual(got["places"], groups.places())
        with mock.patch.object(sessions, "new_gatherer", side_effect=self.made):
            code, got = self.change({"gatherer": "a", "folder": work, "do": "own"})
            self.assertEqual((code, list(got), got["own"]["group"], got["own"]["in"]),
                             (200, ["own", "folders", "tasks", "titles", "places"], "Work", "a"))
            figures = folders.make("Work", "Figures")
            code, got = self.change({"gatherer": "Work", "folder": figures, "do": "split"})
            self.assertEqual((code, got["split"], list(got)), (200, {"group": "Figures", "actors": [], "apps": [],
                                                                     "from": "Work"},
                                                               ["split", "folders", "tasks", "titles"]))
            shelf = gatherer_folders.make("Shelf")
            code, got = self.change({"name": " Lab work ", "folder": shelf, "do": "new"})
            self.assertEqual((code, got), (200, {"made": {"group": "Lab_work", "title": "Lab work"},
                                                 "titles": titles.stored(), "gatherer_folders": gatherer_folders.stored()}))
        code, plan = self.change({"gatherer": "Figures", "to": "a", "do": "merge_plan"}, rings=0)
        self.assertEqual((code, plan), (200, self.groups.merge_plan("Figures", "a")))
        code, got = self.change({"gatherer": "Figures", "to": "a", "do": "merge"})
        self.assertEqual((code, got["merged"]["name"], got["folders"], got["tasks"]),
                         (200, "Figures", folders.stored(), tasks.stored()))

    def test_groups_refusals_answer_as_before(self):
        for body, error in (({"gatherer": "a", "to": "a", "channels": ["c1"], "do": "move"}, "already in a"),
                            ({"gatherer": "a", "do": "own"}, "which folder?"),
                            ({"gatherer": "a", "do": "split"}, "which folder?"),
                            ({"gatherer": "a", "channel": "zz", "do": "alone"}, "a has no actor zz"),
                            ({"gatherer": "a", "to": "b", "into": 999, "do": "place"}, "b has no folder 999"),
                            ({"gatherer": "a", "do": "frob"},
                             "do what? plan, move, split, alone, new, merge_plan, merge, place, own or above")):
            with self.subTest(body):
                self.assertEqual(self.change(body), (400, {"error": error}))
        self.assertEqual(self.change({"gatherer": "a", "channels": "c1", "do": "move"}),
                         (400, {"error": "which actors? `channels`, a list"}))

    @socket_mode.in_process("actions.insert, faked to run in this process (GroupsTest's)")
    def test_a_group_made_by_name_and_ag_groups(self):
        with mock.patch.object(sessions, "new_gatherer", side_effect=self.made):
            self.assertEqual(self.post("/api/gatherers", {"name": "fresh"}, rings=0), (200, {"name": "fresh"}))
        self.assertEqual(self.post("/api/gatherers", {"name": "a"}), (400, {"error": "there is a gatherer a already"}))
        code, got = self.post("/api/groups/manage", {"op": "list"}, rings=0)
        self.assertEqual((code, got), (200, group_admin.manage({"op": "list"}, self.groups.application)))
        code, got = self.post("/api/groups/manage", {"op": "rename", "group": "a", "title": "Lab"})
        self.assertEqual((code, got["done"], titles.stored()), (200, True, {"a": "Lab"}))

    @socket_mode.in_process("actions.insert, faked to run in this process (GroupsTest's)")
    def test_folders_and_folders_of_groups_answer_their_trees(self):
        code, got = self.post("/api/folders", {"gatherer": "a", "do": "new", "name": "Paper"})
        paper = got["made"]
        self.assertEqual((code, got), (200, {"folders": folders.stored(), "made": paper}))
        code, got = self.post("/api/folders", {"gatherer": "a", "do": "file", "channels": ["c1"], "folder": paper})
        self.assertEqual((code, got["folders"]["a"]["filed"]), (200, {"c1": paper}))
        code, got = self.post("/api/folders", {"gatherer": "a", "do": "close", "id": paper})
        self.assertEqual((code, got["left"], got["saved"], got["folders"]),
                         (200, [{"channel": "c1", "why": "the platform isn't running it"}], {}, folders.stored()))
        self.assertEqual(self.post("/api/folders", {"gatherer": "b", "do": "reopen", "id": paper}),
                         (400, {"error": f"no folder {paper} in b"}))
        code, got = self.post("/api/gatherer-folders", {"do": "new", "name": "Shelf"})
        shelf = got["made"]
        self.assertEqual((code, got), (200, {"gatherer_folders": gatherer_folders.stored(), "made": shelf}))
        self.change({"gatherer": "b", "to": "a", "do": "place"})
        self.assertEqual(groups.places(), {"b": {"in": "a", "folder": None}})
        code, got = self.post("/api/gatherer-folders", {"do": "file", "gatherers": ["b"], "folder": shelf})
        self.assertEqual((code, got["gatherer_folders"]["filed"], groups.places()), (200, {"b": shelf}, {}))

    def test_the_reader_s_own_choices_ring_every_page_s_list(self):
        self.assertEqual(self.post("/api/hiding", {"gatherer": "a", "choice": "hidden"}), (200, {"a": "hidden"}))
        self.assertEqual(self.post("/api/title", {"gatherer": "a", "title": "Lab"}), (200, {"a": "Lab"}))
        self.assertEqual(self.post("/api/saved", {"gatherer": "a", "channel": "c1", "saved": True})[0], 200)
        tid = self.post("/api/tasks", {"gatherer": "a", "do": "add", "to": "c1", "items": ["c3"]}, rings=None)[1]["task"]
        code, got = self.post("/api/tasks", {"gatherer": "a", "do": "rename", "id": tid, "to": "Trip"})
        self.assertEqual((code, got["tasks"]["a"]["tasks"]), (200, [{"id": tid, "name": "Trip"}]))


if __name__ == "__main__":
    unittest.main()
