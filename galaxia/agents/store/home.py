"""Where the agent layer reads from: ag's home, as ag lays it out. It is Galaxia's: <galaxia home>/ag (HOME), in
Galaxia's own home (GALAXIA: GALAXIA_HOME, else ~/.galaxia, or the one `point_at` was given) -- never AG_HOME's nor
~/.ag, which are the user's own ag's. Every agent Galaxia starts runs ag with it as its AG_HOME:

    gatherers/<gatherer>/context.db      the gatherer's database (read-only)
    gatherers/<gatherer>/gatherer.toml   its config: the policy
    context.db                           the home's one database, once `ag home merge` made it: every gatherer's
                                         (`merged`), a gatherer then the group of its channels (placement.py's `members`)
    logs/llm/*.json                      the Gatherer's model calls, one file each
    hook_server/<port>.json              each hook server ag started: pid, port, upstream

(what Galaxia keeps itself is beside ag's home, in Galaxia's: application_layer/server/galaxia_home.py) and, of each
read, the harness's process that made the call (`_reads.pid`, `pid_started`: the boot's id and the process's start in
clock ticks, as /proc gives them), to tell whether it runs.

GALAXIA and HOME are module attributes, so a test (or `--home`) can point them elsewhere: `point_at`."""

import json
import os
import re
from typing import List, Optional

from galaxia.agents.harnesses.processes import running

ENV = "GALAXIA_HOME"                    # Galaxia's home, when it is not ~/.galaxia
DEFAULT = "~/.galaxia"
AG = "ag"                               # ag's home: this folder of Galaxia's
GALAXIA = os.path.abspath(os.path.expanduser(os.environ.get(ENV) or DEFAULT))
HOME = os.path.join(GALAXIA, AG)

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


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


def gatherers_dir() -> str:
    return os.path.join(HOME, "gatherers")


def gatherer_dir(gatherer: str) -> str:
    """The gatherer's directory: unsafe characters in its name become `_`, as ag names it."""
    key = _UNSAFE.sub("_", (gatherer or "").strip())
    return os.path.join(gatherers_dir(), "unknown" if key in ("", ".", "..") else key)


def home_db() -> str:
    """The home's one database, as ag names it (its paths.home_db)."""
    return os.path.join(HOME, "context.db")


def merged() -> bool:
    """Whether every gatherer's work is in the home's one database (ag's paths.merged)."""
    return os.path.isfile(home_db())


def db_path(gatherer: str) -> str:
    return home_db() if merged() else os.path.join(gatherer_dir(gatherer), "context.db")


def llm_log_dir() -> str:
    return os.path.join(HOME, "logs", "llm")


def alive(pid) -> bool:
    return running(pid)


def _boot_id() -> Optional[str]:
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as fh:
            return fh.read().strip()
    except OSError:
        return None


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


def process_alive(pid, started) -> Optional[bool]:
    """Whether the process ag recorded -- `pid`, started at `started` ("<boot id>:<start ticks>") --
    still runs: False when no process has that pid, or a later one does (another start, another
    boot); None when it cannot be told (nothing recorded, no /proc)."""
    if not isinstance(pid, int) or not isinstance(started, str) or not os.path.isdir("/proc"):
        return None
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as fh:
            fields = fh.read().rsplit(")", 1)[-1].split()
    except OSError:
        return False
    boot = _boot_id()
    if boot is None or len(fields) < 20:
        return None
    return started == f"{boot}:{fields[19]}"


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
        if isinstance(s, dict) and alive(s.get("pid")):
            found.append({"port": s.get("port"), "pid": s.get("pid"), "upstream": s.get("upstream")})
    return found
