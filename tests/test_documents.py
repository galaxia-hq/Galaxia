"""The live documents an agent's branch is merged into, as the agent layer reaches them (agent_layer/api/documents.py):
fake documents driving the runtime's branches as the application's Editor does (ag_dashboard/livedocs.py) -- a
file open there taking the branch's change in its document, saved when it had nothing unsaved; a change to the lines
being edited held there, and settled by the reader; a file not open merged on disk -- and the Editor's own live
documents having each call of the interface."""

import inspect
import os
import random
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ag_dashboard import livedocs  # noqa: E402
from agent_layer.api import documents  # noqa: E402
from agent_layer.api.documents import DocumentError  # noqa: E402
from agent_layer.runtime import branches, sessions  # noqa: E402
from home_kit import home as dashboard_home  # noqa: E402
from test_dashboard_branches import git  # noqa: E402


class FakeDocument:
    """A file open in an Editor, as an application keeps one for the agent layer's branches (documents.py's Document):
    its text in memory (`text`), and as last saved (`disk`); its conflict zone, ranges of lines (`zone`, set by the
    test); the places branches hold in it (`held`, by id) and their marks (by agent), as shown; what its pages were
    sent (`sent`)."""

    def __init__(self, path):
        self.path, self.lock = path, threading.RLock()
        with open(path, encoding="utf-8") as fh:
            self.text = self.disk = fh.read()
        self.zone, self.held, self.marks, self.sent = [], {}, {}, []

    def content(self):
        return self.text

    def unsaved(self):
        return self.text != self.disk

    def zone_lines(self, text):
        return list(self.zone)

    def replace(self, text):
        self.text = text
        self.sent.append("update")

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(self.text)
        self.disk = self.text
        return self.state()

    def show_branch(self, session, path, held, marks, by):
        for k in [k for k, h in self.held.items() if (h.agent["session_id"], h.agent["path"]) == (session, path)]:
            del self.held[k]
        self.held.update({h.id: h for h in held})
        self.marks[by] = list(marks)
        self.sent.append("state")

    def settle_branch(self, held_id, take, text=None, theirs=None, mine=None):
        h = self.held.pop(held_id, None)
        if h is None:
            raise DocumentError("that conflict is settled already")
        raw = self.text.encode("utf-8")
        ours = text if take == "edited" else raw[h.start:h.end].decode("utf-8")
        put = {"mine": ours, "theirs": h.theirs, "both": ours + h.theirs, "edited": text}[take]
        self.text = (raw[:h.start] + put.encode("utf-8") + raw[h.end:]).decode("utf-8")
        return h, ours

    def restate(self):
        self.sent.append("state")
        return self.state()

    def state(self):
        return {"text": self.text, "held": sorted(self.held), "unsaved": self.unsaved()}

    def marked(self, by):
        raw = self.text.encode("utf-8")
        return [raw[a:b].decode("utf-8") for a, b in self.marks.get(by, [])]


class FakeDocuments:
    """The files open in an Editor (documents.py's Documents): `open` one as a page opens it, `settle` a place held as
    the reader does."""

    def __init__(self):
        self.files, self.branches = {}, None

    def document(self, path):
        return self.files.get(path)

    def attach(self, branches):
        self.branches = branches

    def open(self, path):
        doc = self.files[path] = FakeDocument(path)
        if self.branches is not None:
            self.branches.opened(path)
        return doc

    def settle(self, path, held_id, take, text=None):
        doc = self.files[path]
        return self.branches.settle(doc, doc.held[held_id], take, text)


class InterfaceTest(unittest.TestCase):
    def test_the_editor_s_live_documents_have_each_call(self):
        """livedocs.py's LiveDocs is the Documents, its Room a Document; branches.py's Branches the MergedBranches."""
        for protocol, implementation in ((documents.Documents, livedocs.LiveDocs), (documents.Document, livedocs.Room),
                                         (documents.MergedBranches, branches.Branches)):
            calls = [n for n, _ in inspect.getmembers(protocol, inspect.isfunction) if not n.startswith("_")]
            self.assertTrue(calls)
            for name in calls:
                with self.subTest(f"{implementation.__name__}.{name}"):
                    self.assertTrue(callable(getattr(implementation, name, None)))
                    want = list(inspect.signature(getattr(protocol, name)).parameters)
                    self.assertEqual(list(inspect.signature(getattr(implementation, name)).parameters)[:len(want)], want)

    def test_the_editor_s_errors_are_the_interface_s(self):
        self.assertIs(livedocs.DocError, DocumentError)
        self.assertTrue(issubclass(DocumentError, ValueError))        # the page is told it, a 400


class BranchesIntoDocumentsTest(unittest.TestCase):
    """A project with a commit, an actor's branch made from it, merged into the fake documents."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        top = os.path.realpath(self.tmp.name)
        saved = dashboard_home.HOME
        dashboard_home.HOME = os.path.join(top, "ag")
        self.addCleanup(setattr, dashboard_home, "HOME", saved)
        self.project = os.path.join(top, "work", "proj")
        os.makedirs(self.project)
        git(self.project, "init", "-q", "-b", "main")
        for k, v in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            git(self.project, "config", k, v)
        self.put(self.project, "notes.py", "def f():\n    return 1\n\nx = f()\n")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-qm", "start")
        self.started = sessions.Sessions()
        self.addCleanup(self.started.close)
        self.docs = FakeDocuments()
        self.branches = branches.Branches(self.docs, self.started, poll=3600)     # looked at by hand
        self.addCleanup(self.branches.close)
        self.path = os.path.join(self.project, "notes.py")

    def put(self, where, rel, text):
        path = os.path.join(where, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        st = os.stat(path)                           # a later mtime: the same second may not tell writes apart
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + random.randint(1, 10**6)))

    def on_disk(self):
        with open(self.path, encoding="utf-8") as fh:
            return fh.read()

    def branch(self, approve=False):
        branches.add_project("g", self.project)
        s = self.branches.create("g", self.project, approve=approve)
        b = next(x for x in self.branches.listed() if x["session_id"] == s["session_id"])
        return s, b["worktree"]

    def test_the_branches_attach_themselves_to_the_documents(self):
        self.assertIs(self.docs.branches, self.branches)

    def test_a_file_not_open_is_merged_on_disk(self):
        s, wt = self.branch()
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        self.branches.look(everything=True)
        self.assertEqual(self.on_disk(), "def f():\n    return 2\n\nx = f()\n")

    def test_an_open_file_takes_the_change_in_its_document_saved_and_marked(self):
        s, wt = self.branch()
        doc = self.docs.open(self.path)
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        self.branches.look(everything=True)
        self.assertEqual((doc.text, doc.disk), ("def f():\n    return 2\n\nx = f()\n",) * 2)   # nothing else unsaved
        self.assertEqual(self.on_disk(), doc.text)
        self.assertEqual(doc.marked(("g", s["session_id"])), ["    return 2\n"])
        self.assertIn("update", doc.sent)

    def test_with_changes_unsaved_it_takes_the_change_unsaved(self):
        s, wt = self.branch()
        doc = self.docs.open(self.path)
        doc.text = "def f():\n    return 1\n\nx = f()\ny = 0\n"              # typed, not saved
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        self.branches.look(everything=True)
        self.assertEqual(doc.text, "def f():\n    return 2\n\nx = f()\ny = 0\n")
        self.assertEqual(self.on_disk(), "def f():\n    return 1\n\nx = f()\n")   # the reader's to save

    def test_a_change_to_the_lines_being_edited_is_held_until_the_reader_settles_it(self):
        s, wt = self.branch()
        doc = self.docs.open(self.path)
        doc.zone = [(1, 2)]                                                  # "    return 1": being edited
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        self.branches.look(everything=True)
        [held] = doc.held.values()
        self.assertEqual((held.base, held.theirs, held.zone, held.agent["why"], held.agent["session_id"]),
                         ("    return 1\n", "    return 2\n", True, "zone", s["session_id"]))
        self.assertEqual(doc.text.encode()[held.start:held.end], b"    return 1\n")
        self.assertEqual(self.branches.listed()[0]["held"], {"notes.py": {"n": 1, "kind": "lines"}})
        self.assertEqual(self.branches.pending(self.path), 1)
        state = self.docs.settle(self.path, held.id, "theirs")              # Accept
        self.assertEqual(state, doc.state())
        self.assertEqual((doc.text, doc.held), ("def f():\n    return 2\n\nx = f()\n", {}))
        self.assertEqual(self.branches.listed()[0]["held"], {})
        self.branches.look(everything=True)                                  # asked once
        self.assertEqual(doc.held, {})
        with self.assertRaises(DocumentError):
            self.docs.branches.settle(doc, held, "theirs")                   # settled already

    def test_a_change_left_out_is_told_to_its_agent(self):
        s, wt = self.branch(approve=True)
        doc = self.docs.open(self.path)
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        self.branches.look(everything=True)
        [held] = doc.held.values()
        self.assertEqual(held.agent["why"], "approve")
        with mock.patch.object(branches, "tell") as tell:
            self.docs.settle(self.path, held.id, "mine")                    # Reject
        self.assertEqual(doc.text, "def f():\n    return 1\n\nx = f()\n")
        [(gatherer, channel, text)] = [c.args for c in tell.call_args_list]
        self.assertEqual((gatherer, channel), ("g", s["session_id"]))
        self.assertIn("rejected your change to notes.py", text)


if __name__ == "__main__":
    unittest.main()
