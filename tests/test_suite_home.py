"""The suite never writes the user's own homes (tests/_suite_home): run as CI and the usual command run it, with
GALAXIA_HOME and AG_HOME naming stand-ins for the user's real ~/.galaxia and ~/.ag, the tests that wrote into the
default home before leave both byte for byte as they were -- the recorded runs' replays (chat_replay.py), whose views
kept what git did in the home's database (the platform's then, the agent layer's now), and the state follower's, whose
thread kept its states on in the home its test had put back; the guard runs before any test module is imported; and
Galaxia's code never reads AG_HOME nor ~/.ag, the user's own ag's (galaxia/agents/store/home.py: ag's home is Galaxia's ag/)."""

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


def stand_in(folder: str) -> str:
    """A home laid out as a user's ag's is -- its config, a group, actor-gatherer's database (its dashboard.db) with a row of its own -- at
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


def galaxia_stand_in(folder: str) -> str:
    """A Galaxia home laid out as a user's is -- its own database, an app's data, ag's home in it -- at `folder`."""
    stand_in(os.path.join(folder, "ag"))
    os.makedirs(os.path.join(folder, "apps", "notes", "data"))
    with open(os.path.join(folder, "apps", "notes", "data", "page.md"), "w") as fh:
        fh.write("- milk\n")
    conn = sqlite3.connect(os.path.join(folder, "galaxia.db"))
    conn.execute("CREATE TABLE saved (gatherer TEXT NOT NULL, channel TEXT NOT NULL, at TEXT NOT NULL)")
    conn.execute("INSERT INTO saved VALUES ('g', 'c1', 'then')")
    conn.commit()
    conn.close()
    return folder


def unittest_run(env: dict, *args: str) -> subprocess.CompletedProcess:
    """`python -m unittest <args>` in tests/, on `env`'s GALAXIA_HOME and AG_HOME."""
    env = dict(env, PYTHONPATH=os.pathsep.join(p for p in (os.path.dirname(TESTS), env.get("PYTHONPATH")) if p))
    for name in ("AG_PLATFORM", "AG_ACTOR"):
        env.pop(name, None)
    return subprocess.run([sys.executable, "-m", "unittest", *args], cwd=TESTS, env=env, capture_output=True, text=True,
                          timeout=600)


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_the_tests_that_wrote_the_default_home_leave_a_user_s_homes_as_they_were(self):
        """As the suite is run -- `discover -s . -t .` -- for each of them (`-p`): the user's ~/.galaxia and ~/.ag."""
        galaxia = galaxia_stand_in(os.path.join(self.tmp.name, "user", ".galaxia"))
        ag = stand_in(os.path.join(self.tmp.name, "user", ".ag"))
        before = contents(galaxia), contents(ag)
        for module in WROTE_THE_HOME:
            ran = unittest_run(dict(os.environ, GALAXIA_HOME=galaxia, AG_HOME=ag,
                                    **{_suite_home.NOT_TEMPORARY: os.pathsep.join([galaxia, ag])}),
                               "discover", "-s", ".", "-t", ".", "-p", module + ".py")
            self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
            self.assertRegex(ran.stderr, r"Ran [1-9]\d* tests")
            self.assertEqual(ran.stderr.count(f"GALAXIA_HOME ({galaxia}) is not a temporary folder"), 1)   # said once
            self.assertEqual(ran.stderr.count(f"AG_HOME ({ag}) is not a temporary folder"), 1)
        self.assertEqual((contents(galaxia), contents(ag)), before)

    def test_run_alone_with_no_guard_they_keep_to_homes_of_their_own(self):
        """By their names, not discovered: no guard runs. GALAXIA_HOME and AG_HOME homes of the test's, which they leave
        as they were."""
        galaxia = galaxia_stand_in(os.path.join(self.tmp.name, "galaxia"))
        ag = stand_in(os.path.join(self.tmp.name, "ag"))
        before = contents(galaxia), contents(ag)
        ran = unittest_run(dict(os.environ, GALAXIA_HOME=galaxia, AG_HOME=ag), *WROTE_THE_HOME)
        self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
        self.assertNotIn("_suite_home", ran.stderr)
        self.assertEqual((contents(galaxia), contents(ag)), before)

    def test_unset_the_suite_runs_on_a_home_of_its_own_gone_after_ag_s_in_it(self):
        env = {k: v for k, v in os.environ.items() if k not in ("GALAXIA_HOME", "AG_HOME")}
        ran = subprocess.run([sys.executable, "-c", "import os, _suite_home; "
                              "print(os.environ['GALAXIA_HOME']); print(os.environ['AG_HOME'])"],
                             cwd=TESTS, env=env, capture_output=True, text=True, timeout=60)
        home, ag = ran.stdout.split()
        self.assertTrue(_suite_home.temporary(home), home)
        self.assertEqual(ag, os.path.join(home, "ag"))                      # as the platform lays its home out
        self.assertEqual(ran.stderr, f"tests: GALAXIA_HOME is not set: the suite runs on a home of its own, {home}\n"
                                     f"tests: AG_HOME is not set: the suite runs on a home of its own, {ag}\n")
        self.assertFalse(os.path.exists(home))                              # removed as the process exited

    def test_temporary_homes_are_kept(self):
        home, ag = os.path.join(self.tmp.name, "galaxia"), os.path.join(self.tmp.name, "ag")
        ran = subprocess.run([sys.executable, "-c", "import os, _suite_home; "
                              "print(os.environ['GALAXIA_HOME']); print(os.environ['AG_HOME'])"],
                             cwd=TESTS, env=dict(os.environ, GALAXIA_HOME=home, AG_HOME=ag), capture_output=True,
                             text=True, timeout=60)
        self.assertEqual((ran.stdout.split(), ran.stderr), ([home, ag], ""))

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



#: Galaxia's code: where none may read ag's own home.
GALAXIA_CODE = ("application_layer", *(f"galaxia/agents/{p}" for p in ("api", "runtime", "state", "coordination", "log", "store", "model")))


def reads_ag_s_own_home(path: str) -> list:
    """Where the module at `path` reads AG_HOME from the environment (os.environ.get, os.getenv, os.environ[...] read)
    or names ~/.ag: [(line, what)]. Setting AG_HOME for what Galaxia starts is no read."""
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
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("~/.ag") \
                and not node.value.startswith("~/.ag-"):
            found.append((node.lineno, node.value))
    return found


class NeverAgsOwnHomeTest(unittest.TestCase):
    def test_galaxia_s_code_never_reads_ag_home_nor_names_the_user_s_ag(self):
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
