"""Contributions (protocol 1.4; the interface's README, "Contributions"): what an app adds to the shared screen without
a panel -- its [[commands]], [[menus]], [[badges]] and [[status]] -- at Galaxia's own contribution points. Its backend
runs a command the user picked (`command`: commands.handle), given only what it was picked on; it sets a badge on an
actor it may reach (badges.set) and an item of the top bar (status.set); whoever draws a point reads them through the
system tier (contributions.watch) and runs a command there (commands.run), refused unless the app offers it at that
point and its target is of that point's shape. On FakeGalaxia, the conformance check, and a platform; and the slots
of the screen's own (`[panel] slot`), a first party app's alone, one app each."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.installer import finding  # noqa: E402
from application_layer.server.contributions import Contributions  # noqa: E402
from application_layer.testing import Platform, HomeBase, Panel, until, write_app  # noqa: E402
from galaxia_app import conformance  # noqa: E402
from galaxia_app.testing import FakeGalaxia  # noqa: E402
from galaxia_interface import capabilities  # noqa: E402
from galaxia_interface.errors import Invalid, NotFound, Refused  # noqa: E402
from galaxia_interface.manifest import load, parse  # noqa: E402

TOML = """
name = "beacon"
label = "Beacon"
version = "1"
galaxia = "1.4"

[backend]
command = ["python", "backend.py"]

[panel]
entry = "panel/index.html"

[[commands]]
name = "tidy"
title = "Tidy up"
icon = "sparkle"

[[commands]]
name = "sum"
title = "Sum up this actor"
palette = false

[[menus]]
command = "sum"
on = "actor.row"
when = "status == 'idle'"

[[menus]]
command = "tidy"
on = "panel"
when = "own"

[[badges]]
name = "notes"
title = "Notes about it"

[[status]]
name = "kept"
title = "Notes kept"
command = "tidy"
"""

BACKEND = '''
from galaxia_app import connect
from galaxia_interface.errors import Refused


def setup(galaxia):
    @galaxia.commands.handle("tidy")
    def tidy(target):
        galaxia.status.set("kept", text="tidied on " + target["point"], tip="what Beacon keeps")
        return {"tidied": target}

    @galaxia.commands.handle("sum")
    def sum_up(target):
        if target["channel"] == "nobody":
            raise Refused("nothing to sum up")
        here = galaxia.at(galaxia.instances.list()[0])
        here.badges.set("notes", target["channel"], value="3", tip="three notes")
        return {"summed": target["channel"]}


if __name__ == "__main__":
    g = connect()
    setup(g)
    g.run()
'''


def beacon(root: str, toml: str = TOML) -> str:
    return write_app(root, "beacon", toml, BACKEND)


class ManifestTest(unittest.TestCase):
    def test_what_it_adds_is_shown_before_it_is_installed(self):
        m = load(beacon(tempfile.mkdtemp()))
        self.assertEqual(m.added(), [
            "the command “Tidy up”, in the command palette, a panel's menu and its item in the top bar",
            "the command “Sum up this actor”, in an actor's menu in the list",
            "the badge “Notes about it” on actors' rows",
            "“Notes kept” in the top bar"])
        self.assertTrue(m.offers("tidy", "palette") and m.offers("tidy", "panel") and m.offers("tidy", "status"))
        self.assertFalse(m.offers("sum", "palette") or m.offers("sum", "tab") or m.offers("none", "palette"))

    def test_a_slot_of_the_screen_s_own_is_a_first_party_app_s_alone(self):
        m = parse({"name": "dock", "panel": {"entry": "x.html", "slot": "side"}})
        self.assertEqual(m.slot, "side")
        self.assertIn("side slot", capabilities.install_refusal(m, False))
        self.assertIsNone(capabilities.install_refusal(m, True))
        self.assertIsNone(capabilities.install_refusal(parse({"name": "x", "panel": {"entry": "x.html"}}), False))


class OnTheFakeTest(unittest.TestCase):
    def setUp(self):
        self.folder = beacon(tempfile.mkdtemp())
        ns: dict = {}
        exec(compile(BACKEND, "backend.py", "exec"), ns)
        self.fake = FakeGalaxia(ns["setup"], folder=self.folder).__enter__()
        self.addCleanup(self.fake.__exit__, None, None, None)

    def test_a_command_runs_as_the_user_picks_it_given_only_what_it_was_picked_on(self):
        self.assertEqual(self.fake.command("tidy"), {"tidied": {"point": "palette"}})
        self.assertEqual(self.fake.status, {"kept": {"text": "tidied on palette", "tip": "what Beacon keeps"}})
        inst = self.fake.open(folder=self.folder)
        self.fake.attach(inst, "c1")
        got = self.fake.command("sum", {"point": "actor.row", "channel": "c1", "group": "group"})
        self.assertEqual(got, {"summed": "c1"})
        self.assertEqual(self.fake.badges, {(inst.id, "notes", "c1"): {"value": "3", "tip": "three notes"}})
        with self.assertRaises(Refused):
            self.fake.command("sum")                                    # not in the palette
        with self.assertRaises(Invalid):                                # more than the point gives
            self.fake.command("sum", {"point": "actor.row", "channel": "c1", "group": "g", "text": "secret"})

    def test_a_badge_only_on_an_agent_it_may_reach(self):
        inst = self.fake.open(folder=self.folder)
        here = self.fake.galaxia.at(inst)
        with self.assertRaises(Refused):                                # not attached, no `actors`
            here.badges.set("notes", "c9", value="1")
        self.fake.attach(inst, "c9")
        here.badges.set("notes", "c9", value="1")
        with self.assertRaises(Refused):
            here.badges.set("todo", "c9", value="1")                    # not declared
        here.badges.set("notes", "c9")                                  # taken off
        self.assertEqual(self.fake.badges, {})


class ConformanceTest(unittest.TestCase):
    def test_each_command_answered(self):
        folder = beacon(tempfile.mkdtemp())
        got = conformance.check([sys.executable, "backend.py"], folder, env={
            **os.environ, "PYTHONPATH": os.pathsep.join([os.path.join(ROOT, "application_layer", "sdk"),
                                                         os.path.join(ROOT, "application_layer", "interface")])})
        by = {name: (passed, said) for name, passed, said in got}
        self.assertEqual(by["command tidy"][0], True, got)
        self.assertEqual(by["command sum"][0], True, got)              # (on actor.row: its first menu)
        self.assertIn("actor.row", by["command sum"][1])

    def test_a_command_with_no_handler_fails(self):
        folder = beacon(tempfile.mkdtemp())
        with open(os.path.join(folder, "backend.py"), "w") as fh:
            fh.write("from galaxia_app import connect\ng = connect()\ng.run()\n")
        got = conformance.check([sys.executable, "backend.py"], folder, env={
            **os.environ, "PYTHONPATH": os.pathsep.join([os.path.join(ROOT, "application_layer", "sdk"),
                                                         os.path.join(ROOT, "application_layer", "interface")])})
        self.assertEqual({n: p for n, p, _ in got}["command tidy"], False, got)


class Hosted:
    def __init__(self, m):
        self.manifest = m


class RegistryTest(unittest.TestCase):
    def setUp(self):
        import threading
        self.m = load(beacon(tempfile.mkdtemp()))
        self.host = type("Host", (), {"lock": threading.RLock(), "apps": {"beacon": Hosted(self.m)}})()
        self.c = Contributions(self.host)
        self.inst = type("Inst", (), {"id": "i1", "gatherer": "g"})()

    def test_what_every_app_contributes_with_its_values(self):
        now = self.c.now()
        self.assertEqual([c["name"] for c in now["commands"]], ["tidy", "sum"])
        self.assertEqual(now["menus"][0], {"app": "beacon", "command": "sum", "on": "actor.row",
                                           "when": "status == 'idle'"})
        self.assertEqual((now["badges"], now["status"]), ([], []))     # none set: none drawn
        self.c.set_badge("beacon", self.inst, "notes", "c1", "3", "three")
        self.c.set_status("beacon", "kept", "4 notes")
        now = self.c.now()
        self.assertEqual(now["badges"], [{"app": "beacon", "label": "Beacon", "badge": "notes",
                                          "title": "Notes about it", "icon": "", "group": "g", "channel": "c1",
                                          "value": "3", "tip": "three"}])
        self.assertEqual(now["status"][0]["text"], "4 notes")
        self.c.closed("i1")                                             # its instance closed: its badges gone
        self.assertEqual(self.c.now()["badges"], [])
        self.host.apps = {}                                             # uninstalled: nothing of it
        self.assertEqual(self.c.now(), {"commands": [], "menus": [], "badges": [], "status": []})

    def test_watched_anew_as_it_changes(self):
        seen = []
        done = []
        import threading
        t = threading.Thread(target=lambda: seen.extend(x for x in self.c.watch(lambda: bool(done))), daemon=True)
        t.start()
        self.assertTrue(until(lambda: len(seen) == 1))
        self.c.set_status("beacon", "kept", "on")
        self.assertTrue(until(lambda: len(seen) == 2))
        self.c.set_status("beacon", "kept", "on")                       # the same: not told again
        time.sleep(0.2)
        self.assertEqual(len(seen), 2)
        done.append(True)
        self.c.wake()
        t.join(3)


class SlotsFoundTest(unittest.TestCase):
    def test_one_first_party_app_a_slot(self):
        root = tempfile.mkdtemp()
        for name in ("dock", "pier"):
            write_app(root, name, f'name = "{name}"\n[panel]\nentry = "panel/index.html"\nslot = "side"\n')
        write_app(root, "plain", 'name = "plain"\n[panel]\nentry = "panel/index.html"\nslot = "side"\n')
        for name in ("monitor", "groups"):                              # the overlay: any number, one shown at a time
            write_app(root, name, f'name = "{name}"\n[panel]\nentry = "panel/index.html"\nslot = "overlay"\n')
        home = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {finding.PATH_ENV: root, "GALAXIA_FIRST_PARTY_APPS": root}):
            found, broken = finding.find(home)
        self.assertIn("dock", found)
        self.assertNotIn("pier", found)
        self.assertIn("which dock has", broken[os.path.join(root, "pier")])
        self.assertIn("monitor", found)
        self.assertIn("groups", found)
        with mock.patch.dict(os.environ, {finding.PATH_ENV: root, "GALAXIA_FIRST_PARTY_APPS": ""}):
            found, broken = finding.find(home)                          # none first party: none holds a slot
        self.assertEqual(sorted(set(found) - {"chat", "settings", "notifications", "launcher", "sidebar",
                                              "file_activity"}),
                         ["dock", "groups", "monitor", "pier", "plain"])
        #  (Galaxia's own apart: Chat, Settings, Notifications, the Launcher, the Sidebar, File activity -- the
        #  Monitor's name is the test's too)


class InAPlatformTest(HomeBase):
    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp(dir=self.tmp.name)
        self.d = Platform(apps=[beacon(root)]).within(self)
        self.inst = self.d.open("beacon", "g", self.tmp.name, channel="c1")
        self.p = Panel.page(self.d, timeout=20)
        self.addCleanup(self.p.close)

    def call(self, name, args):
        got = self.p.call(name, args)
        self.assertNotIn("error", got, f"{name}: {got}")
        return got

    def test_the_page_watches_them_and_runs_a_command_where_it_is_offered(self):
        sid = self.call("contributions.watch", {})["stream"]
        first = self.p.item(sid)
        self.assertEqual([(c["app"], c["name"], c["palette"]) for c in first["commands"]],
                         [("beacon", "tidy", True), ("beacon", "sum", False)])
        self.assertEqual(first["status"], [])
        got = self.call("commands.run", {"app": "beacon", "command": "tidy", "target": {"point": "palette"}})
        self.assertEqual(got["value"], {"tidied": {"point": "palette"}})
        now = self.p.item(sid)
        self.assertEqual([(x["item"], x["text"], x["command"]) for x in now["status"]],
                         [("kept", "tidied on palette", "tidy")])
        got = self.call("commands.run", {"app": "beacon", "command": "sum",
                                         "target": {"point": "actor.row", "channel": "c1", "group": "g"}})
        self.assertEqual(got["value"], {"summed": "c1"})
        now = self.p.item(sid)
        self.assertEqual([(b["badge"], b["group"], b["channel"], b["value"]) for b in now["badges"]],
                         [("notes", "g", "c1", "3")])
        self.d.post("/api/apps/close", {"app": "beacon", "gatherer": "g", "instance": self.inst.id})
        self.assertEqual(self.p.item(sid)["badges"], [])                # its instance closed: its badges gone

    def test_refused_where_it_is_not_offered_or_its_target_is_not_the_point_s(self):
        for args, kind in (({"app": "beacon", "command": "sum", "target": {"point": "palette"}}, "refused"),
                           ({"app": "beacon", "command": "sum", "target": {"point": "tab", "tab": "t",
                                                                          "actors": [], "panels": []}}, "refused"),
                           ({"app": "beacon", "command": "none", "target": {"point": "palette"}}, "not_found"),
                           ({"app": "nowhere", "command": "tidy", "target": {"point": "palette"}}, "not_found"),
                           ({"app": "beacon", "command": "tidy", "target": {"point": "palette", "secret": 1}},
                            "invalid"),
                           ({"app": "beacon", "command": "tidy", "target": {"point": "status", "item": "other"}},
                            "refused")):
            with self.subTest(args):
                self.assertEqual(self.p.call("commands.run", args).get("error"), kind)
        got = self.p.call("commands.run", {"app": "beacon", "command": "sum", "target": {
            "point": "actor.row", "channel": "nobody", "group": "g"}})   # the app's own refusal, its words
        self.assertEqual((got.get("error"), got.get("message")), ("refused", "nothing to sum up"))

    def test_an_app_not_first_party_draws_no_contributions(self):
        from wsproto.events import Request  # noqa: F401 - (the panel's own connection, as an app's panel)
        panel = Panel(self.d, "beacon", self.inst, timeout=20)
        self.addCleanup(panel.close)
        self.assertEqual(panel.call("contributions.watch", {}).get("error"), "refused")
        self.assertEqual(panel.call("badges.set", {"badge": "notes", "channel": "c1", "value": "1"}), {"value": None})
        self.assertEqual(panel.call("badges.set", {"badge": "notes", "channel": "c2", "value": "1"}).get("error"),
                         "refused")                                     # not attached, no `actors`
        listed = next(a for a in self.d.get("/api/apps")["apps"] if a["name"] == "beacon")
        self.assertEqual((listed["slot"], [c["name"] for c in listed["commands"]]), ("panel", ["tidy", "sum"]))

    def test_a_drop_is_handed_to_the_panel_it_is_let_go_on_and_answered_whether_it_took_it(self):
        panel = Panel(self.d, "beacon", self.inst, timeout=20)
        self.addCleanup(panel.close)
        took = []
        panel.handle("drop", lambda a: took.append(a) or a["item"]["kind"] == "actor")
        base = {"group": "g", "id": self.inst.id, "panel": panel.id, "handler": "drop"}
        with panel.serving(), self.d.system() as page:                    # the page hands the panel the drop
            got = page.value("apps.handle", {**base, "args": {"item": {"kind": "actor", "channel": "c1"},
                                                              "x": 3, "y": 4}})
            self.assertEqual(got, {"value": True})
            got = page.value("apps.handle", {**base, "args": {"item": {"kind": "text", "text": "x"},
                                                              "x": 0, "y": 0}})
            self.assertEqual(got, {"value": False})
        self.assertEqual(took[0], {"item": {"kind": "actor", "channel": "c1"}, "x": 3, "y": 4})


if __name__ == "__main__":
    unittest.main()
