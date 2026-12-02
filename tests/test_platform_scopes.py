"""Whom coordinator agents coordinate, black box (DESIGN.md, step 19b's "Folders out"): a platform served on a home of
the test's own, the list made with the Sidebar's organize calls (the system tier's folders.*, groups.*,
agents.coordinator) and every agent asking `galaxia actors` (its route, as galaxia/cli/actors.py asks it; the command itself
too). Groups a (c1 in Editor, c3 in Editor/LaTeX, c4 at its top), b (c2) and c (c5) in the home's one database, a and b
in the folder of groups Research; coordinator agents over LaTeX, Editor, a, Research, everything and c.

What each agent reaches, and the coordinator agents over it, are today's (as the agent layer worked them out from the
tree before scopes): the platform makes each coordinator agent's scope of its folders, and the agent layer orders the
scopes by inclusion alone."""

import io
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
import urllib.error
import urllib.request
import uuid
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.context.manager import Manager  # noqa: E402
from galaxia.agents.context.building import TEMPLATE  # noqa: E402
from galaxia.agents.context.store import paths  # noqa: E402
from galaxia.agents.context.policies.proactive_context_manager import ProactiveContextManager  # noqa: E402
from galaxia.cli import actors as cli  # noqa: E402
from application_layer.server import server  # noqa: E402
from application_layer.server.apps import organize  # noqa: E402
from galaxia.agents.model.errors import AgentAPIError
from galaxia.agents.protocols.agent_api import Scope  # noqa: E402
from galaxia.agents.execution.runtime import registry, sessions  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
import actors_ops  # noqa: E402
import codex_items  # noqa: E402
import socket_mode  # noqa: E402
from channels import ch  # noqa: E402
from replies import insert  # noqa: E402
from scripted import PREAMBLE, ScriptedLLM, conversation  # noqa: E402
from test_platform_sessions import FAKE_AG  # noqa: E402

CREWS = (("k_latex", "LaTeX"), ("k_editor", "Editor"), ("k_a", "group:a"), ("k_research", "Research"),
         ("k_all", "all"), ("k_c", "group:c"))


@socket_mode.in_process("its home's records put in by ag's own code in this process, and `hold` faked")
class ScopesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp = self.tmp.name
        for module, name, value in ((paths, "HOME", tmp),
                                    (paths, "TRACE_DIR", os.path.join(tmp, "groups"))):
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, value)
        self.addCleanup(platform_home.point_at, platform_home.point_at(tmp))
        self.work = os.path.join(tmp, "work")
        os.makedirs(self.work)
        with open(os.path.join(tmp, "fake_ag.py"), "w") as fh:
            fh.write(FAKE_AG)
        env = unittest.mock.patch.dict(os.environ, {"GALAXIA_STUB_HARNESS": f"{sys.executable} {tmp}/fake_ag.py",
                                                    "FAKE_AG_LOG": os.path.join(tmp, "fake.log"), "FAKE_AG_DELAY": "0",
                                                    "CLAUDE_CONFIG_DIR": os.path.join(tmp, "claude")})
        env.start()
        self.addCleanup(env.stop)
        for v in ("GALAXIA_PLATFORM", "GALAXIA_AGENT", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            os.environ.pop(v, None)
        hold = unittest.mock.patch.object(sessions, "hold", side_effect=lambda *a, **k: True)
        hold.start()
        self.addCleanup(hold.stop)
        for g in ("a", "b", "c"):
            os.makedirs(paths.TRACE_DIR, exist_ok=True)
            with open(os.path.join(paths.TRACE_DIR, g + ".toml"), "w") as fh:
                fh.write('policy = "proactive_context_manager"\n')
        with open(os.path.join(paths.HOME, "config.toml"), "w") as fh:
            fh.write(TEMPLATE + '\n[agents]\nchat = "headless"\n')
        open(paths.home_db(), "w").close()                              # the home's one database
        m = Manager(ProactiveContextManager(codex_items.FORMAT, ScriptedLLM(), options={"min_context_tokens": 0}))
        items = codex_items.CodexItems(m)
        for group, channel in (("a", "c1"), ("b", "c2"), ("a", "c3"), ("a", "c4"), ("c", "c5")):
            m.init(group)
            insert(m, group, ch(channel), [{"type": "group", "id": f"group:{channel}:1", "payload": {"group": group}}])
            for item in PREAMBLE + conversation(1, prefix=f"{channel} "):
                items.insert(group, item, channel_id=channel)
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        self.agents = self.httpd.agent_api
        from galaxia.agents.service import process as agent_service           # its agent layer, where agents'
        here = agent_service.serve_here(self.agents, platform_home.agents_socket(platform_home.HOME))   # `galaxia
        self.addCleanup(here.stop, 0.2)                                       # actors` reach it
        self.ids = {}                                                    # a coordinator agent's name here -> its id
        self.editor = self.call("folders.create", group="a", name="Editor")["made"]
        self.latex = self.call("folders.create", group="a", name="LaTeX", parent=self.editor)["made"]
        self.call("folders.file", group="a", items=["c1"], folder=self.editor)
        self.call("folders.file", group="a", items=["c3"], folder=self.latex)
        self.research = self.call("folders.create", name="Research")["made"]
        self.call("folders.file", items=["a", "b"], folder=self.research)
        nodes = {"LaTeX": f"folder:{self.latex}", "Editor": f"folder:{self.editor}",
                 "Research": f"groups:{self.research}"}
        for name, node in CREWS:
            self.ids[name] = self.call("agents.coordinator", over=nodes.get(node, node), cwd=self.work)["session_id"]

    # ---- what the Sidebar and `galaxia actors` ask

    def call(self, which, **args):
        """A system tier call of the Sidebar's (organize.py's), as the system tier makes it."""
        ctx = unittest.mock.Mock(agents=self.agents, host=self.httpd.app_host)
        return organize.CALLS[which](ctx, args)

    def ask(self, who, op, **body):
        """`galaxia actors <op>` asked by `who` (a name here, or an actor's channel): the agent layer's ops of its own
        AgentAPI, as the platform for the asker (actors_ops.py); the list's folders' through the platform's route."""
        body = {"actor": self.ids.get(who, who), **body}
        if op in actors_ops.AGENT_LAYER:
            try:
                return self.named(json.loads(json.dumps(actors_ops.ask(self.agents, body["actor"], op, body))))
            except AgentAPIError as exc:
                return self.named({"error": str(exc)})
        req = urllib.request.Request(f"{self.url}/api/actors/{op}", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return self.named(json.load(r))
        except urllib.error.HTTPError as exc:
            return self.named(json.load(exc))

    def named(self, value):
        text = json.dumps(value)
        for name, sid in self.ids.items():
            text = text.replace(sid, name)
        return json.loads(text)

    def scopes(self):
        """{coordinator agent's name here: its scope}, its ids made names too, as the agent layer has them."""
        return {k: Scope.from_dict(v) for k, v in
                self.named({c: sc.to_dict() for c, sc in self.agents.scopes().items()}).items()}

    def reach(self, who):
        """(whom it can name but itself, the coordinator agents over it nearest first, those under it)."""
        got = self.ask(who, "list", all=True)
        crews = self.ask(who, "coordinators")
        return (sorted(a["id"] for a in got["actors"] if a["id"] != who), [a["id"] for a in got["over"]],
                sorted(a["id"] for a in crews.get("under") or []))

    def sent(self, who, *withs):
        """Whom `galaxia actors send coordinator --with <withs>` reaches, or what it says nothing was sent for."""
        got = self.ask(who, "send", ref="coordinator", text="We both edit x.py", **{"with": list(withs)})
        return got.get("error") or got["to"]["id"]

    def run_cli(self, who, *args):
        out, err = io.StringIO(), io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"GALAXIA_PLATFORM": self.url, "GALAXIA_AGENT": self.ids.get(who, who),
                                                   "GALAXIA_HOME": platform_home.HOME}), \
                redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(args))
        return code, self.named(out.getvalue()), err.getvalue()

    # ---- the tests

    def test_reach_is_today_s_over_a_folder_in_a_group_a_group_a_folder_of_groups_and_everything(self):
        self.assertEqual(self.reach("k_editor"), (["c1", "c3", "k_a", "k_all", "k_latex", "k_research"],
                                                  ["k_a", "k_research", "k_all"], ["k_latex"]))
        self.assertEqual(self.reach("k_a"), (["c1", "c3", "c4", "k_all", "k_editor", "k_latex", "k_research"],
                                             ["k_research", "k_all"], ["k_editor", "k_latex"]))
        self.assertEqual(self.reach("k_research"), (["c1", "c2", "c3", "c4", "k_a", "k_all", "k_editor", "k_latex"],
                                                    ["k_all"], ["k_a", "k_editor", "k_latex"]))
        self.assertEqual(self.reach("k_all"), (["c1", "c2", "c3", "c4", "c5", "k_a", "k_c", "k_editor", "k_latex",
                                                "k_research"], [], ["k_a", "k_c", "k_editor", "k_latex", "k_research"]))
        self.assertEqual(self.reach("c3"), (["c1", "c4", "k_a", "k_all", "k_editor", "k_latex", "k_research"],
                                            ["k_latex", "k_editor", "k_a", "k_research", "k_all"], []))
        self.assertEqual(self.reach("c2"), (["k_all", "k_research"], ["k_research", "k_all"], []))
        self.assertEqual(self.reach("c5"), (["k_all", "k_c"], ["k_c", "k_all"], []))
        got = self.ask("k_editor", "list")
        self.assertEqual((got["node"], {a["id"]: a.get("folder") for a in got["actors"] if not a["gatherer_agent"]}),
                         ("a/Editor", {"c1": "Editor", "c3": "Editor/LaTeX"}))      # its folders, the platform's
        code, out, _ = self.run_cli("c1", "coordinators")
        self.assertEqual((code, out.splitlines()[0]), (0, 'Coordinator agents over you, the nearest first: '
                                                           '"a/Editor" (k_editor), "a" (k_a), "Research" (k_research), '
                                                           'everything (k_all).'))
        self.assertEqual(self.scopes()["k_research"],
                         Scope(groups=["a", "b"], agents=["k_research"], label="Research"))   # as the platform set it

    def test_send_coordinator_goes_to_the_smallest_scope_over_all_of_them(self):
        for who, withs, to in (("c1", ["c3"], "k_editor"), ("c3", [], "k_latex"), ("c1", ["c4"], "k_a"),
                               ("c1", ["c2"], "k_research"), ("c1", ["c5"], "k_all"), ("c2", ["c5"], "k_all"),
                               ("c5", [], "k_c"), ("k_latex", [], "k_editor"), ("k_editor", ["c4"], "k_a"),
                               ("k_a", ["c2"], "k_research"), ("k_c", ["c1"], "k_all")):
            with self.subTest(who=who, withs=withs):
                self.assertEqual(self.sent(who, *withs), to)
        self.assertEqual(self.sent("k_all"), "No coordinator agent is over your scope everything: nothing was sent. "
                                             "Tell the user about it here.")

    def test_the_wider_one_is_the_later_of_those_over_an_actor(self):
        """Two coordinator agents that tell an actor different things: it does as the one over the wider scope says
        (ag's guide), which `galaxia actors` names after the nearer -- and a conflict passed up goes to it."""
        _, over, _ = self.reach("c1")
        self.assertEqual(over, ["k_editor", "k_a", "k_research", "k_all"])
        self.assertEqual(self.sent("k_editor"), "k_a")                       # passed up: to the wider
        self.assertEqual(self.sent("c1", "c4"), "k_a")                       # c4 outside Editor: the wider one's
        covering = [c.coordinator for c in self.agents.covering("c3")]
        self.assertEqual(self.named(covering), ["k_latex", "k_editor", "k_a", "k_research", "k_all"])

    def test_scopes_follow_moves_merges_and_splits(self):
        self.call("groups.move", group="a", to="b", folder=self.editor)     # Editor, and its coordinator agents, to b
        self.assertEqual(self.reach("k_editor"), (["c1", "c3", "k_all", "k_latex", "k_research"],
                                                  ["k_research", "k_all"], ["k_latex"]))
        self.assertEqual(self.reach("k_a"), (["c4", "k_all", "k_research"], ["k_research", "k_all"], []))
        self.assertEqual(self.reach("c1")[1], ["k_editor", "k_research", "k_all"])
        merged = self.call("groups.merge", group="c", to="a")["merged"]    # c a folder of a, its coordinator over it
        self.assertEqual(self.ask("k_c", "list")["node"], "a/c")
        self.assertEqual(self.reach("k_a"), (["c4", "c5", "k_all", "k_c", "k_research"], ["k_research", "k_all"], ["k_c"]))
        self.assertEqual(self.reach("c5")[1], ["k_c", "k_a", "k_research", "k_all"])
        with unittest.mock.patch.object(sessions, "new_group", side_effect=self.made):
            split = self.call("groups.split", group="b", folder=self.latex)["split"]   # LaTeX a group: its coordinator's
        self.assertEqual(split["group"], "LaTeX")
        self.assertEqual(self.reach("k_latex"), (["c3", "k_all"], ["k_all"], []))
        self.assertEqual(self.reach("k_editor"), (["c1", "k_all", "k_research"], ["k_research", "k_all"], []))
        self.assertEqual(self.reach("c3")[1], ["k_latex", "k_all"])
        self.call("folders.file", group="a", items=["c4"], folder=merged["folder"])     # c4 into c's folder
        self.assertEqual(self.reach("c4")[1], ["k_c", "k_a", "k_research", "k_all"])
        self.call("folders.delete", group="a", id=merged["folder"])          # its folder gone: over no one
        self.assertEqual(self.reach("c4")[1], ["k_a", "k_research", "k_all"])
        self.assertEqual(self.scopes()["k_c"], Scope())

    def made(self, name):
        """`ag new`, as it makes a group here: its config."""
        os.makedirs(paths.TRACE_DIR, exist_ok=True)
        with open(os.path.join(paths.TRACE_DIR, name + ".toml"), "w") as fh:
            fh.write('policy = "proactive_context_manager"\n')
        return {"name": name}

    def test_a_folder_closed_ends_its_agents_through_agent_api(self):
        started = self.call("agents.create", group="a", cwd=self.work)["session_id"]
        self.agents.send(started, "Draw the figures.")                      # at work: its process runs
        self.until(lambda: self.agents.session(started).get("pid"))
        never = self.call("agents.create", group="a", cwd=self.work)["session_id"]
        self.call("folders.file", group="a", items=[started, never], folder=self.latex)
        got = self.call("folders.close", group="a", id=self.editor)
        self.assertEqual(sorted(got["left"], key=lambda x: x["channel"]),
                         [{"channel": "c1", "why": "the platform isn't running it"},
                          {"channel": "c3", "why": "the platform isn't running it"}])
        self.until(lambda: not self.agents.session(started).get("pid"))     # ended (a headless agent whose turn is
                                                                             # over: its pid clears as its process exits)
        listed = [s["session_id"] for s in self.agents.sessions()]
        self.assertNotIn(never, listed)                                      # never started: forgotten
        for crew in ("k_latex", "k_editor"):                                  # its coordinator agents, never run: too
            self.assertNotIn(self.ids[crew], listed)
        self.assertIn(self.ids["k_a"], listed)                               # the group's: not in it
        self.assertEqual({f["id"]: bool(f["closed"]) for f in got["folders"]["a"]["folders"]},
                         {self.editor: True, self.latex: True})

    def test_an_asker_s_whole_id_comes_before_a_session_s_id_starting_with_it(self):
        """An agent of the log alone (c5: never run here) asks as itself, though a session's id starts with its id (a
        uuid of hex: c5... about once in 250 coordinator agents) -- a whole id first, then the groups' agents' whole
        ids, and an id's start (`galaxia actors --as <start>`) only then."""
        made = uuid.UUID("c5" + "0" * 30)
        with unittest.mock.patch.object(registry, "uuid", types.SimpleNamespace(uuid4=lambda: made)):
            sid = self.call("agents.coordinator", over="group:b", cwd=self.work)["session_id"]
        self.assertTrue(sid.startswith("c5"), sid)
        self.assertEqual(self.reach("c5"), (["k_all", "k_c"], ["k_c", "k_all"], []))
        self.assertEqual(self.ask(sid[:6], "list")["you"], sid)               # a start names the session alone: it

    def test_a_coordinator_over_a_node_has_one_scope_set_again_whole(self):
        self.assertEqual(self.call("agents.coordinator", over=f"folder:{self.editor}")["session_id"], self.ids["k_editor"])
        before = self.scopes()
        self.call("folders.rename", group="a", id=self.editor, to="Editing")   # its label follows the folder's name
        after = self.scopes()
        self.assertEqual((after["k_editor"].label, after["k_latex"].label), ("a/Editing", "a/Editing/LaTeX"))
        self.assertEqual({k: v for k, v in after.items() if k not in ("k_editor", "k_latex")},
                         {k: v for k, v in before.items() if k not in ("k_editor", "k_latex")})
        with self.assertRaises(AgentAPIError):
            self.agents.set_scope("c1", Scope(all=True))                      # no coordinator agent

    def until(self, check, seconds=20.0):
        end = time.time() + seconds
        while time.time() < end:
            got = check()
            if got:
                return got
            time.sleep(0.05)
        self.fail("not in time")


if __name__ == "__main__":
    unittest.main()
