"""The live documents an agent's branch is merged into, as the agent layer reaches them (agent_layer/api/documents.py):
calls by path, each through JSON here (the loopback's DocumentsLoopback, as over the agent layer's socket), of fake
documents that answer them as the application's Editor does (application_layer/dashboard/livedocs.py) -- a file open there taking the
branch's change in its document, saved when it had nothing unsaved; a change to the lines being edited held there, and
settled by the reader through AgentAPI; a file not open merged on disk; a merge raced by the reader's typing refused
at the version it was made against and made again, nothing typed lost -- and the Editor's own live documents having
each call of the interface."""

import inspect
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from application_layer.dashboard import livedocs  # noqa: E402
from agent_layer.api import documents, loopback  # noqa: E402
from agent_layer.api.documents import DocumentError, DocumentText, Moved, Settled  # noqa: E402
from agent_layer.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from agent_layer.runtime import branches, sessions  # noqa: E402
from agent_layer.state import live  # noqa: E402
from home_kit import home as dashboard_home  # noqa: E402
from test_dashboard_branches import git  # noqa: E402


class FakeDocument:
    """A file open in an Editor, as an application keeps one for the agent layer's branches: its text in memory
    (`text`), and as last saved (`disk`); its version, moved on by every change of either; its conflict zone, ranges of
    lines (`zone`); the places branches hold in it (`held`, by id) and their marks (by agent), as shown; what its pages
    were sent (`sent`); how many merges were put in (`merges`); and `typing`, a page's edit made just before the next
    merge lands -- a merge raced: made against the text before it."""

    def __init__(self, path):
        self.path, self.version = path, 1
        with open(path, encoding="utf-8") as fh:
            self.text = self.disk = fh.read()
        self.zone, self.held, self.marks, self.sent, self.typing, self.merges = [], {}, {}, [], None, 0

    def type(self, text, zone=()):
        """A page's edit: the text made `text`, the lines `zone` put in the conflict zone."""
        self.text, self.version = text, self.version + 1
        self.zone += list(zone)
        self.sent.append("update")

    def read(self):
        return DocumentText(self.text, self.version, list(self.zone), self.text != self.disk)

    def merge_branch(self, version, shown, text=None, save=False):
        self.merges += 1
        typing, self.typing = self.typing, None
        if typing is not None:
            typing()
        if version != self.version:
            raise Moved(f"{self.path} changed since")
        if text is not None and text != self.text:
            self.type(text)
            if save:
                self.save()
        for key in [key for key, h in self.held.items()
                    if (h.agent["session_id"], h.agent["path"]) == (shown.session, shown.file)]:
            del self.held[key]
        self.held.update({h.id: h for h in shown.held})
        self.marks[tuple(shown.by)] = list(shown.marks)
        self.sent.append("state")
        return self.version

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(self.text)
        self.disk, self.version = self.text, self.version + 1

    def settle_branch(self, held_id, take, text=None, theirs=None, mine=None):
        h = self.held.pop(held_id, None)
        if h is None:
            raise DocumentError("that conflict is settled already")
        raw = self.text.encode("utf-8")
        ours = text if take == "edited" else raw[h.start:h.end].decode("utf-8")
        put = {"mine": ours, "theirs": h.theirs, "both": ours + h.theirs, "edited": text}[take]
        self.type((raw[:h.start] + put.encode("utf-8") + raw[h.end:]).decode("utf-8"))
        return Settled(h, ours)

    def state(self):
        return {"text": self.text, "held": sorted(self.held), "unsaved": self.text != self.disk}

    def marked(self, by):
        raw = self.text.encode("utf-8")
        return [raw[a:b].decode("utf-8") for a, b in self.marks.get(by, [])]


class FakeDocuments:
    """The files open in an Editor (documents.py's Documents, by path), and what its pages do: `open` one -- the
    branches told through AgentAPI (`agents`), as the application tells them -- and `settle` a place held, as the reader
    does, through AgentAPI too."""

    def __init__(self):
        self.files, self.agents = {}, None

    def version(self, path):
        doc = self.files.get(path)
        return doc.version if doc is not None else None

    def read(self, path):
        doc = self.files.get(path)
        return doc.read() if doc is not None else None

    def merge_branch(self, path, version, shown, text=None, save=False):
        if path not in self.files:
            raise Moved(f"{path} is no longer open")
        return self.files[path].merge_branch(version, shown, text, save)

    def settle_branch(self, path, held_id, take, text=None, theirs=None, mine=None):
        if path not in self.files:
            raise DocumentError(f"{path} is not open")
        return self.files[path].settle_branch(held_id, take, text, theirs, mine)

    # -- the pages'

    def open(self, path):
        doc = self.files[path] = FakeDocument(path)
        self.agents.opened(path)
        return doc

    def settle(self, path, held_id, take, text=None):
        doc = self.files[path]
        self.agents.settle(doc.held[held_id].agent["session_id"], path, held_id, take, text=text)
        return doc.state()


class InterfaceTest(unittest.TestCase):
    def test_the_editor_s_live_documents_have_each_call(self):
        """livedocs.py's LiveDocs is the Documents: each call, by path, with the same parameters."""
        calls = [n for n, _ in inspect.getmembers(documents.Documents, inspect.isfunction) if not n.startswith("_")]
        self.assertEqual(sorted(calls), ["merge_branch", "read", "settle_branch", "version"])
        self.assertEqual(loopback.DOCUMENT_CALLS, set(calls))           # the loopback's: these, no other
        for name in calls:
            with self.subTest(name):
                self.assertTrue(callable(getattr(livedocs.LiveDocs, name, None)))
                self.assertEqual(list(inspect.signature(getattr(livedocs.LiveDocs, name)).parameters),
                                 list(inspect.signature(getattr(documents.Documents, name)).parameters))

    def test_no_document_object_or_lock_is_handed_over(self):
        for gone in ("Document", "MergedBranches"):
            self.assertFalse(hasattr(documents, gone), gone)
        for gone in ("document", "attach", "branches"):
            self.assertFalse(hasattr(livedocs.LiveDocs, gone), gone)

    def test_the_editor_s_errors_are_the_interface_s(self):
        self.assertIs(livedocs.DocError, DocumentError)
        self.assertTrue(issubclass(DocumentError, ValueError))        # the page is told it, a 400
        self.assertFalse(issubclass(Moved, DocumentError))            # not the page's: the branch merges again


class BranchesIntoDocumentsTest(unittest.TestCase):
    """A project with a commit, an actor's branch made from it, merged into the fake documents through JSON."""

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
        self.through_json = loopback.DocumentsLoopback(self.docs)                # every call the branches make
        self.branches = branches.Branches(self.through_json, self.started, poll=3600)     # looked at by hand
        self.addCleanup(self.branches.close)
        self.docs.agents = loopback.Loopback(LocalAgentAPI(AgentParts(sessions=self.started, hub=live.Hub(),
                                                                      branches=self.branches)))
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

    def test_the_branches_reach_the_documents_by_their_calls_alone(self):
        self.assertIs(self.branches.docs, self.through_json)
        with self.assertRaises(AttributeError):
            self.through_json.files                                          # nothing of the application's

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

    def test_a_file_opened_has_its_branches_changes_shown_at_once(self):
        s, wt = self.branch(approve=True)
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        self.branches.look(everything=True)
        doc = self.docs.open(self.path)                                       # told through AgentAPI: `opened`
        self.assertEqual(doc.held, {})
        self.branches.look()                                                  # none due: what was opened, only
        [held] = doc.held.values()
        self.assertEqual((held.theirs, held.agent["why"]), ("    return 2\n", "approve"))

    def test_with_changes_unsaved_it_takes_the_change_unsaved(self):
        s, wt = self.branch()
        doc = self.docs.open(self.path)
        doc.type("def f():\n    return 1\n\nx = f()\ny = 0\n")              # typed, not saved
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
        self.assertEqual(self.docs.agents.pending(self.path), 1)            # what the application asks, by AgentAPI
        self.assertEqual(self.docs.agents.waiting(self.project, folder=True), [("g", s["session_id"])])
        state = self.docs.settle(self.path, held.id, "theirs")              # Accept
        self.assertEqual(state, doc.state())
        self.assertEqual((doc.text, doc.held), ("def f():\n    return 2\n\nx = f()\n", {}))
        self.assertEqual(self.branches.listed()[0]["held"], {})
        self.branches.look(everything=True)                                  # asked once
        self.assertEqual(doc.held, {})
        with self.assertRaisesRegex(DocumentError, "settled already"):
            self.branches.settle(s["session_id"], self.path, held.id, "theirs")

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

    # -- a merge raced: the reader typed after the branch read the document, before its merge landed

    def test_a_merge_raced_by_a_typed_edit_is_made_again_and_nothing_is_lost(self):
        s, wt = self.branch()
        doc = self.docs.open(self.path)
        self.branches.look()                                                  # what was opened
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        doc.merges = 0
        doc.typing = lambda: doc.type(doc.text + "y = 0\n", zone=[(4, 5)])
        self.branches.look(everything=True)
        self.assertEqual(doc.merges, 2)                                       # refused once, made again
        self.assertEqual(doc.text, "def f():\n    return 2\n\nx = f()\ny = 0\n")   # the typed line and the branch's
        self.assertEqual(self.on_disk(), "def f():\n    return 1\n\nx = f()\n")    # unsaved now: the reader's to save
        self.assertEqual(doc.marked(("g", s["session_id"])), ["    return 2\n"])  # marked where the new text has it
        self.assertEqual(doc.held, {})

    def test_lines_typed_where_a_racing_merge_changes_them_are_kept_and_its_change_held(self):
        s, wt = self.branch()
        doc = self.docs.open(self.path)
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        doc.typing = lambda: doc.type("def f():\n    return 5\n\nx = f()\n", zone=[(1, 2)])
        self.branches.look(everything=True)
        self.assertEqual(doc.text, "def f():\n    return 5\n\nx = f()\n")       # what was typed, kept
        [held] = doc.held.values()                                            # the branch's, held for the reader
        self.assertEqual((doc.text.encode()[held.start:held.end], held.theirs, held.agent["why"]),
                         (b"    return 5\n", "    return 2\n", "zone"))

    def test_a_merge_raced_every_time_is_made_at_the_next_look(self):
        s, wt = self.branch(approve=True)
        doc = self.docs.open(self.path)
        self.put(wt, "notes.py", "def f():\n    return 2\n\nx = f()\n")
        self.branches.look(everything=True)
        [held] = doc.held.values()

        def typing():
            doc.type(doc.text + "# typed\n")
            doc.typing = typing                                               # and before the next one too
        doc.typing, doc.merges = typing, 0
        with mock.patch.object(branches, "tell") as tell:
            state = self.docs.settle(self.path, held.id, "mine")             # Reject, while the reader keeps typing
        self.assertEqual(doc.merges, branches.MERGE_TRIES)                    # refused each time: left for later
        self.assertEqual(state["held"], [])
        self.assertEqual(len(tell.call_args_list), 1)                         # told, as settled
        doc.typing = None
        self.branches.look(everything=True)                                   # made now, as the reader settled it:
        self.assertEqual(doc.held, {})                                        # not asked about again
        self.assertEqual(self.branches.listed()[0]["held"], {})
        self.assertEqual(doc.text, "def f():\n    return 1\n\nx = f()\n" + "# typed\n" * branches.MERGE_TRIES)


if __name__ == "__main__":
    unittest.main()
