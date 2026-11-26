"""The suite never writes the user's own home (tests/_suite_home): run as CI and the usual command run it, with AG_HOME
naming a stand-in for the user's real home, the tests that wrote into the default home before leave it byte for byte
as it was -- the recorded runs' replays (chat_replay.py), whose views kept what git did in the home's database (the
dashboard's then, the agent layer's now), and the state follower's, whose thread kept its states on in the home its
test had put back; and the guard runs before any test module is imported."""

import hashlib
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS))
sys.path.insert(0, TESTS)

import _suite_home  # noqa: E402

#: The test modules that wrote into the default home.
WROTE_THE_HOME = ("test_chat_runs", "test_chat_view", "test_state_follow")


def contents(folder: str) -> dict:
    """Every file and folder under `folder`: {its path in it: its bytes' hash, or None for a folder}."""
    out = {}
    for parent, folders, files in os.walk(folder):
        for name in folders:
            out[os.path.relpath(os.path.join(parent, name), folder)] = None
        for name in files:
            path = os.path.join(parent, name)
            with open(path, "rb") as fh:
                out[os.path.relpath(path, folder)] = hashlib.sha256(fh.read()).hexdigest()
    return out


def stand_in(folder: str) -> str:
    """A home laid out as a user's is -- its config, a group, the dashboard's database with a row of its own -- at
    `folder`."""
    os.makedirs(os.path.join(folder, "gatherers", "g"))
    with open(os.path.join(folder, "config.toml"), "w") as fh:
        fh.write('[policies.llm]\nmodel = "claude-code/sonnet"\n')
    with open(os.path.join(folder, "gatherers", "g", "gatherer.toml"), "w") as fh:
        fh.write('policy = "proactive_context_manager"\n')
    conn = sqlite3.connect(os.path.join(folder, "dashboard.db"))
    conn.execute("CREATE TABLE git_read (db TEXT PRIMARY KEY, last INTEGER NOT NULL, mark TEXT NOT NULL, "
                 "rules INTEGER NOT NULL)")
    conn.execute("INSERT INTO git_read VALUES ('/the/user/s/own.db', 1, 'm', 1)")
    conn.commit()
    conn.close()
    return folder


def unittest_run(env: dict, *args: str) -> subprocess.CompletedProcess:
    """`python -m unittest <args>` in tests/, on `env`'s AG_HOME."""
    env = dict(env, PYTHONPATH=os.pathsep.join(p for p in (os.path.dirname(TESTS), env.get("PYTHONPATH")) if p))
    for name in ("AG_DASHBOARD", "AG_ACTOR"):
        env.pop(name, None)
    return subprocess.run([sys.executable, "-m", "unittest", *args], cwd=TESTS, env=env, capture_output=True, text=True,
                          timeout=600)


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_the_tests_that_wrote_the_default_home_leave_a_user_s_home_as_it_was(self):
        """As the suite is run -- `discover -s . -t .` -- for each of them (`-p`)."""
        home = stand_in(os.path.join(self.tmp.name, "user", ".ag"))
        before = contents(home)
        for module in WROTE_THE_HOME:
            ran = unittest_run(dict(os.environ, AG_HOME=home, **{_suite_home.NOT_TEMPORARY: home}),
                               "discover", "-s", ".", "-t", ".", "-p", module + ".py")
            self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
            self.assertRegex(ran.stderr, r"Ran [1-9]\d* tests")
            self.assertEqual(ran.stderr.count(f"AG_HOME ({home}) is not a temporary folder"), 1)    # said once
        self.assertEqual(contents(home), before)

    def test_run_alone_with_no_guard_they_keep_to_homes_of_their_own(self):
        """By their names, not discovered: no guard runs. AG_HOME a home of the test's, which they leave as it was."""
        home = stand_in(os.path.join(self.tmp.name, "ag"))
        before = contents(home)
        ran = unittest_run(dict(os.environ, AG_HOME=home), *WROTE_THE_HOME)
        self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
        self.assertNotIn("_suite_home", ran.stderr)
        self.assertEqual(contents(home), before)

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
