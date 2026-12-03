"""The host's side of an app, on the test apps (tests/apps/: Notepad, Scribe, Shelf -- processes of their own, written with
galaxia_app), no other app found: the gateway's tools and instructions given to an app's
agent alone, the guard on its files and the hook that asks it; an app's own agent started from the page's menu or by the
coordinator agent, and named after its app; its mark; the files shared live given only to an app that asks; the
libraries the platform shares with panels; and the desktop app's link, handed to the app that asks native_view, each
message tagged with it."""
import http.client
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import tomllib
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from wsproto import ConnectionType, WSConnection  # noqa: E402
from wsproto.events import AcceptConnection, CloseConnection, RejectConnection, Request, TextMessage  # noqa: E402

from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.service.handlers.ports import ApplicationPort  # noqa: E402
from galaxia.agents.service import actors as coordination  # noqa: E402
from galaxia.agents.service import listing as view_actors  # noqa: E402
from galaxia.agents.execution.runtime import sessions  # noqa: E402
from galaxia.agents.model.agent import Agent  # noqa: E402
from galaxia.agents.knowledge import feed  # noqa: E402
from application_layer.server import (app_agents, app_host, application_side, desktop, own_agents, server,  # noqa: E402
                                         task_links, tool_gateway)
from application_layer.testing import until  # noqa: E402
from application_layer.testing.system import System  # noqa: E402
from test_platform import HomeBase  # noqa: E402
from test_platform_app_host import insert_here, launched  # noqa: E402

APPS = os.path.join(ROOT, "tests", "apps")
GUARD = os.path.join(ROOT, "galaxia", "agents", "execution", "runtime", "edit_guard.py")      # the agent layer's, the app's url asked


class Hosted(HomeBase):
    """An AppHost on the test's home (group `g`), the test apps alone found, a folder to work in."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {app_host.PATH_ENV: APPS})
        env.start()
        self.addCleanup(env.stop)
        self.root = os.path.join(os.path.realpath(self.tmp.name), "work")
        os.makedirs(os.path.join(self.root, "src"))
        with open(os.path.join(self.root, "draft.scribe"), "w") as fh:
            fh.write("a line\n")
        self.host = self.new_host()

    def new_host(self):
        h = app_host.AppHost(0, write=insert_here)
        self.addCleanup(h.close)
        self.hosts.append(h)                                # closed before the home goes (HomeBase's tearDown)
        return h


class GatewayTest(Hosted):
    """Only an agent attached to an app's instance is given its tools, its instructions and its guard."""

    def setUp(self):
        super().setUp()
        saved = tool_gateway.HOST, tool_gateway.ORIGIN
        tool_gateway.HOST, tool_gateway.ORIGIN = self.host, "http://127.0.0.1:4999"
        self.addCleanup(lambda: setattr(tool_gateway, "HOST", saved[0]) or setattr(tool_gateway, "ORIGIN", saved[1]))
        self.inst = self.host.open("scribe", "g", self.root)

    def test_its_tools_and_instructions_for_its_agent_alone(self):
        self.assertNotIn("scribe_write", {t["name"] for t in tool_gateway.tools("g", ("c1",))})
        task_links.link("g", self.inst.id, "c1")
        self.assertIn("scribe_write", {t["name"] for t in tool_gateway.tools("g", ("c1",))})
        self.assertNotIn("scribe_write", {t["name"] for t in tool_gateway.tools("g", ("c2",))})
        said = tool_gateway.instructions("g", channels=("c1",))
        self.assertIn("- Scribe (scribe):", said)                              # listed, as every app installed is
        self.assertNotIn("scribe_write keeps a line", said)                    # its own words: its agent's instructions
        rows = [{"session_id": "c1", "gatherer": "g", "cwd": self.root, "harness": "claude"}]
        got = tool_gateway.call(rows, "c1", "scribe_write", {"text": "kept by its agent"})
        self.assertEqual(got["content"][0]["text"], "wrote: kept by its agent")
        refused = tool_gateway.call([{**rows[0], "session_id": "c2"}], "c2", "scribe_write", {"text": "no"})
        self.assertTrue(refused["isError"])

    def test_claude_code_gets_the_tools_the_instructions_and_the_guard(self):
        task_links.link("g", self.inst.id, "c1")
        s = {"session_id": "c1", "gatherer": "g", "harness": "claude", "cwd": self.root,
             "role": app_agents.role("scribe", self.inst.id)}
        args = launched(s)
        cfg = json.loads(args[args.index("--mcp-config") + 1])
        self.assertTrue(cfg["mcpServers"]["ag-apps"]["url"].endswith("/mcp/c1"))
        self.assertIn("scribe_write keeps a line", args[args.index("--append-system-prompt") + 1])
        hook = json.loads(args[args.index("--settings") + 1])["hooks"]["PreToolUse"][0]
        self.assertEqual(hook["matcher"], "Edit|Write|MultiEdit|NotebookEdit")
        self.assertIn("edit_guard.py", hook["hooks"][0]["command"])          # the agent layer's guard, run for
        self.assertTrue(hook["hooks"][0]["command"].endswith(" claude"))         # its harness
        self.assertIn("/api/apps/guard?gatherer=g&channel=c1", hook["hooks"][0]["command"])
        started = sessions.Sessions(contributions=tool_gateway.PROVIDER)   # as the server's sessions are
        self.addCleanup(started.close)
        self.assertEqual(started.extra_args(Agent.from_session(s)), args)  # what its harness is started with
        other = launched({"session_id": "c2", "gatherer": "g", "harness": "claude", "cwd": self.root})
        self.assertNotIn("--append-system-prompt", other)                  # not attached: none of it
        self.assertNotIn("--settings", other)
        self.assertIn("scribe_write", self.host.guard("g", "c1", os.path.join(self.root, "draft.scribe")))
        self.assertIsNone(self.host.guard("g", "c1", os.path.join(self.root, "notes.md")))
        self.assertIsNone(self.host.guard("g", "c2", os.path.join(self.root, "draft.scribe")))   # not its agent

    def test_an_app_with_no_guard_gives_its_agent_no_hook(self):
        notepad = self.host.open("notepad", "g", self.root)
        task_links.link("g", notepad.id, "c2")
        args = launched({"session_id": "c2", "gatherer": "g", "harness": "claude", "cwd": self.root})
        self.assertIn("--mcp-config", args)
        self.assertNotIn("--settings", args)                               # no guard: it edits no files

    def test_codex_gets_them_as_its_config(self):
        task_links.link("g", self.inst.id, "c3")
        args = launched({"session_id": "c3", "gatherer": "g", "harness": "codex", "cwd": self.root})
        parsed = {}
        for one in [args[i + 1] for i, a in enumerate(args) if a == "-c"]:
            parsed.update(tomllib.loads(one))
        self.assertTrue(parsed["mcp_servers"]["ag-apps"]["url"].endswith("/mcp/c3"))
        self.assertIn("scribe_write keeps a line", parsed["developer_instructions"])


class GuardScriptTest(unittest.TestCase):
    def test_the_guard_asks_the_platform_and_refuses_as_the_harness_has_it(self):
        """The guard as Claude Code's hook runs it: the path from the hook's input, asked of the platform, and the
        refusal in the hook's own words; a path not asked about, or a platform it cannot reach, lets the edit go."""
        from http.server import BaseHTTPRequestHandler, HTTPServer
        asked = []

        class Guard(BaseHTTPRequestHandler):
            def do_POST(self):
                path = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["path"]
                asked.append((self.path, path))
                body = json.dumps({"deny": "open in Scribe" if path.endswith("draft.scribe") else None}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), Guard)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        url = f"http://127.0.0.1:{srv.server_port}/api/apps/guard?gatherer=g&channel=c1"

        def run(given, where=url):
            return subprocess.run([sys.executable, GUARD, where, "claude"], input=json.dumps(given),
                                  capture_output=True, text=True, timeout=30)
        got = run({"tool_name": "Edit", "tool_input": {"file_path": "/w/draft.scribe"}})
        self.assertEqual(json.loads(got.stdout)["hookSpecificOutput"]["permissionDecisionReason"], "open in Scribe")
        self.assertEqual(run({"tool_name": "Write", "tool_input": {"file_path": "/w/notes.md"}}).stdout, "")
        self.assertEqual(asked[0], ("/api/apps/guard?gatherer=g&channel=c1", "/w/draft.scribe"))
        gone = run({"tool_input": {"file_path": "/w/draft.scribe"}}, "http://127.0.0.1:9/guard")
        self.assertEqual((gone.returncode, gone.stdout), (0, ""))


class StartTest(Hosted):
    """An app's own agent, and a new instance of it, from the page's menu or the coordinator agent's
    `galaxia actors new --<app>`."""

    def setUp(self):
        super().setUp()
        self.started = sessions.Sessions()
        self.addCleanup(self.started.close)
        self.agents = LocalAgentAPI(AgentParts(sessions=self.started, hub=feed.Hub()))
        self.host.agent_api = self.agents               # as the server's host has it: `galaxia actors new` starts by it

    def test_its_agent_is_a_session_on_its_folder_attached_to_it_and_named_after_it(self):
        named = queue.Queue()
        with mock.patch.object(app_agents, "NAME_WAIT", 0), \
                mock.patch.object(self.agents, "rename", lambda c, n, group: named.put((group, c, n))):
            s, inst = app_agents.start(self.agents, self.host, "scribe", "g", self.root, "claude")
            self.assertEqual(named.get(timeout=5), ("g", s["session_id"], "Scribe · work"))   # [agent] name
        self.assertEqual((json.loads(s["role"]), s["cwd"]), ({"app": "scribe", "key": inst.id}, self.root))
        self.assertEqual(self.host.agents_of(inst), [s["session_id"]])
        self.assertEqual(app_agents.role_of(s), ("scribe", inst.id))
        self.assertEqual(own_agents.of(s["session_id"]), ("scribe", inst.id))   # the app host's record: the platform's
        self.assertIsNone(self.agents.session(s["session_id"])["role"])          # no role of the agent layer's
        with self.assertRaises(Exception):
            app_agents.start(self.agents, self.host, "scribe", "g", os.path.join(self.root, "nope"), "claude")
        with self.assertRaises(Exception):                                # an app that offers no agent
            app_agents.start(self.agents, self.host, "notepad", "g", self.root, "claude")

    def test_the_coordinator_agent_starts_one(self):
        saved = tool_gateway.HOST
        tool_gateway.HOST = self.host
        self.addCleanup(setattr, tool_gateway, "HOST", saved)
        crew = coordination.Coordination(self.started, watch=False,
                                         application=ApplicationPort(application_side.ApplicationSide()),
                                         records=view_actors.Records())
        self.assertEqual(sorted(crew.starters()), ["scribe"])            # of the apps found, the one that offers one
        with mock.patch.object(app_agents, "_name", lambda *a: None):
            row, made = crew._new_with_app("scribe", "g", self.root, "claude", None, "The paper")
        self.assertEqual((made["root"], own_agents.of(row.id)[0], row.role), (self.root, "scribe", None))


class OwnAgentsTest(StartTest):
    """An app's own agent once attachments are the platform's (DESIGN.md, "Step 20c", "Attachments: the platform's"):
    the agent layer's rows from before -- its table's `app` and `app_instance`, or an older role kept as JSON -- read
    once, as the platform starts, into the app host's own records (own_agents.py); the agent still reaching its instance
    through its task, never a role; the page shown it by its role, as before."""

    def legacy(self, channel, app, instance, split=True):
        """`channel`, a session the agent layer started for `app`'s `instance` before the platform kept such records --
        its row, and the platform's record of it as step 21's home move puts it (own_agents: from the row's `app` and
        `app_instance`, or `split` False, its role as JSON)."""
        from galaxia.agents.execution.runtime import agents as agents_table
        from galaxia.agents import db as agent_db
        conn = agent_db.write(agents_table.TABLE)
        try:
            conn.execute("INSERT INTO sessions (session_id, group_name, harness, cwd, permission_mode, created_at, status) "
                         "VALUES (?, 'g', 'claude', ?, 'auto', ?, 'stopped')",
                         (channel, self.root, "2026-11-30T00:00:0%d+00:00" % len(channel)))
        finally:
            conn.close()
        own_agents.put(channel, app, instance)

    def test_the_agent_layer_s_rows_from_before_are_the_host_s_once_it_starts(self):
        from application_layer.server import access, tasks
        from application_layer.server.views import home as views_home
        mock.patch.object(tool_gateway, "HOST", self.host).start()      # (the server's host: access reads its apps)
        self.addCleanup(mock.patch.stopall)
        scribe = self.host.open("scribe", "g", self.root)
        quill = self.host.open("shelf", "g", self.root)
        self.legacy("c1", "scribe", scribe.id)                           # (its row's columns)
        self.legacy("c2", "shelf", quill.id, split=False)                # (an older row: its role, as JSON)
        self.assertEqual([r.agent.role for r in self.started.list()], [None, None])   # no role of the agent layer's
        app_agents.adopt_all(self.agents, self.host)                     # as the server starts
        self.assertEqual(own_agents.every(), {"c1": ("scribe", scribe.id), "c2": ("shelf", quill.id)})
        for channel, inst in (("c1", scribe), ("c2", quill)):
            row = self.agents.session(channel)
            with self.subTest(channel):
                self.assertIsNotNone(access.why(row, inst))      # it reaches its instance: its task, or its group's
                if channel == "c1":                              # (Scribe a task's app: in its task, attached)
                    self.assertIn(channel, self.host.agents_of(inst))
                    self.assertEqual(tasks.of("g")["tasked"].get(channel),
                                     tasks.of("g")["tasked"].get("app:" + inst.id))
                else:                                            # (Shelf the group's: in no task, every agent's)
                    self.assertEqual(access.why(row, inst), access.GROUP_WHY)
                self.assertIsNone(row["role"])                   # never through a role
                self.assertEqual(json.loads(own_agents.said(dict(row))["role"]), {"app": inst.app, "key": inst.id})
        got = self.agents.home_agents()
        home = views_home.assembled(got, views_home.notices_of(self.agents, got))
        roles = {a["channel"]: a.get("role") for g in home["gatherers"] for a in g["agents"]}
        self.assertEqual(roles, {"c1": own_agents.role("scribe", scribe.id), "c2": own_agents.role("shelf", quill.id)})
        app_agents.adopt_all(self.agents, self.host)                     # again, as at the next start: nothing new
        self.assertEqual(len(own_agents.every()), 2)

    def test_galaxia_actors_names_an_app_s_own_agent_by_its_app(self):
        """The application's `app_agents` (application_side.py: own_agents.py's, of the apps the host runs), as the
        agent layer names each such agent wherever `galaxia actors` shows it (handlers/actors.py's `_labelled`)."""
        from application_layer.server import application_side
        from galaxia.agents.model.ports import NoApplication
        from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI
        with mock.patch.object(app_agents, "_name", lambda *a: None):
            s, inst = app_agents.start(self.agents, self.host, "scribe", "g", self.root, "claude")
        saved = tool_gateway.HOST
        tool_gateway.HOST = self.host
        self.addCleanup(setattr, tool_gateway, "HOST", saved)
        side = application_side.ApplicationSide()
        self.assertEqual(side.app_agents(), {s["session_id"]: {"name": "scribe", "label": "Scribe"}})
        coordination = mock.Mock(application=side)
        api = LocalAgentAPI(AgentParts(sessions=None, hub=None, coordination=coordination, application=NoApplication()))
        view = {"id": s["session_id"], "channel": s["session_id"], "gatherer_agent": False}
        got = api._labelled({"actors": [dict(view)], "to": dict(view)})
        self.assertEqual(got["to"]["app"], {"name": "scribe", "label": "Scribe"})
        self.assertTrue(got["to"]["scribe"])
        self.assertEqual(got["actors"][0]["app"], {"name": "scribe", "label": "Scribe"})


class NativeLinkTest(Hosted):
    """The desktop app's link, as the host hands it to the app that asks native_view: what it sends tagged with its
    name, what comes to it routed by the name it carries."""

    def native(self, host=None):
        r = (host or self.host).request("scribe", None, "GET", "native", {}, b"")
        return json.loads(r.body)["got"]

    def test_its_messages_are_tagged_and_the_desktop_app_s_routed(self):
        sent, closed = [], []
        got = self.host.native_link(sent.append, lambda: closed.append(1))
        self.assertTrue(until(lambda: sent))                          # Scribe asks for its targets as it takes it
        m = json.loads(sent[0])
        self.assertEqual((m["method"], m["app"]), ("Target.getTargets", "scribe"))
        got(json.dumps({"id": m["id"], "result": {"targetInfos": []}, "app": "notepad"}))   # another app's
        got(json.dumps({"id": m["id"], "result": {"targetInfos": []}, "app": "scribe"}))
        self.assertTrue(until(lambda: self.native() == [{"id": 1, "result": {"targetInfos": []}, "app": "scribe"}]))
        got(json.dumps({"id": 2, "result": {}}))                      # naming no app: the only one's that asks
        self.assertTrue(until(lambda: len(self.native()) == 2))
        got(None)                                                     # the link gone
        self.assertTrue(until(lambda: self.native()[-1:] == [None]))


class ServedBase(Hosted):
    """The test apps through the platform's server."""

    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)                          # stopped before the home goes
        self.port = self.httpd.server_port
        self.url = f"http://127.0.0.1:{self.port}"
        self.h = self.httpd.app_host

    def get(self, app, path, method="GET", body=None, origin=None):
        """A request to `app`'s own origin (its port: app_ports.py), or None: to the platform's."""
        port = int(self.h.origin(app).rsplit(":", 1)[1]) if app else self.port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        headers = {"Host": f"127.0.0.1:{port}", **({"Origin": origin} if origin else {}),
                   **({"Content-Type": "application/json"} if body is not None else {})}
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        return r.status, dict((k.lower(), v) for k, v in r.getheaders()), raw


class ServedTest(ServedBase):
    """An app's own agent from the page's menu, its mark, the files shared live given by its manifest alone, and the
    libraries panels share."""

    def test_a_new_one_and_its_agent_from_the_page_s_menu_and_its_mark(self):
        with mock.patch.object(app_agents, "_name", lambda *a: None), System(self.httpd.server_port) as page:
            status, got = page.ask("apps.start", {"app": "scribe", "group": "g", "cwd": self.root, "harness": "claude"})
        self.assertEqual(status, 200, got)
        self.assertEqual(json.loads(got["session"]["role"]), {"app": "scribe", "key": got["instance"]["id"]})
        self.assertEqual(self.h.agents_of(self.h.instance("g", got["instance"]["id"])), [got["session"]["session_id"]])
        status, headers, svg = self.get(None, "/apps/mark/scribe.svg")
        self.assertEqual((status, headers["content-type"]), (200, "image/svg+xml"))
        self.assertIn(b"#0F766E", svg)
        self.assertEqual(self.get(None, "/apps/mark/notepad.svg")[0], 404)        # an app with none
        self.assertEqual(self.get(None, "/apps/mark/nope.svg")[0], 404)

    def test_the_host_s_shared_files_are_an_app_s_by_its_manifest(self):
        shelf = self.h.open("shelf", "g", self.root)                      # it asks for them (capabilities.docs)
        status, _, raw = self.get("shelf", f"/api/w/g/{shelf.id}/listing")
        self.assertEqual(status, 200, raw)
        self.assertIn("src", [e["name"] for e in json.loads(raw)["entries"]])
        scribe = self.h.open("scribe", "g", self.root)                    # one that does not
        status, _, raw = self.get("scribe", f"/api/w/g/{scribe.id}/listing")
        self.assertEqual(status, 403, raw)
        self.assertIn(b"capabilities.docs", raw)

    def test_a_file_under_a_root_of_the_shared_files_is_served_with_its_own_headers_and_the_host_s(self):
        """Response.file_at naming a root (an app asking `docs`: Shelf's `raw`, as an editor serves a file of the folder
        it shows): served from disk, its own Content-Security-Policy (a sandbox) with the host's framing; outside the
        root, refused."""
        shelf = self.h.open("shelf", "g", self.root)
        with open(os.path.join(self.root, "d.svg"), "w") as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>')
        status, headers, raw = self.get("shelf", f"/api/w/g/{shelf.id}/raw{self.root}/d.svg")
        self.assertEqual(status, 200, raw)
        self.assertIn(b"<svg", raw)
        self.assertEqual(headers["content-type"], "image/svg+xml")
        csp = [p.strip() for p in headers["content-security-policy"].split(";")]
        self.assertEqual(csp[0], "sandbox")                                     # its own, first
        self.assertTrue(any(p.startswith("frame-ancestors") for p in csp))      # and the host's framing
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(headers["origin-agent-cluster"], "?1")
        self.assertEqual(self.get("shelf", f"/api/w/g/{shelf.id}/raw/etc/hosts")[0], 403)
        self.assertEqual(self.get("shelf", f"/api/w/g/{shelf.id}/raw{self.root}/none.svg")[0], 404)

    def test_a_blank_page_on_every_app_s_origin_framed_as_its_own(self):
        """/_galaxia/blank.html (the page loads it first on the origin of an app it places later: slots.ts): no script,
        framed and keyed by origin as the app's own pages are."""
        self.h.open("notepad", "g", self.root)
        status, headers, raw = self.get("notepad", "/_galaxia/blank.html")
        self.assertEqual(status, 200, raw)
        self.assertEqual(headers["content-type"], "text/html; charset=utf-8")
        self.assertEqual(headers["origin-agent-cluster"], "?1")
        self.assertTrue(headers["content-security-policy"].startswith("frame-ancestors"))
        self.assertNotIn(b"<script", raw)

    def test_the_kit_is_shared_with_every_panel_and_no_app_s_library(self):
        self.h.open("notepad", "g", self.root)
        for lib in ("kit.js", "kit.css"):
            self.assertEqual(self.get("notepad", f"/_galaxia/{lib}")[0], 200, lib)
        for gone in ("/_ag/galaxia.js", "/_ag/app.js", "/_ag/lib/kit.js", "/_ag/lib/kit.css", "/_ag/lib/marked.min.js",
                     "/_ag/lib/purify.min.js", "/_ag/lib/pdfjs/web/viewer.html", "/_ag/lib/fileedit/start.js",
                     "/_galaxia/fileedit/start.js", "/_galaxia/fileedit/pdfjs/web/viewer.html"):
            self.assertEqual(self.get("notepad", gone)[0], 404, gone)            # the old paths: gone
        for gone in ("/vendor/pdfjs/web/viewer.html", "/vendor/pdfjs/build/pdf.mjs"):   # the editor's pdf.js: its own
            self.assertEqual(self.get(None, gone)[0], 404, gone)                 # (galaxia-fileedit's), not the page's


class Socket:
    """The desktop app's WebSocket to /api/desktop, by hand."""

    def __init__(self, port: int, origin: str = ""):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.ws = WSConnection(ConnectionType.CLIENT)
        extra = [(b"origin", origin.encode())] if origin else []
        self.sock.sendall(self.ws.send(Request(host=f"127.0.0.1:{port}", target="/api/desktop", extra_headers=extra)))
        self.accepted, self.closed, self.got = None, None, []
        self._until(lambda: self.accepted is not None or self.closed is not None)

    def _until(self, done):
        while not done():
            data = self.sock.recv(1 << 16)
            self.ws.receive_data(data or None)
            for ev in self.ws.events():
                if isinstance(ev, AcceptConnection):
                    self.accepted = True
                elif isinstance(ev, RejectConnection):
                    self.accepted = False
                elif isinstance(ev, TextMessage):
                    self.got.append(json.loads(ev.data))
                elif isinstance(ev, CloseConnection):
                    self.closed = ev.code
            if not data:
                self.closed = self.closed or -1

    def say(self, text: str) -> None:
        self.sock.sendall(self.ws.send(TextMessage(data=text)))

    def wait_closed(self) -> int:
        self._until(lambda: self.closed is not None)
        return self.closed

    def next(self) -> dict:
        self._until(lambda: self.got or self.closed is not None)
        return self.got.pop(0)

    def close(self):
        self.sock.close()


class DesktopLinkTest(ServedBase):
    """The desktop app's link through the platform (/api/desktop): its token checked, then handed to the app that asks
    native_view, each message tagged with it."""

    def native(self):
        r = self.h.request("scribe", None, "GET", "native", {}, b"")
        return json.loads(r.body)["got"]

    def test_a_wrong_token_or_a_web_page_is_refused(self):
        wrong = Socket(self.port)
        wrong.say("not the token")
        self.assertEqual(wrong.wait_closed(), 1008)
        wrong.close()
        page = Socket(self.port, origin=f"http://127.0.0.1:{self.port}")   # a page's socket says where it is
        self.assertFalse(page.accepted)
        page.close()
        self.assertEqual(self.native(), [])                               # nothing reached the app

    def test_the_app_with_the_token_links_and_is_asked_by_the_app_that_asks_native_view(self):
        app = Socket(self.port)
        self.addCleanup(app.close)
        app.say(desktop.app_token())
        m = app.next()                                                    # Scribe asks for its targets at once
        self.assertEqual((m["method"], m["app"]), ("Target.getTargets", "scribe"))   # tagged with its name
        app.say(json.dumps({"id": m["id"], "result": {"targetInfos": []}, "app": "scribe"}))
        self.assertTrue(until(lambda: self.native() == [{"id": 1, "result": {"targetInfos": []}, "app": "scribe"}]))
        app.say(json.dumps({"id": 7, "result": {}}))                      # naming no app: the only one's
        self.assertTrue(until(lambda: len(self.native()) == 2))
        app.say(json.dumps({"id": 999, "result": {}, "app": "nosuch"}))   # another app's: no one's here
        app.close()                                                       # the app quit: its link gone
        self.assertTrue(until(lambda: self.native()[-1:] == [None]))
        self.assertEqual(len(self.native()), 3)


if __name__ == "__main__":
    unittest.main()
