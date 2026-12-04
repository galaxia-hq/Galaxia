"""Where `import galaxia_app` finds the library and `import galaxia_interface` the interface it is built on: this
checkout's copies, wherever Galaxia's code and tests run from -- a worktree on PYTHONPATH included, whatever copy an
editable install of another checkout maps either to (its finder, appended to sys.meta_path, is never asked:
application_layer puts this checkout's folders first on sys.path, and galaxia_app the interface beside it) -- an app's
process on Galaxia's Python too (its PYTHONPATH: the library's folder alone); a wheel ships each as a package of its
own; and on their own, `pip install application_layer/interface application_layer/sdk` into a fresh environment is all
an app needs."""

import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import application_layer  # noqa: E402
from galaxia_app import conformance  # noqa: E402

LIBRARY = os.path.join(ROOT, "application_layer", "sdk")
INTERFACE = os.path.join(ROOT, "application_layer", "interface")
#: What an editable install of another checkout does: a finder appended to sys.meta_path, mapping galaxia_app and
#: galaxia_interface to its copies.
DECOY = '''
import importlib.util, os, sys

class OtherCheckout:
    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if name not in ("galaxia_app", "galaxia_interface"):
            return None
        decoy = os.path.join(os.path.dirname({decoy!r}), name)
        return importlib.util.spec_from_file_location(name, os.path.join(decoy, "__init__.py"),
                                                      submodule_search_locations=[decoy])

sys.meta_path.append(OtherCheckout)
'''


class ResolutionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.decoy = os.path.join(self.tmp, "other-checkout", "galaxia_app")
        for name in ("galaxia_app", "galaxia_interface"):
            os.makedirs(os.path.join(self.tmp, "other-checkout", name))
            with open(os.path.join(self.tmp, "other-checkout", name, "__init__.py"), "w") as fh:
                fh.write("WHOSE = 'the other checkout'\n")
        # a worktree: this checkout's application_layer package and its interface's and library's folders, elsewhere
        self.worktree = os.path.join(self.tmp, "worktree")
        os.makedirs(os.path.join(self.worktree, "application_layer"))
        shutil.copy(os.path.join(ROOT, "application_layer", "__init__.py"),
                    os.path.join(self.worktree, "application_layer", "__init__.py"))
        for root, name in ((LIBRARY, "galaxia_app"), (INTERFACE, "galaxia_interface")):
            shutil.copytree(os.path.join(root, name),
                            os.path.join(self.worktree, "application_layer", os.path.basename(root), name),
                            ignore=shutil.ignore_patterns("__pycache__"))

    def run_python(self, code: str, env: dict) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-c", DECOY.format(decoy=self.decoy) + code], env=env, cwd=self.tmp,
                              capture_output=True, text=True, timeout=60)

    def test_from_a_worktree_its_own_copy_whatever_another_checkout_s_install_maps(self):
        env = {**os.environ, "PYTHONPATH": self.worktree}
        done = self.run_python("import application_layer, galaxia_app, galaxia_interface; print(galaxia_app.__file__);"
                               " print(galaxia_interface.__file__)", env)
        self.assertEqual(done.stdout.split(), [
            os.path.join(self.worktree, "application_layer", "sdk", "galaxia_app", "__init__.py"),
            os.path.join(self.worktree, "application_layer", "interface", "galaxia_interface", "__init__.py")],
            done.stderr)
        alone = self.run_python("import galaxia_app; print(galaxia_app.__file__)", env)   # the hazard is real: asked
        self.assertNotEqual(alone.stdout.strip(), os.path.join(self.worktree, "application_layer",   # first, another
                                                               "sdk", "galaxia_app",                  # copy answers
                                                               "__init__.py"), alone.stderr)          # (the stand-in,
        #                                                       or this machine's own install of another checkout)
        late = self.run_python("import galaxia_app\nimport application_layer", env)       # and is not let pass
        self.assertNotEqual(late.returncode, 0)
        self.assertIn("import application_layer first", late.stderr)

    def test_the_library_alone_on_the_path_takes_the_interface_beside_it(self):
        env = {**os.environ, "PYTHONPATH": os.path.join(self.worktree, "application_layer", "sdk")}
        done = self.run_python("import galaxia_app, galaxia_interface; print(galaxia_interface.__file__)", env)
        self.assertEqual(done.stdout.strip(), os.path.join(self.worktree, "application_layer", "interface",
                                                           "galaxia_interface", "__init__.py"), done.stderr)
        late = self.run_python("import galaxia_interface\nimport galaxia_app", env)        # another's taken first:
        self.assertNotEqual(late.returncode, 0)                                            # not let pass
        self.assertIn("galaxia_interface was imported from", late.stderr)

    def test_this_checkout_s_own_tests_and_platform_find_this_copy(self):
        import galaxia_app
        import galaxia_app.manifest
        import galaxia_interface
        self.assertEqual(os.path.dirname(galaxia_app.__file__), os.path.join(LIBRARY, "galaxia_app"))
        self.assertEqual(os.path.dirname(galaxia_interface.__file__), os.path.join(INTERFACE, "galaxia_interface"))
        self.assertEqual((application_layer.LIBRARY_ROOT, application_layer.INTERFACE_ROOT), (LIBRARY, INTERFACE))
        self.assertIs(galaxia_app.manifest, galaxia_interface.manifest)    # a module moved: the same, re-exported

    def test_an_app_s_process_on_galaxia_s_python_imports_this_checkout_s_copy(self):
        # as the platform starts one with no environment of its own (galaxia/platform/src/apps/backends/process.ts:
        # its name, unbuffered output, the library's folder alone on its path: shared/build_paths.ts's `sdk`)
        env = {**{k: v for k, v in os.environ.items() if k != "PYTHONPATH"}, "GALAXIA_APP": "probe",
               "PYTHONUNBUFFERED": "1", "PYTHONPATH": LIBRARY}
        done = self.run_python("import galaxia_app, galaxia_interface; print(galaxia_app.__file__); "
                               "print(galaxia_interface.__file__)", env)
        self.assertEqual(done.stdout, "", "an app's process: its print the log's (stderr), never the protocol's")
        self.assertEqual(done.stderr.split(), [os.path.join(LIBRARY, "galaxia_app", "__init__.py"),
                                               os.path.join(INTERFACE, "galaxia_interface", "__init__.py")])

    def test_a_wheel_and_an_editable_install_ship_it_as_its_own_package(self):
        with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
            found = tomllib.load(fh)["tool"]["setuptools"]["packages"]["find"]
        self.assertIn("application_layer/sdk", found["where"])            # setuptools maps galaxia_app there,
        self.assertIn("application_layer/interface", found["where"])      # and galaxia_interface there
        self.assertLessEqual({"galaxia_app*", "galaxia_interface*"}, set(found["include"]))
        self.assertLessEqual({"application_layer.sdk", "application_layer.interface"},   # never a second copy under
                             set(found["exclude"]))                                       # application_layer
        for root, name in ((LIBRARY, "galaxia-app"), (INTERFACE, "galaxia-interface")):
            with open(os.path.join(root, "pyproject.toml"), "rb") as fh:
                own = tomllib.load(fh)
            self.assertEqual((own["project"]["name"], own["project"]["dependencies"]), (name, []))
        with open(os.path.join(INTERFACE, "pyproject.toml"), "rb") as fh:          # its data ships with it
            self.assertIn("data/*.json", tomllib.load(fh)["tool"]["setuptools"]["package-data"]["galaxia_interface"])


class StandaloneTest(unittest.TestCase):
    """`pip install application_layer/interface application_layer/sdk` into a fresh environment: `import galaxia_app`
    works with nothing else, and an app runs on it (notepad, through the conformance check). pip fetches setuptools to
    build them: with no network and none cached, skipped."""

    def test_installed_alone_an_app_runs_on_it(self):
        tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        srcs = []                                          # copies: a build leaves its files beside the source
        for root in (INTERFACE, LIBRARY):
            srcs.append(os.path.join(tmp, "src", os.path.basename(root)))
            shutil.copytree(root, srcs[-1], ignore=shutil.ignore_patterns("__pycache__", "build", "*.egg-info"))
        venv = os.path.join(tmp, "venv")
        subprocess.run([sys.executable, "-m", "venv", venv], check=True, timeout=120)
        py = os.path.join(venv, "bin", "python")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
        done = subprocess.run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *srcs], env=env,
                              capture_output=True, text=True, timeout=600)
        if done.returncode != 0 and ("setuptools" in done.stderr or "network" in done.stderr.lower()):
            self.skipTest(f"pip could not build it here: {done.stderr.strip().splitlines()[-1]}")
        self.assertEqual(done.returncode, 0, done.stderr)
        where = subprocess.run([py, "-c", "import galaxia_app, galaxia_interface.definition, sys; "  # (its data read)
                                "print(galaxia_app.__file__); print(sorted(m.split('.')[0] for m in sys.modules "
                                "if m.split('.')[0] in ('application_layer', 'ag', 'agent_layer', 'galaxia')))"],
                               env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
        lines = where.stdout.split("\n")
        self.assertTrue(lines[0].startswith(os.path.join(venv, "lib")), where.stdout + where.stderr)
        self.assertEqual(lines[1], "[]")                    # nothing of Galaxia's but the library
        got = conformance.check([py, "-m", "notepad.backend"],
                                os.path.join(ROOT, "tests", "apps", "notepad"), env=env)
        self.assertTrue(all(passed for _, passed, _ in got), got)


if __name__ == "__main__":
    unittest.main()
