"""A home for the dashboard's browser tests (frontend/compositor/e2e/): application_layer/testing/home.py's -- its group `demo` holds
a Claude Code actor and a Codex actor, each the longest conversation of a recorded session of its harness, stored at a
fixed clock (AT) -- served by application_layer/testing/serve.py, as an app's own browser tests are, with the dashboard's
clock an hour after (NOW), as the tests hold the page's, so every run draws the same page. The test apps (tests/apps/)
are installed in it, and no other: Galaxia comes with none but its own (apps/: the Launcher, Chat's backend), and its
index is read as none (serve.py).

    python tests/web_home.py HOME            build it at HOME (a folder that does not exist yet)
    python tests/web_home.py --serve PORT    build one in a temporary folder and run the dashboard on it, at PORT,
                                             until stopped (frontend/compositor/playwright.config.ts starts it so)
    python tests/web_home.py --snapshot FILE build one, and write the page with its data inside it to FILE

`--serve` starts the home's agent daemon itself, its clock held as the dashboard's, and stops it before the folder is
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.testing import home as homes  # noqa: E402
from application_layer.testing import serve as served  # noqa: E402

AT, NOW, GATHERER, CWD, ACTORS = homes.AT, homes.NOW, homes.GATHERER, homes.CWD, homes.ACTORS
#: The test apps (tests/apps/: Notepad, Scribe, Shelf; Memo, its backend in TypeScript, built first: node_apps.py),
#: installed in every home it serves.
TEST_APPS = sorted(os.path.join(ROOT, "tests", "apps", n) for n in os.listdir(os.path.join(ROOT, "tests", "apps"))
                   if os.path.isfile(os.path.join(ROOT, "tests", "apps", n, "app.toml")))


def build(home: str) -> str:
    """The home, made at `home` (application_layer/testing/home.py's: the harness apps' tests are served on too)."""
    return homes.build(home)


def serve_at(port: int) -> None:
    """A home built in a temporary folder, and the dashboard on it at `port` until stopped; the folder removed then:
    application_layer/testing/serve.py's, with the test apps installed (tests/apps/)."""
    # ag run from this checkout (the agents it starts, and the names and sends it writes through `ag home insert`)
    os.environ.setdefault("AG_COMMAND", f"{shlex.quote(sys.executable)} {shlex.quote(os.path.join(ROOT, 'ag', 'cli', 'ag'))}")
    from node_apps import CHAT_BACKEND, MEMO, built
    built(MEMO)                                     # (its backend one built file, as a TypeScript app's is)
    built(CHAT_BACKEND)                             # and Chat's, Galaxia's own (apps/chat), for a dashboard that has it
    served.serve(port, TEST_APPS)


def snapshot_to(out: str) -> None:
    """The page with a home's data inside it (`ag-dashboard --out`), written to `out`, as at NOW."""
    tmp = tempfile.mkdtemp(prefix="ag-web-home-")
    try:
        build(os.path.join(tmp, "ag"))
        from application_layer.server import server
        from application_layer.server.views import home as views_home
        from agent_layer.api import local, loopback
        with unittest.mock.patch("time.time", lambda: NOW):          # as `ag dashboard --out` reads it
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
    a = ap.parse_args()
    if a.serve:
        serve_at(a.serve)
    elif a.snapshot:
        snapshot_to(a.snapshot)
    elif a.home:
        print(build(os.path.abspath(a.home)))
    else:
        ap.error("HOME, --serve PORT or --snapshot FILE")
