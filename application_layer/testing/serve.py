"""`python -m application_layer.testing.serve --app <folder> [--app <folder> ...] --port N`: the browser tests' home --
group `demo` with a Claude Code actor and a Codex actor (home.py, at its fixed clock) -- built in a temporary folder,
and a dashboard on it at port N, with those app folders installed and no other, until stopped; the folder removed then.
Galaxia's index of apps is read as none (GALAXIA_APPS_INDEX empty, unless set already): the home's first run installs
nothing, and nothing reaches the apps' repositories. Its clock is an hour after the sessions (home.NOW),
as the tests hold the page's, so every run draws the same page. What a Playwright config's webServer starts:

    webServer: { command: `${python} -m application_layer.testing.serve --app . --port ${PORT}`,
                 url: `http://127.0.0.1:${PORT}/api/home` }

Its agents run in the home's agent daemon, as a dashboard's do (unless GALAXIA_AGENT_API says otherwise): started here,
on the same clock (`python -m agent_layer.daemon --clock-behind`), and stopped before the folder is removed. Its apps'
processes keep that clock too (GALAXIA_CLOCK_BEHIND in their environment: galaxia_app's held_clock). `--home
DIR`: build it there instead (kept after)."""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest.mock
from typing import Callable, Optional, Sequence

from galaxia_app.app import CLOCK_ENV

from . import home as homes
from .apps import installed


def ag_command() -> str:
    """How this Galaxia's ag is run (the apps' host inserts through `ag home insert`): its own module, on this Python."""
    return f"{shlex.quote(sys.executable)} -m ag.cli"


def serve(port: int, apps: Sequence[str] = (), home: Optional[str] = None,
          before: Optional[Callable[[], None]] = None) -> None:
    """The home (module doc) and the dashboard on it at `port`, until stopped. `before`: run once the home is built,
    before the dashboard starts (what a caller fakes: an app's outside service)."""
    import faulthandler
    import signal
    faulthandler.register(signal.SIGUSR1, all_threads=True)   # `kill -USR1 <pid>`: every thread's stack, on stderr
    for name in ("ANTHROPIC_BASE_URL", "AG_ACTOR", "AG_DASHBOARD"):     # never the session's own it was started in
        os.environ.pop(name, None)
    os.environ.setdefault("AG_COMMAND", ag_command())
    tmp = tempfile.mkdtemp(prefix="galaxia-test-home-")
    os.environ["AG_APPS_PATH"] = os.pathsep.join(
        p for p in (installed(apps, os.path.join(tmp, "apps")), os.environ.get("AG_APPS_PATH", "")) if p)
    from application_layer.app_kit.installing import INDEX_ENV
    os.environ.setdefault(INDEX_ENV, "")                         # no index: the first run installs nothing
    from agent_layer.api import client as agent_client, wire
    daemon = None
    where = home or os.path.join(tmp, "ag")
    try:
        homes.build(where)
        os.environ["AG_HOME"] = where
        if before is not None:
            before()
        from application_layer.dashboard.__main__ import main
        real = time.time
        shift = real() - homes.NOW                      # the server's clock starts at NOW, as the page's is held
        os.environ[CLOCK_ENV] = repr(shift)             # and its apps' processes' (galaxia_app's held_clock)
        if agent_client.mode(agent_client.SOCKET) == agent_client.SOCKET:   # as the dashboard's own process has it
            os.environ.setdefault(agent_client.STOPS_WITH_DASHBOARD, "1")    # a test's: stopped with it, killed or not
            daemon = subprocess.Popen([sys.executable, "-m", "agent_layer.daemon", "--home", where, "--clock-behind",
                                       repr(shift)], stdin=subprocess.DEVNULL, start_new_session=True)
            end = time.time() + 60                      # the agent layer's daemon, on the same clock: the dashboard
            while not (wire.running(where) and os.path.exists(wire.paths(where)["socket"])):   # connects to it
                if daemon.poll() is not None or time.time() > end:
                    raise SystemExit(f"serve: the agent daemon did not start ({daemon.poll()})")
                time.sleep(0.05)
        with unittest.mock.patch("time.time", lambda: real() - shift):
            main(["--home", where, "--port", str(port), "--no-open"])
    finally:
        if daemon is not None:
            wire.stop(where)
            daemon.wait()
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m application_layer.testing.serve", description=__doc__.split("\n\n")[0])
    ap.add_argument("--app", action="append", default=[], metavar="FOLDER", help="an app's folder, installed")
    ap.add_argument("--port", type=int, help="the dashboard's port")
    ap.add_argument("--home", help="build the home here (a folder that does not exist yet), kept after")
    a = ap.parse_args(argv)
    if not a.port:
        ap.error("--port N")
    serve(a.port, [os.path.abspath(p) for p in a.app], os.path.abspath(a.home) if a.home else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
