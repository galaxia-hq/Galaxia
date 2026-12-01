"""`galaxia start [--home DIR] [--host H] [--port N] [--open] [--out FILE] [--routes] [--openapi]` (`galaxia` alone,
application_layer/cli; or `python -m application_layer.server`): the platform on Galaxia's home, its page on localhost,
until interrupted (Ctrl-C, SIGTERM or SIGHUP: each one stops it the same way, removing its socket in the home's
listeners/), or, with --out, the page written to FILE with its data inside it. With --open, the page is also opened in
the browser -- the one already on that port, if it is this home's platform. With --routes, the server's routes are listed instead: each
one's methods, path, and the first paragraph of its handler's docstring (what it answers); with --openapi, their
OpenAPI schema, as JSON (what frontend/compositor/scripts/gen-types.mjs makes the page's types of).

What a test's server is started with (application_layer/testing/: its harness, the browser tests' `serve`), never a
platform of anyone's: --port 0 (any free port) and --ready-file FILE (its address written there once it listens);
--no-build (the page served as it is built); --no-first-run (no app of Galaxia's index installed); --no-live-updates
(its streams woken by their keep-alive alone, no actor adopted, no schedule run); --agents in-process (its agents in
its own process, unless GALAXIA_AGENT_API says otherwise; supervised: the supervisor's web server, `galaxia start`'s,
its agent service the supervisor's, waited for and never started here); --clock-behind SECONDS (its clock, and its apps', held that
far behind the computer's); --watch-stdin (stopped once its standard input closes: the test's process gone); and
--test-control (the harness's control routes, /_test/...: api/test_control.py)."""

import argparse
import errno
import faulthandler
import importlib.util
import os
import signal
import sys
import threading
import time
import webbrowser
from typing import List, Optional

from galaxia.agents.api import AgentAPIError, client as agent_client, local as agent_side, loopback, where

from . import galaxia_home, page_build, server
from .views import home as views_home

NEEDED = ["fastapi", "uvicorn", "sse_starlette"]   # what of pyproject.toml's `platform` extra it can't start without
                                                  # (pycrdt it can: the Editor is left out), missing when ag is alone


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="galaxia start", description="Start the platform on Galaxia's home: your agents, "
                                 "their apps and the page to talk to and watch them in the browser.",
                                 epilog="galaxia stop | restart | status: the platform this home runs (galaxia --help).")
    ap.add_argument("--home", help="Galaxia's home (default: GALAXIA_HOME, or ~/.galaxia); ag's is its ag/")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4200)
    ap.add_argument("--open", action=argparse.BooleanOptionalAction, default=False,
                    help="open the page in the browser (--no-open: not, the default)")
    ap.add_argument("--out", help="write the page, its data inside it, to this file and stop")
    ap.add_argument("--routes", action="store_true", help="list the server's routes, each with what it answers, and stop")
    ap.add_argument("--openapi", action="store_true", help="write the routes' OpenAPI schema, as JSON, and stop")
    ap.add_argument("--build", action=argparse.BooleanOptionalAction, default=True,
                    help="in a checkout, build the page first if it is missing or older than frontend/ (--no-build: "
                         "serve it as it is)")
    ap.add_argument("--first-run", action=argparse.BooleanOptionalAction, default=True,
                    help="the home's first run: the apps of Galaxia's index installed, unless they were (--no-first-run: "
                         "not)")
    ap.add_argument("--live-updates", action=argparse.BooleanOptionalAction, default=True,
                    help="its streams woken by each change of the home, apps' actors adopted, their schedules run "
                         "(--no-live-updates: a test's)")
    ap.add_argument("--agents", choices=agent_client.MODES, default=agent_client.SOCKET,
                    help="how it reaches its agents, unless GALAXIA_AGENT_API says: over the home's daemon (socket, "
                         "the default), or in its own process (in-process: a test's)")
    ap.add_argument("--clock-behind", type=float, default=0.0, metavar="SECONDS",
                    help="its clock, and its apps' (GALAXIA_CLOCK_BEHIND), held this far behind the computer's: a "
                         "test's fixed clock")
    ap.add_argument("--ready-file", metavar="FILE",
                    help="once it listens, its address (http://HOST:PORT) written to FILE: how a test started with "
                         "--port 0 learns its port")
    ap.add_argument("--watch-stdin", action="store_true",
                    help="stopped once its standard input closes (a test's server, gone with the test's process)")
    ap.add_argument("--test-control", action="store_true",
                    help="the test harness's control routes (/_test/..., application_layer/testing/README.md): a "
                         "test's server only")
    args = ap.parse_args(argv)
    missing = [name for name in NEEDED if importlib.util.find_spec(name) is None]
    if missing:
        print(f"galaxia: the platform's packages are not installed ({', '.join(missing)} missing): "
              "from a checkout of Galaxia: pip install -e '.[platform]'",
              file=sys.stderr)
        return 1
    if args.routes:
        from . import app
        listed = app.routes()
        width = max(len(m) for m, _, _ in listed), max(len(p) for _, p, _ in listed)
        for methods, path, doc in listed:
            print(f"{methods:<{width[0]}}  {path:<{width[1]}}  {doc}")
        return 0
    if args.openapi:
        import json
        from . import app
        print(json.dumps(app.schema(), indent=1, ensure_ascii=False))
        return 0
    if args.home:
        where.point_at(args.home)                  # the agent layer's, and so the application's (galaxia_home.py)
    os.environ["GALAXIA_HOME"] = where.home()      # and in all it starts: the home's daemon, its apps' processes
    os.environ["GALAXIA_HOME"] = where.ag_home()        # (a Terminal's shell runs `ag` on it), ag's own code in it
    if args.clock_behind:
        _hold_clock(args.clock_behind)
    if args.build:
        page_build.ensure(lambda said: print(f"galaxia: {said}", file=sys.stderr))   # built, in a checkout, if
    wrong = server.built()                         # it is missing or older than frontend/ (a pull); else what is wrong
    if wrong:
        print(f"galaxia: {wrong}", file=sys.stderr)
    if args.out:
        agents = agent_side.alone()
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(server.page(views_home.snapshot(loopback.chosen(agents))))
        print(f"wrote {os.path.abspath(args.out)}")
        return 0
    where.reading()                                # ag's migrations wait for no platform (where.py)
    if args.agents == agent_client.SUPERVISED:     # the supervisor's web server: it ends once the supervisor is gone
        from galaxia.core import lifeline
        lifeline.watch()
    try:
        httpd = server.serve(args.host, args.port, live_updates=args.live_updates,
                             agents=args.agents,                 # its agents in the home's daemon (a test's: here);
                             first_run=args.first_run,           # the apps a home starts with installed, if never
                             test_control=args.test_control,
                             warm=args.live_updates)             # Chat's backend started with it (step 11b)
    except AgentAPIError as exc:                   # its agent layer's daemon not reached, or of another protocol
        print(f"galaxia: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        url = _url(args.host, args.port)
        if args.open and getattr(exc, "errno", None) == errno.EADDRINUSE and _serves_this_home(url):
            print(f"platform: {url}  (already running, on home {galaxia_home.home()})", file=sys.stderr)
            _open(url)
            return 0
        print(f"galaxia: cannot listen on {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1
    if hasattr(signal, "SIGUSR1"):                 # `kill -USR1 <pid>`: every thread's stack, on stderr (one
        try:                                       # with a file under it: not a test's in-process capture)
            faulthandler.register(signal.SIGUSR1, all_threads=True)
        except (RuntimeError, ValueError, OSError):
            pass
    stopping = {}
    for name in ("SIGTERM", "SIGHUP"):             # a kill, a closed terminal: stopped as Ctrl-C stops it
        sig = getattr(signal, name, None)          # (Windows has no SIGHUP); before it says it is up
        if sig is not None:
            stopping[sig] = signal.signal(sig, _interrupt)
    try:                                           # a stop from here on, even mid-print, closes it
        if args.watch_stdin:
            _stop_once_stdin_closes()
        updates = httpd.agent_api.listening()
        print(f"platform: http://{args.host}:{httpd.server_port}/  (home {galaxia_home.home()}; live from {updates}; "
              f"Ctrl-C to stop)", file=sys.stderr)
        if args.ready_file:
            _ready(args.ready_file, _url(args.host, httpd.server_port).rstrip("/"))
        if args.open:                              # bound already: the browser's first request waits for it
            _open(_url(args.host, httpd.server_port))
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for sig in stopping:                       # stopping: another signal (its stdin closed too) cuts nothing short
            signal.signal(sig, signal.SIG_IGN)
        httpd.server_close()
        for sig, before in stopping.items():
            signal.signal(sig, before)
    return 0


def _interrupt(signum, frame):
    """A SIGTERM or SIGHUP: stopped as Ctrl-C stops it -- once: another while it stops is let be, not cutting its stop
    (its apps' processes stopped) short."""
    for name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, signal.SIG_IGN)
    raise KeyboardInterrupt


def _hold_clock(behind: float) -> None:
    """Its clock held `behind` seconds behind the computer's -- and its apps' processes' (galaxia_app's held_clock),
    and the agents' it runs here: a test's fixed clock, as the agent daemon's --clock-behind holds its own."""
    from galaxia_app.app import CLOCK_ENV
    real = time.time
    time.time = lambda: real() - behind
    os.environ[CLOCK_ENV] = repr(behind)


def _ready(path: str, url: str) -> None:
    """Its address written to `path`, whole or not at all: what a test that started it reads."""
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(url + "\n")
    os.replace(path + ".tmp", path)


def _stop_once_stdin_closes() -> None:
    """Stopped, as a SIGTERM stops it, once its standard input ends: the process that started it (a test's) gone."""
    def watch() -> None:
        try:
            while sys.stdin.buffer.read(65536):
                pass
        except (OSError, ValueError):
            pass
        os.kill(os.getpid(), signal.SIGTERM)
    threading.Thread(target=watch, name="ag-platform-stdin", daemon=True).start()


def _url(host: str, port: int) -> str:
    """The page's address for a browser on this machine: a server on every address is on localhost too."""
    if host in ("", "0.0.0.0", "::"):
        host = "127.0.0.1"
    return f"http://[{host}]:{port}/" if ":" in host else f"http://{host}:{port}/"


def _serves_this_home(url: str) -> bool:
    """Whether the server at `url` is a platform of this home (its /api/home says so)."""
    return galaxia_home.serves(url)


def _open(url: str) -> None:
    """The page in the user's browser, where there is one to show it: on Linux only with a display, since
    without one Python's webbrowser falls back on a text browser that would take over this terminal."""
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        print(f"galaxia: no display to open a browser on; open {url} yourself", file=sys.stderr)
        return
    try:
        if not webbrowser.open(url):
            print(f"galaxia: could not open a browser; open {url} yourself", file=sys.stderr)
    except webbrowser.Error as exc:
        print(f"galaxia: could not open a browser ({exc}); open {url} yourself", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
