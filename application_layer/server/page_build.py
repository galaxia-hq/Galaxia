"""The dashboard's page, built from frontend/compositor/ (Vite, application_layer/server/DESIGN.md) into static/, the
panel kit it serves every app's panel at /_galaxia/, from frontend/packages/kit/ into panel_kit/, and the panels of the
first party apps it ships (apps/<name>/panel/ into its dist/: Settings') -- in a checkout of the
repository only, as ag from PyPI comes with them built. Built by `ag dashboard` when it starts and the
page is missing or older than its source (the first start, a pull), so only those who use the dashboard need Node; by
a wheel built from a checkout (setup.py); and by hand: `python -m application_layer.server.page_build`.

The front end is one pnpm workspace at the repository's root (pnpm-workspace.yaml): its packages installed there, as
its one lockfile has them, then the page built (STEPS).

The standard library only, and nothing of the package: setup.py loads this file by its path, before anything is
installed."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, List, Optional

try:
    import fcntl
except ImportError:                                  # (Windows: one build at a time is not kept)
    fcntl = None

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")                # the page's build (its vite.config.ts's outDir), which the package ships
INDEX = os.path.join(STATIC, "index.html")
KIT = os.path.join(HERE, "panel_kit")                # the panel kit's build (frontend/packages/kit/build.mjs's OUT), shipped too
KIT_INDEX = os.path.join(KIT, "galaxia.js")
ROOT = os.path.dirname(os.path.dirname(HERE))        # the repository's root, in a checkout: the front end's workspace


COMMAND = "python -m application_layer.server.page_build"        # what a person runs to build it
#: What the build is made from, under ROOT: the page's own files, the packages it and the panel kit are built of, the
#: workspace's manifest and lockfile -- and the first party apps' panels' (panels(): PANEL_SOURCES of each).
SOURCES = ("frontend/compositor/src", "frontend/compositor/index.html", "frontend/compositor/package.json",
           "frontend/compositor/vite.config.ts", "frontend/packages", "package.json", "pnpm-lock.yaml",
           "pnpm-workspace.yaml")
PANEL_SOURCES = ("src", "index.html", "package.json", "vite.config.ts")


def panels() -> List[str]:
    """The first party apps' panels, each a package of the workspace built into its dist/ (which its manifest's [panel]
    entry names): apps/<name>/panel/ (its package.json), under ROOT."""
    apps = os.path.join(ROOT, "apps")
    names = sorted(os.listdir(apps)) if os.path.isdir(apps) else []
    return [os.path.join("apps", n, "panel") for n in names
            if os.path.isfile(os.path.join(apps, n, "panel", "package.json"))]
NODE = ((20, 19), (22, 12))                          # Vite's: ^20.19 || >=22.12
NODE_SAID = "Node.js 22.12 or newer"
TAIL = 30                                            # the lines of a failed step's output told


class BuildError(Exception):
    """The page could not be built: why, said for a person."""


class NoTools(BuildError):
    """No Node to build it with, or none new enough, or no way to run pnpm."""


def checkout() -> bool:
    """Whether this is a checkout of the repository, with the front end's workspace around the package."""
    return os.path.isfile(os.path.join(ROOT, "pnpm-workspace.yaml"))


def _newest() -> float:
    """When the page's source last changed (its packages' node_modules aside: what the lockfile installs)."""
    newest = 0.0
    for name in (*SOURCES, *(os.path.join(p, f) for p in panels() for f in PANEL_SOURCES)):
        path = os.path.join(ROOT, name)
        if os.path.isdir(path):
            for d, dirs, files in os.walk(path):
                dirs[:] = [x for x in dirs if x != "node_modules"]
                for f in files:
                    newest = max(newest, os.path.getmtime(os.path.join(d, f)))
        elif os.path.exists(path):
            newest = max(newest, os.path.getmtime(path))
    return newest


def wrong() -> Optional[str]:
    """What is wrong with the build -- the page's, or the panel kit's: None, nothing (or, outside a checkout, nothing to
    compare it with)."""
    if not os.path.exists(INDEX):
        return "the dashboard's page is not built"
    if not os.path.exists(KIT_INDEX):
        return "the dashboard's panel kit is not built"
    if not checkout():                                  # (a wheel's: built with it)
        return None
    built = [os.path.join(ROOT, p, "dist", "index.html") for p in panels()]
    if any(not os.path.exists(p) for p in built):
        return "a first party app's panel (apps/) is not built"
    if _newest() > min(os.path.getmtime(p) for p in (INDEX, KIT_INDEX, *built)):
        return "the dashboard's page is older than its source in frontend/" + (" and apps/" if built else "")
    return None


def _node_ok(text: str) -> bool:
    m = re.match(r"v?(\d+)\.(\d+)", text.strip())
    if not m:
        return False
    have = (int(m.group(1)), int(m.group(2)))
    return any(have[0] == want[0] and have >= want for want in NODE) or have[0] > NODE[-1][0]


def pnpm() -> List[str]:
    """How pnpm is run here: Node's corepack (the version the workspace's package.json names), a pnpm of one's own,
    else npx fetching that version."""
    node = shutil.which("node")
    if not node:
        raise NoTools(f"building the dashboard's page from source needs {NODE_SAID} (https://nodejs.org, or "
                         "`brew install node`), and none is on PATH. (`pip install actor-gatherer` installs ag with "
                         "its page built, no Node needed.)")
    try:
        version = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        version = ""
    if not _node_ok(version):
        raise NoTools(f"building the dashboard's page needs {NODE_SAID}; this one is {version.strip() or 'unknown'}")
    # Each by its full path: on Windows these are .cmd files, which subprocess can't start by a bare name
    if shutil.which("corepack"):
        return [shutil.which("corepack"), "pnpm"]
    if shutil.which("pnpm"):
        return [shutil.which("pnpm")]
    if shutil.which("npx"):
        with open(os.path.join(ROOT, "package.json"), encoding="utf-8") as fh:
            named = json.load(fh).get("packageManager") or "pnpm"
        return [shutil.which("npx"), "--yes", named.split("+")[0]]
    raise NoTools("building the dashboard's page needs pnpm: Node's corepack, pnpm or npx, and none is on PATH")


#: The build's steps, run at the workspace's root: its packages installed as its lockfile has them -- no package's own
#: install script run, so not the desktop app's, which fetches Electron -- then the panel kit's `build` (into KIT) and the
#: page's (into STATIC) -- and the first party apps' panels' (steps(): each into its dist/).
STEPS = (["install", "--frozen-lockfile", "--ignore-scripts"],
         ["--filter", "@galaxia/kit", "--filter", "@galaxia/compositor", "run", "build"])


def steps() -> List[List[str]]:
    """STEPS, the first party apps' panels (panels()) built with the page."""
    install, build_ = STEPS
    return [list(install), [*build_[:-2], *(x for p in panels() for x in ("--filter", "./" + p)), *build_[-2:]]]


def build(quiet: bool = False) -> None:
    """Builds it: the workspace's packages installed, then built (STEPS). `quiet`: what the steps print kept back, and
    told only if one fails. One build at a time, for every process."""
    if not checkout():
        raise BuildError(f"there is no front end around {HERE} to build the page from (frontend/, pnpm-workspace.yaml)")
    run = pnpm()
    env = dict(os.environ, COREPACK_ENABLE_DOWNLOAD_PROMPT="0")
    with _one_at_a_time():
        for step in steps():
            out = subprocess.run(run + step, cwd=ROOT, env=env, text=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE if quiet else None,
                                 stderr=subprocess.STDOUT if quiet else None)
            if out.returncode:
                said = "\n".join((out.stdout or "").rstrip().splitlines()[-TAIL:])
                raise BuildError(f"`{' '.join(run + step)}` in {ROOT} failed (exit {out.returncode})"
                                 + (f":\n{said}" if said else ""))


class _one_at_a_time:
    """A lock on this checkout's build, so two dashboards starting at once don't build into static/ together."""

    def __enter__(self):
        self.fh = None
        if fcntl is not None:
            name = "ag-page-build-" + re.sub(r"\W", "_", os.path.realpath(ROOT))[-120:] + ".lock"
            self.fh = open(os.path.join(tempfile.gettempdir(), name), "w")
            fcntl.flock(self.fh, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        if self.fh is not None:
            fcntl.flock(self.fh, fcntl.LOCK_UN)
            self.fh.close()


def ensure(say: Callable[[str], None]) -> None:
    """In a checkout, the page built if it is missing or older than frontend/ (after a pull), saying so; a build that
    fails said too, and left for what serves the page to tell (server.py's `built`). The first build shows its
    steps, as installing frontend/'s packages can take a minute; a build again after a pull is quiet."""
    why = wrong()
    if not why or not checkout():
        return
    first = not os.path.exists(INDEX)
    say(f"{why}: building it" + (" (the first time: the front end's packages are installed first)" if first else ""))
    try:
        build(quiet=not first)
    except BuildError as exc:
        say(str(exc))


def main(argv: Optional[List[str]] = None) -> int:
    """`python -m application_layer.server.page_build [--if-needed]`: builds the page (with --if-needed, only if it is missing or
    older than its source)."""
    args = sys.argv[1:] if argv is None else argv
    if "--if-needed" in args and not wrong():
        print("the dashboard's page is built and up to date")
        return 0
    try:
        build()
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"built the dashboard's page into {STATIC}, and its panel kit into {KIT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
