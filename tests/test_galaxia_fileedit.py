"""galaxia_app.fileedit's backend, FileEdit (the test app Filer's, tests/filer/), alone against the fake Galaxia: which
files its panels have open (`edit/opened`), what its agents' tools and the guard on their own edit tools do with a file
open or not, its mode and how it takes changes on disk -- each told to its panels, and its mode to its agents."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from filer_app import FILER, filer  # noqa: E402
from galaxia_app.fileedit import chooser  # noqa: E402
from galaxia_app.testing import FakeGalaxia  # noqa: E402


class Docs:
    """The shared files, as far as an agent's change reaches them: the file as the pages have it, and what was put."""

    def __init__(self, text: str):
        self.text, self.puts = text, []

    def view(self, path, root, channel=None):
        return self.text

    def state(self, path, root):
        return {"conflicts": []}

    def put(self, path, root, seen, wanted, by, how):
        self.puts.append((path, root, how, wanted, by))
        return {"landed": [1] if how == "live" else [], "held": [], "proposed": [1] if how == "propose" else []}


class FileEditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.realpath(self.tmp.name)
        self.path = os.path.join(self.root, "a.md")
        with open(self.path, "w") as fh:
            fh.write("one\n")
        self.docs = Docs("one\n")
        self.fake = FakeGalaxia(filer(), folder=FILER, docs=self.docs)
        self.addCleanup(self.fake.close)
        self.inst = self.fake.open(folder=self.root)
        self.fake.attach(self.inst, "c1")

    def post(self, route, body):
        r = self.fake.request(self.inst, "POST", route, body=json.dumps(body).encode())
        return r.status, json.loads(r.body)

    def opened(self, open_=True, panel="p1"):
        """The file open live in panel `panel`, or (`open_` false) no longer: as that panel's request says it."""
        r = self.fake.request(self.inst, "POST", "edit/opened", body={"path": self.path, "root": self.root,
                                                                      "open": open_}, panel=panel)
        return r.status, json.loads(r.body)

    def test_a_file_its_panel_has_open_is_changed_through_the_shared_files_and_its_agents_own_tools_sent_there(self):
        self.assertIsNone(self.fake.guard(self.inst, self.path, "c1"))       # none has it open: on disk, theirs
        got = self.fake.text(self.inst, "edit", {"path": self.path, "old_string": "one", "new_string": "1"}, "c1")
        self.assertIn("written on disk", got)
        self.assertEqual(self.docs.puts, [])
        self.fake.panels[self.inst.id] = 1
        self.assertEqual(self.opened(), (200, {"on_disk": "zone"}))
        self.assertIn("filer_edit", self.fake.guard(self.inst, self.path, "c1"))
        got = self.fake.text(self.inst, "edit", {"path": self.path, "old_string": "one", "new_string": "two"}, "c1")
        self.assertIn("open in the user's Filer", got)
        self.assertEqual([(p, h, w, b["channel"], b["via"]) for p, _, h, w, b in self.docs.puts],
                         [(self.path, "live", "two\n", "c1", "filer")])
        self.fake.panels[self.inst.id] = 0                                  # its panels gone without saying so
        self.assertIsNone(self.fake.guard(self.inst, self.path, "c1"))
        self.fake.panels[self.inst.id] = 1
        self.assertEqual(self.opened(False), (200, {"on_disk": "zone"}))   # closed there
        self.assertIsNone(self.fake.guard(self.inst, self.path, "c1"))
        self.opened()
        self.fake.panels[self.inst.id] = 2
        self.fake.panel_close(self.inst, "p1")                              # the page gone (its connection's close)
        self.assertIsNone(self.fake.guard(self.inst, self.path, "c1"))     # (another panel open still: not why)

    def test_the_panel_a_file_is_open_in_is_the_one_its_request_names_and_its_going_forgets_it(self):
        panel = self.fake.panel_open(self.inst)                             # its connection: panels.on_open
        r = self.fake.request(self.inst, "POST", "edit/opened", body={"path": self.path, "root": self.root},
                              panel=panel)
        self.assertEqual(r.status, 200)
        self.assertIn("filer_edit", self.fake.guard(self.inst, self.path, "c1"))
        other = self.fake.panel_open(self.inst)
        self.fake.panel_close(self.inst, other)                             # another panel gone: still open here
        self.assertIn("filer_edit", self.fake.guard(self.inst, self.path, "c1"))
        self.fake.panel_close(self.inst, panel)                             # its own: panels.on_close forgets it
        self.fake.panels[self.inst.id] = 1                                  # (another panel open: not why)
        self.assertIsNone(self.fake.guard(self.inst, self.path, "c1"))
        self.assertEqual(self.fake.request(self.inst, "POST", "edit/opened", body={"path": self.path}).status, 400)

    def test_its_mode_set_is_kept_told_to_its_panels_and_to_its_agents_that_used_its_tools(self):
        self.fake.panels[self.inst.id] = 1
        self.opened()
        self.fake.text(self.inst, "read", {"path": self.path}, "c1")         # c1 has used its tools
        self.assertEqual(self.post("mode", {"mode": "review"})[1]["mode"], "review")
        self.assertEqual(self.fake.events("filer.mode"), [{"mode": "review", "by": ""}])
        self.assertIn((self.inst.id, {"mode": "review"}), self.fake.told)
        told = [r for r in self.fake.rows if r["type"] == "context_stream"]
        self.assertEqual([r["properties"]["channel"] for r in told], ["c1"])
        self.assertIn("Review", told[0]["payload"]["text"])
        got = self.fake.text(self.inst, "write", {"path": self.path, "content": "new\n"}, "c1")
        self.assertIn("Proposed", got)
        self.assertEqual(self.docs.puts[-1][2], "propose")
        self.post("mode", {"mode": "handsoff"})
        self.assertIn("Hands off", self.fake.guard(self.inst, self.path, "c1"))
        self.assertTrue(self.fake.tool(self.inst, "write", {"path": self.path, "content": "x"}, "c1")["isError"])
        self.assertEqual(self.post("mode", {"mode": "fast"})[0], 400)

    def test_how_it_takes_changes_on_disk_is_kept_and_told_to_its_panels(self):
        self.assertEqual(self.fake.request(self.inst, "GET", "on_disk").status, 200)
        self.assertEqual(self.post("on_disk", {"on_disk": "ask"})[1], {"on_disk": "ask", "choices": ["never", "zone", "ask"]})
        self.assertEqual(self.fake.events("filer.on_disk"), [{"on_disk": "ask", "by": ""}])
        self.assertIn((self.inst.id, {"on_disk": "ask"}), self.fake.told)   # each panel holds its files so
        self.fake.panels[self.inst.id] = 1
        self.assertEqual(self.opened(), (200, {"on_disk": "ask"}))           # a file opened after: told it too
        self.assertEqual(self.post("on_disk", {"on_disk": "sometimes"})[0], 400)

    def test_a_relative_path_is_the_agents_folder_s_else_the_instance_s_never_the_app_s_own(self):
        here = os.getcwd()
        os.chdir(FILER)                                               # the process's folder, as the dashboard runs it
        self.addCleanup(os.chdir, here)
        self.fake.text(self.inst, "write", {"path": "b.md", "content": "b\n"}, {"gatherer": "g", "folder": self.root})
        self.fake.text(self.inst, "write", {"path": "c.md", "content": "c\n"}, "c1")        # no folder of its own
        self.assertEqual(sorted(f for f in os.listdir(self.root) if f.endswith(".md")), ["a.md", "b.md", "c.md"])
        self.assertFalse([f for f in os.listdir(FILER) if f.endswith(".md")])  # nothing in the app's own folder

    def test_the_home_folder_and_a_request_naming_no_instance(self):
        r = self.fake.request(self.inst, "GET", "edit/home")
        self.assertEqual(json.loads(r.body), {"home": os.path.expanduser("~"), "choose": chooser.name()})   # its dialog
        r = self.fake.request(self.inst, "GET", "edit/home", {"_here": "0"})            # a page elsewhere: none
        self.assertIsNone(json.loads(r.body)["choose"])
        r = self.fake.request(None, "GET", "mode")
        self.assertEqual(r.status, 404)


if __name__ == "__main__":
    unittest.main()
