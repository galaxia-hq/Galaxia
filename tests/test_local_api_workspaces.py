"""Workspaces through AgentAPI (agent_layer/api/local/workspaces.py): a group's projects, an agent started on a branch of
one in a worktree of its own, whether its changes wait for the person, and its changes decided -- each done with today's
branches.py -- and what the Editor asks of the branches (a file opened, a place held settled, what waits where); and the
routes of api/branches.py, which call them, answering as they did before."""
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.app_kit import finding  # noqa: E402
import harness_kit  # noqa: E402
from ag.ag_harness.store import paths  # noqa: E402
from application_layer.dashboard import livedocs, server  # noqa: E402
from agent_layer.api.local.testing import parts as agent_parts  # noqa: E402
from agent_layer.runtime import branches, sessions  # noqa: E402
from agent_layer.state import live  # noqa: E402
from home_kit import home as dashboard_home  # noqa: E402
from agent_layer.api import Branch, Invalid, NotFound, Refused, Started, StartSpec, loopback  # noqa: E402
from agent_layer.api.local import AgentParts, LocalAgentAPI  # noqa: E402
import socket_mode  # noqa: E402

CHANGED = "def f():\n    return 2\n\nx = f()\n"       # notes.py as the agent's branch changes it


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True, text=True).stdout.strip()


class HomeBase(unittest.TestCase):
    """A home of the test's own, and a project: a git repository with a commit of notes.py and README.md."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = os.path.realpath(tmp.name)
        for module, name, value in ((dashboard_home, "HOME", os.path.join(self.top, "ag")),
                                    (paths, "AG_HOME", os.path.join(self.top, "ag")),
                                    (paths, "TRACE_DIR", os.path.join(self.top, "ag", "gatherers"))):
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, value)
        self.told = self.enterContext(mock.patch.object(branches.actions, "record"))   # what an agent is told: not ag's
        self.project = os.path.join(self.top, "work", "proj")
        os.makedirs(self.project)
        git(self.project, "init", "-q", "-b", "main")
        for key, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            git(self.project, "config", key, value)
        self.put(self.project, "notes.py", "def f():\n    return 1\n\nx = f()\n")
        self.put(self.project, "README.md", "# proj\n")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-qm", "start")
        git(self.project, "remote", "add", "origin", "git@github.com:someone/proj.git")

    def put(self, where, rel, text):
        path = os.path.join(where, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        st = os.stat(path)                           # a later mtime: the same second may not tell writes apart
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + random.randint(1, 10**6)))

    def read(self, where, rel):
        with open(os.path.join(where, rel), encoding="utf-8") as fh:
            return fh.read()


def answers(record, obj, name):
    """`obj.name` patched to keep what each call of it answers, in `record`: today's answer, which a route gave."""
    real = getattr(obj, name)

    def keeping(*args, **kwargs):
        record.append(real(*args, **kwargs))
        return record[-1]
    return mock.patch.object(obj, name, keeping)


@unittest.skipIf(not livedocs.AVAILABLE, "pycrdt is not installed")       # the Editor, which branches merge into
class CallsTest(HomeBase):
    """LocalAgentAPI's workspaces calls, over today's Sessions and Branches (looked at by hand here)."""

    def setUp(self):
        super().setUp()
        self.started = sessions.Sessions()
        self.addCleanup(self.started.close)
        self.editors = livedocs.LiveDocs(poll=3600)
        self.addCleanup(self.editors.close)
        self.branches = branches.Branches(self.editors, self.started, poll=3600)
        self.addCleanup(self.branches.close)
        self.hub = live.Hub()
        self.agents = LocalAgentAPI(AgentParts(sessions=self.started, hub=self.hub, branches=self.branches))

    def spec(self, approve=False, **more):
        return StartSpec(group="g", cwd=self.project, harness=harness_kit.DEFAULT,
                         branch=Branch(self.project, approve=approve), **more)

    def start(self, approve=False):
        """An agent of g on a branch of the project: it, and its worktree."""
        self.agents.set_projects("g", add=[self.project])
        started = self.agents._start_branched(self.spec(approve))
        return started.agent, self.agents.session_on_branch(started.agent)["cwd"]

    def test_a_groups_projects_and_the_repositories_its_directories_are_in(self):
        got = self.agents.projects("g", dirs=[os.path.join(self.project, "sub"), self.project])
        self.assertEqual(got, {"projects": [], "suggestions": branches.suggestions("g", [self.project])})
        self.assertEqual([p["path"] for p in got["suggestions"]], [self.project])
        self.assertEqual(self.agents.set_projects("g", add=[self.project]), self.hub.version)   # the list shows none
        got = self.agents.projects("g", dirs=[self.project])
        self.assertEqual(([(p["path"], p["github"], p["branch"]) for p in got["projects"]], got["suggestions"]),
                         ([(self.project, "someone/proj", "main")], []))
        self.agents.set_projects("g", remove=[self.project])
        self.assertEqual(self.agents.projects("g"), {"projects": [], "suggestions": []})

    def test_a_project_that_cannot_be_set_is_refused(self):
        for group, where, why in (("g", os.path.dirname(self.project), "is not in a git repository"),
                                  ("g", "", "give a folder in a git repository or a GitHub repository"),
                                  ("not a name", self.project, "no such gatherer")):
            with self.subTest(why), self.assertRaisesRegex(Refused, why):
                self.agents.set_projects(group, add=[where])
        self.assertEqual(branches.projects("g"), [])

    def test_an_agent_started_on_a_branch_runs_in_a_worktree_of_its_own(self):
        self.agents.set_projects("g", add=[self.project])
        before, made = self.hub.version, []
        with answers(made, self.branches, "create"):
            started = self.agents._start_branched(self.spec(approve=True, model="m1", permission_mode="acceptEdits"))
        [session] = made
        self.assertEqual(started, Started(agent=session["session_id"], v=before + 1))
        self.assertEqual(self.hub.version, before + 1)                      # the list rung, once
        self.assertEqual(json.dumps(self.agents.session_on_branch(started.agent)), json.dumps(session))   # as POST
        #                                                                     /api/branches answered: its keys in order
        self.assertEqual((session["gatherer"], session["model"], session["permission_mode"], session["cwd"]),
                         ("g", "m1", "acceptEdits", session["branch"]["worktree"]))
        self.assertEqual((session["branch"]["approve"], session["branch"]["started_on"]), (True, "main"))
        self.assertEqual(git(session["cwd"], "rev-parse", "--abbrev-ref", "HEAD"), session["branch"]["branch"])
        self.assertEqual(os.path.basename(os.path.dirname(session["cwd"])), "proj-worktrees")

    def test_no_agent_is_started_where_no_branch_can_be_made(self):
        with self.assertRaisesRegex(Refused, "is not one of g's projects"):
            self.agents._start_branched(self.spec())
        self.agents.set_projects("g", add=[self.project])
        with self.assertRaisesRegex(Refused, "harness 'nope'"):            # the session's own error (today_errors)
            self.agents._start_branched(StartSpec(group="g", cwd=self.project, harness="nope",
                                                  branch=Branch(self.project)))
        with self.assertRaises(Invalid):                                     # no branch: `start`'s, not this
            self.agents._start_branched(StartSpec(group="g", cwd=self.project, harness=harness_kit.DEFAULT))
        self.assertEqual((self.started.list(), self.branches.rows(), self.hub.version), ([], [], 0))
        self.assertEqual(git(self.project, "branch", "--list"), "* main")    # the worktree and its branch, gone

    def test_the_branches_of_a_folder_and_of_a_group(self):
        agent, worktree = self.start(approve=True)
        self.put(worktree, "notes.py", CHANGED)
        self.branches.look(everything=True)
        [branch] = self.agents.branches(root=self.project)
        self.assertEqual((branch["session_id"], branch["channel"], branch["held"]),
                         (agent, agent, {os.path.join(self.project, "notes.py"): {"n": 1, "kind": "lines"}}))
        self.assertEqual(self.agents.branches(), [branch])
        self.assertEqual(self.agents.branches(root=os.path.join(self.project, "src")), [branch])   # a folder in it
        self.assertEqual(self.agents.branches(root=os.path.dirname(self.project)), [branch])       # one that holds it
        self.assertEqual(self.agents.branches(root=os.path.join(self.top, "elsewhere")), [])
        self.assertEqual((self.agents.branches(group="g"), self.agents.branches(group="h")), ([branch], []))

    def test_whether_its_changes_wait_for_the_person(self):
        agent, worktree = self.start()
        before, answered = self.hub.version, []
        with answers(answered, self.branches, "set_approve"):
            self.assertEqual(self.agents.set_approval(agent, True), before + 1)
        self.assertEqual(self.hub.version, before + 1)                      # the list rung, once
        self.assertEqual(json.dumps(self.agents.branch_row(agent)), json.dumps(answered[0]))   # as POST
        #                                                                     /api/branches/approve answered
        self.assertIs(self.agents.branch_row(agent)["approve"], True)
        self.put(worktree, "notes.py", CHANGED)
        self.branches.look(everything=True)
        self.assertEqual(self.read(self.project, "notes.py"), "def f():\n    return 1\n\nx = f()\n")    # waits
        with self.assertRaisesRegex(Refused, "nope isn't an actor with its own branch"):
            self.agents.set_approval("nope", True)

    def test_its_changes_taken_in_or_left_out(self):
        agent, worktree = self.start(approve=True)
        self.put(worktree, "notes.py", CHANGED)
        self.put(worktree, "added.txt", "new\n")
        self.branches.look(everything=True)
        before, answered = self.hub.version, []
        with answers(answered, self.branches, "decide"):
            self.assertEqual(self.agents.decide(agent, "notes.py", True), before)       # nothing rung, as before
            self.assertEqual(self.agents.decide(agent, os.path.join(self.project, "added.txt"), False), before)
        self.assertEqual(self.read(self.project, "notes.py"), CHANGED)
        self.assertFalse(os.path.exists(os.path.join(self.project, "added.txt")))
        self.assertEqual(json.dumps(self.agents.listed_branch(agent)), json.dumps(answered[-1]))   # as POST
        #                                                                     /api/branches/decide answered
        self.assertEqual(self.agents.listed_branch(agent)["held"], {})
        [(gatherer, channel, [event])] = [c.args for c in self.told.call_args_list]   # the file left out: it is told
        self.assertEqual((gatherer, channel), ("g", agent))
        self.assertIn("The user did not add added.txt", event["payload"]["text"])
        with self.assertRaisesRegex(Refused, "nope isn't an actor with its own branch"):
            self.agents.decide("nope", "notes.py", True)

    def test_what_the_editor_asks_of_the_branches(self):
        agent, worktree = self.start(approve=True)
        self.put(worktree, "notes.py", CHANGED)
        self.branches.look(everything=True)
        path = os.path.join(self.project, "notes.py")
        through_json = loopback.Loopback(self.agents)                          # as over the socket
        self.assertEqual((through_json.pending(path), through_json.pending(self.project, folder=True)), (1, 1))
        self.assertEqual(through_json.waiting(path), [("g", agent)])
        self.assertEqual(through_json.waiting(os.path.join(self.project, "README.md")), [])
        room, _ = self.editors.join(path, self.project, "p1", 1)
        self.assertIsNone(through_json.opened(path))                           # its branches' changes shown at once
        self.branches.look()
        [held] = room.state()["conflicts"]
        before = self.hub.version
        self.assertEqual(through_json.settle(agent, path, held["id"], "edited", text="    return 3\n",
                                             theirs="    return 2\n", mine="    return 1\n"), before)   # nothing rung
        self.assertEqual(str(room.text), "def f():\n    return 3\n\nx = f()\n")
        self.assertEqual((through_json.pending(path), through_json.waiting(path)), (0, []))
        [(_, _, [told])] = [c.args for c in self.told.call_args_list]               # edited: the agent is told
        self.assertIn("The user edited your change to notes.py", told["payload"]["text"])
        with self.assertRaisesRegex(Refused, "settled already"):
            through_json.settle(agent, path, held["id"], "theirs")
        with self.assertRaisesRegex(Refused, "nope isn't an actor with its own branch"):
            through_json.settle("nope", path, held["id"], "theirs")

    def test_without_branches_kept_none_is_found(self):
        agents = LocalAgentAPI(AgentParts(sessions=self.started, hub=self.hub))
        calls = {"branches": lambda: agents.branches(), "set_approval": lambda: agents.set_approval("a", True),
                 "decide": lambda: agents.decide("a", "notes.py", True),
                 "settle": lambda: agents.settle("a", "/p/notes.py", "h1", "theirs"),
                 "_start_branched": lambda: agents._start_branched(self.spec()),
                 "session_on_branch": lambda: agents.session_on_branch("a"),
                 "branch_row": lambda: agents.branch_row("a"), "listed_branch": lambda: agents.listed_branch("a")}
        for name, call in calls.items():
            with self.subTest(name), self.assertRaises(NotFound):
                call()
        self.assertEqual(agents.projects("g"), {"projects": [], "suggestions": []})   # a group's projects need none
        self.assertEqual((agents.opened("/p/notes.py"), agents.pending("/p", folder=True), agents.waiting("/p/a")),
                         (None, 0, []))                                             # nor what the Editor asks


@unittest.skipIf(not livedocs.AVAILABLE, "pycrdt is not installed")
class RoutesTest(HomeBase):
    """api/branches.py's routes, through a dashboard served on the test's home: what each answers, and its errors."""

    def setUp(self):
        super().setUp()
        no_apps = mock.patch.object(finding, "BUILTIN", os.path.join(self.top, "no-apps"))
        no_apps.start()
        self.addCleanup(no_apps.stop)
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)                # before the home goes
        self.addCleanup(self.httpd.shutdown)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"

    def request(self, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method="POST" if body is not None else "GET",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    def test_projects_set_and_suggested(self):
        dirs = urllib.parse.quote(json.dumps([self.project]))
        code, got = self.request(f"/api/projects?gatherer=g&dirs={dirs}")
        self.assertEqual((code, got["projects"], [p["path"] for p in got["suggestions"]]), (200, [], [self.project]))
        code, got = self.request("/api/projects", {"gatherer": "g", "add": self.project, "dirs": [self.project]})
        self.assertEqual((code, [p["path"] for p in got["projects"]], got["suggestions"]), (200, [self.project], []))
        work = os.path.dirname(self.project)
        for body, error in (({"gatherer": "g"}, "give a folder in a git repository or a GitHub repository"),
                            ({"gatherer": "g", "add": work}, f"{work} is not in a git repository"),
                            ({"gatherer": "g g", "add": self.project}, "no such gatherer")):
            with self.subTest(body):
                self.assertEqual(self.request("/api/projects", body), (400, {"error": error}))
        code, got = self.request("/api/projects", {"gatherer": "g", "remove": self.project})
        self.assertEqual((code, got), (200, {"projects": [], "suggestions": []}))

    @socket_mode.in_process("the agents' branches (Branches.look, .listed), called")
    def test_an_agent_on_a_branch_its_approval_and_its_changes(self):
        self.request("/api/projects", {"gatherer": "g", "add": self.project})
        code, made = self.request("/api/branches", {"gatherer": "g", "project": self.project, "approve": True})
        self.assertEqual(code, 200)
        self.assertEqual(list(made), [*sessions.COLUMNS, "branch"])
        self.assertEqual(list(made["branch"]), ["branch", "project", "worktree", "approve", "start", "started_on"])
        self.assertEqual((made["gatherer"], made["harness"], made["cwd"], made["branch"]["approve"]),
                         ("g", harness_kit.DEFAULT, made["branch"]["worktree"], True))
        agent = made["session_id"]
        self.assertEqual(self.request("/api/branches", {"gatherer": "h", "project": self.project}),
                         (400, {"error": f"{self.project} is not one of h's projects"}))

        self.put(made["cwd"], "notes.py", CHANGED)
        agent_parts(self.httpd.agent_api).branches.look(everything=True)
        code, found = self.request("/api/branches?root=" + urllib.parse.quote(self.project))
        self.assertEqual((code, [(b["session_id"], b["held"]) for b in found]),
                         (200, [(agent, {os.path.join(self.project, "notes.py"): {"n": 1, "kind": "lines"}})]))

        code, row = self.request("/api/branches/approve", {"session_id": agent, "approve": False})
        self.assertEqual(code, 200)
        self.assertEqual(list(row), ["session_id", "gatherer", "project", "worktree", "branch", "start", "started_on",
                                     "approve", "created", "channel"])
        self.assertEqual((row["session_id"], row["channel"], row["approve"]), (agent, agent, False))
        self.assertEqual(self.request("/api/branches/approve", {"session_id": "nope", "approve": True}),
                         (400, {"error": "nope isn't an actor with its own branch"}))

        self.assertEqual(self.request("/api/branches/decide", {"session_id": agent, "path": "notes.py", "take": "maybe"}),
                         (400, {"error": "take 'maybe': mine or theirs"}))
        code, branch = self.request("/api/branches/decide", {"session_id": agent, "path": "notes.py", "take": "theirs"})
        self.assertEqual((code, branch["session_id"], branch["held"]), (200, agent, {}))
        self.assertEqual(branch, agent_parts(self.httpd.agent_api).branches.listed()[0])
        self.assertEqual(self.read(self.project, "notes.py"), CHANGED)


if __name__ == "__main__":
    unittest.main()
