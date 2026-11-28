"""How an agent is launched (DESIGN.md, "The agent layer": the runtime): the command that runs it through ag, the
environment it runs in, and what the application contributes to it (agent_layer/api/contributions.py), as its harness
takes each (harness_kit). Each session a row of the runtime's table (sessions.py).

    ag_command()                         how ag is run: AG_COMMAND, else `ag` on the PATH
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

ag is run as a command, never imported.
"""

import json
import os
import shlex
import shutil
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

import harness_kit

from agent_layer.api import environment
from agent_layer.api.contributions import EDIT
from agent_layer.api.types import COORDINATOR, Contributions, ToolServer
from agent_layer.runtime import edit_guard
from agent_layer.runtime.errors import SessionError
from home_kit import home, ptys

#: What tells a command an actor runs which actor runs it, and which dashboard delivers its messages (coordination.py,
#: `ag actors`): set in every session the dashboard starts (`actor_env`), as each harness also says (its own session's
#: variable: Claude Code's CLAUDE_CODE_SESSION_ID, codex's CODEX_THREAD_ID). Named in agent_layer/api/environment.py,
#: for the application to leave out of a process it starts from an agent's shell.
ACTOR_VAR, DASHBOARD_VAR = environment.ACTOR_VAR, environment.DASHBOARD_VAR
DASHBOARD: Optional[str] = None                # this dashboard's address, as its server set it (lifecycle.py's `serve_at`)
# What says the dashboard itself runs inside a harness's session (harness_kit's `session_env`); its agents are sessions
# of their own.
PARENT_SESSION = tuple(sorted({v for h in harness_kit.HARNESSES.values() for v in h.session_env}))


def ag_command() -> List[str]:
    """How ag is run: AG_COMMAND (split as a shell would), else `ag` on the PATH."""
    given = os.environ.get("AG_COMMAND")
    if given:
        return shlex.split(given)
    found = shutil.which("ag")
    if not found:
        raise SessionError("no `ag` on the PATH to run the agent with (set AG_COMMAND)")
    return [found]


def agent_env(environ: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The environment an agent runs in: the dashboard's, less what says the dashboard runs inside
    a Claude Code session -- that session's own variables, and its API pointed at a hook server ag
    started, which ag refuses to hook again -- and with ag's home Galaxia's (<galaxia home>/ag: AG_HOME), and Galaxia's
    named (GALAXIA_HOME), so that `ag` and `galaxia` run in it are on the platform's home."""
    env = {k: v for k, v in (os.environ if environ is None else environ).items() if k not in PARENT_SESSION}
    url = env.get("ANTHROPIC_BASE_URL")
    if url:
        parts = urlsplit(url)
        ports = {s.get("port") for s in home.hook_servers()}
        if parts.hostname in ("127.0.0.1", "localhost") and (parts.port in ports or "/h/" in parts.path):
            env.pop("ANTHROPIC_BASE_URL")
    env["AG_HOME"] = home.HOME
    env["GALAXIA_HOME"] = home.GALAXIA
    return env


def actor_env(s: dict, env: Dict[str, str]) -> Dict[str, str]:
    """`env` for the session `s` (a row of the table) to run in: who it is (ACTOR_VAR: the id it was started under --
    a codex session's before its thread had one, which coordination.py knows it by) and the dashboard that runs it."""
    return {**env, ACTOR_VAR: s.get("started_as") or s["session_id"], **({DASHBOARD_VAR: DASHBOARD} if DASHBOARD else {})}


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
    trust it (harness_kit's `trust`): the home's config.toml's `[dashboard] trust_folders`, true unless it says false
    (or the file cannot be read)."""
    try:
        import tomllib
        with open(os.path.join(home.HOME, "config.toml"), "rb") as fh:
            dashboard = tomllib.load(fh).get("dashboard")
    except (OSError, ValueError):
        return True
    return not (isinstance(dashboard, dict) and dashboard.get("trust_folders") is False)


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
    screen = h.screen_env(fullscreen)            # its screen as asked, whatever the dashboard's own environment says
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
