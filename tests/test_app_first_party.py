"""First party apps and the capabilities only they may ask, the system tier's: `chat`, an agent's pane. An app is first
party when Galaxia ships it -- read from its folder in the repository's apps/ -- decided by one function
(galaxia_interface's capabilities.first_party); a test makes one first party by GALAXIA_FIRST_PARTY_APPS, never by
shipping one. The capability rules refuse its `chat` calls to any app that is not first party, and to one that does not
ask it. (The installer's refusal and the platform's own check are the TypeScript platform's: its installer and dispatch
tests, and test_app_installer's.)"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
import galaxia  # noqa: E402,F401 - this checkout's galaxia_app first (galaxia/sdk)
from galaxia_interface import capabilities as rules  # noqa: E402
from galaxia_interface import definition  # noqa: E402
from galaxia_interface.errors import Refused  # noqa: E402
from galaxia_interface.manifest import CAPABILITIES, load, parse  # noqa: E402

TOML = """
name = "pane"
label = "Pane"
version = "1"
galaxia = "1.3"
[panel]
entry = "index.html"
[capabilities]
chat = true
"""


def app_in(root: str, toml: str = TOML, name: str = "pane") -> str:
    folder = os.path.join(root, name)
    os.makedirs(folder)
    with open(os.path.join(folder, "app.toml"), "w") as fh:
        fh.write(toml)
    with open(os.path.join(folder, "index.html"), "w") as fh:
        fh.write("<!doctype html><title>pane</title>")
    return folder


#: A system call of `chat`'s, for this test (definition.SYSTEM has the pane's).
PROBE = definition.Call("agents.probe", definition.BOTH, {"channel": "string"}, "object", "chat")


class FirstPartyTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def test_the_capability_an_app_asks_and_the_user_is_shown(self):
        m = parse({"name": "pane", "label": "Pane", "capabilities": {"chat": True}})
        self.assertTrue(m.capabilities.chat)
        self.assertTrue(m.to_dict()["capabilities"]["chat"])
        self.assertIn(CAPABILITIES["chat"], m.capabilities.asked())
        self.assertIn("only an app that comes with Galaxia", CAPABILITIES["chat"])
        self.assertFalse(parse({"name": "plain"}).capabilities.chat)
        self.assertEqual(rules.FIRST_PARTY_ONLY, definition.SYSTEM_CAPABILITIES)      # chat, and the shell's after it
        self.assertEqual(rules.FIRST_PARTY_ONLY[0], "chat")

    def test_an_app_shipped_with_galaxia_is_first_party_and_no_other(self):
        shipped = os.path.join(self.root, "apps")
        m = load(app_in(shipped))
        self.assertTrue(rules.first_party(m, (shipped,)))
        self.assertFalse(rules.first_party(m))                              # not shipped: no folder named
        self.assertFalse(rules.first_party(m, (self.root,)))               # its folder directly in it, not deeper
        self.assertFalse(rules.first_party(parse({"name": "pane"}), (shipped,)))   # read from no folder
        linked = os.path.join(self.root, "elsewhere")
        os.makedirs(linked)
        os.symlink(os.path.join(shipped, "pane"), os.path.join(linked, "pane"))
        self.assertTrue(rules.first_party(load(os.path.join(linked, "pane")), (shipped,)))   # its real folder's
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertTrue(os.path.isfile(os.path.join(root, "apps", "README.md")))        # the repository's, at its top

    def test_a_test_makes_one_first_party_by_its_folder_in_the_environment(self):
        tests = os.path.join(self.root, "first-party")
        m = load(app_in(tests))
        self.assertFalse(rules.first_party(m))
        with mock.patch.dict(os.environ, {rules.FIRST_PARTY_ENV: os.pathsep.join(["/nowhere", tests])}):
            self.assertTrue(rules.first_party(m))
        self.assertIsNone(rules.first_party_refusal(parse({"name": "plain"})))
        said = rules.first_party_refusal(m)
        self.assertIn("capabilities.chat", said)
        self.assertIn("only an app that comes with Galaxia", said)

    def test_each_chat_call_needs_the_capability_and_first_party(self):
        shipped = os.path.join(self.root, "shipped")
        first = load(app_in(shipped))
        asks_not = load(app_in(shipped, TOML.replace("chat = true", "notify = true"), "other"))
        elsewhere = load(app_in(os.path.join(self.root, "path")))
        args = {"channel": "c9"}
        with mock.patch.dict(definition.SYSTEM, {PROBE.name: PROBE}):
            for way in (definition.BACKEND, definition.PANEL):
                rules.check(first, PROBE.name, args, (), way, first_party=True)
                with self.assertRaisesRegex(Refused, "only an app that comes with Galaxia"):
                    rules.check(elsewhere, PROBE.name, args, (), way, first_party=False)
                with self.assertRaisesRegex(Refused, r"capabilities\.chat"):
                    rules.check(asks_not, PROBE.name, args, (), way, first_party=True)


if __name__ == "__main__":
    unittest.main()
