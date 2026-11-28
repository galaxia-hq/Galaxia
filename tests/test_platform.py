"""The platform serving a home names itself there (ag/ag_harness/platform.py): <home>/platform.json, which `ag actors`
(and `ag apps`, `ag tasks`, `ag groups`) and agapps read outside an agent -- AG_PLATFORM first -- and `ag home merge`'s
check that nothing uses the home; nothing else of a platform's own files."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ag.ag_harness import platform  # noqa: E402
from ag.cli import actors, config  # noqa: E402
from ag.cli.pylib import agapps  # noqa: E402

URL = "http://127.0.0.1:54111"


class PlatformTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        env = unittest.mock.patch.dict(os.environ, {"AG_HOME": self.home})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("AG_PLATFORM", None)

    def write(self, said):
        os.makedirs(self.home, exist_ok=True)
        with open(platform.path(), "w") as fh:
            json.dump(said, fh)

    def test_named_by_its_url_pid_and_start_while_it_runs_and_no_longer_once_stopped(self):
        self.assertEqual((platform.named(), platform.running()), (None, None))
        path = platform.serving(URL + "/")
        self.addCleanup(platform.stopped, URL)
        self.assertEqual(path, os.path.join(self.home, "platform.json"))
        said = platform.named()
        self.assertEqual((said["url"], said["pid"]), (URL, os.getpid()))
        self.assertIsInstance(said["started"], (int, float))
        self.assertEqual(platform.running(), said)
        platform.stopped("http://127.0.0.1:1")                               # another's address: not this one's
        self.assertTrue(os.path.exists(path))
        platform.stopped(URL)
        self.assertFalse(os.path.exists(path))

    def test_one_left_behind_names_none_running(self):
        gone = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
        self.write({"url": URL, "pid": int(gone.stdout), "started": 1})
        self.assertEqual(platform.named()["url"], URL)
        self.assertIsNone(platform.running())                               # its process ended
        self.write({"url": URL, "pid": os.getpid(), "started": 1})          # its pid since another process's
        self.assertIsNone(platform.running())
        self.write({"url": URL, "pid": os.getpid(), "started": None})       # its start not told: the pid alone
        self.assertEqual(platform.running()["pid"], os.getpid())
        self.write(["not", "one"])
        self.assertIsNone(platform.named())

    def test_removed_as_its_process_exits(self):
        ran = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); "
                              "from ag.ag_harness import platform; print(platform.serving(sys.argv[2]))", ROOT, URL],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertFalse(os.path.exists(ran.stdout.strip()))

    def test_ag_s_clients_find_it_outside_an_agent_and_ag_platform_first(self):
        self.assertIsNone(actors.platform_url())
        self.assertIsNone(agapps.platform())
        os.makedirs(os.path.join(self.home, "galaxia"))                     # a platform's own files: not ag's to read
        with open(os.path.join(self.home, "galaxia", "address.json"), "w") as fh:
            json.dump({"url": "http://127.0.0.1:4200", "pid": os.getpid()}, fh)
        self.assertIsNone(actors.platform_url())
        self.assertIsNone(agapps.platform())
        platform.serving(URL)
        self.addCleanup(platform.stopped, URL)
        self.assertEqual(actors.platform_url(), URL)
        self.assertEqual(agapps.platform(), URL)
        os.environ["AG_DASHBOARD"] = "http://127.0.0.1:54113"               # its name before 0.3.0: not read
        self.assertEqual(actors.platform_url(), URL)
        self.assertEqual(agapps.platform(), URL)
        os.environ["AG_PLATFORM"] = "http://127.0.0.1:54112/"              # the one that runs the agent: first
        self.assertEqual(actors.platform_url(), "http://127.0.0.1:54112")
        self.assertEqual(agapps.platform(), "http://127.0.0.1:54112")

    def test_the_commands_read_the_file_platform_py_writes(self):
        self.assertEqual(config.platform_file(), platform.path())

    def test_none_serving_the_home_is_said(self):
        got = subprocess.run([sys.executable, "-m", "ag.cli", "actors", "--as", "c1"], cwd=ROOT, capture_output=True,
                             text=True, timeout=60, env={**os.environ, "PYTHONPATH": ROOT})
        self.assertNotEqual(got.returncode, 0)
        self.assertIn(f"no platform serves this home ({self.home}: none named in its platform.json)", got.stderr)


if __name__ == "__main__":
    unittest.main()


class OldToolNameTest(unittest.TestCase):
    """`ag tasks` and agapps.tasks() ask for platform_ls; a platform started before its rename knows it only as
    dashboard_ls, and is asked that (to remove after the platform's next restart)."""

    def setUp(self):
        import http.server
        import threading
        self.asked = []
        knows = self.knows = {"dashboard_ls"}
        asked = self.asked

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                asked.append(body["tool"])
                got = ({"content": [{"type": "text", "text": "Work/\n  c1 (idle)"}]} if body["tool"] in knows else
                       {"content": [{"type": "text", "text": f"{body['tool']}: no such tool"}], "isError": True})
                out = json.dumps(got).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"
        env = unittest.mock.patch.dict(os.environ, {"AG_PLATFORM": self.url, "AG_ACTOR": "c1"})
        env.start()
        self.addCleanup(env.stop)
        for name in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            os.environ.pop(name, None)

    def tasks(self):
        return subprocess.run([sys.executable, "-m", "ag.cli", "tasks"], cwd=ROOT, capture_output=True, text=True,
                              timeout=60, env={**os.environ, "PYTHONPATH": ROOT})

    def test_a_platform_started_before_the_rename_is_asked_its_old_name(self):
        self.assertEqual(agapps.tasks(), "Work/\n  c1 (idle)")
        got = self.tasks()
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "Work/\n  c1 (idle)"), got.stderr)
        self.assertEqual(self.asked, ["platform_ls", "dashboard_ls"] * 2)

    def test_one_that_knows_the_new_name_is_asked_it_alone(self):
        self.knows.add("platform_ls")
        self.assertEqual(agapps.tasks(), "Work/\n  c1 (idle)")
        self.assertEqual(self.tasks().returncode, 0)
        self.assertEqual(self.asked, ["platform_ls"] * 2)

    def test_a_refusal_by_both_names_is_the_new_name_s(self):
        self.knows.clear()
        with self.assertRaises(agapps.AppError) as said:
            agapps.tasks()
        self.assertEqual(str(said.exception), "platform_ls: no such tool")
        got = self.tasks()
        self.assertEqual((got.returncode, got.stdout.strip()), (1, "platform_ls: no such tool"))
