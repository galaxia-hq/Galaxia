"""A home for the platform's browser tests (frontend/compositor/e2e/): application_layer/testing/home.py's -- its group `demo` holds
a Claude Code actor and a Codex actor, each the longest conversation of a recorded session of its harness, stored at a
fixed clock (AT) -- served by application_layer/testing/serve.py, as an app's own browser tests are, with the platform's
clock an hour after (NOW), as the tests hold the page's, so every run draws the same page. The test apps (tests/apps/)
are installed in it, and no other but Galaxia's own (apps/: Settings, the Launcher, ...); its index is read as none
(serve.py).

    python tests/web_home.py HOME            build it at HOME (a folder that does not exist yet)
    python tests/web_home.py --serve PORT    build one in a temporary folder and run the platform on it, at PORT,
                                             until stopped (frontend/compositor/playwright.config.ts starts it so)
    python tests/web_home.py --snapshot FILE build one, and write the page with its data inside it to FILE
    python tests/web_home.py --serve PORT --merged
                                             the same, with a second group, `lab` -- two actors of its own, its Codex
                                             one in its folder "Reviews" -- and the home made one database by ag's own
                                             merge (`ag home merge`), so actors can move between the groups
    python tests/web_home.py --serve 0 --ready-file FILE --watch-stdin
                                             at any free port, its address written to FILE once its page answers,
                                             stopped once this process's standard input closes: a Playwright worker's
                                             own platform (frontend/compositor/e2e/platforms.ts)

`--serve` starts the home's agent daemon itself, its clock held as the platform's, and stops it before the folder is
removed (serve.py).
"""
import argparse
import os
import shlex
import shutil
import sys
import tempfile
import time
import unittest.mock
from typing import Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.testing import home as homes  # noqa: E402
from application_layer.testing import serve as served  # noqa: E402

AT, NOW, GATHERER, CWD, ACTORS = homes.AT, homes.NOW, homes.GATHERER, homes.CWD, homes.ACTORS
#: A merged home's second group (--merged): its actors the same recorded sessions under channels of their own, each
#: named; the Codex one in the group's folder LAB_FOLDER.
LAB, LAB_CWD, LAB_FOLDER = "lab", "/w/lab", "Reviews"
LAB_ACTORS = (
    ("7a3e5c1d-2b4f-4e6a-8c9d-0e1f2a3b4c5d", "claude", "2.1.314", "Benchmark runs", None),
    ("019a2c3d-4e5f-7a6b-8c9d-1e2f3a4b5c6d", "codex", "0.164.0", "Data loader", None),
)
#: The test apps (tests/apps/: Notepad, Scribe, Shelf; Memo, its backend in TypeScript, built first: node_apps.py),
#: installed in every home it serves.
TEST_APPS = sorted(os.path.join(ROOT, "tests", "apps", n) for n in os.listdir(os.path.join(ROOT, "tests", "apps"))
                   if os.path.isfile(os.path.join(ROOT, "tests", "apps", n, "app.toml")))


def build(home: str) -> str:
    """The home, made at `home` (application_layer/testing/home.py's: the harness apps' tests are served on too)."""
    return homes.build(home)


def merge_lab() -> None:
    """The home built and pointed at (`build`'s), nothing serving it yet: group LAB added, its Codex actor put in its
    folder LAB_FOLDER -- every group's events in the home's one log, so actors can move between groups."""
    from application_layer.server.folders import in_groups as folders
    homes.add_group(LAB, LAB_ACTORS, LAB_CWD)
    folders.file(LAB, [LAB_ACTORS[1][0]], folders.make(LAB, LAB_FOLDER))


def serve_at(port: int, merged: bool = False, ready_file: Optional[str] = None, watch_stdin: bool = False) -> None:
    """A home built in a temporary folder, and the platform on it at `port` until stopped; the folder removed then:
    application_layer/testing/serve.py's, with the test apps installed (tests/apps/). `merged`: made one database
    first, with a second group (merge_lab). `ready_file`, `watch_stdin`: serve.py's."""
    # the agents it starts: the stub in every harness's place (galaxia/agents/execution/harnesses/stub/), nothing real run
    os.environ.setdefault("GALAXIA_STUB_HARNESS", "1")
    from node_apps import CHAT_BACKEND, MEMO, MONITOR_BACKEND, built
    built(MEMO)                                     # (its backend one built file, as a TypeScript app's is)
    built(CHAT_BACKEND)                             # and Chat's, Galaxia's own (apps/chat), for a platform that has it
    built(MONITOR_BACKEND)                          # and the Monitor's (apps/monitor: its cards)
    served.serve(port, TEST_APPS, before=merge_lab if merged else None, ready_file=ready_file, watch_stdin=watch_stdin)


def snapshot_to(out: str) -> None:
    """The page with a home's data inside it (`galaxia --out`), written to `out`, as at NOW."""
    tmp = tempfile.mkdtemp(prefix="ag-web-home-")
    try:
        build(os.path.join(tmp, "home"))
        from application_layer.server import server
        from application_layer.server.views import home as views_home
        from galaxia.agents.service import handlers as local
        from galaxia.agents.protocols import loopback
        with unittest.mock.patch("time.time", lambda: NOW):          # as `galaxia --out` reads it
            text = server.page(views_home.snapshot(loopback.chosen(local.alone())))
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("home", nargs="?")
    ap.add_argument("--serve", type=int, metavar="PORT")
    ap.add_argument("--snapshot", metavar="FILE", help="write the page with a home's data inside it to FILE")
    ap.add_argument("--merged", action="store_true",
                    help="with --serve: a second group too, the home made one database (ag home merge)")
    ap.add_argument("--ready-file", metavar="FILE", help="with --serve: the platform's address written there once its "
                    "page answers")
    ap.add_argument("--watch-stdin", action="store_true", help="with --serve: stopped once standard input closes")
    a = ap.parse_args()
    if (a.merged or a.ready_file or a.watch_stdin) and a.serve is None:
        ap.error("--merged, --ready-file and --watch-stdin go with --serve PORT")
    if a.serve is not None:
        serve_at(a.serve, a.merged, os.path.abspath(a.ready_file) if a.ready_file else None, a.watch_stdin)
    elif a.snapshot:
        snapshot_to(a.snapshot)
    elif a.home:
        print(build(os.path.abspath(a.home)))
    else:
        ap.error("HOME, --serve PORT or --snapshot FILE")
