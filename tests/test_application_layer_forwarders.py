"""The old names step 15.12b moved, kept a release (to 15.13) as forwarders, as the app repositories use them: the
harness's `application_layer.testing` -- its names, its modules (the same objects as galaxia.testing's, not copies) and
its commands (`python -m application_layer.testing.<it>`) -- `import application_layer` and its folders' names, and the
SDK's own import names, `galaxia_app` and `galaxia_interface`, as they were."""

import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
import galaxia  # noqa: E402,F401 - this checkout's galaxia_app first (galaxia/sdk)


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GALAXIA_")}
    env["PYTHONPATH"] = os.pathsep.join([ROOT] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p])
    return env


class OldNamesTest(unittest.TestCase):
    def test_application_layer_names_the_sdk_s_new_folder(self):
        import application_layer
        import galaxia_app
        import galaxia_interface
        sdk = os.path.join(ROOT, "galaxia", "sdk")
        self.assertEqual((application_layer.LIBRARY_ROOT, application_layer.INTERFACE_ROOT), (sdk, sdk))
        self.assertEqual(os.path.dirname(os.path.dirname(galaxia_app.__file__)), sdk)
        self.assertEqual(os.path.dirname(os.path.dirname(galaxia_interface.__file__)), sdk)
        from galaxia_app.manifest import load      # an import an app makes, as before
        from galaxia_interface.definition import CALLS
        self.assertTrue(callable(load) and CALLS)

    def test_the_harness_s_names_and_modules_are_galaxia_testing_s(self):
        import application_layer.testing as old
        import galaxia.testing as new
        for name in new.__all__:
            self.assertIs(getattr(old, name), getattr(new, name), name)
        from application_layer.testing import HomeBase, Panel, Platform  # noqa: F401
        from application_layer.testing.panel import Panel as OldPanel
        from application_layer.testing import home as old_home
        import application_layer.testing.system as old_system
        import galaxia.testing.home
        import galaxia.testing.panel
        import galaxia.testing.system
        self.assertIs(OldPanel, galaxia.testing.panel.Panel)
        self.assertIs(old_home, galaxia.testing.home)                      # the module itself, not a copy
        self.assertIs(old_system, galaxia.testing.system)
        self.assertIs(sys.modules["application_layer.testing.home"], galaxia.testing.home)
        self.assertEqual(galaxia.testing.home.__spec__.name, "galaxia.testing.home")   # its own spec kept
        with self.assertRaises(ImportError):
            import application_layer.testing.no_such_module  # noqa: F401

    def test_its_commands_run_as_galaxia_testing_s(self):
        for module in ("serve", "system"):
            done = subprocess.run([sys.executable, "-m", f"application_layer.testing.{module}", "--help"], env=_env(),
                                  cwd=ROOT, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, f"{module}: {done.stderr}")
            self.assertIn(f"python -m galaxia.testing.{module}", done.stdout, module)
        done = subprocess.run([sys.executable, "-m", "application_layer.testing.e2e_path"], env=_env(), cwd=ROOT,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()),
                         (0, os.path.join(ROOT, "galaxia", "testing", "e2e")), done.stderr)
        # (lint_panels's command runs ESLint, from a front end's node_modules: its script, the same)
        import application_layer.testing.lint_panels as old
        self.assertEqual(old.SCRIPT, os.path.join(ROOT, "galaxia", "testing", "lint_panels.mjs"))


if __name__ == "__main__":
    unittest.main()
