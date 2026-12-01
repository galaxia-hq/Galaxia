"""An app's backend as a process of its own (application_layer/server/apps/process.py): started when it is first
needed, on Galaxia's Python with this checkout's galaxia_app; restarted after it dies, after a backoff that grows;
stopped with the platform; its stderr its log, kept and rotated; one of another protocol major refused and not started
again; one that says no hello, killed."""

import json
import os
import sys
import tempfile
import textwrap
import time
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.server.apps import process  # noqa: E402
from galaxia_interface.errors import Gone, Refused  # noqa: E402
from galaxia_interface.protocol import Stream  # noqa: E402

APP = '''
import os, sys
import galaxia_app
from galaxia_app import connect


def setup(galaxia):
    print("starting, pid", os.getpid())
    galaxia.tools.handle("where", lambda here, args, caller: {
        "pid": os.getpid(), "library": galaxia_app.__file__, "python": sys.executable,
        "app": galaxia.app, "mark": os.environ.get("GALAXIA_APP"), "pythonpath": os.environ.get("PYTHONPATH"),
        "env": {k: os.environ.get(k) for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "GALAXIA_AGENT", "GALAXIA_PLATFORM",
                                               "GALAXIA_TEST_KEPT")}})
    galaxia.tools.handle("die", lambda here, args, caller: os._exit(int(args.get("code", 7))))
    galaxia.tools.handle("shout", lambda here, args, caller: print("x" * int(args["n"])) or "shouted")


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
    with open(os.path.join(os.getcwd(), "stopped"), "a") as fh:     # what follows run(): its cleanup
        fh.write("%d\\n" % os.getpid())
'''


def write(folder, name, text):
    with open(os.path.join(folder, name), "w") as fh:
        fh.write(textwrap.dedent(text))


def serve(call, args, incoming):
    raise Refused(f"{call}: not served in this test")


class ProcessTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        write(self.folder, "probe.py", APP)
        self.log = os.path.join(self.folder, "logs", "log")
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            p.stop()

    def start(self, command=("python", "-m", "probe"), **kw):
        p = process.AppProcess("probe", self.folder, command, serve, log=process.Log(self.log, **kw))
        self.procs.append(p)
        return p

    def tool(self, p, name, args=None):
        got = p.request("tool", {"instance": {"id": "i1"}, "tool": name, "args": args or {}, "caller": {}}, 30)
        return json.loads(got["content"][0]["text"]) if got["content"][0]["text"].startswith("{") else got

    def said(self):
        with open(self.log) as fh:
            return fh.read()

    def test_started_when_needed_on_galaxia_s_python_with_this_checkout_s_library(self):
        p = self.start()
        self.assertIsNone(p.pid)                                   # not yet: nothing needed it
        got = self.tool(p, "where")
        self.assertEqual(got["pid"], p.pid)
        self.assertEqual(got["python"], sys.executable)
        self.assertEqual(got["app"], "probe")                       # started as its app (GALAXIA_APP) ...
        self.assertIsNone(got["mark"])                              # ... the mark taken: its children are no app
        self.assertEqual(os.path.dirname(got["library"]),
                         os.path.join(ROOT, "application_layer", "sdk", "galaxia_app"))
        self.assertTrue(got["pythonpath"].startswith(process.library_root()))
        self.assertIn("starting, pid", self.said())                 # its print: the log's

    def test_started_with_nothing_of_an_agent_s_session_in_its_environment(self):
        """The platform started in a harness's session (or an agent's shell): its app's process -- and what it starts,
        the Browser's Chrome -- is the platform's own, so that session's variables and an agent's are left out."""
        said = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s-1", "GALAXIA_AGENT": "a1", "GALAXIA_PLATFORM": "http://x",
                "GALAXIA_TEST_KEPT": "yes"}
        with unittest.mock.patch.dict(os.environ, said):
            got = self.tool(self.start(), "where")["env"]
        self.assertEqual(got, {"CLAUDECODE": None, "CLAUDE_CODE_SESSION_ID": None, "GALAXIA_AGENT": None,
                               "GALAXIA_PLATFORM": None, "GALAXIA_TEST_KEPT": "yes"})

    def test_a_process_that_dies_is_started_again_after_a_growing_backoff(self):
        p = self.start()
        first = self.tool(p, "where")["pid"]
        with self.assertRaises(Gone):
            p.request("tool", {"instance": {"id": "i1"}, "tool": "die", "args": {}, "caller": {}}, 30)
        began = time.time()
        second = self.tool(p, "where")["pid"]
        self.assertNotEqual(first, second)
        self.assertGreaterEqual(time.time() - began, 0.5)           # after its backoff (1 s)
        with self.assertRaises(Gone):
            p.request("tool", {"instance": {"id": "i1"}, "tool": "die", "args": {"code": 8}, "caller": {}}, 30)
        self.tool(p, "where")
        said = self.said()
        self.assertIn("ended: exit status 7", said)
        self.assertIn("ended: exit status 8", said)
        self.assertIn("restarting in 1 s", said)
        self.assertIn("restarting in 2 s", said)                    # it grows while it keeps dying
        self.assertEqual(p.starts, 3)

    def test_stopped_with_the_platform_its_cleanup_run(self):
        p = self.start()
        pid = self.tool(p, "where")["pid"]
        p.stop()
        self.assertIsNone(p.pid)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        with open(os.path.join(self.folder, "stopped")) as fh:
            self.assertEqual(fh.read().split(), [str(pid)])          # it ended by itself: its stdin closed
        with self.assertRaises(Gone):
            p.connection(1)
        self.assertNotIn("restarting", self.said())

    def test_its_log_is_rotated(self):
        p = self.start(limit=3000, keep=2)
        for _ in range(6):
            self.tool(p, "shout", {"n": 1000})
        p.stop()
        self.assertTrue(os.path.exists(self.log + ".1"))
        self.assertTrue(os.path.exists(self.log + ".2"))
        self.assertFalse(os.path.exists(self.log + ".3"))
        self.assertLessEqual(os.path.getsize(self.log), 3000)

    def test_another_protocol_major_is_refused_and_not_started_again(self):
        write(self.folder, "old.py", '''
            import json, sys
            sys.stdout.write(json.dumps({"hello": {"protocol": "2.0", "app": "probe", "library": "elsewhere 9"}}) + "\\n")
            sys.stdout.flush()
            print(sys.stdin.readline(), file=sys.stderr)
            ''')
        p = self.start((sys.executable, "old.py"))
        with self.assertRaises(Refused) as ctx:
            p.connection()
        self.assertIn("2.0", str(ctx.exception))
        time.sleep(1.5)
        self.assertEqual(p.starts, 1)
        said = self.said()
        self.assertIn("not connected", said)
        self.assertIn('"refused"', said)                             # what it was told, its own print
        self.assertNotIn("restarting", said)

    def test_one_that_says_no_hello_is_ended(self):
        write(self.folder, "mute.py", "import time\ntime.sleep(60)\n")
        with unittest.mock.patch.object(process, "START_WAIT", 1.0):
            p = self.start((sys.executable, "mute.py"))
            with self.assertRaises(Gone) as ctx:
                p.connection(1.5)
        self.assertIn("no hello", str(ctx.exception))
        p.stop()
        self.assertIn("ended", self.said())

    def test_a_command_that_can_t_start(self):
        p = self.start(("/no/such/program",))
        with self.assertRaises(Gone) as ctx:
            p.connection(1.5)
        self.assertIn("/no/such/program", str(ctx.exception))

    def test_a_streamed_answer_and_the_log_s_own_lines(self):
        p = self.start()
        echo = p.connection().request("protocol.echo", {}, 10)
        self.assertIsInstance(echo, Stream)
        echo.send(b"\x00")
        self.assertEqual(echo.get(10), b"\x00")
        echo.close()
        self.assertIn("connected: galaxia_app", self.said())


if __name__ == "__main__":
    unittest.main()
