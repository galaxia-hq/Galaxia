"""A Galaxia home started on a machine (galaxia/core/machines/servers.py; DESIGN.md, "Step 27", 1), the machine played:
Node and Python checked there (too old: refused, nothing copied), the checkout copied in and installed, built and
started there in that order, its address read and kept; a folder there already asked about first (into it: an update);
a failed install said and nothing kept; stopping it runs `stop --all` there and drops the record, its folders left;
whether a home answers, asked there and kept a while; and the calls through the service's interface (1.2)."""

import json
import os
import shlex
import shutil
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.core.machines import machines_client, servers  # noqa: E402
from galaxia.core.machines.jobs import Jobs  # noqa: E402
from galaxia.core.machines.made import Made  # noqa: E402
from galaxia.utils import rpc  # noqa: E402
from test_machines_kinds import FakeMachines, FakeRunner, finished  # noqa: E402

ADDRESS = {"url": "http://127.0.0.1:4300", "pid": 4242, "host": "127.0.0.1", "cwd": "/home/me/galaxia"}


def has(argv, script):
    """Whether `argv` runs `script` there (quoted for the machine's shell, as its transport passes it)."""
    return shlex.quote(script) in argv or script in argv


def machine(node="22.22.2", python="3.11.2", install=0, build=0, start=0, there=False, state="running"):
    """The machine's side played (FakeRunner's answer): each script of servers.py answered as said."""
    def answer(argv, data):
        if has(argv, servers.CHECK):
            return (0, f"{node}\n{python}\n/home/me\n".encode(), b"")
        if has(argv, servers.INSTALL):
            return (install, b"Successfully installed" if not install else b"", b"" if not install else b"No space")
        if has(argv, servers.BUILD):
            return (build, b"built", b"" if not build else b"pnpm: not found")
        if has(argv, servers.START):
            if start:
                return (start, b"galaxia: cannot listen on 127.0.0.1:4300", b"")
            return (0, ("galaxia: platform at http://127.0.0.1:4300/\n" + json.dumps(ADDRESS) + "\n").encode(), b"")
        if has(argv, servers.STOP):
            return (0, b"galaxia: stopped everything", b"")
        if has(argv, servers.STATE):
            return (0, (f"running {ADDRESS['url']}" if state == "running" else "stopped").encode(), b"")
        if "sh" in argv and any("there" in a for a in argv):       # jobs.py's THERE: whether the copy's place is
            return (0, b"there\n" if there else b"", b"")
        return (0, b"", b"")
    return answer


class Case(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="gx-srv-")
        self.addCleanup(shutil.rmtree, self.home, True)
        self.source = tempfile.mkdtemp(prefix="gx-src-")
        self.addCleanup(shutil.rmtree, self.source, True)
        for name in ("build.mjs", "pyproject.toml", "README.md"):
            with open(os.path.join(self.source, name), "w") as fh:
                fh.write(name)
        self.machines = FakeMachines()
        self.machines.add("vm", ["ssh", "vm", "python3"], "~/.galaxia-node")
        self.machines.calls.clear()
        had = servers.checkout
        servers.checkout = lambda: self.source
        self.addCleanup(setattr, servers, "checkout", had)

    def servers(self, answer):
        self.runner = FakeRunner(answer)
        self.jobs = Jobs(self.machines, self.runner, Made(self.home), wait=lambda s: None)
        return servers.Servers(self.jobs, self.home)

    def ran(self, script):
        return [a for a in self.runner.ran if has(a, script)]


class ServeTest(Case):
    def test_a_home_is_copied_installed_built_and_started_there_in_order(self):
        s = self.servers(machine())
        job = finished(self.jobs, s.serve("vm", port=4300))
        self.assertEqual(job["state"], "done", job)
        order = [i for i, a in enumerate(self.runner.ran) for script in (servers.INSTALL, servers.BUILD, servers.START)
                 if has(a, script)]
        self.assertEqual(len(order), 3)
        self.assertEqual(order, sorted(order))
        copy = [a for a in self.runner.ran if "tar -x" in " ".join(a)]
        self.assertEqual(len(copy), 1, "the checkout copied once")
        self.assertIn("/home/me/galaxia", " ".join(copy[0]))
        start = self.ran(servers.START)[0]
        self.assertEqual(start[:2], ["ssh", "vm"], "run there, over the machine's own transport")
        self.assertEqual(start[-4:], ["/home/me/galaxia", shlex.quote("~/.galaxia"), "4300", "vm"])
        kept = s.record("vm")
        self.assertEqual(kept["address"], "http://127.0.0.1:4300")
        self.assertEqual((kept["code"], kept["home"], kept["port"]), ("/home/me/galaxia", "~/.galaxia", 4300))
        self.assertEqual(job["result"]["address"], "http://127.0.0.1:4300")
        with open(servers.path_of(self.home)) as fh:
            self.assertIn("vm", json.load(fh)["servers"])
        self.assertEqual(os.stat(servers.path_of(self.home)).st_mode & 0o777, 0o600)

    def test_too_old_a_node_is_refused_before_anything_is_copied(self):
        s = self.servers(machine(node="18.19.0"))
        job = finished(self.jobs, s.serve("vm"))
        self.assertEqual(job["state"], "failed")
        self.assertIn("Node there is 18.19.0", job["error"])
        self.assertFalse([a for a in self.runner.ran if "tar -x" in " ".join(a)])
        self.assertIsNone(s.record("vm"))

    def test_no_node_and_too_old_a_python_are_said(self):
        s = self.servers(machine(node=""))
        self.assertIn("not installed", finished(self.jobs, s.serve("vm"))["error"])
        s = self.servers(machine(python="3.9.2"))
        self.assertIn("Python there is 3.9.2", finished(self.jobs, s.serve("vm"))["error"])

    def test_a_failed_install_is_said_and_nothing_kept_or_started(self):
        s = self.servers(machine(install=1))
        job = finished(self.jobs, s.serve("vm"))
        self.assertEqual(job["state"], "failed")
        self.assertIn("installing Galaxia there failed", job["error"])
        self.assertIn("No space", job["error"])
        self.assertFalse(self.ran(servers.START))
        self.assertIsNone(s.record("vm"))

    def test_a_start_that_fails_is_said(self):
        s = self.servers(machine(start=1))
        job = finished(self.jobs, s.serve("vm"))
        self.assertIn("did not start there", job["error"])
        self.assertIn("cannot listen", job["error"])

    def test_a_folder_there_is_asked_about_first_and_into_it_is_an_update(self):
        s = self.servers(machine(there=True))
        job = s.serve("vm")
        deadline = time.time() + 10
        while time.time() < deadline:
            now = [j for j in self.jobs.jobs() if j["id"] == job["id"]][0]
            if now["asking"]:
                break
            time.sleep(0.02)
        self.assertEqual(now["asking"]["kind"], "folder_there")
        self.assertEqual(now["asking"]["folder"], "/home/me/galaxia")
        self.assertFalse(self.ran(servers.INSTALL), "nothing done before the answer")
        self.jobs.answer(job["id"], "into")
        self.assertEqual(finished(self.jobs, job)["state"], "done")
        self.assertTrue(self.ran(servers.START))

    def test_skipping_the_copy_starts_nothing(self):
        s = self.servers(machine(there=True))
        job = s.serve("vm")
        deadline = time.time() + 10
        while not [j for j in self.jobs.jobs() if j["id"] == job["id"]][0]["asking"] and time.time() < deadline:
            time.sleep(0.02)
        self.jobs.answer(job["id"], "skip")
        got = finished(self.jobs, job)
        self.assertEqual(got["state"], "failed")
        self.assertIn("nothing to start", got["error"])

    def test_what_is_said_is_checked_first(self):
        s = self.servers(machine())
        with self.assertRaises(rpc.NotFound):
            s.serve("nowhere")
        for bad in ({"home": "relative/home"}, {"port": 70000}, {"to": "galaxia"}):
            with self.assertRaises(rpc.Invalid, msg=bad):
                s.serve("vm", **bad)
        self.assertEqual(self.runner.ran, [])

    def test_a_second_job_on_a_machine_waits_for_the_first(self):
        s = self.servers(machine(there=True))
        s.serve("vm")
        with self.assertRaises(rpc.Refused):
            s.serve("vm")


class StopTest(Case):
    def test_stopping_runs_stop_all_there_and_drops_the_record_its_folders_left(self):
        s = self.servers(machine())
        finished(self.jobs, s.serve("vm"))
        job = finished(self.jobs, s.unserve("vm"))
        self.assertEqual(job["state"], "done", job)
        stop = self.ran(servers.STOP)[0]
        self.assertEqual(stop[-2:], ["/home/me/galaxia", shlex.quote("~/.galaxia")])
        self.assertIsNone(s.record("vm"))
        self.assertIn("stay", job["steps"][-1]["text"])
        self.assertFalse([a for a in self.runner.ran if "rm" in a])

    def test_stopping_one_never_started_is_refused(self):
        s = self.servers(machine())
        with self.assertRaises(rpc.NotFound):
            s.unserve("vm")


class StateTest(Case):
    def test_a_home_is_asked_there_and_its_answer_kept_a_while(self):
        s = self.servers(machine())
        finished(self.jobs, s.serve("vm"))
        got = s.servers()
        self.assertEqual([(g["machine"], g["state"], g["address"]) for g in got],
                         [("vm", "running", "http://127.0.0.1:4300")])
        s.servers()
        self.assertEqual(len(self.ran(servers.STATE)), 1, "asked once, then kept")

    def test_a_machine_not_reachable_is_not_asked(self):
        s = self.servers(machine())
        finished(self.jobs, s.serve("vm"))
        self.machines.machines["vm"]["state"] = "unreachable"
        self.assertEqual(s.servers()[0]["state"], "unreachable")
        self.assertFalse(self.ran(servers.STATE))

    def test_a_stopped_home_says_so(self):
        s = self.servers(machine(state="stopped"))
        finished(self.jobs, s.serve("vm"))
        self.assertEqual(s.servers()[0]["state"], "stopped")


class AddressTest(unittest.TestCase):
    def test_the_address_is_read_from_its_line_among_what_came_before(self):
        said = "galaxia: started\n{not json\n" + json.dumps(ADDRESS) + "\n"
        self.assertEqual(servers.address_of(said), "http://127.0.0.1:4300")
        self.assertIsNone(servers.address_of("galaxia: nothing\n"))
        self.assertIsNone(servers.address_of('{"url": "ftp://x"}'))

    def test_this_checkout_is_found(self):
        self.assertEqual(os.path.realpath(servers.checkout()), os.path.realpath(ROOT))


class LoginEnvTest(unittest.TestCase):
    """Galaxia started there in the login shell's environment (LOGIN_ENV): run here, for real, with a stand-in shell."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def started(self, shell: str) -> dict:
        import subprocess
        env = {"PATH": "/usr/bin:/bin", "SHELL": shell, "GALAXIA_HOME": "/h/started", "BARE": "1"}
        out = subprocess.run([sys.executable, "-c", servers.LOGIN_ENV, "/usr/bin/env"], env=env, cwd=self.dir,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return dict(line.split("=", 1) for line in out.stdout.splitlines() if "=" in line)

    def test_the_login_shells_path_and_keys_are_had_and_the_starts_home_kept(self):
        shell = os.path.join(self.dir, "login-shell")
        with open(shell, "w") as fh:  # a login shell: its profile sets PATH, a key, and a home of its own; then -c
            fh.write('#!/bin/sh\nexport PATH="/home/me/.local/bin:$PATH" SOME_API_KEY=k GALAXIA_HOME=/h/profile\n'
                     'echo "a profile says things" >&2; echo "and on stdout"\nshift\nexec /bin/sh -c "$1"\n')
        os.chmod(shell, 0o755)
        env = self.started(shell)
        self.assertEqual(env["PATH"], "/home/me/.local/bin:/usr/bin:/bin")
        self.assertEqual(env["SOME_API_KEY"], "k")
        self.assertEqual(env["GALAXIA_HOME"], "/h/started", "what the start sets is kept over the profile's")
        self.assertEqual(os.path.realpath(env["PWD"]), os.path.realpath(self.dir))

    def test_a_shell_that_fails_leaves_the_environment_as_it_is(self):
        env = self.started(os.path.join(self.dir, "no-such-shell"))
        self.assertEqual((env["PATH"], env["BARE"], env["GALAXIA_HOME"]), ("/usr/bin:/bin", "1", "/h/started"))

    def test_start_runs_galaxia_through_it(self):
        self.assertIn("-c " + shlex.quote(servers.LOGIN_ENV) + " .venv/bin/galaxia", servers.START)


class StartScriptTest(unittest.TestCase):
    """START run here, for real, on a stand-in copy: its python the venv's, its `galaxia` a script saying an address."""

    def test_the_home_is_told_its_machines_name_then_started_and_its_address_said(self):
        import subprocess
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        code, home = os.path.join(root, "galaxia"), os.path.join(root, "home")
        os.makedirs(os.path.join(code, ".venv", "bin"))
        os.symlink(sys.executable, os.path.join(code, ".venv", "bin", "python"))
        galaxia = os.path.join(code, ".venv", "bin", "galaxia")
        with open(galaxia, "w") as fh:  # what `galaxia restart` leaves: the address it serves at
            fh.write('#!/bin/sh\nmkdir -p "$GALAXIA_HOME/run"\necho started\n'
                     'echo \'{"url": "http://127.0.0.1:4300"}\' > "$GALAXIA_HOME/run/address.json"\n')
        os.chmod(galaxia, 0o755)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "SHELL": os.path.join(root, "no-shell"), "HOME": root}
        ran = subprocess.run(["sh", "-c", servers.START, "sh", code, home, "4300", "gcpvm"], env=env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        with open(os.path.join(home, "machine.json")) as fh:
            self.assertEqual(json.load(fh), {"name": "gcpvm"})
        self.assertEqual(servers.address_of(ran.stdout), "http://127.0.0.1:4300")


class InterfaceTest(unittest.TestCase):
    def test_the_interface_has_the_calls_and_its_clients_are_current(self):
        ops = {op for op in dir(machines_client.Client) if not op.startswith("_")}
        self.assertTrue({"serve", "unserve", "servers"} <= ops)
        self.assertEqual(machines_client.VERSION, "1.2")


if __name__ == "__main__":
    unittest.main()
