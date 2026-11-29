"""Which ag the agent layer runs (agent_layer/runtime/launch.py's `ag_command`, `own_ag`, `ag_folder`, `agent_env`):
this Python's own -- the one its installation has, Galaxia's own (its ag/) -- whatever `ag` comes first on the PATH, and
whatever ag's checkout the working directory or PYTHONPATH hold (the user's ~/.local/bin/ag, actor-gatherer's checkout:
another ag); and an agent's `ag` the same one, first on its PATH, no other ag on its PYTHONPATH. AG_COMMAND, where set,
says how ag runs, and nothing is changed for it. The daemon's own: test_daemon.py's OwnAgTest."""

import contextlib
import importlib.metadata
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_layer.runtime import launch, sessions  # noqa: E402
from home_kit import home, own  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Another ag's `ag`, as the user's ~/.local/bin/ag is actor-gatherer's: it says it ran, in the file DECOY_LOG names.
DECOY = """#!/bin/sh
echo "decoy $0" >> "$DECOY_LOG"
exit 7
"""
# Another ag's command module, in a checkout of it (actor-gatherer's): the same.
DECOY_MAIN = """import os, sys
with open(os.environ["DECOY_LOG"], "a") as fh:
    fh.write("decoy checkout " + __file__ + "\\n")
sys.exit(7)
"""


def decoys(top: str) -> dict:
    """Another ag in every place one may be found: an `ag` on the PATH (bin/), a checkout of one (checkout/: its `ag`
    and `harness_kit` packages, `ag.cli` saying it ran), and the modules it gives an agent's Python
    (checkout/ag/cli/pylib: agapps)."""
    bin_dir, checkout = os.path.join(top, "bin"), os.path.join(top, "checkout")
    pylib = os.path.join(checkout, "ag", "cli", "pylib")
    for folder in (bin_dir, pylib, os.path.join(checkout, "harness_kit")):
        os.makedirs(folder)
    with open(os.path.join(bin_dir, "ag"), "w") as fh:
        fh.write(DECOY)
    os.chmod(os.path.join(bin_dir, "ag"), 0o755)
    for path, text in (("ag/__init__.py", ""), ("ag/cli/__init__.py", ""), ("ag/cli/__main__.py", DECOY_MAIN),
                       ("ag/cli/main.py", DECOY_MAIN), ("harness_kit/__init__.py", ""), ("ag/cli/pylib/agapps.py", "")):
        with open(os.path.join(checkout, path), "w") as fh:
            fh.write(text)
    return {"bin": bin_dir, "checkout": checkout, "pylib": pylib, "log": os.path.join(top, "decoy.log")}


class OwnAgBase(unittest.TestCase):
    """A home of the test's own; another ag on the PATH, in a checkout, and its modules for an agent's Python; no
    AG_COMMAND."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="galaxia-own-ag-")
        self.addCleanup(self.tmp.cleanup)
        saved = home.point_at(os.path.join(self.tmp.name, "home"))
        self.addCleanup(home.point_at, saved)
        self.decoy = decoys(self.tmp.name)
        self.mine = os.path.join(self.tmp.name, "mine")             # a folder of the user's own on PYTHONPATH: kept
        os.makedirs(self.mine)
        env = unittest.mock.patch.dict(os.environ, {
            "PATH": self.decoy["bin"] + os.pathsep + os.environ.get("PATH", ""), "DECOY_LOG": self.decoy["log"],
            "PYTHONPATH": os.pathsep.join([ROOT, self.decoy["checkout"], self.decoy["pylib"], self.mine])})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("AG_COMMAND", None)
        quiet = contextlib.redirect_stderr(io.StringIO())       # which ag runs, as the log says it: not in the suite's
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def decoy_ran(self) -> str:
        try:
            with open(self.decoy["log"]) as fh:
                return fh.read()
        except OSError:
            return ""

    def usage(self) -> str:
        """What this Python's own ag says for `ag --help`, as its installation has it (nothing of the decoys)."""
        done = subprocess.run([sys.executable, "-E", "-P", "-m", "ag.cli", "--help"], capture_output=True, text=True,
                              timeout=60, cwd=self.tmp.name)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout


class OwnAgTest(OwnAgBase):
    def test_it_is_this_python_s_own_whatever_its_path_holds(self):
        """`own_ag`: ag as this Python's installation has it -- its folder, the distribution that installed it
        (Galaxia's, since ag is one of its packages) and its version -- not the checkout PYTHONPATH names first."""
        found = launch.own_ag()
        self.assertIsNotNone(found)
        self.assertTrue(os.path.isfile(os.path.join(found["package"], "cli", "main.py")))
        self.assertNotEqual(os.path.realpath(found["package"]),
                            os.path.realpath(os.path.join(self.decoy["checkout"], "ag")))
        self.assertIn(found["distribution"], importlib.metadata.packages_distributions()["ag"])     # "galaxia"
        self.assertEqual(found["version"], importlib.metadata.version(found["distribution"]))

    def test_the_daemon_runs_it_on_this_python_not_the_path_s(self):
        """`ag_command`: this Python's own ag, with no working directory on its path -- run in a checkout of another ag
        (an agent's folder may be actor-gatherer's), that one is not imported -- and the decoy first on the PATH never
        runs."""
        command = launch.ag_command()
        self.assertEqual(command, [sys.executable, "-P", "-m", "ag.cli"])
        done = subprocess.run([*command, "--help"], capture_output=True, text=True, timeout=60,
                              cwd=self.decoy["checkout"], env=launch.agent_env())
        self.assertEqual((done.returncode, done.stdout), (0, self.usage()), done.stderr)
        self.assertEqual(self.decoy_ran(), "")
        s = {"session_id": "s1", "harness": "claude", "gatherer": "g", "permission_mode": "auto", "cwd": self.tmp.name}
        with unittest.mock.patch.object(launch, "launch_group", return_value="g"):
            argv = launch.headless_command(s, False, lambda s: "s1", lambda s: [])
        self.assertEqual(argv[:4], command)

    def test_which_one_is_said_once(self):
        said = io.StringIO()
        with contextlib.redirect_stderr(said), unittest.mock.patch.object(launch, "_SAID", set()):
            launch.ag_command()
            launch.ag_command()
        found = launch.own_ag()
        self.assertEqual(said.getvalue().splitlines(),
                         [f"agent layer: runs ag {found['version']} from {found['package']}, this Python's own: "
                          f"{sys.executable} -P -m ag.cli"])

    def test_an_agent_s_ag_is_this_one(self):
        """`agent_env`: first on its PATH a folder of `ag` alone (no python or pip of Galaxia's to take for its
        project's), which runs this Python's own; no other ag on its PYTHONPATH -- the checkout, its modules for an
        agent's Python -- the rest of it kept, in order. This checkout holds ag too (since step 16): kept where it is
        this Python's own ag's (Galaxia installed editable from it), another ag where Galaxia is installed apart."""
        env = sessions.agent_env()
        folder = env["PATH"].split(os.pathsep)[0]
        self.assertEqual(folder, own.bin_folder())
        self.assertEqual(os.listdir(folder), ["ag"])
        self.assertEqual(shutil.which("ag", path=env["PATH"]), os.path.join(folder, "ag"))
        self.assertEqual(env["PATH"].split(os.pathsep)[1:], os.environ["PATH"].split(os.pathsep))
        ours = os.path.realpath(launch.own_ag()["package"]) == os.path.realpath(os.path.join(ROOT, "ag"))
        self.assertEqual(env["PYTHONPATH"], os.pathsep.join([ROOT, self.mine] if ours else [self.mine]))
        done = subprocess.run(["sh", "-c", "ag --help"], capture_output=True, text=True, timeout=60,
                              cwd=self.decoy["checkout"], env=env)
        self.assertEqual((done.returncode, done.stdout), (0, self.usage()), done.stderr)
        self.assertEqual(self.decoy_ran(), "")
        again = sessions.agent_env(env)                       # an agent's own, made again: the folder once
        self.assertEqual(again["PATH"], env["PATH"])
        actor = sessions.actor_env({"session_id": "a1"}, env)
        self.assertEqual(actor["PATH"], env["PATH"])

    def test_the_folder_of_this_ag_itself_is_no_other(self):
        """`_another_ag`: the folder holding this Python's own ag -- Galaxia's checkout, installed editable, which the
        daemon puts first on its PYTHONPATH -- is not another ag's; a checkout holding another ag is."""
        package = launch.own_ag()["package"]
        self.assertFalse(launch._another_ag(os.path.dirname(package), package))
        self.assertTrue(launch._another_ag(self.decoy["checkout"], package))
        self.assertTrue(launch._another_ag(self.decoy["pylib"], package))

    def test_its_script_is_written_again_where_it_is_not_this_python_s(self):
        path = os.path.join(launch.ag_folder(), "ag")
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\nexec /another/python -m ag.cli \"$@\"\n")
        launch.agent_env()
        with open(path) as fh:
            self.assertIn(f"exec {sys.executable} -P -m ag.cli", fh.read())
        self.assertTrue(os.access(path, os.X_OK))

    def test_ag_command_says_how_ag_runs_and_nothing_is_changed_for_it(self):
        with unittest.mock.patch.dict(os.environ, {"AG_COMMAND": "my-ag --flag"}):
            self.assertEqual(launch.ag_command(), ["my-ag", "--flag"])
            env = launch.agent_env()
        self.assertEqual((env["PATH"], env["PYTHONPATH"]), (os.environ["PATH"], os.environ["PYTHONPATH"]))
        self.assertFalse(os.path.exists(own.bin_folder()))

    def test_with_no_ag_of_its_own_the_path_s_runs(self):
        """A Python with no ag installed (ag on its PATH alone): the PATH's, as before -- nothing of its PYTHONPATH
        taken out, no folder put first."""
        said = io.StringIO()
        with unittest.mock.patch.object(launch, "own_ag", return_value=None), contextlib.redirect_stderr(said), \
                unittest.mock.patch.object(launch, "_SAID", set()):
            self.assertEqual(launch.ag_command(), [os.path.join(self.decoy["bin"], "ag")])
            env = launch.agent_env()
        self.assertIn("no ag installed for", said.getvalue())
        self.assertEqual((env["PATH"], env["PYTHONPATH"]), (os.environ["PATH"], os.environ["PYTHONPATH"]))


if __name__ == "__main__":
    unittest.main()
