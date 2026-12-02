"""What differs by OS, run for real on this one: a process and what it started ended (galaxia/utils/processes/), one
`ag home migrate` at a time in a home (its lock), and a policy's background job started as a process of its own
(galaxia/agents/context/worker/jobs.py)."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from galaxia.agents.context.home.__main__ import _locked  # noqa: E402
from galaxia.utils.processes import end_group, running  # noqa: E402

CHILD = "import time; time.sleep(60)"
PARENT = ("import subprocess, sys, time; child = subprocess.Popen([sys.executable, '-c', sys.argv[1]]); "
          "print(child.pid, flush=True); time.sleep(60)")


class EndGroupTest(unittest.TestCase):
    def gone(self, pid):
        until = time.time() + 10
        while time.time() < until and running(pid):
            time.sleep(0.1)
        return not running(pid)

    def test_a_process_and_what_it_started_are_ended(self):
        for force in (False, True):
            parent = subprocess.Popen([sys.executable, "-c", PARENT, CHILD], stdout=subprocess.PIPE, text=True,
                                      start_new_session=True)
            self.addCleanup(parent.stdout.close)
            child = int(parent.stdout.readline())
            end_group(parent.pid, force)
            parent.wait(timeout=10)
            self.assertTrue(self.gone(child), f"force={force}: what it started still runs")

    def test_none_there_is_said(self):
        parent = subprocess.Popen([sys.executable, "-c", ""], start_new_session=True)
        parent.wait(timeout=30)
        with self.assertRaises(ProcessLookupError):
            end_group(parent.pid)


HOLD = ("import os, sys, time; f = open(sys.argv[1], 'a'); print(os.getpid(), flush=True); time.sleep(60)")
#: A reader of the file (migrate.py's `reader`): it says so in the home its second argument names, then holds it.
READS = ("import os, sys, time; sys.path.insert(0, sys.argv[3]); from galaxia.agents.context.store import migrate; "
         "migrate.reader(sys.argv[2]); f = open(sys.argv[1], 'a'); print(os.getpid(), flush=True); time.sleep(60)")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class HoldersTest(unittest.TestCase):
    """Who has a gatherer's file open, as the storage upgrade asks before it moves the read log (store/migrate.py):
    lsof or /proc, and on Windows the Restart Manager. The process is the one that prints its pid: Windows' venv
    python.exe starts the real one as a child."""

    def hold(self, path, *extra, code=HOLD):
        p = subprocess.Popen([sys.executable, "-c", code, path, *extra], stdout=subprocess.PIPE, text=True,
                             start_new_session=True)
        self.addCleanup(self.end, p)                  # before the folder goes: Windows can't delete a file held open
        return int(p.stdout.readline())

    def end(self, p):
        try:
            end_group(p.pid, force=True)              # the venv launcher and the python it started
        except ProcessLookupError:
            pass
        p.wait(timeout=10)
        p.stdout.close()

    def test_an_older_ag_holding_the_file_is_found_and_a_reader_is_not(self):
        from galaxia.agents.context.store import migrate
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "context.db")
        open(path, "w").close()
        if migrate._others(path) is None:
            self.skipTest("nothing here tells what has a file open")
        self.assertEqual(migrate.older(path, tmp.name), [])
        ag = self.hold(path)
        reader = self.hold(path, tmp.name, ROOT, code=READS)          # a reader, as it says
        self.assertTrue({ag, reader} <= migrate._others(path))
        self.assertTrue(os.path.exists(os.path.join(tmp.name, migrate.READERS, str(reader))))
        started = migrate._process(ag)
        self.assertLess(abs(started[0] - time.time()), 120)
        self.assertIn(HOLD[:20], started[1])
        self.assertEqual(migrate.older(path, tmp.name), [])           # started after the code: this ag's
        with unittest.mock.patch.object(migrate, "code_since", return_value=time.time() + 3600):
            found = migrate.older(path, tmp.name)                     # as if started before it: an older ag's
        self.assertEqual([int(x.split()[0]) for x in found], [ag])

    def test_a_reader_s_file_names_it_only_while_it_runs(self):
        from galaxia.agents.context.store import migrate
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ran = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[2]); "
                              "from galaxia.agents.context.store import migrate; print(migrate.reader(sys.argv[1]))",
                              tmp.name, ROOT], capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertFalse(os.path.exists(ran.stdout.strip()))          # removed as it exited
        os.makedirs(os.path.join(tmp.name, migrate.READERS), exist_ok=True)
        with open(os.path.join(tmp.name, migrate.READERS, str(os.getpid())), "w") as fh:
            fh.write('{"started": 1}')                                # another process's, the pid since reused
        mine = migrate._process(os.getpid())
        self.assertFalse(migrate._a_reader(os.getpid(), mine[0], tmp.name))


class MigrateLockTest(unittest.TestCase):
    def test_one_holder_at_a_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "migrate.lock")
            with open(path, "w") as first:
                self.assertTrue(_locked(first))
                with open(path, "w") as second:
                    self.assertFalse(_locked(second))
            with open(path, "w") as third:              # the first closed: free again
                self.assertTrue(_locked(third))


#: A policy's factory, as a job imports it (worker/jobs.py): its job `probe` writes where the job's galaxia came from,
#: the folder it runs in, and which of galaxia/agents/'s folders it could import as top-level names.
FACTORY = """
import json, os


class Policy:
    gatherers = ()

    def probe(self, group, properties, job_id):
        import galaxia
        names = {}
        for name in ("model", "runtime", "view", "agents", "core"):
            try:
                __import__(name)
                names[name] = True
            except ImportError:
                names[name] = False
        with open(properties["out"] + ".tmp", "w") as fh:
            json.dump({"galaxia": galaxia.__file__, "cwd": os.getcwd(), "top_level": names}, fh)
        os.replace(properties["out"] + ".tmp", properties["out"])


def make():
    return Policy()
"""
class JobsTest(unittest.TestCase):
    """A policy's background job (galaxia/agents/context/worker/jobs.py) runs this checkout's galaxia from its root, with
    `-P`, whatever its caller's PYTHONPATH and folder -- none of galaxia/agents/'s folders importable as names of their
    own."""

    def test_a_job_started_with_no_pythonpath_runs_this_checkout_from_its_root(self):
        from galaxia.agents.context.worker import jobs
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(os.path.join(tmp.name, "factory_probe.py"), "w") as fh:
            fh.write(FACTORY)
        out, log = os.path.join(tmp.name, "probe.json"), os.path.join(tmp.name, "job.log")
        self.assertIn("-P", jobs.command("g", None, "probe", 1, factory="factory_probe:make"))
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        with unittest.mock.patch.dict(os.environ, env, clear=True):
            jobs.spawn("g", {"out": out}, "probe", 1, factory="factory_probe:make", paths=[tmp.name], log=log)
        until = time.time() + 60
        while time.time() < until and not os.path.exists(out):
            time.sleep(0.1)
        with open(log, encoding="utf-8") as fh:
            said = fh.read()
        self.assertTrue(os.path.exists(out), f"the job wrote nothing; its log:\n{said}")
        with open(out, encoding="utf-8") as fh:
            got = json.load(fh)
        self.assertEqual(os.path.realpath(got["galaxia"]), os.path.realpath(os.path.join(ROOT, "galaxia", "__init__.py")))
        self.assertEqual(os.path.realpath(got["cwd"]), os.path.realpath(ROOT))
        self.assertEqual(got["top_level"], {"model": False, "runtime": False, "view": False, "agents": False,
                                            "core": False})


if __name__ == "__main__":
    unittest.main()
