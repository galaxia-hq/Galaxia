"""galaxia/utils/processes/ (step 20): the one copy of whether a pid runs (`running`) and of whether a process is still
the one recorded (recorded.py), each copy's answers kept -- the options that told them apart -- run for real on this
OS, and against a /proc of the test's own where the answer depends on what /proc holds."""

import importlib
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.utils import processes  # noqa: E402
from galaxia.utils.processes import recorded  # noqa: E402

LINUX = os.path.isdir("/proc/self")


def _reaped_pid() -> int:
    """A pid that ran a moment ago and runs no more (its process ended and was reaped)."""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


class RunningTest(unittest.TestCase):
    def test_this_process_runs_and_one_that_ended_does_not(self):
        self.assertTrue(processes.running(os.getpid()))
        self.assertTrue(processes.running(str(os.getpid())))                 # its digits: a pid all the same
        self.assertFalse(processes.running(_reaped_pid()))

    def test_no_number_is_no_process(self):
        for pid in (None, "", "x", object(), [1]):
            self.assertFalse(processes.running(pid), pid)

    def test_no_pid_above_none_is_a_group_s(self):
        """0 or less names no one process: os.kill would take it for a process group (0: the caller's own, which
        always runs; the platform's copy, galaxia_home.alive, said False, and so do all now). Nothing is sent."""
        for pid in (0, -1, -os.getpid()):
            self.assertFalse(processes.running(pid), pid)

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "pid 1 is another user's on POSIX, for a user not root")
    def test_another_user_s_process_runs_unless_the_user_s_own_are_asked_for(self):
        self.assertTrue(processes.running(1))                               # init / launchd: root's
        self.assertFalse(processes.running(1, another_user=False))          # ag's home merge: what of the home's runs
        self.assertTrue(processes.running(os.getpid(), another_user=False))


class RecordedTest(unittest.TestCase):
    """recorded.py against a /proc laid out by the test: a boot's id, and a process's stat."""

    PID, TICKS, BOOT = 4242, "987654", "boot-1"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.proc = tmp.name
        patch = unittest.mock.patch.object(recorded, "PROC", self.proc)
        patch.start()
        self.addCleanup(patch.stop)
        self.boot(self.BOOT)
        self.stat(self.PID, self.TICKS)

    def boot(self, boot_id):
        os.makedirs(os.path.join(self.proc, "sys", "kernel", "random"), exist_ok=True)
        with open(os.path.join(self.proc, "sys", "kernel", "random", "boot_id"), "w") as fh:
            fh.write(boot_id + "\n")

    def stat(self, pid, ticks, fields=52):
        """/proc/<pid>/stat: its command holds spaces and ')' (as a program may name itself), its start the 22nd field."""
        os.makedirs(os.path.join(self.proc, str(pid)), exist_ok=True)
        after = ["S"] + [str(i) for i in range(1, fields - 2)]
        if len(after) > 19:
            after[19] = ticks
        with open(os.path.join(self.proc, str(pid), "stat"), "w") as fh:
            fh.write(f"{pid} (a (b) c) " + " ".join(after) + "\n")

    def test_identity_is_the_boot_and_the_start(self):
        started = f"{self.BOOT}:{self.TICKS}"
        self.assertEqual(recorded.identity(self.PID), {"pid": self.PID, "started": started})
        self.assertEqual(recorded.identity(str(self.PID)), {"pid": self.PID, "started": started})   # digits: a pid
        self.assertIsNone(recorded.identity(self.PID + 1))                   # no such process
        self.assertIsNone(recorded.identity(None))
        self.assertIsNone(recorded.identity("x"))

    def test_the_same_process_runs_a_later_one_is_not_it(self):
        self.assertTrue(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}"))
        self.assertFalse(recorded.alive(self.PID, f"{self.BOOT}:1"))          # its pid given to a later process
        self.assertFalse(recorded.alive(self.PID, f"boot-0:{self.TICKS}"))    # a process of another boot
        self.assertFalse(recorded.alive(self.PID + 1, f"{self.BOOT}:{self.TICKS}"))   # gone
        for options in ({}, {"start_unreadable": False}):                     # both copies agreed on all of it
            self.assertTrue(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}", **options))
            self.assertFalse(recorded.alive(self.PID + 1, f"{self.BOOT}:{self.TICKS}", **options))

    def test_nothing_recorded_cannot_be_told(self):
        for pid, started in ((None, None), (self.PID, None), (str(self.PID), f"{self.BOOT}:{self.TICKS}"),
                             (None, f"{self.BOOT}:{self.TICKS}")):
            self.assertIsNone(recorded.alive(pid, started), (pid, started))
            self.assertIsNone(recorded.alive(pid, started, start_unreadable=False), (pid, started))

    def test_no_proc_cannot_be_told(self):
        with unittest.mock.patch.object(recorded, "PROC", os.path.join(self.proc, "none")):
            self.assertIsNone(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}"))
            self.assertIsNone(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}", start_unreadable=False))
            self.assertIsNone(recorded.identity(self.PID))

    def test_a_start_that_cannot_be_read_is_each_copy_s_answer(self):
        """The one place the copies differed: a process with the pid whose start can't be read. The agent layer's
        (store/home.py's process_alive) said it can't be told (None, the default); ag's (its store's processes.py) and
        the hook server's (peer.py) said it is not that process (False)."""
        os.remove(os.path.join(self.proc, "sys", "kernel", "random", "boot_id"))          # no boot id
        self.assertIsNone(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}"))
        self.assertIs(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}", start_unreadable=False), False)
        self.assertIsNone(recorded.identity(self.PID))
        self.boot(self.BOOT)
        self.stat(self.PID, self.TICKS, fields=12)                                      # a stat too short
        self.assertIsNone(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}"))
        self.assertIs(recorded.alive(self.PID, f"{self.BOOT}:{self.TICKS}", start_unreadable=False), False)
        self.assertIsNone(recorded.identity(self.PID))

    def test_ag_s_old_place_answers_as_ag_s_copy_did(self):
        """The forwarder left for processes started before the move (tests/test_layers.py's FORWARDERS): its `alive`
        is ag's copy's, its `identity` the one."""
        old = importlib.import_module("ag.ag_harness.store.processes")
        self.assertIs(old.identity, recorded.identity)
        self.assertTrue(old.alive(self.PID, f"{self.BOOT}:{self.TICKS}"))
        os.remove(os.path.join(self.proc, "sys", "kernel", "random", "boot_id"))
        self.assertIs(old.alive(self.PID, f"{self.BOOT}:{self.TICKS}"), False)


@unittest.skipUnless(LINUX, "no /proc: a process's start cannot be read")
class RecordedOnThisSystemTest(unittest.TestCase):
    def test_a_child_while_it_runs_and_once_it_has_ended(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(child.kill)
        me = recorded.identity(child.pid)
        self.assertEqual(me["pid"], child.pid)
        self.assertTrue(recorded.alive(me["pid"], me["started"]))
        child.kill()
        child.wait()
        self.assertFalse(recorded.alive(me["pid"], me["started"]))
        self.assertFalse(recorded.alive(me["pid"], me["started"], start_unreadable=False))


@unittest.skipIf(LINUX, "this system has /proc")
class NoProcHereTest(unittest.TestCase):
    def test_nothing_can_be_told(self):
        self.assertIsNone(recorded.identity(os.getpid()))
        self.assertIsNone(recorded.alive(os.getpid(), "boot:1"))


if __name__ == "__main__":
    unittest.main()
