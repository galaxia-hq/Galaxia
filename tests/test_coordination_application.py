"""The application's side, as coordination asks it (galaxia/agents/model/application.py): coordination and groups driven by
a fake one -- what they read of it, what they ask of it, and what they tell it when groups change -- and the platform's
own (application_layer/server/application_side.py) keeping titles, saved and seen marks, tasks and task links right through a move,
a merge and a split, while the agent layer, alone, moves only its own rows."""

import inspect
import os
import sqlite3
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from application_layer.server import app_host, application_side, saved, seen, task_links, tasks, titles, tool_gateway  # noqa: E402
from galaxia.agents.api import Refused
from galaxia.agents.model import roles  # noqa: E402
from galaxia.agents.model.application import (AgentsMoved, App, AppAgent, Application, AppInstance, GroupMade,
                                              GroupMerged, NoApplication)
from galaxia.agents.coordination import coordination, folders, group_admin, groups  # noqa: E402
from galaxia.agents.runtime import sessions  # noqa: E402
from galaxia.agents.store import db as store  # noqa: E402
from galaxia.agents.store import agents as agents_table  # noqa: E402
from test_platform_app_host import NOTES, insert_here, write_app  # noqa: E402
# the homes of the groups' and the coordination's tests, borrowed: their classes are not named in this module, so their
# own tests run in theirs only
import test_platform_coordination  # noqa: E402
import test_platform_groups  # noqa: E402


class FakeApplication:
    """An application's side kept in memory: what coordination reads of it, set by the test; what it is asked and told,
    kept. `started`: the sessions an app's new agent is made in."""

    def __init__(self, started=None):
        self.started = started
        self.titles, self.saved_marks, self.task_records = {}, {}, {}
        self.app_list, self.instances, self.running_apps = {}, {}, False
        self.told, self.asked, self.refusal = [], [], None

    def group_titles(self):
        return dict(self.titles)

    def give_title(self, group, title):
        self.titles[group] = title

    def saved(self, group):
        return dict(self.saved_marks.get(group, {}))

    def save(self, group, agent):
        self.saved_marks.setdefault(group, {}).setdefault(agent, "now")

    def unsave(self, group, agent):
        self.saved_marks.get(group, {}).pop(agent, None)

    def tasks(self, group):
        return self.task_records.get(group) or {"tasks": [], "tasked": {}}

    def runs_apps(self):
        return self.running_apps

    def apps(self):
        return dict(self.app_list)

    def app_instances(self, group):
        return list(self.instances.get(group, []))

    def start_app_agent(self, app, group, cwd, harness, model, name):
        self.asked.append((app, group, cwd, harness, model, name))
        if self.refusal:
            raise Refused(self.refusal)
        row = self.started.create(group, cwd, "auto", harness, model, role=roles.role(app, "i1"))
        return AppAgent(agent=row.id, instance="i1", directory=cwd)

    def groups_changed(self, change):
        self.told.append(change)
        if isinstance(change, GroupMade) and change.title != change.group:     # as an application keeps one
            self.titles[change.group] = change.title

    def agent_discarded(self, group, agent):
        self.told.append(("discarded", group, agent))


def instance(iid, app, title="", one_per_group=False):
    return AppInstance(id=iid, app=app, title=title, directory=None, shown=f"{app.title()} '{title}' (id {iid})",
                       used_by="the agents in its task", one_per_group=one_per_group)


class InterfaceTest(unittest.TestCase):
    def test_every_side_answers_each_call_of_the_interface_as_it_takes_it(self):
        calls = {n: inspect.signature(f) for n, f in inspect.getmembers(Application, inspect.isfunction)
                 if not n.startswith("_")}
        self.assertEqual(set(calls), {"group_titles", "give_title", "saved", "save", "unsave", "tasks", "runs_apps",
                                      "apps", "app_instances", "start_app_agent", "groups_changed",
                                      "agent_discarded"})
        for side in (NoApplication, application_side.ApplicationSide, FakeApplication):
            for name, signature in calls.items():
                with self.subTest(side=side.__name__, call=name):
                    self.assertEqual(list(inspect.signature(getattr(side, name)).parameters),
                                     list(signature.parameters))

    def test_the_agent_layer_alone_has_nothing_of_an_application(self):
        alone = NoApplication()
        self.assertEqual((alone.group_titles(), alone.saved("g"), alone.tasks("g"), alone.apps(), alone.runs_apps()),
                         ({}, {}, {"tasks": [], "tasked": {}}, {}, False))
        with self.assertRaisesRegex(Refused, "no app runs here"):
            alone.start_app_agent("docwriter", "g", "/w", "claude", None, None)
        alone.groups_changed(GroupMade(group="x", title="X"))               # told: dropped


class FakeSideGroupsTest(unittest.TestCase):
    """Groups `a` (c1, c3) and `b` (c2) in the home's one database (test_platform_groups.py's home), changed with a fake
    application's side: what a change reads of it, and what it tells it."""

    home_set_up, insert, members, made, events, rows = (
        test_platform_groups.GroupsTest.setUp, test_platform_groups.GroupsTest.insert,
        test_platform_groups.GroupsTest.members, test_platform_groups.GroupsTest.made,
        test_platform_groups.GroupsTest.events, test_platform_groups.GroupsTest.rows)

    def setUp(self):
        self.home_set_up()
        self.fake = FakeApplication()
        self.changes = groups.Groups(self.fake)

    def role_of(self, channel, app, iid):
        """`channel`, of group a, made the agent the app's instance `iid` started: its session's role names it."""
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        try:
            with conn:
                conn.execute(agents_table.SCHEMA)
                conn.execute("INSERT INTO sessions (session_id, gatherer, harness, cwd, permission_mode, created_at, "
                             "status, role) VALUES (?, 'a', 'claude', '/', 'auto', 'now', 'idle', ?)",
                             (channel, roles.role(app, iid)))
        finally:
            conn.close()

    def test_a_move_reads_its_titles_and_tasks_and_tells_it_what_moved(self):
        self.fake.titles = {"a": "Group A", "b": "Group B"}
        self.fake.task_records["a"] = {"tasks": [{"id": 1, "name": ""}], "tasked": {"c1": 1, "c3": 1}}
        saved.choose("a", "c1", True)
        got = self.changes.move("a", "b", ["c1"])
        self.assertEqual(got["actors"], ["c1", "c3"])                       # a task moves whole: the fake's task
        self.assertEqual(self.fake.told, [AgentsMoved(source="a", group="b", items=("c1", "c3"), agents=("c1", "c3"),
                                                      apps=())])
        [record] = [e for e in self.events("group") if e["properties"]["channel"] == "c1" and "was" in e["payload"]]
        self.assertEqual((record["payload"]["name"], record["payload"]["was_name"]), ("Group B", "Group A"))
        self.assertEqual(self.rows("saved"), [("a", "c1")])                 # the application's own: left to it

    def test_a_split_tells_of_the_group_made_before_what_moved_into_it(self):
        work = folders.make("a", "Work: notes")
        folders.file("a", ["c1"], work)
        with unittest.mock.patch.object(groups.sessions, "new_gatherer", side_effect=self.made):
            got = self.changes.split("a", work)
        made, moved = self.fake.told
        self.assertEqual(made, GroupMade(group="Work_notes", title="Work: notes"))
        self.assertEqual((moved.source, moved.group, moved.agents), ("a", "Work_notes", ("c1",)))
        self.assertEqual(got["group"], "Work_notes")
        [record] = [e for e in self.events("group") if e["properties"]["channel"] == "c1"
                    and e["payload"].get("was") not in (None, e["payload"]["group"])]     # the move, not its filing
        self.assertEqual(record["payload"]["name"], "Work: notes")         # the title it was given, read back

    def test_a_merge_names_its_folder_after_the_title_and_tells_of_the_group_merged(self):
        self.fake.titles = {"a": "Group A"}
        got = self.changes.merge("a", "b")
        self.assertEqual(got["name"], "Group A")
        self.assertEqual(self.fake.told, [GroupMerged(source="a", group="b", folder=got["folder"], agents=("c1", "c3"),
                                                      apps=())])

    def test_apps_move_only_where_the_application_runs_them(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c1", "app:x1"], work)
        with self.assertRaisesRegex(groups.GroupError, "the platform that runs them"):
            self.changes.move("a", "b", folder=work)
        self.fake.running_apps = True
        with self.assertRaisesRegex(groups.GroupError, "a has no app x1"):
            self.changes.move("a", "b", folder=work)
        self.fake.instances["a"] = [instance("x1", "board", "Board", one_per_group=True)]
        with self.assertRaisesRegex(groups.GroupError, "Board is the group's only one"):
            self.changes.plan("a", "b", folder=work)
        self.assertEqual(self.fake.told, [])

    def test_an_app_s_own_agent_takes_over_the_other_group_s_one_of_its_app(self):
        self.role_of("c1", "news", "x1")
        self.fake.running_apps = True
        self.fake.instances = {"a": [instance("x1", "news", "Mine", one_per_group=True)],
                               "b": [instance("y1", "news", "Theirs", one_per_group=True)]}
        plan = self.changes.plan("a", "b", ["c1"])
        self.assertEqual(plan["apps"], [{"id": "x1", "app": "news", "title": "Mine", "joins": {"id": "y1", "title": "Theirs"}}])
        got = self.changes.move("a", "b", ["c1"])
        self.assertEqual((got["apps"], got["joined"]), ([], {"x1": "y1"}))
        self.assertEqual(self.fake.told, [AgentsMoved(source="a", group="b", items=("c1",), agents=("c1",), apps=(),
                                                      replaced={"x1": "y1"}, own_agents={"x1": ("c1",)})])
        [row] = [r for r in sessions.stored() if r["session_id"] == "c1"]
        self.assertEqual((row["gatherer"], roles.role_of(row)), ("b", ("news", "y1")))   # the agent layer's own rows

    def test_ag_groups_reads_titles_and_renames_through_it(self):
        self.fake.titles = {"a": "Group A"}
        said = group_admin.manage({"op": "list"}, self.fake)["said"]
        self.assertIn("- Group A (a): 2 actors", said)
        got = group_admin.manage({"op": "rename", "group": "Group A", "title": "Lab"}, self.fake)
        self.assertTrue(got["done"])
        self.assertEqual(self.fake.titles, {"a": "Lab"})
        self.assertEqual(titles.stored(), {})                               # the application's to keep, not the agent layer's


class FakeSideCoordinationTest(test_platform_coordination.CoordinationBase):
    """`ag actors` with a fake application's side: two actors of gatherer g started here, A and B (CoordinationBase's)."""

    def setUp(self):
        super().setUp()
        self.fake = FakeApplication(self.s)
        self.crew = coordination.Coordination(self.s, watch=False, application=self.fake)

    def test_saving_an_actor_is_the_application_s(self):
        self.crew.save(self.a, self.b)
        self.assertEqual(list(self.fake.saved_marks["g"]), [self.b])
        self.assertEqual({x["channel"]: x["saved"] for x in self.crew.list(self.a)["actors"]}, {self.a: False, self.b: True})
        self.crew.unsave(self.a, self.b)
        self.assertEqual(self.fake.saved_marks["g"], {})
        self.assertEqual(saved.stored(), {})                                # nothing of the platform's own written

    def test_platform_ls_shows_its_tasks_and_app_instances(self):
        self.fake.task_records["g"] = {"tasks": [{"id": 7, "name": "Trip"}], "tasked": {self.a: 7, "app:b12": 7}}
        self.fake.instances["g"] = [instance("b12", "browser", "work")]
        top = self.crew.tree_text(self.a, "/")
        self.assertIn('  task:7 "Trip" -- task · 1 actor(s), 1 app(s) · your task', top)
        self.assertIn("app Browser 'work' (id b12) -- used by the agents in its task", self.crew.tree_text(self.a, "task:7"))

    def test_an_app_s_agent_is_started_by_it_and_its_refusal_said(self):
        self.fake.app_list = {"docwriter": App(name="docwriter", label="DocWriter", starts_agent=True),
                              "notes": App(name="notes", label="Notes", starts_agent=False)}
        self.assertEqual(list(self.crew.starters()), ["docwriter"])
        with unittest.mock.patch.object(coordination, "_name_it"):
            got = self.crew.new(self.a, "Tighten it.", cwd=self.work, name="Paper", docwriter=True)
        self.assertEqual(self.fake.asked, [("docwriter", "g", self.work, "claude", None, "Paper")])
        self.assertEqual(got["docwriter"], {"key": "i1", "root": self.work})
        self.assertTrue(got["actor"]["docwriter"])                          # an app's actor, of an app it runs
        self.fake.refusal = "no directory /nope"
        with self.assertRaisesRegex(coordination.CoordinationError, "no DocWriter started: no directory /nope"):
            self.crew.new(self.a, "Write.", cwd="/nope", docwriter=True)
        with self.assertRaisesRegex(coordination.CoordinationError, "no app named notes here starts an agent"):
            self.crew.new(self.a, "Write.", cwd=self.work, notes=True)    # no agent of its own


class RealSideTest(unittest.TestCase):
    """The platform's own side (application_side.py) told of moves, merges and splits made by groups.py: groups `a`
    (c1, c3) and `b` (c2) in the home's one database, and an app host running `pages` (many instances) and `news`
    (one per group)."""

    home_set_up, insert, members, made, rows = (
        test_platform_groups.GroupsTest.setUp, test_platform_groups.GroupsTest.insert,
        test_platform_groups.GroupsTest.members, test_platform_groups.GroupsTest.made,
        test_platform_groups.GroupsTest.rows)

    def setUp(self):
        self.home_set_up()
        src = os.path.join(self.tmp.name, "apps-src")
        for name, mode in (("pages", "many"), ("news", "one")):
            write_app(src, name, NOTES.replace("notes", name).replace('instances = "per-folder"', f'instances = "{mode}"')
                      .replace('access = "group"', 'access = "task"'))
        patch = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: src})
        patch.start()
        self.addCleanup(patch.stop)
        self.host = app_host.AppHost(0, write=insert_here)
        self.addCleanup(self.host.close)
        placed = unittest.mock.patch.object(tool_gateway, "HOST", self.host)
        placed.start()
        self.addCleanup(placed.stop)
        self.folder = tempfile.mkdtemp(dir=self.tmp.name)
        self.changes = groups.Groups(application_side.ApplicationSide())

    def in_a_task(self, group, channel, inst):
        """`channel` and the instance `inst` in one task, attached (task_links.py's `link`)."""
        task_links.link(group, inst.id, channel)
        self.host.attach(group, inst.id, channel)

    def news_agent(self, channel, inst):
        """`channel`, of group a, the agent news's instance `inst` started."""
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        try:
            with conn:
                conn.execute(agents_table.SCHEMA)
                conn.execute("INSERT INTO sessions (session_id, gatherer, harness, cwd, permission_mode, created_at, "
                             "status, role) VALUES (?, 'a', 'claude', '/', 'auto', 'now', 'idle', ?)",
                             (channel, roles.role(inst.app, inst.id)))
        finally:
            conn.close()
        self.in_a_task("a", channel, inst)

    def test_a_move_brings_saved_and_seen_marks_tasks_and_task_links_along(self):
        page = self.host.open("pages", "a", self.folder)
        self.in_a_task("a", "c1", page)
        titles.give("a", "Group A")
        saved.choose("a", "c1", True)
        seen.look([["a", "c1", 5.0], ["a", "c3", 6.0]])
        got = self.changes.move("a", "b", ["c1"])
        self.assertEqual((got["actors"], got["apps"]), (["c1"], [page.id]))
        self.assertEqual(seen.stored(), {"a": {"c3": 6.0}, "b": {"c1": 5.0}})
        self.assertEqual(self.rows("saved"), [("b", "c1")])
        moved = tasks.stored()["b"]["tasked"]
        self.assertEqual(moved["c1"], moved["app:" + page.id])              # its task, whole, b's
        self.assertNotIn("a", tasks.stored())
        self.assertEqual((self.host.instance("b", page.id).gatherer, self.host.agents_of(page)), ("b", ["c1"]))
        self.assertEqual(task_links.strays("b"), [])                         # every attachment inside its task
        self.assertEqual(titles.stored(), {"a": "Group A"})                  # the group's own title: as it was

    def test_a_merge_drops_its_title_and_its_agents_take_up_the_other_s_one_of_an_app(self):
        news, theirs = self.host.open("news", "a", self.folder), self.host.open("news", "b", self.folder)
        self.news_agent("c1", news)
        titles.give("a", "Group A")
        seen.look([["a", "c1", 5.0], ["a", "c3", 6.0], ["b", "c2", 7.0]])
        tasks.add("a", "c3", ["app:" + self.host.open("pages", "a", self.folder).id])
        got = self.changes.merge("a", "b")
        self.assertEqual((got["name"], got["joined"]), ("Group A", {news.id: theirs.id}))
        self.assertEqual(titles.stored(), {})                                # merged away: its title gone with it
        self.assertEqual(seen.stored(), {"b": {"c1": 5.0, "c2": 7.0, "c3": 6.0}})
        b = tasks.stored()["b"]["tasked"]
        self.assertEqual(b["c1"], b["app:" + theirs.id])                     # in b's news's task, attached to it
        self.assertEqual(self.host.agents_of(theirs), ["c1"])
        self.assertIn("c3", b)                                               # its own task, b's now
        self.assertEqual(self.host.instances_of("a"), [])
        self.assertEqual(task_links.strays("b"), [])

    def test_a_split_titles_the_new_group_and_brings_its_folder_s_tasks_and_seen_marks(self):
        work = folders.make("a", "Work: notes")
        folders.file("a", ["c1", "c3"], work)
        tid = tasks.add("a", "c1", ["c3"])
        seen.look([["a", "c1", 5.0], ["a", "c3", 6.0]])
        with unittest.mock.patch.object(groups.sessions, "new_gatherer", side_effect=self.made):
            got = self.changes.split("a", work)
        self.assertEqual(got["group"], "Work_notes")
        self.assertEqual(titles.stored(), {"Work_notes": "Work: notes"})
        self.assertEqual(tasks.stored(), {"Work_notes": {"tasks": [{"id": tid, "name": ""}],
                                                         "tasked": {"c1": tid, "c3": tid}}})
        self.assertEqual(seen.stored(), {"Work_notes": {"c1": 5.0, "c3": 6.0}})

    def test_the_agent_layer_alone_moves_only_its_own_rows(self):
        saved.choose("a", "c1", True)
        seen.look([["a", "c1", 5.0]])
        tid = tasks.add("a", "c1", ["c3"])
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        with conn:
            conn.execute(agents_table.SCHEMA)
            conn.execute("INSERT INTO sessions (session_id, gatherer, harness, cwd, permission_mode, created_at, status) "
                         "VALUES ('c1', 'a', 'claude', '/', 'auto', 'now', 'idle')")
        conn.close()
        groups.Groups(NoApplication()).move("a", "b", ["c1", "c3"])
        self.assertEqual([r["gatherer"] for r in sessions.stored()], ["b"])   # its session: the agent layer's
        self.assertEqual((self.rows("saved"), seen.stored(), tasks.stored()["a"]["tasked"]),
                         ([("a", "c1")], {"a": {"c1": 5.0}}, {"c1": tid, "c3": tid}))   # the application's: as they were


if __name__ == "__main__":
    unittest.main()
