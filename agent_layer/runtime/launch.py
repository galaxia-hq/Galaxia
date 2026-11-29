"""How an agent is launched (DESIGN.md, "The agent layer": the runtime): the command that runs it through ag, the
environment it runs in, and what the application contributes to it (agent_layer/api/contributions.py), as its harness
takes each (harness_kit). Each session a row of the runtime's table (sessions.py).

    ag_command(), own_ag(), ag_folder()  how ag is run: AG_COMMAND, else this Python's own ag (OWN_AG), else `ag` on
                                         the PATH; that own ag, where this Python's installation has one; the folder of
                                         it alone that an agent finds first on its PATH
    agent_env(environ), actor_env(s, env), entry_env(harness)
                                         the environment an agent runs in, who it is there, ag's config's for a harness
    launch_group(s), channel_args(s), picks_id(harness)
                                         the group a session runs under, and the channel ag keeps it in
    instructions(s), taken_tools(given, s), contributed_args(given, s)
                                         what it is told besides its harness's own, and what it is given at launch
    trusts_folders()                     whether a terminal starts with its folder trusted
    headless_command(s, resume, own, extra), terminal_command(s, resume, fullscreen, prompt, typed_later, own, extra)
                                         the command line that runs it headless, or in a terminal (with its environment)
    unsaid(argv, told)                   a command line as its log has it

ag is run as a command, never imported: this Python's own (Galaxia's, its ag/ package since step 16), not whichever
`ag` the PATH has.
"""

import contextlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

import harness_kit

from agent_layer.api import environment
from agent_layer.api.contributions import EDIT
from agent_layer.api.types import COORDINATOR, Contributions, ToolServer
from agent_layer.runtime import edit_guard
from agent_layer.runtime.errors import SessionError
from home_kit import home, ptys
from home_kit.own import bin_folder

#: What tells a command an actor runs which actor runs it, and which platform delivers its messages (coordination.py,
#: `ag actors`): set in every session the platform starts (`actor_env`), as each harness also says (its own session's
#: variable: Claude Code's CLAUDE_CODE_SESSION_ID, codex's CODEX_THREAD_ID). Named in agent_layer/api/environment.py,
#: for the application to leave out of a process it starts from an agent's shell.
ACTOR_VAR, PLATFORM_VAR = environment.ACTOR_VAR, environment.PLATFORM_VAR
PLATFORM: Optional[str] = None                # this platform's address, as its server set it (lifecycle.py's `serve_at`)
# What says the platform itself runs inside a harness's session (harness_kit's `session_env`); its agents are sessions
# of their own.
PARENT_SESSION = tuple(sorted({v for h in harness_kit.HARNESSES.values() for v in h.session_env}))
#: How this Python's own ag is run, after the Python (`ag_command`, `ag_folder`): its module, with no working directory
#: put first on its path (-P) -- an agent's folder may be a checkout of another ag (actor-gatherer's), whose `ag`
#: `python -m` would import first.
OWN_AG = ("-P", "-m", "ag.cli")
_OWN: Dict[str, Optional[Dict[str, str]]] = {}      # this Python -> its own ag (`own_ag`), asked once
_SAID: set = set()                                  # what was said of which ag runs (`_say_once`)
# What `own_ag` asks a Python of its own: where it finds ag's command, and the distribution that installed it (Galaxia's
# since step 16: ag is one of its packages) with its version.
_FIND_AG = """import importlib.metadata as m, importlib.util as u, json, os
try:
    s = u.find_spec("ag.cli")
except ImportError:
    s = None
d = (m.packages_distributions().get("ag") or [""])[0]
try:
    v = m.version(d) if d else ""
except m.PackageNotFoundError:
    v = ""
print(json.dumps({"package": os.path.dirname(os.path.dirname(s.origin)), "distribution": d, "version": v}
                 if s and s.origin else None))
"""


def _say_once(text: str) -> None:
    """`text` in this process's log (the daemon's: logs/agent-daemon.log), the first time it is to be said."""
    if text not in _SAID:
        _SAID.add(text)
        print(f"agent layer: {text}", file=sys.stderr, flush=True)


def own_ag() -> Optional[Dict[str, str]]:
    """This Python's own ag -- the one its installation has: Galaxia's own, installed with it -- as this Python finds it
    with no PYTHONPATH and no working directory on its path, either of which may hold another ag: {"package": its
    folder, "distribution": the one that installed it ("galaxia"; "" for none), "version": that one's}; None where this
    Python has no ag, or could not be asked. Asked once, of a process of its own: this one's own path may have come
    from such a PYTHONPATH."""
    if sys.executable not in _OWN:
        try:
            done = subprocess.run([sys.executable, "-E", "-P", "-c", _FIND_AG], capture_output=True, text=True,
                                  timeout=60, stdin=subprocess.DEVNULL)
            found = json.loads(done.stdout.strip().splitlines()[-1]) if done.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            found = None
        _OWN[sys.executable] = found if isinstance(found, dict) and found.get("package") else None
    return _OWN[sys.executable]


def ag_command() -> List[str]:
    """How ag is run: AG_COMMAND (split as a shell would); else this Python's own ag (`own_ag`), as OWN_AG on this
    Python -- whatever `ag` comes first on the PATH, which may be another ag's (the user's own ~/.local/bin/ag); else,
    where this Python has none, `ag` on the PATH. Which one runs is said in the log once."""
    given = os.environ.get("AG_COMMAND")
    if given:
        return shlex.split(given)
    found = own_ag()
    if found:
        command = [sys.executable, *OWN_AG]
        _say_once(f"runs ag {found['version'] or '(no version)'} from {found['package']}, this Python's own: "
                  f"{shlex.join(command)}")
        return command
    on_path = shutil.which("ag")
    if not on_path:
        raise SessionError(f"no ag installed for {sys.executable}, and no `ag` on the PATH to run the agent with "
                           "(set AG_COMMAND)")
    _say_once(f"no ag installed for {sys.executable}: runs the PATH's, {on_path} ({os.path.realpath(on_path)})")
    return [on_path]


def ag_folder() -> Optional[str]:
    """The folder an agent finds `ag` in first, on its PATH: one of that alone -- this Python's own ag run as
    `ag_command` runs it, a script the agent layer writes in its folder of the home (own.py's `bin_folder`), and writes
    again where it is not this Python's -- not this Python's own folder of scripts, whose python and pip an agent would
    take for its project's. None where it could not be written (said in the log), or on Windows (no such script)."""
    if os.name == "nt":
        return None
    folder = bin_folder()
    path = os.path.join(folder, "ag")
    script = ("#!/bin/sh\n"
              "# ag as Galaxia runs it -- its own Python's -- first on its agents' PATH\n"
              "# (agent_layer/runtime/launch.py's `ag_folder`); written by the agent layer.\n"
              f"exec {shlex.join([sys.executable, *OWN_AG])} \"$@\"\n")
    try:
        with open(path, encoding="utf-8") as fh:
            if fh.read() == script and os.access(path, os.X_OK):
                return folder
    except OSError:
        pass
    written = None
    try:
        os.makedirs(folder, exist_ok=True)
        handle, written = tempfile.mkstemp(prefix=".ag-", dir=folder)    # each its own: launches may run at once
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            fh.write(script)
        os.chmod(written, 0o755)
        os.replace(written, path)
    except OSError as exc:
        if written:
            with contextlib.suppress(OSError):
                os.remove(written)
        _say_once(f"could not write {path} ({exc}): `ag` in an agent's shell is the PATH's")
        return None
    return folder


def _another_ag(folder: str, own: str) -> bool:
    """Whether a folder of PYTHONPATH holds an ag other than this Python's own (`own`: its package's folder), which an
    agent's ag would import before it: a checkout of one (its `ag` or `harness_kit` package) -- not the one this
    Python's own ag is from (Galaxia's checkout, installed editable, which the daemon's PYTHONPATH names) -- or the
    modules an ag gives an agent's own Python (its ag/cli/pylib: agapps), which would come before those of this ag (ag
    puts its own last)."""
    if os.path.realpath(os.path.join(folder, "ag")) == os.path.realpath(own):
        return False
    return any(os.path.isfile(os.path.join(folder, *part)) for part in
               (("ag", "__init__.py"), ("harness_kit", "__init__.py"), ("agapps.py",)))


def agent_env(environ: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The environment an agent runs in: the platform's, less what says the platform runs inside
    a Claude Code session -- that session's own variables, and its API pointed at a hook server ag
    started, which ag refuses to hook again -- and with ag's home Galaxia's (<galaxia home>/ag: AG_HOME), and Galaxia's
    named (GALAXIA_HOME), so that `ag` and `galaxia` run in it are on the platform's home. Where Galaxia runs its own
    ag (no AG_COMMAND, and `own_ag` has one), that ag is the agent's too: first on its PATH (`ag_folder`), and nothing
    of another ag's on its PYTHONPATH (`_another_ag`), which the agent's ag would import first -- the rest of it kept,
    the daemon's own folder first (client.py's `start_daemon`: what ag's process imports of Galaxia's: the apps'
    pollers), which holds this ag itself where Galaxia is installed editable."""
    env = {k: v for k, v in (os.environ if environ is None else environ).items() if k not in PARENT_SESSION}
    url = env.get("ANTHROPIC_BASE_URL")
    if url:
        parts = urlsplit(url)
        ports = {s.get("port") for s in home.hook_servers()}
        if parts.hostname in ("127.0.0.1", "localhost") and (parts.port in ports or "/h/" in parts.path):
            env.pop("ANTHROPIC_BASE_URL")
    env["AG_HOME"] = home.HOME
    env["GALAXIA_HOME"] = home.GALAXIA
    own = None if os.environ.get("AG_COMMAND") else own_ag()
    if not own:
        return env
    held = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
    kept = [p for p in held if not _another_ag(p, own["package"])]
    if kept != held:
        if kept:
            env["PYTHONPATH"] = os.pathsep.join(kept)
        else:
            env.pop("PYTHONPATH", None)
    folder = ag_folder()
    if folder:
        rest = [p for p in env.get("PATH", "").split(os.pathsep) if p and p != folder]
        env["PATH"] = os.pathsep.join([folder, *rest])
    return env


def actor_env(s: dict, env: Dict[str, str]) -> Dict[str, str]:
    """`env` for the session `s` (a row of the table) to run in: who it is (ACTOR_VAR: the id it was started under --
    a codex session's before its thread had one, which coordination.py knows it by) and the platform that runs it."""
    return {**env, ACTOR_VAR: s.get("started_as") or s["session_id"], **({PLATFORM_VAR: PLATFORM} if PLATFORM else {})}


def entry_env(harness: str) -> Dict[str, str]:
    """The environment ag's config.toml sets for `harness` alone ([cli.harnesses.<name>] env: agy's GEMINI_API_KEY),
    {} where it sets none: what the harness lists its models with, as ag runs it."""
    try:
        import tomllib
        with open(os.path.join(home.HOME, "config.toml"), "rb") as fh:
            entry = ((tomllib.load(fh).get("cli") or {}).get("harnesses") or {}).get(harness)
    except (OSError, ValueError, AttributeError):
        return {}
    env = entry.get("env") if isinstance(entry, dict) else None
    return {str(k): os.path.expanduser(str(v)) for k, v in env.items()} if isinstance(env, dict) else {}


def picks_id(harness: Optional[str]) -> bool:
    """Whether `harness` picks its session's id itself, at its first call (harness_kit's `picks_session_id`: codex's
    thread, agy's conversation): a session started here is kept under one of ours all the same (`ag --channel`), its
    harness's own id named by that call (sessions.py's `own_id`)."""
    h = harness_kit.get(harness)
    return bool(h and h.picks_session_id)


def channel_args(s: dict) -> List[str]:
    """ag's options naming the channel the session `s` (a row) is kept in (`ag --channel`): for a harness that picks its
    session's id only at its first call (codex's thread, agy's conversation), the session's id, from that call on; none
    for one that is given its id (Claude Code's --session-id), which is the channel already."""
    return ["--channel", s["session_id"]] if picks_id(s.get("harness")) else []


def launch_group(s: dict) -> str:
    """The group the session's process starts under: its own, or, an actor on its own, the one it left (groups.py)."""
    from agent_layer.coordination import groups       # here: groups.py imports the runtime
    return groups.launch_group(s["session_id"], s["gatherer"])


def instructions(s: dict) -> Optional[str]:
    """What the session `s` (a row of the table) is told besides its harness's own instructions, on every run: its
    role's (coordination.py); None for an actor like any other."""
    if s.get("role") != COORDINATOR:
        return None
    from agent_layer.coordination import coordination  # it runs sessions: asked here, once both are loaded
    return coordination.instructions(s["gatherer"], s.get("over"), s["session_id"])


def taken_tools(given: Contributions, s: dict) -> List[ToolServer]:
    """The tool servers the session `s` (a row of the table) is given (`given`) that its harness takes, as MCP servers
    (harness_kit's `mcp_args`)."""
    h = harness_kit.get(s.get("harness") or harness_kit.DEFAULT)
    if h is None:
        return []
    return [server for server in given.tools if h.mcp_args(server.name, server.url) is not None]


def contributed_args(given: Contributions, s: dict) -> List[str]:
    """What the session `s` (a row of the table) is started with for what the application gives it (`given`), besides
    its harness's own options: each tool server as an MCP server, where its harness takes one (`mcp_args`) -- where it
    takes none, what the server says to do instead is told; as its own instructions (`instruction_args`), what it is
    told of them, unless it has instructions of its own (a role of the agent layer's: a coordinator's); and the hook it
    is given before its own file edits (EDIT), as its harness runs one (`edit_guard_args`): its command, or, given a
    url alone, the agent layer's guard asking that url (edit_guard.py). [] for a harness harness_kit has no rules
    for."""
    h = harness_kit.get(s.get("harness") or harness_kit.DEFAULT)
    if h is None:
        return []
    out: List[str] = []
    told: List[str] = []
    for server in given.tools:
        served = h.mcp_args(server.name, server.url)
        if served is None:
            told.append(server.instead)
        else:
            out += served
    told = [t for t in (*told, given.instructions) if t]
    own = bool(s.get("role")) and not str(s.get("role")).startswith("{")   # a role of its own: instructions of its own
    if told and not own:
        out += list(h.instruction_args("\n\n".join(told)) or [])
    for hook in given.hooks:
        if hook.when != EDIT:
            continue
        command = hook.command or (edit_guard.command(hook.url, h.name) if hook.url else "")
        if command:
            out += list(h.edit_guard_args(command) or [])
    return out


def trusts_folders() -> bool:
    """Whether a session's terminal starts with its folder trusted, so its harness does not first ask there whether to
    trust it (harness_kit's `trust`): the home's config.toml's `[platform] trust_folders`, true unless it says false
    (or the file cannot be read)."""
    try:
        import tomllib
        with open(os.path.join(home.HOME, "config.toml"), "rb") as fh:
            platform = tomllib.load(fh).get("platform")
    except (OSError, ValueError):
        return True
    return not (isinstance(platform, dict) and platform.get("trust_folders") is False)


def unsaid(argv: List[str], told: Optional[str]) -> List[str]:
    """`argv` as its log line has it: a role's instructions (`told`) named, not written out."""
    hidden = (told, json.dumps(told)) if told else ()                  # as given, or as codex's `-c` value has it
    return [a if not any(h in a for h in hidden) else "<the instructions of its role>" for a in argv]


def headless_command(s: dict, resume: bool, own: Callable[[dict], str], extra: Callable[[dict], List[str]]) -> List[str]:
    """ag's command line that runs the session `s` (a row) headless, as its harness says (harness_kit's
    `headless_args`): resuming it (`resume`), by the harness's own id for it (`own(s)`), with what the application
    gives it (`extra(s)`). SessionError for a harness with no headless mode."""
    h = harness_kit.get(s["harness"])
    if h is None or not h.headless:
        raise SessionError(f"{s['harness']} has no headless mode. Open it in a terminal.")
    return [*ag_command(), "--gatherer", launch_group(s), *channel_args(s), s["harness"],
            *h.headless_args(own(s), resume=resume, model=s.get("model"), permission_mode=s["permission_mode"],
                             instructions=instructions(s), extra=tuple(extra(s)))]


def terminal_command(s: dict, resume: bool, fullscreen: bool, prompt: Optional[str], typed_later: bool,
                     own: Callable[[dict], str], extra: Callable[[dict], List[str]]
                     ) -> Tuple[List[str], Dict[str, str], List[str], Optional[str], Optional[str]]:
    """What runs the session `s` (a row) in a terminal, its harness's own interactive UI, `ag --quiet ...` (ag's notes
    not on its screen): in its classic screen, or with `fullscreen` the screen its settings choose; resuming it
    (`resume`); `prompt` its first message on its command line, unless it is typed in later (`typed_later`); its folder
    trusted ahead where the config says to (`trusts_folders`). -> (argv, the environment, the part of argv that is its
    first message, what its role tells it, why its folder could not be trusted ahead). SessionError for a harness
    harness_kit does not know."""
    h = harness_kit.get(s["harness"])               # its own options: the harness's (harness_kit's `command`)
    if h is None:
        raise SessionError(f"unknown harness {s['harness']!r}")
    first = h.first_prompt(prompt) if prompt and not typed_later else []   # its first message, never read as an option
    told = instructions(s)
    screen = h.screen_env(fullscreen)            # its screen as asked, whatever the platform's own environment says
    env = {**{k: v for k, v in actor_env(s, agent_env()).items() if k not in ptys.OUTER_TERMINAL and k not in screen},
           "TERM": "xterm-256color", "COLORTERM": "truecolor", **{k: v for k, v in screen.items() if v is not None}}
    trusted, untrusted = [], None                # its folder trusted: no question first, holding back its message
    if trusts_folders():
        try:
            trusted = h.trust(s["cwd"], env)
        except (harness_kit.TrustError, OSError) as exc:
            untrusted = str(exc)
    argv = [*ag_command(), "--quiet", "--gatherer", launch_group(s), *channel_args(s),   # quiet: ag's notes not on its
            s["harness"], *trusted, *extra(s), *h.command(own(s), resume=resume, model=s.get("model"),       # screen
                                                         permission_mode=s["permission_mode"], fullscreen=fullscreen,
                                                         instructions=told, cwd=s["cwd"]), *first]
    return argv, env, first, told, untrusted
