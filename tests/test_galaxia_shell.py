"""The system tier's calls of the shell's apps (DESIGN.md, "The end", step 5): `home`, `organize`, `layout`, `config`,
`manage_apps` and `notifications` -- what the Sidebar, Monitor, Groups, the Launcher, Notifications and Settings call in
place of the page's routes, and what the compositor reads the home through. As defined (definition.SYSTEM): each behind
its own system capability, a first party app's alone, the page's own (`layout`, the look, the computer's notifications)
the panel's to make; checked by the one check; answered by FakeGalaxia (the Python one: the kit's and @galaxia/app's
have their own tests). Through a real dashboard on a test home, as a first party panel makes them: the home read and
followed (its open instances among it, by topic), the apps listed, the monitor, what was seen; the home arranged
(actors started and saved, groups, folders, tasks, apps opened, named, closed) as the page's routes arrange it; an
instance's word followed and a handler handed to its panel; a notification dismissed. The page's own calls (`where`
"panel") are the compositor's: frontend/compositor's tests."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from application_layer.testing import Dashboard, HomeBase, Panel, write_app  # noqa: E402
from galaxia_app import system  # noqa: E402
from galaxia_app.testing import EMPTY_HOME, FakeGalaxia  # noqa: E402
from galaxia_interface import capabilities as rules  # noqa: E402
from galaxia_interface import definition  # noqa: E402
from galaxia_interface.errors import Refused  # noqa: E402
from galaxia_interface.manifest import CAPABILITIES, parse  # noqa: E402

SHELL = ("home", "organize", "layout", "config", "manage_apps", "notifications")
CALLS = [c for c in definition.SYSTEM.values() if c.capability in SHELL]
#: The page's own: what acts on the page in front of the user, answered by the compositor (a panel's alone).
PAGE = {"layout.watch", "layout.show", "layout.close", "layout.follow", "config.look", "notify.say", "notify.open", "notify.system",
        "notify.leave"}
SAMPLE = {"string": "x", "boolean": True, "integer": 1, "number": 1.0, "object": {}, "array": [], "bytes": b"x"}

TOML = """
name = "{name}"
label = "{label}"
version = "1"
galaxia = "1.3"
instances = "many"
[backend]
command = ["python", "backend.py"]
[panel]
entry = "panel/index.html"
[capabilities]
{caps}
"""


def required(c: definition.Call) -> dict:
    return {p.rstrip("?"): SAMPLE[t] for p, t in c.params.items() if not p.endswith("?")}


BACKEND = '''
from galaxia_app import connect

if __name__ == "__main__":
    connect().run()
'''


def app(root: str, name: str, caps: str) -> str:
    return write_app(root, name, TOML.format(name=name, label=name.capitalize(), caps=caps), BACKEND)


def _setup(galaxia):
    pass


class DefinitionTest(unittest.TestCase):
    def test_six_capabilities_after_chat_each_its_calls(self):
        self.assertEqual(definition.SYSTEM_CAPABILITIES[:len(SHELL) + 1], ("chat", *SHELL))   # (then 1.4's
        self.assertEqual(definition.SYSTEM_CAPABILITIES[len(SHELL) + 1:], ("contributions",))  # contributions')
        for cap in SHELL:
            with self.subTest(cap):
                self.assertTrue([c for c in CALLS if c.capability == cap], f"{cap}: no call needs it")
                self.assertIn("only an app that comes with Galaxia", CAPABILITIES[cap])
        self.assertEqual({c.name for c in CALLS if c.where == definition.PANEL}, PAGE)
        self.assertTrue(all(c.where == definition.BOTH for c in CALLS if c.name not in PAGE))
        streams = {c.name for c in CALLS if c.stream}
        self.assertEqual(streams, {"home.watch", "apps.watch", "layout.watch", "notify.system"})

    def test_none_of_them_public(self):
        """Named as no public call -- none extends one -- in no recorded public schema, and the public `notify` (an
        app's own notifications) is not the system tier's `notifications`."""
        import glob
        names = {c.name for c in CALLS}
        self.assertEqual(names & set(definition.CALLS), set())
        for path in glob.glob(os.path.join(ROOT, "tests", "galaxia_schema", "*.json")):
            with open(path) as fh:
                self.assertEqual(names & set(json.load(fh)["calls"]), set(), path)
        self.assertNotIn("notify", definition.SYSTEM_CAPABILITIES)
        self.assertEqual(definition.CALLS["notices.send"].capability, "notify")

    def test_typed_for_galaxia_s_own_apps_alone(self):
        for c in CALLS:
            part, what = c.name.split(".")
            with self.subTest(c.name):
                cls = getattr(system, "System" + part.capitalize(), None)
                if c.where == definition.PANEL:                 # the page's: the panel kit's alone
                    self.assertFalse(cls is not None and hasattr(cls, what))
                else:
                    self.assertTrue(callable(getattr(cls, what)))
        with open(os.path.join(ROOT, "frontend", "packages", "kit", "galaxia.d.ts")) as fh:
            public_dts = fh.read()
        for name in ("readonly home", "readonly layout", "readonly folders", "monitor(", "movePlan("):
            self.assertNotIn(name, public_dts)

    def test_a_manifest_asks_them_and_installing_refuses_any_other_app(self):
        m = parse({"name": "side", "label": "Side", "capabilities": {c: True for c in SHELL}})
        for cap in SHELL:
            self.assertTrue(getattr(m.capabilities, cap))
            self.assertIs(m.to_dict()["capabilities"][cap], True)
            self.assertIn(CAPABILITIES[cap], m.capabilities.asked())
        self.assertFalse(any(getattr(parse({"name": "plain"}).capabilities, cap) for cap in SHELL))
        self.assertIn("only an app that comes with Galaxia", rules.install_refusal(m, False))
        self.assertIsNone(rules.install_refusal(m, True))


class CheckTest(unittest.TestCase):
    """Each call: allowed to a first party app asking its capability, from its side; refused to one asking every
    other system capability, and to an app not first party asking them all."""

    def test_each_behind_its_own_capability_a_first_party_app_s_alone(self):
        every = {c: True for c in definition.SYSTEM_CAPABILITIES}
        for c in CALLS:
            sides = ("panel",) if c.where == definition.PANEL else ("backend", "panel")
            others = parse({"name": "p", "capabilities": {k: True for k in every if k != c.capability}})
            mine = parse({"name": "p", "capabilities": {c.capability: True}})
            for side in sides:
                with self.subTest(call=c.name, side=side):
                    rules.check(mine, c.name, required(c), [], side, first_party=True)
                    with self.assertRaisesRegex(Refused, f"capabilities.{c.capability}"):
                        rules.check(others, c.name, required(c), [], side, first_party=True)
                    with self.assertRaisesRegex(Refused, "only an app that comes with Galaxia"):
                        rules.check(parse({"name": "p", "capabilities": every}), c.name, required(c), [], side,
                                    first_party=False)
            if c.where == definition.PANEL:
                with self.assertRaises(Refused):                       # the page's: never the backend's to make
                    rules.check(mine, c.name, required(c), [], "backend", first_party=True)


class FakeTest(unittest.TestCase):
    """FakeGalaxia answers them for a first party app asking them (galaxia_app.testing's module doc)."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        first = os.path.join(self.root, "first")
        env = mock.patch.dict(os.environ, {rules.FIRST_PARTY_ENV: first})
        env.start()
        self.addCleanup(env.stop)
        caps = "\n".join(f"{c} = true" for c in SHELL)
        self.fake = FakeGalaxia(_setup, folder=app(first, "side", caps))
        self.addCleanup(self.fake.close)
        self.inst = self.fake.open(folder=self.root)
        self.shell = system.at(self.fake.galaxia.at(self.inst))

    def test_the_home_read_and_followed(self):
        self.assertTrue(self.fake.galaxia.has("home.watch"))                    # served to it (its hello)
        self.assertFalse(self.fake.galaxia.has("layout.show"))                  # the page's: no backend's call
        self.assertEqual(self.shell.home.read(), EMPTY_HOME)
        stream = self.shell.home.watch(topics=["gatherers"])
        first = stream.get(5)
        self.assertEqual(first["home"], {"gatherers": [], "now": 0})
        home = {**EMPTY_HOME, "now": 5, "gatherers": [{"name": "g", "agents": []}]}
        self.fake.set_home(home)
        self.assertEqual(stream.get(5), {"home": {"gatherers": [{"name": "g", "agents": []}], "now": 5},
                                         "v": first["v"] + 1})
        stream.close()
        self.assertEqual(self.shell.home.read(topics=["now"]), {"now": 5})

    def test_a_stream_of_its_own_told_what_is_pushed(self):
        self.fake.answers["apps.watch"] = lambda args: {"name": "", "attached": [], "id": args["id"]}
        stream = self.shell.apps.watch("g", "i9")
        self.assertEqual(stream.get(5), {"name": "", "attached": [], "id": "i9"})
        self.fake.push("apps.watch", {"closed": "user"})
        self.assertEqual(stream.get(5), {"closed": "user"})
        stream.close()

    def test_apps_listed_and_closed_and_the_rest_answered(self):
        listed = self.shell.apps.list(group=self.inst.gatherer)
        self.assertEqual([i["id"] for i in listed["instances"]], [self.inst.id])
        self.assertEqual(listed["attached"], {self.inst.id: []})
        self.assertIsNone(self.shell.apps.close("g", "other"))
        self.assertEqual(self.fake.closed, ["other"])
        self.fake.answers["tasks.add"] = lambda args: {"tasks": {}, "now": 1, "task": 2, "attached": {}}
        self.assertEqual(self.shell.tasks.add("g", "c1", ["c2"])["task"], 2)
        self.assertEqual(self.shell.groups.move_plan("g", "h", channels=["c1"]), {})
        self.assertIsNone(self.shell.apps.discard("s1"))
        self.assertIn(("groups.move_plan", {"group": "g", "to": "h", "channels": ["c1"], "instance": self.inst.id}),
                      self.fake.calls)

    def test_refused_without_its_capability(self):
        first = os.path.join(self.root, "first")
        other = FakeGalaxia(_setup, folder=app(first, "pane", "chat = true"))
        self.addCleanup(other.close)
        here = other.galaxia.at(other.open(folder=self.root))
        self.assertFalse(other.galaxia.has("home.read"))
        with self.assertRaisesRegex(Refused, "capabilities.home"):
            system.at(here).home.read()


class DashboardTest(HomeBase):
    """A dashboard on a test home (group g: c1 on Codex, c2 on Claude Code), the sessions' tests' fake ag run for an
    agent started; the shell's app first party, asking every capability of the shell's (and `notify`), and one asking
    `chat` alone."""

    def setUp(self):
        super().setUp()
        from test_dashboard_sessions import FAKE_AG
        fake = os.path.join(self.tmp.name, "fake_ag.py")
        with open(fake, "w") as fh:
            fh.write(FAKE_AG)
        first = os.path.join(self.tmp.name, "first")
        env = mock.patch.dict(os.environ, {
            "AG_COMMAND": f"{sys.executable} {fake}", "FAKE_AG_LOG": os.path.join(self.tmp.name, "fake.log"),
            "FAKE_AG_DELAY": "0", "CLAUDE_CONFIG_DIR": os.path.join(self.tmp.name, "claude"),
            rules.FIRST_PARTY_ENV: first})
        env.start()
        self.addCleanup(env.stop)
        self.work = tempfile.mkdtemp(dir=self.tmp.name)
        caps = "\n".join(f"{c} = true" for c in (*SHELL, "notify"))          # (notify: a notice to dismiss)
        folders = [app(first, "side", caps), app(first, "pane", "chat = true")]
        self.d = Dashboard(apps=folders, live_updates=True).within(self)
        self.inst = self.d.open("side", "g", self.work)
        self.p = Panel(self.d, "side", self.inst, timeout=20)
        self.addCleanup(self.p.close)

    def value(self, call, args=None, p=None):
        got = (p or self.p).call(call, args or {})
        self.assertNotIn("error", got, f"{call}: {got}")
        return got.get("value")

    def error(self, call, args=None, p=None):
        got = (p or self.p).call(call, args or {})
        self.assertIn("error", got, f"{call}: {got}")
        return got

    def stream(self, call, args=None):
        got = self.p.call(call, args or {})
        self.assertIn("stream", got, f"{call}: {got}")
        return got["stream"]

    def item(self, sid, test=lambda item: True, timeout=20.0):
        """The stream's next item `test` takes, those before it passed over."""
        end = time.time() + timeout
        while time.time() < end:
            got = self.p.item(sid)
            if test(got):
                return got
        self.fail(f"stream {sid}: no such item")

    def changed(self, sid, kind, test=lambda change: True):
        """The stream's changes of the next item that has a change of records of `kind` `test` takes."""
        def has(item):
            return any(c["kind"] == kind and test(c) for c in item.get("changes") or ())
        return self.item(sid, has)["changes"]

    # -- the home

    def test_the_home_read_lists_every_open_instance_and_follows_what_is_asked(self):
        self.assertIn("home.watch", self.p.hello["hello"]["calls"])
        self.assertNotIn("layout.show", self.p.hello["hello"]["calls"])           # the page's: not over the socket
        home = self.value("home.read")
        self.assertEqual([g["name"] for g in home["gatherers"]], ["g"])
        self.assertEqual(home["instances"][self.inst.id]["app"], "side")
        self.assertEqual(home["instances"][self.inst.id]["attached"], [])
        self.assertEqual(set(self.value("home.read", {"topics": ["instances", "titles"]})),
                         {"instances", "titles", "now"})
        sid = self.stream("home.watch", {"topics": ["instances", "titles"]})
        first = self.item(sid)
        self.assertEqual(set(first["home"]), {"instances", "titles", "now"})
        self.value("apps.rename", {"group": "g", "id": self.inst.id, "name": "Mine"})
        got = self.changed(sid, "instance", lambda c: c.get("set", {}).get("name") == "Mine")
        self.assertTrue(all(c["kind"] in ("home", "instance") for c in got), got)   # what is followed alone
        self.value("groups.title", {"group": "g", "title": "Gee"})
        got = self.changed(sid, "home", lambda c: "titles" in c.get("set", {}))
        own = next(c for c in got if c["kind"] == "home")["set"]
        self.assertEqual((own["titles"], set(own) <= {"titles", "now"}), ({"g": "Gee"}, True))
        self.p.say({"cancel": sid})
        whole = self.stream("home.watch")                                           # every field, none named
        self.assertEqual(self.item(whole)["home"]["titles"], {"g": "Gee"})
        self.p.say({"cancel": whole})

    def test_the_overlay_s_panel_is_bound_to_no_instance(self):
        """Groups' (shipped: the overlay slot's) panel connects naming no instance, as an agent pane's does -- a place of
        the screen's own, no group's app: its system calls made all the same -- where a panel's of a task must name one."""
        groups = Panel(self.d, "groups", None, timeout=20)
        self.addCleanup(groups.close)
        self.assertIn("groups.move", groups.hello["hello"]["calls"])
        self.assertIn("gatherers", self.value("home.read", {"topics": ["gatherers"]}, p=groups))
        with self.assertRaises(ConnectionError):
            Panel(self.d, "side", None, timeout=20)

    def test_apps_listed_each_actor_s_turn_and_what_was_seen(self):
        listed = self.value("apps.list", {"group": "g"})
        self.assertEqual([i["id"] for i in listed["instances"]], [self.inst.id])
        self.assertEqual({a["name"]: a["first_party"] for a in listed["apps"]},
                         {"side": True, "pane": True, "chat": True, "groups": True})  # (Chat, Groups: shipped; the
        #                                                    page checks the system tier's of its own by it)
        self.assertEqual(set(listed) >= {"tasks", "now", "attached", "broken"}, True)
        self.assertEqual(self.value("apps.list")["instances"], [])                   # no group: none of a group's
        got = self.value("home.monitor", {"actors": [["g", "c1"], ["g", "c2", None]]})["actors"]
        self.assertEqual([a["channel"] for a in got], ["c1", "c2"])
        self.assertEqual(self.error("home.monitor", {"actors": [["g"]]})["error"], "invalid")
        self.assertEqual(self.value("home.seen", {"seen": [["g", "c1", 5.0]]})["g"]["c1"], 5.0)
        self.assertEqual(self.error("home.seen", {"seen": [["g", "c1"]]})["error"], "invalid")

    # -- the home arranged

    def test_groups_folders_and_tasks_as_the_page_s_routes_arrange_them(self):
        made = self.value("folders.create", {"name": "Work", "group": "g"})
        self.assertIn("g", made["folders"])
        fid = made["made"]
        self.value("folders.rename", {"id": fid, "to": "Play", "group": "g"})
        self.value("folders.file", {"items": ["c1"], "folder": fid, "group": "g"})
        folders = self.d.get("/api/home")["folders"]["g"]
        self.assertEqual([f["name"] for f in folders["folders"]], ["Play"])
        self.assertEqual(folders["filed"], {"c1": fid})
        self.value("folders.delete", {"id": fid, "group": "g"})
        self.assertEqual(self.d.get("/api/home")["folders"].get("g", {}).get("folders", []), [])
        top = self.value("folders.create", {"name": "Groups"})                     # a folder of groups
        self.assertEqual([f["name"] for f in top["gatherer_folders"]["folders"]], ["Groups"])
        self.assertEqual(self.error("folders.close", {"id": top["made"], "group": ""})["error"], "invalid")
        self.assertEqual(self.value("groups.hide", {"group": "g", "choice": "hidden"}), {"g": "hidden"})
        self.assertEqual(self.value("agents.save", {"group": "g", "channel": "c2", "saved": True}).keys(), {"g"})
        got = self.value("tasks.add", {"group": "g", "to": "c1", "items": ["c2"], "name": "Pair"})
        self.assertEqual(got["tasks"]["g"]["tasked"], {"c1": got["task"], "c2": got["task"]})
        self.value("tasks.rename", {"group": "g", "id": got["task"], "to": "Two"})
        self.assertEqual(self.d.get("/api/home")["tasks"]["g"]["tasks"][0]["name"], "Two")
        left = self.value("tasks.out", {"group": "g", "items": ["c2"]})["tasks"]       # (a task of one is none)
        self.assertEqual(left.get("g", {}).get("tasked", {}), {})
        self.assertEqual(self.error("tasks.add", {"group": "g", "to": "c1", "items": ["app:" + self.inst.id],
                                                  "name": 3})["error"], "invalid")      # (a name is text)
        group = self.value("groups.create", {"name": "Second"})
        self.assertIn(group["made"]["group"], [g["name"] for g in self.d.get("/api/home")["gatherers"]] +
                      list(self.d.get("/api/home")["titles"]))

    def test_an_actor_started_with_no_message(self):
        got = self.value("agents.create", {"group": "g", "cwd": self.work, "harness": "claude"})
        listed = [s["session_id"] for s in self.d.get("/api/sessions")]
        self.assertIn(got["session_id"], listed)
        self.assertEqual((got["gatherer"], got["cwd"]), ("g", self.work))

    def test_an_app_opened_followed_handed_a_handler_and_closed(self):
        other = self.value("apps.open", {"app": "side", "group": "g", "folder": self.work})
        self.assertNotEqual(other["id"], self.inst.id)                               # (any number of it)
        sid = self.stream("apps.watch", {"group": "g", "id": other["id"]})
        self.assertEqual(self.item(sid), {"name": "", "attached": []})
        self.value("apps.rename", {"group": "g", "id": other["id"], "name": "Other"})
        self.assertEqual(self.item(sid, lambda i: i.get("name") == "Other"), {"name": "Other", "attached": []})
        theirs = Panel(self.d, "side", type(self.inst).from_dict(other), timeout=20)
        self.addCleanup(theirs.close)
        self.value("apps.handle", {"group": "g", "id": other["id"], "panel": theirs.id, "handler": "intent",
                                   "args": {"kind": "open-url", "data": {"url": "https://example.com"}}})
        self.assertEqual(theirs.asked("intent"), {"kind": "open-url", "data": {"url": "https://example.com"}})
        self.assertEqual(self.error("apps.handle", {"group": "g", "id": other["id"], "panel": "nope",
                                                    "handler": "intent"})["error"], "not_found")
        self.assertIsNone(self.value("apps.sleep", {"group": "g", "id": other["id"]}))
        self.assertIsNone(self.value("apps.close", {"group": "g", "id": other["id"]}))
        self.assertEqual(self.item(sid, lambda i: "closed" in i), {"closed": "user"})
        self.assertNotIn(other["id"], self.value("home.read", {"topics": ["instances"]})["instances"])

    # -- what wants the user

    def test_a_notification_dismissed(self):
        """As the page's × settles one (POST /api/apps/notices/settle, by the user: test_app_notices.py has what the
        home lists of it then)."""
        nid = self.d.post("/api/apps/notify", {"app": "side", "gatherer": "g", "instance": self.inst.id,
                                               "title": "Look"})["id"]
        self.assertIsNone(self.value("notify.settle", {"group": "g", "id": self.inst.id, "which": nid}))
        self.assertEqual(self.error("notify.settle", {"group": "g", "id": "0" * 16, "which": nid})["error"],
                         "not_found")
        self.assertEqual(self.error("notify.settle", {"group": "g", "id": self.inst.id})["error"], "invalid")

    def test_refused_to_an_app_of_galaxia_s_not_asking_it(self):
        pane = Panel(self.d, "pane", self.d.open("pane", "g", self.work), timeout=20)
        self.addCleanup(pane.close)
        self.assertNotIn("home.read", pane.hello["hello"]["calls"])
        self.assertEqual(self.error("home.read", {}, p=pane)["error"], "refused")
        self.assertEqual(self.error("groups.title", {"group": "g", "title": "x"}, p=pane)["error"], "refused")


if __name__ == "__main__":
    unittest.main()
