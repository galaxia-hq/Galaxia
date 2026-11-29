"""An agent's pane as an app (DESIGN.md, "Apps: plan" G, step 1): the system tier's calls behind `chat`
(definition.SYSTEM) -- what the page's own pane reads and does, of any agent of the home -- each answered by what
answers the page's route, refused to any app not first party (shipped with Galaxia; a test's: its folder in one
GALAXIA_FIRST_PARTY_APPS names) whatever it asks, and to one that does not ask `chat`; kept out of the public contract
(its schema, recorded per version; calls.py; galaxia.d.ts). Through FakeGalaxia, and through a real platform on a test home, as a panel calls
them (and a backend): the view stream and its versions, the terminal stream's bytes and its start over from all that
is kept, Chat's send and Esc, the reads, the agent renamed, closed, reopened and discarded, the group's model run over
picked history and what it made saved where a harness reads it."""
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from application_layer.server.app_backend import AppError, Instance  # noqa: E402
from application_layer.server.apps import calls, capabilities  # noqa: E402
from application_layer.testing import Platform, HomeBase, Panel, until, write_app  # noqa: E402
from galaxia_app import calls as public_calls  # noqa: E402
from galaxia_app import system  # noqa: E402
from galaxia_interface import capabilities as rules  # noqa: E402
from galaxia_interface import definition  # noqa: E402
from galaxia_interface.errors import Refused  # noqa: E402
from galaxia_interface.manifest import load, parse  # noqa: E402
from galaxia_app.testing import FakeGalaxia  # noqa: E402
from home_kit.home import db_path  # noqa: E402

PANE = [c for c in definition.SYSTEM.values() if c.capability == "chat"    # an agent's pane (the shell's apps':
        and c.where != definition.PANEL]                                  # test_galaxia_shell.py), served by the
OWN = [c for c in PANE if c.name not in definition.CALLS]        # platform; those of the system tier alone (not
                                                                 # named as a public call)
#: An agent pane's calls of the page around it (its app's manifest's [panel] slot "agent"), answered by the page.
PAGE_ANSWERS = [c for c in definition.SYSTEM.values() if c.capability == "chat" and c.where == definition.PANEL]
SAMPLE = {"string": "x", "boolean": True, "integer": 1, "number": 1.0, "object": {}, "array": [], "bytes": b"x"}

TOML = """
name = "{name}"
label = "{label}"
version = "1"
galaxia = "1.3"
instances = "many"
[backend]
command = ["python", "backend.py"]
[panel]
entry = "panel/index.html"
[[tools]]
name = "detail"
description = "An agent's detail, read by the backend."
input_schema = {{ type = "object", properties = {{ channel = {{ type = "string" }} }}, required = ["channel"] }}
[[tools]]
name = "events"
description = "An agent's newest user message, read by the backend bound to no instance."
input_schema = {{ type = "object", properties = {{ channel = {{ type = "string" }} }}, required = ["channel"] }}
[capabilities]
{caps}
"""

BACKEND = '''
from galaxia_app import connect, system


def setup(galaxia):
    @galaxia.tools.handle("detail")
    def detail(here, args, caller):
        return system.at(here).agents.detail(args["channel"])

    @galaxia.tools.handle("events")
    def events(here, args, caller):
        return system.of(galaxia).agents.events(args["channel"], group="g", types=["user_message"], turns=1)


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
'''


def _setup(galaxia):
    scope = {"__name__": "pane_backend"}
    exec(compile(BACKEND.split("if __name__")[0], "pane-backend", "exec"), scope)
    scope["setup"](galaxia)


def required(c: definition.Call) -> dict:
    return {p.rstrip("?"): SAMPLE[t] for p, t in c.params.items() if not p.endswith("?")}


def app(root: str, name: str, caps: str = "chat = true") -> str:
    return write_app(root, name, TOML.format(name=name, label=name.capitalize(), caps=caps), BACKEND)


class DefinitionTest(unittest.TestCase):
    def test_the_pane_s_calls_are_the_system_tier_s_both_sides_behind_chat(self):
        self.assertLessEqual({"agents.view", "agents.terminal", "agents.type", "agents.resize", "agents.upload",
                              "agents.files", "agents.turns", "agents.file_changes", "agents.image", "agents.history",
                              "agents.context", "agents.detail", "agents.rename", "agents.close", "agents.reopen",
                              "agents.discard", "history.outline", "history.event", "history.search",
                              "history.build", "history.export", "history.complete", "history.job", "history.stop",
                              "history.save"}, {c.name for c in OWN})
        for c in PANE:
            with self.subTest(c.name):
                self.assertEqual((c.where, c.capability), (definition.BOTH, "chat"))
        self.assertTrue(definition.SYSTEM["agents.view"].stream and definition.SYSTEM["agents.terminal"].stream)
        self.assertEqual([p for p in definition.SYSTEM["agents.send"].params if p.endswith("?")],
                         ["cid?", "cols?", "rows?", "fullscreen?", "group?"])
        self.assertEqual(definition.SYSTEM_CAPABILITIES[0], "chat")             # the first (the shell's after it)
        self.assertEqual(definition.call("agents.send").params, {"channel": "string", "text": "string"})
        self.assertIs(definition.call("agents.send", system=True), definition.SYSTEM["agents.send"])

    def test_an_agent_pane_s_calls_of_the_page_are_the_page_s_alone(self):
        """The agent slot's (Chat's): its pane told it (ui.pane), its view kept (ui.set_view), its agent's turn opened
        before ag stored it (ui.set_opened), every group's actors (ui.all_actors), the theme with how an actor at work is
        drawn (ui.theme, named as the public one), its moves (ui.move) -- answered by the page, never over a panel's
        connection; refused to an app not first party."""
        from application_layer.server.api import panel_socket
        self.assertEqual({c.name for c in PAGE_ANSWERS},
                         {"ui.pane", "ui.set_view", "ui.set_opened", "ui.all_actors", "ui.theme", "ui.move"})
        for c in PAGE_ANSWERS:
            with self.subTest(c.name):
                self.assertNotIn(c.name, panel_socket.served(("chat",)))
        self.assertEqual(definition.SYSTEM["ui.theme"].params, definition.CALLS["ui.theme"].params)

    def test_the_public_contract_has_none_of_it(self):
        """Not in the public calls nor any recorded version of the public schema -- the system tier's alone named
        nowhere, a public call it extends recorded as it was -- nor in calls.py or the kit's galaxia.d.ts."""
        import glob
        own = {c.name for c in OWN}
        self.assertEqual(own & set(definition.CALLS), set())
        self.assertEqual(own & set(definition.schema()["calls"]), set())
        self.assertNotIn("chat", json.dumps({n: c["capability"] for n, c in definition.schema()["calls"].items()}))
        for path in glob.glob(os.path.join(ROOT, "tests", "galaxia_schema", "*.json")):
            with open(path) as fh:
                recorded = json.load(fh)
            with self.subTest(os.path.basename(path)):
                self.assertEqual(own & set(recorded["calls"]), set())
                self.assertEqual(recorded["calls"]["agents.send"]["params"]["required"], ["channel", "text"])
                self.assertEqual(list(recorded["calls"]["agents.send"]["params"]["properties"]), ["channel", "text"])
                self.assertNotIn('"capability": "chat"', json.dumps(recorded))
        with open(os.path.join(ROOT, "tests", "galaxia_schema", "1.3.json")) as fh, \
                open(os.path.join(ROOT, "tests", "galaxia_schema", "1.2.json")) as before:
            added = set(json.load(fh)["calls"]) - set(json.load(before)["calls"])
        self.assertIn("instances.close", added)                  # 1.3's public addition of this work
        self.assertEqual(added & own, set())                     # and none of the system tier's, whatever else 1.3 adds
        self.assertEqual(set(definition.system_schema()["calls"]), set(definition.SYSTEM))
        self.assertFalse(hasattr(public_calls.HereAgents, "view"))
        self.assertTrue(callable(system.SystemAgents.view) and callable(system.SystemHistory.complete))
        js = os.path.join(ROOT, "frontend", "packages", "kit")              # the panel kit's declarations
        with open(os.path.join(js, "galaxia.d.ts")) as fh:
            public_dts = fh.read()
        with open(os.path.join(js, "galaxia-system.d.ts")) as fh:
            system_dts = fh.read()
        for name in ("terminal(", "upload(", "complete(", "readonly history", "readonly system"):
            self.assertNotIn(name, public_dts)
            if name != "readonly system":
                self.assertIn(name, system_dts)

    def test_served_both_ways_in_to_galaxia_s_own_apps_alone(self):
        from application_layer.server.api import panel_socket
        for c in OWN:
            self.assertIn(c.name, calls.served(("chat",)))
            self.assertIn(c.name, panel_socket.served(("chat",)))
            self.assertNotIn(c.name, calls.served())
            self.assertNotIn(c.name, panel_socket.served())


class StubHost:
    def __init__(self, m):
        self.m = m
        self.inst = Instance("0123456789abcdef", m.name, "g")

    def hosted(self, name):
        return type("Hosted", (), {"manifest": self.m})()

    def agents_of(self, instance):
        return ["c-attached"]


class CheckTest(unittest.TestCase):
    """The one check (galaxia_interface's capabilities.py), as the platform makes it (apps/capabilities.py)."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        first = os.path.join(self.root, "first")
        self.env = mock.patch.dict(os.environ, {rules.FIRST_PARTY_ENV: first})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.pane = load(app(first, "pane"))                                   # first party, asking chat
        self.elsewhere = load(app(os.path.join(self.root, "path"), "pane"))  # asking chat, not first party
        self.plain = load(app(first, "plain", "message_agents = true\ntranscript = true"))

    def check(self, m, call, args, side="backend"):
        host = StubHost(m)
        capabilities.check(host, m.name, host.inst, call, args, side)

    def refused(self, m, call, args, said, side="backend"):
        with self.assertRaises(AppError) as ctx:
            self.check(m, call, args, side)
        self.assertEqual(ctx.exception.status, 403, call)
        self.assertIn(said, str(ctx.exception), call)

    def test_every_system_call_refused_to_an_app_not_first_party_whatever_it_asks(self):
        every = parse({"name": "pane", "label": "Pane", "capabilities": {
            k: (["tool_call"] if k == "reads" else True) for k in ("reads", "message_agents", "message_actors",
                                                                   "actors", "transcript", "notify", "docs", "chat")}})
        for c in OWN:
            for side in ("backend", "panel"):
                with self.subTest(call=c.name, side=side):
                    self.check(self.pane, c.name, required(c), side)
                    self.refused(self.plain, c.name, required(c), "capabilities.chat", side)
                    self.refused(self.elsewhere, c.name, required(c), "only an app that comes with Galaxia", side)
                    self.refused(every, c.name, required(c), "only an app that comes with Galaxia", side)

    def test_with_chat_any_agent_of_the_home(self):
        for call, args in (("agents.send", {"channel": "c-other", "text": "hi"}),
                           ("agents.answer", {"channel": "c-other", "call": "q", "choice": {}}),
                           ("agents.interrupt", {"channel": "c-other"}),
                           ("agents.state", {"channel": "c-other"}),
                           ("agents.transcript", {"channel": "c-other"})):
            with self.subTest(call):
                self.check(self.pane, call, args)                                  # no other capability asked
                with self.assertRaises(AppError):
                    self.check(self.plain, call, args)                             # not attached: refused, as before
                with self.assertRaises(AppError):
                    self.check(self.elsewhere, call, args)

    def test_chat_s_own_arguments_need_it(self):
        for call, args in (("agents.send", {"channel": "c-attached", "text": "hi", "cid": "k1"}),
                           ("agents.send", {"channel": "c-attached", "text": "hi", "cols": 80}),
                           ("agents.send", {"channel": "c-attached", "text": "hi", "group": "other"}),
                           ("agents.transcript", {"channel": "c-attached", "group": "other"})):
            with self.subTest(args=args):
                self.check(self.pane, call, args)
                self.refused(self.plain, call, args, "capabilities.chat")          # its own arguments: refused
                self.refused(self.elsewhere, call, args, "only an app that comes with Galaxia")
        self.check(self.plain, "agents.send", {"channel": "c-attached", "text": "hi"})     # the public one, as before
        self.check(self.plain, "agents.transcript", {"channel": "c-attached", "after": 9})

    def test_the_rules_alone_raise_refused(self):
        with self.assertRaises(Refused):
            rules.check(self.elsewhere, "agents.view", {"channel": "c"}, first_party=False)
        rules.check(self.elsewhere, "agents.view", {"channel": "c"}, first_party=True)   # (the caller says which)
        self.assertFalse(rules.first_party(parse({"name": "pane", "capabilities": {"chat": True}})))


class FakeTest(unittest.TestCase):
    """FakeGalaxia answers each pane call of a first party app, and refuses them to one that is not."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        first = os.path.join(self.root, "first")
        env = mock.patch.dict(os.environ, {rules.FIRST_PARTY_ENV: first})
        env.start()
        self.addCleanup(env.stop)
        self.fake = FakeGalaxia(_setup, folder=app(first, "pane"))
        self.addCleanup(self.fake.close)
        self.inst = self.fake.open(folder=self.root)
        self.here = self.fake.galaxia.at(self.inst)

    def test_the_view_as_it_changes(self):
        self.fake.set_view("c9", {"turns": [], "version": [1]}, {"calls": []})
        self.assertTrue(self.fake.galaxia.has("agents.view"))                       # served to it (its hello)
        pane = system.at(self.here)
        stream = pane.agents.view("c9", detail=True)
        got = [stream.get(5), stream.get(5)]
        self.assertIn({"chat": {"turns": [], "version": [1]}}, got)
        self.assertIn({"detail": {"calls": []}}, got)
        self.fake.set_view("c9", {"turns": [1], "version": [2]})
        self.assertEqual(stream.get(5), {"chat": {"turns": [1], "version": [2]}})
        stream.close()
        again = pane.agents.view("c9")
        self.assertEqual(again.get(5), {"chat": {"turns": [1], "version": [2]}})     # subscribed again: all of it
        again.close()

    def test_the_terminal_its_bytes_and_its_end(self):
        self.fake.set_terminal("c9", b"\x1b[2Jready")
        pane = system.at(self.here)
        stream = pane.agents.terminal("c9", 80, 24)
        self.assertEqual(stream.get(5), {"data": b"\x1b[2Jready", "at": 9, "reset": True})
        self.fake.print_to("c9", b"\xff more")
        self.assertEqual(stream.get(5), {"data": b"\xff more", "at": 15, "reset": False})
        pane.agents.type("c9", b"\x1b[A")
        pane.agents.resize("c9", 90, 20)
        self.assertEqual(self.fake.typed, [("c9", b"\x1b[A")])
        self.assertEqual(self.fake.resized[-1], ("c9", 90, 20))
        self.fake.exit_terminal("c9", 3)
        self.assertEqual(stream.get(5), {"exit": 3})
        none = pane.agents.terminal("c8", 80, 24)
        self.assertEqual(none.get(5), {"exit": None, "none": True})

    def test_send_upload_and_the_rest(self):
        pane = system.at(self.here)
        self.assertEqual(pane.agents.send("c9", "hi", cid="k1"), {"channel": "c9", "queued": False,
                                                                   "terminal": False})
        self.assertEqual(self.fake.sent, [("c9", "hi")])
        self.assertEqual(self.fake.calls[-1], ("agents.send", {"channel": "c9", "text": "hi", "cid": "k1",
                                                               "instance": self.inst.id}))
        path = pane.agents.upload(b"\x89PNG", type="image/png")["path"]
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), b"\x89PNG")
        self.fake.answers["history.save"] = lambda args: {"plan": args["kind"]}
        self.assertEqual(pane.history.save("agents", {"output": "x"}, "user"), {"plan": "agents"})
        self.assertEqual(pane.agents.files("c9"), {})
        self.assertIsNone(pane.agents.close("c9"))

    def test_an_app_not_first_party_is_refused(self):
        other = FakeGalaxia(_setup, folder=app(os.path.join(self.root, "path"), "pane"))
        self.addCleanup(other.close)
        here = other.galaxia.at(other.open(folder=self.root))
        self.assertFalse(other.galaxia.has("agents.view"))                          # not served to it
        with self.assertRaisesRegex(Refused, "only an app that comes with Galaxia"):
            system.at(here).agents.detail("c9")
        with self.assertRaisesRegex(Refused, "only an app that comes with Galaxia"):
            system.at(here).agents.send("c9", "hi", cid="k1")


class PlatformTest(HomeBase):
    """A platform on a test home (group g: c1 on Codex, c2 on Claude Code), the fake ag of the sessions' tests run for
    an agent's terminal; the pane app first party, a copy elsewhere not, and one that does not ask `chat`."""

    def setUp(self):
        super().setUp()
        from test_platform_sessions import FAKE_AG
        fake = os.path.join(self.tmp.name, "fake_ag.py")
        with open(fake, "w") as fh:                       # (a name's event, what Chat sent: the agent layer's own
            fh.write(FAKE_AG)                             # writes, with ag's code, no `ag home insert`)
        first = os.path.join(self.tmp.name, "first")
        env = mock.patch.dict(os.environ, {
            "AG_COMMAND": f"{sys.executable} {fake}", "FAKE_AG_LOG": os.path.join(self.tmp.name, "fake.log"),
            "FAKE_AG_DELAY": "0", "CLAUDE_CONFIG_DIR": os.path.join(self.tmp.name, "claude"),
            rules.FIRST_PARTY_ENV: first})
        env.start()
        self.addCleanup(env.stop)
        self.work = tempfile.mkdtemp(dir=self.tmp.name)
        folders = [app(first, "pane"), app(os.path.join(self.tmp.name, "path"), "notpane"),
                   app(first, "plainpane", "notify = true")]          # first party, not asking chat
        self.d = Platform(apps=folders, live_updates=True).within(self)
        self.inst = self.d.open("pane", "g", self.work)
        self.p = Panel(self.d, "pane", self.inst, timeout=20)
        self.addCleanup(self.p.close)

    def value(self, call, args=None):
        got = self.p.call(call, args or {})
        self.assertNotIn("error", got, f"{call}: {got}")
        return got.get("value")

    def error(self, call, args, p=None):
        got = (p or self.p).call(call, args)
        self.assertIn("error", got, f"{call}: {got}")
        return got

    def stream(self, call, args):
        got = self.p.call(call, args)
        self.assertIn("stream", got, f"{call}: {got}")
        return got["stream"]

    def item(self, sid, test=lambda item: True, timeout=20.0):
        """The stream's next item `test` takes, those before it passed over."""
        end = time.time() + timeout
        while time.time() < end:
            got = self.p.item(sid)
            if test(got):
                return got
        self.fail(f"stream {sid}: no such item")

    def cancel(self, sid):
        self.p.say({"cancel": sid})

    def page_chat(self, channel):
        """What Chat shows of the agent as the page's stream sends it now (/api/stream: its `chat`, read as it opens)."""
        with self.d.stream(f"/api/stream?gatherer=g&channel={channel}") as s:
            return s.next("chat")[1]

    def kept_sends(self, channel):
        """The ids of the sends from Chat the group's log keeps for the agent (its `chat_sent` events)."""
        return [p.get("cid") for p in self.kept(channel, "chat_sent")]

    def kept_states(self, channel):
        """The statuses the group's log keeps for the agent's session, as the runtime's facts say them (its
        `session_state` events: agent_layer/runtime/facts.py, written by a thread of their own)."""
        return [p.get("status") for p in self.kept(channel, "session_state")]

    def kept(self, channel, kind):
        """The payloads of the agent's events of type `kind` the group's log keeps, in order."""
        conn = sqlite3.connect(db_path("g"))
        try:
            return [json.loads(p) for (p,) in conn.execute(
                "SELECT e.payload_json FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
                "WHERE t.name = ? AND e.p_channel = ? ORDER BY e.row_id", (kind, channel))]
        except sqlite3.OperationalError:
            return []
        finally:
            conn.close()

    def session(self, channel):
        """The session the platform started, as /api/sessions lists it."""
        return next(s for s in self.d.get("/api/sessions") if s["session_id"] == channel)

    def started(self, harness="claude"):
        """A new agent of group g started from the platform (the fake ag runs as its harness): its channel."""
        return self.d.post("/api/sessions", {"gatherer": "g", "cwd": self.work, "harness": harness})["session_id"]

    def terminal_text(self, sid, wanted, seen):
        """What the terminal stream `sid` prints, read until it holds `wanted` (`seen`: a list it is added to)."""
        def holds(item):
            if "data" in item:
                seen.append(item["data"])
            return wanted.encode() in b"".join(seen)
        self.item(sid, holds)
        return b"".join(seen).decode("utf-8", "replace")

    # -- Chat

    def test_the_view_of_any_agent_is_the_page_s(self):
        self.assertIn("agents.view", self.p.hello["hello"]["calls"])                  # served to Galaxia's own app
        sid = self.stream("agents.view", {"channel": "c2", "detail": True})
        seen = {}
        while True:                          # (one changed between the two reads, a record of the panel's: told next)
            seen.update(self.p.item(sid))
            page = self.page_chat("c2")
            if "detail" in seen and seen.get("chat", {}).get("version") == page["version"]:
                break
        first = seen["chat"]
        self.assertEqual(json.dumps(first["turns"]), json.dumps(page["turns"]))     # the page's stream's, the same
        self.assertTrue(first["turns"])                                              # c2's conversation, not attached
        self.assertEqual(self.d.agents_of(self.inst), [])
        self.assertEqual(sorted(seen["detail"]), sorted(self.d.get("/api/agent?gatherer=g&channel=c2")))
        self.cancel(sid)

    def test_the_detail_alone_for_the_details_view(self):
        sid = self.stream("agents.view", {"channel": "c2", "detail": True, "chat": False})
        first = self.item(sid)
        self.assertEqual(list(first), ["detail"])                                   # what Chat shows not read for it
        self.assertEqual(sorted(first["detail"]), sorted(self.d.get("/api/agent?gatherer=g&channel=c2")))
        self.cancel(sid)
        self.assertEqual(self.error("agents.view", {"channel": "c2", "chat": False})["error"], "invalid")  # nothing
        listed = self.stream("agents.view", {"channel": "c2", "chat": False, "actor": True})     # the agent listed alone
        self.assertEqual(sorted(self.item(listed)) + sorted(self.item(listed)), ["actor", "harnesses"])
        self.cancel(listed)

    def test_the_view_tells_each_change_by_its_version_and_chat_s_send(self):
        agent = self.started()
        sid = self.stream("agents.view", {"channel": agent})
        first = self.item(sid, lambda i: "chat" in i)["chat"]
        sent = self.value("agents.send", {"channel": agent, "text": "one more thing", "cid": "k-1", "cols": 100,
                                          "rows": 30})
        self.assertEqual((sent["channel"], sent["terminal"]), (agent, True))         # a terminal it opened
        now = self.item(sid, lambda i: "chat" in i and i["chat"]["version"] != first["version"])["chat"]
        self.assertEqual(((now.get("opening") or {}).get("cid"), now["current"]["state"]), ("k-1", "opening"))
        self.assertTrue(until(lambda: self.kept_sends(agent) == ["k-1"]         # what a send writes: its chat_sent, and
                              and "terminal" in self.kept_states(agent)))       # the runtime's fact of its terminal
        settled = self.page_chat(agent)["version"]
        if now["version"] != settled:                                           # (kept after the view had the send)
            now = self.item(sid, lambda i: "chat" in i and i["chat"]["version"] == settled)["chat"]
        self.assertEqual(now["version"], self.page_chat(agent)["version"])
        self.cancel(sid)
        again = self.stream("agents.view", {"channel": agent})                        # subscribed again: all of it
        self.assertEqual(self.item(again, lambda i: "chat" in i)["chat"]["version"], now["version"])
        self.cancel(again)

    def test_the_view_lists_the_agent_as_the_home_does_as_it_changes(self):
        sid = self.stream("agents.view", {"channel": "c2", "actor": True})
        seen = {}
        while not {"chat", "actor", "harnesses"} <= set(seen):
            seen.update(self.p.item(sid))
        home = self.d.get("/api/home")                                                # the page's, the same read
        listed = next(a for g in home["gatherers"] if g["name"] == "g" for a in g["agents"] if a["channel"] == "c2")
        for field in ("channel", "harness", "cwd", "avatar", "session", "asking", "taken_back"):
            self.assertEqual(seen["actor"].get(field), listed.get(field), field)
        self.assertEqual(seen["harnesses"], {"info": home["harness_info"], "default": home["harness_default"],
                                             "terminals": home["terminals"]})
        self.assertIn("claude", seen["harnesses"]["info"])
        self.cancel(sid)
        agent = self.started("codex")                                                # one started from the platform
        sid = self.stream("agents.view", {"channel": agent, "actor": True})
        first = self.item(sid, lambda i: "actor" in i)["actor"]
        self.assertEqual((first["channel"], first["session"]["session_id"], first["session"]["terminal"]),
                         (agent, agent, False))
        self.value("agents.reopen", {"channel": agent, "cols": 80, "rows": 24})      # the home changed: told
        self.item(sid, lambda i: ((i.get("actor") or {}).get("session") or {}).get("terminal") is True)
        self.cancel(sid)
        none = self.stream("agents.view", {"channel": "nope", "group": "g", "actor": True})
        self.assertIsNone(self.item(none, lambda i: "actor" in i)["actor"])           # the home lists no such agent
        self.cancel(none)
        plain = self.stream("agents.view", {"channel": "c2"})                          # not asked: none
        self.assertEqual(set(self.item(plain, lambda i: True)), {"chat"})
        self.cancel(plain)

    def test_the_view_lists_the_agent_before_its_conversation(self):
        # what says it can be messaged (Chat's message box) first: never held behind the read of its conversation, the
        # slow one of a session's first reads on a big home
        agent = self.started()
        sid = self.stream("agents.view", {"channel": agent, "actor": True, "detail": True})
        firsts = [list(self.item(sid)) for _ in range(4)]
        self.assertEqual(firsts[:2], [["actor"], ["harnesses"]])
        self.assertEqual(sorted(k for f in firsts[2:] for k in f), ["chat", "detail"])
        self.cancel(sid)

    # -- its events, and what is its own beside them (step 11b: what Chat's backend makes its view of)

    def test_its_events_a_page_a_body_whole_and_as_they_are_stored(self):
        page = self.value("agents.events", {"channel": "c2", "turns": 1, "preview": 40, "reads_after": -1})
        self.assertTrue(page["events"])
        self.assertEqual({e["agent"] for e in page["events"]}, {"c2"})
        self.assertEqual(page["next"], page["newest"])
        whole = self.value("agents.events", {"channel": "c2", "after": page["first"] - 1, "preview": 0,
                                             "stored": True})
        self.assertEqual([e["row"] for e in whole["events"]], [e["row"] for e in page["events"]])
        event, cut = next((e, k) for e in page["events"] for k in e["cut"])
        got = self.value("agents.event_body", {"channel": "c2", "row": event["row"], "path": cut["path"]})
        value = next(e for e in whole["events"] if e["row"] == event["row"])
        for step in cut["path"]:
            value = value[step]
        self.assertEqual(got, {"value": value})
        self.assertEqual(self.error("agents.event_body", {"channel": "c2", "row": event["row"],
                                                          "path": ["parts", 999]})["error"], "not_found")
        some = self.value("agents.events", {"channel": "c2", "types": ["user_message"], "limit": 1})
        self.assertEqual(([e["type"] for e in some["events"]], some["more"]), (["user_message"], True))
        agent = self.started()                                                       # its events as they come
        sid = self.stream("agents.watch_events", {"channel": agent, "reads_after": 0})
        first = self.item(sid, lambda i: "page" in i)["page"]
        self.value("agents.send", {"channel": agent, "text": "the events, please", "cid": "e-1"})
        seen = list(first["events"])
        while not any(e["type"] == "chat_sent" for e in seen):
            later = self.item(sid, lambda i: "page" in i)["page"]
            self.assertGreaterEqual(later["first"], first["next"] + 1)               # read on from the cursor
            seen += later["events"]
            first = later
        sent = next(e for e in seen if e["type"] == "chat_sent")
        self.assertEqual((sent["agent"], sent["payload"]["cid"]), (agent, "e-1"))
        rows = [e["row"] for e in seen]
        self.assertEqual(rows, sorted(set(rows)))                                  # each once, in order
        self.cancel(sid)

    def test_its_own_now_is_what_the_home_lists(self):
        from agent_layer.api.types import AgentNow

        def listed(channel):
            home = self.d.get("/api/home")
            record = next((a for g in home["gatherers"] if g["name"] == "g" for a in g["agents"]
                           if a["channel"] == channel), None)
            return AgentNow.from_record("g", record).to_dict() if record is not None else None
        sid = self.stream("agents.now", {"channel": "c2"})
        now = self.item(sid, lambda i: "now" in i)["now"]
        self.assertEqual(now, listed("c2"))
        self.assertEqual((now["agent"], now["group"], now["code"]), ("c2", "g", now["status"]))
        self.cancel(sid)
        agent = self.started("codex")
        sid = self.stream("agents.now", {"channel": agent})
        self.assertEqual(self.item(sid, lambda i: "now" in i)["now"]["terminal"]["open"], False)
        self.value("agents.reopen", {"channel": agent, "cols": 80, "rows": 24})      # the home changed: told
        opened = self.item(sid, lambda i: (i.get("now") or {}).get("terminal", {}).get("open") is True)["now"]
        self.assertEqual(opened["agent"], agent)
        self.assertTrue(until(lambda: listed(agent)["terminal"]["open"]))
        settled = listed(agent)                                                      # as the home lists it, settled
        if opened != settled:
            self.assertEqual(self.item(sid, lambda i: i.get("now") == settled)["now"], settled)
        self.cancel(sid)
        none = self.stream("agents.now", {"channel": "nope", "group": "g"})
        self.assertIsNone(self.item(none, lambda i: "now" in i)["now"])              # the home lists no such agent
        self.cancel(none)

    def test_the_terminal_its_bytes_resize_keys_and_esc_and_its_start_over(self):
        agent = self.started()
        sid = self.stream("agents.terminal", {"channel": agent, "cols": 80, "rows": 24, "open": True})
        seen = []
        text = self.terminal_text(sid, "fake terminal 80x24", seen)
        self.assertIn("tty=True", text)
        self.value("agents.type", {"channel": agent, "data": "é".encode()})
        self.terminal_text(sid, "[got é]", seen)
        self.value("agents.resize", {"channel": agent, "cols": 90, "rows": 20})
        self.terminal_text(sid, "[resized 90x20]", seen)
        got = self.error("agents.interrupt", {"channel": agent})                      # idle: Esc stops nothing
        self.assertEqual(got["error"], "refused")
        self.assertIn("not at work", got["message"])
        self.cancel(sid)
        again = self.stream("agents.terminal", {"channel": agent, "cols": 90, "rows": 20})   # the one open: followed
        kept = self.item(again, lambda i: "data" in i)
        self.assertTrue(kept["reset"])                                               # from all that is kept
        self.assertIn(b"[got \xc3\xa9]", kept["data"])
        self.assertIsInstance(kept["at"], int)
        self.value("agents.type", {"channel": agent, "data": b"\x04"})                # the fake ag ends on Ctrl+D
        self.assertEqual(self.item(again, lambda i: "exit" in i), {"exit": 0})
        self.assertTrue(until(lambda: not self.session(agent)["terminal"]))           # its terminal gone
        gone = self.stream("agents.terminal", {"channel": agent, "cols": 90, "rows": 20})
        self.assertEqual(self.item(gone), {"exit": None, "none": True})

    def test_esc_stops_a_turn_a_message_opened_as_chat_s_does_harness_by_harness(self):
        for harness in ("claude", "codex"):
            channel = self.started(harness)
            with self.subTest(harness):
                sid = self.stream("agents.terminal", {"channel": channel, "cols": 80, "rows": 24, "open": True})
                seen = []
                self.terminal_text(sid, "fake terminal", seen)
                self.value("agents.send", {"channel": channel, "text": "do the thing", "cid": f"k-{channel}"})
                self.assertTrue(until(lambda: self.page_chat(channel)["current"]["state"] == "opening"))
                self.assertIsNone(self.value("agents.interrupt", {"channel": channel}))
                self.terminal_text(sid, "[got ESC]", seen)                            # Esc, as Chat's is typed
                self.cancel(sid)

    def test_esc_refused_with_no_terminal_of_the_platform_s(self):
        got = self.error("agents.interrupt", {"channel": "c1"})                      # not started here
        self.assertEqual(got["error"], "not_found")

    def test_its_reads_are_the_page_s_routes(self):
        g = "g"
        for call, args, route in (
                ("agents.files", {"channel": "c2"}, f"/api/files?gatherer={g}&channel=c2"),
                ("agents.history", {"channel": "c2", "first": 1}, f"/api/history?gatherer={g}&channel=c2&from=1"),
                ("agents.transcript", {"channel": "c2", "after": 2}, f"/api/transcript?gatherer={g}&channel=c2&after=2"),
                ("history.outline", {"channel": "c2"}, f"/api/outline?gatherer={g}&channel=c2"),
                ("history.event", {"row": 2}, f"/api/event?gatherer={g}&row_id=2"),
                ("history.search", {"q": "the"}, f"/api/search?gatherer={g}&q=the"),
                ("agents.file_changes", {"channel": "c2", "path": "x.py", "since": 0},
                 f"/api/files/changes?gatherer={g}&channel=c2&path=x.py&since=0")):
            with self.subTest(call):
                self.assertEqual(self.value(call, args), self.d.get(route))
        latest = self.value("agents.files", {"channel": "c2"})          # its latest turns: a short one's, all
        some = self.value("agents.turns", {"channel": "c2", "start": 0, "stop": 1})
        self.assertEqual((some["turns_from"], some["turns_count"]), (0, latest["turns_count"]))
        self.assertEqual([t["text"] for t in some["turns"]], [t["text"] for t in latest["turns"][:1]])
        detail = self.value("agents.detail", {"channel": "c1"})
        self.assertEqual(sorted(detail), sorted(self.d.get(f"/api/agent?gatherer={g}&channel=c1")))
        reads = [r for r in (detail.get("reads") or detail.get("calls") or []) if isinstance(r, dict)
                 and r.get("read_id")]
        if reads:
            rid = reads[0]["read_id"]
            self.assertEqual(self.value("agents.context", {"read": rid}),
                             self.d.get(f"/api/context?gatherer={g}&read_id={rid}"))
        exported = self.value("history.export", {"rows": [[1, 3]]})
        self.assertEqual(exported["text"], self.d.post("/api/history/export", {"gatherer": g, "rows": [[1, 3]]})["text"])
        self.assertEqual(self.error("history.export", {"rows": [1], "format": "pdf"})["error"], "invalid")
        self.assertEqual(self.error("agents.image", {"row": 1, "call": "nope"})["error"], "not_found")

    def test_a_pasted_file_kept_for_its_agent(self):
        path = self.value("agents.upload", {"data": b"\x89PNG\r\n", "name": "shot.png"})["path"]
        self.assertTrue(path.startswith(os.path.join(self.home, "uploads")) and path.endswith(".png"))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), b"\x89PNG\r\n")
        self.assertEqual(self.error("agents.upload", {"data": b"x", "type": "text/plain"})["error"], "invalid")

    def test_renamed_closed_reopened_and_discarded(self):
        named = self.value("agents.rename", {"channel": "c2", "name": " Parser\n fixes "})   # any agent of the home
        self.assertEqual(named["name"], "Parser fixes")
        agent = self.started("codex")
        self.assertIsNone(self.value("agents.reopen", {"channel": agent, "cols": 80, "rows": 24}))
        self.assertTrue(until(lambda: self.session(agent)["terminal"]))
        self.assertIsNone(self.value("agents.close", {"channel": agent}))
        self.assertTrue(until(lambda: not self.session(agent)["terminal"]))
        made = self.started()
        self.assertIsNone(self.value("agents.discard", {"channel": made}))
        self.assertNotIn(made, [s["session_id"] for s in self.d.get("/api/sessions")])
        self.assertEqual(self.error("agents.discard", {"channel": "c1"})["error"], "not_found")  # not started here

    def test_the_group_s_model_over_picked_history_and_what_it_made_saved(self):
        job = self.value("history.complete", {"rows": [[1, 4]], "instruction": "Summarize.", "request": "Briefly.",
                                              "purpose": "chat-summary"})
        self.assertTrue(job["id"] and job["running"])
        self.assertEqual(job["rows"], [[1, 4]])
        done = self.value("history.job", {"job": job["id"], "wait": 30})
        self.assertFalse(done["running"])                                       # (the fake ag has no model: an error)
        self.assertIsNone(self.value("history.stop", {"job": job["id"]}))
        got = self.error("history.complete", {"rows": [[1, 10_000_000]], "instruction": "Summarize."})
        self.assertEqual(got["error"], "refused")                    # the agent layer's refusal, with its reason (too
        self.assertIn("events at once", got["message"])               # much history for a call: test_local_api_history)
        made = {"output": "## Commands\n- Run `make test`."}
        plan = self.value("history.save", {"kind": "agents", "made": made, "target": "dir", "directory": self.work})
        self.assertEqual([(os.path.basename(f["path"]), f["action"]) for f in plan["files"]], [("AGENTS.md", "create")])
        self.assertFalse(os.path.exists(os.path.join(self.work, "AGENTS.md")))       # the plan alone
        saved = self.value("history.save", {"kind": "agents", "made": made, "target": "dir", "directory": self.work,
                                            "version": plan["version"]})
        self.assertEqual(saved["saved"], [os.path.join(os.path.realpath(self.work), "AGENTS.md")])
        with open(saved["saved"][0]) as fh:
            self.assertIn("make test", fh.read())
        got = self.error("history.save", {"kind": "agents", "made": made, "target": "dir", "directory": self.work,
                                          "version": plan["version"]})                # it changed since that plan
        self.assertIn("changed since", got["message"])

    def test_its_backend_makes_them_too(self):
        got = self.d.tool("pane", self.inst, "detail", {"channel": "c2"}, caller=None)
        self.assertFalse(got.get("isError"), got)
        self.assertEqual(json.loads(got["content"][0]["text"])["reads"],
                         self.d.get("/api/agent?gatherer=g&channel=c2")["reads"])

    def test_its_backend_makes_them_bound_to_no_instance(self):
        """As Chat's does: its panels are bound to none (every agent's pane), each call naming the agent's group."""
        got = self.d.tool("pane", self.inst, "events", {"channel": "c2"}, caller=None)
        self.assertFalse(got.get("isError"), got)
        self.assertEqual({e["type"] for e in json.loads(got["content"][0]["text"])["events"]}, {"user_message"})
        inst = self.d.open("notpane", "g", self.work)               # not first party: bound to none, no call of its
        got = self.d.tool("notpane", inst, "events", {"channel": "c2"}, caller=None)          # own (nor this one)
        self.assertTrue(got["isError"])
        self.assertIn("which instance", got["content"][0]["text"])

    def test_refused_to_an_app_not_first_party_or_not_asking_chat(self):
        for name, said in (("notpane", "only an app that comes with Galaxia"), ("plainpane", "capabilities.chat")):
            inst = self.d.open(name, "g", self.work)
            with Panel(self.d, name, inst) as p:
                self.assertNotIn("agents.view", p.hello["hello"]["calls"])            # not served to it
                for call, args in (("agents.view", {"channel": "c2"}), ("agents.detail", {"channel": "c2"}),
                                   ("agents.terminal", {"channel": "c2", "cols": 80, "rows": 24}),
                                   ("history.save", {"kind": "agents", "made": {}, "target": "user"}),
                                   ("agents.send", {"channel": "c2", "text": "hi", "cid": "k"}),
                                   ("agents.interrupt", {"channel": "c2"})):
                    with self.subTest(app=name, call=call):
                        got = self.error(call, args, p)
                        self.assertEqual(got["error"], "refused")
                        if call != "agents.interrupt":
                            self.assertIn(said, got["message"])
            got = self.d.tool(name, inst, "detail", {"channel": "c2"}, caller=None)      # its backend's way in too
            self.assertTrue(got["isError"])
            self.assertIn(said, got["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
