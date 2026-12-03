"""The Python platform's way to the page's build, which is a Node script at the workspace's root (build.mjs: DESIGN.md,
step 15, section 3): the script builds the page from frontend/compositor/ into static/, the panel kit into panel_kit/,
and the shipped apps' panels and TypeScript backends into their dist/ -- pnpm found and run, the steps, one build at a
time, what a failure tells. Here, for the Python server until the TypeScript platform takes its place: where the
build's outputs are, which the server serves (STATIC, INDEX, KIT); what is wrong with them (`wrong`, said as the server
starts: server.py's `built`) -- build.mjs's own rules, kept here too so that a platform's start asks no process of its
own when nothing is to be built (tests/test_page_build.py holds the two the same); the build run as the platform starts
(`ensure`, in a checkout) and by a wheel built from a checkout (setup.py's `build_page`: `build`); and `python -m
application_layer.server.page_build [--if-needed]`, the command it was, which runs `node build.mjs` with what it is
given (kept for a release).

The standard library only, and nothing of the package: setup.py loads this file by its path, before anything is
installed."""

import json
import os
import shutil
import subprocess
import sys
from typing import Callable, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")                # the page's build (its vite.config.ts's outDir), which the package ships
INDEX = os.path.join(STATIC, "index.html")
KIT = os.path.join(HERE, "panel_kit")                # the panel kit's build (frontend/packages/kit/build.mjs's OUT), shipped too
KIT_INDEX = os.path.join(KIT, "galaxia.js")
ROOT = os.path.dirname(os.path.dirname(HERE))        # the repository's root, in a checkout: the front end's workspace
SCRIPT = "build.mjs"                                 # the build, at ROOT
COMMAND = "node build.mjs"                           # what a person runs to build it, at the repository's root
APPS = "apps"                                        # the apps Galaxia ships, under ROOT (the installer's SHIPPED)
PLATFORM = "galaxia/platform"                        # the platform in TypeScript, under ROOT (built: dist/platform.mjs)
#: What the build is made from, under ROOT, and what in it is not (build.mjs's SOURCES and NOT_SOURCES).
SOURCES = ("frontend/compositor/src", "frontend/compositor/index.html", "frontend/compositor/package.json",
           "frontend/compositor/vite.config.ts", "frontend/packages", APPS, PLATFORM, "package.json", "pnpm-lock.yaml",
           "pnpm-workspace.yaml")
NOT_SOURCES = ("node_modules", "dist")
NODE_SAID = "Node.js 22.12 or newer"                 # (build.mjs's NODE: Vite's)
NO_TOOLS = 2                                         # build.mjs's exit where there are no tools to build with


class BuildError(Exception):
    """The page could not be built: why, said for a person."""


class NoTools(BuildError):
    """No Node to build it with, or none new enough, or no way to run pnpm."""


def checkout() -> bool:
    """Whether this is a checkout of the repository, with the front end's workspace around the package."""
    return os.path.isfile(os.path.join(ROOT, "pnpm-workspace.yaml"))


def panels() -> List[str]:
    """The built pages of the shipped apps' panels, in a checkout (build.mjs's `panels`): apps/<name>/panel/dist/index.html
    for each apps/<name>/panel/ that is a package -- and, one its `build` builds for a snapshot too (`--mode
    snapshot`: the Sidebar's), dist/snapshot/snapshot.html; [] outside a checkout."""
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
    try:
        with open(os.path.join(panel, "package.json"), encoding="utf-8") as fh:
            build = (json.load(fh).get("scripts") or {}).get("build") or ""
    except (OSError, ValueError, AttributeError):
        return False
    return "--mode snapshot" in str(build)


def _panel_of(out: str) -> str:
    while os.path.basename(out) != "panel" and os.path.dirname(out) != out:
        out = os.path.dirname(out)
    return os.path.relpath(out, ROOT)


def backends() -> List[str]:
    """The built files of the shipped apps' TypeScript backends, in a checkout (build.mjs's `backends`):
    apps/<name>/backend/dist/backend.mjs for each apps/<name>/backend/ that is a package; [] outside a checkout."""
    apps = os.path.join(ROOT, APPS)
    if not checkout() or not os.path.isdir(apps):
        return []
    return sorted(os.path.join(apps, name, "backend", "dist", "backend.mjs") for name in os.listdir(apps)
                  if os.path.isfile(os.path.join(apps, name, "backend", "package.json")))


def platform() -> List[str]:
    """The TypeScript platform's bundle, in a checkout where its package is (build.mjs's `platform`):
    [galaxia/platform/dist/platform.mjs]; [] outside a checkout."""
    if not checkout() or not os.path.isfile(os.path.join(ROOT, PLATFORM, "package.json")):
        return []
    return [os.path.join(ROOT, PLATFORM, "dist", "platform.mjs")]


def _newest() -> float:
    newest = 0.0
    for name in SOURCES:
        path = os.path.join(ROOT, name)
        if os.path.isdir(path):
            for d, dirs, files in os.walk(path):
                dirs[:] = [x for x in dirs if x not in NOT_SOURCES]
                for f in files:
                    try:
                        newest = max(newest, os.path.getmtime(os.path.join(d, f)))
                    except OSError:
                        pass                          # (gone meanwhile, or a link to nothing: no time to count)
        elif os.path.exists(path):
            newest = max(newest, os.path.getmtime(path))
    return newest


def wrong() -> Optional[str]:
    """What is wrong with the build -- the page's, the panel kit's, a shipped app's panel's or backend's, or the
    TypeScript platform's (build.mjs's `wrong`, --check): None, nothing (or, outside a checkout, nothing to compare it
    with)."""
    if not os.path.exists(INDEX):
        return "the platform's page is not built"
    if not os.path.exists(KIT_INDEX):
        return "the platform's panel kit is not built"
    for out in panels():
        if not os.path.exists(out):
            return f"a shipped app's panel, {_panel_of(out)}/, is not built"
    built = [*panels(), *backends(), *platform()]
    for out in backends():
        if not os.path.exists(out):
            return f"a shipped app's backend, {os.path.relpath(os.path.dirname(os.path.dirname(out)), ROOT)}/, is not built"
    for out in platform():
        if not os.path.exists(out):
            return f"the TypeScript platform, {PLATFORM}/, is not built"
    if checkout() and _newest() > min(os.path.getmtime(p) for p in (INDEX, KIT_INDEX, *built)):
        return "the platform's page is older than its source in frontend/ or apps/"
    return None


def _node() -> str:
    """Node, by its full path (on Windows a program can't be started by its bare name): NoTools where there is none."""
    node = shutil.which("node")
    if not node:
        raise NoTools(f"building the platform's page from source needs {NODE_SAID} (https://nodejs.org, or "
                      "`brew install node`), and none is on PATH. (A Galaxia wheel comes with its page built, no Node "
                      "needed.)")
    return node


def build(quiet: bool = False) -> None:
    """Builds it (build.mjs): the workspace's packages installed, then built, the steps' output on this process's
    stderr. `quiet`: what the steps print kept back, and told only if one fails. BuildError where it failed, NoTools
    where there was nothing to build it with."""
    if not checkout() or not os.path.isfile(os.path.join(ROOT, SCRIPT)):
        raise BuildError(f"there is no front end around {HERE} to build the page from (frontend/, pnpm-workspace.yaml)")
    lines: List[str] = []
    with subprocess.Popen([_node(), os.path.join(ROOT, SCRIPT), *(["--quiet"] if quiet else [])], cwd=ROOT,
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as proc:
        assert proc.stderr is not None
        for line in proc.stderr:                          # the steps' output (not quiet), then its failure's
            lines.append(line)
            if not quiet:
                sys.stderr.write(line)
    if proc.returncode:
        ends = [i for i, line in enumerate(lines) if line.startswith("error: ")]
        said = "".join(lines[ends[-1]:])[len("error: "):].rstrip("\n") if ends else ""
        raise (NoTools if proc.returncode == NO_TOOLS else BuildError)(
            said or f"`{COMMAND}` in {ROOT} failed (exit {proc.returncode})")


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
    """`python -m application_layer.server.page_build [--if-needed]`: `node build.mjs` with what it is given."""
    args = sys.argv[1:] if argv is None else argv
    try:
        node = _node()
    except NoTools as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return subprocess.run([node, os.path.join(ROOT, SCRIPT), *args], cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main())
