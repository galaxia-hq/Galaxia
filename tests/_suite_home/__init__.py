"""The home the suite runs on: never the user's own, whatever AG_HOME says.

Code that falls back to the default home -- AG_HOME's, else ~/.ag: home_kit.home's HOME and ag's paths.AG_HOME, read
as they are imported; ag, the daemon and agapps as they run -- writes there. A shell's AG_HOME is often the user's
real home, which actor-gatherer's dashboard shares. So as the suite starts, if AG_HOME is unset or names a folder that
is not a temporary one, it is set to a fresh home in the temporary folder, removed as the process exits, and said so
once; a temporary AG_HOME (`mktemp -d`) is kept as it is.

It runs first: `python -m unittest discover` in tests/ -- CI's command, and the usual one, with `-t .` or without --
imports this folder's packages and test modules in sorted order, packages whatever their name, and `_` sorts before
them all (test_suite_home.py checks that nothing comes before it). So it is set before any module that reads the home
is imported, and every process the tests start inherits it.

`NOT_TEMPORARY`: a folder the guard takes for the user's own home though it is in the temporary folder -- for a test
of the guard, which runs tests on a stand-in for the user's home and checks it is left as it was."""

import atexit
import os
import shutil
import sys
import tempfile

NOT_TEMPORARY = "GALAXIA_TESTS_NOT_TEMPORARY"
#: The modules that read the home as they are imported: imported before the guard, they would keep the home it moves
#: the suite off.
READ_AS_IMPORTED = ("home_kit.home", "ag.ag_harness.store.paths")


def temporary(path: str) -> bool:
    """Whether `path` is a folder in the computer's temporary folder (and not the one NOT_TEMPORARY names). One that
    is not, as written, is not looked at (no symbolic link of it followed): the user's home is never touched."""
    top = tempfile.gettempdir()
    tops = tuple({os.path.abspath(top) + os.sep, os.path.realpath(top) + os.sep})
    if not os.path.abspath(path).startswith(tops):
        return False
    real = os.path.realpath(path)                   # (a link out of it is not in it)
    taken = os.environ.get(NOT_TEMPORARY)
    return real.startswith(os.path.realpath(top) + os.sep) and not (taken and real == os.path.realpath(taken))


def _guard() -> None:
    was = os.environ.get("AG_HOME") or ""
    if was and temporary(was):
        return
    early = [m for m in READ_AS_IMPORTED if m in sys.modules]
    if early:
        raise RuntimeError(f"tests: {', '.join(early)} read the home before the suite's guard ran (tests/_suite_home)")
    home = tempfile.mkdtemp(prefix="galaxia-tests-home-")
    atexit.register(shutil.rmtree, home, True)
    os.environ["AG_HOME"] = home
    why = f"AG_HOME ({was}) is not a temporary folder" if was else "AG_HOME is not set"
    sys.stderr.write(f"tests: {why}: the suite runs on a home of its own, {home}\n")


_guard()
# Every read of the home's index (agent_layer/log/home_index.py) checked against the SQL read of the same agents, in the
# suite and every process it starts: the two differing fails the read.
os.environ.setdefault("GALAXIA_HOME_INDEX_CHECK", "1")
