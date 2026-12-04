"""The files shared live (galaxia.docs), through a platform, as an editor of them edits them: each file open one Yjs
document, which every page editing it shares (pycrdt here: the update format the browser's Yjs shares), with the file
on disk one more of its editors -- what is written to the file merged in, around what the pages typed and did not
save -- and apps' panels sharing it over their own connections (the test app Shelf's: galaxia.docs). The merge's own
cases are @galaxia/livedocs' (frontend/packages/livedocs/test/); the editor Files and LaTeX build on them,
galaxia-fileedit, is a library of its own, with its own tests."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.testing import Platform, HomeBase, Panel  # noqa: E402

SHELF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "apps", "shelf")

try:
    from pycrdt import Doc, Text
except ImportError:                                 # a page's copy is made with it
    Doc = Text = None


@unittest.skipIf(Doc is None, "pycrdt is not installed")
class PanelDocsTest(HomeBase):
    """The shared files through a platform (the server a process of its own), on the origin of the test app Shelf
    (tests/apps/shelf/, which asks `docs`): a file opened by each panel's own connection (galaxia.docs.open over
    /_galaxia/ws: each panel an editor of its own), edited, changed on disk and merged in, saved, its zone cleared -- by
    the panels' calls alone; one outside the instance's folder, not opened. (An editor built on them, galaxia-fileedit,
    is a library of its own, with its own tests.)"""

    def setUp(self):
        super().setUp()
        self.root = os.path.join(os.path.realpath(self.tmp.name), "work")
        os.makedirs(self.root)
        self.path = os.path.join(self.root, "a.md")
        with open(self.path, "w") as fh:
            fh.write("# Title\n\nBody.\n")
        self.d = Platform(apps=[SHELF]).within(self)
        self.inst = self.d.open("shelf", "g", self.root)

    def seat(self) -> Panel:
        s = Panel(self.d, "shelf", self.inst)
        self.addCleanup(s.close)
        return s

    def open(self, s: Panel, client: int):
        sid = s.call("docs.open", {"path": self.path, "root": self.root, "client": client})["stream"]
        init = s.item(sid, "init")
        doc = Doc()
        doc.apply_update(init["update"])
        return sid, doc, doc.get("text", type=Text)

    def test_two_pages_share_the_file_and_the_disk_s_changes(self):
        s1, s2 = self.seat(), self.seat()
        e1, d1, t1 = self.open(s1, 1)
        e2, d2, t2 = self.open(s2, 2)
        before = d1.get_state()
        t1.insert(len("# Title\n\n"), "Typed. ")
        state = s1.call("docs.edit", {"path": self.path, "root": self.root, "update": d1.get_update(before)})["value"]
        self.assertTrue(state["dirty"])
        d2.apply_update(s2.item(e2, "update")["update"])
        self.assertEqual(str(t2), "# Title\n\nTyped. Body.\n")
        with open(self.path, "a") as fh:                    # an actor's change on disk, merged in as it lands
            fh.write("\nMore.\n")
        for d, s, e in ((d1, s1, e1), (d2, s2, e2)):
            got = s.item(e, "update")
            self.assertTrue(got["disk"])
            d.apply_update(got["update"])
        self.assertEqual(str(t1), str(t2))
        self.assertEqual(str(t1), "# Title\n\nTyped. Body.\n\nMore.\n")
        saved = s1.call("docs.save", {"path": self.path, "root": self.root})["value"]
        self.assertFalse(saved["dirty"])
        with open(self.path) as fh:
            self.assertEqual(fh.read(), "# Title\n\nTyped. Body.\n\nMore.\n")
        self.assertTrue(saved["zone"])                                   # what s1 typed: kept after the save
        cleared = s1.call("docs.clear_zone", {"path": self.path, "root": self.root})["value"]
        self.assertEqual(cleared["zone"], [])

    def test_a_file_outside_its_folder_is_not_opened(self):
        refused = self.seat().call("docs.open", {"path": "/etc/hosts", "root": self.root, "client": 1})
        self.assertIn(refused.get("error"), ("invalid", "refused"))


if __name__ == "__main__":
    unittest.main()
