"""The apps on AgentAPI (DESIGN.md, stage 2): the apps' host puts its events in through the log service (step 19:
application_layer/server/events_log.py, AgentAPI's `insert` gone) and reads them back by `app_events`; an app's own agents are started, messaged (the app their sender) and named through it (app_agents.py);
who may use an app's instance is asked of it (access.py, task_links.py, tool_gateway.py); the groups and the files'
writers are its transitional calls; and the apps' MCP server reads the sessions in a thread, never holding up the
platform's other requests while their lock is held."""
import http.client
import json
import os
import queue
import sqlite3
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents import harnesses  # noqa: E402
from galaxia.agents.api.local.testing import parts as agent_parts  # noqa: E402
from galaxia.agents.api import COORDINATOR, Invalid, NotFound, Refused  # noqa: E402
from application_layer.server.app_events import EventTypeSpec, PropertySpec  # noqa: E402
from galaxia.agents.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.api.local import app_events as local_app_events  # noqa: E402
from application_layer.server import (access, app_agents, own_agents, app_catalog, app_docs, app_host, app_schedules, livedocs,  # noqa: E402
                          server, task_links, tool_gateway)
from galaxia.agents.coordination import groups  # noqa: E402
from galaxia.agents.store import groups as store_groups
from galaxia.agents.view import files  # noqa: E402
from galaxia.agents.runtime import sessions  # noqa: E402
from application_layer.server.app_backend import AppError, Instance  # noqa: E402
from application_layer.testing.home import HomeBase  # noqa: E402
from galaxia.core.home import db_path  # noqa: E402
from test_platform_app_host import GatewayBase, HostBase, insert_here  # noqa: E402
from test_local_api_agents import AgentsBase  # noqa: E402
import socket_mode  # noqa: E402
from session_rows import listed, listed_all  # noqa: E402


def here() -> LocalAgentAPI:
    """AgentAPI over none of a server's parts: its calls of the log and the groups, which need none."""
    return LocalAgentAPI(AgentParts(sessions=None, hub=None))


class Recording:
    """AgentAPI as the apps' host uses it, and the host's writes, each done as ag would, here (`insert_here`), and kept:
    (group, agent, properties, the events' types)."""

    def __init__(self):
        self.api, self.inserted = here(), []

    def __getattr__(self, name):
        return getattr(self.api, name)

    def write(self, group, properties, events, types):
        rest = {k: v for k, v in properties.items() if k != "channel"}
        self.inserted.append((group, properties.get("channel"), rest, [e["type"] for e in events]))
        insert_here(group, properties, list(events), list(types))


class AppEventsTest(HostBase):
    """The host's writes and app_events, as the apps' host writes and reads its records and an app's events."""

    def setUp(self):
        super().setUp()
        self.agents = Recording()
        self.host = app_host.AppHost(0, agents=self.agents, write=self.agents.write)
        self.hosts.append(self.host)
        self.addCleanup(self.host.close)

    def test_the_host_writes_by_insert_and_reads_back_by_app_events(self):
        i = self.host.open("notes", "g", self.folder)
        self.host.flush()                                              # (each written alone, not with the next)
        self.host.attach("g", i.id, "c1")
        self.host.flush()
        self.host.insert("notes", i, [{"type": "notes.added", "payload": {"text": "milk"}, "properties": {"by": "x"}}],
                         "c1")
        self.host.flush()
        own = {"app": "notes", "instance": i.id}                       # an app's own events: on each, not the write
        self.assertEqual(self.agents.inserted, [("g", None, own, ["app_opened"]), ("g", "c1", own, ["app_attached"]),
                                                ("g", "c1", {}, ["notes.added"])])
        got = self.host.read("notes", i, ["notes.added", "app_attached", "user_message"])   # its agent's too
        self.assertEqual([e["row_id"] for e in got], sorted(e["row_id"] for e in got))         # in row order, all
        self.assertEqual({e["properties"].get("channel") for e in got}, {"c1"})
        self.assertEqual([e["type"] for e in got[-2:]], ["app_attached", "notes.added"])
        self.assertTrue(got[0]["type"] == "user_message" and len(got) > 2)
        self.assertEqual(self.host.read("notes", i, ["notes.added", "user_message"], limit=2), got[:2])
        added = got[-1]
        self.assertEqual((added["payload"], added["properties"]["by"], set(added)),
                         ({"text": "milk"}, "x", {"row_id", "type", "payload", "text", "at", "properties"}))
        self.assertIsInstance(added["at"], str)                       # as ag keeps it, as the apps read it
        again = app_host.AppHost(0, agents=self.agents)               # its records read back
        self.hosts.append(again)
        self.addCleanup(again.close)
        listed = again.listed("g")
        self.assertEqual(([x["id"] for x in listed["instances"]], listed["attached"]), ([i.id], {i.id: ["c1"]}))

    def test_another_type_is_read_of_the_instance_s_agents_alone(self):
        i = self.host.open("notes", "g", self.folder)
        self.host.attach("g", i.id, "c1")
        self.host.flush()
        users = self.host.read("notes", i, ["user_message"])          # c1's, which the manifest may read
        self.assertTrue(users and {e["properties"]["channel"] for e in users} == {"c1"})
        self.assertEqual(self.host.read("notes", i, ["user_message"], channel="c1"), users)
        self.host.detach("g", i.id, "c1")
        self.assertEqual(self.host.read("notes", i, ["user_message"]), [])   # no agent of it: none

    def test_app_events_reads_by_types_properties_channels_and_rows(self):
        i = self.host.open("notes", "g", self.folder)
        self.host.attach("g", i.id, "c1")
        for n in range(3):
            self.host.insert("notes", i, [{"type": "notes.added", "payload": {"n": n}}], "c1")
        self.host.flush()
        api, own = here(), {"app": "notes", "instance": i.id}
        got = api.app_events("g", ["notes.added"], properties=own)
        self.assertEqual([e.payload["n"] for e in got], [0, 1, 2])
        self.assertEqual((got[0].agent, got[0].properties["app"], got[0].type), ("c1", "notes", "notes.added"))
        self.assertEqual([e.payload["n"] for e in api.app_events("g", ["notes.added"], after=got[0].row, limit=1)],
                         [1])
        self.assertEqual(len(api.app_events("g", ["notes.added"], agents=["c1", "c9"])), 3)
        self.assertEqual(api.app_events("g", ["notes.added"], agents=[]), [])
        self.assertEqual(api.app_events("g", ["notes.added"], agent="c2"), [])
        self.assertEqual(api.app_events("g", ["notes.added"], properties={"nothing_kept": "x"}), [])
        self.assertEqual(api.app_events("g", ["no.such"]), [])
        self.assertEqual(api.app_events("nowhere", ["notes.added"]), [])
        with self.assertRaises(Invalid):
            api.app_events("g", ["notes.added"], properties={"a b": "x"})


def insert(group, events, *, agent=None, properties=None, types=()):
    """The agent layer's own write (galaxia/core/log/writer.py), as AgentAPI's `insert` did it before step 19 (the apps'
    are the platform's now: test_log_service.py): under the group ag runs the group's writes under."""
    from galaxia.core.log import writer
    from galaxia.agents.model.plain import plain
    from galaxia.core import home
    return writer.insert(home.galaxia(), store_groups.runs_under(group), list(events),
                         {**(properties or {}), **({"channel": agent} if agent else {})}, plain(list(types)))


class InsertTest(HomeBase):
    """The agent layer's writes: what `ag home insert` did, done by its log writer with ag's own code in this process
    (galaxia/core/log/writer.py), under the group ag runs the group's writes under -- the same events, in the order
    asked, the doorbell rung after each (no log service here), nothing of ag's database left open."""

    def read(self, sql, args=()):
        conn = sqlite3.connect(db_path("g"))                       # (ag's own is this thread's: not closed here)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in conn.execute(sql, args)]
        finally:
            conn.close()

    def stored(self, kind):
        return [{k: v for k, v in r.items() if v is not None} for r in self.read(
            "SELECT e.* FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id WHERE t.name = ? "
            "ORDER BY e.row_id", (kind,))]

    def declared(self, kind):
        return {r["name"]: (r["required"], r["identifies"]) for r in self.read(
            "SELECT p.name, p.required, p.identifies FROM event_type_properties p JOIN event_types t "
            "ON t.event_type_id = p.event_type_id WHERE t.name = ?", (kind,))}

    def test_its_events_in_the_agent_s_channel_with_their_properties_their_types_declared(self):
        declared = EventTypeSpec("app_attached", [PropertySpec("app", required=True),
                                                  PropertySpec("instance"), PropertySpec("channel", identifies=True)])
        rung = []
        from galaxia.core.log import doorbell
        real = doorbell.ring
        with unittest.mock.patch.object(store_groups, "runs_under", lambda g: "g" if g == "self:c1" else g), \
                unittest.mock.patch.object(doorbell, "ring", lambda *a, **k: rung.append(a) or real(*a, **k)):
            rows = insert("self:c1", [{"type": "app_attached", "payload": {"n": 1}},
                                      {"type": "app_attached", "payload": {"n": 2}, "properties": {"by": "x"}}],
                          agent="c1", properties={"app": "notes", "instance": "i1"}, types=[declared])
        self.assertEqual(len(rows), 2)
        got = self.stored("app_attached")
        self.assertEqual([(json.loads(r["payload_json"])["n"], r["p_channel"], r["p_app"], r["p_instance"])
                          for r in got], [(1, "c1", "notes", "i1"), (2, "c1", "notes", "i1")])  # the group it left
        self.assertEqual({k: v for k, v in self.declared("app_attached").items() if k != "by"},   # ag's EventType
                         {"app": (1, 0), "instance": (0, 0), "channel": (0, 1)})                 # of the spec
        self.assertEqual({(a[1], a[2], a[4]) for a in rung}, {("g", "events", got[-1]["row_id"])})   # after it
        read = here().app_events("g", ["app_attached"], properties={"app": "notes"})
        self.assertEqual([e.properties.get("by") for e in read], [None, "x"])  # an event's own property, declared

    def test_what_json_would_not_carry_is_refused(self):
        from galaxia.core.log import writer
        from galaxia.core import home
        with self.assertRaisesRegex(ValueError, "not JSON"):
            writer.insert(home.galaxia(), "g", [{"type": "x.y", "payload": {"what": object()}}])
        self.assertEqual(self.stored("x.y"), [])

    def test_ag_s_refusal_in_its_own_words(self):
        from galaxia.core.log import writer
        with self.assertRaisesRegex(writer.NoLog, "no database for gatherer nowhere"):
            insert("nowhere", [{"type": "x.y", "payload": {}}])
        self.assertFalse(os.path.exists(os.path.join(self.home, "gatherers", "nowhere")))   # none made of it
        with self.assertRaisesRegex(writer.NotWritten, "not an event"):
            insert("g", [{"type": "", "payload": {}}])
        with self.assertRaisesRegex(writer.NotWritten, "declares no property"):
            insert("g", [{"type": "x.z", "payload": {}}], properties={"app": "a"},
                   types=[EventTypeSpec("x.z", [PropertySpec("instance")])])

    def test_written_where_the_agent_layer_keeps_to_whatever_ag_s_paths_said(self):
        from ag.ag_harness.store import paths
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        with unittest.mock.patch.object(paths, "TRACE_DIR", os.path.join(elsewhere, "gatherers")), \
                unittest.mock.patch.object(paths, "AG_HOME", elsewhere):
            insert("g", [{"type": "x.y", "payload": {"n": 1}}])
            self.assertEqual((paths.AG_HOME, paths.TRACE_DIR), (elsewhere, os.path.join(elsewhere, "gatherers")))
        self.assertEqual(len(self.stored("x.y")), 1)                       # (and ag's paths as they were, after)
        self.assertFalse(os.path.exists(elsewhere))

    def test_inserts_asked_at_once_each_whole_in_order(self):
        """Several callers at once (the daemon answers each call in a thread of its own): each one's events in its
        order, and every one written."""
        def batch(n):
            insert("g", [{"type": "x.y", "payload": {"batch": n, "i": i}} for i in range(5)])
        threads = [threading.Thread(target=batch, args=(n,)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        got = [json.loads(r["payload_json"]) for r in self.stored("x.y")]
        self.assertEqual(len(got), 30)
        for n in range(6):
            self.assertEqual([p["i"] for p in got if p["batch"] == n], list(range(5)))
        first = [p["batch"] for p in got][::5]                             # one batch's whole, then the next's
        self.assertEqual([p["batch"] for p in got], [b for b in first for _ in range(5)])

    def test_nothing_of_ag_s_database_is_held_between_inserts(self):
        from galaxia.core.log import writer
        from ag.ag_harness.store import schema
        insert("g", [{"type": "x.y", "payload": {}}])
        opened = []
        done = threading.Event()

        def look():
            opened.append(schema.opened("g"))
            done.set()
        with unittest.mock.patch.object(writer, "_write", lambda asked: look() or []):
            insert("g", [{"type": "x.y", "payload": {}}])
        done.wait(5)
        self.assertEqual(opened, [None])                                   # on the writer's thread: let go


class TransitionalTest(unittest.TestCase):
    """The apps' transitional calls, each today's answer."""

    def test_each_answers_as_today_s_code_does(self):
        api = here()
        with unittest.mock.patch.object(store_groups, 'group_names', return_value=["g", "h"]):
            self.assertEqual(api.group_names(), ["g", "h"])
        with unittest.mock.patch.object(store_groups, "runs_under", lambda g: "a" if g == "self:c1" else g):
            self.assertEqual((api.runs_under("self:c1"), api.runs_under("g")), ("a", "g"))
        with unittest.mock.patch.object(sessions, "_has_calls", lambda g, c: (g, c) == ("g", "c1")):
            self.assertEqual((api.has_calls("c1", group="g"), api.has_calls("c2", group="g")), (True, False))
        found = {"x.py": [{"gatherer": "g", "channel": "c1", "at": 1.0, "how": "modified"}]}
        with unittest.mock.patch.object(files, "writers", return_value=found) as writers:
            self.assertEqual(api.writers(("/w",), 5.0), found)
        writers.assert_called_once_with(["/w"], 5.0)

    def test_whether_a_group_has_its_log_and_whether_the_home_has_one_database(self):
        """What the apps' host asks of the home's logs (app_host.py: a group's records held till it has one, a context
        event told to a group's agents alone in the home's one database): core's home paths (events_log.py), never
        AgentAPI's since step 19."""
        from application_layer.server.events_log import EventsLog
        with tempfile.TemporaryDirectory() as tmp:
            log = EventsLog(tmp)
            self.assertEqual((log.has_log("g"), log.one_log()), (False, False))
            os.makedirs(os.path.join(tmp, "ag", "gatherers", "g"))
            open(os.path.join(tmp, "ag", "gatherers", "g", "context.db"), "w").close()
            self.assertEqual((log.has_log("g"), log.has_log("h"), log.one_log()), (True, False, False))
            open(os.path.join(tmp, "ag", "context.db"), "w").close()           # `ag home merge`
            self.assertEqual((log.has_log("h"), log.one_log()), (True, True))
        self.assertFalse(hasattr(here(), "insert") or hasattr(here(), "has_log") or hasattr(here(), "merged"))

    def test_an_agent_s_role_is_the_agent_layer_s_own_never_an_app_s(self):
        with self.assertRaises(NotFound):                               # no sessions started here
            here().set_role("c1", "{}")
        started = unittest.mock.Mock()
        api = LocalAgentAPI(AgentParts(sessions=started, hub=types.SimpleNamespace(version=7)))
        self.assertEqual(api.set_role("c1", "coordinator"), 7)
        started.set_role.assert_called_once_with("c1", "coordinator")
        from galaxia.agents.runtime import registry
        from galaxia.agents.model import roles
        with self.assertRaisesRegex(ValueError, "the platform's to record"):     # (an app's own agent: the platform's)
            roles.parse(app_agents.role("files", "ab" * 8))
        self.assertTrue(hasattr(registry.Sessions, "set_role"))


class SendTest(AgentsBase):
    """An app's message to its agent (`send` with a sender): typed as the person's, never what to change of a plan."""

    def test_it_is_typed_as_the_person_s_never_taken_as_what_to_change_of_a_plan(self):
        sid = self.made()
        self.asks[sid] = {"kind": "plan", "id": "p1", "harness": "codex"}
        with unittest.mock.patch.object(self.s, "send", return_value=listed({})) as sent, \
                unittest.mock.patch.object(self.s, "answer") as answered:
            got = self.api.send(sid, "summarize", sender="pager", fullscreen=None)
        answered.assert_not_called()
        self.assertEqual(sent.call_args.args, (sid, "summarize", 120, 32, harnesses.get("claude").fullscreen, None))
        self.assertFalse(got.queued)

    def test_messenger_sends_as_the_app_and_says_what_kept_a_message_out(self):
        sid = self.made()
        messenger = app_agents.Messenger(self.api)
        with unittest.mock.patch.object(self.s, "send", return_value=listed({})) as sent:
            messenger.send("g", sid, "Pick today's.", sender="pager")
        self.assertEqual(sent.call_args.args[:2], (sid, "Pick today's."))
        with unittest.mock.patch.object(self.s, "send", side_effect=sessions.NotAtBox("a dialog has the keys", "x")):
            with self.assertRaises(AppError) as refused:
                messenger.send("g", sid, "hi")
        self.assertEqual((refused.exception.status, str(refused.exception)), (409, app_agents.NOT_AT_BOX))
        with self.assertRaises(AppError) as refused:                  # never started here, and not to be taken in
            messenger.send("g", "0f0f0f0f-0000-4000-8000-000000000001", "hi")
        self.assertEqual(refused.exception.status, 404)
        self.assertIn("0f0f0f0f-0000-4000-8000-000000000001: ", str(refused.exception))

    def test_messenger_starts_an_app_s_agent_attached_named_and_told(self):
        host = unittest.mock.Mock()
        inst = Instance(id="ab" * 8, app="pager", gatherer="g", folder=self.work)
        with unittest.mock.patch.object(app_agents.task_links, "link", return_value=True), \
                unittest.mock.patch.object(app_agents, "_name") as named, \
                unittest.mock.patch.object(self.s, "send", return_value=listed({})) as sent:
            agent = app_agents.Messenger(self.api).start(host, inst, "Hello.", "Pager agent", None, None, self.work)
        row = self.api.session(agent)
        self.assertEqual((row["role"], row["harness"], row["permission_mode"]), (None, harnesses.DEFAULT, "auto"))
        self.assertEqual(own_agents.of(agent), ("pager", inst.id))       # the instance's own: the platform's record
        self.assertEqual(own_agents.said(row)["role"], app_agents.role("pager", inst.id))     # as the page reads it
        host.attach.assert_called_once_with("g", inst.id, agent, by="app")
        self.until(lambda: named.called)
        self.assertEqual(named.call_args.args, (self.api, "g", agent, "Pager agent"))
        self.assertEqual(sent.call_args.args[:2], (agent, "Hello."))
        with self.assertRaisesRegex(AppError, "harness 'nope'"):
            app_agents.Messenger(self.api).start(host, inst, "Hello.", "x", "nope", None, self.work)

    def test_start_opens_the_app_and_its_agent_with_it(self):
        manifest = types.SimpleNamespace(label="Pager", agent=types.SimpleNamespace(offered=True, name="{app} · {folder}"))
        host = unittest.mock.Mock()
        host.hosted.return_value = types.SimpleNamespace(manifest=manifest)
        host.open.return_value = inst = Instance(id="cd" * 8, app="pager", gatherer="g", folder=self.work)
        with unittest.mock.patch.object(app_agents.task_links, "link", return_value=True), \
                unittest.mock.patch.object(app_agents, "_name") as named:
            row, got = app_agents.start(self.api, host, "pager", "g", self.work, "claude")
        self.assertEqual((got, row["role"], row["cwd"]),
                         (inst, app_agents.role("pager", inst.id), os.path.realpath(self.work)))
        host.attach.assert_called_once_with("g", inst.id, row["session_id"])
        self.until(lambda: named.called)
        self.assertEqual(named.call_args.args, (self.api, "g", row["session_id"], "Pager · work"))
        with self.assertRaisesRegex(AppError, "harness 'nope'"):
            app_agents.start(self.api, host, "pager", "g", self.work, "nope")
        host.close_instance.assert_called_once_with("g", inst.id)      # its instance not left open

    def test_a_new_agent_is_named_once_it_has_made_a_call(self):
        calls = iter([False, False, True])
        asked, renamed = [], []

        def rename(agent, name, *, group):
            renamed.append((agent, name, group))
            raise Refused("could not run ag")                             # not named: the list shows its first words
        agents = types.SimpleNamespace(has_calls=lambda agent, group: asked.append((agent, group)) or next(calls),
                                       rename=rename)
        with unittest.mock.patch.object(app_agents, "NAME_EVERY", 0):
            app_agents._name(agents, "g", "c1", "Pager")
        self.assertEqual((asked, renamed), ([("c1", "g")] * 3, [("c1", "Pager", "g")]))

    def until(self, check, wait=5.0):
        end = time.time() + wait
        while not check() and time.time() < end:
            time.sleep(0.01)
        self.assertTrue(check())


class ReachTest(unittest.TestCase):
    """Who is a coordinator, who has had a call, the groups and who changed which files: through AgentAPI."""

    def test_a_coordinator_is_known_by_its_role_and_either_of_its_ids(self):
        rows = [{"session_id": "lead", "started_as": "tmp-lead", "role": COORDINATOR}, {"session_id": "a"}]
        with unittest.mock.patch.object(task_links, "ROWS", lambda: rows):
            self.assertEqual([task_links.attachable("g", c) for c in ("lead", "tmp-lead", "a")], [False, False, True])
        with unittest.mock.patch.object(task_links, "ROWS", None):
            self.assertTrue(task_links.attachable("g", "lead"))           # no sessions known: none a coordinator
        self.assertEqual([tool_gateway.lead(r) for r in rows], [True, False])

    def test_whether_an_agent_has_had_a_call_is_the_host_s_agent_api_s(self):
        host = types.SimpleNamespace(agent_api=types.SimpleNamespace(
            has_calls=lambda agent, group: (agent, group) == ("c1", "g")))
        with unittest.mock.patch.object(access, "HOST", host), unittest.mock.patch.object(access, "STARTED", None):
            self.assertEqual((access._started("g", "c1"), access._started("g", "c2")), (True, False))
        with unittest.mock.patch.object(access, "HOST", types.SimpleNamespace()), \
                unittest.mock.patch.object(access, "STARTED", None):
            self.assertFalse(access._started("g", "c1"))                  # a host reaching no agents: none

    def test_every_group_s_apps_are_read_for_the_catalog_and_the_schedules(self):
        read = []
        host = types.SimpleNamespace(agent_api=unittest.mock.Mock(group_names=lambda: ["g", "h"]),
                                     instances_of=read.append, _load=read.append, lock=threading.Lock(), instances={},
                                     apps={})
        app_catalog._windows(host)
        with tempfile.TemporaryDirectory() as tmp:
            app_schedules.Schedules(host, os.path.join(tmp, "s.json"), threads=False)._load_all()
        self.assertEqual(read, ["g", "h", "g", "h"])

    def test_the_files_app_s_writers_are_the_agent_api_s(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "a.py"), "w") as fh:
                fh.write("x = 1\n")
            docs = livedocs.LiveDocs(poll=3600)
            self.addCleanup(docs.close)
            self.assertEqual(docs.listing(tmp, "/")["entries"][0]["writers"], [])     # no AgentAPI: none known
            change = {"gatherer": "g", "channel": "c1", "at": time.time(), "how": "modified"}
            docs.agents = unittest.mock.Mock(writers=lambda dirs, since: {"a.py": [change]})
            self.assertEqual(docs.listing(tmp, "/")["entries"][0]["writers"], [change])
            self.assertEqual(docs.listing(tmp, "/")["entries"][0]["pending"], 0)          # 1.x's key: none, always
            self.assertEqual(app_docs.HostDocs(docs, agents=docs.agents).writers([tmp], 0), {"a.py": [change]})
            with self.assertRaises(AppError) as none:
                app_docs.HostDocs(docs).writers([tmp], 0)
            self.assertEqual(none.exception.status, 404)


@socket_mode.in_process("the sessions' rows and their lock, faked (Sessions.list, .lock)")
class McpServedTest(GatewayBase):
    """/mcp/<actor> reads the sessions in a thread: their lock held (a start holds it, at times for seconds), the
    platform's other requests are answered meanwhile, and the call once it is let go."""

    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        self.gate, self.reached, rows = agent_parts(self.httpd.agent_api).sessions.lock, threading.Event(), self.rows

        def listed():                                   # as Sessions.list reads them: under their lock
            self.reached.set()
            with self.gate:
                return listed_all(rows)
        agent_parts(self.httpd.agent_api).sessions.list = listed
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)                        # stopped before the home goes
        self.port = self.httpd.server_port

    def post(self, path, body, wait=30):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=wait)
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        r = conn.getresponse()
        got = (r.status, json.loads(r.read() or b"null"))
        conn.close()
        return got

    def test_the_sessions_lock_held_holds_up_no_other_request(self):
        answered = queue.Queue()
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        with self.gate:
            threading.Thread(target=lambda: answered.put(self.post("/mcp/c1", call)), daemon=True).start()
            self.assertTrue(self.reached.wait(10))      # its read of the sessions waits on their lock
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            begun = time.time()
            conn.request("GET", "/apps/mark/notes.svg")  # any other request: answered meanwhile
            status = conn.getresponse().status
            conn.close()
            self.assertEqual(status, 404)
            self.assertLess(time.time() - begun, 5)
            self.assertTrue(answered.empty())
        status, got = answered.get(timeout=30)          # the lock let go: the call answered
        self.assertEqual(status, 200)
        self.assertIn("notes_add", [t["name"] for t in got["result"]["tools"]])

    def test_ag_apps_lists_and_calls_through_the_sessions_it_reads(self):
        status, got = self.post("/api/apps/agent", {"actor": "c1"})
        self.assertEqual((status, got["gatherer"]), (200, "g"))
        status, got = self.post("/api/apps/agent/call", {"actor": "c1", "tool": "notes_add", "args": {"text": "milk"}})
        self.assertEqual((status, got["content"][0]["text"]), (200, "kept"))
        status, got = self.post("/api/apps/agent", {"actor": "zzz"})
        self.assertEqual((status, got["error"]), (404, "zzz: not an actor this platform runs"))


if __name__ == "__main__":
    unittest.main()
