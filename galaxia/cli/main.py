"""ag's command line; see the package's docstring (`ag --help`)."""

import os
import re
import shlex
import shutil
import subprocess
import sys
from typing import Dict, List, Optional

from galaxia.agents.harnesses import launching, registry
from galaxia.agents.harnesses.launching import LaunchError, Run

from . import __doc__ as USAGE
from . import config, usage

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # the directory that holds ag/
GROUP_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
#: `--gatherer .` (or `[start] group = "."`): no shared group, one per harness session, named as the harness names it.
PER_SESSION = "."


class AgError(Exception):
    pass


def say(msg: str) -> None:
    print(f"galaxia: {msg}", file=sys.stderr)


def parse(argv: List[str]):
    """ag's own options, then the command and everything after it."""
    opts = {"gatherer": None, "policy": None, "pollers": [], "no_pollers": False, "dry_run": False, "quiet": False,
            "channel": None}
    i = 0
    while i < len(argv):
        a = argv[i]
        name, eq, value = a.partition("=")
        if name in ("--group", "--policy", "--poller", "--channel"):
            if not eq:
                if i + 1 >= len(argv):
                    raise AgError(f"{name} takes a value")
                value, i = argv[i + 1], i + 1
            if name == "--poller":
                opts["pollers"].append(value)
            else:
                opts["gatherer" if name == "--group" else name[2:]] = value     # --group: a group is a group
        elif a == "--no-pollers":
            opts["no_pollers"] = True
        elif a == "--dry-run":
            opts["dry_run"] = True
        elif a == "--quiet":
            opts["quiet"] = True
        elif a in ("-h", "--help"):
            return opts, "help", []
        elif a.startswith("-"):
            raise AgError(f"unknown option {a} (galaxia's options come before the harness; `galaxia --help`)")
        else:
            return opts, a, argv[i + 1:]
        i += 1
    return opts, "help", []


def python_env() -> Dict[str, str]:
    return {"GALAXIA_HOME": config.home(),
            "PYTHONPATH": os.pathsep.join(p for p in (REPO, os.environ.get("PYTHONPATH")) if p)}


def home_cli(args: List[str], capture: bool = False):
    argv = [os.environ.get("GALAXIA_PYTHON") or sys.executable, "-m", "galaxia.agents.context.home", *args]
    return subprocess.run(argv, cwd=REPO, env={**os.environ, **python_env()},   # this clone's, wherever ag runs
                          capture_output=capture, text=True)


def poller_args(pollers: List[str], none: bool = False) -> List[str]:
    return ["--no-pollers"] if none else [x for p in pollers for x in ("--poller", p)]


def prepare_group(group: str, policy: Optional[str], pollers: List[str], none: bool = False,
                     quiet: bool = False) -> None:
    """Make the named group with this policy and pollers (`none`: no pollers),
    or check the one there is (`quiet`: without saying it was made)."""
    shown = home_cli(["show", group], capture=True)
    if shown.returncode != 0:
        made = home_cli(["new", group, *(["--policy", policy] if policy else []), *poller_args(pollers, none)],
                        capture=True)
        if made.returncode != 0:
            raise AgError((made.stderr or made.stdout).strip())
        if not quiet:
            say(f"made group {group}: {made.stdout.strip()}")
        return
    lines = shown.stdout.splitlines()
    has = next((l.split()[1] for l in lines if l.startswith("policy:")), None)
    config_path = next((l.split(None, 1)[1] for l in lines if l.startswith("config:")), f"groups/{group}.toml")
    at = next((n for n, l in enumerate(lines) if l.startswith("context sources:")), len(lines))
    has_pollers = [l.split()[0] for l in lines[at + 1:] if l.startswith("  ")]
    if policy and policy != has:
        raise AgError(f"group {group} exists with policy {has}; name a new group for {policy}")
    if (pollers or none) and sorted([] if none else pollers) != sorted(has_pollers):
        raise AgError(f"group {group} exists with context sources {', '.join(has_pollers) or '-'}; "
                      f"edit {config_path} to change them")


def launch(harness: str, args: List[str], opts, settings) -> int:
    """Run the harness through the one launch path (galaxia/agents/harnesses/launching.py) -- its class, its settings,
    the policy known to take what its adaptor and pollers output, its own launch, its session claimed for this process
    -- then exec it: this process becomes the harness."""
    group = opts["gatherer"] or settings["defaults"].get("gatherer") or config.DEFAULT_GROUP
    group = None if group == PER_SESSION else group
    if group and not GROUP_NAME.match(group):
        raise AgError(f"a group's name may hold letters, digits, '.', '_' and '-' only: {group}")
    if opts["no_pollers"] and opts["pollers"]:
        raise AgError("--no-pollers and --poller: one or the other")
    if (opts["policy"] or opts["pollers"] or opts["no_pollers"]) and not group:
        raise AgError("--policy, --poller and --no-pollers make a named group, not one per session (--group .)")
    dry = opts["dry_run"]
    if group and (opts["policy"] or opts["pollers"] or opts["no_pollers"]) and not dry:
        prepare_group(group, opts["policy"], opts["pollers"], opts["no_pollers"], opts["quiet"])
    run = Run(args, [], dict(os.environ), group, os.getcwd(), dry, channel=opts["channel"],
              pid=None if dry else os.getpid())                  # the harness, once exec'd, runs as this process
    try:
        out = launching.launch(harness, run, config.home(), settings["harnesses"][harness], policy=opts["policy"],
                               pollers=opts["pollers"], no_pollers=opts["no_pollers"])
    except LaunchError as exc:
        raise AgError(str(exc)) from exc
    for warning in out.warnings:             # its warnings and problems print either way
        say(warning)
    if not opts["quiet"]:                    # what was set up
        for note in out.notes:
            say(note)
        if group:
            say(f"group {group}")
    if dry:
        changed = {k: v for k, v in out.env.items() if os.environ.get(k) != v}
        print(" ".join([*(f"{k}={shlex.quote(v)}" for k, v in sorted(changed.items())), *map(shlex.quote, out.argv)]))
        return 0
    program = shutil.which(out.argv[0], path=out.env.get("PATH"))
    if not program:
        raise AgError(f"no {out.argv[0]} to run; install {harness} or set [harnesses.{harness}] command "
                      f"in {config.path()}")
    migrations(opts["quiet"])
    if os.name == "nt":
        return run_child([program, *out.argv[1:]], out.env)
    os.execvpe(out.argv[0], out.argv, out.env)
    return 127  # not reached


def run_child(argv: List[str], env: Dict[str, str]) -> int:
    """Windows has no exec: os.execvpe there starts the harness as a new process and ends this one, so the shell takes
    its prompt back and the harness runs with no console. Instead ag runs it as a child, by the path `shutil.which`
    found (a harness npm installed is a .cmd, which a bare name cannot start), and waits: ag's pid, which `claim`
    recorded, runs exactly as long as the harness. Ctrl-C reaches the harness itself, which shares the console; ag
    keeps waiting for it to end."""
    child = subprocess.Popen(argv, env=env)
    while True:
        try:
            return child.wait()
        except KeyboardInterrupt:
            continue


def show_config(settings) -> int:
    print(f"home:       {config.home()}")
    print(f"config:     {config.path()}  ([start], [harnesses]: the command's; [context], [groups]: `galaxia config list`)")
    group = settings["defaults"].get("gatherer") or config.DEFAULT_GROUP
    print(f"group:      {'(one per harness session)' if group == PER_SESSION else group}")
    for harness, entry in settings["harnesses"].items():
        print(f"\n[harnesses.{harness}]")
        for line in launching.describe(harness, config.home(), entry):
            print(f"  {line}")
    return 0


def each_harness(settings):
    """(name, its class, its settings) of each harness config.toml has; a problem said and that one left out."""
    for name, entry in settings["harnesses"].items():
        try:
            h = registry.instance(name, entry, config.home())
            yield name, h, launching.settings(h, entry, name, config.path())
        except LaunchError as exc:
            say(f"{name}: {exc}")


def status(settings) -> int:
    """What each harness's launch keeps running (its hook servers)."""
    lines = [f"{name}: {line}" for name, h, section in each_harness(settings)
             for line in h.status(section, config.home())]
    print("\n".join(lines) or "nothing Galaxia started is running")
    return 0


def stop(settings, args: List[str]) -> int:
    """`ag stop [--force]`: the hook servers each harness's launch started, stopped. A session that calls its model
    through one has its calls refused until a harness is started again (which starts the server again), so the server
    the shell this runs in calls through -- an actor's own -- is not stopped without --force: it would cut that
    session off mid-turn, with nothing to tell ag its turn ended."""
    if any(a != "--force" for a in args):
        raise AgError(f"stop takes only --force, not {' '.join(a for a in args if a != '--force')}")
    found = list(each_harness(settings))
    if "--force" not in args:
        own = calling_through([url for _, h, section in found for url in h.serving(section, config.home())])
        if own:
            raise AgError(f"not stopped: this shell runs in a session that calls its model through {', '.join(own)}, "
                          "which stop would stop, cutting that session off mid-turn (its calls refused until a "
                          "harness is started again). Stop from a terminal outside it, or with --force.")
    lines = [f"{name}: {line}" for name, h, section in found for line in h.stop(section, config.home())]
    print("\n".join(lines) or "nothing Galaxia started is running")
    return 0


def calling_through(urls: List[str], env: Optional[Dict[str, str]] = None,
                    commands: Optional[List[str]] = None) -> List[str]:
    """Those of `urls` (a server's "http://127.0.0.1:<port>") that the harness session this process runs in calls its
    model through, as its launcher pointed it there: in its environment (`env`: a base URL the harness reads) or on
    the command line of this process or one it runs under (`commands`: an option the harness was started with)."""
    said = [*(os.environ if env is None else env).values(), *(running_under() if commands is None else commands)]
    return [url for url in urls if any(re.search(re.escape(url) + r"(?![0-9])", text) for text in said)]


def running_under(most: int = 64) -> List[str]:
    """The command lines of this process and of each it runs under, nearest first, as `ps` gives them ([] where there
    is no `ps`)."""
    out, pid = [], os.getpid()
    while pid > 1 and len(out) < most:
        try:
            got = subprocess.run(["ps", "-o", "ppid=", "-o", "command=", "-p", str(pid)], capture_output=True,
                                 text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            break
        parent, _, command = got.partition(" ")
        if not parent.isdigit():
            break
        out.append(command.strip())
        pid = int(parent)
    return out


def migrations(quiet: bool = False) -> None:
    """A group file an older ag wrote, moved to the current layout once (galaxia/agents/context/store/migrate.py), as ag
    starts: `ag home migrate` in the background, for the home's gatherers that are due, so ag starts as it would; its
    output in logs/migrate.log. Never in ag's way: a problem here is only said."""
    try:
        due = _migrate_module().due
        root = config.home()
        from galaxia.core import home as homes
        folder = os.path.join(root, homes.GROUPS)
        listed = sorted(n[:-len(".toml")] for n in (os.listdir(folder) if os.path.isdir(folder) else [])
                        if n.endswith(".toml"))
        one = homes.context_db(root)                       # the context side's one database: every group's, by any name
        found = {(listed or ["home"])[0]: due(one)} if os.path.isfile(one) else {}
        names = [g for g, what in found.items() if what]
        if not names:
            return
        log = os.path.join(root, "logs", "migrate.log")
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a") as out:
            subprocess.Popen([os.environ.get("GALAXIA_PYTHON") or sys.executable, "-m", "galaxia.agents.context.home", "migrate", *names],
                             cwd=REPO, env={**os.environ, **python_env()}, stdin=subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.STDOUT, start_new_session=True)
        moving = [g for g, what in found.items() if what == "move"]
        if moving and not quiet:
            say(f"moving group{'s' if len(moving) > 1 else ''} {', '.join(moving)} to the current layout "
                f"in the background (log: {log})")
    except Exception as exc:  # noqa: BLE001
        say(f"could not start moving groups to the current layout: {exc}")


def _migrate_module():
    """galaxia/agents/context/store/migrate.py alone, by its path: what is due is read without importing the store's package
    (and the manager with it), which would slow every start."""
    import importlib.util
    name = "ag_store_migrate"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, "galaxia", "agents", "context", "store", "migrate.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[name] = module
    return sys.modules[name]


def run_here(argv: Optional[List[str]] = None) -> int:
    """ag's own command before step 21, in this process: a harness run in this terminal, with the context manager set
    up in it (its launch's own `exec`), and its settings, status and stop -- what `galaxia config` shows, and what the
    tests run a harness's launch through. `galaxia` itself is `main`."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        if not argv:                                                    # `ag` alone: what it does
            print(usage.help_text(USAGE))
            return 0
        opts, cmd, rest = parse(argv)
        if cmd == "help":
            print(usage.help_text(USAGE))
            return 0
        if cmd == "home":
            return home_cli(rest).returncode
        if cmd in config.HOME_SHORTCUTS:
            return home_cli([cmd, *rest]).returncode                    # `ag gatherers` is `ag home gatherers`
        settings = config.load()
        if cmd in settings["harnesses"]:
            return launch(cmd, rest, opts, settings)
        if cmd == "config":
            return show_config(settings)
        if cmd == "status":
            return status(settings)
        if cmd == "stop":
            return stop(settings, rest)
        if cmd == "actors":
            from . import actors
            return actors.main(rest)
        if cmd == "apps":
            from . import apps
            return apps.main(rest)
        if cmd == "tasks":
            from . import apps
            return apps.tasks_main(rest)
        if cmd == "groups":
            from . import groups
            return groups.main(rest)
        raise AgError(f"no command {cmd!r}: one of {', '.join(settings['harnesses'])} (the harnesses in "
                      f"{config.path()}), or {', '.join(c for c in config.RESERVED if c != 'help')}")
    except (AgError, config.ConfigError) as exc:
        say(str(exc))
        return 1


# ---------------------------------------------------------------- `galaxia`, the one command

PLATFORM_COMMANDS = ("start", "stop", "restart", "status", "home")
CLIENT_COMMANDS = ("actors", "apps", "tasks", "groups")


def _platform_env() -> None:
    """GALAXIA_PLATFORM: an agent's own (its platform's), else the platform serving this home as its run/address.json
    names it (galaxia/core/home.py's `platform_running`)."""
    if os.environ.get("GALAXIA_PLATFORM"):
        return
    from galaxia.core import home as homes
    said = homes.platform_running(config.home())
    if said:
        os.environ["GALAXIA_PLATFORM"] = said["url"]


def main(argv: Optional[List[str]] = None) -> int:
    """`galaxia` (galaxia/cli/__init__.py's doc): the platform's commands (platform.py), its clients' (actors, apps,
    tasks, groups), the settings (config), and a harness's agent started and attached to this terminal (attach.py)."""
    from . import platform
    argv = list(sys.argv[1:] if argv is None else argv)
    home, rest, wrong = platform._home_first(argv)
    if wrong:
        return platform._error(wrong)
    if home:
        os.environ["GALAXIA_HOME"] = os.path.abspath(os.path.expanduser(home))
    at = _command_at(rest)
    first = rest[at] if at is not None else None
    if not rest or rest[0] in ("-h", "--help", "help"):
        print(usage.help_text(USAGE))
        return 0
    if first is None or first in PLATFORM_COMMANDS or rest[0].startswith("--") and first in ("start",):
        return platform.main(argv)
    if rest[0].startswith("-") and first not in CLIENT_COMMANDS + ("config", "attach"):
        opts_end = at
        if all(a in ("--no-open", "--open", "--port") or a.isdigit() for a in rest[:opts_end]) and first not in \
                _harness_names():
            return platform.main(argv)                  # `galaxia --no-open --port N`: start's options alone
    cmd, args = first, rest[at + 1:] if at is not None else []
    try:
        if cmd in CLIENT_COMMANDS:
            _platform_env()
            if cmd == "actors":
                from . import actors
                return actors.main(args)
            if cmd == "groups":
                from . import groups
                return groups.main(args)
            from . import apps
            if cmd == "tasks":
                return apps.tasks_main(args)
            if not args:
                args = ["list", "--all"]
            return apps.main(args)
        if cmd == "config":
            if not args:
                return run_here(["config"])
            sub = {"groups": "gatherers"}.get(args[0], args[0])
            return home_cli([sub, *args[1:]]).returncode
        if cmd == "attach":
            from . import attach
            return attach.main(args)
        if cmd in _harness_names():
            opts, _cmd, _rest = parse(rest)              # its options (--group, --channel) before the harness
            from . import attach
            settings = config.load()
            group = opts["gatherer"] or settings["defaults"].get("gatherer") or config.DEFAULT_GROUP
            agent = attach.start(cmd, args, None if group == PER_SESSION else group, os.getcwd())
            print(f"galaxia: {cmd} started: {agent}, in group {group}", file=sys.stderr)
            return attach.attach(agent, settings["defaults"]["detach_key"])
    except (AgError, config.ConfigError) as exc:
        print(f"galaxia: {exc}", file=sys.stderr)
        return 1
    return platform._error(f"no command {cmd!r} (galaxia --help)")


#: The options that take a value as the next word (`--group G`), before the command: that word is no command.
VALUED = ("--group", "--policy", "--poller", "--channel", "--port")


def _command_at(rest: List[str]) -> Optional[int]:
    """Where in `rest` the first word is that is neither an option nor an option's value: the command (a harness's
    name, a platform's or a client's command); None for none."""
    skip = False
    for i, a in enumerate(rest):
        if skip:
            skip = False
            continue
        if a.startswith("-"):
            skip = a in VALUED
            continue
        return i
    return None


def _harness_names() -> List[str]:
    try:
        return list(config.load()["harnesses"])
    except Exception:  # noqa: BLE001 - no settings yet: the built-in harnesses
        from galaxia.agents import harnesses
        return list(harnesses.HARNESSES)
