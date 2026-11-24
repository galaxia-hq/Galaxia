"""An agent's terminal through AgentAPI (agent_layer/api/local/terminal.py): opened, typed into, resized, and what it
prints read by where it ends -- each done with today's sessions.py, its refusals AgentAPI's -- plain shells, which are
no agents, by the application's own (application_layer/dashboard/shells.py), and the routes of api/terminal.py, which call them,
answering and streaming as they did before. A fake ag runs in each terminal and a fake shell in each shell
(test_dashboard_sessions.py's); no real agent runs."""

import base64
import json
import os
import re
import sys
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import harness_kit  # noqa: E402
from agent_layer.api.local.testing import parts as agent_parts  # noqa: E402
from agent_layer.api import Invalid, Refused  # noqa: E402
from agent_layer.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from application_layer.dashboard import server, shells  # noqa: E402
from agent_layer.runtime import sessions  # noqa: E402
from agent_layer.state import live  # noqa: E402
from test_dashboard_sessions import FAKE_SHELL, SessionsBase  # noqa: E402
import socket_mode  # noqa: E402

OUT = re.compile(r'event: out\ndata: \{"data": "([A-Za-z0-9+/=]*)", "at": (\d+), "reset": (true|false)\}\n\n')


class TerminalBase(SessionsBase):
    """The sessions tests' home and fake ag, with LocalAgentAPI over their Sessions."""

    def setUp(self):
        super().setUp()
        self.api = LocalAgentAPI(AgentParts(sessions=self.s, hub=live.Hub()))

    def screen(self, terminal):
        got = self.api.output_after(terminal, -1)
        return got[0].decode("utf-8", "replace") if got else ""

    def opened(self, cols=120, rows=32):
        agent = self.s.create("g", self.work)["session_id"]
        self.assertEqual(self.api.open_terminal(agent, cols, rows), agent)        # its id the agent's
        self.until(lambda: "fake terminal" in self.screen(agent))
        return agent


@unittest.skipUnless(sessions.TERMINALS, "a terminal needs a Unix pseudo-terminal")
class TerminalCallsTest(TerminalBase):
    def test_an_agent_s_terminal_runs_its_harness_s_screen_in_the_size_asked(self):
        agent = self.opened(100, 30)
        self.assertIn("fake terminal 100x30 tty=True term=xterm-256color alt=1", self.screen(agent))   # classic screen
        row = self.api.session(agent)
        self.assertEqual((row["terminal"], row["status"], row["fullscreen"]), (True, "terminal", False))

    def test_full_screen_it_runs_the_screen_its_settings_choose(self):
        agent = self.s.create("g", self.work)["session_id"]
        with unittest.mock.patch.dict(os.environ, harness_kit.get("claude").screen_env(False)):
            self.api.open_terminal(agent, 100, 30, fullscreen=True)
        self.until(lambda: "fake terminal" in self.screen(agent))
        self.assertIn("fake terminal 100x30 tty=True term=xterm-256color alt=None", self.screen(agent))
        self.assertTrue(self.api.session(agent)["fullscreen"])

    def test_one_not_started_here_is_taken_in_by_its_group_first(self):
        agent = self.s.create("g", self.work)["session_id"]
        with unittest.mock.patch.object(self.s, "adopt", return_value=self.api.session(agent)) as adopted, \
                unittest.mock.patch.object(self.s, "terminal") as started:
            self.assertEqual(self.api.open_terminal(agent, 80, 24, group="g"), agent)
        adopted.assert_called_once_with("g", agent)
        started.assert_called_once_with(agent, 80, 24, False)
        with self.assertRaisesRegex(Refused, "not a session of a gatherer"):
            self.api.open_terminal("not a channel", 80, 24, group="g")

    def test_what_is_typed_and_its_size_reach_it_and_what_it_prints_is_read_by_where_it_ends(self):
        agent = self.opened(100, 30)
        _, at, _, _ = self.api.output_after(agent, -1)
        self.api.type(agent, b"\x1b")                                       # Esc, as typed
        self.until(lambda: "[got ESC]" in self.screen(agent))
        out, end, reset, code = self.api.output_after(agent, at)
        self.assertFalse(reset)
        self.assertTrue(out.decode().startswith("[got ESC]\r\n"), out)
        self.assertIsNone(code)
        self.api.type(agent, "é".encode())
        self.until(lambda: "[got é]" in self.screen(agent))
        self.api.resize(agent, 90, 20)
        self.until(lambda: "[resized 90x20]" in self.screen(agent))
        self.assertTrue(self.api.output_after(agent, end + 10_000)[2])     # past its end: all that is kept again

    def test_a_reading_that_starts_over_has_its_full_screen_drawn_again(self):
        agent = self.opened()
        with unittest.mock.patch.object(self.s, "redraw") as redrawn:
            _, end, reset, _ = self.api.output_after(agent, -1)            # all that is kept: a start over
            self.assertTrue(reset)
            redrawn.assert_called_once_with(agent)
            redrawn.reset_mock()
            self.assertFalse(self.api.output_after(agent, end)[2])
            redrawn.assert_not_called()

    def test_its_end_is_read_with_its_exit_code_then_it_has_no_terminal(self):
        agent = self.opened()
        _, at, _, _ = self.api.output_after(agent, -1)
        self.api.type(agent, b"\x04")                                       # the fake ag exits on Ctrl+D
        got = self.api.output_after(agent, at, 5)                          # waited on as it ends
        while got is not None and got[3] is None:
            got = self.api.output_after(agent, got[1], 5)
        self.assertIsNotNone(got)
        self.assertEqual(got[3], 0)
        self.until(lambda: self.api.output_after(agent, -1) is None)

    def test_what_it_refuses(self):
        agent = self.s.create("g", self.work)["session_id"]
        self.assertIsNone(self.api.output_after(agent, -1))                 # no terminal
        with self.assertRaisesRegex(Refused, "the session has no terminal open"):
            self.api.type(agent, b"x")
        with self.assertRaisesRegex(Refused, "the session has no terminal open"):
            self.api.resize(agent, 80, 24)
        with self.assertRaisesRegex(Invalid, "isn't UTF-8"):
            self.api.type(agent, b"\xff")
        with self.assertRaisesRegex(Refused, "no session nope started from the dashboard"):
            self.api.open_terminal("nope", 80, 24)
        with unittest.mock.patch.object(sessions, "TERMINALS", False):
            with self.assertRaisesRegex(Refused, "pseudo-terminal"):
                self.api.open_terminal(agent, 80, 24)


class ShellBase(TerminalBase):
    """A fake shell as the user's login shell (test_dashboard_sessions.py's), and the application's shells."""

    def setUp(self):
        super().setUp()
        self.fake = os.path.join(self.tmp.name, "fake_shell")
        with open(self.fake, "w") as fh:
            fh.write(f"#!{sys.executable}\n{FAKE_SHELL}")
        os.chmod(self.fake, 0o755)
        self.enterContext(unittest.mock.patch.dict(os.environ, {"SHELL": self.fake}))
        self.shells = shells.Shells()
        self.addCleanup(self.shells.close_all)

    def shell_screen(self, shell):
        got = self.shells.output(shell, -1)
        return got[0].decode("utf-8", "replace") if got else ""


@unittest.skipUnless(sessions.TERMINALS, "a terminal needs a Unix pseudo-terminal")
class ShellCallsTest(ShellBase):
    def test_a_shell_is_opened_listed_typed_into_and_closed_and_is_no_agent(self):
        shell = self.shells.open("g", self.work, cols=100, rows=30)
        self.assertRegex(shell["id"], shells.SHELL_ID)
        self.assertEqual((shell["gatherer"], shell["cwd"], shell["folder"]), ("g", os.path.abspath(self.work), None))
        self.assertEqual(self.shells.listed(), [shell])
        self.until(lambda: "fake shell 100x30" in self.shell_screen(shell["id"]))
        self.shells.type(shell["id"], "ls\r")
        self.until(lambda: "[got ls\r]" in self.shell_screen(shell["id"]))
        self.shells.resize(shell["id"], 90, 20)
        self.until(lambda: "[resized 90x20]" in self.shell_screen(shell["id"]))
        self.assertEqual(self.api.sessions(), [])                           # no agent
        self.assertIsNone(self.api.output_after(shell["id"], -1))           # nor an agent's terminal
        self.shells.close(shell["id"])
        self.assertEqual(self.shells.listed(), [])
        self.assertIsNone(self.shells.output(shell["id"], -1))
        with self.assertRaisesRegex(shells.ShellError, f"no shell {shell['id']} open"):
            self.shells.close(shell["id"])

    def test_one_opened_in_a_folder_is_listed_there(self):
        shell = self.shells.open("g", self.work, folder=3)
        self.assertEqual(shell["folder"], 3)
        self.shells.close(shell["id"])

    def test_what_it_refuses(self):
        with self.assertRaisesRegex(shells.ShellError, "no directory"):
            self.shells.open("g", os.path.join(self.work, "none"))
        with self.assertRaisesRegex(shells.ShellError, "a gatherer name can only contain"):
            self.shells.open("a b", self.work)
        self.assertEqual(self.shells.listed(), [])


@unittest.skipUnless(sessions.TERMINALS, "a terminal needs a Unix pseudo-terminal")
class RoutesTest(ShellBase):
    """api/terminal.py's routes over AgentAPI: what they answer, and the stream's events byte for byte."""

    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        self.api = self.httpd.agent_api

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()                 # its terminals end before the home is removed
        super().tearDown()

    def post(self, path, body):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    def stream(self, terminal):
        return urllib.request.urlopen(self.url + f"/api/terminal?session_id={urllib.parse.quote(terminal)}", timeout=10)

    def next_event(self, stream):
        """The stream's next event, as sent: its lines to the blank one that ends it (a keepalive skipped)."""
        while True:
            lines = []
            while not lines or lines[-1] != b"\n":
                lines.append(stream.readline())
                self.assertNotEqual(lines[-1], b"", "the stream ended")
            raw = b"".join(lines).decode()
            if not raw.startswith(":"):
                return raw

    def test_a_terminal_opened_answers_its_session_and_streams_what_it_prints(self):
        agent = self.post("/api/sessions", {"gatherer": "g", "cwd": self.work})[1]["session_id"]
        code, opened = self.post("/api/terminal", {"session_id": agent, "cols": 80, "rows": 24})
        self.assertEqual(code, 200)
        self.assertEqual(set(opened), set(self.api.session(agent)))           # its row, as `session` has it
        self.assertEqual((opened["session_id"], opened["terminal"], opened["status"]), (agent, True, "terminal"))
        self.until(lambda: "fake terminal 80x24" in self.screen(agent))
        kept, end, _, _ = self.api.output_after(agent, -1)
        stream = self.stream(agent)
        first = OUT.fullmatch(self.next_event(stream))                     # all that is kept, to start over
        self.assertIsNotNone(first)
        self.assertEqual(base64.b64decode(first.group(1))[:len(kept)], kept)
        self.assertEqual(first.group(3), "true")
        self.assertGreaterEqual(int(first.group(2)), end)
        self.assertEqual(self.post("/api/terminal/input", {"session_id": agent, "data": "hi"}), (200, {}))
        self.assertEqual(self.post("/api/terminal/resize", {"session_id": agent, "cols": 100, "rows": 30}), (200, {}))
        seen, at = b"", int(first.group(2))
        while b"[resized 100x30]" not in seen:
            got = OUT.fullmatch(self.next_event(stream))
            self.assertIsNotNone(got)
            self.assertEqual(got.group(3), "false")                         # each piece after the last
            self.assertGreater(int(got.group(2)), at)
            seen, at = seen + base64.b64decode(got.group(1)), int(got.group(2))
        self.assertIn(b"[got hi]", seen)
        code, refused = self.post("/api/terminal/input", {"session_id": agent, "data": "\ud800"})
        self.assertEqual(code, 400)                                         # not UTF-8: as `type` found it before
        self.assertIn("surrogates not allowed", refused["error"])
        self.post("/api/terminal/input", {"session_id": agent, "data": "\x04"})    # the fake ag exits
        while True:
            event = self.next_event(stream)
            if not event.startswith("event: out\n"):
                break
        self.assertIn(event, ('event: exit\ndata: {"code": 0}\n\n',          # its code; or, gone between two reads,
                              'event: exit\ndata: {"code": null}\n\n'))       # none known
        stream.close()
        self.until(lambda: self.api.output_after(agent, -1) is None)
        self.assertEqual(self.post("/api/terminal/input", {"session_id": agent, "data": "x"}),
                         (400, {"error": "the session has no terminal open"}))
        self.assertEqual(self.post("/api/terminal/resize", {"session_id": agent, "cols": 80, "rows": 24}),
                         (400, {"error": "the session has no terminal open"}))
        with self.stream(agent) as none:
            self.assertEqual(none.read().decode(), 'event: none\ndata: {"code": null}\n\n')

    @socket_mode.in_process('Sessions.adopt and .terminal, faked')
    def test_one_not_started_here_is_opened_by_its_group_and_channel(self):
        agent = self.post("/api/sessions", {"gatherer": "g", "cwd": self.work})[1]["session_id"]
        row = self.api.session(agent)
        runtime_sessions = agent_parts(self.httpd.agent_api).sessions
        with unittest.mock.patch.object(runtime_sessions, "adopt", return_value=row) as adopted, \
                unittest.mock.patch.object(runtime_sessions, "terminal") as started:
            code, opened = self.post("/api/terminal", {"gatherer": "g", "channel": agent, "fullscreen": True})
        self.assertEqual((code, opened["session_id"]), (200, agent))
        adopted.assert_called_once_with("g", agent)
        started.assert_called_once_with(agent, 120, 32, True)

    def test_its_refusals_answer_as_before(self):
        self.assertEqual(self.post("/api/terminal", {"session_id": "nope", "cols": 80, "rows": 24}),
                         (400, {"error": "no session nope started from the dashboard"}))
        self.assertEqual(self.post("/api/terminal", {"gatherer": "g", "channel": "not a channel"}),
                         (400, {"error": "not a session of a gatherer"}))
        self.assertEqual(self.post("/api/shells/close", {"id": "shell:000000000000"}),
                         (400, {"error": "no shell shell:000000000000 open"}))
        missing = os.path.join(self.work, "none")
        self.assertEqual(self.post("/api/shells", {"gatherer": "g", "cwd": missing}),
                         (400, {"error": f"no directory {missing}"}))

    def test_a_shell_opened_in_a_folder_streamed_and_closed(self):
        code, shell = self.post("/api/shells", {"gatherer": "g", "cwd": self.work, "cols": 80, "rows": 24,
                                                "folder": "4"})
        self.assertEqual((code, shell["gatherer"], shell["folder"]), (200, "g", 4))
        self.assertEqual(self.httpd.shells.listed(), [shell])
        stream = self.stream(shell["id"])
        seen = b""
        while b"fake shell 80x24" not in seen:
            seen += base64.b64decode(OUT.fullmatch(self.next_event(stream)).group(1))
        self.assertEqual(self.post("/api/shells/close", {"id": shell["id"]}), (200, {}))
        while True:
            event = self.next_event(stream)
            if not event.startswith("event: out\n"):
                break
        self.assertRegex(event, r'event: exit\ndata: \{"code": (-?\d+|null)\}\n\n')
        stream.close()
        self.assertEqual(self.httpd.shells.listed(), [])


if __name__ == "__main__":
    unittest.main()
