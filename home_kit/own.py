"""The agent layer's own folder of a home, <home>/galaxia/agent_layer/ (DESIGN.md, "The end", step 13), and what was
copied into it, once, from the dashboard's places -- which actor-gatherer's dashboard, sharing the home, goes on keeping
as its own:

    agent.db             its database (store.py): the sessions it started, folders, watches, the state follower's
                         snapshot, ... -- each table declared by the module that keeps it
    gatherer_agent.md    the home's own instructions for a coordinator agent, where the reader wrote some
                         (agent_layer/coordination/coordination.py's `instructions`)
    logs/<session>.log   what each session's process printed (agent_layer/runtime/sessions.py's `log_path`)
    copied.json          the mark of what was copied in, once (below)

Galaxia's folder of the home, <home>/galaxia/, is otherwise the application's (its server's galaxia_home.py), which
never opens this one: it reaches the agent layer through AgentAPI alone (tests/test_layers.py). What both
dashboards share on purpose stays where ag keeps it: ag's own files (home.py) -- the home's one database or each
group's, its config.toml, its listeners, its hook servers and logs -- since both run the same agents' context.

What the agent layer kept before in the dashboard's places is COPIED in, once (`copy_once`): the first time the agent
layer runs on a home that is there -- as its side is built (agent_layer/api/local/side.py), in the dashboard's process
or in its daemon, before anything of it is read; `ag dashboard --out` -- each one this folder does not have yet:

    <home>/dashboard.db                  -> agent.db: its tables of the agent layer's (store.py's `copy_in`)
    <home>/dashboard/gatherer_agent.md   -> gatherer_agent.md
    <home>/logs/dashboard/<id>.log       -> logs/<id>.log, of each session agent.db has

Copied, never moved nor changed: actor-gatherer's dashboard goes on reading and writing its own
(tests/test_galaxia_home.py: its files byte for byte after Galaxia's first run and use). Then the mark, copied.json
({at, copied: [what]}), so that it is never done again, by any process: under a lock held across processes (.copying),
so a dashboard and the home's daemon starting at once copy it once, the second finding the first's mark. A read never
copies: it finds what is there. A copy that fails is said on stderr, and tried again by the next process, the mark not
written."""

import json
import os
import shutil
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from typing import Iterator, List, Optional
from urllib.request import pathname2url

from home_kit import home

GALAXIA = "galaxia"                     # Galaxia's own folder of a home (application_layer/installer/finding.py's OWN)
FOLDER = "agent_layer"                  # the agent layer's own in it
DATABASE = "agent.db"
INSTRUCTIONS = "gatherer_agent.md"
LOGS = "logs"
MARK = "copied.json"
OLD_DATABASE = "dashboard.db"           # where the agent layer kept its tables before: the dashboard's own database,
OLD = "dashboard"                       # its folder (gatherer_agent.md),
OLD_LOGS = os.path.join("logs", "dashboard")    # and its sessions' logs, in the home

_lock = threading.Lock()
_copied: set = set()                    # the homes whose copy is done (or was tried), in this process


def folder(root: Optional[str] = None) -> str:
    """The agent layer's own folder of the home `root` (None: the one it keeps to: home.HOME)."""
    return os.path.join(root or home.HOME, GALAXIA, FOLDER)


def database() -> str:
    return os.path.join(folder(), DATABASE)


def instructions_file() -> str:
    return os.path.join(folder(), INSTRUCTIONS)


def log_file(session_id: str) -> str:
    return os.path.join(folder(), LOGS, f"{session_id}.log")


# -- what was kept before, copied in once

def copy_once(root: Optional[str] = None) -> List[str]:
    """What the agent layer kept before in the home `root` (None: this one) copied into its own folder, once (module
    doc) -> what was copied now ([]: nothing, or done before). Nothing while there is no home: nothing of anyone's is
    there to copy."""
    root = root or home.HOME
    with _lock:
        if root in _copied or not os.path.isdir(root):
            return []
        own = folder(root)
        if os.path.exists(os.path.join(own, MARK)):
            _copied.add(root)
            return []
        try:
            os.makedirs(own, exist_ok=True)
            with _held(os.path.join(own, ".copying")):           # another process's copy waited for, not repeated
                if os.path.exists(os.path.join(own, MARK)):
                    _copied.add(root)
                    return []
                copied = _copy(root, own)
                _write(os.path.join(own, MARK), {"at": time.time(), "copied": copied})
        except Exception as exc:  # noqa: BLE001 - the agent layer runs on: said, and tried again by the next process
            print(f"agent layer: what the dashboard kept in {root} was not copied into {own}: {exc}", file=sys.stderr,
                  flush=True)
            copied = []
        _copied.add(root)
        return copied


def _copy(root: str, own: str) -> List[str]:
    """Each of what was kept before that `own` does not have, copied there -> what was."""
    from home_kit import store                            # (store.py asks this module where its database is)
    db = os.path.join(own, DATABASE)
    copied = [f"{OLD_DATABASE}: {t}" for t in store.copy_in(os.path.join(root, OLD_DATABASE), db)]
    src, dst = os.path.join(root, OLD, INSTRUCTIONS), os.path.join(own, INSTRUCTIONS)
    if os.path.isfile(src) and not os.path.exists(dst):
        _copy_file(src, dst)
        copied.append(f"{OLD}/{INSTRUCTIONS}")
    logs = 0
    for sid in _sessions(db):
        src, dst = os.path.join(root, OLD_LOGS, f"{sid}.log"), os.path.join(own, LOGS, f"{sid}.log")
        if os.path.isfile(src) and not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            _copy_file(src, dst)
            logs += 1
    if logs:
        copied.append(f"{OLD_LOGS}/: {logs} sessions' logs")
    return copied


def _sessions(db: str) -> List[str]:
    """The ids of the sessions the database `db` has (its `sessions`), each a log's name: [] for none."""
    if not os.path.isfile(db):
        return []
    conn = sqlite3.connect(f"file:{pathname2url(db)}?mode=ro", uri=True)
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sessions'").fetchone() is None:
            return []
        ids = [r[0] for r in conn.execute("SELECT session_id FROM sessions")]
    finally:
        conn.close()
    return [i for i in ids if isinstance(i, str) and i and os.path.basename(i) == i and not i.startswith(".")]


def _copy_file(src: str, dst: str) -> None:
    """`src` copied to `dst`, put in place whole."""
    tmp = f"{dst}.{os.getpid()}.tmp"
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


@contextmanager
def _held(path: str) -> Iterator[None]:
    """`path` locked for this process (flock), where the system has it."""
    try:
        import fcntl
    except ImportError:                                   # (Windows: one process at a time is the caller's)
        yield
        return
    with open(path, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _write(path: str, value) -> None:
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(value, fh, indent=1)
    os.replace(tmp, path)
