"""The suite never writes the user's own home (ag_tests/_suite_home): with AG_HOME unset, or naming a folder that is not
a temporary one, it runs on a home of its own; and the guard runs before any test module is imported."""

import os
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS))
sys.path.insert(0, TESTS)

import _suite_home  # noqa: E402


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_unset_the_suite_runs_on_a_home_of_its_own_gone_after(self):
        env = {k: v for k, v in os.environ.items() if k != "AG_HOME"}
        ran = subprocess.run([sys.executable, "-c", "import os, _suite_home; print(os.environ['AG_HOME'])"],
                             cwd=TESTS, env=env, capture_output=True, text=True, timeout=60)
        home = ran.stdout.strip()
        self.assertTrue(_suite_home.temporary(home), home)
        self.assertEqual(ran.stderr, f"tests: AG_HOME is not set: the suite runs on a home of its own, {home}\n")
        self.assertFalse(os.path.exists(home))                              # removed as the process exited

    def test_a_temporary_home_is_kept(self):
        home = os.path.join(self.tmp.name, "ag")
        ran = subprocess.run([sys.executable, "-c", "import os, _suite_home; print(os.environ['AG_HOME'])"],
                             cwd=TESTS, env=dict(os.environ, AG_HOME=home), capture_output=True, text=True, timeout=60)
        self.assertEqual((ran.stdout.strip(), ran.stderr), (home, ""))

    def test_what_is_temporary(self):
        self.assertTrue(_suite_home.temporary(self.tmp.name))
        self.assertFalse(_suite_home.temporary(tempfile.gettempdir()))      # the temporary folder itself: not a home in it
        self.assertFalse(_suite_home.temporary("/no-such-user/.ag"))
        self.assertFalse(_suite_home.temporary(os.path.join(tempfile.gettempdir(), "..", "elsewhere")))
        os.symlink("/no-such-user/.ag", os.path.join(self.tmp.name, "link"))
        self.assertFalse(_suite_home.temporary(os.path.join(self.tmp.name, "link")))     # a link out of it
        os.environ[_suite_home.NOT_TEMPORARY] = self.tmp.name
        self.addCleanup(os.environ.pop, _suite_home.NOT_TEMPORARY)
        self.assertFalse(_suite_home.temporary(self.tmp.name))

    def test_the_guard_is_the_first_thing_discover_imports(self):
        """discover imports, in sorted order, this folder's packages (any name) and its modules named test*.py."""
        first = next(name for name in sorted(os.listdir(TESTS))
                     if os.path.isfile(os.path.join(TESTS, name, "__init__.py"))
                     or (name.startswith("test") and name.endswith(".py")))
        self.assertEqual(first, "_suite_home")


if __name__ == "__main__":
    unittest.main()
