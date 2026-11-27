"""The dashboard's page, built from frontend/compositor/ (Vite, application_layer/server/DESIGN.md) into static/, and the
panel kit it serves every app's panel at /_galaxia/, from frontend/packages/kit/ into panel_kit/ -- and the panels and
TypeScript backends of the apps Galaxia ships: each apps/<name>/panel/ (a package of the workspace: Vite) into its
dist/, the page its manifest's [panel] entry names (Chat's: every agent's pane; Settings'; the Monitor's), and each
apps/<name>/backend/ (laid out as tests/apps/memo is) into its dist/backend.mjs, the one file its manifest's command
runs on Node -- in a checkout of the repository only, as ag from PyPI comes with them built. Built by `ag dashboard`
when it starts and the page, a panel or a backend is missing or older than its source (the first start, a pull), so
only those who use the dashboard need Node; by a wheel built from a checkout (setup.py, before it copies apps/ into the
package: the wheel carries each built);
and by hand: `python -m application_layer.server.page_build`.

The shipped apps' panels and backends are built here, with the page, rather than by the installer or kept built in the
repository: a first party app is versioned and tested with Galaxia itself, so its build is the front end's -- the
same workspace, lockfile and Node -- done where the page's is, at the two moments a checkout or a wheel needs it.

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
APPS = "apps"                                        # the apps Galaxia ships, under ROOT (the installer's SHIPPED)
#: What the build is made from, under ROOT: the page's own files, the packages it, the panel kit and the backends are
#: built of, the shipped apps (their backends' sources), the workspace's manifest and lockfile.
SOURCES = ("frontend/compositor/src", "frontend/compositor/index.html", "frontend/compositor/package.json",
           "frontend/compositor/vite.config.ts", "frontend/packages", APPS, "package.json", "pnpm-lock.yaml",
           "pnpm-workspace.yaml")
NOT_SOURCES = ("node_modules", "dist")                # what a package installs, and what it is built into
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


def panels() -> List[str]:
    """The built pages of the shipped apps' panels, in a checkout: apps/<name>/panel/dist/index.html for each
    apps/<name>/panel/ that is a package (its package.json: Chat's, every agent's pane; the Monitor's) -- and, one its
    `build` builds for a snapshot too (`--mode snapshot`: the Sidebar's), dist/snapshot/snapshot.html, the panel a
    snapshot carries (server.py's side_snapshot); [] outside a checkout."""
    apps = os.path.join(ROOT, APPS)
    if not checkout() or not os.path.isdir(apps):
        return []
    out = []
    for name in sorted(os.listdir(apps)):
        panel = os.path.join(apps, name, "panel")
        if not os.path.isfile(os.path.join(panel, "package.json")):
            continue
        out.append(os.path.join(panel, "dist", "index.html"))
        if _builds_snapshot(panel):
            out.append(os.path.join(panel, "dist", "snapshot", "snapshot.html"))
    return out


def _builds_snapshot(panel: str) -> bool:
    """Whether a panel's package builds it for a snapshot too (its `build`: `vite build --mode snapshot`)."""
    try:
        with open(os.path.join(panel, "package.json"), encoding="utf-8") as fh:
            build = (json.load(fh).get("scripts") or {}).get("build") or ""
    except (OSError, ValueError, AttributeError):
        return False
    return "--mode snapshot" in str(build)


def _panel_of(out: str) -> str:
    """The panel a built page is of (apps/<name>/panel/), for a person."""
    while os.path.basename(out) != "panel" and os.path.dirname(out) != out:
        out = os.path.dirname(out)
    return os.path.relpath(out, ROOT)


def backends() -> List[str]:
    """The built files of the shipped apps' TypeScript backends, in a checkout: apps/<name>/backend/dist/backend.mjs for
    each apps/<name>/backend/ that is a package (its package.json); [] outside a checkout."""
    apps = os.path.join(ROOT, APPS)
    if not checkout() or not os.path.isdir(apps):
        return []
    return sorted(os.path.join(apps, name, "backend", "dist", "backend.mjs") for name in os.listdir(apps)
                  if os.path.isfile(os.path.join(apps, name, "backend", "package.json")))


def _newest() -> float:
    """When the page's source last changed (its packages' node_modules aside: what the lockfile installs; and what they
    are built into)."""
    newest = 0.0
    for name in SOURCES:
        path = os.path.join(ROOT, name)
        if os.path.isdir(path):
            for d, dirs, files in os.walk(path):
                dirs[:] = [x for x in dirs if x not in NOT_SOURCES]
                for f in files:
                    newest = max(newest, os.path.getmtime(os.path.join(d, f)))
        elif os.path.exists(path):
            newest = max(newest, os.path.getmtime(path))
    return newest


def wrong() -> Optional[str]:
    """What is wrong with the build -- the page's, the panel kit's, or a shipped app's panel's or backend's: None,
    nothing (or, outside a checkout, nothing to compare it with)."""
    if not os.path.exists(INDEX):
        return "the dashboard's page is not built"
    if not os.path.exists(KIT_INDEX):
        return "the dashboard's panel kit is not built"
    for out in panels():
        if not os.path.exists(out):
            return f"a shipped app's panel, {_panel_of(out)}/, is not built"
    built = [*panels(), *backends()]
    for out in backends():
        if not os.path.exists(out):
            return f"a shipped app's backend, {os.path.relpath(os.path.dirname(os.path.dirname(out)), ROOT)}/, is not built"
    if checkout() and _newest() > min(os.path.getmtime(p) for p in (INDEX, KIT_INDEX, *built)):
        return "the dashboard's page is older than its source in frontend/ or apps/"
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
#: install script run, so not the desktop app's, which fetches Electron -- then the panel kit's `build` (into KIT), the
#: page's (into STATIC) and each shipped app's package's (apps/: its backend's dist/backend.mjs, its panel's dist/).
STEPS = (["install", "--frozen-lockfile", "--ignore-scripts"],
         ["--filter", "@galaxia/kit", "--filter", "@galaxia/compositor", "--filter", f"./{APPS}/**", "run", "build"])


def build(quiet: bool = False) -> None:
    """Builds it: the workspace's packages installed, then built (STEPS). `quiet`: what the steps print kept back, and
    told only if one fails. One build at a time, for every process."""
    if not checkout():
        raise BuildError(f"there is no front end around {HERE} to build the page from (frontend/, pnpm-workspace.yaml)")
    run = pnpm()
    env = dict(os.environ, COREPACK_ENABLE_DOWNLOAD_PROMPT="0")
    with _one_at_a_time():
        for step in STEPS:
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
    print(f"built the dashboard's page into {STATIC}, its panel kit into {KIT}"
          + "".join(f", {os.path.relpath(out, ROOT)}" for out in [*panels(), *backends()]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
