# Dies with the Python server: its own internals (tests/platform_conformance/sorted.py; DESIGN.md, "Step 15", 6.2).
"""The platform's FastAPI app (application_layer/server/app.py, api/): every route says what it answers; a stream lets go of what it
holds -- and its thread -- as soon as its page goes, and ends when the server stops; the query is read as the page's;
the models describe the main answers without changing them."""
import http.client
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.parse
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pydantic import TypeAdapter, ValidationError  # noqa: E402

from galaxia.agents.context.store import paths  # noqa: E402
from application_layer.server import app, app_host, chat_turns, models, server  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
from test_platform import HomeBase  # noqa: E402
from test_platform_app_host import insert_here  # noqa: E402
from application_layer.testing import Panel, installed  # noqa: E402
from application_layer.testing.system import System  # noqa: E402
import web_home  # noqa: E402


def waiting(name: str, where: str) -> bool:
    """Whether a thread is in the function `name` of a file ending in `where` now."""
    for frame in sys._current_frames().values():
        while frame is not None:
            if frame.f_code.co_name == name and frame.f_code.co_filename.endswith(where):
                return True
            frame = frame.f_back
    return False


def agent_terminal(test) -> str:
    """An agent's terminal open on test `test`'s server, its harness a fake ag (test_platform_sessions.py's): its
    session's id. `test` posts to its server (`post`) and has a folder to work in (`work`)."""
    from test_platform_sessions import FAKE_AG
    fake = os.path.join(test.tmp.name, "fake_ag.py")
    with open(fake, "w") as fh:
        fh.write(FAKE_AG)
    test.enterContext(unittest.mock.patch.dict(os.environ, {
        "GALAXIA_STUB_HARNESS": f"{sys.executable} {fake}", "FAKE_AG_LOG": os.path.join(test.tmp.name, "fake.log"),
        "FAKE_AG_DELAY": "0", "CLAUDE_CONFIG_DIR": os.path.join(test.tmp.name, "claude")}))
    code, made = test.post("/api/sessions", {"gatherer": "g", "cwd": test.work})
    test.assertEqual(code, 200, made)
    with System(test.httpd.server_port) as page:            # opened as the Terminal view opens it (agents.terminal)
        test.assertIn("stream", page.call("agents.terminal", {"channel": made["session_id"], "cols": 80, "rows": 24,
                                                              "open": True}))
    return made["session_id"]


def until(test, seconds=3.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.05)
    return test()


class Stream:
    """A stream opened by hand: its first lines read, then closed as a page that goes closes it."""

    def __init__(self, port, path, host="127.0.0.1"):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.sock.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\n\r\n".encode())
        self.fp = self.sock.makefile("rb")
        self.head = []
        while (line := self.fp.readline().decode().rstrip("\r\n")):
            self.head.append(line)

    def event(self) -> str:
        """The next event's name."""
        while True:
            line = self.fp.readline().decode()
            if not line:
                return ""
            if line.startswith("event: "):
                return line[7:].strip()

    def rest(self) -> bytes:
        """All the rest, until the server ends it."""
        return self.fp.read()

    def close(self):
        self.fp.close()
        self.sock.close()


class RoutesTest(unittest.TestCase):
    def test_every_route_says_what_it_answers(self):
        listed = app.routes()
        self.assertGreater(len(listed), 35)             # (the apps' own routes are on their own origins)
        for methods, path, doc in listed:
            self.assertTrue(doc, f"{methods} {path} has no docstring")
        paths = {p for _, p, _ in listed}
        for path in ("/api/home", "/api/stream", "/api/desktop", "/api/apps/guard", "/mcp/{actor}",
                     "/api/actors/{op:path}", "/api/apps/install"):
            self.assertIn(path, paths)
        for path in ("/api/terminal", "/api/apps/stream", "/api/apps/start", "/api/send", "/api/agent", "/api/ws",
                     "/api/chat", "/api/files", "/api/title"):         # the system tier's alone (step 15.0)
            self.assertNotIn(path, paths)
        self.assertFalse([p for p in paths if p.startswith("/api/edit/")])   # the Editor app's, on its own origin

    def test_the_command_lists_them(self):
        from application_layer.server.__main__ import main
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["--routes"]), 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), len(app.routes()))
        self.assertRegex(next(x for x in lines if " /api/home " in x), r"^GET +/api/home +data\.home\(\)")

    def test_its_schema_can_be_made(self):
        schema = app.schema()                            # what the page's types are generated from (B2)
        self.assertIn("/api/home", schema["paths"])
        after = next(p for p in schema["paths"]["/api/apps/events"]["get"]["parameters"] if p["name"] == "after")
        self.assertEqual(after["schema"]["type"], "integer")
        out = io.StringIO()
        from application_layer.server.__main__ import main
        with redirect_stdout(out):
            self.assertEqual(main(["--openapi"]), 0)
        self.assertEqual(json.loads(out.getvalue()), json.loads(json.dumps(schema)))

    def test_the_query_is_read_as_the_page_s(self):
        self.assertEqual(app.first_values(b"a=1&b=&a=2&c=%20x"), b"a=1&c=+x")


class StreamsTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)                          # stopped before the home goes
        self.port = self.httpd.server_port
        self.work = tempfile.mkdtemp(dir=self.tmp.name)

    def open(self, path, host="127.0.0.1", port=None):
        s = Stream(port or self.port, path, host)
        self.addCleanup(s.close)
        self.assertIn(" 200 ", s.head[0])
        return s

    def post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        r = conn.getresponse()
        return r.status, json.loads(r.read())

    def test_asked_for_no_agent_it_sends_none(self):
        """The page follows each agent's detail through its `galaxia` (agents.view), and Chat's backend its
        conversation: the stream asked for no agent sends the home alone."""
        also = urllib.parse.quote(json.dumps([["g", "c2"]]))
        s = self.open(f"/api/stream?gatherer=g&channel=c1&also={also}&agent=0")
        self.assertEqual(s.event(), "home")

    def test_the_home_stream_lets_go_of_its_watch_and_its_thread_once_its_page_goes(self):
        s = self.open("/api/stream?gatherer=g&channel=c1")
        self.assertEqual([s.event(), s.event()], ["agent", "home"])
        self.assertTrue(until(lambda: waiting("next_events", "api/stream.py")))   # waits, in a thread, for a change
        self.assertEqual(len(self.httpd.hub.watches), 1)
        s.close()
        self.assertTrue(until(lambda: not self.httpd.hub.watches, 2))           # at once: not at its next write
        self.assertTrue(until(lambda: not waiting("next_events", "api/stream.py"), 2))

    def test_a_terminal_stream_lets_go_of_its_thread_once_its_page_goes(self):
        agent = agent_terminal(self)
        page = System(self.port)
        stream = page.call("agents.terminal", {"channel": agent, "cols": 80, "rows": 24})["stream"]
        self.assertIn("data", page.item(stream))
        self.assertTrue(until(lambda: waiting("after", "galaxia/utils/terminal/ptys.py")))   # waits, in a thread, for its output
        page.close()
        self.assertTrue(until(lambda: not waiting("after", "galaxia/utils/terminal/ptys.py"), 3))

    def test_an_editor_stream_leaves_its_file_once_its_page_goes(self):
        """A file a panel opened over its own connection (galaxia.docs.open: the test app Shelf's, which asks `docs`)
        left as the connection goes: its seat out of the file's room, nothing waiting on it."""
        path = os.path.join(self.work, "a.txt")
        with open(path, "w") as fh:
            fh.write("hello\n")
        h = self.httpd.app_host
        h._write_fn = insert_here
        self.hosts.append(h)
        env = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: installed([os.path.join(ROOT, "tests", "apps",
                                                                                         "shelf")])})
        env.start()
        self.addCleanup(env.stop)
        h.find()
        inst = h.open("shelf", "g", self.work)
        seat = Panel(port=int(h.origin("shelf").rsplit(":", 1)[1]), origin=h.origin("shelf"), instance=inst)
        self.addCleanup(seat.close)
        stream = seat.call("docs.open", {"path": path, "root": self.work, "client": 7})["stream"]
        seat.item(stream, "init")
        room = next(iter(self.httpd.docs.rooms.values()))
        self.assertEqual(len(room.conns), 1)
        self.assertTrue(next(iter(room.conns)).startswith("panel:shelf:"))     # the panel's own seat
        seat.close()
        self.assertTrue(until(lambda: not room.conns, 2))
        self.assertTrue(until(lambda: not waiting("take", "application_layer/server/app_docs.py"), 2))

    def app_subscribed(self) -> Panel:
        """A panel of the test app Notepad's (tests/apps/, found as the host looks again), its events subscribed to
        over its own connection (events.subscribe)."""
        h = self.httpd.app_host
        h._write_fn = insert_here
        self.hosts.append(h)
        env = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: os.path.join(ROOT, "tests", "apps")})
        env.start()
        self.addCleanup(env.stop)
        h.find()
        inst = h.open("notepad", "g", self.work)
        panel = Panel(port=int(h.origin("notepad").rsplit(":", 1)[1]), origin=h.origin("notepad"), instance=inst)
        self.addCleanup(panel.close)
        self.assertIn("stream", panel.call("events.subscribe", {"types": ["notepad.added"]}))
        return panel

    def test_an_app_s_stream_lets_go_of_its_subscription_once_its_page_goes(self):
        panel = self.app_subscribed()
        self.assertTrue(until(lambda: self.httpd.app_host.subs))
        panel.close()
        self.assertTrue(until(lambda: not self.httpd.app_host.subs, 2))

    def test_the_server_s_stop_ends_its_streams(self):
        stream, panel = self.open("/api/stream"), self.app_subscribed()
        self.assertEqual(stream.event(), "home")
        self.assertTrue(until(lambda: self.httpd.app_host.subs))
        start = time.time()
        self.httpd.shutdown()
        self.assertLess(time.time() - start, server.STOP_SECONDS)   # not kept waiting for them
        stream.sock.settimeout(5)
        stream.rest()                                   # ended: read to its end, not timed out
        self.assertEqual(self.httpd.hub.watches, set())
        self.assertTrue(until(lambda: not self.httpd.app_host.subs, 5))


#: The GET routes whose answers the page reads, each checked against the model it declares (its `response_model`).
DESCRIBED = ("/api/home", "/api/apps", "/api/apps/catalog", "/api/stream")
#: The system tier's answers no route gives since step 15.0, each checked against the model the schema describes it by
#: (app.py's ANSWERED_BY_CALLS); Chat's view and a turn's files, Chat's backend's (chat_turns.py), against theirs.
ANSWERED = {"agents.detail": models.Agent, "agents.context": models.Context, "agents.history": models.History,
            "agents.transcript": models.Transcript, "agents.event_parts": models.Event}


def declared(path: str):
    """The model the GET route `path` declares it answers (its `response_model`)."""
    return next(r.response_model for router in app.ROUTERS for r in router.routes
                if getattr(r, "path", None) == path and "GET" in (getattr(r, "methods", None) or ()))


class Described:
    """What checks a platform's answers against the models: each route's own, requested of the server it serves."""

    def same(self, model, value) -> None:
        """`model` takes `value` -- a field it says is always there that `value` lacks, or one of another type, fails
        it -- and gives it back as it was (its keys, their order aside; not a number made a float)."""
        adapter = TypeAdapter(model)
        got = adapter.dump_python(adapter.validate_python(value), exclude_unset=True, by_alias=True, mode="json")
        self.assertEqual(json.dumps(got, sort_keys=True), json.dumps(value, sort_keys=True))

    def get(self, path: str):
        """GET `path` of the served platform: its JSON, checked against its route's model."""
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=30)
        try:
            conn.request("GET", path)
            r = conn.getresponse()
            body = r.read()
        finally:
            conn.close()
        self.assertEqual(r.status, 200, body[:300])
        value = json.loads(body)
        with self.subTest(path=path):
            self.same(declared(path.split("?")[0]), value)
        return value

    def answered(self, call: str, args: dict):
        """`call` asked of the served platform's system tier, on the page's own connection: its value, checked against
        its model (ANSWERED)."""
        with System(self.httpd.server_port) as page:
            value = page.value(call, args)
        with self.subTest(call=call):
            self.same(ANSWERED[call], value)
        return value

    def turns(self, model, got: dict) -> dict:
        """What Chat's backend made (chat_turns.py, through the served platform's app host), checked against `model`."""
        self.assertNotIn("error", got)
        self.same(model, got)
        return got

    def stream(self, query: str) -> dict:
        """The stream's first events -- `agent`, `home` -- each checked as its event's field of the stream's model."""
        s = Stream(self.httpd.server_port, "/api/stream?" + query)
        got, name = {}, None
        try:
            while len(got) < 2:
                line = s.fp.readline().decode()
                if line.startswith("event: "):
                    name = line[7:].strip()
                elif line.startswith("data: ") and name:
                    got[name] = json.loads(line[6:])
        finally:
            s.close()
        for name, value in got.items():
            with self.subTest(event=name):
                self.same(declared("/api/stream"), {name: value})
        return got

    def check_every_route(self, gatherer: str) -> None:
        """Every route the page reads, for each of the gatherer's actors; and their {error}, of a gatherer with none."""
        q = urllib.parse.quote
        home = self.get("/api/home")
        actors = next(g for g in home["gatherers"] if g["name"] == gatherer)["agents"]
        self.assertTrue(actors)
        read = turned = False
        host = self.httpd.app_host
        for a in actors:
            at = f"gatherer={gatherer}&channel={q(a['channel'])}"
            of = {"group": gatherer, "channel": a["channel"]}
            agent = self.answered("agents.detail", of)
            if agent["reads"]:
                read = True
                self.answered("agents.context", {"group": gatherer, "read": agent["reads"][-1]["read_id"]})
            self.turns(models.ChatView, chat_turns.view(host, gatherer, a["channel"]))    # (Chat's backend's)
            files = self.turns(models.Files, chat_turns.files(host, gatherer, a["channel"]))
            if files["turns"]:
                turned = True
                self.turns(models.Files, chat_turns.files(host, gatherer, a["channel"], 0))
            self.answered("agents.transcript", of)
            self.answered("agents.history", {**of, "first": 1})
            self.assertEqual(set(self.stream(at)), {"agent", "home"})
        self.assertTrue(read and turned)                 # a call's context, and a turn's files, among them
        self.answered("agents.event_parts", {"group": gatherer, "row": 1})
        for call, args in (("agents.detail", {}), ("agents.transcript", {}), ("agents.history", {"first": 1})):
            self.answered(call, {"group": "nope", "channel": "c1", **args})    # one log: any group's name reads it
        self.get(f"/api/apps?gatherer={gatherer}")
        self.get("/api/apps")
        catalog = self.get("/api/apps/catalog")
        self.assertTrue(catalog["installed"] and catalog["available"])


def with_apps(test) -> None:
    """A test app installed (tests/apps/notepad, on GALAXIA_APPS_PATH) and one of Galaxia's index to install (the test's
    index): the Apps page's every kind of answer."""
    index = os.path.join(tempfile.mkdtemp(), "index.toml")
    test.addCleanup(lambda: os.path.exists(index) and os.remove(index))
    with open(index, "w") as fh:
        fh.write('[[apps]]\nname = "pager"\nlabel = "Pager"\nsource = "file:///nowhere/pager"\ndefault = true\n')
    env = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: installed([os.path.join(ROOT, "tests", "apps",
                                                                                           "notepad")]),
                                                "GALAXIA_APPS_INDEX": index})
    env.start()
    test.addCleanup(env.stop)


class ModelsTest(Described, HomeBase):
    """Each model takes the answers it describes, as the server sends them, and gives each back as it was: it changes
    nothing of the JSON, and every field it says is always there is."""

    def setUp(self):
        super().setUp()
        with_apps(self)
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)

    def test_the_models_describe_the_answers_as_they_are(self):
        self.check_every_route("g")

    def test_an_answer_short_of_a_field_said_to_be_there_fails(self):
        home = json.loads(json.dumps(self.httpd.home_view()))
        self.same(models.Home, home)

        def actor(h):
            return h["gatherers"][0]["agents"][0]
        for change in (lambda h: actor(h).pop("status"),                  # a field always there, left out
                       lambda h: actor(h).update(events="three"),         # of another type
                       lambda h: actor(h).update(name={"by": "user"}),    # a field of a field's, left out
                       lambda h: h.pop("app_groups")):
            broken = json.loads(json.dumps(home))
            change(broken)
            with self.assertRaises(ValidationError):
                models.Home.model_validate(broken)

    def test_each_route_the_page_reads_declares_its_model(self):
        for path in DESCRIBED:
            self.assertIsNotNone(declared(path), path)
        schema = app.schema()
        listed = schema["paths"]["/api/apps"]["get"]["responses"]
        self.assertEqual(list(listed), ["200"])          # not FastAPI's 422: a request it finds invalid is a 404 here
        self.assertEqual(listed["200"]["content"]["application/json"]["schema"], {"$ref": "#/components/schemas/Apps"})
        for name in ("AgentDetail", "ReadItems", "AgentHistory", "Transcript", "EventInParts", "ChatView", "Files"):
            self.assertIn(name, schema["components"]["schemas"])    # the system tier's answers, described alone
        self.assertNotIn("HTTPValidationError", schema["components"]["schemas"])
        events = schema["paths"]["/api/stream"]["get"]["responses"]["200"]["content"]
        self.assertEqual(events, {"text/event-stream": {"schema": {"$ref": "#/components/schemas/Stream"}}})


class WebHomeModelsTest(Described, unittest.TestCase):
    """The same on the browser tests' home (tests/web_home.py): a Claude Code and a Codex actor, each the conversation of
    its harness's newest recorded session, with a recap and a name."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        saved = paths.HOME, paths.TRACE_DIR, platform_home.GALAXIA
        self.addCleanup(tmp.cleanup)
        self.addCleanup(lambda: (setattr(paths, "HOME", saved[0]), setattr(paths, "TRACE_DIR", saved[1]),
                                 platform_home.point_at(saved[2])))
        with redirect_stdout(io.StringIO()):
            web_home.build(os.path.join(tmp.name, "home"))
        with_apps(self)
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.httpd.shutdown(), self.httpd.server_close()))   # before the home goes

    def test_the_models_describe_the_answers_as_they_are(self):
        self.check_every_route(web_home.GATHERER)


if __name__ == "__main__":
    unittest.main()
