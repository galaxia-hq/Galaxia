"""`galaxia`, the platform's command (DESIGN.md, "As built (Galaxia's own home)"): the console script, pyproject.toml's
`galaxia`. Each command is on one home, Galaxia's -- GALAXIA_HOME, else ~/.galaxia, or `--home DIR` given before the
command (or among start's, stop's, restart's, status's and home's own options) -- and ag's in it, its ag/.

    galaxia [start] [--port N] [--open | --no-open] [--home DIR] ...
                        the platform, until stopped: the server (python -m application_layer.server, its --help)
    galaxia stop        the platform this home's address.json names, stopped as Ctrl-C stops it; its agents go on
                        running in the home's agent daemon
    galaxia restart [--host H] [--port N] [--open]
                        stopped and started again, on the code now on disk (application_layer/server/restart.py)
    galaxia status      where the platform listens and its process, the agent daemon's, or that none runs (exit 1)
    galaxia apps [list] | install <folder | git URL | name> | uninstall <name> [--data] | update <name> [--yes]
                        the apps: every one installed, those that couldn't load and those to install; installing,
                        uninstalling and updating one, each said and asked first (--yes: not) -- through the running
                        platform, as its Apps page does (ag's `ag apps`, its client of the Apps page's routes)
    galaxia actors | tasks | groups ...
                        ag's own client commands (`ag actors`, `ag tasks`, `ag groups`: each its --help) on this home
                        -- AG_HOME its ag/, AG_PLATFORM the platform's address -- so that they work from a terminal
                        outside an agent (`--as <actor>`: asking as that actor)
    galaxia home        Galaxia's home, and ag's in it

What runs ag's commands is this Python's ag (`python -P -m ag.cli`: its working directory not on its path, which
may be a checkout of another ag), Galaxia's own (its ag/ package, installed with it)."""

import os
import subprocess
import sys
from typing import List, Optional, Tuple

USAGE = __doc__.split("\n\n")[1]
COMMANDS = ("start", "stop", "restart", "status", "apps", "actors", "tasks", "groups", "home")
APPS_OPS = ("list", "install", "uninstall", "update")


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    home, argv, wrong = _home_first(argv)
    if wrong:
        return _error(wrong)
    if argv[:1] in (["-h"], ["--help"], ["help"]):
        print(_help())
        return 0
    if not argv or argv[0].startswith("-"):
        command, rest = "start", argv                   # `galaxia --no-open --port N`: start's options alone
    else:
        command, rest = argv[0], argv[1:]
    if command not in COMMANDS:
        return _error(f"no command {command!r}: one of {', '.join(COMMANDS)} (galaxia --help)")
    given = ["--home", home] if home else []
    if command == "start":
        from application_layer.server.__main__ import main as serve
        return serve(given + rest)
    if command == "restart":
        from application_layer.server import restart
        return restart.main(given + rest)
    if command in ("stop", "status", "home"):
        home, rest, wrong = _home_among(rest, home)
        if wrong:
            return _error(wrong)
        if rest[:1] in (["-h"], ["--help"]):
            print(_help(command))
            return 0
        if rest:
            return _error(f"{command}: takes no {' '.join(rest)!r} (galaxia {command} --help)")
        _point(home)
        return {"stop": stop, "status": status, "home": show_home}[command]()
    _point(home)
    if command == "apps":
        if not rest or rest[0] == "list":
            rest = ["list", "--all", *rest[1:]]
        elif rest[0] in ("-h", "--help"):
            print(_help("apps"))
            return 0
        elif rest[0] not in APPS_OPS:
            return _error(f"apps: no {rest[0]!r}: one of {', '.join(APPS_OPS)} (galaxia apps --help)")
    return ag(command, rest)


# -- the platform

def platform() -> Tuple[Optional[dict], Optional[str]]:
    """The platform of this home that runs, as its address file names it ({url, pid, host, cwd}), and what is wrong
    instead (restart.py's `running`)."""
    from application_layer.server import restart
    return restart.running()


def stop() -> int:
    from agent_layer.api import where, wire
    from application_layer.server import restart
    old, problem = platform()
    if problem:
        return _error(problem)
    if not old:
        print(f"galaxia: no platform runs on {where.home()}", file=sys.stderr)
        return 0
    said = restart.stop(old["pid"])
    if said:
        return _error(said)
    daemon = wire.running(where.home())
    print(f"galaxia: stopped the platform at {old['url']} (pid {old['pid']})"
          + (f"; its agents go on running in the home's agent daemon (pid {daemon})" if daemon else ""),
          file=sys.stderr)
    return 0


def status() -> int:
    from agent_layer.api import where, wire
    old, problem = platform()
    daemon = wire.running(where.home())
    platform_said = f"{old['url']} (pid {old['pid']})" if old else problem or "not running"
    print(f"home:          {where.home()} (ag's: {where.ag_home()})")
    print(f"platform:      {platform_said}")
    print(f"agent daemon:  {'pid %d' % daemon if daemon else 'not running'}")
    return 0 if old else 1


def show_home() -> int:
    from agent_layer.api import where
    print(f"{where.home()}\tGalaxia's home")
    print(f"{where.ag_home()}\tag's home in it")
    return 0


# -- ag's own client commands, on this home

def ag(command: str, rest: List[str]) -> int:
    """`ag <command> <rest>` (this Python's ag), its AG_HOME this home's ag/ and its AG_PLATFORM the platform that runs
    on it -> its exit code. None running: said, and not run (but for its help)."""
    from agent_layer.api import where
    env = dict(os.environ, GALAXIA_HOME=where.home(), AG_HOME=where.ag_home())
    old, problem = platform()
    if old:
        env["AG_PLATFORM"] = old["url"]
    elif not {"-h", "--help"} & set(rest):
        return _error(problem or f"no platform runs on {where.home()}: start one (galaxia start)")
    return subprocess.call([sys.executable, "-P", "-m", "ag.cli", command, *rest], env=env)   # (-P: module doc)


# -- its arguments

def _home_first(argv: List[str]) -> Tuple[Optional[str], List[str], Optional[str]]:
    """`--home DIR` (or `--home=DIR`) before the command taken out -> (DIR or None, the rest, what is wrong)."""
    home = None
    while argv and (argv[0] == "--home" or argv[0].startswith("--home=")):
        if argv[0] == "--home":
            if len(argv) < 2:
                return None, argv, "--home: a folder"
            home, argv = argv[1], argv[2:]
        else:
            home, argv = argv[0].split("=", 1)[1], argv[1:]
    return home, argv, None


def _home_among(rest: List[str], home: Optional[str]) -> Tuple[Optional[str], List[str], Optional[str]]:
    """`--home DIR` among a command's own options taken out -> (the home, the rest, what is wrong)."""
    out, i = [], 0
    while i < len(rest):
        if rest[i] == "--home":
            if i + 1 >= len(rest):
                return home, rest, "--home: a folder"
            home, i = rest[i + 1], i + 2
        elif rest[i].startswith("--home="):
            home, i = rest[i].split("=", 1)[1], i + 1
        else:
            out.append(rest[i])
            i += 1
    return home, out, None


def _point(home: Optional[str]) -> None:
    """This process's agent layer, and so the application's, at Galaxia's home `home` (None: GALAXIA_HOME's, else
    ~/.galaxia)."""
    if home:
        from agent_layer.api import where
        where.point_at(home)


def _help(command: Optional[str] = None) -> str:
    if command is None:
        return ("usage: galaxia [--home DIR] [COMMAND]\n\nThe platform: Galaxia's server, its apps and its agents.\n\n"
                + USAGE)
    lines = USAGE.splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith(f"    galaxia {command}") or
              line.startswith(f"    galaxia [{command}]"))
    end = next((i for i in range(at + 1, len(lines)) if lines[i].startswith("    galaxia ")), len(lines))
    return "\n".join(lines[at:end])


def _error(said: str) -> int:
    print(f"galaxia: {said}", file=sys.stderr)
    return 1 if not said.startswith("no command") else 2
