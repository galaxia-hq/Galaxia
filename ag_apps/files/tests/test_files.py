"""The Files app (app.toml, backend.py): what it is -- its one tool, the files it takes, the Editor's instances it takes
over (`replaces`, which Galaxia's own tests check on its test apps) -- and a file open plain through a real dashboard:
read with its version, saved whole, not over a change made on disk since; a folder said to be one; files_open showing
a file or a folder; the listing's writers asked for the window the panel asks. Its file editing is galaxia_app.fileedit's,
which Galaxia's own tests cover (its tests/test_dashboard_editor*.py, on a test app of its own).

Run as the app's own repository runs them, from its folder, with Galaxia installed (its backend imported by its
package's name, galaxia_files): `python -m unittest discover -s tests`."""
import json
import os
import tempfile
import time
import unittest
import urllib.parse

from application_layer.testing import Dashboard, HomeBase  # Galaxia's (and its galaxia_app) first
from galaxia_app import links
from galaxia_app.manifest import ManifestError, load, parse
from galaxia_app.testing import FakeGalaxia

from galaxia_files.backend import setup

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # its app.toml: what it may call


class ManifestTest(unittest.TestCase):
    def test_it_shows_files_for_any_agent_who_edits_them_with_its_own_tools(self):
        files = load(APP)
        self.assertEqual([t.name for t in files.tools], ["open"])            # its agents edit with their own tools
        self.assertEqual([(h.intent, h.types) for h in files.handles], [("open-file", ())])
        self.assertEqual(files.replaces, ("editor",))
        self.assertEqual((files.access, files.agent.offered, files.capabilities.edit_guard), ("group", False, False))
        self.assertEqual(files.on_task, "folder")                           # "+": Files at the actor's directory
        self.assertTrue(files.capabilities.docs and files.capabilities.message_actors and files.capabilities.actors)
        self.assertEqual(files.instances, "many")
        self.assertNotIn("editor_", files.instructions)
        self.assertNotIn("preview", files.instructions)
        self.assertEqual(files.backend.command, ("python", "-m", "galaxia_files.backend"))   # a program of its own

    def test_it_opens_files_by_link_a_path_written_with_no_app_too(self):
        files = load(APP)
        self.assertEqual([(k.form, k.paths) for k in files.links], [(links.FILE_FORM, True), ("folder/<path...>", False)])
        self.assertEqual(files.to_dict()["links"][0]["paths"], True)       # as the page reads it
        self.assertIn("ag://files/file/", files.told())                   # every agent of the group told how
        self.assertIn("ag://files/folder/", files.told())                 # and how to link a folder
        self.assertEqual(files.links[1].match("folder/Users/me/app/src"), {"path": "Users/me/app/src"})
        base = {"name": "a", "label": "A", "version": "1", "panel": {"entry": "index.html"}}
        with self.assertRaises(ManifestError):                            # `paths`: for the file form only
            parse({**base, "links": [{"form": "page/<id>", "paths": True}]})


class Listing:
    """The shared files, as the fake Galaxia is given them: a listing, what it was asked."""

    def __init__(self):
        self.asked = []

    def listing(self, dir, root, since=None):  # noqa: A002 - the definition's name
        self.asked.append((dir, root, since))
        return {"dir": dir, "entries": []}


class BackendTest(unittest.TestCase):
    """Its backend alone, against the fake Galaxia: files_open, and the window of the listing's writers."""

    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = os.path.realpath(self.tmp)
        self.docs = Listing()
        self.fake = self.enterContext(FakeGalaxia(setup, folder=APP, docs=self.docs))
        self.inst = self.fake.open(folder=self.root)

    def test_files_open_shows_a_file_at_its_line_and_a_folder_at_none(self):
        """A link to a folder (or a plain path an agent wrote to one) is shown in the panel's tree: files_open shows
        one too, at no line; one not there, or with no panel open, is refused."""
        src = os.path.join(self.root, "src")
        os.mkdir(src)
        with open(os.path.join(src, "a.py"), "w") as fh:
            fh.write("x = 1\n")
        self.assertIn("not open now", self.fake.text(self.inst, "open", {"path": src}, "c1"))
        self.fake.panels[self.inst.id] = 1
        shown = self.fake.tool(self.inst, "open", {"path": src + "/", "line": 7}, "c1")
        self.assertFalse(shown["isError"], shown)
        self.fake.tool(self.inst, "open", {"path": "src/a.py", "line": 3}, {"channel": "c1", "folder": self.root})
        self.assertEqual([m for _, m in self.fake.told], [{"show": {"path": src, "line": 0}},       # a folder: no lines
                                                         {"show": {"path": os.path.join(src, "a.py"), "line": 3}}])
        missing = self.fake.tool(self.inst, "open", {"path": src + "/gone"}, "c1")
        self.assertTrue(missing["isError"])
        self.assertIn("no such file or folder", missing["content"][0]["text"])

    def test_the_listing_is_asked_for_the_window_its_panel_asks(self):
        since = int(time.time() - 600)
        got = self.fake.request(self.inst, "GET", "edit/list", {"dir": self.root, "root": "/", "since": str(since)})
        self.assertEqual(got.status, 200, got.body)
        self.assertIn("choose", json.loads(got.body))                   # whether the Open dialog is there: said too
        self.fake.request(self.inst, "GET", "edit/list", {"dir": self.root, "root": "/"})
        self.assertEqual(self.docs.asked, [(self.root, "/", float(since)), (self.root, "/", None)])


class PlainTest(HomeBase):
    """A file open plain in the Files app, through a dashboard with it installed: read with its version (edit/text),
    saved whole (edit/put) -- refused, 409, over a change made on disk since, unless forced -- and a folder said to be
    one (edit/about)."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.tmp.name)
        self.file = os.path.join(self.root, "notes.md")
        with open(self.file, "w") as fh:
            fh.write("one\ntwo\n")
        self.d = Dashboard(apps=[APP]).within(self)
        self.inst = self.d.open("files", "g", self.root)

    def at(self, path, method="GET", body=None):
        status, got, _ = self.d.app_ask("files", self.inst, method, path, body)
        return status, got

    def text(self, have=""):
        return self.at(f"edit/text?path={urllib.parse.quote(self.file)}&root=/&have={have}")[1]

    def test_read_with_its_version_saved_whole_and_not_over_a_change_made_since(self):
        got = self.text()
        self.assertEqual(got["text"], "one\ntwo\n")
        self.assertEqual(self.text(got["version"]), {"version": got["version"], "same": True})   # unchanged: no text
        status, put = self.at("edit/put", "POST", {"path": self.file, "root": "/", "text": "one\n2\n",
                                                   "base": got["version"]})
        self.assertEqual(status, 200)
        with open(self.file) as fh:
            self.assertEqual(fh.read(), "one\n2\n")
        time.sleep(0.01)
        with open(self.file, "w") as fh:                         # an actor's change, on disk
            fh.write("one\n2\nthree\n")
        status, refused = self.at("edit/put", "POST", {"path": self.file, "root": "/", "text": "mine\n",
                                                       "base": put["version"]})
        self.assertEqual(status, 409)
        self.assertEqual((refused["error"], refused["message"]), ("conflict", "changed on disk since you opened it"))
        with open(self.file) as fh:
            self.assertEqual(fh.read(), "one\n2\nthree\n")   # kept
        self.assertEqual(self.text(put["version"])["text"], "one\n2\nthree\n")
        status, _ = self.at("edit/put", "POST", {"path": self.file, "root": "/", "text": "mine\n",
                                                 "base": put["version"], "force": True})   # the reader's Keep mine
        self.assertEqual(status, 200)
        with open(self.file) as fh:
            self.assertEqual(fh.read(), "mine\n")
        os.remove(self.file)
        self.assertEqual(self.text(), {"version": None, "missing": True})
        status, _ = self.at("edit/put", "POST", {"path": self.file, "root": "/", "text": "back\n", "base": None})
        self.assertEqual(status, 200)                            # Save restores a file deleted on disk

    def test_a_folder_is_said_to_be_one(self):
        """A link to a folder (or a plain path an agent wrote to one) is shown in the panel's tree: edit/about says it
        is a folder."""
        src = os.path.join(self.root, "src")
        os.mkdir(src)
        status, got = self.at(f"edit/about?path={urllib.parse.quote(src)}&root=/")
        self.assertEqual((status, got["kind"], got["real"]), (200, "folder", src))
        self.assertEqual(self.at(f"edit/about?path={urllib.parse.quote(self.file)}&root=/")[1]["kind"], "text")

    def test_its_agents_tool_is_called_through_the_dashboard(self):
        """files_open through the dashboard, as an agent's call reaches it: with no panel open, said so."""
        got = self.d.post("/api/apps/call", {"app": "files", "gatherer": "g", "instance": self.inst.id, "tool": "open",
                                             "args": {"path": self.file, "line": 2}})
        self.assertTrue(got["isError"])
        self.assertIn("not open now", got["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
