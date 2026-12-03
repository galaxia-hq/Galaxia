"""Actors talking to one another and the gatherer agent (galaxia/agents/organization/, and the view's actors.py): the
envelope a message goes in, the gatherer agent's role and instructions as its sessions are run with them, what `galaxia
actors` asks (galaxia/cli/actors.py) and how the platform answers -- each message typed to its receiver as Chat sends
one, here to the fake ag of test_platform_sessions -- and the watches that tell an actor when another's turn is over.
The gatherer's actors are given by the test (`agents`), as the view would read them; one test reads them from a real
gatherer."""
import dataclasses
import io
import json
import os
import re
import sqlite3
import sys
import time
import unittest
import unittest.mock
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.execution import harnesses  # noqa: E402
from galaxia.agents.execution.harnesses.base import Box  # noqa: E402
from galaxia.cli import actors as cli  # noqa: E402
from galaxia.agents import db as store  # noqa: E402
from application_layer.server import application_side, livedocs, saved, server, tasks, tool_gateway  # noqa: E402
from galaxia.agents.organization import groups
from galaxia.agents.service import actors as coordination
from galaxia.agents.service import messages as crew_messages
from galaxia.agents.knowledge.history import senders as crew_senders
from galaxia.agents.organization import reach as crew_reach
from galaxia.agents.organization import roles, scopes
from galaxia.agents.service import guide
from galaxia.agents.service import watches as crew_watches
from galaxia.agents.execution.runtime import actions
from galaxia.core import home
from galaxia.agents.service import listing as view_actors  # noqa: E402
from application_layer.server.folders import actors as folder_actors, coordinators, kept  # noqa: E402
from application_layer.server.folders import in_groups as folders, of_groups as gatherer_folders  # noqa: E402
from application_layer.server.folders import tree as folder_tree  # noqa: E402
from galaxia.agents.model import status as status_words
from galaxia.agents.organization import members as store_groups
from galaxia.agents.knowledge.agents import placement
from galaxia.agents.knowledge.history import events as view_events
from galaxia.agents.knowledge.agents import home as view_home
from galaxia.agents.knowledge.history import files  # noqa: E402
from galaxia.agents.execution.runtime import sessions  # noqa: E402
from galaxia.agents.api import Refused, Scope  # noqa: E402
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.knowledge.agents.agents import session_of  # noqa: E402
from galaxia.agents.model.agent import Agent, Listed, Running  # noqa: E402
from galaxia.agents.model.home_agent import HomeAgent, LatestTurn  # noqa: E402
from test_platform_sessions import FAKE_AG, SessionsBase  # noqa: E402
import socket_mode  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# the fake ag, also saying who the platform told it it is, and where the platform is
FAKE = FAKE_AG.replace('"claudecode": os.environ.get("CLAUDECODE")}',
                       '"claudecode": os.environ.get("CLAUDECODE"), "actor": os.environ.get("GALAXIA_AGENT"), '
                       '"platform": os.environ.get("GALAXIA_PLATFORM")}')


class EnvelopeTest(unittest.TestCase):
    def test_a_message_is_read_back_as_its_sender_and_its_words(self):
        for sender, text, want in [
                ({"kind": "coordinator", "id": "c0ffee00-1", "over": "making_ag/Editor"}, "Stop editing page.html.\nWait for B.",
                 {"from": "coordinator", "id": "c0ffee00-1", "name": None, "over": "making_ag/Editor"}),
                ({"kind": "coordinator", "id": "c0ffee00-2", "over": "everything"}, "Wait.",
                 {"from": "coordinator", "id": "c0ffee00-2", "name": None, "over": "everything"}),
                ({"kind": "coordinator", "id": "c0ffee00-3", "over": 'a "quoted"/b'}, "Wait.",
                 {"from": "coordinator", "id": "c0ffee00-3", "name": None, "over": 'a "quoted"/b'}),
                ({"kind": "actor", "id": "1a2b3c4d-0000", "name": 'Fix "the" editor'}, "I edit x.py", {"from": "actor", "id": "1a2b3c4d-0000",
                                                                                                    "name": 'Fix "the" editor'}),
                ({"kind": "actor", "id": "1a2b3c4d-0000", "name": None}, "hi", {"from": "actor", "id": "1a2b3c4d-0000", "name": None})]:
            got = crew_senders.opened(crew_messages.envelope(sender, text))
            self.assertEqual(got, {**want, "text": text.strip()})
        for old in ('Message from the coordinator agent (answer it with: galaxia actors send coordinator "..."):\n\nWait.',
                    'Message from the gatherer agent (answer it with: galaxia actors send gatherer "..."):\n\nWait.'):
            self.assertEqual(crew_senders.opened(old), {"from": "coordinator", "id": None, "name": None, "over": None,
                                                        "text": "Wait."})              # from before nodes: still its
        self.assertIsNone(crew_senders.opened("Message from someone:\n\nno"))
        self.assertIsNone(crew_senders.opened("Message from the gatherer:\n\nno"))           # no one's: a watch's is news
        news = crew_messages.update(3, "1a2b3c4d-0000", 'Fix "it"', "its turn is over", "It said last: done.")
        self.assertEqual(crew_senders.opened(news), {"from": "update", "id": "1a2b3c4d-0000", "name": 'Fix "it"', "watch": 3,
                                                     "how": "its turn is over", "text": "It said last: done."})
        self.assertEqual(crew_senders.opened(crew_messages.update(4, "x", None, "it is closed", ""))["how"], "it is closed")
        one_line = " ".join(crew_messages.envelope({"kind": "actor", "id": "1a2b3c4d", "name": None}, "a\n\nb").split())
        self.assertEqual(crew_senders.opened(one_line), {"from": "actor", "id": "1a2b3c4d", "name": None, "text": "a b"})
        self.assertIsNone(crew_senders.opened("just a message"))

    def test_the_page_reads_envelopes_by_the_same_patterns(self):
        # the list's and Chat's reading of them: frontend/packages/ui/src/envelope.ts (@galaxia/ui's)
        with open(os.path.join(ROOT, "frontend", "packages", "ui", "src", "envelope.ts"), encoding="utf-8") as fh:
            page = fh.read()
        for name in ("ENVELOPE", "UPDATE"):
            js = re.search(rf"^const {name} = /(.*)/;$", page, re.M).group(1)
            self.assertEqual(js, getattr(crew_senders, name).pattern, name)

    def test_the_policy_shows_no_envelope_to_the_other_actors(self):
        from galaxia.agents.context.policies.proactive_context_manager.config import ProactiveContextManagerConfig
        openings = ProactiveContextManagerConfig().unshared_openings
        for text in (crew_messages.envelope({"kind": "coordinator", "id": "c", "over": "g/F"}, "x"),
                     crew_messages.envelope({"kind": "actor", "id": "a", "name": None}, "x"),
                     crew_messages.update(1, "a", None, "its turn is over", "")):
            self.assertTrue(text.startswith(openings), text)

    def test_the_answer_it_names_is_a_command_the_receiver_can_run(self):
        text = crew_messages.envelope({"kind": "actor", "id": "1a2b3c4d-0000", "name": "x"}, "hi")
        self.assertIn('galaxia actors send 1a2b3c4d-0000 "..."', text.split("\n")[0])
        head = crew_messages.envelope({"kind": "coordinator", "id": "c0ffee00-1", "over": "g/Editor"}, "hi").split("\n")[0]
        self.assertEqual(head, 'Message from the coordinator agent over "g/Editor" (answer it with: galaxia actors send '
                               'c0ffee00-1 "..."):')                                 # its own id: not the nearest's


class InstructionsTest(unittest.TestCase):
    def test_each_harness_takes_instructions_for_a_run(self):
        claude, codex = harnesses.get("claude"), harnesses.get("codex")
        self.assertEqual(claude.command("s1", instructions="Be the gatherer agent."),
                         ["--append-system-prompt", "Be the gatherer agent.", "--session-id", "s1"])
        self.assertEqual(claude.command("s1", resume=True), ["--resume", "s1"])      # none: nothing added
        got = codex.command("t1", resume=True, instructions='Say "hi"\nthen go.')
        self.assertEqual(got[:2], ["-c", 'developer_instructions="Say \\"hi\\"\\nthen go."'])
        self.assertEqual(got[-2:], ["resume", "t1"])                               # its options before `resume`
        import tomllib
        self.assertEqual(tomllib.loads(got[1])["developer_instructions"], 'Say "hi"\nthen go.')   # `-c` reads TOML

    def test_a_coordinator_agent_is_told_its_folder_and_the_commands(self):
        with unittest.mock.patch.object(store_groups, 'group_names', return_value=["making_ag"]):
            text = guide.instructions("making_ag", "c0ffee00-1")
        self.assertIn('# You are a coordinator agent, over "making_ag"', text)
        self.assertIn("The user started you over the group making_ag", text)
        self.assertIn("requests the user made to the actors of the group making_ag", text)
        self.assertIn("answers you with `galaxia actors send c0ffee00-1`", text)
        self.assertNotIn("{", text.replace("{gatherer}", ""))                      # every place filled
        for command in ("galaxia actors send", "galaxia actors new", "galaxia actors when", "galaxia actors who", "galaxia actors show",
                        "galaxia actors coordinators"):
            self.assertIn(command, text)

    def test_its_instructions_are_a_file_the_homes_own_copy_first(self):
        import tempfile
        from galaxia.core import home
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.multiple(home, HOME=tmp, GALAXIA=tmp):
            with open(guide.INSTRUCTIONS) as fh:
                self.assertIn("{over}", fh.read())
            self.assertIn('You are a coordinator agent, over "g"', guide.instructions("g"))
            os.makedirs(os.path.join(tmp, "agents"))                                  # the agent layer's own folder
            with open(os.path.join(tmp, "agents", "coordinator.md"), "w") as fh:
                fh.write("Coordinate {gatherer}.")
            self.assertEqual(guide.instructions("t1"), "Coordinate t1.")       # read anew: no restart

    def test_every_actor_is_told_of_the_others_and_of_the_gatherer_agent(self):
        """The agent layer's actor guide (model/actor_guide.py), which every policy puts in its contexts -- the
        built-in's guide ends with it."""
        from galaxia.agents.context.policies.proactive_context_manager.config import ProactiveContextManagerConfig
        from galaxia.agents.context.policies.proactive_context_manager.read.sections import guide as built_in_guide
        from galaxia.agents.model.actor_guide import ACTOR_GUIDE as guide
        self.assertTrue(built_in_guide(ProactiveContextManagerConfig(), None).endswith("\n\n" + guide))
        self.assertIn("`galaxia actors`", guide)
        self.assertIn('galaxia actors send coordinator --with <the other actor\'s id>', guide)
        self.assertIn("nothing is sent and the command says so: end your turn telling the user about the conflict", guide)
        self.assertIn('"Message from the coordinator agent"', guide)            # how its messages start
        self.assertIn('"Message from actor <id>"', guide)
        self.assertIn('sandbox_permissions "require_escalated" from the first try', guide)     # Codex's sandbox


#: coordination's latest turn of an actor, as it reads it (the tests' own fake stands for it)
REAL_LATEST = view_actors.latest


class CoordinationBase(SessionsBase):
    """Two actors of gatherer g started here, A and B (headless: each message a line on its fake agent's stdin); the
    gatherer's actors as the test sets them (`status`, `names`), and the coordination, its watches looked at by hand."""

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.tmp.name, "fake_ag.py"), "w") as fh:
            fh.write(FAKE)
        self.a = self.s.create("g", self.work, harness="claude").id
        self.b = self.s.create("g", self.work, harness="claude").id
        self.status, self.names = {}, {self.a: "Fix the editor", self.b: "Write the docs"}
        self.kept = []
        for target, fake in ((view_home, "group_agents"), (store_groups, "group_names"), (view_home, "actors"),
                             (actions, "record"), (view_actors, "latest")):
            p = unittest.mock.patch.object(target, fake, getattr(self, "_" + fake.lstrip("_")))
            p.start()
            self.addCleanup(p.stop)
        self.side = application_side.ApplicationSide()                 # the application's, as the server's
        self.coordination = coordination.Coordination(self.s, watch=False, application=self.side,
                                                      records=view_actors.Records())
        self.api = LocalAgentAPI(AgentParts(sessions=self.s, hub=None, coordination=self.coordination,
                                            application=self.side))
        self.side.agents, self.side.ring = self.api, lambda: None        # (as the server hands them in)
        self.delivered = []                                             # the runtime's records of who sent what

    def ask(self, actor, op, **body):
        """What `galaxia actors <op>` answers the actor, as the platform does: the list's folders its own (folders/actors.py),
        the rest the agent layer's."""
        return folder_actors.answer(self.api, actor, op, body, lambda: None)

    def start_crew(self, node, cwd=None):
        """The coordinator agent over `node`, as the page starts one (folders/coordinators.py's `start`)."""
        return coordinators.start(self.api, node, cwd or self.work)

    def _group_agents(self, g, rows, given=None):
        rows = [session_of(r) for r in rows]
        return [{"channel": r["session_id"], "session": r, "harness": r["harness"], "cwd": r["cwd"],
                 "status": self.status.get(r["session_id"], status_words.IDLE), "last": time.time(),
                 "name": {"text": self.names[r["session_id"]]} if r["session_id"] in self.names else None,
                 "last_user_message": None, "recap": None, "role": r.get("role")}
                for r in rows if r["gatherer"] == g]

    def _group_names(self):
        return ["g"]

    def _actors(self, g, channels, rows, given=None):
        return [a for a in self._group_agents(g, rows) if a["channel"] in channels]

    def _record(self, gatherer, channel, events, wait=False):
        if events[0]["type"] == "actor_message":        # not each message's chat_sent, which sessions.py keeps
            self.kept.append((gatherer, channel, events))
        elif events[0]["type"] == "delivered":          # who a message is from, beside it: what its envelope says
            payload = events[0]["payload"]
            self.delivered.append((channel, payload["text"], payload["sender"]))
            assert crew_senders.opened(payload["text"]) == payload["sender"], (payload["text"], payload["sender"])

    def _latest(self, g, channel, cwd=""):
        return LatestTurn(turns=1, asked="write the docs", said="The docs are written.", now=None,
                          changed=["/w/README.md"])

    def messages(self, sid):
        """What the fake agent of the session `sid` was sent."""
        return [x["message"] for x in self.agent_log(sid) if "message" in x]

    def agent_log(self, sid):
        out, mine = [], False
        for x in self.logged() if os.path.exists(self.log) else []:      # each process's argv, then what it was sent
            if "argv" in x:
                mine = sid in x["argv"]
            if mine:
                out.append(x)
        return out


class CoordinationTest(CoordinationBase):
    def test_ids_are_shown_whole_as_codex_actors_started_together_share_their_first_characters(self):
        x, y = "01a180e2-c53a-7d52-bdea-9cbb744b46b6", "01a180e2-c54d-73a3-91f6-6a7567a8d050"     # codex threads, a second apart
        agents = [HomeAgent(id=c, harness="codex", cwd="/w", status=status_words.IDLE) for c in (x, y)]
        self.assertEqual([view_actors.as_shown(a)["id"] for a in agents], [x, y])
        self.assertEqual(crew_senders.opened(crew_messages.envelope({"kind": "actor", "id": x, "name": None}, "pong"))["id"], x)
        with self.assertRaisesRegex(crew_reach.CoordinationError, "starts 2 actors' ids"):
            self.coordination.reacher.find("g", x[:8], agents)
        self.assertEqual(self.coordination.reacher.find("g", x[:13], agents).id,
                         x)     # any start that names one is taken

    def test_an_actor_lists_the_others_itself_marked(self):
        self.status[self.b] = status_words.RUNNING
        got = view_actors.listed(self.coordination, self.a)
        self.assertEqual(got["gatherer"], "g")
        self.assertEqual({x["channel"]: (x["you"], x["status"], x["name"]) for x in got["actors"]},
                         {self.a: (True, status_words.IDLE, "Fix the editor"), self.b: (False, status_words.RUNNING, "Write the docs")})
        self.status[self.b] = status_words.CLOSED
        self.assertEqual([x["channel"] for x in view_actors.listed(self.coordination, self.a)["actors"]],
                         [self.a])     # closed: left out
        self.assertEqual(view_actors.listed(self.coordination, self.a)["closed"], 1)
        self.assertEqual(len(view_actors.listed(self.coordination, self.a, every=True)["actors"]), 2)

    def test_a_message_its_terminal_cannot_take_now_is_refused_and_not_kept(self):
        busy = sessions.NotAtBox("Claude Code's terminal shows a dialog", Box.HOLDS)
        with unittest.mock.patch.object(self.s, "send", side_effect=busy):
            with self.assertRaisesRegex(sessions.NotAtBox, f"not delivered: actor {self.b[:8]}'s terminal .* try again") as got:
                self.coordination.send(self.a, self.b, "rebase please")
        self.assertEqual(got.exception.box, Box.HOLDS)
        self.assertEqual(self.kept, [])                               # not kept as sent

    def test_a_message_reaches_the_actor_named_in_an_envelope_and_is_kept_in_the_senders_channel(self):
        got = self.coordination.send(self.a, self.b[:6], "I am changing page.html: leave it to me.")
        self.assertTrue(got["sent"])
        sent = self.until(lambda: self.messages(self.b))
        self.assertEqual(crew_senders.opened(sent[0]), {"from": "actor", "id": self.a, "name": "Fix the editor",
                                                         "text": "I am changing page.html: leave it to me."})
        (g, channel, events), = self.kept
        self.assertEqual((g, channel, events[0]["type"]), ("g", self.a, "actor_message"))
        self.assertEqual({k: events[0]["payload"][k] for k in ("kind", "to", "to_name", "text")},
                         {"kind": "send", "to": self.b, "to_name": "Write the docs", "text": "I am changing page.html: leave it to me."})

    def test_an_actor_is_found_by_its_name_too_and_a_wrong_one_is_refused(self):
        self.coordination.send(self.a, "write the docs", "hi")
        self.until(lambda: self.messages(self.b))
        for ref, why in ((self.a, "that is you"), ("nobody", "no actor nobody"), ("", "which actor")):
            with self.assertRaisesRegex(crew_reach.CoordinationError, why):
                self.coordination.send(self.a, ref, "hi")
        with self.assertRaisesRegex(crew_reach.CoordinationError, "an empty message"):
            self.coordination.send(self.a, self.b, "  ")
        with self.assertRaisesRegex(crew_reach.CoordinationError, "no actor nobody-at-all"):
            view_actors.listed(self.coordination, "nobody-at-all")

    def test_none_is_started_by_a_message_and_one_the_user_started_gets_it(self):
        with self.assertRaisesRegex(crew_reach.CoordinationError, "No coordinator agent is over you: nothing was sent"):
            self.coordination.send(self.a, "coordinator", "B and I both edit page.html; B is " + self.b[:8])
        self.assertEqual([r for r in map(session_of, self.s.list()) if r.get("role")], [])             # none started for it
        row = self.start_crew("g")                                                    # the user's, from the page
        self.assertEqual((row["role"], row["cwd"], row["harness"], row["over"]), (sessions.COORDINATOR, self.work, "claude", None))
        got = self.coordination.send(self.a, "coordinator", "B and I both edit page.html; B is " + self.b[:8])
        self.assertEqual(got["to"]["id"], row["session_id"])
        log = self.until(lambda: [x for x in self.agent_log(row["session_id"]) if "argv" in x])[0]
        i = log["argv"].index("--append-system-prompt")
        self.assertEqual(log["argv"][i + 1], guide.instructions("g", row["session_id"]))
        self.assertEqual(log["actor"], row["session_id"])                          # who it is, for its own `galaxia actors`
        sent = self.until(lambda: self.messages(row["session_id"]))
        self.assertEqual(crew_senders.opened(sent[0])["from"], "actor")
        self.assertEqual(self.start_crew("g")["session_id"], row["session_id"])        # one a node
        self.assertEqual([r["session_id"] for r in map(session_of, self.s.list()) if r.get("role")], [row["session_id"]])
        with open(sessions.log_path(row["session_id"])) as fh:                       # its log names them, not writes them
            self.assertIn("'<the instructions of its role>'", fh.read())

    def test_an_actor_on_its_own_has_no_coordinator_agent(self):
        with self.assertRaisesRegex(Refused, "no coordinator agent"):
            self.start_crew("self:c9")
        self.assertEqual([r for r in map(session_of, self.s.list()) if r.get("role")], [])

    def test_the_gatherer_agents_messages_say_they_are_its(self):
        coordinator = self.start_crew("g")["session_id"]
        self.coordination.send(coordinator, self.b, "Stop: A owns page.html until its PR is merged.")
        got = crew_senders.opened(self.until(lambda: self.messages(self.b))[0])
        self.assertEqual((got["from"], got["id"], got["over"]), ("coordinator", coordinator, "g"))
        self.coordination.send(self.b, coordinator[:8], "done")                             # answered by its id
        self.assertEqual(crew_senders.opened(self.until(lambda: self.messages(coordinator))[0])["id"], self.b)
        self.assertEqual(view_actors.listed(self.coordination, self.a)["actors"][0]["gatherer_agent"],
                         True)    # first in the list
        an_actor = self.until(lambda: [x for x in self.agent_log(self.b) if "argv" in x])[0]
        self.assertNotIn("--append-system-prompt", an_actor["argv"])                # an actor like any other: none
        self.assertEqual(an_actor["actor"], self.b)

    def test_a_new_actor_starts_like_another_with_the_message(self):
        other = os.path.join(self.tmp.name, "other")
        os.makedirs(other)
        c = self.s.create("g", other, permission_mode="acceptEdits", harness="claude").id
        self.names[c] = "In other"
        got = self.coordination.new(self.a, "Take over the docs: README.md is half done.", like=c[:8])
        new = got["actor"]["channel"]
        row = next(r for r in map(session_of, self.s.list()) if r["session_id"] == new)
        self.assertEqual((row["cwd"], row["permission_mode"], row["gatherer"]), (other, "acceptEdits", "g"))
        self.assertEqual(crew_senders.opened(self.until(lambda: self.messages(new))[0])["text"],
                         "Take over the docs: README.md is half done.")
        self.assertEqual(self.kept[-1][2][0]["payload"]["kind"], "new")

    def test_a_new_actor_asked_for_in_a_folder_is_started_in_it(self):
        got = self.ask(self.a, "new", text="Draw the figures.", folder="Paper/Figures")   # the folders of its path made
        new = got["actor"]["channel"]
        self.assertEqual((got["actor"]["folder"], folders.of("g")["filed"]), ("Paper/Figures", {new: folders.find("g", "Paper/Figures")}))
        with self.assertRaisesRegex(Refused, "needs a name"):
            self.ask(self.a, "new", text="Draw more.", folder="Paper/ /x")
        self.assertEqual(len([r for r in self.s.list() if r.agent.group == "g"]), 3)  # refused: none started

    def test_a_new_actors_name_is_recorded_in_its_channel_at_once_whatever_its_harness(self):
        """Codex picks its thread's id at its first call, but its session is kept under the platform's id from that call
        on (`ag --channel`): its name goes into that channel at once, as a Claude Code actor's does."""
        named = []
        with unittest.mock.patch.object(coordination, '_name_it',
                                        lambda o, g, channel, name: named.append((g, channel, name))):
            mine = self.coordination.new(self.a, "Write the tests.", name="Tests")["actor"]["channel"]
            codex = self.coordination.new(self.a, "Port the parser.", harness="codex",
                                          name="Parser")["actor"]["channel"]
            self.until(lambda: len(named) == 2)
            self.assertEqual(sorted(named), sorted([("g", mine, "Tests"), ("g", codex, "Parser")]))

    def apps_host(self):
        """A host that finds the test apps (tests/apps/: Scribe, which starts an agent of its own) and Quill, Scribe again
        under another name -- and no other -- as the gateway's: what the platform runs."""
        import shutil
        import tempfile
        from application_layer.server import app_host, tool_gateway
        more = tempfile.mkdtemp(dir=self.tmp.name)
        quill = shutil.copytree(os.path.join(ROOT, "tests", "apps", "scribe"), os.path.join(more, "quill"))
        with open(os.path.join(quill, "app.toml")) as fh:
            toml = fh.read().replace('name = "scribe"', 'name = "quill"').replace('label = "Scribe"', 'label = "Quill"')
        with open(os.path.join(quill, "app.toml"), "w") as fh:
            fh.write(toml.replace("scribe.wrote", "quill.wrote"))
        # GALAXIA_APPS_PATH alone put back after (the whole environment, as it was here, would bring back the fake GALAXIA_STUB_HARNESS
        # SessionsBase's tearDown took away: the next tests' platforms would write through it)
        was = os.environ.get(app_host.PATH_ENV)
        os.environ[app_host.PATH_ENV] = os.pathsep.join([os.path.join(ROOT, "tests", "apps"), more])
        self.addCleanup(lambda: os.environ.pop(app_host.PATH_ENV, None) if was is None
                        else os.environ.update({app_host.PATH_ENV: was}))
        from galaxia.agents.knowledge import feed                  # its AgentAPI's: the test's sessions, as the server's are
        h = app_host.AppHost(0, write=lambda *a, **k: None,
                             agents=LocalAgentAPI(AgentParts(sessions=self.s, hub=feed.Hub())))
        self.addCleanup(h.close)
        saved = tool_gateway.HOST
        tool_gateway.HOST = h
        self.addCleanup(setattr, tool_gateway, "HOST", saved)
        return h

    def test_an_app_s_agent_is_an_actor_attached_to_a_new_one_on_the_folder_started_with_the_message(self):
        from application_layer.server import app_agents
        h = self.apps_host()
        paper = os.path.join(self.tmp.name, "paper")
        os.makedirs(paper)
        with unittest.mock.patch.object(app_agents, "_name") as name_it:
            got = self.coordination.new(self.a, "Tighten the introduction.", cwd=paper, name="Paper", scribe=True)
        new = got["actor"]["channel"]
        row = next(r for r in map(session_of, self.s.list()) if r["session_id"] == new)
        from application_layer.server import own_agents
        role = dict(zip(("app", "key"), own_agents.of(new)))             # the app host's record: whom it was started for
        self.assertEqual((role["app"], row["cwd"], row["harness"], row["gatherer"], row["role"]),
                         ("scribe", os.path.realpath(paper), "claude", "g", None))
        self.assertEqual(got["scribe"], {"key": role["key"], "root": os.path.realpath(paper)})
        self.assertEqual(got["app"], {"name": "scribe", "label": "Scribe", "key": role["key"],
                                      "root": os.path.realpath(paper)})
        self.assertEqual(h.agents_of(h.instance("g", role["key"])), [new])       # attached to its Scribe
        self.assertNotIn("app", got["actor"])                 # coordination names no app: `galaxia actors`' calls
        self.assertEqual(self.api._labelled(got)["actor"]["app"], {"name": "scribe", "label": "Scribe"})   # do, as the
        #                                                                       platform's records say (`app_agents`)
        self.assertEqual(name_it.call_args.args[1:], ("g", new, "Paper"))
        self.assertEqual(crew_senders.opened(self.until(lambda: self.messages(new))[0])["text"], "Tighten the introduction.")
        self.assertEqual(self.kept[-1][2][0]["payload"]["kind"], "new")
        with self.assertRaisesRegex(crew_reach.CoordinationError, "--quill alone"):
            self.coordination.new(self.a, "Go.", cwd=paper, quill=True, scribe=True)
        with self.assertRaisesRegex(crew_reach.CoordinationError, "no Scribe started: no directory"):
            self.coordination.new(self.a, "Write.", cwd=os.path.join(self.tmp.name, "nope"), scribe=True)
        self.assertEqual(len(self.s.list()), 3)                 # none of those started an actor
        self.assertEqual(self.coordination.apps_offering()["apps"], [
            {"name": "quill", "label": "Quill", "about": "a writing desk with an agent of its own"},
            {"name": "scribe", "label": "Scribe", "about": "a writing desk with an agent of its own"}])

    def test_no_app_s_agent_where_the_platform_finds_none(self):
        for asked in ("scribe", "docwriter"):
            with self.assertRaisesRegex(crew_reach.CoordinationError, f"no app named {asked} here starts an agent"):
                self.coordination.new(self.a, "Write.", cwd=self.work, **{asked: True})
        self.assertEqual(self.coordination.apps_offering(), {"apps": []})
        self.assertEqual(len(self.s.list()), 2)

    def test_show_says_what_an_actor_was_asked_said_and_changed(self):
        got = view_actors.show(self.coordination, self.a, self.b)
        self.assertEqual((got["asked"], got["said"], got["changed"]), ("write the docs", "The docs are written.", ["/w/README.md"]))


@unittest.skipIf(not livedocs.AVAILABLE, "pycrdt is not installed")
class PlatformViewTest(CoordinationBase):
    """platform_ls / `galaxia tasks`: the list walked like a directory -- folders, tasks, actors, app instances."""

    def test_a_folder_a_task_and_what_is_in_them(self):
        class Inst:
            def __init__(self, iid, app="browser", name="work", folder=None):
                self.id, self.app, self.name, self.title, self.folder, self.gatherer = iid, app, name, "", folder, "g"

        class Host:
            apps = {}

            def instances_of(self, g, app=None):
                return [Inst("b12")] if g == "g" else []
        p = unittest.mock.patch.object(tool_gateway, "HOST", Host())
        p.start()
        self.addCleanup(p.stop)
        fid = folders.make("g", "Paper")
        folders.file("g", [self.b], fid)
        tid = tasks.add("g", self.a, ["app:b12"], "Trip")
        top = folder_actors.tree_text(self.api, self.a, "/")
        self.assertIn("/ (group g)", top)
        self.assertIn("  Paper/ -- folder · 1 item(s) directly in it", top)
        self.assertIn(f'  task:{tid} "Trip" -- task · 1 actor(s), 1 app(s) · your task', top)
        self.assertNotIn(self.b, top)                                                       # in Paper
        self.assertIn(f'actor {self.b} "Write the docs" -- idle', folder_actors.tree_text(self.api, self.a, "Paper"))
        self.assertIn("/Paper (group g)", folder_actors.tree_text(self.api, self.b, ""))                  # none: where it is
        task = folder_actors.tree_text(self.api, self.b, f"task:{tid}")
        self.assertIn(f'actor {self.a} "Fix the editor" -- idle', task)
        self.assertIn("app browser 'work' (id b12) -- used by", task)
        with self.assertRaises(ValueError):
            folder_actors.tree_text(self.api, self.a, "Nope")
        with self.assertRaises(ValueError):
            folder_actors.tree_text(self.api, self.a, "task:999")


class NodesTest(CoordinationBase):
    """Coordinator agents over folders (coordinators.py): two groups, g and h, in a folder of groups Research; in g the
    folders Editor (Editor/LaTeX in it) and Chat. A in Editor/LaTeX, B in Editor, D in Chat, E at g's top, C in h."""

    def setUp(self):
        super().setUp()
        self.c = self.s.create("h", self.work, harness="claude").id
        self.d = self.s.create("g", self.work, harness="claude").id
        self.e = self.s.create("g", self.work, harness="claude").id
        self.names.update({self.c: "Lab work", self.d: "Chat fixes", self.e: "Top work"})
        self.editor = folders.find_or_make("g", "Editor")
        self.latex = folders.find_or_make("g", "Editor/LaTeX")
        self.chat = folders.find_or_make("g", "Chat")
        folders.file("g", [self.a], self.latex)
        folders.file("g", [self.b], self.editor)
        folders.file("g", [self.d], self.chat)
        self.research = gatherer_folders.make("Research")
        gatherer_folders.file(["g", "h"], self.research)

    def _group_names(self):
        return ["g", "h"]

    def over(self, node, gatherer="g"):
        """A coordinator agent's session over `node`, as the platform's `start` would make it (one above groups: on its
        own), its node kept and every scope set after (folders/coordinators.py's `follow`)."""
        above = folder_tree.above_groups(node)
        sid = self.s.create(gatherer, self.work, role=sessions.COORDINATOR, alone=above, harness="claude").id
        if not node.startswith("group:"):
            kept.set_over([sid], node)
        coordinators.follow(self.api)
        return sid

    def follow(self):
        """The scopes set again, as the platform does after each change of its folders."""
        coordinators.follow(self.api)

    def test_the_tree_places_actors_and_nodes(self):
        tree = folder_tree.Tree(["g", "h"])
        research = f"groups:{self.research}"
        self.assertEqual(tree.place("g", self.a), ["all", research, "group:g", f"folder:{self.editor}", f"folder:{self.latex}"])
        self.assertEqual(tree.place("g", self.e), ["all", research, "group:g"])
        self.assertEqual(tree.place("h", self.c), ["all", research, "group:h"])
        self.assertEqual(tree.place("self:x", "x"), [])                               # on its own: under no node
        self.assertEqual([tree.label(n) for n in ("all", research, "group:g", f"folder:{self.latex}")],
                         ["everything", "Research", "g", "g/Editor/LaTeX"])
        self.assertEqual(tree.reads(research), ["g", "h"])
        self.assertEqual(tree.reads("group:g"), [])
        self.assertIsNone(tree.path("folder:99999"))                                  # deleted: no node

    def test_a_conflict_goes_to_the_coordinator_of_the_nearest_folder_holding_both(self):
        """The design's table: coordinator agents over Editor and over everything."""
        on_editor, on_all = self.over(f"folder:{self.editor}"), self.over("all")
        for asker, other, want in ((self.a, self.b, on_editor),         # both in Editor: Editor's
                                   (self.b, self.d, on_all),            # Editor and Chat: g has none, nor Research
                                   (self.c, self.a, on_all)):           # g and h: Research has none
            got = self.coordination.send(asker, "coordinator", "We both edit x.py", [other])
            self.assertEqual(got["to"]["id"], want, (asker, other))
        self.assertEqual(self.coordination.send(self.d, "coordinator", "Is anyone on y.py?")["to"]["id"],
                         on_all)   # no --with
        sent = self.until(lambda: self.messages(on_editor))
        self.assertEqual(crew_senders.opened(sent[0])["id"], self.a)

    def test_with_none_over_both_nothing_is_sent_and_the_actor_is_told_to_tell_the_user(self):
        self.over(f"folder:{self.editor}")
        with self.assertRaises(crew_reach.CoordinationError) as got:
            self.coordination.send(self.b, "coordinator", "We both edit x.py", [self.d])
        self.assertEqual(str(got.exception),
                         f"No coordinator agent is over you and actor {self.d}: no coordinator agent's scope holds you "
                         "all. Nothing was sent. Stop changing what the conflict "
                         "touches, and end your turn telling the user about it -- what it touches, the other actor's "
                         "id, and how you found it: they can settle it, or start a coordinator agent over a folder "
                         "that holds you both.")
        with self.assertRaisesRegex(crew_reach.CoordinationError, "--with goes with `coordinator`"):
            self.coordination.send(self.b, self.d, "hi", [self.a])

    def test_a_coordinator_passes_a_conflict_up_to_the_one_over_its_folder(self):
        on_editor = self.over(f"folder:{self.editor}")
        with self.assertRaisesRegex(crew_reach.CoordinationError, 'No coordinator agent is over your scope "g/Editor": '
                                                                     "nothing was sent. Tell the user about it here."):
            self.coordination.send(on_editor, "coordinator", "A and D both edit x.py")
        on_g = self.over("group:g")
        self.assertEqual(self.coordination.send(on_editor, "coordinator", "A and D both edit x.py")["to"]["id"], on_g)
        self.assertEqual(self.coordination.send(self.a, "coordinator", "x")["to"]["id"],
                         on_editor)    # the nearest, for A

    def test_a_folder_s_coordinator_reaches_only_what_is_under_its_folder(self):
        on_editor = self.over(f"folder:{self.editor}")
        got = view_actors.listed(self.coordination, on_editor)
        self.assertEqual(got["node"], "g/Editor")
        self.assertEqual({a["id"] for a in got["actors"]}, {on_editor, self.a, self.b})
        for outside in (self.d, self.e, self.c):
            with self.assertRaisesRegex(crew_reach.CoordinationError, "in your scope"):
                self.coordination.send(on_editor, outside, "stop")
        tree = self.ask(on_editor, "folders")                                       # paths from its folder down
        self.assertEqual([f["path"] for f in tree["folders"]], ["LaTeX"])
        self.assertEqual([a["id"] for a in tree["folders"][0]["actors"]], [self.a])
        self.assertEqual([a["id"] for a in tree["actors"]], [self.b])
        started = self.ask(on_editor, "new", text="Draw the figures", folder="LaTeX/Figures")
        self.assertEqual(started["actor"]["folder"], "LaTeX/Figures")
        self.assertEqual(folders.path(folders.of("g"), folders.of("g")["filed"][started["actor"]["id"]]), "Editor/LaTeX/Figures")
        top = self.ask(on_editor, "new", text="Another")                            # none: in its folder
        self.assertEqual(folders.of("g")["filed"][top["actor"]["id"]], self.editor)
        moved = self.ask(on_editor, "move", refs=[self.a], folder="top")
        self.assertEqual((moved["folder"], folders.of("g")["filed"][self.a]), (None, self.editor))
        with self.assertRaisesRegex(ValueError, "your own folder"):
            self.ask(on_editor, "folder", do="rename", name="top", to="Other")

    def test_an_actor_s_list_names_the_coordinators_over_it_the_nearest_first(self):
        on_all, on_editor = self.over("all"), self.over(f"folder:{self.editor}")
        self.over(f"folder:{self.chat}")                                            # over Chat: not over A
        got = view_actors.listed(self.coordination, self.a)
        self.assertEqual([(a["id"], a["over"]) for a in got["over"]], [(on_editor, "g/Editor"), (on_all, "everything")])
        self.assertEqual([a["id"] for a in got["actors"][:2]], [on_editor, on_all])
        self.assertEqual({a["id"] for a in got["actors"] if a["gatherer_agent"]}, {on_editor, on_all})
        self.assertEqual(cli._over_line(got["over"], None),
                         f'Coordinator agents over you, the nearest first: "g/Editor" ({on_editor}), everything ({on_all}).')
        mine = view_actors.coordinators_of(self.coordination, on_all)
        self.assertEqual(({a["id"] for a in mine["under"]}, mine["over"]), ({on_editor, coordinators.by_node(self.api)[f"folder:{self.chat}"]["session_id"]}, []))

    def test_each_is_named_after_the_folder_it_is_over(self):
        crews = {node: self.over(node) for node in ("all", f"groups:{self.research}", "group:g", f"folder:{self.latex}")}
        names = scopes.names([r.agent for r in self.s.list()], {"g": "Paper"})        # the groups' titles, as the application has them
        self.assertEqual({node: names[sid] for node, sid in crews.items()},
                         {"all": "Everything coordinator", f"groups:{self.research}": "Research coordinator",
                          "group:g": "Paper coordinator", f"folder:{self.latex}": "LaTeX coordinator"})   # a group: its title

    def test_who_names_an_actor_of_another_group_by_its_id_and_group_alone(self):
        writers = {"x.py": [{"channel": self.c, "gatherer": "h", "how": "edit", "at": time.time()},
                            {"channel": self.b, "gatherer": "g", "how": "write", "at": time.time()}]}
        with unittest.mock.patch.object(files, "writers", return_value=writers):
            got = view_actors.who(self.coordination, self.a, os.path.join(self.work, "x.py"))
        self.assertEqual([(w["id"], w.get("other"), w.get("group")) for w in got["actors"]],
                         [(self.c, True, "h"), (self.b, None, "g")])
        self.assertNotIn("asked", got["actors"][0])                                 # nothing of its work

    def test_one_over_several_groups_starts_on_its_own_reading_them(self):
        put, marked = [], []
        record = lambda g, ch, ev, wait=False: marked.append((ch, ev[0]["payload"]))  # noqa: E731
        with unittest.mock.patch.object(home, "merged", return_value=True), \
                unittest.mock.patch.object(store_groups, "insert", side_effect=lambda g, ev: put.append((g, ev))), \
                unittest.mock.patch.object(actions, "record", side_effect=record), \
                unittest.mock.patch.object(store_groups, "runs_under", return_value="g"), \
                unittest.mock.patch.object(sessions.home, "db_path", return_value=__file__), \
                unittest.mock.patch.object(roles, 'recorded', return_value=None):
            row = self.start_crew(f"groups:{self.research}")
        self.assertEqual((row["gatherer"], row["over"], row["role"]),
                         (f"self:{row['session_id']}", f"groups:{self.research}", sessions.COORDINATOR))
        (under, events), = put
        self.assertIn(under, ("g", "h"))                                              # run under a group it reads
        self.assertEqual([e["type"] for e in events], ["group", "role"])
        self.assertEqual(events[0]["payload"], {"group": f"self:{row['session_id']}", "under": under, "name": ""})
        self.assertEqual(events[1]["payload"], {"role": "coordinator", "private": True, "reads": []})   # before its scope
        self.assertEqual(marked, [(row["session_id"], {"role": "coordinator", "private": True, "reads": ["g", "h"]})])
        self.assertEqual(self.api.scopes()[row["session_id"]],
                         Scope(groups=["g", "h"], agents=[row["session_id"]], label="Research"))
        with self.assertRaisesRegex(Refused, "no database for gatherer"):      # a home with no log: the agent layer's
            self.start_crew("all")                                              # refusal (the platform's own is gone)

    def test_its_role_record_follows_the_groups_its_scope_covers_once_each_change(self):
        node = f"groups:{self.research}"
        sid = self.over(node)
        put = []
        record = lambda g, ch, ev, wait=False: put.append((ch, ev[0]["payload"]))  # noqa: E731
        with unittest.mock.patch.object(actions, "record", side_effect=record), \
                unittest.mock.patch.object(store_groups, "runs_under", return_value="g"), \
                unittest.mock.patch.object(sessions.home, "db_path", return_value=__file__), \
                unittest.mock.patch.object(roles, 'recorded', return_value=None):
            self.coordination._mark_roles()
            self.coordination._mark_roles()                                                  # the same: nothing new
            gatherer_folders.file(["h"], None)                                        # h taken out of Research,
            self.follow()                                                             # its scope set again
            self.coordination._mark_roles()
        self.assertEqual(put, [(sid, {"role": "coordinator", "private": True, "reads": ["g", "h"]}),
                               (sid, {"role": "coordinator", "private": True, "reads": ["g"]})])

    def test_a_watch_of_a_folder_s_coordinator_ends_when_the_actor_leaves_its_folder(self):
        on_editor = self.over(f"folder:{self.editor}")
        n = self.coordination.when(on_editor, self.b, "then tell A")["watch"]
        self.status[self.b] = status_words.RUNNING
        self.assertEqual(self.coordination.check(), [])
        folders.file("g", [self.b], self.latex)                                     # deeper: still under it
        self.follow()
        self.assertEqual(self.coordination.check(), [])
        folders.file("g", [self.b], self.chat)                                      # out of its folder
        self.follow()
        self.assertEqual(self.coordination.check(), [n])
        got = crew_senders.opened(self.until(lambda: self.messages(on_editor))[0])
        self.assertEqual((got["from"], got["how"], got["text"]), ("update", "it left your scope, so this watch has ended", ""))

    def test_one_over_a_folder_deleted_is_closed_and_over_nothing(self):
        on_chat = self.over(f"folder:{self.chat}")
        folders.delete("g", self.chat)
        coordinators._closed.discard(on_chat)
        with unittest.mock.patch.object(self.s, "stop") as stopped, \
                unittest.mock.patch.object(store_groups, "runs_under", return_value="g"), \
                unittest.mock.patch.object(sessions.home, "db_path", return_value=__file__):
            with unittest.mock.patch.object(self.s, "list", return_value=[
                    Listed(r.agent, dataclasses.replace(r.now or Running(), pid=1)) if r.agent.id == on_chat else r
                    for r in self.s.list()]):
                self.follow()                                                         # its scope: none now, it closed
                self.follow()                                                         # once
        stopped.assert_called_once_with(on_chat)
        with self.assertRaisesRegex(crew_reach.CoordinationError, "No coordinator agent is over you"):
            self.coordination.send(self.d, "coordinator",
                                   "x")                                # D: under no node with one now

    def test_closing_a_folder_closes_the_coordinator_agent_over_it(self):
        on_editor, on_g = self.over(f"folder:{self.editor}"), self.over("group:g")
        home = {"gatherers": [{"name": "g", "agents": [
            {"channel": c, "role": "coordinator", "session": {"session_id": c, "turns": 1}, "status": status_words.IDLE}
            for c in (on_editor, on_g)]}]}
        with unittest.mock.patch.object(self.s, "stop") as stopped:
            folders.close("g", self.editor, self.api, home, saved, kept.overs())
        stopped.assert_called_once_with(on_editor)                                  # not the group's

    def test_its_instructions_name_its_folder(self):
        on_editor = self.over(f"folder:{self.editor}")
        on_research = self.over(f"groups:{self.research}")
        with unittest.mock.patch.object(guide, 'INSTRUCTIONS', os.path.join(self.tmp.name, "i.md")):
            with open(guide.INSTRUCTIONS, "w") as fh:
                fh.write("over {over}: {over_long}; shown {reads}{across}; paths {paths}; you {id}")
            self.assertEqual(guide.instructions("g", on_editor),
                             'over "g/Editor": the scope Editor, in the group g; shown the group g; paths from your '
                             f"scope down (`Plots`, a folder in it); you {on_editor}")
            self.assertEqual(guide.instructions(f"self:{on_research}", on_research),
                             'over "Research": the scope Research, which holds the groups g and h; shown the '
                             "groups g and h, across the groups in it; paths with the group's name (`paper/Figures`); "
                             f"you {on_research}")


class WatchTest(CoordinationBase):
    def setUp(self):
        super().setUp()
        self.coordinator = self.start_crew("g")["session_id"]

    def told(self):
        return [crew_senders.opened(m) for m in self.messages(self.coordinator)]

    def test_the_watcher_is_told_once_the_actor_it_watches_ends_its_turn(self):
        self.status[self.b] = status_words.RUNNING
        n = self.coordination.when(self.coordinator, self.b, "then tell A to rebase")["watch"]
        self.assertEqual(self.coordination.check(), [])                                     # still at work
        self.assertEqual([w["watch"] for w in self.coordination.watches(self.coordinator)["watches"]], [n])
        self.status[self.b] = status_words.IDLE
        self.assertEqual(self.coordination.check(), [n])
        got = self.until(self.told)[0]
        self.assertEqual((got["from"], got["id"], got["name"], got["how"], got["watch"]),
                         ("update", self.b, "Write the docs", "its turn is over", n))
        self.assertIn("It said last: The docs are written.", got["text"])
        self.assertIn("Your note: then tell A to rebase", got["text"])
        self.assertEqual(self.coordination.check(), [])                                     # once
        self.assertEqual(self.coordination.watches(self.coordinator)["watches"], [])

    def test_a_watch_whose_target_left_the_watcher_s_group_ends_and_says_only_that(self):
        n = self.coordination.when(self.coordinator, self.b, "then tell A to rebase")["watch"]
        with unittest.mock.patch.object(store_groups, 'now', return_value={self.b: "elsewhere", self.coordinator: "g"}):
            self.assertEqual(self.coordination.check(), [n])
        got = self.until(self.told)[0]
        self.assertEqual((got["from"], got["id"], got["how"], got["watch"]),
                         ("update", self.b, "it left your scope, so this watch has ended", n))
        self.assertEqual(got["text"], "")                                           # nothing of its work
        self.assertEqual(self.coordination.watches(self.coordinator)["watches"], [])

    def test_a_watch_whose_target_and_watcher_moved_together_goes_with_them(self):
        n = self.coordination.when(self.a, self.b)["watch"]
        with unittest.mock.patch.object(store_groups, 'now', return_value={self.a: "elsewhere", self.b: "elsewhere"}):
            self.assertEqual(self.coordination.check(), [])
        os.makedirs(os.path.dirname(store.path()), exist_ok=True)   # its own folder of the home
        conn = sqlite3.connect(store.path())
        try:
            self.assertEqual(conn.execute("SELECT group_name, fired FROM watches WHERE id = ?", (n,)).fetchone(), ("elsewhere", 0))
        finally:
            conn.close()

    def test_an_actor_never_seen_at_work_is_over_after_the_grace(self):
        n = self.coordination.when(self.coordinator, self.b)["watch"]
        self.assertEqual(self.coordination.check(),
                         [])                                     # a message may be on its way to it
        self.assertEqual(self.coordination.check(time.time() + crew_watches.WATCH_GRACE + 1), [n])

    def test_an_actor_waiting_on_the_user_or_on_its_background_work_is_not_done(self):
        n = self.coordination.when(self.coordinator, self.b)["watch"]
        later = time.time() + crew_watches.WATCH_GRACE + 1
        for status in (status_words.ASKING, status_words.BACKGROUND):                               # its turn waits; or will be woken
            self.status[self.b] = status
            self.assertEqual(self.coordination.check(later), [])
        self.status[self.b] = status_words.ERROR
        self.assertEqual(self.coordination.check(),
                         [n])                                    # seen at work: no grace needed
        self.assertEqual(self.until(self.told)[0]["how"], "its turn stopped on an error")

    def test_a_watcher_whose_box_cannot_take_it_is_told_later_of_the_end_it_missed(self):
        self.status[self.b] = status_words.RUNNING
        n = self.coordination.when(self.coordinator, self.b)["watch"]
        self.coordination.check()
        self.status[self.b] = status_words.IDLE
        busy = sessions.NotAtBox("a dialog has the keys", Box.AWAY)       # its terminal shows a dialog: nothing typed
        with unittest.mock.patch.object(self.s, "send", side_effect=busy):
            self.assertEqual(self.coordination.check(), [])
        self.assertEqual([w["watch"] for w in self.coordination.watches(self.coordinator)["watches"]],
                         [n])   # still to tell
        self.status[self.b] = status_words.RUNNING                                    # at work again meanwhile
        self.assertEqual(self.coordination.check(),
                         [n])                              # the end it missed, told all the same
        got = self.until(self.told)[0]
        self.assertEqual((got["watch"], got["how"]), (n, "its turn is over"))
        self.assertEqual(self.coordination.check(), [])                               # once

    def test_a_watch_is_dropped_by_its_watcher_alone(self):
        n = self.coordination.when(self.coordinator, self.b)["watch"]
        with self.assertRaisesRegex(crew_reach.CoordinationError, f"no watch {n}"):
            self.coordination.unwatch(self.a, n)
        self.assertEqual(self.coordination.unwatch(self.coordinator, n), {"dropped": n})
        self.assertEqual(self.coordination.check(time.time() + 60), [])
        with self.assertRaisesRegex(crew_reach.CoordinationError, "that is you"):
            self.coordination.when(self.b, self.b)


class CommandTest(CoordinationBase):
    """`galaxia actors` through the platform's server, as an actor's shell runs it."""

    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)   # with its own coordination (its DocWriters),
                                                                         # not the test's
        import threading
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        # its agent layer, in its process, served where agents' `galaxia actors` reach the home's agent service
        from galaxia.agents.service import process as agent_service
        self.here = agent_service.serve_here(self.httpd.agent_api, home.agents_socket(home.HOME))

    def tearDown(self):
        self.here.stop(0.2)
        self.httpd.shutdown()
        self.httpd.server_close()                 # its agents end before the home is removed (by SessionsBase's)
        super().tearDown()

    def run_cli(self, *args, env=None):
        out, err = io.StringIO(), io.StringIO()
        base = {"GALAXIA_PLATFORM": self.url, "CLAUDE_CODE_SESSION_ID": self.a, "GALAXIA_HOME": home.HOME}
        with unittest.mock.patch.dict(os.environ, {**base, **(env or {})}), redirect_stdout(out), redirect_stderr(err):
            for v in ("CODEX_THREAD_ID", "GALAXIA_AGENT"):
                os.environ.pop(v, None)
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    @socket_mode.in_process("the log's reads CoordinationBase fakes (data.gatherer_actors, ...)")
    def test_an_actor_lists_and_messages_the_others_from_its_shell(self):
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f'{self.a} "Fix the editor" (you) -- idle, claude, in', out)
        self.assertIn("No coordinator agent is over you: the user can start one over any folder of the list.", out)
        code, out, _ = self.run_cli("send", self.b[:8], "hello", "there")
        self.assertEqual(code, 0)
        self.assertIn(f'Sent to actor {self.b} ("Write the docs")', out)
        self.assertEqual(crew_senders.opened(self.until(lambda: self.messages(self.b))[0])["text"], "hello there")
        code, out, _ = self.run_cli("--json", "list")
        self.assertEqual(json.loads(out)["you"], self.a)

    @socket_mode.in_process("the log's reads CoordinationBase fakes (data.gatherer_actors, ...)")
    def test_a_conflict_goes_to_the_coordinator_over_both_from_the_shell(self):
        code, _, err = self.run_cli("send", "coordinator", "--with", self.b[:8], "We both edit x.py")
        self.assertEqual(code, 1)
        self.assertIn(f"galaxia actors: No coordinator agent is over you and actor {self.b}: no coordinator agent's scope "
                      "holds you all", err)
        crew = self.s.create("g", self.work, role=sessions.COORDINATOR, harness="claude").id     # the user's, over the group
        code, out, err = self.run_cli("send", "coordinator", "--with", self.b[:8], "We both edit x.py")
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f'Sent to the coordinator agent over "g" ({crew})', out)
        got = crew_senders.opened(self.until(lambda: self.messages(crew))[0])
        self.assertEqual((got["id"], got["text"]), (self.a, "We both edit x.py"))
        code, out, _ = self.run_cli("coordinators")
        self.assertIn(f'Coordinator agents over you, the nearest first: "g" ({crew}).', out)
        code, out, _ = self.run_cli()
        self.assertEqual(out.splitlines()[0], f'Coordinator agents over you, the nearest first: "g" ({crew}).')
        self.assertIn(f'{crew} "Coordinator agent" (the coordinator agent over "g") -- idle', out)   # as the test lists it

    @socket_mode.in_process("groups.Groups' moves, faked")
    def test_moves_between_groups_from_the_shell_are_groups_py_s(self):
        from application_layer.server.folders import groups as list_groups
        from application_layer.server.folders.errors import FolderError
        ANY = unittest.mock.ANY
        alone = {"group": f"self:{self.b}", "actors": [self.b], "from": "g"}
        with unittest.mock.patch.object(list_groups, "alone", return_value=alone) as took:
            code, out, err = self.run_cli("alone", self.b[:8])
        self.assertEqual((code, err), (0, ""))
        took.assert_called_once_with(ANY, "g", self.b)
        self.assertIn("works on its own now", out)
        with unittest.mock.patch.object(list_groups, "move", return_value={"actors": [self.b], "from": "g", "to": "h"}) as moved, \
                unittest.mock.patch.object(store_groups, 'group_names', return_value=["g", "h"]):
            code, out, err = self.run_cli("move", self.b[:8], "top", "--group", "h")
        self.assertEqual((code, err), (0, ""))
        moved.assert_called_once_with(ANY, "g", "h", [self.b], into=None)
        self.assertIn("Now at the top of the group h:", out)
        with unittest.mock.patch.object(list_groups, "move", side_effect=FolderError("no group 'nowhere'")):
            code, out, err = self.run_cli("move", self.b[:8], "top", "--group", "nowhere")
        self.assertNotEqual(code, 0)
        self.assertIn("no group 'nowhere'", out + err)
        paper = folders.make("g", "Paper")
        with unittest.mock.patch.object(list_groups, "split", return_value={"group": "Paper", "actors": [], "from": "g"}) as split:
            code, out, err = self.run_cli("folder", "split", "Paper")
        self.assertEqual((code, err), (0, ""))
        split.assert_called_once_with(ANY, "g", paper)
        self.assertIn('Folder "Paper" is a group of its own now: Paper', out)

    @socket_mode.in_process("the log's reads CoordinationBase fakes (data.gatherer_actors, ...)")
    def test_the_gatherer_agent_starts_an_app_s_agent_from_its_shell(self):
        from application_layer.server import app_agents
        CoordinationTest.apps_host(self)
        code, out, _ = self.run_cli("apps")
        self.assertEqual(code, 0)
        self.assertIn("- --scribe: Scribe, a writing desk with an agent of its own", out)
        paper = os.path.join(self.tmp.name, "paper")
        os.makedirs(paper)
        for flag in (["--scribe"], ["--app", "quill"]):                   # --<app>, or --app <app>
            with unittest.mock.patch.object(app_agents, "_name", lambda *args: None):   # no ag to name it in
                code, out, err = self.run_cli("new", *flag, "--cwd", paper, "Tighten", "the", "introduction.")
            self.assertEqual((code, err), (0, ""))
            label = "Scribe" if flag == ["--scribe"] else "Quill"
            self.assertIn(f"{label}'s agent, with your message", out)
            new = re.match(r"Started actor (\S+) ", out).group(1)
            row = next(r for r in map(session_of, self.s.list()) if r["session_id"] == new)
            from application_layer.server import own_agents
            self.assertEqual((own_agents.of(new)[0], row["cwd"]), (label.lower(), os.path.realpath(paper)))
            self.assertEqual(crew_senders.opened(self.until(lambda: self.messages(new))[0])["text"],
                             "Tighten the introduction.")
            code, out, _ = self.run_cli()
            self.assertIn(f"{new} ({label}'s agent) -- idle, claude, in", out)
        code, _, err = self.run_cli("new", "--nosuch", "--cwd", paper, "Go.")
        self.assertEqual(code, 1)
        self.assertIn("no app named nosuch here starts an agent of its own", err)

    def test_an_actor_on_a_branch_is_refused_saying_branches_were_removed(self):
        before = len(self.s.list())
        for asked in ({"branch": True}, {"branch": True, "approve": True}, {"approve": True}):   # an older ag's
            body = {"actor": self.a, "text": "Try another layout.", "cwd": self.work, **asked}
            request = urllib.request.Request(f"{self.url}/api/actors/new", json.dumps(body).encode(),
                                             {"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as refused:
                urllib.request.urlopen(request, timeout=30)
            self.assertEqual(refused.exception.code, 400)
            self.assertIn("agent branches were removed", json.loads(refused.exception.read())["error"])
        self.assertEqual(len(self.s.list()), before)                                    # nothing started
        code, _, err = self.run_cli("new", "--branch", "--cwd", self.work, "Go.")       # ag's own: no such flag now
        self.assertEqual(code, 1)
        self.assertIn("no app named branch here starts an agent of its own", err)

    @socket_mode.in_process("the log's reads CoordinationBase fakes (data.gatherer_actors, ...)")
    def test_the_gatherer_agent_keeps_actors_in_folders_from_its_shell(self):
        where = lambda: cli._short(self.work)                                           # noqa: E731
        code, out, err = self.run_cli("folder", "new", "Paper/Figures")                 # the folders of its path made
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[:4], ['Folder "Paper/Figures" made.', "Folders of the group g:",
                                                '- folder "Paper"', '  - folder "Paper/Figures" (empty)'])
        code, out, err = self.run_cli("move", self.b[:8], "paper/FIGURES")              # by path, whatever its case
        self.assertEqual((code, err, out.splitlines()[0]), (0, "", 'Now in the folder "Paper/Figures":'))
        self.assertEqual(folders.of("g")["filed"], {self.b: folders.find("g", "Paper/Figures")})
        code, out, _ = self.run_cli()
        self.assertIn(f'{self.b} "Write the docs" (in "Paper/Figures") -- idle, claude, in', out)
        self.assertIn(f'{self.a} "Fix the editor" (you) -- idle', out)                  # at the top: no mark
        code, out, _ = self.run_cli("save", self.a, "--folder", "Ideas")                 # saved, and put in a new one
        self.assertEqual(out.strip(), f'Actor {self.a} ("Fix the editor") is saved for later, in the folder "Ideas".')
        code, out, _ = self.run_cli("save", self.b)                                      # saved: left where it is
        self.assertEqual(out.strip(), f'Actor {self.b} ("Write the docs") is saved for later, in the folder "Paper/Figures".')
        self.assertEqual(sorted(saved.stored()["g"]), sorted([self.a, self.b]))
        code, out, _ = self.run_cli("folders")
        self.assertEqual(out.splitlines(), ["Folders of the group g:",
                                            '- folder "Ideas"', f'    {self.a} "Fix the editor" (saved, you) -- idle, claude, in {where()}',
                                            '- folder "Paper"',
                                            '  - folder "Paper/Figures"', f'      {self.b} "Write the docs" (saved) -- idle, claude, in {where()}'])
        folders.mark("g", folders.find("g", "Paper"), True)                             # closed from the list
        code, out, _ = self.run_cli("folders")
        self.assertEqual(out.splitlines()[3:5], ['- folder "Paper" -- closed', '  - folder "Paper/Figures" -- closed'])
        folders.reopen("g", folders.find("g", "Paper"))
        code, out, _ = self.run_cli("unsave", self.b)                                    # unsaved: still in its folder
        self.assertEqual(out.strip(), f'Actor {self.b} ("Write the docs") is no longer saved (in the folder "Paper/Figures").')
        code, out, _ = self.run_cli("folder", "move", "Paper/Figures", "Ideas")
        self.assertEqual(out.splitlines()[0], 'Folder "Paper/Figures" put in "Ideas".')
        code, out, _ = self.run_cli("folder", "rename", "Ideas/Figures", "Plots")
        self.assertEqual(out.splitlines()[0], 'Folder "Ideas/Figures" renamed "Plots".')
        self.assertEqual(folders.path(folders.of("g"), folders.of("g")["filed"][self.b]), "Ideas/Plots")
        code, out, _ = self.run_cli("folder", "delete", "Ideas")                         # what was in it: up a level
        self.assertEqual(out.splitlines()[0], 'Folder "Ideas" deleted: what was in it moved up a level.')
        self.assertEqual(folders.path(folders.of("g"), folders.of("g")["filed"][self.b]), "Plots")
        self.assertNotIn(self.a, folders.of("g")["filed"])
        code, out, _ = self.run_cli("save", self.b, "--no-folder")
        self.assertEqual(out.strip(), f'Actor {self.b} ("Write the docs") is saved for later, at the group\'s top.')
        code, out, _ = self.run_cli("move", self.a, self.b, "top")
        self.assertEqual(out.splitlines()[0], "Now at the group's top:")
        code, _, err = self.run_cli("folder", "delete", "Nope")
        self.assertEqual((code, err.strip()), (1, 'galaxia actors: no folder "Nope" in g'))
        code, _, err = self.run_cli("folder", "rename", "top", "x")
        self.assertEqual((code, err.strip()), (1, "galaxia actors: which folder? Give its path, as `galaxia actors folders` lists it"))
        code, _, err = self.run_cli("move", self.b)
        self.assertEqual((code, err.strip()), (1, "galaxia actors: move which actors where? `galaxia actors move <actor>... <folder|top>`"))
        code, _, err = self.run_cli("save", "gatherer")
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("galaxia actors: No coordinator agent is over you: nothing was sent."), err)

    def test_its_errors_are_said_plainly(self):
        code, _, err = self.run_cli("send", "nobody", "hi")
        self.assertEqual(code, 1)
        self.assertEqual(err.strip(), "galaxia actors: no actor nobody in the group")
        code, _, err = self.run_cli("list", env={"CLAUDE_CODE_SESSION_ID": ""})
        self.assertIn("which actor asks?", err)
        code, _, err = self.run_cli("folders", env={"GALAXIA_PLATFORM": "http://127.0.0.1:1"})   # (the platform's)
        self.assertIn("no platform answers at http://127.0.0.1:1", err)
        code, out, err = self.run_cli("list", env={"GALAXIA_PLATFORM": "http://127.0.0.1:1"})    # (the agent service's:
        self.assertEqual((code, err), (0, ""))                                                     # no platform asked)
        self.assertIn(f'{self.a} "Fix the editor" (you)', out)
        self.here.stop(0.2)                                                      # no agent service answering, at once
        with unittest.mock.patch.object(cli, "CONNECT_WAIT", 0.2):
            code, _, err = self.run_cli("list")
        self.assertEqual(code, 1)
        self.assertIn("galaxia actors: no agent service answers for this home", err)

    @socket_mode.in_process("the log's reads CoordinationBase fakes (data.gatherer_actors, ...)")
    def test_an_agent_service_of_before_is_asked_through_the_platform_of_before(self):
        """An agent service of AgentAPI 8 (before step 22.4b: during an update, before its restart) refuses the
        command's hello: the command asks the platform, as it did -- its answer the same."""
        from galaxia.utils import rpc
        code, mine, err = self.run_cli("list")
        self.assertEqual((code, err), (0, ""))
        older = rpc.Mismatch("the server serves agent_api 8.0, its client speaks 10.0", {"server": {"version": "8.0"}})
        with unittest.mock.patch.object(rpc, "Client", side_effect=older):
            code, out, err = self.run_cli("list")
        self.assertEqual((code, err, out), (0, "", mine))
        newer = rpc.Mismatch("the server serves agent_api 11.0, its client speaks 10.0", {"server": {"version": "11.0"}})
        with unittest.mock.patch.object(rpc, "Client", side_effect=newer):
            code, out, err = self.run_cli("list")
        self.assertEqual((code, err.strip()), (1, "galaxia actors: the server serves agent_api 11.0, its client speaks 10.0"))

    def test_a_sandbox_that_blocks_the_platform_is_named_with_the_way_around_it(self):
        import errno
        import socket
        import urllib.error
        refused = urllib.error.URLError(PermissionError(errno.EPERM, "Operation not permitted"))
        with unittest.mock.patch.object(cli.urllib.request, "urlopen", side_effect=refused):
            code, _, err = self.run_cli("folders")                     # (the list's folders: the platform's)
        self.assertEqual(code, 1)
        self.assertIn("a sandbox keeps this command from reaching the platform", err)
        self.assertIn('sandbox_permissions "require_escalated"', err)
        kept_out = PermissionError(errno.EPERM, "Operation not permitted")
        started = time.monotonic()
        with unittest.mock.patch.object(socket.socket, "connect", side_effect=kept_out):
            code, _, err = self.run_cli("list")                        # the agent service's: on the home's socket
        self.assertEqual(code, 1)
        self.assertIn("a sandbox keeps this command from reaching the agent service", err)
        self.assertIn('sandbox_permissions "require_escalated"', err)
        self.assertLess(time.monotonic() - started, cli.CONNECT_WAIT)   # said at once: no waiting for a restart

    def test_the_session_the_command_runs_in_is_found_by_its_harness_else_by_the_platform(self):
        self.assertEqual(cli.actor_id({"CODEX_THREAD_ID": "t", "GALAXIA_AGENT": "x"}), "t")
        self.assertEqual(cli.actor_id({"GALAXIA_AGENT": "x"}), "x")
        self.assertEqual(cli.actor_id({"GALAXIA_AGENT": "x"}, given="me"), "me")
        self.assertIsNone(cli.actor_id({}))


class AvatarTest(unittest.TestCase):
    def test_the_gatherer_agent_is_always_the_manager_and_no_one_else_is(self):
        import tempfile
        from application_layer.server import avatars
        from galaxia.core import home
        self.assertNotIn("roles/manager", avatars.pictures())                    # never given out at random
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.multiple(home, HOME=tmp, GALAXIA=tmp):
            got = avatars.assign({"gatherers": [{"name": "g", "agents": [
                {"channel": f"c{i}", "status": "idle", "created": i} for i in range(40)] + [
                {"channel": "boss", "status": "idle", "created": 99, "role": sessions.COORDINATOR}]}]})
        agents = {a["channel"]: a for a in got["gatherers"][0]["agents"]}
        self.assertEqual((agents["boss"]["avatar"], agents["boss"]["avatar_hue"], agents["boss"]["avatar_motion"]),
                         ("roles/manager", "blue", "nod"))
        self.assertIn(agents["boss"]["avatar_hello"], avatars.hello("roles/manager"))
        self.assertEqual(len(avatars.hello("roles/manager")), avatars.STYLES)
        self.assertNotIn("roles/manager", {a["avatar"] for c, a in agents.items() if c != "boss"})

    def test_its_badge_is_not_an_avatars_circle_and_comes_off_as_a_circle_does(self):
        from application_layer.server import avatars
        with open(avatars.path("roles/manager"), "rb") as fh:
            svg = fh.read()
        self.assertNotRegex(svg, avatars.CIRCLE)                                   # a hexagon, edged in gold
        self.assertRegex(svg, avatars.FRAME)
        self.assertNotIn(b"data-frame", avatars.bare(svg))                          # the owl alone, at work
        self.assertIn(b"<ellipse", avatars.bare(svg))


class RealGathererTest(unittest.TestCase):
    """The view and coordination on a real gatherer: its gatherer agent named by its role, the messages an actor
    sent, its latest turn."""

    def setUp(self):
        from test_platform import HomeBase
        self.home = HomeBase("setUp")
        self.home.setUp()
        self.addCleanup(self.home.tearDown)

    def row(self, sid, role=None):
        return {"session_id": sid, "gatherer": "g", "harness": "codex", "cwd": "/w", "permission_mode": "auto",
                "created_at": "2026-10-27T00:00:00+00:00", "turns": 1, "status": "stopped", "last_error": None, "kept": 0,
                "model": None, "started_as": None, "ended": 0, "role": role, "queued": [], "terminal": False,
                "answer": None, "typed": None, "fullscreen": False, "pid": None, "since": None}

    def test_a_coordinator_agent_is_named_after_its_group_and_the_others_as_they_were(self):
        given = view_home.Given(coordinator_names=scopes.names)     # each named after its scope, as the service wires it
        got = {a["channel"]: a for a in view_home.group_agents("g", [Listed(Agent.from_session(self.row(c, role)), Running())
                                                                     for c, role in (("c1", sessions.COORDINATOR),
                                                                                     ("new", None))], given)}
        self.assertEqual(set(got), {"c1", "c2", "new"})                           # one with no message yet too
        self.assertEqual((got["c1"]["role"], got["c1"]["name"]), (sessions.COORDINATOR, {"text": "g coordinator", "by": "platform"}))
        self.assertNotIn("role", got["c2"])

    def test_what_an_actor_sent_stays_out_of_its_transcript(self):
        from replies import insert
        insert(self.home.m, "g", {"channel": "c1"}, [{"type": "actor_message", "id": "actor_message:1",
                                                       "payload": {"kind": "send", "to": "c2", "to_name": "Docs", "text": "hi", "at": 1}}])
        self.assertNotIn("actor_message", [e["type"] for e in view_events.transcript("g", "c1").get("events", [])])

    def test_an_actor_s_latest_turn_is_read_from_its_events(self):
        from replies import insert
        user = lambda text: {"type": "user_message", "payload": {"role": "user", "content": [{"type": "text", "text": text}]}}  # noqa: E731
        call = {"type": "tool_call", "payload": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "w1", "name": "Write", "input": {"file_path": "/w/README.md", "content": "# Docs"}},
            {"type": "tool_use", "id": "w2", "name": "Write", "input": {"file_path": "/tmp/scratch.md", "content": "x"}}]}}
        said = {"type": "agent_message", "payload": {"role": "assistant", "content": [{"type": "text", "text": "Written."}]}}
        made = {"type": "model_call", "payload": {"kind": "turn", "harness": "claude"}}        # (its harness: Claude Code)
        insert(self.home.m, "g", {"channel": "c9"}, [made, user("hello"), said, user("write the docs"), call, said])
        got = REAL_LATEST("g", "c9", "/w")
        self.assertEqual((got.turns, got.asked, got.said, got.changed), (2, "write the docs", "Written.", ["/w/README.md"]))
        self.assertIsNone(got.now)
        self.assertEqual(REAL_LATEST("g", "nobody", "/w"), LatestTurn())


if __name__ == "__main__":
    unittest.main()
