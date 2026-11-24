"""AgentAPI through JSON (agent_layer/api/loopback.py): each call's arguments and answer go as JSON, as over the agent
layer's socket -- values made again by their declared types, errors by their kind, a feed's items one by one -- and
nothing of the agent side is reached through it. The other way too: the application's live documents, as the agent
layer's branches call them (DocumentsLoopback). Then a dashboard served with GALAXIA_AGENT_API=loopback answers its
routes as it does in one process: the boundary holds nothing live."""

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

from agent_layer.api import (AgentAPI, AgentAPIError, Invalid, NotFound, Refused, Ring, Sent,  # noqa: E402
                             StartSpec, Started, loopback)
from agent_layer.api.documents import (BranchShown, DocumentError, DocumentText, Held, Moved,  # noqa: E402
                                       Settled)
from agent_layer.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from agent_layer.api.local.rings import RingsHub  # noqa: E402
from agent_layer.api.local.testing import local, parts as agent_parts, version as agent_version  # noqa: E402
from agent_layer.log import data  # noqa: E402
from application_layer.dashboard import hub as application_hub  # noqa: E402
import test_local_api_organization  # noqa: E402


class _Sessions:
    """The runtime's sessions, as the calls below reach them: what each was given kept."""

    def __init__(self):
        self.given = []

    def list(self):
        return [{"session_id": "a1", "gatherer": "g", "harness": "claude", "cwd": "/w", "terminal": False}]

    def create(self, group, cwd, permission_mode, harness, model, role=None, over=None):
        self.given.append(("create", group, cwd, permission_mode, harness, model, role, over))
        return {"session_id": "a2"}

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
        for live in ("parts", "hub", "settled", "_start_branched", "_version"):
            with self.subTest(live), self.assertRaises(AttributeError):
                getattr(self.api, live)
        self.assertEqual({name for name in loopback.CALLS if hasattr(loopback.Loopback, name)}, set())   # none hidden
        self.assertIs(local(self.api), self.local)                   # the tests' way to the agent side, only theirs
        self.assertIs(agent_parts(self.api), self.local.parts)

    def test_values_go_as_json_and_come_back_as_their_types(self):
        got = self.api.start(StartSpec(group="g", cwd="/w", harness="claude", model="opus"))
        self.assertEqual(got, Started(agent="a2", v=0))
        self.assertEqual(self.sessions.given, [("create", "g", "/w", "auto", "claude", "opus", None, None)])
        self.assertEqual(self.api.sessions()[0]["session_id"], "a1")

    def test_a_call_named_as_the_loopback_s_own_words_is_the_agent_layer_s(self):
        with mock.patch.object(LocalAgentAPI, "answer", return_value=5) as answered:
            self.assertEqual(self.api.answer("a1", "q1", {"pick": "1"}), 5)
        answered.assert_called_once_with(ask_id="q1", agent="a1", choice={"pick": "1"})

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
        with mock.patch.object(data, "home", side_effect=sqlite3.OperationalError("database is locked")):
            with self.assertRaisesRegex(Refused, "database is locked"):   # the stream keeps the page's home then
                self.api.home_agents(["app_notified"])

    def test_a_dict_keyed_by_what_json_makes_text_is_refused(self):
        with mock.patch.object(LocalAgentAPI, "places", return_value={1: {"in": "a"}}):
            with self.assertRaisesRegex(AgentAPIError, "not text"):
                self.api.places()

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
        with mock.patch("agent_layer.api.local.rings.KEPT", 2):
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
        self.assertLessEqual({"start", "send", "type", "image", "insert", "app_events"}, agentapi_calls & local_calls)

    def test_sent_and_other_answers_compare_equal_after_the_trip(self):
        with mock.patch.object(LocalAgentAPI, "send", return_value=Sent(v=4, queued=True)):
            self.assertEqual(self.api.send("a1", "hi", cols=80), Sent(v=4, queued=True))


class _Documents:
    """The application's documents, as the agent layer's calls below reach them: what each was given kept."""

    def __init__(self):
        self.given = []

    def version(self, path):
        return 7 if path == "/p/a.py" else None

    def read(self, path):
        return DocumentText("h\u00e9llo\n", 7, [(0, 1)], True) if path == "/p/a.py" else None

    def merge_branch(self, path, version, shown, text=None, save=False):
        self.given.append(("merge_branch", path, version, shown, text, save))
        if version != 7:
            raise Moved("/p/a.py changed since")
        return 8

    def settle_branch(self, path, held_id, take, text=None, theirs=None, mine=None):
        if held_id != "h1":
            raise DocumentError("that conflict is settled already")
        if take == "both":
            raise KeyError("both")
        return Settled(Held("h1", 0, 7, "a\n", "b\n", True, {"session_id": "s1", "path": "a.py"}), "h\u00e9llo\n")


class DocumentsLoopbackTest(unittest.TestCase):
    """The application's documents through JSON, as the agent layer's branches call them."""

    def setUp(self):
        self.docs = _Documents()
        self.through_json = loopback.DocumentsLoopback(self.docs)

    def test_its_calls_are_the_documents_and_no_other(self):
        self.assertEqual(loopback.DOCUMENT_CALLS, {"version", "read", "merge_branch", "settle_branch"})
        for live in ("given", "rooms", "lock", "document", "attach"):
            with self.subTest(live), self.assertRaises(AttributeError):
                getattr(self.through_json, live)

    def test_values_go_as_json_and_come_back_as_their_types(self):
        self.assertEqual((self.through_json.version("/p/a.py"), self.through_json.version("/p/b.py")), (7, None))
        read = self.through_json.read("/p/a.py")
        self.assertEqual(read, DocumentText("h\u00e9llo\n", 7, [(0, 1)], True))
        self.assertIsNone(self.through_json.read("/p/b.py"))
        shown = BranchShown("s1", "a.py", [Held("h1", 0, 7, "a\n", "b\n", True, {"why": "zone"})], [(0, 7)], ("g", "c1"))
        self.assertEqual(self.through_json.merge_branch("/p/a.py", 7, shown, "x\n", save=True), 8)
        [(_, path, version, given, text, save)] = self.docs.given
        self.assertEqual((path, version, given, text, save), ("/p/a.py", 7, shown, "x\n", True))
        self.assertIsNot(given, shown)                                  # made again of JSON, on the other side
        self.assertIsInstance(given.held[0], Held)
        settled = self.through_json.settle_branch("/p/a.py", "h1", "mine")
        self.assertEqual(settled.held.agent, {"session_id": "s1", "path": "a.py"})
        self.assertEqual(settled.lines, "h\u00e9llo\n")

    def test_errors_come_back_as_their_kind(self):
        shown = BranchShown("s1", "a.py")
        with self.assertRaisesRegex(Moved, "changed since"):          # the branch merges again
            self.through_json.merge_branch("/p/a.py", 6, shown)
        with self.assertRaisesRegex(DocumentError, "settled already"):   # the page is told
            self.through_json.settle_branch("/p/a.py", "h2", "mine")
        with self.assertRaisesRegex(RuntimeError, "both"):            # one not meant: an error all the same
            self.through_json.settle_branch("/p/a.py", "h1", "both")

    def test_a_dict_keyed_by_what_json_makes_text_is_refused(self):
        shown = BranchShown("s1", "a.py", [Held("h1", 0, 1, "", "", agent={1: "x"})])
        with self.assertRaisesRegex(TypeError, "not text"):
            self.through_json.merge_branch("/p/a.py", 7, shown)
        self.assertEqual(self.docs.given, [])

    def test_chosen_by_the_environment(self):
        with mock.patch.dict(os.environ, {loopback.ENV: ""}):
            self.assertIs(loopback.chosen_documents(self.docs), self.docs)
        with mock.patch.dict(os.environ, {loopback.ENV: "loopback"}):
            self.assertIsInstance(loopback.chosen_documents(self.docs), loopback.DocumentsLoopback)


class LoopbackRoutesTest(test_local_api_organization.RoutesTest):
    """api/home.py's routes, and a route of each other area, through a dashboard whose AgentAPI is the loopback."""

    def setUp(self):
        through_json = mock.patch.dict(os.environ, {loopback.ENV: loopback.LOOPBACK})
        through_json.start()
        self.addCleanup(through_json.stop)
        super().setUp()
        self.assertIsInstance(self.httpd.agent_api, loopback.Loopback)
        self.assertIsInstance(agent_parts(self.httpd.agent_api).branches.docs, loopback.DocumentsLoopback)   # and the
        #                                                                     documents it was built with, the other way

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
        self.assertEqual(json.loads(self.get("/api/sessions")[1]), [])
        code, body = self.get("/api/agent?gatherer=a&channel=c1")
        self.assertEqual((code, "reads" in json.loads(body)), (200, True))
        code, body = self.get("/api/outline?gatherer=a")
        self.assertEqual((code, "events" in json.loads(body)), (200, True))
        code, body = self.get("/api/search?gatherer=a&q=hello")
        self.assertEqual((code, "hits" in json.loads(body)), (200, True))
        self.assertEqual(self.get("/api/settings")[0], 200)
        self.assertEqual(self.get("/api/image?gatherer=a&row_id=1&id=nope")[0], 404)      # NotFound, through JSON
        code, body = self.get("/api/terminal?session_id=nope")
        self.assertEqual((code, body.split(b"\n")[0]), (200, b"event: none"))
        code, got = self.post("/api/terminal/input", {"session_id": "nope", "data": "x"}, rings=None)
        self.assertEqual(code, 400)                                  # Refused, through JSON: the page's 400
        code, got = self.post("/api/stop", {"session_id": "nope"}, rings=None)
        self.assertEqual(code, 400)

    def test_the_stream_sends_the_home_and_wakes_for_the_agent_layer_s_changes(self):
        with urllib.request.urlopen(self.url + "/api/stream?gatherer=a&channel=c1", timeout=30) as r:
            names = []
            while "home" not in names:
                line = r.readline().decode()
                if line.startswith("event: "):
                    names.append(line[len("event: "):].strip())
            self.assertEqual(names[0], "chat")
            before = self.httpd.hub.version
            agent_parts(self.httpd.agent_api).hub.ring("a", "c1", "events")           # as ag's notification would
            self.assertTrue(self.httpd.agent_changes.caught_up(agent_version(self.httpd.agent_api)))
            self.assertGreater(self.httpd.hub.version, before)


if __name__ == "__main__":
    unittest.main()
