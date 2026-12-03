"""Organization: the list's folders answered by the platform (application_layer/server/folders/calls.py: the Sidebar's
organize calls, in their shapes), groups made, moved, merged and split through AgentAPI
(galaxia/agents/service/handlers/ organization.py: no folder in them), the coordinator agents' scopes set and read
through it -- and the routes of api/home.py, which call them, answering as they did before."""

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

from galaxia.agents.context.store import paths  # noqa: E402
from application_layer.server import application_side, saved, server, task_links, tasks, titles  # noqa: E402
from application_layer.server.apps import organize  # noqa: E402
from application_layer.server.folders import groups as list_groups, in_groups as folders  # noqa: E402
from application_layer.server.folders import manage as group_admin, of_groups as gatherer_folders  # noqa: E402
from application_layer.testing.system import System  # noqa: E402
from application_layer.server.folders.errors import FolderError  # noqa: E402
from galaxia.agents.service import actors as coordination  # noqa: E402
from galaxia.agents.service import listing as view_actors  # noqa: E402
from galaxia.agents import db as agent_store
from galaxia.agents.organization import members as store_groups
from galaxia.agents.knowledge.agents import home as view_home
from galaxia.agents.execution.runtime import sessions  # noqa: E402
from galaxia.agents.knowledge import feed  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
from galaxia.agents.model.agent import COORDINATOR
from galaxia.agents.protocols.agent_api import Covering, Scope
from galaxia.agents.model.errors import Invalid, NotFound, Refused  # noqa: E402
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.service.handlers.testing import version as agent_version  # noqa: E402
# test_platform_groups.GroupsTest's home -- groups a (c1, c3) and b (c2) in the home's one database -- borrowed by its
# methods: the class itself is not named in this module, so its own tests run in theirs only
import test_platform_groups  # noqa: E402
import socket_mode  # noqa: E402


class FoldersCallsTest(unittest.TestCase):
    """The platform's folder calls (folders/calls.py, as the system tier's folders.* and the routes hand them their
    bodies) on a home of the test's own, its folders in agent.db (a database per group): every page's list rung once a
    change is made, none for a refusal."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(platform_home.point_at, platform_home.point_at(tmp.name))   # Galaxia's home; ag's its ag/
        top = platform_home.HOME
        for module, name, value in ((paths, "HOME", top), (paths, "TRACE_DIR", os.path.join(top, "groups"))):
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, value)
        self.started = mock.Mock()
        self.started.list.return_value = []
        self.api = LocalAgentAPI(AgentParts(sessions=self.started, hub=feed.Hub(),
                                            application=application_side.ApplicationSide()))
        self.rings = 0

    def ring(self):
        self.rings += 1

    def folder(self, **body):
        return organize.folder_change(self.api, body, self.ring)

    def groups_folder(self, **body):
        return organize.groups_folder_change(self.api, body, self.ring)

    def rung(self, call, times=1):
        """`call()`'s answer, checked to have rung every page's list `times` times."""
        before = self.rings
        got = call()
        self.assertEqual(self.rings, before + times)
        return got

    def refused(self, call, why="", kind=FolderError):
        """`call()` refused as `kind`, saying `why`, and nothing changed."""
        before = folders.stored(), gatherer_folders.stored()
        with self.assertRaisesRegex(kind, why):
            call()
        self.assertEqual((folders.stored(), gatherer_folders.stored()), before)

    def test_a_folder_in_a_group_made_named_moved_and_deleted(self):
        paper = self.rung(lambda: self.folder(gatherer="g", do="new", name="  Paper   revisions "))["made"]
        figures = self.folder(gatherer="g", do="new", name="Figures", parent=paper)["made"]
        self.assertEqual(folders.of("g")["folders"],
                         [{"id": figures, "parent": paper, "name": "Figures", "closed": None},
                          {"id": paper, "parent": None, "name": "Paper revisions", "closed": None}])
        self.assertEqual(self.rung(lambda: self.folder(gatherer="g", do="rename", id=figures, to="Plots")),
                         {"folders": folders.stored()})
        self.assertEqual(folders.path(folders.of("g"), figures), "Paper revisions/Plots")
        self.rung(lambda: self.folder(gatherer="g", do="move", id=figures))                    # at the group's top
        self.assertEqual(folders.path(folders.of("g"), figures), "Plots")
        self.folder(gatherer="g", do="move", id=paper, parent=figures)
        self.assertEqual(folders.path(folders.of("g"), paper), "Plots/Paper revisions")
        self.rung(lambda: self.folder(gatherer="g", do="delete", id=figures))
        self.assertEqual(folders.of("g")["folders"], [{"id": paper, "parent": None, "name": "Paper revisions",
                                                       "closed": None}])          # what was in it: up a level

    def test_today_s_refusals_are_refused(self):
        paper = self.folder(gatherer="g", do="new", name="Paper")["made"]
        for body, why in (({"gatherer": "g", "do": "new", "name": "paper"}, 'a folder named "Paper" is already there'),
                          ({"gatherer": "g", "do": "new", "name": "a/b"}, "can't contain"),
                          ({"gatherer": "", "do": "new", "name": "x"}, "which gatherer"),
                          ({"gatherer": "h", "do": "rename", "id": paper, "to": "x"}, f"no folder {paper} in h"),
                          ({"gatherer": "g", "do": "reopen", "id": "x"}, "no folder 'x'"),
                          ({"gatherer": "g", "do": "move", "id": paper, "parent": paper}, "can't go in itself"),
                          ({"gatherer": "g", "do": "file", "channels": []}, "which actors"),
                          ({"gatherer": "g", "do": "delete", "id": 9999}, "no folder 9999 in g")):
            with self.subTest(why):
                self.refused(lambda: self.folder(**body), why)
        for body, why in (({"gatherer": "g", "do": "frob"}, "do what?"),
                          ({"gatherer": "g", "do": "file", "channels": "c1"}, "`channels`, a list")):
            with self.subTest(why), self.assertRaisesRegex(ValueError, why):
                self.rung(lambda: self.folder(**body), 0)              # the caller's mistake: nothing done
        self.assertEqual([f["name"] for f in folders.of("g")["folders"]], ["Paper"])

    def test_a_refusal_is_refused_to_the_sidebar_and_a_mistake_invalid(self):
        """The system tier's folders.*: the list's refusal refused (403), as AgentAPI's Refused was; a mistake 400."""
        from application_layer.server.app_backend import AppError
        ctx = mock.Mock(agents=self.api, host=mock.Mock(hub=None))
        with self.assertRaises(AppError) as got:
            organize.CALLS["folders.rename"](ctx, {"group": "g", "id": 9999, "to": "x"})
        self.assertEqual((str(got.exception), got.exception.status), ("no folder 9999 in g", 403))
        with self.assertRaises(AppError) as got:
            organize.CALLS["folders.close"](ctx, {"id": 1})
        self.assertEqual(got.exception.status, 400)

    def test_agents_and_apps_filed_in_a_folder_of_their_group_and_at_its_top(self):
        paper = self.folder(gatherer="g", do="new", name="Paper")["made"]
        self.rung(lambda: self.folder(gatherer="g", do="file", channels=["c1", "app:b1"], folder=paper))
        self.assertEqual(folders.of("g")["filed"], {"c1": paper, "app:b1": paper})
        self.folder(gatherer="g", do="file", channels=["c1", "app:b1"])                         # at its top
        self.assertEqual(folders.of("g")["filed"], {})

    def test_a_folder_closed_closes_what_the_home_has_in_it_until_reopened(self):
        paper = self.folder(gatherer="g", do="new", name="Paper")["made"]
        self.folder(gatherer="g", do="file", channels=["c1", "c2"], folder=paper)
        saved.choose("g", "c1", True)
        self.started.list.return_value = rows = [{"session_id": "c1"}]
        home = {"gatherers": [{"name": "g", "agents": [
            {"channel": "c1", "status": "running", "session": {"session_id": "c1", "terminal": True}},
            {"channel": "c2", "status": "idle", "session": None}]}]}               # not the platform's
        with mock.patch.object(view_home, 'home', return_value=home) as read:
            got = self.rung(lambda: self.folder(gatherer="g", do="close", id=paper))
        read.assert_called_once_with(rows, None, mock.ANY)                     # read afresh: its sessions
        self.started.stop.assert_called_once_with("c1")                          # through AgentAPI
        self.assertEqual((got["left"], got["saved"]), ([{"channel": "c2", "why": "the platform isn't running it"}], {}))
        self.assertIsNotNone(folders.of("g")["folders"][0]["closed"])
        self.rung(lambda: self.folder(gatherer="g", do="reopen", id=paper))
        self.assertIsNone(folders.of("g")["folders"][0]["closed"])
        with mock.patch.object(view_home, 'home', return_value=home):
            self.refused(lambda: self.folder(gatherer="g", do="close", id=9999), "no folder 9999 in g")

    def test_folders_of_groups_and_the_groups_in_them(self):
        work = self.rung(lambda: self.groups_folder(do="new", name=" Work "))["made"]
        old = self.groups_folder(do="new", name="Old", parent=work)["made"]
        got = self.rung(lambda: self.groups_folder(do="file", gatherers=["g", "h"], folder=old))
        self.assertEqual(got["gatherer_folders"]["filed"], {"g": old, "h": old})
        self.groups_folder(do="file", gatherers=["h"])                         # at the list's top again
        self.groups_folder(do="rename", id=old, to="Earlier")
        with self.assertRaisesRegex(FolderError, '"Work" can\'t go in itself'):
            self.groups_folder(do="move", id=work, parent=old)
        self.groups_folder(do="move", id=old)
        self.assertEqual(gatherer_folders.stored(), {"folders": [{"id": old, "parent": None, "name": "Earlier"},
                                                                 {"id": work, "parent": None, "name": "Work"}],
                                                     "filed": {"g": old}})
        got = self.groups_folder(do="delete", id=old)                          # its group: at the top
        self.assertEqual(got, {"gatherer_folders": {"folders": [{"id": work, "parent": None, "name": "Work"}],
                                                    "filed": {}}})
        for body, why in (({"do": "new", "name": "work"}, 'a folder named "Work" is already there'),
                          ({"do": "file", "gatherers": []}, "which gatherers"),
                          ({"do": "delete", "id": 9999}, "no folder 9999")):
            with self.subTest(why):
                self.refused(lambda: self.groups_folder(**body), why)


class GroupsCallsTest(unittest.TestCase):
    """The groups calls in the home's one database, its records put in by ag here (test_platform_groups.py's home):
    who shares context with whom, no folder in them -- and the coordinator agents' scopes."""

    merged_home = test_platform_groups.GroupsTest
    home_set_up, insert, members, made, events = (merged_home.setUp, merged_home.insert, merged_home.members,
                                                   merged_home.made, merged_home.events)

    def setUp(self):
        self.home_set_up()
        self.hub = feed.Hub()
        self.api = LocalAgentAPI(AgentParts(sessions=self.registry, hub=self.hub, application=self.groups.application,
                                            coordination=coordination.Coordination(self.registry, watch=False,
                                                                           application=self.groups.application, records=view_actors.Records())))

    def making(self):
        """`ag new`, as it makes a group here (its config)."""
        return mock.patch.object(sessions, "new_group", side_effect=self.made)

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

    def test_a_group_made_by_its_name_or_named_after_a_title(self):
        with self.making():
            self.assertEqual(self.rung(lambda: self.api.make_group("fresh"), 0), {"group": "fresh", "title": "fresh"})
            made = self.rung(lambda: self.api.make_group("  Paper   figures ", as_title=True))
            self.assertEqual(made, {"group": "Paper_figures", "title": "Paper figures"})
            self.assertEqual(self.api.make_group("b", as_title=True), {"group": "b_2", "title": "b"})
        self.assertEqual(titles.stored(), {"Paper_figures": "Paper figures", "b_2": "b"})
        self.assertIn("fresh", store_groups.group_names())
        for call, why in ((lambda: self.api.make_group("a"), "there is a gatherer a already"),
                          (lambda: self.api.make_group("a b"), "a gatherer name can only contain"),
                          (lambda: self.api.make_group("a/b", as_title=True), "can't contain")):
            with self.subTest(why):
                self.refused(call, why)

    def test_agents_moved_to_another_group_the_plan_first(self):
        plan = self.rung(lambda: self.api.move_plan(["c1"], "b", source="a"), 0)
        self.assertEqual((plan["actors"], plan["after"]), (["c1"], {"a": 1, "b": 2}))
        self.assertNotIn("folder", plan)                                    # the list's: the platform says it
        moved = self.rung(lambda: self.api.move(["c1"], "b", source="a"))
        self.assertEqual(moved, {"actors": ["c1"], "apps": [], "joined": {}, "from": "a", "to": "b"})
        self.assertEqual((self.members("a"), self.members("b")), (["c3"], ["c1", "c2"]))
        self.refused(lambda: self.api.move(["c3"], "b", source="b"), "already in b")
        for call in (lambda: self.api.move(["c1"], "a"), lambda: self.api.move_plan(["c1"], "a")):
            with self.subTest():
                self.refused(call, kind=Invalid)

    def test_a_group_merged_into_another_the_plan_first(self):
        plan = self.rung(lambda: self.api.merge_plan("a", "b"), 0)
        self.assertEqual((plan["actors"], plan["before"]), (2, {"a": 2, "b": 1}))
        merged = self.rung(lambda: self.api.merge_groups("a", "b"))
        self.assertEqual(merged, {"group": "b", "actors": ["c1", "c3"], "apps": [], "joined": {}, "from": "a"})
        self.assertEqual((store_groups.group_names(), self.members("b")), (["b"], ["c1", "c2", "c3"]))
        self.assertEqual(folders.of("b"), {"folders": [], "filed": {}})    # no folder made: the list's to make
        self.refused(lambda: self.api.merge_groups("b", "nope"), "no group 'nope'")

    def test_agents_made_a_group_of_their_own_or_one_on_its_own(self):
        with self.making():
            made = self.rung(lambda: self.api.split_group("a", ["c3"], "Figures and plots"))
        self.assertEqual(made, {"group": "Figures_and_plots", "actors": ["c3"], "apps": [], "joined": {}, "from": "a"})
        self.assertEqual((titles.stored(), self.members("Figures_and_plots")),
                         ({"Figures_and_plots": "Figures and plots"}, ["c3"]))
        alone = self.rung(lambda: self.api.split_group("a", ["c1"], None))
        self.assertEqual(alone, {"group": "self:c1", "actors": ["c1"], "apps": [], "from": "a"})
        self.assertEqual((self.members("a"), self.members("self:c1")), ([], ["c1"]))
        self.refused(lambda: self.api.split_group("b", ["zz"], None), "b has no actor zz")
        for call in (lambda: self.api.split_group("a", [], None), lambda: self.api.split_group("b", ["c2", "x"], None)):
            with self.subTest():
                self.refused(call, kind=Invalid)

    def crew(self, group, created, alone=False):
        """A coordinator agent of `group` (on its own, run under it), made at `created`."""
        sid = f"k-{group}-{created}"
        self.registry.create(group, "/", role=COORDINATOR, alone=alone, harness="claude")
        row = max(self.registry.list(), key=lambda r: r.agent.created_at).agent
        conn = agent_store.write("sessions")                     # (the agent layer's table, as a test makes it)
        try:
            conn.execute("UPDATE sessions SET session_id = ?, created_at = ? WHERE session_id = ?", (sid, created, row.id))
            if alone:
                conn.execute("UPDATE sessions SET group_name = ? WHERE session_id = ?", ("self:" + sid, sid))
        finally:
            conn.close()
        return sid

    def test_a_coordinator_agent_s_scope_set_whole_and_read_back(self):
        k = self.crew("a", "2026-01-01")
        self.assertEqual(self.api.scopes(), {k: Scope(groups=["a"], label="a")})      # none set: its group's
        part = Scope(agents=["c1", k], label="a/Work")
        self.rung(lambda: self.api.set_scope(k, part))
        self.rung(lambda: self.api.set_scope(k, part), 0)                   # a repeat: nothing changes
        self.assertEqual(self.api.scopes(), {k: part})
        self.assertEqual(self.api.covering("c1"), [Covering(coordinator=k, scope=part)])
        self.assertEqual(self.api.covering("c3"), [])                       # not in it
        self.refused(lambda: self.api.set_scope("c1", part), "no coordinator agent c1", kind=NotFound)

    def test_the_nearest_is_the_smallest_scope_the_older_first_between_equal_ones(self):
        """Inclusion, not a tree: of the scopes covering an agent, the smallest first; of two equal, the older's."""
        every, group, part, again = (self.crew("a", "2026-01-01", alone=True), self.crew("a", "2026-01-02"),
                                     self.crew("a", "2026-01-03"), self.crew("a", "2026-01-04"))
        self.api.set_scope(every, Scope(all=True, label="everything"))
        self.api.set_scope(group, Scope(groups=["a"], label="a"))
        self.api.set_scope(part, Scope(agents=["c1", "c3"], label="a/Work"))
        self.api.set_scope(again, Scope(agents=["c1", "c3"], label="a/Work"))        # the same, made later
        self.assertEqual([c.coordinator for c in self.api.covering("c1")], [part, again, group, every])
        self.assertEqual([c.coordinator for c in self.api.covering("c2")], [every])  # b's: everything alone
        self.assertEqual([c.coordinator for c in self.api.covering(part)], [again, group, every])   # including its own
        self.assertEqual([c.coordinator for c in self.api.covering(every)], [])


class RoutesTest(unittest.TestCase):
    """api/home.py's routes through a platform served on that home: each answers as it did -- the list's folders the
    platform's, groups AgentAPI's."""

    merged_home = test_platform_groups.GroupsTest
    home_set_up, insert, made = merged_home.setUp, merged_home.insert, merged_home.made

    def setUp(self):
        self.home_set_up()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        self.list_groups = test_platform_groups.ListGroups(self.httpd.agent_api)
        quiet = mock.patch.object(task_links, "RING", lambda *args, **kwargs: None)   # the app host's own rings, as
        quiet.start()                                   # it first reads a group's records: not a route's, not counted
        self.addCleanup(quiet.stop)

    def caught_up(self):
        self.assertTrue(self.httpd.agent_changes.caught_up(agent_version(self.httpd.agent_api)))

    def post(self, path, body, rings=1):
        """(status, answer) of the POST, checked to have rung every page's list `rings` times (None: not counted) --
        none for a refusal."""
        self.caught_up()
        before = self.httpd.hub.version
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                got = r.status, json.load(r)
        except urllib.error.HTTPError as exc:
            got = exc.code, json.load(exc)
        if rings is not None:                           # the agent layer's rings reach the server's hub as they come
            self.caught_up()
            self.assertEqual(self.httpd.hub.version - before, rings if got[0] == 200 else 0, (path, body))
        return got

    def call(self, name, args, rings=1):
        """(status, answer) of the system tier's `name`, asked on the page's own connection -- its value, or a
        refusal's status and {error}, as post's -- checked to have rung every page's list `rings` times, as post's."""
        self.caught_up()
        before = self.httpd.hub.version
        with System(self.httpd.server_port) as page:
            code, got = page.ask(name, args)
        if code != 200:
            got = {"error": got["error"]}
        if rings is not None:
            self.caught_up()
            self.assertEqual(self.httpd.hub.version - before, rings if code == 200 else 0, (name, args))
        return code, got

    def change(self, body, rings=2):
        """(status, answer) of a change of groups as the system tier's groups.* calls make it (apps/organize.py's
        `group_change`: its route went with the page's list), a mistake answered as a route answers one (400, {error})
        -- checked to have rung every page's list `rings` times, as post's are: the agent layer's ring as its change is
        made, the list's once its folders are."""
        self.caught_up()
        before = self.httpd.hub.version
        try:
            got = 200, json.loads(json.dumps(organize.group_change(self.httpd.agent_api, body, self.httpd.lists_changed)))
        except (ValueError, Invalid, Refused) as exc:
            got = 400, {"error": str(exc)}
        if rings is not None:
            self.caught_up()
            self.assertEqual(self.httpd.hub.version - before, rings if got[0] == 200 else 0, body)
        return got

    @socket_mode.in_process("actions.insert, faked to run in this process (GroupsTest's)")
    def test_groups_moved_placed_split_and_merged(self):
        work, inbox = folders.make("a", "Work"), folders.make("b", "Inbox")
        folders.file("a", ["c3"], work)
        code, plan = self.change({"gatherer": "a", "to": "b", "channels": ["c1"], "do": "plan"}, rings=0)
        self.assertEqual((code, plan), (200, self.list_groups.plan("a", "b", ["c1"])))
        self.assertEqual(list(plan)[:4], ["actors", "from", "to", "folder"])
        code, got = self.change({"gatherer": "a", "to": "b", "channels": ["c1"], "into": inbox, "do": "move"})
        self.assertEqual((code, got), (200, {"moved": {"actors": ["c1"], "apps": [], "joined": {}, "from": "a", "to": "b"},
                                             "folders": folders.stored(), "tasks": tasks.stored()}))
        self.assertEqual(got["folders"]["b"]["filed"], {"c1": inbox})
        code, got = self.change({"gatherer": "b", "channel": "c1", "here": True, "do": "alone"})
        self.assertEqual((code, list(got), got["alone"]["group"], got["alone"]["folder"]),
                         (200, ["alone", "folders", "tasks", "places"], "self:c1", inbox))
        self.assertEqual(got["places"], {"self:c1": {"in": "b", "folder": inbox}})
        code, got = self.change({"gatherer": "b", "to": "a", "into": work, "do": "place"}, rings=1)
        self.assertEqual((code, got), (200, {"placed": {"group": "b", "in": "a", "folder": work},
                                             "places": list_groups.places(self.httpd.agent_api),
                                             "gatherer_folders": gatherer_folders.stored()}))
        code, got = self.change({"gatherer": "b", "do": "above"})
        self.assertEqual((code, list(got), got["merged"]["group"]), (200, ["merged", "folders", "tasks", "places"], "a"))
        self.assertEqual(got["places"], list_groups.places(self.httpd.agent_api))
        with mock.patch.object(sessions, "new_group", side_effect=self.made):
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
        self.assertEqual((code, plan), (200, self.list_groups.merge_plan("Figures", "a")))
        self.assertEqual(list(plan)[:4], ["from", "to", "into", "folder"])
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
    def test_ag_groups_read_and_changed_by_name(self):
        code, got = self.post("/api/groups/manage", {"op": "list"}, rings=0)
        self.assertEqual((code, got), (200, group_admin.manage(self.httpd.agent_api, {"op": "list"})))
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
        self.change({"gatherer": "b", "to": "a", "do": "place"}, rings=1)
        self.assertEqual(list_groups.places(self.httpd.agent_api), {"b": {"in": "a", "folder": None}})
        code, got = self.post("/api/gatherer-folders", {"do": "file", "gatherers": ["b"], "folder": shelf})
        self.assertEqual((code, got["gatherer_folders"]["filed"], list_groups.places(self.httpd.agent_api)),
                         (200, {"b": shelf}, {}))

    def test_the_reader_s_own_choices_ring_every_page_s_list(self):
        self.assertEqual(self.call("groups.hide", {"group": "a", "choice": "hidden"}), (200, {"a": "hidden"}))
        self.assertEqual(self.call("groups.title", {"group": "a", "title": "Lab"}), (200, {"a": "Lab"}))
        self.assertEqual(self.post("/api/saved", {"gatherer": "a", "channel": "c1", "saved": True})[0], 200)
        tid = self.post("/api/tasks", {"gatherer": "a", "do": "add", "to": "c1", "items": ["c3"]}, rings=None)[1]["task"]
        code, got = self.post("/api/tasks", {"gatherer": "a", "do": "rename", "id": tid, "to": "Trip"})
        self.assertEqual((code, got["tasks"]["a"]["tasks"]), (200, [{"id": tid, "name": "Trip"}]))


if __name__ == "__main__":
    unittest.main()
