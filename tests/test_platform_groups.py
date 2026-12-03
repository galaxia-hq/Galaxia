"""Moving actors and folders from one group to another, in the home's one database: the agent layer's move
(galaxia/agents/organization/groups.py, AgentAPI's `move`, `merge_groups`, `split_group`) -- a `group` record in each
moved actor's channel, then the platform's own rows of them under the group's name -- and the list's folders after it,
the platform's (application_layer/server/folders/groups.py: kept.py's tables of the platform's database)."""
import os
import sqlite3
from joined import joined  # noqa: E402
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.context.store import paths  # noqa: E402
from application_layer.server import app_notices  # noqa: E402
from galaxia.agents.knowledge.agents import placement  # noqa: E402
from application_layer.server import access, app_agents, app_host, application_side, own_agents, saved, server, task_links, tasks, titles, tool_gateway  # noqa: E402
from application_layer.server.views import home as views_home  # noqa: E402
from galaxia.agents.organization import groups, names as naming, roles
from galaxia.agents.service import actors as coordination  # noqa: E402
from galaxia.agents.service import listing as view_actors  # noqa: E402
from application_layer.server.folders import coordinators as crews, groups as list_groups, in_groups as folders  # noqa: E402
from application_layer.server.folders import kept, manage as group_admin, of_groups as gatherer_folders  # noqa: E402
from application_layer.server.folders import tree as coordinators  # noqa: E402
from application_layer.server.folders.errors import FolderError  # noqa: E402
from galaxia.agents.model.errors import AgentAPIError  # noqa: E402
from galaxia.agents.organization import members as store_groups
from galaxia.agents import log as agent_log
from galaxia.agents.knowledge.agents import home as view_home
from galaxia.core.log import writer  # noqa: E402
from galaxia.agents.execution.runtime import actions, sessions
from galaxia.agents.organization import merged as merges  # noqa: E402
from galaxia.agents.model.agent import Agent, Listed  # noqa: E402
from galaxia.agents import db as store  # noqa: E402
from galaxia.agents.execution.runtime import agents as agents_table  # noqa: E402
from replies import insert  # noqa: E402
from test_platform_app_host import NOTES, insert_here, write_app  # noqa: E402
from test_platform_store import BRANCH_TABLES  # noqa: E402
import test_home_db  # noqa: E402
from galaxia.agents.protocols.agent_api import Scope  # noqa: E402
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.service.handlers.ports import ApplicationPort  # noqa: E402
from galaxia.agents.knowledge.agents.agents import session_of  # noqa: E402

REAL_INSERT = store_groups.insert                                      # GroupsTest's tests have it run here instead
REFUSED = (FolderError, AgentAPIError, groups.GroupError)         # a change refused: the list's, or the agent layer's


def stored():
    """The agents the store keeps, each as AgentAPI's `session` says it (the wire's: `session_of`)."""
    return [session_of(x) for x in sessions.stored()]


class ListGroups:
    """The list's changes of groups (folders/groups.py), as these tests ask them: through AgentAPI, `agents`."""

    def __init__(self, agents):
        self.agents = agents
        self.application = getattr(getattr(agents, "parts", None), "application", None)

    def plan(self, gatherer, to, channels=(), folder=None):
        return list_groups.plan(self.agents, gatherer, to, list(channels), folder)

    def move(self, gatherer, to, channels=(), folder=None, into=None, dissolve=False):
        return list_groups.move(self.agents, gatherer, to, list(channels), folder, into, dissolve)

    def split(self, gatherer, folder):
        return list_groups.split(self.agents, gatherer, folder)

    def make(self, title, under=None):
        return list_groups.make(self.agents, title, under)

    def merge_plan(self, gatherer, to, into=None):
        return list_groups.merge_plan(self.agents, gatherer, to, into, titles.stored())

    def merge(self, gatherer, to, into=None):
        return list_groups.merge(self.agents, gatherer, to, into, titles.stored())

    def own(self, gatherer, folder):
        return list_groups.own(self.agents, gatherer, folder)

    def above(self, gatherer):
        return list_groups.above(self.agents, gatherer, titles.stored())

    def alone(self, gatherer, channel, here=False):
        return list_groups.alone(self.agents, gatherer, channel, here)


class GroupsTest(unittest.TestCase):
    """Groups `a` (c1, c3) and `b` (c2) in the home's one database; records put in by ag as the platform would."""

    def setUp(self):
        test_home_db.MergedHomeTest.setUp(self)
        self.addCleanup(test_home_db.MergedHomeTest.tearDown, self)
        self.recorded = []
        for patch in (unittest.mock.patch.object(store_groups, "insert", side_effect=self.insert),
                      unittest.mock.patch.object(tool_gateway, "HOST", None)):           # no apps run here
            patch.start()
            self.addCleanup(patch.stop)
        self.registry = sessions.Sessions()
        self.addCleanup(self.registry.close)
        side = ApplicationPort(application_side.ApplicationSide())       # the application's side, as the server's
        self.agents = LocalAgentAPI(AgentParts(sessions=self.registry, hub=None, application=side,
                                               coordination=coordination.Coordination(self.registry, watch=False,
                                                                              application=side, records=view_actors.Records())))
        self.groups = ListGroups(self.agents)

    def insert(self, gatherer, events):
        """actions.insert, in this process: each event in the channel its own properties name."""
        self.recorded.append((gatherer, events))
        insert(self.m, gatherer, {}, events)
        return [None] * len(events)

    def events(self, kind):
        return [e for _, events in self.recorded for e in events if e["type"] == kind]

    def assembled(self, started):
        """The home as the page has it but its avatars (views/home.py's `assembled`): the agent layer's of the sessions
        `started`, with the application's own -- its apps' notifications read whole."""
        got = view_home.home(started)
        return views_home.assembled(got, views_home.notices_of(self.agents, got))

    def members(self, group):
        conn = store.group_db(group)
        try:
            return sorted(placement.members(conn, group))
        finally:
            conn.close()

    def rows(self, table):
        """A table's rows: the application's in its own database (saved, tasked, ...), the agent layer's in its own."""
        from application_layer.server import store as application_store
        conn = sqlite3.connect(application_store.path() if table in {t.name for t in application_store._declared()}
                               else store.path())
        try:
            return sorted(conn.execute(f"SELECT group_name, channel FROM {table}"))
        finally:
            conn.close()

    def test_what_is_where_is_read_once_for_every_part_that_asks_and_again_after_a_move(self):
        with unittest.mock.patch.object(placement, "_read", wraps=placement._read) as read:
            view_home.home(sessions.stored())                         # the list, its groups and folders
            placement.groups_now(), placement.alone_names(), placement.changed(), folders.of("a")
            self.assertEqual(read.call_count, 1)
            self.groups.move("a", "b", ["c1"])
            self.assertEqual((self.members("a"), self.members("b")), (["c3"], ["c1", "c2"]))   # read again: moved
            self.assertEqual(placement.groups_now()["c1"], "b")
            self.assertEqual(read.call_count, 2)
        self.assertGreater(placement.changed()["b"], 0)            # just changed: kept in view

    def test_a_plan_says_who_moves_and_changes_nothing(self):
        got = self.groups.plan("a", "b", ["c1"])
        self.assertEqual((got["actors"], got["folder"]), (["c1"], None))
        self.assertEqual((got["before"], got["after"]), ({"a": 2, "b": 1}, {"a": 1, "b": 2}))
        self.assertEqual((self.members("a"), self.members("b")), (["c1", "c3"], ["c2"]))
        self.assertEqual(self.events("group"), [])

    def test_a_move_is_the_agent_layer_s_records_then_the_list_s(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c1", "c3"], work)
        self.recorded.clear()
        self.groups.move("a", "b", folder=work)
        self.assertEqual([[e["type"] for e in events] for _, events in self.recorded],
                         [["group", "group"]])                    # its moves, the log's; the list's, the platform's:
        self.assertEqual(folders.of("b"), {"folders": [{"id": work, "parent": None, "name": "Work", "closed": None}],
                                           "filed": {"c1": work, "c3": work}})                    # each one filed

    def test_an_actor_moved_is_in_its_new_group_with_its_rows(self):
        saved.choose("a", "c1", True)
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())             # c1's and c3's agent branches, from before: left as they are
        conn.executescript(BRANCH_TABLES)
        conn.executemany("INSERT INTO branches (session_id, gatherer, project, worktree, branch, start, created) "
                         "VALUES (?, 'a', '/p', ?, ?, 'main', 0)", [("c1", "/w1", "ag/c1"), ("c3", "/w3", "ag/c3")])
        conn.commit()
        conn.close()
        into = folders.make("b", "Inbox")
        self.groups.move("a", "b", ["c1"], into=into)
        self.assertEqual((self.members("a"), self.members("b")), (["c3"], ["c1", "c2"]))
        [event] = self.events("group")                            # the agent layer's: the list files it in its own
        self.assertEqual(event["properties"], {"channel": "c1"})
        self.assertEqual({k: event["payload"].get(k) for k in ("group", "was", "folder")}, {"group": "b", "was": "a", "folder": None})
        self.assertIn("c1", event["id"])                          # a read returns an id once, whatever its channel
        self.assertEqual(kept.records().placed["c1"], ("b", into))                  # then filed, moving nothing
        self.assertEqual(self.rows("saved"), [("b", "c1")])
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        self.assertEqual(sorted(conn.execute("SELECT gatherer, session_id FROM branches")), [("a", "c1"), ("a", "c3")])
        conn.close()
        self.assertEqual(folders.of("b")["filed"], {"c1": into})
        self.assertEqual(folders.of("a")["filed"], {})

    def test_a_folder_moves_with_its_folders_and_every_actor_in_them(self):
        top = folders.make("a", "Work")
        inner = folders.make("a", "Inner", top)
        folders.file("a", ["c1"], top)
        folders.file("a", ["c3"], inner)
        got = self.groups.move("a", "b", folder=top)
        self.assertEqual(got["actors"], ["c1", "c3"])
        self.assertEqual((self.members("a"), self.members("b")), ([], ["c1", "c2", "c3"]))
        self.assertEqual(folders.of("a"), {"folders": [], "filed": {}})
        moved = {f["name"]: f.get("parent") for f in folders.of("b")["folders"]}
        self.assertEqual(moved, {"Work": None, "Inner": top})
        self.assertEqual(folders.of("b")["filed"], {"c1": top, "c3": inner})

    def crew(self, channel, gatherer, over):
        """A coordinator agent's session over `over` (sessions.py's table), as coordination's actors.py makes one."""
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        try:
            conn.execute(agents_table.SCHEMA)
            have = {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
            for name, kind in agents_table.ADDED:
                if name not in have:
                    conn.execute(f"ALTER TABLE sessions ADD COLUMN {name} {kind}")
            conn.execute("INSERT INTO sessions (session_id, group_name, harness, cwd, permission_mode, created_at, status, "
                         "role) VALUES (?, ?, 'claude', '/', 'auto', '2026-01-01T00:00:00Z', 'stopped', 'coordinator')",
                         (channel, gatherer))
            conn.commit()
        finally:
            conn.close()
        insert(self.m, gatherer, {}, [{"type": "group", "id": f"group:{channel}:first", "properties": {"channel": channel},
                                       "payload": {"group": gatherer}}])
        kept.set_over([channel], over)                             # the platform's record of its node (galaxia.db)

    def over(self, channel):
        return next((r["gatherer"], kept.overs().get(channel)) for r in stored() if r["session_id"] == channel)

    def test_a_folder_s_coordinator_agent_goes_with_it_and_one_over_the_group_stays(self):
        top = folders.make("a", "Work")
        inner = folders.make("a", "Inner", top)
        folders.file("a", ["c1"], inner)
        self.crew("k1", "a", f"folder:{inner}")                   # over a folder that moves
        self.crew("k2", "a", None)                                 # over the group: stays
        got = self.groups.move("a", "b", folder=top)
        self.assertEqual(got["actors"], ["c1", "k1"])
        self.assertEqual((self.members("a"), self.members("b")), (["c3", "k2"], ["c1", "c2", "k1"]))
        self.assertEqual((self.over("k1"), self.over("k2")), (("b", f"folder:{inner}"), ("a", None)))
        [record] = [e for e in self.events("group") if e["properties"]["channel"] == "k1" and "was" in e["payload"]]
        self.assertIsNone(record["payload"].get("folder"))        # in no folder there, as it is in none
        self.assertNotIn("k1", folders.of("b")["filed"])

    def test_a_folder_made_a_group_makes_its_coordinator_agent_the_group_s(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c1"], work)
        self.crew("k1", "a", f"folder:{work}")
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made):
            got = self.groups.split("a", work)
        self.assertEqual(self.over("k1"), (got["group"], None))
        self.assertIn("k1", self.members(got["group"]))

    def test_a_task_moves_whole(self):
        task = tasks.add("a", "c1", ["c3"])
        got = self.groups.move("a", "b", ["c1"])
        self.assertEqual(got["actors"], ["c1", "c3"])
        self.assertEqual(self.members("a"), [])
        self.assertEqual(tasks.stored()["b"]["tasked"], {"c1": task, "c3": task})
        self.assertNotIn("a", tasks.stored())

    def session_row(self, channel, gatherer):
        """A session of the platform's for `channel` in `gatherer` (sessions.py's table): its row names its group too."""
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        try:
            conn.execute(agents_table.SCHEMA)
            have = {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
            for name, kind in agents_table.ADDED:
                if name not in have:
                    conn.execute(f"ALTER TABLE sessions ADD COLUMN {name} {kind}")
            conn.execute("INSERT INTO sessions (session_id, group_name, harness, cwd, permission_mode, created_at, status) "
                         "VALUES (?, ?, 'claude', '/', 'auto', '2026-01-01T00:00:00Z', 'stopped')", (channel, gatherer))
            conn.commit()
        finally:
            conn.close()

    def read_home(self, out):
        """The home as the page reads it (server.py's `read_home`), into `out`."""
        out["home"] = server.Server.read_home(_home_reader(app_host=None))

    def half_moved(self):
        """c1 (a session of the platform's, in a task with c3) moving from a to b, held halfway: ag's records in, the
        platform's rows and the apps not yet (`_rows` first; then the application, told, its own -- as the app host
        takes half a second) -> (the move's thread, the Event that lets it go on)."""
        self.session_row("c1", "a")
        tasks.add("a", "c1", ["c3"])
        halfway, go = threading.Event(), threading.Event()
        rows = groups._rows

        def held(*args):
            halfway.set()
            go.wait(5)
            return rows(*args)
        patch = unittest.mock.patch.object(groups, "_rows", side_effect=held)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(go.set)
        mover = threading.Thread(target=self.groups.move, args=("a", "b", ["c1"]))
        mover.start()
        self.addCleanup(mover.join, 5)
        self.assertTrue(halfway.wait(5))
        return mover, go

    def test_a_home_read_during_a_move_waits_for_all_of_it(self):
        mover, go = self.half_moved()
        got = {}
        reader = threading.Thread(target=self.read_home, args=(got,))
        reader.start()
        reader.join(0.5)
        self.assertTrue(reader.is_alive())                # not listed half moved: c1 in b by ag, in a by its session's row
        go.set()
        mover.join(5)
        reader.join(5)
        self.assertEqual(test_home_db.MergedHomeTest.listed(self, got["home"]), {"a": [], "b": ["c1", "c2", "c3"]})
        self.assertEqual(got["home"]["tasks"], {"b": {"tasks": [{"id": 1, "name": ""}], "tasked": {"c1": 1, "c3": 1}}})

    def test_the_home_says_which_group_each_app_is_in(self):
        srv = _home_reader(app_host=types.SimpleNamespace(groups=lambda: {"x1": "b"}, open_instances=lambda: {}))
        self.assertEqual(server.Server.read_home(srv)["app_groups"], {"x1": "b"})
        srv.app_host = None                               # a platform running no apps
        self.assertEqual(server.Server.read_home(srv)["app_groups"], {})

    def test_a_change_stuck_for_long_stops_no_home_read(self):
        self.half_moved()
        got = {}
        with unittest.mock.patch.object(store_groups, "SETTLE_SECONDS", 0.2), \
                unittest.mock.patch.object(views_home.avatars, "assign", side_effect=lambda h: h):   # none given meanwhile
            self.read_home(got)                           # read all the same, half moved
        self.assertIn("c1", test_home_db.MergedHomeTest.listed(self, got["home"])["b"])

    def test_nothing_of_the_platform_s_changes_when_ag_did_not_take_the_record(self):
        saved.choose("a", "c1", True)
        with unittest.mock.patch.object(store_groups, "insert", side_effect=RuntimeError("no")):     # ag kept nothing
            with self.assertRaises(REFUSED):
                self.groups.move("a", "b", ["c1"])
        self.assertEqual(self.rows("saved"), [("a", "c1")])

    def test_a_folder_named_as_one_where_it_would_go_is_refused_before_anything(self):
        work = folders.make("a", "Work")
        folders.make("b", "work")
        with self.assertRaises(REFUSED):
            self.groups.move("a", "b", folder=work)
        self.assertEqual((self.events("group"), self.members("a")), ([], ["c1", "c3"]))

    def made(self, name):
        """sessions.new_gatherer, as `ag new` makes a group here: its config."""
        os.makedirs(paths.TRACE_DIR, exist_ok=True)
        with open(os.path.join(paths.TRACE_DIR, name + ".toml"), "w") as fh:
            fh.write('policy = "proactive_context_manager"\n')
        return {"name": name}

    def test_a_folder_outside_every_group_is_a_group_of_its_own(self):
        work = folders.make("a", "Work: notes")
        inner = folders.make("a", "Inner", work)
        folders.file("a", ["c1"], work)
        folders.file("a", ["c3"], inner)
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made):
            got = self.groups.split("a", work)
        self.assertEqual(got, {"group": "Work_notes", "actors": ["c1", "c3"], "apps": [], "from": "a"})
        self.assertEqual(titles.stored()["Work_notes"], "Work: notes")          # named as the folder was
        self.assertEqual((self.members("a"), self.members("Work_notes")), ([], ["c1", "c3"]))
        self.assertEqual(folders.of("Work_notes"), {"folders": [{"id": inner, "parent": None, "name": "Inner", "closed": None}],
                                                    "filed": {"c3": inner}})   # the folder gone, what was in it at the top
        self.assertEqual(folders.of("a"), {"folders": [], "filed": {}})
        [moved] = [e for e in self.events("group") if e["payload"]["group"] != e["payload"]["was"]
                   and e["properties"]["channel"] == "c1"]
        self.assertEqual(moved["payload"]["group"], "Work_notes")

    def test_a_new_group_s_name_is_one_no_group_has(self):
        self.assertEqual(groups._group_name("b"), "b_2")
        self.assertEqual(groups._group_name("  ***  "), "group")

    def test_an_app_moves_only_where_its_host_runs(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c1", "app:x1"], work)
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made) as made:
            with self.assertRaises(REFUSED):
                self.groups.split("a", work)
            with self.assertRaises(REFUSED):
                self.groups.move("a", "b", folder=work)
        made.assert_not_called()
        self.assertEqual(self.members("a"), ["c1", "c3"])

    def test_an_actor_on_its_own_is_a_group_of_one(self):
        saved.choose("a", "c1", True)
        work = folders.make("a", "Work")
        folders.file("a", ["c1"], work)
        self.recorded.clear()
        self.assertEqual(self.groups.alone("a", "c1"), {"group": "self:c1", "actors": ["c1"], "apps": [], "from": "a",
                                                   "in": None, "folder": None})
        [(via, [event])] = self.recorded                                    # ag's, as the group it leaves
        self.assertEqual(kept.places(), {})                                 # the list's: at the list's top
        self.assertEqual((via, event["properties"]), ("a", {"channel": "c1"}))
        self.assertEqual({k: event["payload"].get(k) for k in ("group", "was", "folder")}, {"group": "self:c1", "was": "a", "folder": None})
        self.assertEqual((self.members("a"), self.members("self:c1")), (["c3"], ["c1"]))
        self.assertEqual(self.rows("saved"), [("self:c1", "c1")])
        self.assertEqual(folders.of("a")["filed"], {})                     # out of its folder too
        self.assertEqual(placement.alone_names(), ["self:c1"])
        listed = {g["name"]: (g.get("alone", False), [a["channel"] for a in g["agents"]]) for g in view_home.home([])["gatherers"]}
        self.assertEqual(listed["self:c1"], (True, ["c1"]))
        self.assertEqual(listed["a"], (False, ["c3"]))

    def test_a_change_to_what_a_group_holds_counts_as_its_latest_change(self):
        old = "2026-01-01T00:00:00+00:00"
        conn = joined(paths.home_db())
        conn.execute("UPDATE events SET inserted_at = ?", (old,))             # every record so far: long ago
        conn.commit()
        conn.close()
        since = agent_log.seconds(old)
        self.assertEqual({k: v for k, v in placement.changed().items() if k in ("a", "b")}, {"a": since, "b": since})
        self.groups.move("a", "b", ["c1"])                                         # an actor moved from a to b: both changed
        now = placement.changed()
        self.assertGreater(now["a"], since)
        self.assertGreater(now["b"], since)
        listed = {g["name"]: g for g in self.assembled([])["gatherers"]}
        self.assertEqual((listed["a"]["changed"], listed["b"]["changed"]), (now["a"], now["b"]))
        conn = joined(paths.home_db())
        conn.execute("UPDATE events SET inserted_at = ?", (old,))
        conn.commit()
        conn.close()
        placement._kept.clear()                                               # (read again: their times changed under them)
        folders.make("b", "Work")                                             # a folder made in b: b changed, not a
        now = kept.changed()                                                  # (the list's: its folders' rows)
        self.assertNotIn("a", now)
        self.assertGreater(now["b"], since)
        listed = {g["name"]: g for g in self.assembled([])["gatherers"]}
        self.assertEqual((listed["a"]["changed"], listed["b"]["changed"]), (since, now["b"]))

    def test_an_actor_on_its_own_runs_under_the_group_it_left_and_comes_back(self):
        self.groups.alone("a", "c1")
        self.assertEqual(store_groups.launch_group("c1", "self:c1"), "a")         # ag runs it in a group of the home
        self.assertEqual(store_groups.launch_group("c3", "a"), "a")
        self.groups.move("self:c1", "b", ["c1"])
        self.assertEqual((self.members("b"), placement.alone_names()), (["c1", "c2"], []))

    def test_an_actor_is_not_taken_out_with_others_of_its_task_nor_the_coordinator(self):
        tasks.add("a", "c1", ["c3"])
        with self.assertRaises(REFUSED):
            self.groups.alone("a", "c1")
        with unittest.mock.patch.object(sessions, "stored", return_value=[Listed(Agent(
                id="c3", group="a", harness="claude", cwd="/", permission_mode="auto", created_at="", role="coordinator"))]):
            with self.assertRaises(REFUSED):
                self.groups.alone("a", "c3")
        with self.assertRaises(REFUSED):
            self.groups.alone("a", "c2")                                         # b's, not a's
        self.assertEqual(self.members("a"), ["c1", "c3"])

    def test_what_is_written_of_an_actor_on_its_own_goes_through_ag_as_the_group_it_left(self):
        """ag keeps a config for the home's groups, and would make one -- a gatherer -- for `self:<channel>`."""
        self.groups.alone("a", "c1")
        self.assertEqual((store_groups.runs_under("self:c1"), store_groups.runs_under("b")), ("a", "b"))
        ran = []

        def wrote(home, group, *rest, then=None, **kw):            # the log's writer, as each asks it: `put`'s group
            ran.append(group() if callable(group) else group)      # said on its own thread
            return []
        with unittest.mock.patch.object(writer, "insert", side_effect=wrote), \
                unittest.mock.patch.object(writer, "put", side_effect=wrote), \
                unittest.mock.patch.object(actions, "ENABLED", True):
            REAL_INSERT("self:c1", [])
            actions.record("self:c1", "c1", [{"type": "chat_sent", "payload": {}}], wait=True)
            actions.record("self:c1", "c1", [{"type": "chat_sent", "payload": {}}])
            naming.record("self:c1", "c1", "Alone")
        self.assertEqual(ran, ["a", "a", "a", "a"])
        host = app_host.AppHost(0, write=lambda g, *rest: ran.append(g))
        self.addCleanup(host.close)
        host._write_one(("self:c1", {}, [{"type": "app_attached"}], []))
        self.assertEqual(ran[-1], "a")

    def sessions_here(self):
        started = sessions.Sessions()
        self.addCleanup(started.close)
        return started

    def test_an_actor_started_on_its_own_is_one_before_its_first_call(self):
        """Its record is in before ag's first of the conversation, which ag writes only when it has none: so its first
        call is built with its own context alone, and it is listed on its own from the start."""
        started = self.sessions_here()
        s = groups.start_alone(started, "b", self.tmp.name, "claude")
        sid = s.id
        self.assertEqual((s.group, s.cwd, s.harness), ("self:" + sid, os.path.abspath(self.tmp.name), "claude"))
        [(via, [event])] = self.recorded                                   # one call to ag, as the group it runs under
        self.assertEqual((via, event["properties"]), ("b", {"channel": sid}))
        self.assertEqual(event["payload"], {"group": "self:" + sid, "under": "b", "name": ""})
        self.assertNotIn("was", event["payload"])                          # from no group: told of no move
        self.assertEqual((self.members("self:" + sid), self.members("b")), ([sid], ["c2"]))
        self.assertEqual(store_groups.launch_group(sid, "self:" + sid), "b")    # ag runs it in the group it was started under
        listed = {g["name"]: (g.get("alone", False), sorted(a["channel"] for a in g["agents"]))
                  for g in view_home.home(started.list())["gatherers"]}
        self.assertEqual(listed["self:" + sid], (True, [sid]))
        self.assertEqual(listed["b"], (False, ["c2"]))

    def test_started_on_its_own_from_the_page_with_its_harness_and_permission_mode(self):
        """POST /api/sessions {alone: true}: the harness and permission mode the page names, each where it belongs."""
        import json
        from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI
        from galaxia.agents.knowledge import feed
        from application_layer.server.api import sessions as routes
        started = self.sessions_here()
        agents = LocalAgentAPI(AgentParts(sessions=started, hub=feed.Hub()))
        got = routes.start(agents, {"gatherer": "b", "cwd": self.tmp.name, "harness": "claude",
                                    "permission_mode": "acceptEdits", "model": "sonnet", "alone": True})
        self.assertEqual(got.status_code, 200)
        sid = json.loads(got.body)["session_id"]
        [row] = map(session_of, started.list())
        self.assertEqual((row["gatherer"], row["harness"], row["permission_mode"], row["model"]),
                         ("self:" + sid, "claude", "acceptEdits", "sonnet"))
        got = routes.start(agents, {"gatherer": "b", "cwd": self.tmp.name, "harness": "claude",
                                    "permission_mode": "plan"})
        row = next(session_of(r) for r in started.list() if r.agent.id == json.loads(got.body)["session_id"])
        self.assertEqual((row["gatherer"], row["harness"], row["permission_mode"]), ("b", "claude", "plan"))   # in a group too

    def test_a_coordinator_agent_over_everything_is_a_group_of_one_reading_every_group(self):
        def record(group, channel, events, wait=False):                    # in ag's database: as the agent layer puts it
            self.insert(group, [{**e, "properties": {"channel": channel}} for e in events])
        with unittest.mock.patch.object(actions, "record", side_effect=record):
            sid = crews.start(self.agents, "all", self.tmp.name, "claude")["session_id"]
        self.assertEqual((self.members("self:" + sid), self.members("a")), ([sid], ["c1", "c3"]))
        role = roles.recorded("self:" + sid, sid)                   # in ag's database, before its first call
        self.assertEqual(role, {"role": "coordinator", "private": True, "reads": ["a", "b"]})
        self.assertEqual(self.agents.scopes()[sid], Scope(all=True, label="everything"))
        self.recorded.clear()
        with unittest.mock.patch.object(actions, "record") as wrote:
            coordination.Coordination(self.registry, watch=False, records=view_actors.Records())._mark_roles()    # a new platform: read, not again
        wrote.assert_not_called()
        listed = {g["name"]: g for g in self.assembled(self.registry.list())["gatherers"]}
        [a] = listed["self:" + sid]["agents"]
        self.assertEqual((a["role"], a["over"], listed["self:" + sid].get("alone")), ("coordinator", "all", True))
        self.assertEqual(crews.start(self.agents, "all")["session_id"], sid)        # one a node

    def test_a_coordinator_s_role_record_says_its_scope_whichever_marks_it_last(self):
        """Its start's thread and `set_scope` both put in its role record (`_mark_roles`): the start's, having read the
        scopes before the scope was set and held up there, writes nothing after the scope's record -- the record its
        channel ends with names the groups its scope covers, which its policy shows it."""
        def record(group, channel, events, wait=False):
            self.insert(group, [{**e, "properties": {"channel": channel}} for e in events])
        crew = self.agents.parts.coordination
        read, go = threading.Event(), threading.Event()
        scopes_now = coordination.Coordination.scopes

        def held_up(this, rows=None):                                       # the start's thread: held after its read
            got = scopes_now(this, rows)
            if threading.current_thread().name == "ag-private":
                read.set()
                go.wait(10)
            return got
        with unittest.mock.patch.object(actions, "record", side_effect=record), \
                unittest.mock.patch.object(coordination.Coordination, "scopes", held_up):
            sid = crew.start("a", self.tmp.name, "claude", alone=True).id
            self.assertTrue(read.wait(10))
            marking = [t for t in threading.enumerate() if t.name == "ag-private"]
            setting = threading.Thread(target=self.agents.set_scope, args=(sid, Scope(all=True, label="everything")))
            setting.start()
            setting.join(1.0)                                               # set (or waiting its turn to mark)
            go.set()
            for t in marking + [setting]:
                t.join(10)
        want = {"role": "coordinator", "private": True, "reads": ["a", "b"]}
        self.assertEqual(roles.recorded("self:" + sid, sid), want)
        self.assertEqual(crew.marked[sid], want)

    def test_listed_on_its_own_while_its_record_is_still_being_written(self):
        started = self.sessions_here()
        sid = started.create("a", self.tmp.name, harness="claude", alone=True).id
        listed = {g["name"]: (g.get("alone", False), sorted(a["channel"] for a in g["agents"]))
                  for g in view_home.home(started.list())["gatherers"]}
        self.assertEqual(listed["self:" + sid], (True, [sid]))
        self.assertEqual(listed["a"], (False, ["c1", "c3"]))

    def test_forgotten_before_its_first_message_it_is_listed_nowhere(self):
        started = self.sessions_here()
        sid = groups.start_alone(started, "a", self.tmp.name, "claude").id
        started.discard(sid)
        self.assertEqual(placement.alone_names(), ["self:" + sid])              # its record stays: ag keeps every event
        self.assertNotIn("self:" + sid, [g["name"] for g in view_home.home(started.list())["gatherers"]])

    def test_not_started_on_its_own_when_ag_does_not_take_its_record(self):
        started = self.sessions_here()
        with unittest.mock.patch.object(store_groups, "insert", side_effect=RuntimeError("no")):
            with self.assertRaises(REFUSED):
                groups.start_alone(started, "a", self.tmp.name, "claude")
        self.assertEqual(started.list(), [])

    def test_started_on_its_own_on_a_harness_that_names_its_session_at_its_first_call(self):
        """Codex and agy pick their session's id at their first call, but a session started here is kept under the
        platform's id from that call on (`ag --channel`): its record goes into that channel before then."""
        started = self.sessions_here()
        for harness in ("codex", "antigravity"):
            self.recorded.clear()
            s = groups.start_alone(started, "b", self.tmp.name, harness)
            sid = s.id
            [(via, [event])] = self.recorded
            self.assertEqual((s.group, s.harness, via, event["properties"]), ("self:" + sid, harness, "b",
                                                                               {"channel": sid}))
            self.assertEqual(sessions.channel_of(s), sid)

    def test_refused_under_no_group(self):
        started = self.sessions_here()
        for under in ("nowhere", "self:c1"):
            with self.assertRaises(REFUSED):
                groups.start_alone(started, under, self.tmp.name, "claude")
        self.assertEqual((started.list(), self.recorded), ([], []))

    def test_refused_for_no_such_group_or_its_own(self):
        for to in ("a", "nowhere"):
            with self.assertRaises(REFUSED):
                self.groups.plan("a", to, ["c1"])

    def test_a_folder_made_outside_every_group_is_a_group_named_as_typed(self):
        shelf = gatherer_folders.make("Shelf")
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made):
            self.assertEqual(self.groups.make("  Paper   figures "), {"group": "Paper_figures", "title": "Paper figures"})
            self.assertEqual(self.groups.make("b", shelf), {"group": "b_2", "title": "b"})    # in a folder of groups
            for bad, under in (("a/b", None), ("", None), ("x", 999)):
                with self.assertRaises(REFUSED):
                    self.groups.make(bad, under)
        self.assertEqual(titles.stored(), {"Paper_figures": "Paper figures", "b_2": "b"})
        self.assertEqual(gatherer_folders.stored()["filed"], {"b_2": shelf})
        self.assertEqual(store_groups.group_names(), ["Paper_figures", "a", "b", "b_2"])

    def test_a_group_dropped_into_another_is_a_folder_of_it_with_everything_in_it(self):
        work = folders.make("a", "Work")
        inner = folders.make("a", "Inner", work)
        folders.file("a", ["c3"], work)
        self.crew("k1", "a", f"folder:{work}")                    # over a folder of it: still over that folder
        self.crew("k2", "a", None)                                 # over the group: over the folder it becomes
        saved.choose("a", "c1", True)
        titles.give("a", "Group A")
        self.recorded.clear()
        got = self.groups.merge("a", "b")
        self.assertEqual(len(self.recorded), 1)                    # the agent layer's records (the list's: its own)
        fid = got["folder"]
        self.assertEqual((got["group"], got["name"], got["actors"]), ("b", "Group A", ["c1", "c3", "k1", "k2"]))
        self.assertEqual((self.members("a"), self.members("b")), ([], ["c1", "c2", "c3", "k1", "k2"]))
        tree = folders.of("b")
        self.assertEqual({f["name"]: f["parent"] for f in tree["folders"]}, {"Group A": None, "Work": fid, "Inner": work})
        self.assertIn(inner, {f["id"] for f in tree["folders"]})  # its folders keep their ids
        self.assertEqual(tree["filed"], {"c1": fid, "c3": work})   # at its top: in the new folder; else where it was
        self.assertEqual((self.over("k1"), self.over("k2")), (("b", f"folder:{work}"), ("b", f"folder:{fid}")))
        self.assertEqual(self.rows("saved"), [("b", "c1")])
        said = {e["properties"]["channel"]: e["payload"] for e in self.events("group") if e["payload"].get("was") == "a"}
        self.assertEqual((said["c1"]["group"], said["c1"]["was_name"]), ("b", "Group A"))
        self.assertIsNone(said["k2"].get("folder"))                # a coordinator agent is in no folder
        self.assertEqual(merges.stored(), {"a": "b"})
        self.assertEqual(store_groups.group_names(), ["b"])             # gone from the list, its directory kept
        self.assertEqual(store_groups.group_names(every=True), ["a", "b"])
        self.assertEqual(folders.of("a"), {"folders": [], "filed": {}})

    def test_a_merge_plan_changes_nothing_and_its_folder_takes_a_name_free_there(self):
        inbox = folders.make("b", "Inbox")
        folders.make("b", "A", inbox)
        folders.make("b", "a")
        got = self.groups.merge_plan("a", "b")
        self.assertEqual((got["folder"], got["actors"], got["before"]), ("a 2", 2, {"a": 2, "b": 1}))
        self.assertEqual(self.groups.merge_plan("a", "b", inbox)["folder"], "a 2")
        self.assertEqual(self.groups.merge_plan("a", "b", folders.make("b", "Other"))["folder"], "a")
        self.assertEqual((self.events("group"), self.members("a")), ([], ["c1", "c3"]))

    def test_an_actor_never_called_goes_too(self):
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        try:
            with conn:
                conn.execute(agents_table.SCHEMA)
                conn.execute("INSERT INTO sessions (session_id, group_name, harness, cwd, permission_mode, created_at, "
                             "status) VALUES ('c9', 'a', 'claude', '/', 'auto', 'now', 'idle')")
        finally:
            conn.close()
        self.groups.merge("a", "b")
        self.assertIn("c9", self.members("b"))                     # its record in before its first call
        self.assertEqual(next(r["gatherer"] for r in stored() if r["session_id"] == "c9"), "b")

    def test_an_actor_on_its_own_that_left_a_merged_group_runs_under_the_group_it_went_into(self):
        self.groups.alone("a", "c1")
        self.groups.merge("a", "b")
        self.assertEqual(store_groups.launch_group("c1", "self:c1"), "b")

    def test_a_merge_refused_changes_nothing(self):
        saved.choose("a", "c1", True)
        for gatherer, to, into in (("a", "a", None), ("a", "nope", None), ("a", "b", 999)):
            with self.assertRaises(REFUSED):
                self.groups.merge(gatherer, to, into)
        self.groups.alone("a", "c3")
        for gatherer, to in (("self:c3", "b"), ("b", "self:c3")):
            with self.assertRaises(REFUSED):
                self.groups.merge(gatherer, to)
        with unittest.mock.patch.object(store_groups, "insert", side_effect=RuntimeError("no")):     # ag kept nothing
            with self.assertRaises(REFUSED):
                self.groups.merge("a", "b")
        self.assertEqual((self.members("a"), self.rows("saved"), merges.stored()), (["c1"], [("a", "c1")], {}))
        self.assertEqual(store_groups.group_names(), ["a", "b"])


    # ---- groups inside another group's folder (groups.py's `place`, `own`, `above`): the Notes design "Groups:
    # folders, defaults and Manage groups"

    def test_a_group_placed_in_another_s_folder_keeps_its_own_group(self):
        work = folders.make("a", "Work")
        shelf = gatherer_folders.make("Shelf")
        gatherer_folders.file(["b"], shelf)
        self.assertEqual(list_groups.place(self.agents, "b", "a", work), {"group": "b", "in": "a", "folder": work})
        self.assertEqual(list_groups.places(self.agents), {"b": {"in": "a", "folder": work}})
        self.assertEqual(self.assembled([])["places"], {"b": {"in": "a", "folder": work}})
        self.assertEqual((self.members("a"), self.members("b")), (["c1", "c3"], ["c2"]))   # no one shares anew
        self.assertEqual(gatherer_folders.stored()["filed"], {})                            # out of its folder of groups
        self.assertEqual(folders.of("a")["filed"], {})                                      # no actor of `a`'s
        list_groups.place(self.agents, "b", "a")                                                              # at `a`'s top
        self.assertEqual(list_groups.places(self.agents), {"b": {"in": "a", "folder": None}})
        list_groups.place(self.agents, "b", None)                                                             # back at the list's top
        self.assertEqual(list_groups.places(self.agents), {})

    def test_a_place_refused_changes_nothing(self):
        list_groups.place(self.agents, "b", "a")
        self.groups.alone("a", "c3")
        for gatherer, to, into in (("a", "b", None), ("a", "a", None), ("b", "nope", None), ("nope", "a", None),
                                   ("b", "a", 999), ("a", "self:c3", None)):
            with self.assertRaises(REFUSED):                                       # inside itself, ...
                list_groups.place(self.agents, gatherer, to, into)
        self.assertEqual(list_groups.places(self.agents), {"b": {"in": "a", "folder": None}})

    def test_a_folder_given_its_own_group_stays_where_it_is_with_its_group_s_settings(self):
        work = folders.make("a", "Work")
        figures = folders.make("a", "Figures", work)
        folders.file("a", ["c3"], figures)
        with open(os.path.join(paths.TRACE_DIR, "a" + ".toml"), "w") as fh:
            fh.write('# The gatherer a: its policy\npolicy = "proactive_context_manager"\npollers = []\n')
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made):
            got = self.groups.own("a", figures)
        self.assertEqual((got["group"], got["actors"], got["in"], got["folder"]), ("Figures", ["c3"], "a", work))
        self.assertEqual((self.members("a"), self.members("Figures")), (["c1"], ["c3"]))
        self.assertEqual(list_groups.places(self.agents), {"Figures": {"in": "a", "folder": work}})
        with open(os.path.join(paths.TRACE_DIR, "Figures" + ".toml")) as fh:
            self.assertEqual(fh.read(), '# The group Figures: its policy\npolicy = "proactive_context_manager"\npollers = []\n')

    def test_a_group_placed_in_a_folder_goes_back_into_that_group_as_a_folder_there(self):
        work = folders.make("a", "Work")
        list_groups.place(self.agents, "b", "a", work)
        got = self.groups.above("b")
        self.assertEqual((got["group"], self.members("a"), self.members("b")), ("a", ["c1", "c2", "c3"], []))
        self.assertEqual(next(f for f in folders.of("a")["folders"] if f["id"] == got["folder"])["parent"], work)
        self.assertEqual(list_groups.places(self.agents), {})
        with self.assertRaises(REFUSED):                                           # placed nowhere
            self.groups.above("a")

    def test_an_actor_on_its_own_stays_in_its_folder_and_joins_its_group_again(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c1"], work)
        got = self.groups.alone("a", "c1", here=True)
        self.assertEqual((got["group"], got["in"], got["folder"]), ("self:c1", "a", work))
        self.assertEqual((self.members("a"), self.members("self:c1")), (["c3"], ["c1"]))
        self.assertEqual(list_groups.places(self.agents), {"self:c1": {"in": "a", "folder": work}})
        self.groups.move("self:c1", "a", ["c1"], into=work)                                       # its folder's group again
        self.assertEqual((self.members("a"), folders.of("a")["filed"]), (["c1", "c3"], {"c1": work}))
        self.assertEqual(list_groups.places(self.agents), {})

    def test_a_group_inside_another_s_folder_is_under_that_folder_for_its_coordinator_agents(self):
        work = folders.make("a", "Work")
        list_groups.place(self.agents, "b", "a", work)
        self.groups.alone("a", "c3")
        tree = coordinators.Tree(store_groups.group_names())
        self.assertEqual(tree.place("b", "c2"), ["all", "group:a", f"folder:{work}", "group:b"])
        self.assertEqual(coordinators.common([tree.place("a", "c1"), tree.place("b", "c2")]), ["all", "group:a"])
        self.assertEqual(tree.place("self:c3", "c3"), [])                     # on its own: under no coordinator agent
        actions.insert("a", [list_groups._placed("a", "b", None)])            # a ring (`place` refuses one): each at its own place
        self.assertEqual(coordinators.Tree(store_groups.group_names()).place("b", "c2")[-1], "group:b")

    def test_a_group_placed_in_a_folder_goes_where_the_folder_goes(self):
        work = folders.make("a", "Work")
        inner = folders.make("a", "Inner", work)
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made):
            self.made("x")
            list_groups.place(self.agents, "x", "a", inner)
            self.groups.move("a", "b", folder=work)                                               # its folder to `b`
            self.assertEqual(list_groups.places(self.agents), {"x": {"in": "b", "folder": inner}})
            list_groups.place(self.agents, "x", "b", work)
            got = self.groups.split("b", work)                                                    # its folder made a group
            self.assertEqual(list_groups.places(self.agents), {"x": {"in": got["group"], "folder": None}})
            self.groups.merge(got["group"], "a")                                                  # that group merged
            [merged] = [f for f in folders.of("a")["folders"] if f["name"] == "Work"]
            self.assertEqual(list_groups.places(self.agents), {"x": {"in": "a", "folder": merged["id"]}})


class GroupAdminTest(unittest.TestCase):
    """`galaxia groups` (group_admin.py): groups `a` (c1, c3) and `b` (c2), changed by name, each change said first --
    GroupsTest's home, without its tests."""

    setUp, insert, members, made = GroupsTest.setUp, GroupsTest.insert, GroupsTest.members, GroupsTest.made

    def ask(self, **body):
        return group_admin.manage(self.agents, body)

    def test_the_list_says_where_each_group_and_actor_on_its_own_is(self):
        work = folders.make("a", "Work")
        titles.give("a", "Group A")
        list_groups.place(self.agents, "b", "a", work)
        folders.file("a", ["c1"], work)
        self.groups.alone("a", "c1", here=True)
        said = self.ask(op="list")["said"]
        self.assertIn("- Group A (a): 1 actor", said)
        self.assertIn("  - b (b), in Group A/Work: 1 actor, a group of its own", said)
        self.assertIn('  - c1 "c1 question 2", in Group A/Work: on its own', said)
        self.assertNotIn("- b (b): 1 actor", said)                              # not at the top as well
        shown = self.ask(op="show", group="Group A")["said"]
        self.assertIn("- inside Group A/Work: the group b (1 actor)", shown)

    def test_a_folder_given_its_own_group_by_its_path_said_first(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c3"], work)
        got = self.ask(op="folder", path="a/work", to="own", dry_run=True)        # names: whatever their case
        self.assertFalse(got["done"])
        self.assertEqual(got["said"][1], "Its actor stops sharing context with the 1 other actor of a; it rebuilds its "
                                         "context at its next call.")
        self.assertEqual(self.members("a"), ["c1", "c3"])                         # nothing done
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made):
            got = self.ask(op="folder", path="a/Work", to="own")
        self.assertTrue(got["done"])
        self.assertEqual((self.members("Work"), list_groups.places(self.agents)), (["c3"], {"Work": {"in": "a", "folder": None}}))
        with self.assertRaises(REFUSED):                                # a group already
            self.ask(op="folder", path="a/Work", to="own")
        got = self.ask(op="folder", path="a/Work", to="parent")                    # its path goes through the group
        self.assertEqual((self.members("a"), list_groups.places(self.agents)), (["c1", "c3"], {}))
        with self.assertRaises(REFUSED):                                # at the top: none above it
            self.ask(op="folder", path="b", to="parent")

    def test_an_actor_on_its_own_in_its_folder_and_back(self):
        work = folders.make("a", "Work")
        folders.file("a", ["c1"], work)
        self.ask(op="actor", actor="c1", to="alone")
        self.assertEqual(list_groups.places(self.agents), {"self:c1": {"in": "a", "folder": work}})
        with self.assertRaises(REFUSED):
            self.ask(op="actor", actor="c1", to="alone")
        self.ask(op="actor", actor="c1", to="folder")
        self.assertEqual((self.members("a"), folders.of("a")["filed"]), (["c1", "c3"], {"c1": work}))
        self.groups.alone("a", "c1")                                                   # at the list's top: no folder
        with self.assertRaises(REFUSED):
            self.ask(op="actor", actor="c1", to="folder")
        with self.assertRaises(REFUSED):                                # no such actor
            self.ask(op="actor", actor="zz", to="alone")

    def test_a_group_merged_or_kept_inside_another_s_folder_and_renamed(self):
        work = folders.make("a", "Work")
        self.assertIn("keeping its own group", self.ask(op="merge", group="b", into="a", folder="Work", keep=True)["said"][0])
        self.assertEqual(list_groups.places(self.agents), {"b": {"in": "a", "folder": work}})
        got = self.ask(op="merge", group="b", into="a", folder="Work", dry_run=True)
        self.assertIn("becomes a folder of a, named b, in a/Work", got["said"][0])
        self.assertEqual(self.members("b"), ["c2"])
        self.ask(op="merge", group="b", into="a")
        self.assertEqual(self.members("a"), ["c1", "c2", "c3"])
        self.ask(op="rename", group="a", title="Lab")
        self.assertEqual(titles.stored()["a"], "Lab")
        for bad in ({"op": "show", "group": "nope"}, {"op": "folder", "path": "a/Nope", "to": "own"}, {"op": "nope"}):
            with self.assertRaises(REFUSED):
                self.ask(**bad)


class GroupsCliTest(unittest.TestCase):
    """galaxia/cli/groups.py: what it asks the platform, and what it prints."""

    def run_cli(self, *argv, said=("It is said.",)):
        from galaxia.cli import actors as cli_actors, groups as cli
        out = []
        with unittest.mock.patch.object(cli_actors, "platform_url", return_value="http://d"), \
                unittest.mock.patch.object(cli_actors, "ask", return_value={"said": list(said)}) as ask, \
                unittest.mock.patch("builtins.print", side_effect=lambda *a, **k: out.append(" ".join(map(str, a)))):
            code = cli.main(list(argv))
        return code, ask.call_args, out

    def test_each_command_asks_the_platform_and_prints_what_it_says(self):
        code, call, out = self.run_cli()
        self.assertEqual((code, call.args, call.kwargs, out), (0, ("http://d", "manage", {"op": "list", "dry_run": False}),
                                                               {"api": "groups"}, ["It is said."]))
        _, call, out = self.run_cli("--dry-run", "folder", "making_ag/Work", "own")
        self.assertEqual(call.args[2], {"op": "folder", "path": "making_ag/Work", "to": "own", "dry_run": True})
        self.assertEqual(out, ["It is said.", "Nothing changed (--dry-run)."])
        _, call, _ = self.run_cli("merge", "b", "a", "--folder", "Work", "--keep")
        self.assertEqual(call.args[2], {"op": "merge", "group": "b", "into": "a", "folder": "Work", "keep": True,
                                        "dry_run": False})
        _, call, _ = self.run_cli("actor", "c1", "alone", "--dry-run")
        self.assertTrue(call.args[2]["dry_run"])
        _, call, _ = self.run_cli("actor", "c1", "alone")
        self.assertEqual(call.args[2], {"op": "actor", "actor": "c1", "to": "alone", "dry_run": False})


class FoldersInHomeTest(GroupsTest):
    """The folder tree kept in the platform's database (folders/kept.py): its folders, and what is filed in them."""

    test_a_plan_says_who_moves_and_changes_nothing = test_a_move_is_one_call_to_ag = None     # GroupsTest's, run there
    test_an_actor_moved_is_in_its_new_group_with_its_rows = test_a_folder_moves_with_its_folders_and_every_actor_in_them = None
    test_a_task_moves_whole = test_nothing_of_the_platform_s_changes_when_ag_did_not_take_the_record = None
    test_a_folder_named_as_one_where_it_would_go_is_refused_before_anything = None
    test_refused_for_no_such_group_or_its_own = test_refused_with_a_database_per_gatherer = None
    test_a_folder_outside_every_group_is_a_group_of_its_own = test_a_new_group_s_name_is_one_no_group_has = None
    test_an_app_does_not_move_between_groups = None
    test_an_actor_on_its_own_is_a_group_of_one = test_an_actor_on_its_own_runs_under_the_group_it_left_and_comes_back = None
    test_an_actor_is_not_taken_out_with_others_of_its_task_nor_the_coordinator = None

    def kept_in_agents_db(self):
        """The folder tables of the agent layer's database: none -- the list's are the platform's (step 21)."""
        if not os.path.exists(store.path()):
            return []
        conn = sqlite3.connect(store.path())
        try:
            return [t for t in ("folders", "filed", "gatherer_folders", "gatherers_filed") if store.has(conn, t)]
        finally:
            conn.close()

    def test_the_tree_is_kept_in_the_platform_s_database_not_as_records(self):
        work = folders.make("a", "Work")
        inner = folders.make("a", "Inner", work)
        folders.file("a", ["c1"], inner)
        folders.rename("a", work, "Jobs")
        self.assertEqual(folders.of("a"), {"folders": [{"id": inner, "parent": work, "name": "Inner", "closed": None},
                                                       {"id": work, "parent": None, "name": "Jobs", "closed": None}],
                                           "filed": {"c1": inner}})
        self.assertEqual(folders.of("b"), {"folders": [], "filed": {}})
        self.assertEqual(self.kept_in_agents_db(), [])
        self.assertEqual((self.events("folder"), self.events("group")), ([], []))       # nothing in the log
        from application_layer.server import store as platform_store
        conn = sqlite3.connect(platform_store.path())
        try:
            self.assertEqual(conn.execute("SELECT id, group_name, parent, name FROM folders ORDER BY id").fetchall(),
                             [(work, "a", None, "Jobs"), (inner, "a", work, "Inner")])
            self.assertEqual(conn.execute("SELECT group_name, channel, folder FROM filed").fetchall(), [("a", "c1", inner)])
        finally:
            conn.close()

    def test_filing_an_actor_keeps_its_group(self):
        work = folders.make("a", "Work")
        before = kept.changed().get("a", 0)
        folders.file("a", ["c1"], work)
        self.assertEqual(self.events("group"), [])                       # no move: nothing rebuilt, nothing recorded
        self.assertEqual(kept.records().placed["c1"], ("a", work))
        self.assertGreaterEqual(kept.changed()["a"], before)             # what the group holds changed
        self.assertEqual(self.members("a"), ["c1", "c3"])
        folders.file("a", ["c1"], None)
        self.assertNotIn("c1", kept.records().placed)
        self.assertEqual(folders.of("a")["filed"], {})

    def test_a_folder_deleted_moves_its_actors_up_and_its_id_is_not_used_again(self):
        work = folders.make("a", "Work")
        inner = folders.make("a", "Inner", work)
        folders.file("a", ["c1"], inner)
        folders.delete("a", inner)
        self.assertEqual(folders.of("a"), {"folders": [{"id": work, "parent": None, "name": "Work", "closed": None}],
                                           "filed": {"c1": work}})
        self.assertGreater(folders.make("a", "Next"), inner)

    def test_an_app_in_a_folder_is_no_conversation(self):
        work = folders.make("a", "Work")
        folders.file("a", ["app:x1"], work)
        self.assertEqual(folders.of("a")["filed"], {"app:x1": work})
        self.assertEqual(self.members("a"), ["c1", "c3"])                 # not one of the group's channels
        self.assertEqual(kept.records().placed["app:x1"], ("a", work))    # kept by its key
        folders.file("a", ["app:x1"], None)
        self.assertEqual(folders.of("a")["filed"], {})
        self.assertEqual(kept.records().placed["app:x1"], ("a", None))    # at its group's top: still the group's

    def test_a_folder_closed_and_reopened(self):
        work = folders.make("a", "Work")
        folders.mark("a", work, True)
        self.assertIsNotNone(folders.of("a")["folders"][0]["closed"])
        folders.reopen("a", work)
        self.assertIsNone(folders.of("a")["folders"][0]["closed"])

    def test_nothing_is_kept_when_the_database_does_not_take_a_change(self):
        work = folders.make("a", "Work")
        with unittest.mock.patch.object(kept.store, "transaction", side_effect=sqlite3.OperationalError("locked")):
            with self.assertRaises(folders.FolderError):
                folders.rename("a", work, "Jobs")
            with self.assertRaises(folders.FolderError):
                folders.make("a", "Other")
        self.assertEqual([f["name"] for f in folders.of("a")["folders"]], ["Work"])


class GroupAppsTest(GroupsTest):
    """Apps of a task or a folder that moves: `pages` (many instances) goes with it, `board` (one per group) stays;
    `news` (one per group too) goes with its own agent, an actor it started."""

    def setUp(self):
        super().setUp()
        src = os.path.join(self.tmp.name, "apps-src")
        for name, mode in (("pages", "many"), ("board", "one"), ("news", "one")):
            write_app(src, name, NOTES.replace("notes", name).replace('instances = "per-folder"', f'instances = "{mode}"')
                      .replace('access = "group"', 'access = "task"'))     # apps of their tasks' agents
        patch = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: src})
        patch.start()
        self.addCleanup(patch.stop)
        self.host = app_host.AppHost(0, write=insert_here)
        self.addCleanup(self.host.close)
        placed = unittest.mock.patch.object(tool_gateway, "HOST", self.host)
        placed.start()
        self.addCleanup(placed.stop)
        self.folder = tempfile.mkdtemp(dir=self.tmp.name)

    def test_a_group_read_first_after_a_change_has_it_though_its_record_is_still_being_written(self):
        """In the one database a group's first read (`_load`) reads every group's app records: what the host let go of
        just before -- an agent detached, an instance closed -- whose record its writer has not written yet, stays let
        go (each write slowed here: on a slow machine, as on CI, the read came first and brought them back)."""
        host = app_host.AppHost(0, write=lambda *a: (time.sleep(0.2), insert_here(*a)))
        self.addCleanup(host.close)
        page = host.open("pages", "a", self.folder)
        shut = host.open("pages", "a", self.folder)
        for c in ("c1", "c3"):
            host.attach("a", page.id, c)
        host.flush()
        host.detach("a", page.id, "c3")
        host.close_instance("a", shut.id)
        self.assertEqual(host.instances_of("b"), [])                                  # b's first read: every record
        self.assertEqual(host.agents_of(host.instance("a", page.id)), ["c1"])
        self.assertEqual([i.id for i in host.instances_of("a")], [page.id])

    def test_every_group_s_apps_read_once_in_the_one_database(self):
        """The page's first list of every group's apps (`load_groups`) reads the one database's records once, not once
        a group -- each group's read is every group's -- and each group is counted read, its listeners told."""
        page = self.host.open("pages", "a", self.folder)
        board = self.host.open("board", "b", self.folder)
        self.host.flush()
        again = app_host.AppHost(0, write=insert_here)
        self.addCleanup(again.close)
        reads, told = [], []
        real = again._host_records
        again._host_records = lambda g: reads.append(g) or real(g)
        again.loaded_then = told.append
        again.load_groups(["a", "b", "c"])
        self.assertEqual((len(reads), told), (1, ["a", "b", "c"]))
        self.assertEqual(again.groups(), {page.id: "a", board.id: "b"})
        again.load_groups(["a", "b", "c"])                                # once a process
        self.assertEqual(len(reads), 1)

    def test_an_app_of_a_task_that_moves_goes_with_it_and_its_actors_keep_it(self):
        page = self.host.open("pages", "a", self.folder)
        for c in ("c1", "c3"):
            self.host.attach("a", page.id, c)                             # c3: using it, in no task with it
        tasks.add("a", "c1", ["app:" + page.id])
        work = folders.make("a", "Work")
        folders.file("a", ["c1", "app:" + page.id], work)
        plan = self.groups.plan("a", "b", ["c1"])
        self.assertEqual((plan["actors"], [x["id"] for x in plan["apps"]]), (["c1"], [page.id]))
        self.assertEqual(self.groups.move("a", "b", folder=work)["apps"], [page.id])
        self.assertEqual([i.id for i in self.host.instances_of("b")], [page.id])     # listed and reached in b
        self.assertEqual(self.host.instances_of("a"), [])
        self.assertEqual(self.host.groups(), {page.id: "b"})                    # the home's `app_groups`: the list's
        self.assertEqual([i.id for i in self.host.attached_to("b", "c1")], [page.id])
        self.assertEqual(self.host.agents_of(self.host.instance("b", page.id)), ["c1"])   # c3, staying, let go
        self.assertEqual(folders.of("b")["filed"].get("app:" + page.id), work)        # still in its folder
        self.assertEqual(tasks.stored()["b"]["tasked"]["app:" + page.id], tasks.stored()["b"]["tasked"]["c1"])
        self.host.flush()
        again = app_host.AppHost(0, write=insert_here)                    # read back from the one database
        self.addCleanup(again.close)
        self.assertEqual([i.id for i in again.instances_of("b")], [page.id])
        self.assertEqual(again.agents_of(again.instance("b", page.id)), ["c1"])

    def as_the_server(self):
        """The app host wired as the server wires it (server.py): what follows a group's first read (task_links.py's
        `on_load`: once, its items sharing an app made one task) and a change of its instances (access.py's `settle`),
        every agent one that has had a call -> what the agents are told, [(channel, text)], as it is told."""
        told = []
        self.host.loaded_then, self.host.attachable = task_links.on_load, task_links.attachable
        self.host.may_use, self.host.changed = access.may_use, access.settle
        for patch in (unittest.mock.patch.object(access, "STARTED", lambda g, c: True),
                      unittest.mock.patch.object(self.host, "tell_agent",
                                                 side_effect=lambda g, c, text, record: told.append((c, text)))):
            patch.start()
            self.addCleanup(patch.stop)
        access.forget()
        self.addCleanup(access.forget)
        return told

    def assert_in_task(self, group, items, task=None):
        """The items in one task, `task` if given, under `group` only -- as the list shows tasks (the home's `tasks`) --
        each agent among them attached to each app among them, listed in `group`."""
        got = tasks.stored()
        self.assertEqual(list(got), [group])
        [made] = got[group]["tasks"]
        self.assertEqual(got[group]["tasked"], {x: made["id"] for x in items})
        if task is not None:
            self.assertEqual(made["id"], task)
        apps = sorted(tasks.app_of(x) for x in items if tasks.app_of(x))
        self.assertEqual({i: g for i, g in self.host.groups().items() if i in apps}, {i: group for i in apps})
        for i in apps:
            self.assertEqual(self.host.agents_of(self.host.instance(group, i)),
                             sorted(x for x in items if not tasks.app_of(x)))

    def test_an_agent_and_its_task_s_app_move_to_a_group_not_read_yet_and_back(self):
        """Under the host as the server wires it, an agent with the app of its task moved to a group whose apps were not
        read yet -- the app's move reads them first, which makes the group's items sharing an app one task -- and back:
        each time its task, whole, under the group it went to only, the app listed there, the agent attached to it and
        told nothing of losing it."""
        told = self.as_the_server()
        page = self.host.open("pages", "a", self.folder)
        self.assertTrue(task_links.link("a", page.id, "c1"))          # opened for c1 (api/apps.py): one task of the two
        task = tasks.task_of("a", "c1")
        items = ["app:" + page.id, "c1"]
        self.assert_in_task("a", items, task)
        told.clear()                                                    # (c1 told it may use it: its task's now)
        got = self.groups.move("a", "b", ["c1"])
        self.assertEqual((got["actors"], got["apps"]), (["c1"], [page.id]))
        self.assertEqual((self.members("a"), self.members("b")), (["c3"], ["c1", "c2"]))
        self.assert_in_task("b", items, task)
        self.groups.move("b", "a", ["c1"])
        self.assertEqual((self.members("a"), self.members("b")), (["c1", "c3"], ["c2"]))
        self.assert_in_task("a", items, task)
        self.assertEqual(told, [])
        self.host.flush()
        again = app_host.AppHost(0, write=insert_here)                    # read back from the one database
        self.addCleanup(again.close)
        self.assertEqual([i.id for i in again.instances_of("a")], [page.id])
        self.assertEqual(again.agents_of(again.instance("a", page.id)), ["c1"])

    def test_a_task_of_agents_and_its_app_moves_whole_to_a_group_not_read_yet(self):
        told = self.as_the_server()
        page = self.host.open("pages", "a", self.folder)
        task_links.link("a", page.id, "c1")
        task_links.change("a", lambda: tasks.add("a", "c1", ["c3"]))   # c3 joins: attached to the task's app
        items = ["app:" + page.id, "c1", "c3"]
        self.assert_in_task("a", items)
        told.clear()
        got = self.groups.move("a", "b", ["c3"])
        self.assertEqual((got["actors"], got["apps"]), (["c1", "c3"], [page.id]))
        self.assertEqual((self.members("a"), self.members("b")), ([], ["c1", "c2", "c3"]))
        self.assert_in_task("b", items)
        self.groups.move("b", "a", ["app:" + page.id])                 # dragged back by its app
        self.assert_in_task("a", items)
        self.assertEqual(told, [])

    def test_a_group_with_a_task_s_app_merged_into_one_not_read_yet(self):
        told = self.as_the_server()
        page = self.host.open("pages", "a", self.folder)
        task_links.link("a", page.id, "c1")
        task = tasks.task_of("a", "c1")
        told.clear()
        got = self.groups.merge("a", "b")
        self.assertEqual(got["apps"], [page.id])
        self.assertEqual((self.members("a"), self.members("b")), ([], ["c1", "c2", "c3"]))
        self.assert_in_task("b", ["app:" + page.id, "c1"], task)
        self.assertEqual(told, [])

    def test_a_group_s_only_one_of_an_app_stays_and_a_move_taking_it_is_refused(self):
        board = self.host.open("board", "a", self.folder)
        tasks.add("a", "c1", ["app:" + board.id])
        with self.assertRaisesRegex(REFUSED, "the group's only one"):
            self.groups.plan("a", "b", ["c1"])
        with self.assertRaises(REFUSED):
            self.groups.move("a", "b", ["c1"])
        self.assertEqual((self.members("a"), [i.id for i in self.host.instances_of("a")]), (["c1", "c3"], [board.id]))

    def test_an_actor_that_moves_or_goes_alone_lets_go_of_the_apps_that_stay(self):
        page = self.host.open("pages", "a", self.folder)
        for c in ("c1", "c3"):
            self.host.attach("a", page.id, c)
        self.groups.move("a", "b", ["c1"])
        self.assertEqual(self.host.agents_of(page), ["c3"])
        self.assertEqual(self.host.attached_to("b", "c1"), [])
        self.groups.alone("a", "c3")
        self.assertEqual(self.host.agents_of(page), [])
        self.assertEqual([i.id for i in self.host.instances_of("a")], [page.id])     # the app stays where it was

    def started(self, channel, gatherer, inst):
        """`channel`, of `gatherer`, made the agent the app of `inst` started: the app host's record of it
        (own_agents.py), and it is attached."""
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        try:
            with conn:
                conn.execute(agents_table.SCHEMA)
                conn.execute("INSERT INTO sessions (session_id, group_name, harness, cwd, permission_mode, created_at, "
                             "status) VALUES (?, ?, 'claude', '/', 'auto', 'now', 'idle')", (channel, gatherer))
        finally:
            conn.close()
        own_agents.put(channel, inst.app, inst.id)
        self.host.attach(gatherer, inst.id, channel)

    def role(self, channel):
        """The app and instance the agent was started for: the app host's record (own_agents.py)."""
        return own_agents.of(channel)

    def test_an_app_s_own_agent_and_its_window_go_together_whichever_is_dragged(self):
        news = self.host.open("news", "a", self.folder)
        self.started("c1", "a", news)                                     # in no task with it
        for dragged in (["c1"], ["app:" + news.id]):
            plan = self.groups.plan("a", "b", dragged)
            self.assertEqual((plan["actors"], [x["id"] for x in plan["apps"]]), (["c1"], [news.id]))
            self.assertNotIn("joins", plan["apps"][0])                    # b has no news of its own
        board = self.host.open("board", "a", self.folder)                # one per group, with no agent of its own
        with self.assertRaisesRegex(REFUSED, "the group's only one"):
            self.groups.plan("a", "b", ["app:" + board.id])
        got = self.groups.move("a", "b", ["app:" + news.id])
        self.assertEqual((got["actors"], got["apps"], got["joined"]), (["c1"], [news.id], {}))
        self.assertEqual([i.id for i in self.host.instances_of("b")], [news.id])
        self.assertEqual(self.host.agents_of(self.host.instance("b", news.id)), ["c1"])
        self.assertEqual([i.id for i in self.host.instances_of("a")], [board.id])

    def test_into_a_group_with_its_own_one_the_window_closes_and_its_agent_works_with_that_one(self):
        news, theirs = self.host.open("news", "a", self.folder), self.host.open("news", "b", self.folder)
        self.started("c1", "a", news)
        tasks.add("a", "c1", ["app:" + news.id])
        [said] = self.groups.plan("a", "b", ["c1"])["apps"]
        self.assertEqual(said["joins"]["id"], theirs.id)
        got = self.groups.move("a", "b", ["c1"])
        self.assertEqual((got["apps"], got["joined"]), ([], {news.id: theirs.id}))
        self.assertEqual(self.host.instances_of("a"), [])                # closed: b's is the one
        self.assertEqual([i.id for i in self.host.instances_of("b")], [theirs.id])
        self.assertEqual(self.host.agents_of(theirs), ["c1"])
        self.assertEqual(self.role("c1"), ("news", theirs.id))           # not the closed one, made again at a start
        b = tasks.stored()["b"]["tasked"]
        self.assertEqual(b["c1"], b["app:" + theirs.id])
        self.assertNotIn("app:" + news.id, {**tasks.stored().get("a", {}).get("tasked", {}), **b})
        self.host.flush()
        again = app_host.AppHost(0, write=insert_here)                    # read back from the one database
        self.addCleanup(again.close)
        self.assertEqual([i.id for i in again.instances_of("b")], [theirs.id])
        self.assertEqual(again.agents_of(again.instance("b", theirs.id)), ["c1"])

    def test_an_app_s_agent_goes_on_its_own_with_its_window_and_its_task_s_apps_and_comes_back(self):
        news, page = self.host.open("news", "a", self.folder), self.host.open("pages", "a", self.folder)
        self.started("c1", "a", news)
        tasks.add("a", "c1", ["app:" + page.id])
        self.host.attach("a", page.id, "c1")
        got = self.groups.alone("a", "c1")
        self.assertEqual((got["group"], got["actors"], sorted(got["apps"])), ("self:c1", ["c1"], sorted([news.id, page.id])))
        self.assertEqual(sorted(i.id for i in self.host.instances_of("self:c1")), sorted([news.id, page.id]))
        self.assertEqual(self.host.agents_of(news), ["c1"])
        self.assertEqual(self.host.instances_of("a"), [])
        self.assertEqual(tasks.stored()["self:c1"]["tasked"]["app:" + page.id], tasks.stored()["self:c1"]["tasked"]["c1"])
        self.host.flush()                                                 # its records written as the group it left:
        self.assertEqual(sorted(os.listdir(paths.TRACE_DIR)), ["a.toml", "b.toml"])  # no group made for its group of one
        self.groups.move("self:c1", "b", ["c1"])
        self.assertEqual(sorted(i.id for i in self.host.instances_of("b")), sorted([news.id, page.id]))
        self.assertEqual(placement.alone_names(), [])

    def test_an_app_s_notifications_are_listed_in_the_group_it_moved_to(self):
        """The home lists an instance's open notifications under the group the host lists it in (where the platform's
        own reading of its records says it sits: app_notices.py's Kept), not the one it was opened in: moved on its own
        with its agent, then into another group, they go with it -- read on, and read whole."""
        news = self.host.open("news", "a", self.folder)
        self.started("c1", "a", news)
        self.host._record(news, "app_notified", app_notices.made("Build finished"))
        kept = app_notices.Kept()

        def listed(group):
            self.host.flush()
            home = self.agents.home_agents()
            on, whole = views_home.notices_of(self.agents, home, kept), views_home.notices_of(self.agents, home)
            self.assertEqual(list(on.of(group)), list(whole.of(group)))
            return list(on.of(group))

        self.assertEqual(listed("a"), [news.id])
        self.groups.alone("a", "c1")
        self.assertEqual((listed("a"), listed("self:c1")), ([], [news.id]))
        self.groups.move("self:c1", "b", ["c1"])
        self.assertEqual((listed("self:c1"), listed("b")), ([], [news.id]))

    def test_an_actor_on_its_own_is_not_one_with_an_actor_in_its_task_nor_a_window_it_can_t_take(self):
        board = self.host.open("board", "a", self.folder)
        tasks.add("a", "c1", ["app:" + board.id])
        with self.assertRaisesRegex(REFUSED, "the group's only one"):
            self.groups.alone("a", "c1")
        self.assertEqual((self.members("a"), [i.id for i in self.host.instances_of("a")]), (["c1", "c3"], [board.id]))


    def test_a_group_merged_brings_every_app_and_what_each_keeps_for_it(self):
        """A many-instance app goes, into the folder its group becomes; a group's only one of its app goes into a group
        that has none, and closes for the one of a group that has, its agents working with that one; each told to carry
        over what it keeps for the group (`folded`)."""
        page, board, news = (self.host.open(app, "a", self.folder) for app in ("pages", "board", "news"))
        theirs = self.host.open("news", "b", self.folder)
        self.started("c1", "a", news)
        work = folders.make("a", "Work")
        folders.file("a", ["app:" + page.id], work)
        plan = self.groups.merge_plan("a", "b")
        self.assertEqual({x["id"]: x.get("joins", {}).get("id") for x in plan["apps"]},
                         {page.id: None, board.id: None, news.id: theirs.id})
        with unittest.mock.patch.object(self.host, "folded") as folded:
            got = self.groups.merge("a", "b")
        self.assertEqual((sorted(got["apps"]), got["joined"]), (sorted([page.id, board.id]), {news.id: theirs.id}))
        self.assertEqual(sorted(i.id for i in self.host.instances_of("b")), sorted([page.id, board.id, theirs.id]))
        self.assertEqual(self.host.instances_of("a"), [])
        self.assertEqual(self.host.agents_of(theirs), ["c1"])
        self.assertEqual(self.role("c1"), ("news", theirs.id))
        filed = folders.of("b")["filed"]
        self.assertEqual((filed.get("app:" + page.id), filed.get("app:" + board.id)), (work, got["folder"]))
        self.assertEqual(sorted((c.args[0], c.args[1].id, c.args[2]) for c in folded.call_args_list),
                         sorted([("a", page.id, "a"), ("a", board.id, "a"), ("a", theirs.id, "a")]))


def _home_reader(app_host):
    """What server.py's `read_home` reads a home with: the agent side over the sessions stored (no terminals, no
    renames), `app_host`, the application's side told of no change of groups, and the apps' notifications kept."""
    started = types.SimpleNamespace(list=sessions.stored, renames=None)
    return types.SimpleNamespace(agent_api=LocalAgentAPI(AgentParts(sessions=started, hub=None)), app_host=app_host,
                                 application=types.SimpleNamespace(changes_told=0), notices=app_notices.Kept())


if __name__ == "__main__":
    unittest.main()
