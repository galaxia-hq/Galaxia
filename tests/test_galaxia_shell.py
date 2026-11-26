"""The system tier's calls of the shell's apps (DESIGN.md, "The end", step 5): `home`, `organize`, `layout`, `config`,
`manage_apps` and `notifications` -- what the Sidebar, Monitor, Groups, the Launcher, Notifications and Settings call in
place of the page's routes, and what the compositor reads the home through. As defined (definition.SYSTEM): each behind
its own system capability, a first party app's alone, the page's own (`layout`, the look, the computer's notifications)
the panel's to make; checked by the one check; answered by FakeGalaxia (the Python one: the kit's and @galaxia/app's
have their own tests). The server answers none of them yet (step 5a's second part)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from application_layer.testing import write_app  # noqa: E402
from galaxia_app import system  # noqa: E402
from galaxia_app.testing import EMPTY_HOME, FakeGalaxia  # noqa: E402
from galaxia_interface import capabilities as rules  # noqa: E402
from galaxia_interface import definition  # noqa: E402
from galaxia_interface.errors import Refused  # noqa: E402
from galaxia_interface.manifest import CAPABILITIES, parse  # noqa: E402

SHELL = ("home", "organize", "layout", "config", "manage_apps", "notifications")
CALLS = [c for c in definition.SYSTEM.values() if c.capability in SHELL]
#: The page's own: what acts on the page in front of the user, answered by the compositor (a panel's alone).
PAGE = {"layout.watch", "layout.show", "layout.close", "config.look", "notify.say", "notify.open", "notify.system",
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


def app(root: str, name: str, caps: str) -> str:
    return write_app(root, name, TOML.format(name=name, label=name.capitalize(), caps=caps),
                     "from galaxia_app import connect\n")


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


if __name__ == "__main__":
    unittest.main()
