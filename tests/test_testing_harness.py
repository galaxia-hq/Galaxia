"""The harness apps test themselves with in their own repositories (application_layer/testing/): a home of a test's own,
a platform on it with the app folders given installed, and the browser tests' home served -- and, with it, the host
itself with no app (DESIGN.md, "Apps: plan" C; Galaxia comes with none since E but its own, Settings): its own flows
work with no app installed; and a file a process app answers its panel with, served by the platform from disk, ranges and all,
only from the folders the app may serve."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.testing import Platform, HomeBase, installed, until  # noqa: E402
from application_layer.testing import e2e_path, home as homes  # noqa: E402
from application_layer.installer import finding, installing  # noqa: E402

APPS = os.path.join(ROOT, "tests", "apps")
NOTEPAD = os.path.join(APPS, "notepad")


class HomeTest(HomeBase):
    def test_its_home_holds_a_group_with_two_actors_on_two_harnesses(self):
        from galaxia.agents.knowledge.agents import home as view_home
        (g,) = view_home.home([])["gatherers"]
        self.assertEqual(g["name"], "g")
        self.assertEqual({a["channel"]: a["harness"] for a in g["agents"]}, {"c1": "codex", "c2": "claude"})
        self.assertTrue(os.environ["GALAXIA_HOME"].startswith(self.tmp.name))
        kinds = self.conn().execute("SELECT count(*) FROM events").fetchone()[0]
        self.assertGreater(kinds, 10)

    def test_apps_installed_are_found_by_their_names(self):
        where = installed([NOTEPAD, os.path.join(APPS, "scribe")])
        self.assertEqual(sorted(os.listdir(where)), ["notepad", "scribe"])
        self.assertEqual(os.path.realpath(os.path.join(where, "notepad")), os.path.realpath(NOTEPAD))


class NoAppsTest(HomeBase):
    """The host with no app installed: its own flows."""

    def setUp(self):
        super().setUp()
        self.d = Platform().within(self)

    def test_the_page_and_its_reads_with_no_app(self):
        status, page, _ = self.d.ask("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"<!doctype html>", page.lower()[:200])
        home = self.d.get("/api/home")
        self.assertEqual([a["channel"] for g in home["gatherers"] for a in g["agents"]].count("c1"), 1)
        listed = self.d.get("/api/apps?gatherer=g")                        # Galaxia's own alone
        self.assertEqual(([a["name"] for a in listed["apps"]], listed["instances"]), (finding.shipped(), []))
        self.assertTrue(all(a["first_party"] for a in listed["apps"]))
        catalog = self.d.get("/api/apps/catalog")
        self.assertEqual({a["origin"] for a in catalog["installed"]}, {"galaxia"})
        self.assertEqual(self.d.ask("GET", "/apps/mark/notes.svg")[0], 404)
        with self.d.system() as page:                                       # its system tier, on the page's socket
            self.assertIsInstance(page.value("agents.harnesses", {}), list)  # (those on this machine's PATH)


    def test_an_app_asked_for_is_refused_saying_there_is_none(self):
        status, got, _ = self.d.ask("POST", "/api/apps/open", {"app": "notes", "gatherer": "g", "folder": None})
        self.assertEqual(status, 404, got)
        status, got, _ = self.d.ask("POST", "/api/apps/call", {"app": "files", "gatherer": "g", "instance": "0" * 16,
                                                             "tool": "open", "args": {}})
        self.assertGreaterEqual(status, 400)

    def test_the_control_routes_answer_the_harness_alone(self):
        """The control routes (/_test/...) on the server the harness started with --test-control; on one started
        without it, not found -- a platform of anyone's never answers them."""
        self.assertEqual(self.d.post("/_test/flush"), {})
        plain = subprocess.Popen([sys.executable, "-m", "application_layer.server", "--home", self.home, "--port", "0",
                                  "--no-open", "--no-build", "--no-first-run", "--no-live-updates", "--agents",
                                  "in-process", "--ready-file", os.path.join(self.tmp.name, "plain"), "--watch-stdin"],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 env={**os.environ, "PYTHONPATH": os.pathsep.join(
                                     [ROOT, os.environ.get("PYTHONPATH", "")])})
        self.addCleanup(lambda: (plain.stdin.close(), plain.wait(30)))
        self.assertTrue(until(lambda: os.path.exists(os.path.join(self.tmp.name, "plain")), 60))
        with open(os.path.join(self.tmp.name, "plain")) as fh:
            port = int(fh.read().strip().rsplit(":", 1)[1])
        for method, path, body in (("POST", "/_test/flush", {}), ("POST", "/_test/call", {"app": "x"}),
                                   ("POST", "/_test/adopt", {"rows": []}), ("GET", "/_test/schedules", None),
                                   ("POST", "/_test/schedules", {"groups": ["g"], "now": 0}),
                                   ("POST", "/_test/backend", {"app": "x"})):
            self.assertEqual(self.d.ask(method, path, body, port=port)[0], 404, path)
        self.assertEqual(self.d.ask("GET", "/api/home", port=port)[0], 200)        # (it serves, all the same)
        from application_layer.server import app
        self.assertFalse([p for _, p, _ in app.routes() if p.startswith("/_test")])   # never listed in its schema


class NoAppsGatewayTest(HomeBase):
    """The tool gateway with no app installed (a unit test of the Python server's module, in this process: an agent's
    tools are a session's, which a test home has none of)."""

    def test_an_agent_is_given_the_apps_tools_alone_and_told_none_is_installed(self):
        from unittest import mock
        from application_layer.server import app_host, tool_gateway
        with mock.patch.dict(os.environ, {app_host.PATH_ENV: installed([]), installing.INDEX_ENV: ""}):
            host = app_host.AppHost()
        self.hosts.append(host)
        with mock.patch.object(tool_gateway, "HOST", host):
            names = {t["name"] for t in tool_gateway.tools("g", ("c1",))}
            self.assertTrue(names)
            self.assertTrue(all(n.startswith(("apps_", "platform_")) for n in names), names)
            self.assertNotIn("Notes", tool_gateway.instructions("g", channels=("c1",)))


class AroundAnAppTest(HomeBase):
    """What the platform does around an app, as the harness lets an app's own test do it (README.md, section 2): its
    data folder made; an instance put in an agent's task; its schedules looked at; an
    actor of an older version of it adopted."""

    def setUp(self):
        super().setUp()
        self.d = Platform(apps=[os.path.join(APPS, "scribe"), NOTEPAD]).within(self)

    def test_its_data_folder_in_galaxia_s_folder_of_the_home(self):
        self.assertEqual(self.data_folder("notepad"), os.path.join(self.home, "apps", "notepad", "data"))
        self.assertEqual(self.d.data_folder("notepad"), self.data_folder("notepad"))
        self.assertEqual(os.listdir(self.data_folder("notepad")), [])

    def test_an_instance_put_in_an_agent_s_task_is_its_to_use(self):
        inst = self.d.open("scribe", "g", self.tmp.name)
        self.assertNotIn("c1", self.d.agents_of(inst))
        self.assertTrue(self.d.in_task(inst, "c1"))
        self.assertIn("c1", self.d.agents_of(inst))

    def test_its_schedules_looked_at_in_the_test_s_thread(self):
        s = self.d.schedules()
        self.assertEqual((s.tick(homes.NOW), s.tick(homes.NOW + 3600)), ([], []))   # (no app here has one)

    def test_an_actor_of_an_older_version_is_adopted_by_its_instance(self):
        key = "ab" * 8
        self.d.adopt_actors([{"session_id": "c1", "gatherer": "g", "cwd": self.tmp.name,
                              "role": json.dumps({"scribe": key})},
                             {"session_id": "c2", "gatherer": "g", "cwd": self.tmp.name, "role": None}])
        (inst,) = [i for i in self.d.instances("g", "scribe") if i.id == key]
        self.assertEqual(self.d.agents_of(inst), ["c1"])


class ProcessAppFileTest(HomeBase):
    """A process app's answer that names a file (galaxia_app's Response.file_at): served by the platform from disk, in
    the ranges asked for; one outside the folders the app may serve, refused."""

    def setUp(self):
        super().setUp()
        self.d = Platform(apps=[NOTEPAD]).within(self)
        self.folder = tempfile.mkdtemp(dir=self.tmp.name)
        self.inst = self.d.open("notepad", "g", self.folder)
        self.assertFalse(self.d.tool("notepad", self.inst, "add", {"text": "milk"}, caller=None)["isError"])

    def test_its_own_file_is_served_whole_and_in_ranges(self):
        status, body, headers = self.d.app_ask("notepad", self.inst, "GET", "export?dl=1")
        self.assertEqual((status, body), (200, b"- milk\n"))
        self.assertIn("attachment", headers["content-disposition"])
        self.assertIn("notes.md", headers["content-disposition"])
        self.assertTrue(headers["content-type"].startswith("text/markdown"))
        self.assertIn("frame-ancestors", headers["content-security-policy"])     # the host's framing, as any answer's
        status, part, headers = self.d.app_ask("notepad", self.inst, "GET", "export", headers={"Range": "bytes=2-5"})
        self.assertEqual((status, part), (206, b"milk"))
        self.assertEqual(headers["content-range"], "bytes 2-5/7")
        data = self.d.data_folder("notepad")
        self.assertTrue(os.path.isfile(os.path.join(data, f"{self.inst.id}.md")))

    def test_only_from_the_folders_it_may_serve(self):
        mine = os.path.join(self.folder, "plan.md")                  # the instance's folder
        with open(mine, "w") as fh:
            fh.write("plan")
        self.assertEqual(self.d.app_ask("notepad", self.inst, "GET", f"peek?path={mine}")[:2], (200, b"plan"))
        own = os.path.join(NOTEPAD, "app.toml")                       # its own folder
        self.assertEqual(self.d.app_ask("notepad", self.inst, "GET", f"peek?path={own}")[0], 200)
        outside = os.path.join(tempfile.mkdtemp(dir=self.tmp.name), "secret.txt")
        with open(outside, "w") as fh:
            fh.write("no")
        os.symlink(outside, os.path.join(self.folder, "link.txt"))
        for path in (outside, os.path.join(self.folder, "link.txt"), "/etc/hosts", "relative.txt"):
            status, said, _ = self.d.app_ask("notepad", self.inst, "GET", f"peek?path={path}")
            self.assertEqual(status, 403, (path, said))
        self.assertEqual(self.d.app_ask("notepad", self.inst, "GET",
                                        f"peek?path={os.path.join(self.folder, 'none.md')}")[0], 404)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ServeTest(unittest.TestCase):
    """`python -m application_layer.testing.serve`: the browser tests' home, served with the app folders given and no
    other, Galaxia's index read as none; and where Galaxia's Playwright helpers are."""

    def test_it_serves_the_home_with_the_apps_given_alone(self):
        port = free_port()
        env = {k: v for k, v in os.environ.items() if k not in ("GALAXIA_PLATFORM", "GALAXIA_AGENT", "GALAXIA_APPS_PATH",
                                                                installing.INDEX_ENV, "GALAXIA_HOME")}
        env["PYTHONPATH"] = ROOT
        proc = subprocess.Popen([sys.executable, "-m", "application_layer.testing.serve", "--app", NOTEPAD, "--port",
                                 str(port)], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                start_new_session=True)
        self.addCleanup(lambda: (proc.terminate(), proc.wait(30)))

        def up():
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home", timeout=2) as r:
                    return r.status == 200
            except OSError:
                return proc.poll() is not None
        self.assertTrue(until(up, 120, 0.25))
        self.assertIsNone(proc.poll(), proc.stderr.read().decode() if proc.poll() is not None else "")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home") as r:
            home = json.load(r)
        self.assertEqual([g["name"] for g in home["gatherers"]], [homes.GATHERER])
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/apps") as r:
            self.assertEqual([a["name"] for a in json.load(r)["apps"] if not a["first_party"]], ["notepad"])

    def test_at_any_free_port_its_address_said_and_stopped_as_its_input_closes(self):
        """A Playwright worker's own platform (frontend/compositor/e2e/platforms.ts): --port 0, its address written to
        the ready file once its page answers; its standard input closed, it stops, its home removed."""
        env = {k: v for k, v in os.environ.items() if k not in ("GALAXIA_PLATFORM", "GALAXIA_AGENT", "GALAXIA_APPS_PATH",
                                                                installing.INDEX_ENV, "GALAXIA_HOME")}
        env["PYTHONPATH"] = ROOT
        ready = os.path.join(tempfile.mkdtemp(prefix="serve-ready-"), "address")
        self.addCleanup(shutil.rmtree, os.path.dirname(ready), True)
        proc = subprocess.Popen([sys.executable, "-m", "application_layer.testing.serve", "--port", "0",
                                 "--ready-file", ready, "--watch-stdin"], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
        self.addCleanup(lambda: proc.poll() is None and (proc.terminate(), proc.wait(30)))
        self.assertTrue(until(lambda: os.path.isfile(ready) or proc.poll() is not None, 120, 0.1))
        self.assertIsNone(proc.poll(), proc.stderr.read().decode() if proc.poll() is not None else "")
        with open(ready, encoding="utf-8") as fh:
            url = fh.read().strip()
        self.assertRegex(url, r"^http://127\.0\.0\.1:\d+$")
        with urllib.request.urlopen(f"{url}/api/home") as r:
            home = json.load(r)["home"]
        self.assertTrue(os.path.isdir(home))
        proc.stdin.close()
        self.assertEqual(proc.wait(60), 0)
        self.assertFalse(os.path.exists(home))

    def test_the_playwright_helpers_are_where_it_says(self):
        got = subprocess.run([sys.executable, "-m", "application_layer.testing.e2e_path"], cwd=ROOT,
                             env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True, check=True)
        folder = got.stdout.strip()
        self.assertEqual(folder, e2e_path.E2E)
        for name in ("test.ts", "home.ts", "app-panels.ts", "pw.ts"):
            self.assertTrue(os.path.isfile(os.path.join(folder, name)), name)


if __name__ == "__main__":
    unittest.main()
