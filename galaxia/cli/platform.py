"""`galaxia`, the platform's command (DESIGN.md, "As built (Galaxia's own home)"): the console script, pyproject.toml's
`galaxia`. Each command is on one home, Galaxia's -- GALAXIA_HOME, else ~/.galaxia, or `--home DIR` given before the
command (or among start's, stop's, restart's, status's and home's own options) -- and ag's in it, its ag/.

    galaxia [start] [--port N] [--open | --no-open] [--platform python|ts] [--home DIR] ...
                        the platform: the home's supervisor started (galaxia/core/supervisor/), unless it runs, and through
                        it the agent service and the web server (python -m application_layer.server, its --help:
                        the options it takes, passed on; --platform ts: the TypeScript platform, on Node, given the
                        same -- else config.toml's [platform] server, else the Python one), each started again if it
                        dies; returns once the platform answers (galaxia/cli/supervised.py)
    galaxia stop [--all]
                        the platform stopped; its agents go on running in the supervisor -- with --all, everything
                        stopped: the web server, the agent service, the context service, the hook servers, every agent
    galaxia restart [--host H] [--port N] [--open] [--log] [--agents] [--context] [--hooks] [--web]
                    [--platform python|ts]
                        started again on the code now on disk, the rest left running, in this order: the log service
                        (--log: writes wait for it, a model call meanwhile goes out unmanaged), the agent service
                        (--agents: its agents go on, taken back as it starts), the context service (--context), the
                        hook servers (--hooks: a model call under way through one is cut), the web server (the
                        default, --web: as the platform it runs, or --platform's -- its agents and their terminals
                        going on, the page and panels reconnecting on their ports); the log service started first
                        wherever it does not run
    galaxia status      what runs: the supervisor and each of its processes, where the platform listens (exit 1:
                        no platform)
    galaxia apps [list] | install <folder | git URL | name> | uninstall <name> [--data] | update <name> [--yes]
                        the apps: every one installed, those that couldn't load and those to install; installing,
                        uninstalling and updating one, each said and asked first (--yes: not) -- through the running
                        platform, as its Apps page does (`galaxia apps`: a client of the Apps page's routes)
    galaxia actors | tasks | groups ...
                        the platform's client commands (`galaxia actors`, `galaxia tasks`, `galaxia groups`: each its --help) on this home
                        -- GALAXIA_HOME the home, GALAXIA_PLATFORM the platform's address -- so that they work from a terminal
                        outside an agent (`--as <actor>`: asking as that actor)
    galaxia home        Galaxia's home

What runs ag's commands is this Python's ag (`python -P -m galaxia.cli`: its working directory not on its path, which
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
        from . import supervised
        if supervised.foreground(rest):
            return foreground(home, given, rest)
        home, rest, wrong = _home_among(rest, home)
        if wrong:
            return _error(wrong)
        _point(home)
        from galaxia.agents.service import where
        return supervised.start(where.home(), rest)
    if command == "restart":
        return restart(home, rest, given)
    if command in ("stop", "status", "home"):
        home, rest, wrong = _home_among(rest, home)
        if wrong:
            return _error(wrong)
        if rest[:1] in (["-h"], ["--help"]):
            print(_help(command))
            return 0
        everything = command == "stop" and "--all" in rest
        rest = [r for r in rest if not (command == "stop" and r == "--all")]
        if rest:
            return _error(f"{command}: takes no {' '.join(rest)!r} (galaxia {command} --help)")
        _point(home)
        if command == "stop":
            return stop(everything)
        return {"status": status, "home": show_home}[command]()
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
    from . import restart
    return restart.running()


def restart(home: Optional[str], rest: List[str], given: List[str]) -> int:
    """`galaxia restart`: through the home's supervisor where one runs (supervised.py), else the platform this home's
    address file names, stopped and started again by a process of its own (restart.py)."""
    import argparse
    from . import supervised
    ap = argparse.ArgumentParser(prog="galaxia restart", description="Start again on the code now on disk what is "
                                 "named (the web server by default), leaving the rest running.")
    ap.add_argument("--home")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--open", action=argparse.BooleanOptionalAction, default=False)
    ap.add_argument("--platform", choices=supervised.PLATFORMS,
                    help="the web server as this platform: python (the Python server) or ts (the TypeScript one); "
                         "else as it runs (config.toml's [platform] server, where it says)")
    for name, what in (("web", "the web server, the platform (the default)"),
                       ("log", "the log service: writes wait for it, a model call meanwhile goes out unmanaged"),
                       ("agents", "the agent service: its agents go on running, taken back as it starts"),
                       ("context", "the context service: its pool's front and workers"),
                       ("hooks", "the hook servers: a model call under way is cut")):
        ap.add_argument(f"--{name}", action="store_true", help=what)
    args = ap.parse_args(rest)
    _point(args.home or home)
    from galaxia.agents.service import where
    what = [n for n in ("log", "agents", "context", "hooks", "web") if getattr(args, n)] or ["web"]
    if args.platform and "web" not in what:
        return _error("restart: --platform is the web server's (--web)")
    code = supervised.restart(where.home(), what, args.host, args.port, args.open, args.platform)
    if code != -1:
        return code
    if what != ["web"]:
        return _error(f"no supervisor runs for {where.home()}: only the platform restarts (galaxia start runs one)")
    if args.platform:
        return _error(f"no supervisor runs for {where.home()}: --platform needs one (galaxia start runs one)")
    from . import restart as unsupervised
    return unsupervised.main(given + rest)


def _agents_inside(rest: List[str]) -> Tuple[str, str]:
    """(how the Python server is asked to hold the agent layer itself -- in-process, loopback: a test's -- and what
    asked it: --agents or GALAXIA_AGENT_API), or ("", ""): the agent service's socket, the TypeScript platform's way."""
    mode, named_by = os.environ.get("GALAXIA_AGENT_API", "").strip(), "GALAXIA_AGENT_API="
    for i, arg in enumerate(rest):
        name, eq, value = arg.partition("=")
        if name == "--agents":
            mode, named_by = (value if eq else (rest[i + 1] if i + 1 < len(rest) else "")), "--agents "
    return ("", "") if mode in ("", "socket") else (mode, named_by)


def foreground(home: Optional[str], given: List[str], rest: List[str]) -> int:
    """`galaxia start` run in this process's place, not under a supervisor (supervised.py's `foreground`: a test's
    server, --out, --routes): the Python server here, or the TypeScript platform on Node (--platform ts, or config.toml's
    [platform] server), given the same options but --platform."""
    import subprocess
    from . import supervised
    platform, rest = supervised.platform_given(rest)
    named, _, wrong = _home_among(rest, home)
    if wrong:
        return _error(wrong)
    _point(named)
    from galaxia.agents.service import where
    which, _, wrong = supervised.chosen(where.home(), platform)
    if wrong:
        return _error(wrong)
    if which == "python":
        from application_layer.server.__main__ import main as serve
        return serve(given + rest)
    mode, named_by = _agents_inside(rest)
    if mode:
        return _error(f"{named_by}{mode}: the agent layer held inside the platform is the Python platform's alone "
                      f"(`--platform python`); the TypeScript one reaches the agent service's socket")
    problem = supervised.ts_problem("--no-build" not in rest)
    if problem:
        return _error(problem)
    command = supervised.platform_command(which) or []
    return subprocess.call([*command, *given, *rest], env={**os.environ, supervised.PYTHON_ENV: sys.executable})


def stop(everything: bool = False) -> int:
    from galaxia.agents.service import files as agent_service, where
    from . import restart, supervised
    code = supervised.stop(where.home(), everything)
    if code != -1:
        return code
    if everything and agent_service.running(where.home()):
        pid = agent_service.stop(where.home())
        print(f"galaxia: stopped the agent daemon (pid {pid}): its agents ended", file=sys.stderr)
    old, problem = platform()
    if problem:
        return _error(problem)
    if not old:
        print(f"galaxia: no platform runs on {where.home()}", file=sys.stderr)
        return 0
    said = restart.stop(old["pid"])
    if said:
        return _error(said)
    daemon = agent_service.running(where.home())
    print(f"galaxia: stopped the platform at {old['url']} (pid {old['pid']})"
          + (f"; its agents go on running in the home's agent daemon (pid {daemon})" if daemon else ""),
          file=sys.stderr)
    return 0


def status() -> int:
    """What runs on the home (supervised.py's `status`): the platform's address, the supervisor, every declared service
    (one not running "absent"), a pool's workers -- the groups each holds, its requests in flight -- the jobs running,
    the hook relays and context sources, the agents' terminals and headless processes, and what else it holds."""
    from galaxia.agents.service import files as agent_service, where
    from . import supervised
    old, problem = platform()
    alone = agent_service.running(where.home())
    platform_said = f"{old['url']} (pid {old['pid']})" if old else problem or "not running"
    print(f"home:          {where.home()}")
    print(f"platform:      {platform_said}")
    held = supervised.status(where.home())
    if held is None:
        print("supervisor:    not running")
        print(f"agent daemon:  {'pid %d (outside a supervisor)' % alone if alone else 'not running'}")
        return 0 if old else 1
    procs = held["processes"]
    print(f"supervisor:    pid {held['pid']}")
    shown = set()
    kind_of = {p["name"]: (p.get("labels") or {}).get("kind") for p in procs}
    labels_of = {p["name"]: p.get("labels") or {} for p in procs}
    words = {"agent_service": "agent service", "web": "web server", "context_server": "context service",
             "hook_server": "hook relay", "log_service": "log service", "context_source": "context source"}
    for r in held["services"]:
        shown.add(r.name)
        if r.process == "worker":
            what = f"  worker {r.worker}"
        elif r.process == "job":
            what = f"job {r.job or ''}".strip()
        else:
            what = words.get(kind_of.get(r.name) or "", r.name)
        line = f"  {what + ':':<16}{r.name}  " + (f"pid {r.pid}  {r.state}" if r.state != "absent" else "absent")
        line += f" (exit {r.code})" if r.state == "exited" else ""
        line += f"  restarted {r.restarts}x" if r.restarts else ""
        if r.process == "worker":
            line += f"  {r.in_flight} in flight" + (f", holds {', '.join(r.keys)}" if r.keys else "")
        if kind_of.get(r.name) == "web" and r.state != "absent":     # which platform (supervised.py's PLATFORMS)
            ran = labels_of[r.name].get("platform") or "python"
            line += f"  the {'TypeScript' if ran == 'ts' else 'Python' if ran == 'python' else ran} platform"
            line += " (--platform)" if labels_of[r.name].get("platform_by") == supervised.BY_FLAG else ""
        print(line)
    kinds = {}
    for p in procs:
        kind = (p.get("labels") or {}).get("kind") or "other"
        kinds.setdefault(kind, []).append(p)
        if p["name"] in shown or kind in ("terminal", "headless"):
            continue
        what = words.get(kind, kind)
        print(f"  {what + ':':<16}{p['name']}  pid {p['pid']}  {p['state']}  (as before its declaration)"
              + (f" (exit {p['code']})" if p["state"] == "exited" else "")
              + (f"  restarted {p['restarts']}x" if p.get("restarts") else ""))
    agents = kinds.get("terminal", []) + kinds.get("headless", [])
    running = [p for p in agents if p["state"] == "running"]
    print(f"  {'agents:':<16}{len(running)} running ({len(kinds.get('terminal', []))} terminals, "
          f"{len(kinds.get('headless', []))} headless held)")
    return 0 if old else 1


def show_home() -> int:
    from galaxia.agents.service import where
    print(f"{where.home()}\tGalaxia's home")
    return 0


# -- ag's own client commands, on this home

def ag(command: str, rest: List[str]) -> int:
    """`ag <command> <rest>` (this Python's ag), its GALAXIA_HOME this home's ag/ and its GALAXIA_PLATFORM the platform that runs
    on it -> its exit code. None running: said, and not run (but for its help)."""
    from galaxia.agents.service import where
    env = dict(os.environ, GALAXIA_HOME=where.home())
    old, problem = platform()
    if old:
        env["GALAXIA_PLATFORM"] = old["url"]
    elif not {"-h", "--help"} & set(rest):
        return _error(problem or f"no platform runs on {where.home()}: start one (galaxia start)")
    return subprocess.call([sys.executable, "-P", "-m", "galaxia.cli", command, *rest], env=env)   # (-P: module doc)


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
        from galaxia.agents.service import where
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


if __name__ == "__main__":
    sys.exit(main())
