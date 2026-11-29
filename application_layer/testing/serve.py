"""`python -m application_layer.testing.serve --app <folder> [--app <folder> ...] --port N`: the browser tests' home --
group `demo` with a Claude Code actor and a Codex actor (home.py, at its fixed clock) -- built in a temporary folder,
and a platform on it at port N, with those app folders installed and no other, until stopped; the folder removed then.
Galaxia's index of apps is read as none (GALAXIA_APPS_INDEX empty, unless set already): the home's first run installs
nothing, and nothing reaches the apps' repositories. Its clock is an hour after the sessions (home.NOW),
as the tests hold the page's, so every run draws the same page. What a Playwright config's webServer starts:

    webServer: { command: `${python} -m application_layer.testing.serve --app . --port ${PORT}`,
                 url: `http://127.0.0.1:${PORT}/api/home` }

The platform is the server under test, in a process of its own, as the harness's Platform starts it (platform.py's
`SERVER_ENV`: GALAXIA_TEST_SERVER names another), its clock held (--clock-behind) and stopped with this process (its
standard input watched: --watch-stdin). Its agents run in the home's agent daemon, as a platform's do (unless
GALAXIA_AGENT_API says otherwise): started here, on the same clock (`python -m galaxia.agents.service --clock-behind`), and
stopped before the folder is removed. Its apps' processes keep that clock too (GALAXIA_CLOCK_BEHIND in their
environment: galaxia_app's held_clock). `--home DIR`: build it there instead (kept after); `--empty`: a home
as a first run finds it, no group and no model set."""

import argparse
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Callable, Optional, Sequence

from galaxia_app.app import CLOCK_ENV

from . import home as homes
from .apps import installed
from .platform import SERVER_ENV, STUB_ENV, server_env

STOP_WAIT = 30.0                # seconds the platform has to stop, its apps with it, before it is killed


def server_command() -> list:
    """How the platform is started (GALAXIA_TEST_SERVER, else this Python's `-P -m application_layer.server`: no
    working directory on its path, its environment's PYTHONPATH finding this Galaxia, platform.py's `server_env`),
    before the flags given here."""
    said = os.environ.get(SERVER_ENV, "").strip()
    return shlex.split(said) if said else [sys.executable, "-P", "-m", "application_layer.server"]


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def serve(port: int, apps: Sequence[str] = (), home: Optional[str] = None,
          before: Optional[Callable[[], None]] = None, empty: bool = False) -> None:
    """The home (module doc) and the platform on it at `port`, until stopped -- Ctrl-C, SIGTERM or SIGHUP, or the
    platform's own end. `before`: run once the home is built, before the platform starts (what a caller fakes: an app's
    outside service, in the environment the platform is started with). `empty`: a home as a first run finds it -- no
    group, no actor, no config.toml (no model set) -- in place of the test home."""
    for name in ("ANTHROPIC_BASE_URL", "AG_ACTOR", "AG_PLATFORM"):     # never the session's own it was started in
        os.environ.pop(name, None)
    os.environ.setdefault(STUB_ENV, "1")                         # its agents the stub: no real harness, no real session
    tmp = tempfile.mkdtemp(prefix="galaxia-test-home-")
    os.environ["AG_APPS_PATH"] = os.pathsep.join(
        p for p in (installed(apps, os.path.join(tmp, "apps")), os.environ.get("AG_APPS_PATH", "")) if p)
    from application_layer.installer.installing import INDEX_ENV
    os.environ.setdefault(INDEX_ENV, "")                         # no index: the first run installs nothing
    from agent_layer.api import client as agent_client, wire
    daemon = platform = None
    where = home or os.path.join(tmp, "home")
    stopping = {}
    for name in ("SIGTERM", "SIGHUP"):                           # stopped as Ctrl-C stops it: the platform with it
        sig = getattr(signal, name, None)
        if sig is not None:
            stopping[sig] = signal.signal(sig, _interrupt)
    try:
        if empty:
            os.makedirs(where, exist_ok=True)
            os.environ.pop("AG_LLM_MODEL", None)                 # (no model set: nor for this platform)
        else:
            homes.build(where)
        os.environ["GALAXIA_HOME"] = where              # the platform's home, and ag's in it: the test's alone
        os.environ["AG_HOME"] = os.path.join(where, "ag")
        if before is not None:
            before()
        shift = time.time() - homes.NOW                 # the platform's clock starts at NOW, as the page's is held,
        os.environ[CLOCK_ENV] = repr(shift)             # and its apps' processes' (galaxia_app's held_clock)
        if agent_client.mode(agent_client.SOCKET) == agent_client.SOCKET:   # as the platform's own process has it
            os.environ.setdefault(agent_client.STOPS_WITH_PLATFORM, "1")    # a test's: stopped with it, killed or not
            # (run as the server is: this Galaxia's on its PYTHONPATH, `server_env`, no working directory on its path)
            daemon = subprocess.Popen([sys.executable, "-P", "-m", "galaxia.agents.service", "--home", where,
                                       "--clock-behind", repr(shift)], stdin=subprocess.DEVNULL,
                                      start_new_session=True, env=server_env())
            end = time.time() + 60                      # the agent layer's daemon, on the same clock: the platform
            while not (wire.running(where) and os.path.exists(wire.paths(where)["socket"])):   # connects to it
                if daemon.poll() is not None or time.time() > end:
                    raise SystemExit(f"serve: the agent daemon did not start ({daemon.poll()})")
                time.sleep(0.05)
        platform = subprocess.Popen(server_command() + ["--home", where, "--port", str(port), "--no-open",
                                                         "--clock-behind", repr(shift), "--watch-stdin"],
                                     stdin=subprocess.PIPE, env=server_env())
        platform.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if platform is not None and platform.poll() is None:
            try:
                platform.stdin.close()                 # it stops as a SIGTERM stops it
                platform.wait(STOP_WAIT)
            except (OSError, subprocess.TimeoutExpired):
                platform.kill()
                platform.wait()
        if daemon is not None:
            wire.stop(where)
            daemon.wait()
        for sig, was in stopping.items():
            signal.signal(sig, was)
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m application_layer.testing.serve", description=__doc__.split("\n\n")[0])
    ap.add_argument("--app", action="append", default=[], metavar="FOLDER", help="an app's folder, installed")
    ap.add_argument("--port", type=int, help="the platform's port")
    ap.add_argument("--home", help="build the home here (a folder that does not exist yet), kept after")
    ap.add_argument("--empty", action="store_true", help="a home as a first run finds it: no group, no model set")
    a = ap.parse_args(argv)
    if not a.port:
        ap.error("--port N")
    serve(a.port, [os.path.abspath(p) for p in a.app], os.path.abspath(a.home) if a.home else None, empty=a.empty)
    return 0


if __name__ == "__main__":
    sys.exit(main())
