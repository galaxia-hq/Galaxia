"""An agent's terminal through AgentAPI (galaxia/agents/service/handlers/terminal.py): opened, typed into, resized, and
what it prints read by where it ends -- each done with today's sessions.py, its refusals AgentAPI's -- and the system
tier's agents.terminal, type and resize, which call them (the page's terminal routes until step 15.0). A fake ag runs in each terminal
(test_platform_sessions.py's); no real agent runs."""

import json
import os
import sys
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.execution import harnesses  # noqa: E402
from galaxia.agents.service.handlers.testing import parts as agent_parts  # noqa: E402
from galaxia.agents.model.errors import Invalid, Refused  # noqa: E402
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.model.agent import Agent  # noqa: E402
from application_layer.server import server  # noqa: E402
from application_layer.testing.system import System  # noqa: E402
from galaxia.agents.execution.runtime import sessions  # noqa: E402
from galaxia.agents.knowledge import feed  # noqa: E402
from test_platform_sessions import SessionsBase  # noqa: E402
import socket_mode  # noqa: E402



class TerminalBase(SessionsBase):
    """The sessions tests' home and fake ag, with LocalAgentAPI over their Sessions."""

    def setUp(self):
        super().setUp()
        self.api = LocalAgentAPI(AgentParts(sessions=self.s, hub=feed.Hub()))

    def screen(self, terminal):
        got = self.api.output_after(terminal, -1)
        return got[0].decode("utf-8", "replace") if got else ""

    def opened(self, cols=120, rows=32):
        agent = self.s.create("g", self.work, harness="claude").id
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
        agent = self.s.create("g", self.work, harness="claude").id
        with unittest.mock.patch.dict(os.environ, harnesses.get("claude").screen_env(False)):
            self.api.open_terminal(agent, 100, 30, fullscreen=True)
        self.until(lambda: "fake terminal" in self.screen(agent))
        self.assertIn("fake terminal 100x30 tty=True term=xterm-256color alt=None", self.screen(agent))
        self.assertTrue(self.api.session(agent)["fullscreen"])

    def test_one_not_started_here_is_taken_in_by_its_group_first(self):
        agent = self.s.create("g", self.work, harness="claude").id
        with unittest.mock.patch.object(self.s, "adopt", return_value=Agent.from_session(self.api.session(agent))) as adopted, \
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
        agent = self.s.create("g", self.work, harness="claude").id
        self.assertIsNone(self.api.output_after(agent, -1))                 # no terminal
        with self.assertRaisesRegex(Refused, "the session has no terminal open"):
            self.api.type(agent, b"x")
        with self.assertRaisesRegex(Refused, "the session has no terminal open"):
            self.api.resize(agent, 80, 24)
        with self.assertRaisesRegex(Invalid, "isn't UTF-8"):
            self.api.type(agent, b"\xff")
        with self.assertRaisesRegex(Refused, "no session nope started from the platform"):
            self.api.open_terminal("nope", 80, 24)
        with unittest.mock.patch.object(sessions, "TERMINALS", False):
            with self.assertRaisesRegex(Refused, "pseudo-terminal"):
                self.api.open_terminal(agent, 80, 24)


@unittest.skipUnless(sessions.TERMINALS, "a terminal needs a Unix pseudo-terminal")
class RoutesTest(TerminalBase):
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

    def page(self) -> System:
        """The page's own connection to the server: its system tier's agents.terminal, type and resize (the page's
        terminal routes until step 15.0)."""
        page = System(self.httpd.server_port)
        self.addCleanup(page.close)
        return page

    def test_a_terminal_opened_answers_its_session_and_streams_what_it_prints(self):
        agent = self.post("/api/sessions", {"gatherer": "g", "cwd": self.work})[1]["session_id"]
        page = self.page()
        self.assertIn("stream", page.call("agents.terminal", {"channel": agent, "cols": 80, "rows": 24, "open": True}))
        opened = self.api.session(agent)
        self.assertEqual((opened["session_id"], opened["terminal"], opened["status"]), (agent, True, "terminal"))
        self.until(lambda: "fake terminal 80x24" in self.screen(agent))
        kept, end, _, _ = self.api.output_after(agent, -1)
        stream = page.call("agents.terminal", {"channel": agent, "cols": 0, "rows": 0})["stream"]   # (left its size)
        first = page.item(stream)                                           # all that is kept, to start over
        self.assertEqual(bytes(first["data"])[:len(kept)], kept)
        self.assertTrue(first["reset"])
        self.assertGreaterEqual(first["at"], end)
        self.assertEqual(page.ask("agents.type", {"channel": agent, "data": b"hi"}), (200, None))
        self.assertEqual(page.ask("agents.resize", {"channel": agent, "cols": 100, "rows": 30}), (200, None))
        seen, at = b"", first["at"]
        while b"[resized 100x30]" not in seen:
            got = page.item(stream)
            self.assertIn("data", got)
            self.assertFalse(got["reset"])                                  # each piece after the last
            self.assertGreater(got["at"], at)
            seen, at = seen + bytes(got["data"]), got["at"]
        self.assertIn(b"[got hi]", seen)
        page.ask("agents.type", {"channel": agent, "data": b"\x04"})        # the fake ag exits
        got = page.item(stream)
        while "data" in got:
            got = page.item(stream)
        self.assertIn(got, ({"exit": 0}, {"exit": None}))                   # its code; or, gone between two reads, none
        self.until(lambda: self.api.output_after(agent, -1) is None)
        self.assertEqual(page.ask("agents.type", {"channel": agent, "data": b"x"})[1]["error"],
                         "the session has no terminal open")
        self.assertEqual(page.ask("agents.resize", {"channel": agent, "cols": 80, "rows": 24})[1]["error"],
                         "the session has no terminal open")
        none = page.call("agents.terminal", {"channel": agent, "cols": 80, "rows": 24})["stream"]
        self.assertEqual(page.item(none), {"exit": None, "none": True})

    @socket_mode.in_process('Sessions.adopt and .terminal, faked')
    def test_one_not_started_here_is_opened_by_its_group_and_channel(self):
        agent = self.post("/api/sessions", {"gatherer": "g", "cwd": self.work})[1]["session_id"]
        row = Agent.from_session(self.api.session(agent))
        runtime_sessions = agent_parts(self.httpd.agent_api).sessions
        with unittest.mock.patch.object(runtime_sessions, "adopt", return_value=row) as adopted, \
                unittest.mock.patch.object(runtime_sessions, "terminal") as started:
            got = self.page().call("agents.terminal", {"group": "g", "channel": "c1", "cols": 120, "rows": 32,
                                                       "open": True, "fullscreen": True})
        self.assertIn("stream", got)
        adopted.assert_called_once_with("g", "c1")
        started.assert_called_once_with(agent, 120, 32, True)

    def test_its_refusals_answer_as_before(self):
        page = self.page()
        self.assertEqual(page.ask("agents.terminal", {"channel": "nope", "cols": 80, "rows": 24, "open": True})[1]["error"],
                         "nope: no session of the platform's, and no group named")
        self.assertEqual(page.ask("agents.terminal", {"group": "g", "channel": "not a channel", "cols": 80, "rows": 24,
                                                      "open": True})[1]["error"], "not a session of a gatherer")


if __name__ == "__main__":
    unittest.main()
