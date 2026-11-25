"""What galaxia_app 1.2 adds, through a real dashboard, with Notepad (tests/apps/notepad: a Python package): its panels
opening and closing told its backend, and the panel a request (X-Galaxia-Panel) or a tool call came from; a stream of
frames relayed to the panel; its settings kept, checked, listed on the Apps page, taken from config.toml the first
time, and told its backend and its panels; data.home; events.subscribe by channel; Busy as the protocol says it; the
panel library at /_galaxia/; a panel-answered tool called as an agent (Dashboard.panel_tool); and Notepad's own tests,
importing it by its package's name."""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.testing import Dashboard, HomeBase, Panel, until  # noqa: E402
from application_layer.app_kit import AppError  # noqa: E402
from galaxia_app import frames  # noqa: E402

NOTEPAD = os.path.join(ROOT, "tests", "apps", "notepad")


class NotepadTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.d = Dashboard(apps=[NOTEPAD]).within(self)
        self.folder = tempfile.mkdtemp(dir=self.tmp.name)
        self.inst = self.d.open("notepad", "g", self.folder)

    def count(self, headers=None):
        return self.d.app_get("notepad", self.inst, "count", headers=headers)

    def test_its_panels_opening_and_closing_and_what_each_asked(self):
        self.assertEqual(self.count()["panels"], 0)
        p = Panel(self.d, "notepad", self.inst)
        self.assertTrue(p.id)
        self.assertTrue(until(lambda: self.count()["panels"] == 1))          # its backend told (panels.on_open)
        q = Panel(self.d, "notepad", self.inst)
        self.assertTrue(until(lambda: self.count()["panels"] == 2))
        p.close()
        self.assertTrue(until(lambda: self.count()["panels"] == 1))          # and of one gone (panels.on_close)
        q.close()
        self.assertTrue(until(lambda: self.count()["panels"] == 0))

    def test_a_request_names_its_panel_only_if_it_is_one_of_the_instance_s(self):
        from application_layer.dashboard.api import apps as api_apps, panel_socket
        seen = []
        real = self.d.host.request
        self.d.host.request = lambda *a: (seen.append(dict(a[4])), real(*a))[1]
        self.addCleanup(setattr, self.d.host, "request", real)
        with Panel(self.d, "notepad", self.inst) as p:
            self.assertTrue(panel_socket.opened("notepad", self.inst.id, p.id))
            self.count(p.headers)
            self.count({"X-Galaxia-Panel": "0" * 16})                       # no such panel: none named
            self.d.app_ask("notepad", self.inst, "GET", "count?_panel=forged")   # the page's own: never taken
        self.assertEqual(seen[0].get("_panel"), p.id)
        self.assertNotIn("_panel", seen[1])
        self.assertNotIn("_panel", seen[2])
        self.assertEqual(api_apps.PANEL_HEADER, "x-galaxia-panel")

    def test_a_tool_the_panel_calls_names_its_panel(self):
        from application_layer.app_kit import ToolResult
        got = []
        backend = self.d.host.backend("notepad")
        real = backend.call
        backend.call = lambda i, t, a, caller: (got.append(caller), real(i, t, a, caller))[1]
        self.addCleanup(setattr, backend, "call", real)
        with Panel(self.d, "notepad", self.inst) as p:
            said = p.call("tools.call", {"tool": "add", "args": {"text": "from the panel"}})
        self.assertEqual(said["value"]["content"], ToolResult.text("kept: from the panel").content)
        self.assertEqual((got[0].channel, got[0].panel), (None, p.id))

    def test_a_stream_of_frames_relayed_as_it_comes(self):
        status, body, headers = self.d.app_ask("notepad", self.inst, "GET", "frames?n=3")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "application/vnd.galaxia.frames")
        self.assertEqual(frames.decode(body), [({"n": 0}, b"\x00"), ({"n": 1}, b"\x00\x01"),
                                               ({"n": 2}, b"\x00\x01\x02"), ({"done": True}, None)])

    def test_routes_answer_json_and_refusals_by_kind(self):
        status, got, _ = self.d.app_ask("notepad", self.inst, "POST", "remind", {"after": "soon"})
        self.assertEqual((status, got["error"]), (400, "invalid"))
        status, got, _ = self.d.app_ask("notepad", self.inst, "POST", "remind", b"{nope")
        self.assertEqual((status, got["error"]), (400, "invalid"))
        status, got, _ = self.d.app_ask("notepad", self.inst, "POST", "remind?after=0&text=tea")   # a link's query
        self.assertEqual((status, got), (200, {"in": 0.0}))

    def test_its_settings_kept_checked_listed_and_told(self):
        listed = next(a for a in self.d.get("/api/apps/catalog")["installed"] if a["name"] == "notepad")
        self.assertEqual([(x["name"], x["type"], x["value"]) for x in listed["settings"]],
                         [("remind_after", "choice", "5"), ("tell_agents", "boolean", True)])
        with Panel(self.d, "notepad", self.inst) as p:
            self.assertEqual(p.call("settings.get")["value"], {"remind_after": "5", "tell_agents": True})
            now = self.d.set_settings("notepad", remind_after="30")
            self.assertEqual(now, {"remind_after": "30", "tell_agents": True})
            self.assertEqual(p.asked("settings_changed"), {"settings": now})            # its panels told
        self.assertTrue(until(lambda: self.d.app_ask("notepad", self.inst, "POST", "remind", {"text": "x"})[1]
                              == {"in": 30.0}))                                         # and its backend
        for bad in ({"remind_after": "7"}, {"tell_agents": "yes"}, {"colour": "red"}):
            status, got, _ = self.d.ask("POST", "/api/apps/settings", {"app": "notepad", "settings": bad})
            self.assertEqual(status, 400, (bad, got))
        with open(os.path.join(os.environ["AG_HOME"], "dashboard", "app_settings.json")) as fh:
            self.assertEqual(json.load(fh)["notepad"]["settings"], {"remind_after": "30"})

    def test_a_setting_taken_from_config_toml_the_first_time(self):
        from application_layer.dashboard import app_settings
        from galaxia_app.manifest import parse
        m = parse({"name": "carried", "settings": [{"name": "browser", "type": "choice", "choices": ["chrome", "edge"],
                                                   "from_config": "dashboard.browser"},
                                                  {"name": "wake", "type": "boolean", "from_config": "dashboard.wake"}]})
        with open(os.path.join(os.environ["AG_HOME"], "config.toml"), "a") as fh:
            fh.write('\n[dashboard]\nbrowser = "edge"\nwake = "often"\n')
        self.assertEqual(app_settings.values_of(m), {"browser": "edge", "wake": False})   # one it can't take: its default
        with open(os.path.join(os.environ["AG_HOME"], "config.toml"), "a") as fh:
            fh.write('\n[other]\nx = 1\n')
        self.assertEqual(app_settings.set_values(m, {"wake": True}), {"browser": "edge", "wake": True})
        self.assertEqual(app_settings._read()["carried"]["settings"], {"browser": "edge", "wake": True})

    def test_the_home_and_a_subscription_by_channel(self):
        from application_layer.dashboard.apps import calls
        from home_kit import home
        self.assertEqual(calls.serve(self.d.host, "notepad", "data.home", {}), home.HOME)
        self.d.host.attach("g", self.inst.id, "c1")
        self.d.host.attach("g", self.inst.id, "c2")
        sub, leave = self.d.host.subscribe("notepad", self.inst, ["context_stream"], 0, messages=False, channel="c1")
        self.addCleanup(leave)
        self.d.host.insert("notepad", self.inst, [{"type": "context_stream", "payload": {
            "stream": "Notepad", "author": "x", "text": "to c2"}}], "c2")
        self.d.host.insert("notepad", self.inst, [{"type": "context_stream", "payload": {
            "stream": "Notepad", "author": "x", "text": "to c1"}}], "c1")
        said = []
        deadline = time.time() + 10
        while time.time() < deadline and not any("to c1" in s for s in said):
            try:
                kind, value = sub.queue.get(timeout=0.5)
            except Exception:  # noqa: BLE001 - nothing yet
                continue
            if kind == "event":
                said.append(value["payload"]["text"])
        self.assertIn("to c1", said)
        self.assertNotIn("to c2", said)
        with self.assertRaises(AppError):
            self.d.host.subscribe("notepad", self.inst, ["context_stream"], 0, channel="nobody")

    def test_busy_said_as_the_protocol_says_it(self):
        from application_layer.dashboard.apps import calls, process
        self.assertEqual(calls.kind_of(AppError("its terminal is busy", 409, kind="busy")), "busy")
        self.assertEqual(calls.kind_of(AppError("not yours", 409)), "refused")
        self.assertEqual(process.STATUS["busy"], 409)

    def test_the_panel_library_at_galaxia(self):
        port = int(self.d.origin("notepad").rsplit(":", 1)[1])
        for path, kind in (("/_galaxia/galaxia.js", "text/javascript"), ("/_galaxia/kit.js", "text/javascript"),
                           ("/_galaxia/kit.css", "text/css"), ("/_galaxia/galaxia.d.ts", "text/plain"),
                           ("/_galaxia/kit.d.ts", "text/plain"), ("/_ag/galaxia.js", "text/javascript"),
                           ("/_ag/lib/kit.js", "text/javascript")):
            status, body, headers = self.d.ask("GET", path, port=port)
            self.assertEqual(status, 200, path)
            self.assertTrue(headers["content-type"].startswith(kind), (path, headers["content-type"]))
        self.assertEqual(self.d.ask("GET", "/_galaxia/galaxia.js", port=port)[1],
                         self.d.ask("GET", "/_ag/galaxia.js", port=port)[1])

    def test_a_tool_its_panel_answers_called_as_an_agent(self):
        mine = self.d.open("notepad", "g", tempfile.mkdtemp(dir=self.tmp.name), channel="c1")   # in c1's task
        self.inst = mine
        with Panel(self.d, "notepad", self.inst) as p:
            p.handle("panel_tool", lambda args: f"picked for {args['caller']['channel']}")
            with p.serving():
                got = self.d.panel_tool("notepad", self.inst, "picked", {}, caller="c1")
        self.assertEqual(got, {"content": [{"type": "text", "text": "picked for c1"}], "isError": False})
        got = self.d.panel_tool("notepad", self.inst, "picked", {}, caller="c1", wait=0.3)     # no panel open
        self.assertTrue(got["isError"])

    def test_the_old_insert_route_and_the_object_s_calls_need_context_for_the_context_types(self):
        self.d.host.attach("g", self.inst.id, "c1")
        event = {"type": "context_stream", "payload": {"stream": "Notepad", "author": "the user", "text": "hi"}}
        status, said, _ = self.d.ask("POST", "/api/apps/insert", {"app": "notepad", "gatherer": "g",
                                                                  "instance": self.inst.id, "events": [event],
                                                                  "channel": "c1"})
        self.assertEqual(status, 200, said)                                   # notepad asks `context`
        with open(os.path.join(NOTEPAD, "app.toml")) as fh:
            self.assertIn("context = true", fh.read())


class NotepadOwnTest(HomeBase):
    def test_its_own_tests_import_it_by_its_package_s_name(self):
        env = {**os.environ, "PYTHONPATH": os.path.join(ROOT, "application_layer", "galaxia_app")}
        done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=NOTEPAD,
                              capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertIn("OK", done.stderr)

