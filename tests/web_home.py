"""A home for the dashboard's browser tests (frontend/e2e/): application_layer/testing/home.py's -- its group `demo` holds
a Claude Code actor and a Codex actor, each the longest conversation of a recorded session of its harness, stored at a
fixed clock (AT) -- served by application_layer/testing/serve.py, as an app's own browser tests are, with the dashboard's
clock an hour after (NOW), as the tests hold the page's, so every run draws the same page. The test apps (tests/apps/)
are installed in it, and the apps that came with Galaxia too, for their own specs still here (Slack's and Paper news's
outside world faked: `outside_faked`).

    python tests/web_home.py HOME            build it at HOME (a folder that does not exist yet)
    python tests/web_home.py --serve PORT    build one in a temporary folder and run the dashboard on it, at PORT,
                                             until stopped (frontend/playwright.config.ts starts it so); with
                                             --no-builtins, the test apps alone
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
#: The test apps (tests/apps/: Notepad, Scribe, Shelf), installed in every home it serves.
TEST_APPS = sorted(os.path.join(ROOT, "tests", "apps", n) for n in os.listdir(os.path.join(ROOT, "tests", "apps"))
                   if os.path.isfile(os.path.join(ROOT, "tests", "apps", n, "app.toml")))


def build(home: str) -> str:
    """The home, made at `home` (application_layer/testing/home.py's: the harness apps' tests are served on too)."""
    return homes.build(home)


#: arXiv's feed of the default categories (cs.AI, cs.DB) on the day the tests run (NOW: Thursday 2026-10-01 in New
#: York), in its real shape (test_app_paper_news's helpers): what Paper news fetches as its panel first opens.
ARXIV_FEED = "https://rss.arxiv.org/rss/cs.AI+cs.DB"


def outside_faked() -> None:
    """The apps that reach outside the machine given what their own tests give them -- Slack test_app_slack's
    FakeSlack, arXiv a day's feed made up in its real shape (every other page of it not found) -- so no browser test
    reaches slack.com or arxiv.org, and their panels have something to show. The host makes each app's backend
    (app_host._import); these two are made again with their fakes."""
    from application_layer.dashboard import app_host
    import test_app_paper_news as news
    import test_app_slack
    day = "Thu, 01 Oct 2026 00:00:00 -0400"
    feed = news.rss(day,
                    news.item("2610.00101", "Learned Indexes for Joins", "new", ("cs.DB", "cs.LG")),
                    news.item("2610.00102", "Agents That Plan &amp; Query", "new", ("cs.AI",), "Mia Ruiz, Tom Ode"),
                    news.item("2610.00103", "Vision for Tables", "cross", ("cs.CV", "cs.DB")))
    made = app_host._import

    def _import(m):
        app = made(m)
        if m.name == "slack":
            return type(app)(make_client=test_app_slack.FakeSlack)
        if m.name == "paper_news":                # on the served clock: time.time as serve_at holds it, at NOW
            return type(app)(fetch=news.Arxiv({ARXIV_FEED: feed}), clock=lambda: time.time(), pause=0)
        return app
    app_host._import = _import


def serve_at(port: int, builtins: bool = True) -> None:
    """A home built in a temporary folder, and the dashboard on it at `port` until stopped; the folder removed then:
    application_layer/testing/serve.py's, with the test apps installed (tests/apps/) and, `builtins`, the apps that came
    with Galaxia, for their own specs still here -- those reaching outside the machine faked (`outside_faked`)."""
    for name in ("AG_SLACK_USER_TOKEN", "AG_SLACK_APP_TOKEN"):     # never the machine's own Slack
        os.environ.pop(name, None)
    # ag run from this checkout (the apps' host inserts through `ag home insert`)
    os.environ.setdefault("AG_COMMAND", f"{shlex.quote(sys.executable)} {shlex.quote(os.path.join(ROOT, 'ag', 'cli', 'ag'))}")
    served.serve(port, TEST_APPS, builtins, before=outside_faked if builtins else None)


def snapshot_to(out: str) -> None:
    """The page with a home's data inside it (`ag-dashboard --out`), written to `out`, as at NOW."""
    tmp = tempfile.mkdtemp(prefix="ag-web-home-")
    try:
        build(os.path.join(tmp, "ag"))
        from application_layer.dashboard import server
        from application_layer.dashboard.views import home as views_home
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
    ap.add_argument("--no-builtins", action="store_true", help="with --serve: the test apps alone, none of those that "
                    "came with Galaxia (a host with no app of theirs)")
    a = ap.parse_args()
    if a.serve:
        serve_at(a.serve, not a.no_builtins)
    elif a.snapshot:
        snapshot_to(a.snapshot)
    elif a.home:
        print(build(os.path.abspath(a.home)))
    else:
        ap.error("HOME, --serve PORT or --snapshot FILE")
