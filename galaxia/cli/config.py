"""ag's own settings: the [cli] section of the home's config.toml -- how each
harness is launched.

    [cli]                   ag's own: the group runs file into
    [harnesses.<name>]  each harness ag can run: its settings, over its
                            class's defaults (a built-in harness's class found by
                            its name, galaxia/agents/harnesses/<harness>/; a harness of
                            your own named by `class`: galaxia/agents/harnesses/launching.py)

The rest of the file -- [policies], [pollers] -- is the context manager's,
which ignores [cli]. When the file is new, the context manager's home makes it
(`python -m galaxia.agents.context.home path`: ag imports nothing of it); when it has
no [cli], ag adds one with every default written out -- and the harnesses
Galaxia has, each with its class's defaults. A missing key (or a missing file,
when the home cannot be written) is the default. The file is read, parsed and
written by the agent layer's settings alone (galaxia/agents/context/settings/).
"""

import os
import subprocess
import sys
from typing import Any, Dict

from galaxia.agents.context.settings import agents as agent_settings
from galaxia.agents.context.settings import files as settings_files
from galaxia.agents.model.settings import DEFAULT_DETACH_KEY

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # the directory that holds ag/

HEADER = '''
# ================================================================ start and harnesses
# How Galaxia starts each harness: added with the defaults written out; edit freely.

# The group `galaxia <harness>` starts an agent in ("." for one of its own); `galaxia <harness> --group NAME`
# (or `--group .`) overrides it for one start. The key that detaches your terminal from the agent it is attached to
# (`galaxia <harness>`, `galaxia attach`; the agent goes on): "ctrl-\\\\" (Ctrl-\\, the default), or "none" (every key
# goes to the agent; closing the terminal detaches).
[start]
group = "default"
# detach_key = "ctrl-\\\\"
'''

#: The group a run files into when neither --gatherer nor [cli] group names one
#: ("" names none: a config.toml written before there was a default says so).
DEFAULT_GROUP = "default"
#: ag's own defaults; a harness's settings default to its class's `defaults`.
DEFAULTS: Dict[str, Any] = {"gatherer": DEFAULT_GROUP, "detach_key": DEFAULT_DETACH_KEY}
#: What [harnesses] says above the harnesses, as ag writes them.
HARNESSES_HEADER = """
# The harnesses Galaxia can run: each section a harness's settings, over its class's
# defaults (a built-in harness's class is found by its name). A harness of your
# own is a section naming its class, `class = "file.py:Class"` (a Harness
# subclass, the file relative to this folder), and its settings. Before a run Galaxia
# checks that the event types the harness's adaptor outputs are all among the
# group's policy's, and refuses to run otherwise.
"""


#: The environment variables ag and every harness read: (name, "", default, what it does). A
#: harness's own are its launcher's `environment`. The docs' tables are made from both.
ENVIRONMENT = (
    ("GALAXIA_HOME", "", "~/.galaxia", "The home directory: settings, groups, logs."),
    ("GALAXIA_PYTHON", "", "python3", "The Python that runs the context code's commands. The Claude Code and Codex "
                                 "proxies default to the Python they run in."),
    ("GALAXIA_LLM_MODEL", "", "[context.model] model", "The context model: the LLM the policies call."),
    ("GALAXIA_LLM_URL", "", "[context.model] api_base", "Where the context model's LiteLLM calls go."),
    ("GALAXIA_LLM_KEY", "", "the variable key_env names", "The API key for those calls."),
    ("GALAXIA_GROUP", "", "", "The group, for the Pi extension and the OpenCode plugin when run without "
                            "`galaxia`. Ignored under `galaxia`: use `--group`."),
    ("GALAXIA_ADAPTOR", "", "set by Galaxia", "The adaptor the Pi extension or OpenCode plugin loads, as "
                                    "`\"path.ts:Export\"`."),
    ("GALAXIA_JOB", "", "set by the worker", "The job a worker runs (gatherer, job, id, properties), as JSON: each "
                                        "of its model calls' logs names it, for a platform to show."),
    ("GALAXIA_AGENT", "", "set by the platform", "The actor `galaxia actors` asks as, where its harness does not say "
                                             "(CLAUDE_CODE_SESSION_ID, CODEX_THREAD_ID)."),
    ("GALAXIA_PLATFORM", "", "set by the platform", "The platform `galaxia actors`, `galaxia apps`, `galaxia tasks` and `galaxia groups` "
                                                "ask: the one that runs the actor, else the one serving the home "
                                                "(<home>/run/address.json)."),
    ("GALAXIA_AGENT_API", "", "socket", "How the platform reaches the agent layer: socket (the agent service's), "
                                        "in-process or loopback (tests)."),
    ("GALAXIA_HOOK_RECORD", "", "set by the supervisor", "Where a supervised hook server writes its pid as it "
                                                         "starts."),
    ("GALAXIA_APPS_PATH", "", "", "Folders of apps (os.pathsep apart) found besides those installed: an app being "
                                  "written."),
    ("GALAXIA_FIRST_PARTY_APPS", "", "", "A folder whose apps count as first party (tests)."),
    ("GALAXIA_LOG_SOCKET", "", "set by the supervisor", "The home's log service, which writes the log."),
    ("GALAXIA_CONTEXT_SOCKET", "", "set by the agent service", "The home's context service."),
    ("GALAXIA_HOME_INDEX_CHECK", "", "", "1: every answer of the home's index compared with the database's (tests)."),
    ("GALAXIA_STUB_HARNESS", "", "", "Set: the stub stands in for every harness (tests, test homes); nothing real "
                                     "runs."),
    ("GALAXIA_STUB_LOG", "", "", "Where the stub harness writes what it was given (GALAXIA_STUB_HARNESS: tests)."),
    ("GALAXIA_STUB_DELAY", "", "0", "Seconds the stub harness waits as it ends a turn."),
)


#: The settings' one error (galaxia/agents/context/settings/errors.py).
ConfigError = agent_settings.ConfigError


def template() -> str:
    """The [cli] section as ag writes it: its own, then each harness Galaxia has, its class's defaults written out."""
    from galaxia.agents import harnesses
    from galaxia.agents.harnesses.launching import template_section
    return HEADER + HARNESSES_HEADER + "".join("\n" + template_section(h) for h in harnesses.HARNESSES.values())


def home() -> str:
    """The context manager's home: GALAXIA_HOME, or ~/.galaxia."""
    return os.path.abspath(os.path.expanduser(os.environ.get("GALAXIA_HOME") or "~/.galaxia"))


def platform_file() -> str:
    """Where the platform serving the home names itself: <home>/run/address.json (galaxia/core/home.py's
    `address_file`), for `galaxia actors`, `apps`, `tasks` and `groups` outside an agent."""
    return os.path.join(home(), "run", "address.json")


def path() -> str:
    return settings_files.config_file(home())


def ensure() -> str:
    """config.toml, made by the context manager's home if there is none, with
    a [cli] section added if it has none; its path."""
    p = path()
    if not settings_files.exists(p):
        env = {**os.environ, "GALAXIA_HOME": home(),
               "PYTHONPATH": os.pathsep.join(x for x in (REPO, os.environ.get("PYTHONPATH")) if x)}
        subprocess.run([os.environ.get("GALAXIA_PYTHON") or sys.executable, "-m", "galaxia.agents.context.home", "path"],
                       cwd=REPO, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # this clone's
    if not agent_settings.cli_written(p):
        try:
            settings_files.append(p, template())
        except OSError:
            pass
    return p


#: ag's own commands: no harness may be named one. `gatherers`, `show` and `new`
#: are the home's (`ag home <them>`), given at the top for short.
HOME_SHORTCUTS = ("gatherers", "show", "new", "model")
RESERVED = ("help", "home", "config", "status", "stop", "actors", "apps", "tasks", "groups") + HOME_SHORTCUTS


def load() -> Dict[str, Any]:
    """The settings: {"defaults": [start]'s own (its group as "gatherer", its detach_key), "harnesses": {name: its
    entry}}.

    Raises:
        ConfigError: the file is malformed, names a harness after one of
            ag's own commands (RESERVED), or names a harness's launcher or
            adaptor (launching.py's `check_entry`: its class's, since step 17).
    """
    p = ensure()
    start, harnesses = agent_settings.cli(p)     # ConfigError: not TOML, [cli] not a table, its harnesses not tables
    taken = sorted(set(harnesses) & set(RESERVED))
    if taken:
        raise ConfigError(f"{p}: [harnesses.{taken[0]}]: {', '.join(taken)} is a galaxia command "
                          f"({', '.join(RESERVED)}); name the harness otherwise")
    from galaxia.agents.harnesses.launching import LaunchError, check_entry
    for name, section in harnesses.items():
        try:
            check_entry(name, section.as_dict(), p)  # a launcher or adaptor named, as before step 17: refused here
        except LaunchError as exc:
            raise ConfigError(str(exc)) from None
    return {"defaults": {**DEFAULTS, "gatherer": start.group, "detach_key": start.detach_key},
            "harnesses": {name: section.as_dict() for name, section in harnesses.items()}}
