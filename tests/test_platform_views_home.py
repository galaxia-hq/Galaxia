"""The home as the page gets it (application_layer/server/views/home.py): the agent layer's home -- every group and its agents, and
the app host's records of each group's instances (home.py's `home`, AgentAPI's transitional `home_agents`) -- with what
is the application's own folded in: the groups hidden and named, the actors saved, put in tasks and looked at, each
group's apps' open notifications, and each actor's avatar. The page gets the same home it got when the agent layer folded
them in itself: the same fields, in the same order, with the same values -- read with every home, so a change the
reader makes shows in the next read, even where the agent layer keeps its agents between reads (`Kept`). A snapshot
(`galaxia --out`) carries the same home."""
import os
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.context.manager import Manager  # noqa: E402
from galaxia.agents.context.store import paths  # noqa: E402
from galaxia.agents.context.policies.proactive_context_manager import ProactiveContextManager  # noqa: E402
from application_layer.server import app_host, hiding, saved, seen, server, tasks, titles  # noqa: E402
from application_layer.server.views import home as views_home  # noqa: E402
from galaxia.agents.service.handlers.testing import parts as agent_parts  # noqa: E402
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents import log as agent_log
from galaxia.agents.protocols.agent_api import AppEvent  # noqa: E402
from galaxia.agents.knowledge.agents import home as view_home
from galaxia_interface.manifest import HOST_RECORDS  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
import codex_items  # noqa: E402
from channels import ch  # noqa: E402
from replies import insert  # noqa: E402
from scripted import PREAMBLE, ScriptedLLM, conversation  # noqa: E402
from test_platform_app_host import NOTES, insert_here, write_app  # noqa: E402
import socket_mode  # noqa: E402

#: The home's fields as the page has always had them, in their order: the agent layer's, and the application's among
#: them (hiding, titles, saved, tasks, seen); then what the server adds of its own (`read_home`).
FIELDS = ["home", "merged", "now", "running_seconds", "gatherers", "hook_servers", "hiding", "titles", "saved",
          "folders", "gatherer_folders", "places", "tasks", "seen", "harness_info", "harness_default"]
SERVER_FIELDS = ["app_groups", "instances", "cwd", "permission_modes", "terminals", "harnesses", "home_dir",
                 "app_requests", "apps_version"]
READERS = ("hiding", "titles", "saved", "tasks", "seen")          # the application's records of the reader's own
LIST = ("folders", "gatherer_folders", "places")                   # and its list's folders (folders/home.py's)


class HomeTest(unittest.TestCase):
    """Groups `a` (c1, c3) and `b` (c2) in the home's one database (test_home_db's); a notes app that may notify, open
    in each, and another in `a` that was closed; `a` hidden, `b` kept in view and named, c1 saved and in a task with c3
    and `a`'s notes, c1 and c2 looked at."""

    MERGED = True                                               # the home's one database; else one for each group

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = paths.TRACE_DIR, paths.HOME, platform_home.point_at(self.tmp.name)
        paths.HOME = platform_home.HOME
        paths.TRACE_DIR = os.path.join(paths.HOME, "groups")
        self.servers, self.hosts = [], []
        for g in ("a", "b"):
            os.makedirs(paths.TRACE_DIR, exist_ok=True)
            with open(os.path.join(paths.TRACE_DIR, g + ".toml"), "w") as fh:
                fh.write('policy = "proactive_context_manager"\n')
        if self.MERGED:
            open(paths.home_db(), "w").close()                   # the home's one database
        m = Manager(ProactiveContextManager(codex_items.FORMAT, ScriptedLLM(), options={"min_context_tokens": 0}))
        items = codex_items.CodexItems(m)
        for gatherer, channel in (("a", "c1"), ("b", "c2"), ("a", "c3")):
            m.init(gatherer)
            insert(m, gatherer, ch(channel), [{"type": "group", "id": f"group:{channel}:1",
                                               "payload": {"group": gatherer}}])
            for item in PREAMBLE + conversation(2, prefix=f"{channel} "):
                items.insert(gatherer, item, channel_id=channel)
        apps = os.path.join(self.tmp.name, "apps-src")
        write_app(apps, "notes", NOTES.replace('reads = ["user_message"]', 'reads = ["user_message"]\nnotify = true'))
        patch = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: apps})
        patch.start()
        self.addCleanup(patch.stop)
        self.folder = tempfile.mkdtemp(dir=self.tmp.name)
        host = app_host.AppHost(0, write=insert_here)
        self.hosts.append(host)
        self.a_notes = host.open("notes", "a", self.folder)
        self.b_notes = host.open("notes", "b", tempfile.mkdtemp(dir=self.tmp.name))
        self.closed = closed = host.open("notes", "a", tempfile.mkdtemp(dir=self.tmp.name))
        host.notify("notes", self.a_notes, "Build failed", key="build")
        host.notify("notes", self.a_notes, "Build failed again", key="build")      # in the first one's place
        dismissed = host.notify("notes", self.a_notes, "Dismissed")
        host.notify("notes", self.a_notes, "Still open", "waiting on you", where={"page": 2})
        host.settle_notice("a", self.a_notes.id, dismissed)
        host.notify("notes", self.b_notes, "For b")
        host.notify("notes", closed, "Gone with its instance")
        host.close_instance("a", closed.id)
        host.flush()
        self.host = host
        hiding.choose("a", "hidden")
        hiding.choose("b", "shown")
        titles.give("b", "Bee")
        saved.choose("a", "c1", True)
        seen.look([["a", "c1", 100.0], ["b", "c2", 50.0]])
        tasks.add("a", "c1", ["c3", "app:" + self.a_notes.id], "Pair")

    def tearDown(self):
        for httpd in self.servers:                              # closed before the home goes
            httpd.server_close()
        for host in self.hosts:
            host.close()
        paths.TRACE_DIR, paths.HOME = self.saved[:2]
        platform_home.point_at(self.saved[2])
        self.tmp.cleanup()

    def serve(self):
        """A platform on the home, not following ag (no live updates): its home read as a page reads it."""
        httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.servers.append(httpd)
        return httpd

    def notice_titles(self, home):
        return {g["name"]: {i: [n["title"] for n in got["notices"]] for i, got in g["apps"].items()}
                for g in home["gatherers"] if "apps" in g}

    def test_the_page_gets_the_reader_s_records_beside_the_agent_layer_s(self):
        got = self.serve().read_home()
        self.assertEqual(list(got), FIELDS + SERVER_FIELDS)
        self.assertEqual(got["hiding"], {"a": "hidden", "b": "shown"})
        self.assertEqual(got["titles"], {"b": "Bee"})
        self.assertEqual(list(got["saved"]), ["a"])
        self.assertEqual(list(got["saved"]["a"]), ["c1"])
        self.assertEqual(got["seen"], {"a": {"c1": 100.0}, "b": {"c2": 50.0}})
        self.assertEqual(got["tasks"]["a"]["tasks"][0]["name"], "Pair")
        self.assertEqual(set(got["tasks"]["a"]["tasked"]), {"c1", "c3", "app:" + self.a_notes.id})
        self.assertEqual(self.notice_titles(got), {"a": {self.a_notes.id: ["Build failed again", "Still open"]},
                                                   "b": {self.b_notes.id: ["For b"]}})
        a = next(g for g in got["gatherers"] if g["name"] == "a")
        self.assertEqual(list(a), ["name", "policy", "agents", "apps", "last", *(["changed"] if self.MERGED else []),
                                   "created"])
        notes = a["apps"][self.a_notes.id]
        self.assertEqual(notes["app"], "notes")
        self.assertEqual(notes["last"], notes["notices"][-1]["at"])
        self.assertEqual({k: v for k, v in notes["notices"][-1].items() if k not in ("id", "at")},
                         {"key": None, "title": "Still open", "text": "waiting on you", "show": ["ag"],
                          "where": {"page": 2}})
        self.assertTrue(all(x["avatar"] for g in got["gatherers"] for x in g["agents"]))   # each given its avatar

    @socket_mode.in_process('the agents kept between reads (data.Kept), set by hand')
    def test_a_change_of_the_reader_s_shows_at_once_where_the_agents_are_kept_between_reads(self):
        httpd = self.serve()
        agent_parts(httpd.agent_api).known = view_home.Kept()      # the agents kept between reads, as a live platform does
        first = httpd.read_home()
        hiding.choose("a", "")
        titles.give("a", "Ay")
        saved.choose("b", "c2", True)
        seen.look([["a", "c3", 7.0]])
        tasks.take_out("a", ["c3"])
        self.host.notify("notes", self.b_notes, "Again for b")
        self.host.flush()
        then = httpd.read_home()
        self.assertEqual((then["hiding"], then["titles"]), ({"b": "shown"}, {"a": "Ay", "b": "Bee"}))
        self.assertEqual({g: sorted(c) for g, c in then["saved"].items()}, {"a": ["c1"], "b": ["c2"]})
        self.assertEqual(then["seen"]["a"], {"c1": 100.0, "c3": 7.0})
        self.assertNotIn("c3", then["tasks"]["a"]["tasked"])
        self.assertEqual(self.notice_titles(then)["b"], {self.b_notes.id: ["For b", "Again for b"]})
        agents = lambda home: {g["name"]: g["agents"] for g in home["gatherers"]}     # noqa: E731
        self.assertEqual(agents(then), agents(first))   # the agents as kept: nothing of theirs changed
        agent_parts(httpd.agent_api).known = None
        self.assertEqual(agents(httpd.read_home()), agents(then))                      # as a whole read has them

    def test_a_snapshot_carries_the_same_home_and_its_avatars_pictures(self):
        served = self.serve().read_home()                   # avatars given (kept): a snapshot gives none
        snap = views_home.snapshot(LocalAgentAPI(AgentParts(sessions=None, hub=None)))
        self.assertEqual(list(snap), ["home", "agents", "reads", "contexts", "avatars"])
        self.assertEqual(list(snap["home"]), FIELDS)
        self.assertEqual({k: v for k, v in snap["home"].items() if k != "now"},
                         {k: served[k] for k in FIELDS if k != "now"})
        self.assertEqual(set(snap["avatars"]), {a["avatar"] for g in served["gatherers"] for a in g["agents"]})
        self.assertTrue(all(svg.lstrip().startswith("<svg") for svg in snap["avatars"].values()))
        self.assertEqual(set(snap["agents"]), {"a\u0000c1", "a\u0000c3", "b\u0000c2"})

    def test_the_agent_layer_s_home_has_none_of_the_reader_s_records(self):
        got = view_home.home([])
        self.assertEqual(list(got), [f for f in FIELDS if f not in READERS + LIST])
        a = next(g for g in got["gatherers"] if g["name"] == "a")
        self.assertEqual(set(a) & {"apps", "app_records"}, set())       # its apps: the platform's (since step 22.4c)

    def test_the_platform_reads_where_each_app_sits_and_its_notices(self):
        """Which group each app instance sits in is the platform's to read (app_notices.py's Kept, of the host's records
        through AgentAPI's `app_events`): b's in b though in the same database, a closed one where it was."""
        api = LocalAgentAPI(AgentParts(sessions=None, hub=None))
        kept = views_home.notices_of(api, api.home_agents())
        self.assertEqual(kept.where, {self.a_notes.id: "a", self.b_notes.id: "b", self.closed.id: "a"})
        self.assertEqual({g: {i: [n["title"] for n in x["notices"]] for i, x in kept.of(g).items()} for g in "ab"},
                         {"a": {self.a_notes.id: ["Build failed again", "Still open"]},   # oldest first, the settled
                          "b": {self.b_notes.id: ["For b"]}})                           # and the closed one's gone

    def test_assembled_puts_the_notices_in_the_records_place_and_leaves_a_group_not_read_as_it_is(self):
        unread = {"name": "x", "policy": None, "error": "database is locked", "agents": [], "last": None}
        records = [
            {"type": "app_notified", "app": "bell", "instance": "i1",
             "payload": {"id": "n1", "title": "Hi", "at": 5.0}},
            {"type": "app_notified", "app": "bell", "instance": "i2", "payload": {"id": "n2", "title": "Gone"}},
            {"type": "app_closed", "app": "bell", "instance": "i2", "payload": None},
            {"type": "app_notified", "app": "bell", "instance": None, "payload": {"id": "n3", "title": "No one's"}},
        ]
        read = {"name": "y", "policy": "p", "agents": [], "last": None, "created": 1.0}
        agent_home = {"home": self.tmp.name, "merged": True, "now": 2.0, "running_seconds": 120,
                      "gatherers": [unread, read], "hook_servers": [], "folders": {}, "gatherer_folders": {},
                      "places": {}, "harness_info": {}, "harness_default": "claude", "more": 1}

        opened = [{"type": "app_opened", "app": "bell", "instance": i, "payload": {"instance": {"gatherer": "y"}}}
                  for i in ("i1", "i2")]

        class Events:                                   # AgentAPI's `app_events` of the host's records, as given
            def app_events(self, group, types, after=0, **_):
                return [AppEvent(row=n, type=r["type"], at="2026-01-01T00:00:00Z", agent=None, text=None,
                                 payload=r["payload"], properties={"app": r["app"], **({"instance": r["instance"]}
                                                                                       if r["instance"] else {})})
                        for n, r in enumerate(opened + records, 1) if n > after and r["type"] in types]
        got = views_home.assembled(agent_home, views_home.notices_of(Events(), agent_home))
        self.assertEqual(list(got), FIELDS + ["more"])          # the page's order; a field it doesn't know, after
        self.assertIs(got["gatherers"][0], unread)
        self.assertEqual(list(got["gatherers"][1]), ["name", "policy", "agents", "apps", "last", "created"])
        no_log = views_home.assembled({**agent_home, "home": os.path.join(self.tmp.name, "none")},
                                      views_home.notices_of(Events(), agent_home))
        self.assertNotIn("apps", no_log["gatherers"][1])           # a home with no log yet: none read
        self.assertEqual(got["gatherers"][1]["apps"], {"i1": {"app": "bell", "last": 5.0, "notices": [
            {"id": "n1", "key": None, "title": "Hi", "text": None, "show": None, "where": None, "at": 5.0}]}})
        self.assertEqual({k: got[k] for k in READERS}, {"hiding": hiding.stored(), "titles": titles.stored(),
                                                        "saved": saved.stored(), "tasks": tasks.stored(),
                                                        "seen": seen.stored()})

    def test_the_agent_layer_names_the_app_host_s_records_as_the_application_does(self):
        self.assertEqual(agent_log.APP_RECORDS, HOST_RECORDS)
        self.assertLessEqual(set(views_home.NOTICE_RECORDS), set(agent_log.APP_RECORDS))


if __name__ == "__main__":
    unittest.main()
