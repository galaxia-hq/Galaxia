"""The suite never writes the user's own home (tests/_suite_home): run as CI and the usual command run it, with
GALAXIA_HOME naming a stand-in for the user's real ~/.galaxia, the tests that wrote into the default home before leave it
byte for byte as it was -- the recorded runs' replays (chat_replay.py), whose views
kept what git did in the home's database (the platform's then, the agent layer's now), and the state follower's, whose
thread kept its states on in the home its test had put back; and the guard runs before any test module is imported."""

import ast
import hashlib
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, ROOT)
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


def galaxia_stand_in(folder: str) -> str:
    """A Galaxia home laid out as a user's is -- its settings, a group's, the agent layer's database with a row of its
    own, an app's data, the platform's database -- at `folder`."""
    os.makedirs(os.path.join(folder, "groups"))
    with open(os.path.join(folder, "config.toml"), "w") as fh:
        fh.write('[context.model]\nmodel = "claude-code/sonnet"\n')
    with open(os.path.join(folder, "groups", "g.toml"), "w") as fh:
        fh.write('policy = "proactive_context_manager"\n')
    os.makedirs(os.path.join(folder, "agents"))
    conn = sqlite3.connect(os.path.join(folder, "agents", "agents.db"))
    conn.execute("CREATE TABLE git_read (db TEXT PRIMARY KEY, last INTEGER NOT NULL, mark TEXT NOT NULL, "
                 "rules INTEGER NOT NULL)")
    conn.execute("INSERT INTO git_read VALUES ('/the/user/s/own.db', 1, 'm', 1)")
    conn.commit()
    conn.close()
    os.makedirs(os.path.join(folder, "apps", "notes", "data"))
    with open(os.path.join(folder, "apps", "notes", "data", "page.md"), "w") as fh:
        fh.write("- milk\n")
    conn = sqlite3.connect(os.path.join(folder, "galaxia.db"))
    conn.execute("CREATE TABLE saved (group_name TEXT NOT NULL, channel TEXT NOT NULL, at TEXT NOT NULL)")
    conn.execute("INSERT INTO saved VALUES ('g', 'c1', 'then')")
    conn.commit()
    conn.close()
    return folder


def unittest_run(env: dict, *args: str) -> subprocess.CompletedProcess:
    """`python -m unittest <args>` in tests/, on `env`'s GALAXIA_HOME."""
    env = dict(env, PYTHONPATH=os.pathsep.join(p for p in (os.path.dirname(TESTS), env.get("PYTHONPATH")) if p))
    for name in ("GALAXIA_PLATFORM", "GALAXIA_AGENT"):
        env.pop(name, None)
    return subprocess.run([sys.executable, "-m", "unittest", *args], cwd=TESTS, env=env, capture_output=True, text=True,
                          timeout=600)


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_the_tests_that_wrote_the_default_home_leave_a_user_s_home_as_it_was(self):
        """As the suite is run -- `discover -s . -t .` -- for each of them (`-p`): the user's ~/.galaxia."""
        galaxia = galaxia_stand_in(os.path.join(self.tmp.name, "user", ".galaxia"))
        before = contents(galaxia)
        for module in WROTE_THE_HOME:
            ran = unittest_run(dict(os.environ, GALAXIA_HOME=galaxia, **{_suite_home.NOT_TEMPORARY: galaxia}),
                               "discover", "-s", ".", "-t", ".", "-p", module + ".py")
            self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
            self.assertRegex(ran.stderr, r"Ran [1-9]\d* tests")
            self.assertEqual(ran.stderr.count(f"GALAXIA_HOME ({galaxia}) is not a temporary folder"), 1)   # said once
        self.assertEqual(contents(galaxia), before)

    def test_run_alone_with_no_guard_they_keep_to_a_home_of_their_own(self):
        """By their names, not discovered: no guard runs. GALAXIA_HOME a home of the test's, which they leave as it
        was."""
        galaxia = galaxia_stand_in(os.path.join(self.tmp.name, "galaxia"))
        before = contents(galaxia)
        ran = unittest_run(dict(os.environ, GALAXIA_HOME=galaxia), *WROTE_THE_HOME)
        self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
        self.assertNotIn("_suite_home", ran.stderr)
        self.assertEqual(contents(galaxia), before)

    def test_unset_the_suite_runs_on_a_home_of_its_own_gone_after(self):
        env = {k: v for k, v in os.environ.items() if k != "GALAXIA_HOME"}
        ran = subprocess.run([sys.executable, "-c", "import os, _suite_home; print(os.environ['GALAXIA_HOME'])"],
                             cwd=TESTS, env=env, capture_output=True, text=True, timeout=60)
        home = ran.stdout.strip()
        self.assertTrue(_suite_home.temporary(home), home)
        self.assertEqual(ran.stderr, f"tests: GALAXIA_HOME is not set: the suite runs on a home of its own, {home}\n")
        self.assertFalse(os.path.exists(home))                              # removed as the process exited

    def test_a_temporary_home_is_kept(self):
        home = os.path.join(self.tmp.name, "galaxia")
        ran = subprocess.run([sys.executable, "-c", "import os, _suite_home; print(os.environ['GALAXIA_HOME'])"],
                             cwd=TESTS, env=dict(os.environ, GALAXIA_HOME=home), capture_output=True,
                             text=True, timeout=60)
        self.assertEqual((ran.stdout.split(), ran.stderr), ([home], ""))

    def test_what_is_temporary(self):
        self.assertTrue(_suite_home.temporary(self.tmp.name))
        self.assertFalse(_suite_home.temporary(tempfile.gettempdir()))      # the temporary folder itself: not a home in it
        self.assertFalse(_suite_home.temporary("/no-such-user/.ag"))
        self.assertFalse(_suite_home.temporary(os.path.join(tempfile.gettempdir(), "..", "elsewhere")))
        os.symlink("/no-such-user/.ag", os.path.join(self.tmp.name, "link"))
        self.assertFalse(_suite_home.temporary(os.path.join(self.tmp.name, "link")))     # a link out of it
        os.environ[_suite_home.NOT_TEMPORARY] = os.pathsep.join([self.tmp.name, "/elsewhere"])
        self.addCleanup(os.environ.pop, _suite_home.NOT_TEMPORARY)
        self.assertFalse(_suite_home.temporary(self.tmp.name))

    def test_the_guard_is_the_first_thing_discover_imports(self):
        """discover imports, in sorted order, this folder's packages (any name) and its modules named test*.py."""
        first = next(name for name in sorted(os.listdir(TESTS))
                     if os.path.isfile(os.path.join(TESTS, name, "__init__.py"))
                     or (name.startswith("test") and name.endswith(".py")))
        self.assertEqual(first, "_suite_home")



#: Galaxia's code: where none may read the user's own ag's home (AG_HOME, ~/.ag), which Galaxia has nothing of since
#: step 21.
GALAXIA_CODE = ("application_layer", "galaxia")


def reads_ag_s_own_home(path: str) -> list:
    """Where the module at `path` reads AG_HOME from the environment (os.environ.get, os.getenv, os.environ[...] read)
    or names ~/.ag: [(line, what)]."""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), path)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                and node.args[0].value == "AG_HOME" and isinstance(node.func, ast.Attribute) \
                and node.func.attr in ("get", "getenv", "pop", "setdefault"):
            found.append((node.lineno, f"{node.func.attr}(AG_HOME)"))
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load) \
                and isinstance(node.slice, ast.Constant) and node.slice.value == "AG_HOME":
            found.append((node.lineno, "[AG_HOME] read"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and (node.value == "~/.ag"
                                                                                  or node.value.startswith("~/.ag/")):
            found.append((node.lineno, node.value))
    return found


class NeverAgsOwnHomeTest(unittest.TestCase):
    def test_galaxia_s_code_never_reads_ag_s_home_nor_names_the_user_s_ag(self):
        found = {}
        for top in GALAXIA_CODE:
            for parent, folders, files in os.walk(os.path.join(ROOT, top)):
                folders[:] = [f for f in folders if f not in ("node_modules", "__pycache__", "dist", "static")]
                for name in files:
                    if name.endswith(".py"):
                        path = os.path.join(parent, name)
                        if reads_ag_s_own_home(path):
                            found[os.path.relpath(path, ROOT)] = reads_ag_s_own_home(path)
        self.assertEqual(found, {})

    def test_the_check_finds_a_read(self):
        path = os.path.join(tempfile.mkdtemp(), "m.py")
        self.addCleanup(os.remove, path)
        with open(path, "w") as fh:
            fh.write('import os\na = os.environ.get("AG_HOME") or "~/.ag"\nb = os.environ["AG_HOME"]\n'
                     'os.environ["AG_HOME"] = "set"\n')
        self.assertEqual(sorted(what for _, what in reads_ag_s_own_home(path)),
                         ["[AG_HOME] read", "get(AG_HOME)", "~/.ag"])


if __name__ == "__main__":
    unittest.main()
