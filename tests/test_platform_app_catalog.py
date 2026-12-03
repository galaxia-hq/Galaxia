"""The app manager's server side as the other parts meet it, in the Python server's own process (app_catalog.py;
api/app_catalog.py's routes, apps/manage_apps.py): what an app installed costs agents and its windows open (places/),
how it opens and what adding it to a task does, chosen through one route (apps/' app_settings.py), an app installed
from a folder and updated given to agents at once (gateway/), an agent's request answered and the agent told (apps/),
uninstalled with its windows put aside and back when it is installed again, a tool of an app gone refused saying why.
What is the installer's alone -- the catalog read again each time, Galaxia's index and its retry, the refusals,
`galaxia apps` -- is black-box now, on either server: test_app_installer.py (DESIGN.md, "Step 15", 15.9)."""

import json
import os
import sys
import threading
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.service.handlers.testing import parts as agent_parts  # noqa: E402
from application_layer.server import app_requests, app_settings, server, tool_gateway  # noqa: E402
from application_layer.installer import finding, installing  # noqa: E402
from application_layer.server.app_backend import Caller  # noqa: E402
from test_platform_app_host import NOTES, ROOT, HostBase, insert_here, write_app  # noqa: E402
import socket_mode  # noqa: E402
from session_rows import listed, listed_all  # noqa: E402

PAGER = (NOTES.replace('name = "notes"', 'name = "pager"').replace('label = "Notes"', 'label = "Pager"')
         .replace("notes.added", "pager.added").replace('instances = "per-folder"', 'instances = "many"'))
SLATE = (NOTES.replace('name = "notes"', 'name = "slate"').replace('label = "Notes"', 'label = "Slate"\nmark = "mark.svg"')
         .replace("notes.added", "slate.added"))
MARK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="12"/></svg>'

#: Galaxia's own apps of the screen's own places (a system slot: Chat's agent pane, the Monitor's overlay,
#: Notifications' corner, Groups' overlay, the Launcher's new tab, the Sidebar's side): the page's, not in the app
#: manager's catalog (the app host's `offered`).
SLOTTED = {"chat", "monitor", "notifications", "groups", "launcher", "sidebar"}


class CatalogTest(HostBase):
    def setUp(self):
        super().setUp()
        self.index = os.path.join(self.tmp.name, "index.toml")                 # Galaxia's index: the test's
        env = unittest.mock.patch.dict(os.environ, {"PYTHONPATH": ROOT, installing.INDEX_ENV: self.index})
        env.start()
        self.addCleanup(env.stop)
        self.own = finding.apps_dir(self.h_home())                             # the home's apps: one installed there
        folder = write_app(self.own, "slate", SLATE)
        with open(os.path.join(folder, "mark.svg"), "w") as fh:
            fh.write(MARK)
        self.src = write_app(os.path.join(self.tmp.name, "src"), "pager", PAGER)
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)
        self.port = self.httpd.server_port
        self.h = self.httpd.app_host
        tool_gateway.HOST = self.h
        self.addCleanup(setattr, tool_gateway, "HOST", None)

    def api(self, method, path, body=None):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        headers = {"Host": f"127.0.0.1:{self.port}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)

    def system(self, call, args=None):
        """The system tier's `call` (manage_apps: what Settings calls), as the compositor makes it -> (status, answer
        or {"error": why}), as the routes answered."""
        from application_layer.server.app_backend import AppError
        from application_layer.server.apps import calls, compositor
        try:
            return 200, calls.serve(self.h, compositor.PRINCIPAL, call, dict(args or {}), side="panel")
        except AppError as exc:
            return exc.status, {"error": str(exc)}

    def installed(self):
        return {a["name"]: a for a in self.api("GET", "/api/apps/catalog")[1]["installed"]}

    def on(self):
        return [m.name for m in tool_gateway.on("g")]

    def test_each_app_installed_says_what_agents_get_what_it_costs_and_its_windows(self):
        i = self.h.open("notes", "g", self.folder)
        got = self.installed()
        self.assertEqual(set(got), {"notes", "slate", *finding.shipped()} - SLOTTED)  # (and Galaxia's own -- but Chat
        #                                                     and the Monitor, the screen's own places': the page's own)
        notes = got["notes"]
        self.assertEqual((notes["origin"], notes["access"], notes["tools"]),
                         ("path", "group", ["notes_add", "notes_picked"]))
        self.assertGreater(notes["tokens"], 20)
        self.assertEqual(notes["open"], {"g": 1})
        self.assertIn("reading these events of the gatherer: user_message", notes["can"])
        self.assertEqual(got["slate"]["origin"], "home")
        self.assertEqual(got["slate"]["data"]["path"].replace("~", os.path.expanduser("~"), 1),
                         os.path.join(self.own, "slate", "data"))                # in Galaxia's home
        self.assertEqual(self.api("GET", "/api/apps/catalog")[1]["available"], [])
        self.assertTrue(i.id)

    def test_an_app_with_an_agent_of_its_own_opens_with_it_until_the_reader_chooses_on_its_own(self):
        write_app(self.own, "scribe", NOTES.replace('name = "notes"', 'name = "scribe"').replace(
            'label = "Notes"', 'label = "Scribe"').replace("notes.added", "scribe.added") + '\n[agent]\noffered = true\n')
        listed = lambda: {a["name"]: a["opens_with_agent"] for a in self.api("GET", "/api/apps")[1]["apps"]  # noqa: E731
                          if not a["first_party"]}                                # (Galaxia's own apart)
        self.assertEqual(self.installed()["scribe"]["opens_with_agent"], True)       # yes, until chosen otherwise
        self.assertEqual(listed(), {"notes": False, "scribe": True, "slate": False})  # (no agent to have: never)
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "scribe", "agent": False}), (200, {"agent": False}))
        self.assertEqual((self.installed()["scribe"]["opens_with_agent"], listed()["scribe"]), (False, False))
        with open(app_settings.path(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"scribe": {"agent": False}})         # the platform's own file, kept
        self.api("POST", "/api/apps/settings", {"app": "scribe", "agent": True})
        self.assertEqual(listed()["scribe"], True)
        # refused: an app with no agent of its own, one not installed, and a choice that isn't one
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "notes", "agent": True})[0], 400)
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "nope", "agent": True})[0], 404)
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "scribe", "agent": "no"})[0], 400)
        self.assertEqual(listed()["scribe"], True)

    def test_an_app_s_choices_are_kept_together_and_set_through_one_route(self):
        """The Apps page's two choices of an app -- how it opens (`agent`), and what "+" on an actor or a task does with
        it (`on_task`, app_policy.py) -- kept side by side in app_settings.py's one file, each set through
        /api/apps/settings; the app's own `on_task` chosen again: no choice kept."""
        write_app(self.own, "scribe", NOTES.replace('name = "notes"', 'name = "scribe"').replace(
            'label = "Notes"', 'label = "Scribe"').replace("notes.added", "scribe.added").replace(
            'access = "group"', 'access = "task"') + '\n[agent]\noffered = true\n')
        scribe = lambda: self.installed()["scribe"]                                  # noqa: E731
        self.assertEqual((scribe()["on_task"], scribe()["on_task_own"], scribe()["on_task_can"]),
                         ("join", "join", ["join", "folder", "no"]))
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "scribe", "agent": False, "on_task": "no"}),
                         (200, {"agent": False, "on_task": "no"}))
        with open(app_settings.path(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"scribe": {"agent": False, "on_task": "no"}})
        self.assertEqual((scribe()["opens_with_agent"], scribe()["on_task"]), (False, "no"))
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "scribe", "on_task": "join"})[1],
                         {"on_task": "join"})
        with open(app_settings.path(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"scribe": {"agent": False}})            # its own: dropped, `agent` kept
        # refused, neither kept: a choice the app can't take (a group app joins no task), and no choice at all
        status, got = self.api("POST", "/api/apps/settings", {"app": "notes", "on_task": "join"})
        self.assertEqual((status, got["error"]), (400, "on_task: one of folder, no for Notes"))
        status, got = self.api("POST", "/api/apps/settings", {"app": "scribe", "agent": True, "on_task": "beside"})
        self.assertEqual(status, 400)
        self.assertEqual(scribe()["opens_with_agent"], False)
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "scribe"})[0], 400)

    def test_installed_from_a_folder_it_is_on_in_every_group_at_once_and_an_update_says_what_changes(self):
        status, st = self.api("POST", "/api/apps/stage", {"source": self.src})
        self.assertEqual(status, 200)
        self.assertEqual((st["name"], st["tools"], st["kind"]), ("pager", ["pager_add", "pager_picked"], "folder"))
        self.assertNotIn("pager", self.on())                                     # staged: not yet
        self.assertEqual(self.api("POST", "/api/apps/install", {"id": st["id"]}), (200, {"name": "pager"}))
        self.assertIn("pager", self.on())
        self.assertEqual(self.installed()["pager"]["origin"], "home")
        self.assertIn("pager", [a["name"] for a in self.api("GET", "/api/apps")[1]["apps"]])
        with open(os.path.join(self.src, "app.toml"), "a") as fh:                 # its next version: a new tool
            fh.write('\n[[tools]]\nname = "ring"\ndescription = "Ring."\n')
        st = self.api("POST", "/api/apps/stage", {"source": self.src})[1]
        self.assertEqual(st["changes"]["tools_added"], ["pager_ring"])
        status, got = self.api("POST", "/api/apps/install", {"id": st["id"]})
        self.assertEqual(status, 400)
        self.assertIn("update it instead", got["error"])
        self.assertEqual(self.api("POST", "/api/apps/install", {"id": st["id"], "update": True})[0], 200)
        self.assertIn("pager_ring", self.installed()["pager"]["tools"])

    @socket_mode.in_process('the sessions started (Sessions), read')
    def test_an_agent_s_install_and_uninstall_wait_for_the_user_s_answer_and_the_agent_is_told(self):
        app_requests.forget()
        self.addCleanup(app_requests.forget)
        started = agent_parts(self.httpd.agent_api).sessions
        started.list = lambda: [listed({"session_id": "c1", "gatherer": "g", "cwd": self.folder, "harness": "claude"})]
        told = []
        self.h.tell_agent = lambda g, c, text, record: told.append((g, c, text, record["state"]))
        st = self.api("POST", "/api/apps/stage", {"source": self.src})[1]
        status, got = self.api("POST", "/api/apps/install", {"id": st["id"], "actor": "c1"})
        self.assertEqual((status, got["waiting"]["state"], got["waiting"]["op"]), (200, "waiting", "install"))
        self.assertNotIn("pager", self.on())                                     # not until the user approves
        rid = got["waiting"]["id"]
        self.assertEqual([r["id"] for r in self.api("GET", "/api/apps/requests")[1]["requests"]], [rid])
        self.assertEqual(app_requests.pending()[0]["about"]["name"], "pager")      # as the home lists them
        self.assertEqual([r["id"] for r in self.system("apps.catalog")[1]["requests"]], [rid])    # as Settings lists them
        status, done = self.system("apps.decide", {"id": rid, "approve": True})
        self.assertEqual((status, done["state"]), (200, "approved"))
        self.assertIn("pager", self.on())
        self.assertEqual(told[-1][:2] + told[-1][3:], ("g", "c1", "approved"))
        self.assertIn("The user approved: Pager is installed.", told[-1][2])
        self.assertEqual(self.api("GET", f"/api/apps/requests/{rid}")[1]["state"], "approved")   # as `galaxia apps` waits
        self.assertEqual(self.api("GET", "/api/apps/requests")[1]["requests"], [])
        rid = self.api("POST", "/api/apps/uninstall", {"name": "pager", "actor": "c1"})[1]["waiting"]["id"]
        self.assertEqual(self.system("apps.decide", {"id": rid, "approve": False})[1]["state"], "declined")
        self.assertIn("pager", self.on())                                        # declined: still installed
        self.assertIn("The user declined", told[-1][2])
        self.assertEqual(self.system("apps.decide", {"id": rid, "approve": True})[0], 404)   # answered once

    def test_uninstalled_its_windows_go_and_come_back_when_it_is_installed_again(self):
        st = self.api("POST", "/api/apps/stage", {"source": self.src})[1]
        self.api("POST", "/api/apps/install", {"id": st["id"]})
        i = self.h.open("pager", "g", self.folder)
        self.h.call("pager", i, "add", {"text": "x"}, Caller(channel=""))   # its backend started
        backend = self.h.apps["pager"].app
        stopped = unittest.mock.patch.object(backend, "stop", wraps=backend.stop)
        stop = stopped.start()
        self.addCleanup(stopped.stop)
        self.h.flush()
        self.assertEqual(self.api("POST", "/api/apps/uninstall", {"name": "pager"}),
                         (200, {"name": "pager", "how": "home"}))
        stop.assert_called_once()
        self.assertNotIn("pager", self.on())
        self.assertEqual([x for x in self.h.listed("g")["instances"] if x["app"] == "pager"], [])
        self.assertTrue(os.path.isdir(os.path.join(self.own, "pager")))         # its data/ folder kept
        st = self.api("POST", "/api/apps/stage", {"source": self.src})[1]
        self.api("POST", "/api/apps/install", {"id": st["id"]})
        self.assertEqual([x["id"] for x in self.h.listed("g")["instances"] if x["app"] == "pager"], [i.id])

    def test_a_tool_called_after_its_app_was_uninstalled_is_refused_saying_why(self):
        from application_layer.server import mcp
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": "pager_page", "arguments": {}}}).encode()
        status, got = mcp.handle(body, tool_gateway.tools("g"), lambda n, a: {}, unknown=tool_gateway.gone)
        self.assertEqual(status, 200)
        self.assertTrue(got["result"]["isError"])
        said = got["result"]["content"][0]["text"]
        self.assertIn("pager_page: no such tool now", said)
        self.assertIn("installed now: notes, slate", said)
        self.assertIn("error", mcp.handle(body, [], lambda n, a: {})[1])           # no `unknown`: the protocol's error

    def test_settings_comes_with_galaxia_never_uninstalled_and_gives_agents_nothing(self):
        got = self.installed()["settings"]                                    # apps/settings: on every home
        self.assertEqual((got["origin"], got["tools"]), ("galaxia", []))
        self.assertNotIn("settings", self.on())                               # agents are not told of it
        status, said = self.api("POST", "/api/apps/uninstall", {"name": "settings"})
        self.assertEqual(status, 400)
        self.assertIn("comes with Galaxia", said["error"])
        listed = {a["name"]: a for a in self.h.listed("g")["apps"]}
        self.assertEqual((listed["settings"]["first_party"], listed["notes"]["first_party"]), (True, False))

    def h_home(self):
        from galaxia.core import home
        return home.GALAXIA


if __name__ == "__main__":
    unittest.main()
