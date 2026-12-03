"""`python -m application_layer.testing.serve --app <folder> [--app <folder> ...] --port N`: the browser tests' home --
group `demo` with a Claude Code actor and a Codex actor (home.py, at its fixed clock) -- built in a temporary folder,
and a platform on it at port N, with those app folders installed and no other, until stopped; the folder removed then.
Galaxia's index of apps is read as none (GALAXIA_APPS_INDEX empty, unless set already): the home's first run installs
nothing, and nothing reaches the apps' repositories. Its clock is an hour after the sessions (home.NOW),
as the tests hold the page's, so every run draws the same page. What a Playwright config's webServer starts:

    webServer: { command: `${python} -m application_layer.testing.serve --app . --port ${PORT}`,
                 url: `http://127.0.0.1:${PORT}/api/home` }

The platform is the server under test, in a process of its own, its clock held (--clock-behind), run as `galaxia
start` runs it (unless GALAXIA_AGENT_API says otherwise): by the home's supervisor (galaxia/core/supervisor/), started here
and ended with this process -- its standard input this process's pipe, and the web server's end ending everything
(`ends_all`) -- which runs the agent service on the same clock (`python -m galaxia.agents.service --clock-behind`),
its agents' terminals held there, and the web server (platform.py's `SERVER_ENV`: GALAXIA_TEST_SERVER names another
server). Its apps' processes keep that clock too (GALAXIA_CLOCK_BEHIND in their environment: galaxia_app's
held_clock). With GALAXIA_AGENT_API=in-process (or loopback), the server alone, stopped with this process (its standard
input watched: --watch-stdin). `--home DIR`: build it there instead (kept after); `--empty`: a home
as a first run finds it, no group and no model set; `--as-is` (with `--home`): that home served as it is -- not
built, on the computer's clock, its streams live -- as the desktop app's tests serve the homes they make."""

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
from .platform import SERVER_ENV, STUB_ENV, server_env, supervised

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
          before: Optional[Callable[[], None]] = None, empty: bool = False, as_is: bool = False) -> None:
    """The home (module doc) and the platform on it at `port`, until stopped -- Ctrl-C, SIGTERM or SIGHUP, or the
    platform's own end. `before`: run once the home is built, before the platform starts (what a caller fakes: an app's
    outside service, in the environment the platform is started with). `empty`: a home as a first run finds it -- no
    group, no actor, no config.toml (no model set) -- in place of the test home. `as_is`: `home` served as it is, on
    the computer's clock."""
    for name in ("ANTHROPIC_BASE_URL", "GALAXIA_AGENT", "GALAXIA_PLATFORM"):     # never the session's own it was started in
        os.environ.pop(name, None)
    os.environ.setdefault(STUB_ENV, "1")                         # its agents the stub: no real harness, no real session
    tmp = tempfile.mkdtemp(prefix="galaxia-test-home-")
    os.environ["GALAXIA_APPS_PATH"] = os.pathsep.join(
        p for p in (installed(apps, os.path.join(tmp, "apps")), os.environ.get("GALAXIA_APPS_PATH", "")) if p)
    from application_layer.installer.installing import INDEX_ENV
    os.environ.setdefault(INDEX_ENV, "")                         # no index: the first run installs nothing
    from galaxia.agents.service import client as agent_client
    supervisor = platform = None
    where = home or os.path.join(tmp, "home")
    stopping = {}
    for name in ("SIGTERM", "SIGHUP"):                           # stopped as Ctrl-C stops it: the platform with it
        sig = getattr(signal, name, None)
        if sig is not None:
            stopping[sig] = signal.signal(sig, _interrupt)
    try:
        if as_is:
            if not home or not os.path.isdir(home):
                raise SystemExit(f"serve: --as-is serves a home that is there already: {home!r}")
        elif empty:
            os.makedirs(where, exist_ok=True)
            os.environ.pop("GALAXIA_LLM_MODEL", None)                 # (no model set: nor for this platform)
        else:
            homes.build(where)
        os.environ["GALAXIA_HOME"] = where              # the platform's home, and ag's in it: the test's alone
        if before is not None:
            before()
        shift = 0.0 if as_is else time.time() - homes.NOW   # the platform's clock starts at NOW, as the page's is
        if shift:                                           # held, and its apps' processes' (galaxia_app's held_clock)
            os.environ[CLOCK_ENV] = repr(shift)
        if agent_client.mode(agent_client.SOCKET) == agent_client.SOCKET:   # as `galaxia start` runs it
            supervisor = _supervised(where, port, shift)
            supervisor.wait()
        else:
            platform = subprocess.Popen(server_command() + ["--home", where, "--port", str(port), "--no-open",
                                                             *(["--clock-behind", repr(shift)] if shift else []),
                                                             "--watch-stdin"],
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
        if supervisor is not None and supervisor.poll() is None:
            try:
                supervisor.stdin.close()               # it ends everything it runs, then itself
                supervisor.wait(STOP_WAIT)
            except (OSError, subprocess.TimeoutExpired):
                os.killpg(supervisor.pid, signal.SIGKILL)
                supervisor.wait()
        for sig, was in stopping.items():
            signal.signal(sig, was)
        shutil.rmtree(tmp, ignore_errors=True)


def _supervised(where: str, port: int, shift: float) -> subprocess.Popen:
    """The home's supervisor, started here and ended with this process (its standard input this one's pipe), running
    the log service, the agent service and the web server on the test's clock as `galaxia start` has them run
    (platform.py's `supervised`), the web server's end ending everything: the supervisor's process, once the page
    answers."""
    from galaxia.cli import supervised as declared
    from galaxia.core.clients import supervisor as sv
    held = ["--clock-behind", repr(shift)] if shift else []
    supervisor, web = supervised(where, port, held, live_updates=True, clock_behind=shift or None)
    client = sv.connect(where)
    try:
        url = f"http://127.0.0.1:{port}/"
        if not declared._answers(client, url, web):
            raise SystemExit(f"serve: the platform did not answer at {url}")
    finally:
        client.close()
    return supervisor


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m application_layer.testing.serve", description=__doc__.split("\n\n")[0])
    ap.add_argument("--app", action="append", default=[], metavar="FOLDER", help="an app's folder, installed")
    ap.add_argument("--port", type=int, help="the platform's port")
    ap.add_argument("--home", help="build the home here (a folder that does not exist yet), kept after")
    ap.add_argument("--empty", action="store_true", help="a home as a first run finds it: no group, no model set")
    ap.add_argument("--as-is", action="store_true", help="the --home given served as it is: not built, on the "
                    "computer's clock (the desktop app's tests')")
    a = ap.parse_args(argv)
    if not a.port:
        ap.error("--port N")
    if a.as_is and not a.home:
        ap.error("--as-is serves the --home given")
    serve(a.port, [os.path.abspath(p) for p in a.app], os.path.abspath(a.home) if a.home else None, empty=a.empty,
          as_is=a.as_is)
    return 0


if __name__ == "__main__":
    sys.exit(main())
