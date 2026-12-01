"""The supervisor (galaxia/core/supervisor/supervisor.py) and its client (galaxia/core/clients/supervisor.py): processes run
from specs, a terminal's ring read after a number, input, size, signals, exit statuses kept until collected, restart
rules, tokens of their own, fds passed on, the order processes end in, and its own end -- asked, its home removed, its
socket unlinked, its standard input closed -- each test's supervisor ended with it, its process group killed."""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.core import home as homes  # noqa: E402
from galaxia.core.clients import supervisor as sv  # noqa: E402

PY = sys.executable
ENV = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8"}


def until(test, wait=10.0):
    end = time.time() + wait
    while time.time() < end:
        got = test()
        if got:
            return got
        time.sleep(0.02)
    return test()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gx-sv-")            # (short: its socket is in the home)
        self.home = os.path.join(self.tmp, "h")
        os.makedirs(self.home)
        self.proc = sv.start(self.home, watch_stdin=True, env=dict(os.environ))
        self.client = sv.connect(self.home)

    def tearDown(self):
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass
        if self.proc.poll() is None:
            try:
                self.proc.stdin.close()                          # it ends everything, then itself
                self.proc.wait(15)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def read_until(self, name, needle, after=0, wait=10.0):
        got, end = b"", time.time() + wait
        while needle not in got and time.time() < end:
            data, start, after, reset, code = self.client.output(name, after, wait=1.0)
            got += data
            if code is not None:
                break
        return got, after


class TerminalTest(Base):
    def test_a_terminal_is_read_from_its_ring_after_a_number(self):
        got = self.client.start({"argv": ["/bin/sh", "-c", "stty size; read x; echo got:$x; sleep 30"], "env": ENV,
                                 "cwd": self.home, "terminal": {"cols": 101, "rows": 31}, "labels": {"session": "s"}})
        out, seq = self.read_until(got["name"], b"31 101")
        self.assertIn(b"31 101", out)                            # sized before it ran
        self.client.input(got["name"], b"hello\r")
        out, seq = self.read_until(got["name"], b"got:hello", after=seq)
        self.assertIn(b"got:hello", out)
        data, start, end, reset, code = self.client.output(got["name"], 0)
        self.assertEqual((start, reset, code), (0, False, None))
        self.assertIn(b"got:hello", data)                        # all of it, from the ring's start
        self.client.resize(got["name"], 90, 20)
        self.assertEqual(self.client.size(got["name"]), (90, 20))
        listed, = [p for p in self.client.list() if p["name"] == got["name"]]
        self.assertEqual((listed["state"], listed["labels"], listed["terminal"]), ("running", {"session": "s"}, True))

    def test_its_exit_is_kept_until_collected_and_its_ring_with_it(self):
        got = self.client.start({"argv": ["/bin/sh", "-c", "echo bye; exit 7"], "env": ENV, "cwd": self.home,
                                 "terminal": {"cols": 80, "rows": 24}})
        self.assertEqual(self.client.wait(got["name"], 10), 7)
        time.sleep(0.3)                                          # (no client read it meanwhile: kept all the same)
        data, start, end, reset, code = self.client.output(got["name"], 0)
        self.assertEqual(code, 7)
        self.assertIn(b"bye", data)
        self.assertEqual(self.client.collect(got["name"]), 7)
        self.assertFalse([p for p in self.client.list() if p["name"] == got["name"]])
        with self.assertRaises(sv.Refused):
            self.client.output(got["name"], 0)

    def test_a_terminal_is_drained_while_no_one_reads_it(self):
        """A harness never blocks on a full terminal: what it prints is read into the ring, the oldest let go."""
        got = self.client.start({"argv": [PY, "-c", "import sys\nfor i in range(20000): print('x' * 99)\nprint('end')"],
                                 "env": ENV, "cwd": self.home, "terminal": {"cols": 200, "rows": 24}, "keep": 4096})
        self.assertEqual(self.client.wait(got["name"], 30), 0)
        data, start, end, reset, code = self.client.output(got["name"], 0)
        self.assertTrue(reset)                                   # what was after 0 is gone: from the ring's start
        self.assertGreater(start, 1_000_000)
        self.assertLessEqual(len(data), 4096)
        self.assertIn(b"end", data)

    def test_signals_go_to_its_group_and_a_stop_ends_it(self):
        got = self.client.start({"argv": ["/bin/sh", "-c", "trap 'echo hup; exit 3' HUP; while :; do sleep 0.05; done"],
                                 "env": ENV, "cwd": self.home, "terminal": {"cols": 80, "rows": 24}})
        time.sleep(0.3)
        self.client.signal(got["name"], "HUP")
        self.assertEqual(self.client.wait(got["name"], 10), 3)
        loop = self.client.start({"argv": [PY, "-c", "import signal, time\nfor s in (signal.SIGTERM, signal.SIGHUP): "
                                                     "signal.signal(s, signal.SIG_IGN)\ntime.sleep(60)"],
                                  "env": ENV, "cwd": self.home, "stop_wait": 0.5})
        time.sleep(0.5)
        t0 = time.time()
        self.client.stop(loop["name"])
        self.assertEqual(self.client.wait(loop["name"], 10), -9)  # (asked to stop, then killed)
        self.assertLess(time.time() - t0, 5)

    def test_descriptors_are_passed_on_and_pipes_have_a_ring(self):
        r, w = os.pipe()
        try:
            got = self.client.start({"argv": [PY, "-c", "import os, sys; print(os.read(5, 100).decode(), flush=True); "
                                                        "print(sys.stdin.readline().strip(), flush=True)"],
                                     "env": ENV, "cwd": self.home, "stdin": "pipe", "output": "ring",
                                     "fds": [{"at": 5}]}, fds=[r])
        finally:
            os.close(r)
        os.write(w, b"through fd 5")
        os.close(w)
        self.client.input(got["name"], b"through stdin\n")
        out, _ = self.read_until(got["name"], b"through stdin")
        self.assertEqual(out.split(), [b"through", b"fd", b"5", b"through", b"stdin"])
        self.assertEqual(self.client.wait(got["name"], 10), 0)


class RulesTest(Base):
    def test_a_process_is_started_again_as_its_rule_says(self):
        log = os.path.join(self.home, "svc.log")
        self.client.start({"name": "svc", "argv": ["/bin/sh", "-c", "echo up; exit 1"], "env": ENV, "cwd": self.home,
                           "restart": "always", "log": log})
        def ran() -> int:
            try:
                with open(log) as fh:
                    return fh.read().count("up")
            except OSError:
                return 0
        self.assertTrue(until(lambda: ran() >= 3, 15))                  # started, then started again twice
        self.assertGreaterEqual(next(p for p in self.client.list() if p["name"] == "svc")["restarts"], 2)
        self.client.stop("svc")
        self.assertTrue(until(lambda: next(p for p in self.client.list() if p["name"] == "svc")["state"] == "exited"))
        once = self.client.start({"argv": ["/bin/sh", "-c", "exit 1"], "env": ENV, "cwd": self.home})
        self.assertEqual(self.client.wait(once["name"], 10), 1)  # "never", by default: kept, not started again
        self.assertEqual(next(p for p in self.client.list() if p["name"] == once["name"])["restarts"], 0)

    def test_a_restart_starts_it_again_with_its_spec_or_another(self):
        out = os.path.join(self.home, "out")
        self.client.start({"name": "web", "argv": ["/bin/sh", "-c", f"echo one >> {out}; sleep 30"], "env": ENV,
                           "cwd": self.home, "restart": "always"})
        until(lambda: os.path.exists(out))
        pid = next(p for p in self.client.list() if p["name"] == "web")["pid"]
        self.client.restart("web", {"argv": ["/bin/sh", "-c", f"echo two >> {out}; sleep 30"], "env": ENV,
                                    "cwd": self.home, "restart": "always"})
        self.assertTrue(until(lambda: "two" in open(out).read()))
        self.assertNotEqual(next(p for p in self.client.list() if p["name"] == "web")["pid"], pid)

    def test_a_name_runs_once(self):
        self.client.start({"name": "one", "argv": ["sleep", "30"], "env": ENV, "cwd": self.home})
        with self.assertRaises(sv.Refused):
            self.client.start({"name": "one", "argv": ["sleep", "30"], "env": ENV, "cwd": self.home})

    def test_each_client_has_a_token_of_its_own(self):
        """A process started with "client" is told a token of its own, and reaches only what it started."""
        self.client.start({"name": "other", "argv": ["sleep", "30"], "env": ENV, "cwd": self.home})
        code = ("import json, os, sys\nsys.path.insert(0, sys.argv[1])\nfrom galaxia.core.clients import supervisor as sv\n"
                "sock, token = sv.supervised()\nc = sv.Client(sock, token)\n"
                "mine = c.start({'name': 'mine', 'argv': ['sleep', '30'], 'env': {}, 'cwd': '/'})\n"
                "seen = sorted(p['name'] for p in c.list())\n"
                "try:\n    c.stop('other'); stopped = True\nexcept sv.Refused:\n    stopped = False\n"
                "print(json.dumps({'client': c.hello['client'], 'seen': seen, 'stopped_other': stopped}), flush=True)\n"
                "import time; time.sleep(30)")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.client.start({"name": "agents", "argv": [PY, "-c", code, root], "env": ENV, "cwd": self.home,
                           "client": True, "output": "ring"})
        out, _ = self.read_until("agents", b"}")
        said = json.loads(out)
        self.assertEqual(said, {"client": "agents", "seen": ["mine"], "stopped_other": False})
        self.assertEqual(sorted(p["name"] for p in self.client.list()), ["agents", "mine", "other"])   # the owner's
        with self.assertRaises(sv.Refused):
            sv.Client(homes.supervisor_socket(self.home), "not a token")

    def test_a_copied_home_has_the_stub_stand_in_for_every_harness(self):
        self.client.shutdown()
        self.proc.wait(15)
        with open(os.path.join(self.home, homes.COPY_MARK), "w") as fh:
            json.dump({"of": "/somewhere/else"}, fh)
        self.proc = sv.start(self.home, watch_stdin=True, env=dict(os.environ))
        self.client = sv.connect(self.home)
        self.assertTrue(self.client.hello["copy"])
        got = self.client.start({"argv": ["/bin/sh", "-c", "echo stub=$GALAXIA_STUB_HARNESS"], "env": dict(
            ENV, GALAXIA_STUB_HARNESS="0"), "cwd": self.home, "output": "ring"})
        out, _ = self.read_until(got["name"], b"stub=")
        self.assertIn(b"stub=1", out)


class EndTest(Base):
    def ended(self, wait=15.0):
        try:
            self.proc.wait(wait)
        except subprocess.TimeoutExpired:
            return False
        return True

    def test_it_ends_once_its_home_is_gone_and_everything_with_it(self):
        got = self.client.start({"argv": ["sleep", "60"], "env": ENV, "cwd": self.tmp})
        shutil.rmtree(self.home)
        self.assertTrue(self.ended())
        with self.assertRaises(ProcessLookupError):
            os.kill(got["pid"], 0)

    def test_it_ends_once_its_socket_is_unlinked(self):
        os.unlink(homes.supervisor_socket(self.home))
        self.assertTrue(self.ended())

    def test_it_ends_once_its_standard_input_closes(self):
        self.proc.stdin.close()
        self.assertTrue(self.ended())
        self.assertIsNone(sv.running(self.home))

    def test_a_process_that_ends_all_ends_everything(self):
        other = self.client.start({"argv": ["sleep", "60"], "env": ENV, "cwd": self.home})
        self.client.start({"name": "web", "argv": ["sleep", "0.3"], "env": ENV, "cwd": self.home, "ends_all": True})
        self.assertTrue(self.ended())
        with self.assertRaises(ProcessLookupError):
            os.kill(other["pid"], 0)

    def test_at_its_end_processes_stop_in_their_order(self):
        log = os.path.join(self.home, "order")
        for name, order, wait in (("first", -1, 0.4), ("then", 0, 0.0)):
            self.client.start({"name": name, "argv": ["/bin/sh", "-c", f"trap 'sleep {wait}; echo {name} >> {log}; "
                                                                        f"exit 0' TERM; while :; do sleep 0.05; done"],
                               "env": ENV, "cwd": self.home, "stop_order": order})
        time.sleep(0.3)
        self.client.shutdown()
        self.assertTrue(self.ended())
        with open(log) as fh:
            self.assertEqual(fh.read().split(), ["first", "then"])   # "then" asked only once "first" had ended

    def test_one_runs_for_a_home(self):
        second = subprocess.run([PY, "-I", "-S", sv.SUPERVISOR, "--home", self.home], capture_output=True, text=True,
                                timeout=30)
        self.assertEqual(second.returncode, 3)
        self.assertIn("runs already", second.stderr)
        self.assertEqual(sv.running(self.home), self.proc.pid)


class LifelineTest(unittest.TestCase):
    def test_a_supervised_process_ends_once_its_supervisor_is_gone(self):
        tmp = tempfile.mkdtemp(prefix="gx-sv-")
        home = os.path.join(tmp, "h")
        os.makedirs(home)
        proc = sv.start(home, watch_stdin=True, env=dict(os.environ))
        try:
            client = sv.connect(home)
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            code = ("import sys, time\nsys.path.insert(0, sys.argv[1])\nfrom galaxia.core import lifeline\n"
                    "print(lifeline.watch(), flush=True)\ntime.sleep(60)")
            got = client.start({"argv": [PY, "-c", code, root], "env": ENV, "cwd": home, "output": "ring"})
            time.sleep(0.5)
            client.close()
            os.killpg(proc.pid, signal.SIGKILL)                  # the supervisor killed: its children go on, orphaned
            proc.wait()
            end = time.time() + 10
            while time.time() < end:
                try:
                    os.kill(got["pid"], 0)
                except ProcessLookupError:
                    break
                time.sleep(0.1)
            else:
                os.kill(got["pid"], signal.SIGKILL)
                self.fail("the supervised process outlived its supervisor")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
            shutil.rmtree(tmp, ignore_errors=True)


class ClientTest(unittest.TestCase):
    def test_no_supervisor_is_gone_at_once(self):
        tmp = tempfile.mkdtemp(prefix="gx-sv-")
        try:
            t0 = time.time()
            with self.assertRaises(sv.Gone):
                sv.connect(tmp)
            self.assertIsNone(sv.running(tmp))
            self.assertLess(time.time() - t0, 5)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
