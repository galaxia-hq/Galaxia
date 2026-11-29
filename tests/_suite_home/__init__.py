"""The homes the suite runs on: never the user's own, whatever GALAXIA_HOME and AG_HOME say.

Code that falls back to the default homes writes there: Galaxia's -- GALAXIA_HOME's, else ~/.galaxia: galaxia.agents.store.home's
GALAXIA, and so its HOME, ag's in it, read as it is imported; the daemon and the platform as they run -- and ag's own,
which ag's code run in a test's process reads as it is imported (ag's paths.AG_HOME: AG_HOME's, else ~/.ag), as ag and
agapps do as they run. A shell's GALAXIA_HOME and AG_HOME are often the user's real homes. So as the suite starts,
each that is unset or names a folder that is not a temporary one is set to a fresh one in the temporary folder --
Galaxia's a fresh home, removed as the process exits; ag's then that home's ag/, as the platform lays its home out --
and said so once; a temporary one (`mktemp -d`) is kept as it is.

It runs first: `python -m unittest discover` in tests/ -- CI's command, and the usual one, with `-t .` or without --
imports this folder's packages and test modules in sorted order, packages whatever their name, and `_` sorts before
them all (test_suite_home.py checks that nothing comes before it). So they are set before any module that reads a home
is imported, and every process the tests start inherits them.

`NOT_TEMPORARY`: folders (os.pathsep apart) the guard takes for the user's own homes though they are in the temporary
folder -- for a test of the guard, which runs tests on stand-ins for the user's homes and checks they are left as they
were."""

import atexit
import os
import shutil
import sys
import tempfile

NOT_TEMPORARY = "GALAXIA_TESTS_NOT_TEMPORARY"
GALAXIA, AG = "GALAXIA_HOME", "AG_HOME"
#: The modules that read a home as they are imported: imported before the guard, they would keep the home it moves the
#: suite off.
READ_AS_IMPORTED = ("galaxia.agents.store.home", "ag.ag_harness.store.paths")


def temporary(path: str) -> bool:
    """Whether `path` is a folder in the computer's temporary folder (and not one NOT_TEMPORARY names). One that is
    not, as written, is not looked at (no symbolic link of it followed): the user's home is never touched."""
    top = tempfile.gettempdir()
    tops = tuple({os.path.abspath(top) + os.sep, os.path.realpath(top) + os.sep})
    if not os.path.abspath(path).startswith(tops):
        return False
    real = os.path.realpath(path)                   # (a link out of it is not in it)
    taken = {os.path.realpath(p) for p in os.environ.get(NOT_TEMPORARY, "").split(os.pathsep) if p}
    return real.startswith(os.path.realpath(top) + os.sep) and real not in taken


def _guard() -> None:
    said = {name: os.environ.get(name) or "" for name in (GALAXIA, AG)}
    moved = [name for name, was in said.items() if not (was and temporary(was))]
    if not moved:
        return
    early = [m for m in READ_AS_IMPORTED if m in sys.modules]
    if early:
        raise RuntimeError(f"tests: {', '.join(early)} read a home before the suite's guard ran (tests/_suite_home)")
    if GALAXIA in moved:
        home = tempfile.mkdtemp(prefix="galaxia-tests-home-")
        atexit.register(shutil.rmtree, home, True)
        os.environ[GALAXIA] = home
    if AG in moved:
        os.environ[AG] = os.path.join(os.environ[GALAXIA], "ag")
    for name in moved:
        was = said[name]
        why = f"{name} ({was}) is not a temporary folder" if was else f"{name} is not set"
        sys.stderr.write(f"tests: {why}: the suite runs on a home of its own, {os.environ[name]}\n")


_guard()
# Every read of the home's index (galaxia/agents/view/home_index.py) checked against the SQL read of the same agents, in the
# suite and every process it starts: the two differing fails the read.
os.environ.setdefault("GALAXIA_HOME_INDEX_CHECK", "1")
