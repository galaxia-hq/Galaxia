"""Go to file's list of a folder's files (livedocs.file_list, galaxia.docs.files) -- git's in a git project, else a
walk. (The editor whose Go to file it is, galaxia-fileedit, and its Open dialog are a library of its own, with its own
tests.)"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.server import livedocs  # noqa: E402


class FileListTest(unittest.TestCase):
    """Go to file's list: the files under a folder, the nearest first, what listings leave out left out."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(os.path.realpath(self.tmp.name), "proj")
        for path in ("a.py", "src/b.py", "src/deep/c.py", "node_modules/pkg/index.js", ".git_not/x.txt",
                     "build/out.txt", "src/d.py.9" + livedocs.TEMP):
            os.makedirs(os.path.dirname(os.path.join(self.root, path)), exist_ok=True)
            with open(os.path.join(self.root, path), "w") as fh:
                fh.write("x")

    def test_a_walk_the_nearest_first(self):
        got = livedocs.file_list(self.root, self.root)
        self.assertFalse(got["git"] or got["more"])
        self.assertEqual(got["files"], ["a.py", ".git_not/x.txt", "build/out.txt", "src/b.py", "src/deep/c.py"])
        self.assertEqual(livedocs.file_list(os.path.join(self.root, "src"), self.root)["files"], ["b.py", "deep/c.py"])

    def test_a_walk_stops_at_its_most(self):
        with mock.patch.object(livedocs, "FILES_MAX", 2):
            got = livedocs.file_list(self.root, self.root)
        self.assertEqual(len(got["files"]), 2)
        self.assertTrue(got["more"])

    def test_a_link_to_a_folder_is_not_followed(self):
        os.symlink(self.root, os.path.join(self.root, "src", "loop"))
        self.assertNotIn("src/loop/a.py", livedocs.file_list(self.root, self.root)["files"])

    @unittest.skipIf(shutil.which("git") is None, "git is not installed")
    def test_in_a_git_project_git_s_list(self):
        git = lambda *a: subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True)   # noqa: E731
        git("init", "-q")
        with open(os.path.join(self.root, ".gitignore"), "w") as fh:
            fh.write("build/\n")
        git("add", "a.py", "src/b.py")
        os.remove(os.path.join(self.root, "src", "b.py"))              # deleted since it was added: not listed
        got = livedocs.file_list(self.root, self.root)
        self.assertTrue(got["git"])
        # tracked, and new ones git does not ignore; not build/ (ignored) nor node_modules (left out of listings)
        self.assertEqual(got["files"], [".gitignore", "a.py", ".git_not/x.txt", "src/deep/c.py"])
        self.assertEqual(livedocs.file_list(os.path.join(self.root, "src"), self.root)["files"], ["deep/c.py"])

    def test_what_it_refuses(self):
        with self.assertRaisesRegex(livedocs.DocError, "not a directory"):
            livedocs.file_list(os.path.join(self.root, "a.py"), self.root)
        with self.assertRaisesRegex(livedocs.DocError, "not under"):
            livedocs.file_list("/etc", self.root)


if __name__ == "__main__":
    unittest.main()
