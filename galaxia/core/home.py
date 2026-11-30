"""The home's layout, as core lays out what it adds (DESIGN.md, "Steps 16-21", 3.8): a home's run/ folder, the
supervisor's files and the context server's socket in it, the mark of a home that is a copy, and where core's processes
log -- and, below, where the agent layer reads and keeps what it does in the home (its own folder, agent_layer/; ag's,
ag/: step 20c moved them here). Standard library only, and galaxia.utils.processes; what the platform keeps in the home
is its own (galaxia_home.py), until step 21 moves the rest into run/.

    run(home)               <home>/run, made 0700: what a running home has (sockets, pid and lock files, tokens)
    supervisor_socket(home) the supervisor's socket: run/supervisor.sock, or a temporary file where that is too long
    supervisor_token(home)  the owner's token, run/supervisor.token (the `galaxia` command's)
    supervisor_pid(home)    run/supervisor.pid
    context_socket(home)    the context server's socket: run/context.sock, or a temporary file where too long
    log_socket(home)        the log service's socket: run/log.sock, or a temporary file where too long
    source_socket(home, n), source_record(home, n), source_records(home)
                            a context source's socket, and what its host says of it while it runs (step 20)
    log_db(home, group)     the database a group's events are in until step 21's log.db: the home's one (ag/context.db)
                            once it has one, else the group's own (ag/gatherers/<group>/context.db), as ag lays them out
    is_copy(home)           whether the home is marked as a copy of another (COPY_MARK): no real harness starts there
    galaxia_home(env)       Galaxia's home as a process's environment names it: GALAXIA_HOME, else the folder that holds
                            AG_HOME (ag's home is Galaxia's ag/), else ~/.galaxia
    logs(home)              <home>/logs: the supervisor's and its processes' logs
"""

import hashlib
import json
import os
import re
import tempfile
from typing import List, Mapping, Optional

from galaxia.utils.processes import running

RUN = "run"
SUPERVISOR_SOCKET, SUPERVISOR_PID, SUPERVISOR_TOKEN = "supervisor.sock", "supervisor.pid", "supervisor.token"
CONTEXT_SOCKET = "context.sock"
LOG_SOCKET, LOG_LOCK = "log.sock", "log.lock"
COPY_MARK = "copy.json"            # a home marked as a copy (DESIGN.md: the copied-home switch); the supervisor's too
SOCKET_MAX = 104                   # sun_path's size on macOS (Linux: 108), its NUL among them


def run(home: str, make: bool = False) -> str:
    path = os.path.join(home, RUN)
    if make:
        os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _socket(home: str, name: str, short: str) -> str:
    """run/<name> in the home, or -- where that path is too long for a socket -- a file in the temporary folder named
    by a hash of the home's real path (the supervisor's `socket_path` computes the same for its own)."""
    sock, real = os.path.join(home, RUN, name), os.path.realpath(home)
    if len(os.fsencode(os.path.join(real, RUN, name))) >= SOCKET_MAX:
        key = hashlib.sha256(os.fsencode(real)).hexdigest()[:16]
        return os.path.join(tempfile.gettempdir(), f"galaxia-{key}-{short}.sock")
    if len(os.fsencode(sock)) >= SOCKET_MAX:
        return os.path.join(real, RUN, name)
    return sock


def supervisor_socket(home: str) -> str:
    return _socket(home, SUPERVISOR_SOCKET, "supervisor")


def supervisor_token(home: str) -> str:
    return os.path.join(home, RUN, SUPERVISOR_TOKEN)


def supervisor_pid(home: str) -> str:
    return os.path.join(home, RUN, SUPERVISOR_PID)


def context_socket(home: str) -> str:
    return _socket(home, CONTEXT_SOCKET, "context")


def log_socket(home: str) -> str:
    return _socket(home, LOG_SOCKET, "log")


def log_lock(home: str) -> str:
    return os.path.join(home, RUN, LOG_LOCK)


def source_socket(home: str, name: str) -> str:
    """Context source `name`'s socket (step 20): run/source-<name>.sock, or a temporary file where too long."""
    return _socket(home, f"source-{name}.sock", f"source-{name}")


def source_record(home: str, name: str) -> str:
    """What its host says of context source `name` while it runs (run/source-<name>.json, 0600): its socket, its
    token, whether it is off."""
    return os.path.join(home, RUN, f"source-{name}.json")


def source_records(home: str) -> list:
    """Every context source's record in run/ (their paths)."""
    folder = os.path.join(home, RUN)
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return sorted(os.path.join(folder, n) for n in names if n.startswith("source-") and n.endswith(".json"))


_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


def log_db(home: str, group: str) -> str:
    """The database `group`'s events are in, as ag lays the home out until step 21 makes it log.db: the home's one
    database, `ag/context.db`, once there is one (every group's), else the group's own, `ag/gatherers/<key>/context.db`
    (its name with what a file name can't hold as `_`; none: "unknown")."""
    ag = os.path.join(home, "ag")
    one = os.path.join(ag, "context.db")
    if os.path.isfile(one):
        return one
    key = _UNSAFE.sub("_", (group or "").strip())
    return os.path.join(ag, "gatherers", "unknown" if key in ("", ".", "..") else key, "context.db")


def is_copy(home: Optional[str]) -> bool:
    return bool(home) and os.path.exists(os.path.join(home, COPY_MARK))


def galaxia_home(env: Optional[Mapping[str, str]] = None) -> str:
    env = os.environ if env is None else env
    if env.get("GALAXIA_HOME"):
        return os.path.abspath(os.path.expanduser(env["GALAXIA_HOME"]))
    if env.get("AG_HOME"):
        return os.path.dirname(os.path.abspath(os.path.expanduser(env["AG_HOME"])))
    return os.path.abspath(os.path.expanduser("~/.galaxia"))


def logs(home: str) -> str:
    return os.path.join(home, "logs")


# ---------------------------------------------------------------- the agent layer's, in the home (were its store's
# home.py and own.py: step 20c)
#
# Where the agent layer reads from: ag's home, as ag lays it out. It is Galaxia's: <galaxia home>/ag (HOME), in
# Galaxia's own home (GALAXIA: GALAXIA_HOME, else ~/.galaxia, or the one `point_at` was given) -- never AG_HOME's nor
# ~/.ag, which are the user's own ag's. Every agent Galaxia starts runs ag with it as its AG_HOME:
#
#     gatherers/<group>/context.db      the group's database (read-only)
#     gatherers/<group>/gatherer.toml   its config: the policy
#     context.db                           the home's one database, once `ag home merge` made it: every group's
#                                          (`merged`), a gatherer then the group of its channels (placement.py's `members`)
#     logs/llm/*.json                      the context model calls, one file each
#     hook_server/<port>.json              each hook server ag started: pid, port, upstream
#
# (what Galaxia keeps itself is beside ag's home, in Galaxia's: application_layer/server/galaxia_home.py) and, of each
# read, the harness's process that made the call (`_reads.pid`, `pid_started`: the boot's id and the process's start in
# clock ticks, as /proc gives them), which galaxia/utils/processes/recorded.py's `alive` tells still runs or not.
#
# GALAXIA and HOME are module attributes, so a test (or `--home`) can point them elsewhere: `point_at`.



ENV = "GALAXIA_HOME"                    # Galaxia's home, when it is not ~/.galaxia
DEFAULT = "~/.galaxia"
AG = "ag"                               # ag's home: this folder of Galaxia's
GALAXIA = os.path.abspath(os.path.expanduser(os.environ.get(ENV) or DEFAULT))
HOME = os.path.join(GALAXIA, AG)


def point_at(galaxia: str) -> str:
    """Galaxia's home `galaxia` kept to from now on in this process, and so ag's in it -> the Galaxia home before."""
    global GALAXIA, HOME
    before = GALAXIA
    GALAXIA = os.path.abspath(os.path.expanduser(galaxia))
    HOME = os.path.join(GALAXIA, AG)
    return before


def galaxia() -> str:
    """Galaxia's home, as the one ag's home (HOME) is in: what the log's writer is given (a test may point HOME alone
    elsewhere)."""
    return os.path.dirname(HOME)


def groups_dir() -> str:
    return os.path.join(HOME, "gatherers")


def group_dir(group: str) -> str:
    """The gatherer's directory: unsafe characters in its name become `_`, as ag names it."""
    key = _UNSAFE.sub("_", (group or "").strip())
    return os.path.join(groups_dir(), "unknown" if key in ("", ".", "..") else key)


def home_db() -> str:
    """The home's one database, as ag names it (its paths.home_db)."""
    return os.path.join(HOME, "context.db")


def merged() -> bool:
    """Whether every gatherer's work is in the home's one database (ag's paths.merged)."""
    return os.path.isfile(home_db())


def db_path(group: str) -> str:
    return home_db() if merged() else os.path.join(group_dir(group), "context.db")


def llm_log_dir() -> str:
    return os.path.join(HOME, "logs", "llm")


def runs_under(pid, root) -> bool:
    """Whether process `pid` is `root` or runs under it (Linux's /proc): a harness whose command is a
    wrapper -- codex's `codex` starts the real codex as its child -- makes its calls from below the
    process the platform started. False when either is not known, or it cannot be told."""
    if not isinstance(pid, int) or not isinstance(root, int):
        return False
    for _ in range(16):
        if pid == root:
            return True
        try:
            with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as fh:
                pid = int(fh.read().rsplit(")", 1)[1].split()[1])     # its parent
        except (OSError, ValueError, IndexError):
            return False
        if pid <= 1:
            return False
    return False


def hook_servers() -> List[dict]:
    """The hook servers ag started that are still running: {port, pid, upstream}. Their records
    are only read: a dead one's is left for ag to remove."""
    d = os.path.join(HOME, "hook_server")
    found = []
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), encoding="utf-8") as fh:
                s = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(s, dict) and running(s.get("pid")):
            found.append({"port": s.get("port"), "pid": s.get("pid"), "upstream": s.get("upstream")})
    return found


# ---- the agent layer's own folder
#
# The agent layer's own folder of Galaxia's home, <galaxia home>/agent_layer/ (DESIGN.md, "The end", step 13):
#
#     agent.db             its database (the store's db.py): the sessions it started, folders, watches, the state follower's
#                          snapshot, ... -- each table declared by the module that keeps it
#     gatherer_agent.md    the home's own instructions for a coordinator agent, where the reader wrote some
#                          (galaxia/agents/coordination/scopes.py's `instructions`)
#     logs/<session>.log   what each session's process printed (galaxia/agents/runtime/sessions.py's `log_path`)
#     bin/ag               ag as the agent layer runs it, first on each agent's PATH (galaxia/agents/runtime/launch.py's
#                          `ag_folder`)
#
# The rest of Galaxia's home is the application's (its server's galaxia_home.py), which never opens this folder: it
# reaches the agent layer through AgentAPI alone (tests/test_layers.py) -- and ag's, <galaxia home>/ag/ (above), whose
# files the agent layer reads and ag writes.

AGENT_FOLDER = "agent_layer"            # the agent layer's own folder of Galaxia's home
AGENT_DATABASE = "agent.db"
COORDINATOR_INSTRUCTIONS = "gatherer_agent.md"
AGENT_LOGS = "logs"
AGENT_BIN = "bin"


def agent_folder(root: Optional[str] = None) -> str:
    """The agent layer's own folder of Galaxia's home `root` (None: the one it keeps to: GALAXIA)."""
    return os.path.join(root or GALAXIA, AGENT_FOLDER)


def agent_database() -> str:
    return os.path.join(agent_folder(), AGENT_DATABASE)


def coordinator_instructions_file() -> str:
    return os.path.join(agent_folder(), COORDINATOR_INSTRUCTIONS)


def agent_log_file(session_id: str) -> str:
    return os.path.join(agent_folder(), AGENT_LOGS, f"{session_id}.log")


def agent_bin_folder() -> str:
    return os.path.join(agent_folder(), AGENT_BIN)
