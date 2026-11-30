"""The home's layout, as core lays out what it adds (DESIGN.md, "Steps 16-21", 3.8): a home's run/ folder, the
supervisor's files and the context server's socket in it, the mark of a home that is a copy, and where core's processes
log. Standard library only; what the platform and the agent layer keep in the home is theirs (galaxia_home.py,
galaxia/agents/store/home.py) and stays where it is until step 21 moves the rest into run/.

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
import os
import re
import tempfile
from typing import Mapping, Optional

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
