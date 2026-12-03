"""AgentAPI through JSON (galaxia/agents/protocols/loopback.py): each call's arguments and answer go as JSON, as over
the agent layer's socket -- values made again by their declared types, errors by their kind, a feed's items one by one
-- and nothing of the agent side is reached through it. Then a platform served with GALAXIA_AGENT_API=loopback answers
its routes as it does in one process: the boundary holds nothing live."""

import inspect
import json
import os
import sqlite3
import sys
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.protocols.agent_api import Handlers as AgentAPI, Ring, Scope, Sent, StartSpec, Started
from galaxia.agents.model.errors import AgentAPIError, Invalid, NotFound, Refused
from galaxia.agents.protocols import loopback
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.model.agent import Agent  # noqa: E402
from galaxia.agents.service.handlers.rings import RingsHub  # noqa: E402
from galaxia.agents.service.handlers.testing import local, parts as agent_parts, version as agent_version  # noqa: E402
from galaxia.agents.knowledge.agents import home as view_home
from application_layer.server import hub as application_hub  # noqa: E402
from application_layer.testing.system import System  # noqa: E402
import test_local_api_organization  # noqa: E402
from session_rows import listed, listed_all  # noqa: E402


class _Sessions:
    """The runtime's sessions, as the calls below reach them: what each was given kept."""

    def __init__(self):
        self.given = []

    def list(self):
        return [listed({"session_id": "a1", "gatherer": "g", "harness": "claude", "cwd": "/w", "terminal": False})]

    def create(self, group, cwd, permission_mode, harness, model, role=None):
        self.given.append(("create", group, cwd, permission_mode, harness, model, role))
        return Agent(id="a2", group=group, harness=harness, cwd=cwd, permission_mode=permission_mode, created_at="")

    def type(self, terminal, text):
        self.given.append(("type", terminal, text))

    def output(self, terminal, since, wait):
        return (b"\x1b[1mhi\xff", 9, False, None) if terminal == "a1" else None

    def stop(self, agent):
        raise ValueError("no such session")

    def close(self):
        pass


class LoopbackTest(unittest.TestCase):
    def setUp(self):
        self.sessions, self.hub = _Sessions(), RingsHub()
        self.local = LocalAgentAPI(AgentParts(sessions=self.sessions, hub=self.hub))
        self.api = loopback.Loopback(self.local)

    def test_its_calls_are_agentapis_and_the_transitional_ones_no_other(self):
        self.assertIn("start", loopback.CALLS)
        self.assertIn("rings", loopback.CALLS)
        for live in ("parts", "hub", "settled", "_version"):
            with self.subTest(live), self.assertRaises(AttributeError):
                getattr(self.api, live)
        from galaxia.agents.service.client import SocketAgentAPI
        from galaxia.agents.protocols.agent_api import Client
        for kind in (loopback.Loopback, SocketAgentAPI):            # each the generated call, none its own words --
            own = {n for n in loopback.CALLS if getattr(kind, n) is not getattr(Client, n)}
            self.assertEqual(own, set() if kind is loopback.Loopback else {"rings", "serve_at", "shutdown"})
            #                                                         (but the socket's own: across connections)
        self.assertIs(local(self.api), self.local)                   # the tests' way to the agent side, only theirs
        self.assertIs(agent_parts(self.api), self.local.parts)

    def test_values_go_as_json_and_come_back_as_their_types(self):
        got = self.api.start(StartSpec(group="g", cwd="/w", harness="claude", model="opus"))
        self.assertEqual(got, Started(agent="a2", v=0))
        self.assertEqual(self.sessions.given, [("create", "g", "/w", "auto", "claude", "opus", None)])
        self.assertEqual(self.api.sessions()[0]["session_id"], "a1")

    def test_a_call_named_as_the_loopback_s_own_words_is_the_agent_layer_s(self):
        with mock.patch.object(LocalAgentAPI, "answer", return_value=5) as answered:
            self.assertEqual(self.api.answer("a1", "q1", {"pick": "1"}), 5)
        answered.assert_called_once_with(ask_id="q1", agent="a1", choice={"pick": "1"})

    def test_insert_is_no_call_since_step_19(self):
        """(The platform declares an app's types to the log service, and writes its events there, itself:
        application_layer/server/events_log.py.)"""
        self.assertFalse(hasattr(self.api, "insert"))

    def test_bytes_go_as_base64(self):
        self.api.type("a1", "héllo \U0001f600".encode("utf-8"))
        self.assertEqual(self.sessions.given, [("type", "a1", "héllo \U0001f600")])
        self.assertEqual(self.api.output_after("a1", 0, 0.0), (b"\x1b[1mhi\xff", 9, False, None))
        self.assertIsNone(self.api.output_after("a9", 0, 0.0))

    def test_errors_come_back_as_their_kind(self):
        with self.assertRaises(Invalid):
            self.api.type("a1", b"\xff")                             # not UTF-8: the agent layer's Invalid
        with self.assertRaises(Refused) as refused:
            self.api.stop("a9")                                      # today's ValueError, the API's Refused
        self.assertEqual(str(refused.exception), "no such session")
        with self.assertRaises(NotFound):
            self.api.session("a9")
        with mock.patch.object(LocalAgentAPI, "sessions", side_effect=KeyError("rows")):
            with self.assertRaises(AgentAPIError) as failed:          # one it did not mean: an error all the same
                self.api.sessions()
        self.assertEqual((type(failed.exception), str(failed.exception)), (AgentAPIError, "'rows'"))

    def test_a_home_not_read_for_a_locked_database_is_refused(self):
        with mock.patch.object(view_home, 'home', side_effect=sqlite3.OperationalError("database is locked")):
            with self.assertRaisesRegex(Refused, "database is locked"):   # the stream keeps the page's home then
                self.api.home_agents()

    def test_a_dict_keyed_by_what_json_makes_text_is_refused(self):
        with mock.patch.object(LocalAgentAPI, "scopes", return_value={1: Scope(label="a")}):
            with self.assertRaisesRegex(AgentAPIError, "not text"):
                self.api.scopes()

    def test_a_feed_s_items_come_one_by_one(self):
        rings = self.api.rings(0)
        self.hub.ring("g", "a1", "events")
        self.hub.ring(None, what="list")
        self.hub.ring("g", what="llm")                               # the call log: not the home's, not fed
        self.hub.ring("h")
        self.assertEqual([next(rings) for _ in range(3)],
                         [Ring(v=1, group="g", agent="a1", what="events"), Ring(v=2, what="list"),
                          Ring(v=3, group="h")])
        self.assertEqual(agent_version(self.api), 3)
        self.local.shutdown()                                        # the feed ends with the agent side
        self.assertEqual(list(rings), [])

    def test_a_feed_too_far_behind_starts_from_everything_changed(self):
        with mock.patch("galaxia.agents.service.handlers.rings.KEPT", 2):
            hub = RingsHub()
        api = loopback.Loopback(LocalAgentAPI(AgentParts(sessions=None, hub=hub)))
        for _ in range(4):
            hub.ring("g")
        rings = api.rings(1)                                         # 2 is no longer kept
        self.assertEqual(next(rings), Ring(v=4))
        hub.ring("h", "a1")
        self.assertEqual(next(rings), Ring(v=5, group="h", agent="a1"))
        hub.close()

    def test_the_application_s_hub_is_rung_by_the_agent_layer_s_changes(self):
        mine = application_hub.Hub()
        heard, watch = [], mine.watch("g", "a1")
        watch.take()
        mine.listen(heard.append)
        changes = application_hub.AgentChanges(mine, self.api)
        self.hub.ring("g", "a1", "events")
        self.hub.ring(None, what="list")
        self.assertTrue(changes.caught_up(2))
        self.assertEqual((mine.version, heard, watch.take()), (2, ["g"], (True, True, set())))
        self.local.shutdown()
        changes.thread.join(5)
        self.assertFalse(changes.thread.is_alive())

    def test_chosen_by_the_environment(self):
        with mock.patch.dict(os.environ, {loopback.ENV: ""}):
            self.assertIs(loopback.chosen(self.local), self.local)
        with mock.patch.dict(os.environ, {loopback.ENV: "loopback"}):
            self.assertIsInstance(loopback.chosen(self.local), loopback.Loopback)

    def test_every_call_of_the_local_api_is_answered_and_no_other(self):
        local_calls = {n for n, _ in inspect.getmembers(LocalAgentAPI, inspect.isfunction) if not n.startswith("_")}
        self.assertEqual(loopback.CALLS, local_calls)
        agentapi_calls = {n for n, _ in inspect.getmembers(AgentAPI, inspect.isfunction) if not n.startswith("_")}
        self.assertLessEqual({"start", "send", "type", "image", "app_events"}, agentapi_calls & local_calls)

    def test_sent_and_other_answers_compare_equal_after_the_trip(self):
        with mock.patch.object(LocalAgentAPI, "send", return_value=Sent(v=4, queued=True)):
            self.assertEqual(self.api.send("a1", "hi", cols=80), Sent(v=4, queued=True))


class LoopbackRoutesTest(test_local_api_organization.RoutesTest):
    """api/home.py's routes, and a route of each other area, through a platform whose AgentAPI is the loopback."""

    def setUp(self):
        through_json = mock.patch.dict(os.environ, {loopback.ENV: loopback.LOOPBACK})
        through_json.start()
        self.addCleanup(through_json.stop)
        super().setUp()
        self.assertIsInstance(self.httpd.agent_api, loopback.Loopback)

    def get(self, path):
        try:
            with urllib.request.urlopen(self.url + path, timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_a_route_of_each_area(self):
        code, body = self.get("/api/home")
        home = json.loads(body)
        self.assertEqual((code, sorted(g["name"] for g in home["gatherers"])), (200, ["a", "b"]))
        self.assertEqual(self.get("/api/apps/catalog")[0], 200)
        with System(int(self.url.rsplit(":", 1)[1])) as page:       # the system tier's, on the page's own connection
            code, got = page.ask("agents.detail", {"group": "a", "channel": "c1"})
            self.assertEqual((code, "reads" in got), (200, True))
            code, got = page.ask("agents.event_parts", {"group": "a", "row": 1})
            self.assertEqual((code, "parts" in got), (200, True))
            self.assertEqual(page.ask("agents.image", {"group": "a", "row": 1, "call": "nope"})[0], 404)  # NotFound, through JSON
            stream = page.call("agents.terminal", {"channel": "nope", "cols": 80, "rows": 24})["stream"]
            self.assertEqual(page.item(stream), {"exit": None, "none": True})
            self.assertEqual(page.ask("agents.type", {"channel": "nope", "data": b"x"})[0], 404)  # Refused, through JSON
            self.assertEqual(page.ask("agents.close", {"channel": "nope"})[0], 403)

    def test_the_stream_sends_the_home_and_wakes_for_the_agent_layer_s_changes(self):
        with urllib.request.urlopen(self.url + "/api/stream?gatherer=a&channel=c1", timeout=30) as r:
            names = []
            while "home" not in names:
                line = r.readline().decode()
                if line.startswith("event: "):
                    names.append(line[len("event: "):].strip())
            self.assertEqual(names[0], "agent")
            before = self.httpd.hub.version
            agent_parts(self.httpd.agent_api).hub.ring("a", "c1", "events")           # as ag's notification would
            self.assertTrue(self.httpd.agent_changes.caught_up(agent_version(self.httpd.agent_api)))
            self.assertGreater(self.httpd.hub.version, before)


if __name__ == "__main__":
    unittest.main()
