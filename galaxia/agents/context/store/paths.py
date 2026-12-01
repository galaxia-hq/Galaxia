"""Where the context side's files are, in Galaxia's home (DESIGN.md, "Steps 16-21", 3.8: step 21's layout).

    <home>/log.db                   the log: every group's events (log_db), written by the log service, read here
                                    attached to the context side's own database
    <home>/agents/context.db        the context side's own tables: the read log, made items, preambles, the policy's
                                    (db_path: one file for every group; a group is the group of its channels -- those
                                    whose latest `group` record names it)
    <home>/groups/<group>.toml      a group's settings (group_dir: its path but the `.toml`, the settings package's)
    <home>/agents/logs/             the context side's logs: groups/<group>/server.log and worker.log (group_log_dir),
                                    the hook servers', the context model's calls (llm/)

HOME is Galaxia's home: GALAXIA_HOME, else ~/.galaxia -- read once, at import, so a background worker (which inherits
the environment) finds the same files. Callers name groups; only this module knows files.
"""

import contextlib
import os
import re
import threading

#: Galaxia's home, the context side's: its settings, its groups, its plugins, its databases.
HOME = os.path.abspath(os.path.expanduser(os.environ.get("GALAXIA_HOME") or "~/.galaxia"))

# A module attribute rather than a parameter, so a test can point it elsewhere without every call carrying a path:
# the groups' settings files' folder, the home the rest is found beside.
TRACE_DIR = os.path.join(HOME, "groups")

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


_AT = threading.RLock()                 # `at`'s blocks, one thread at a time: the paths are this module's, every thread's


@contextlib.contextmanager
def at(root: str):
    """This module's paths at the home `root` while the block runs (its attributes, as a test points them): what is read
    and written there that home's -- as GALAXIA_HOME would have pointed a process of its own at it. As they were after,
    where they named another (a process that reads several homes: a test's). One thread's block at a time, so none finds
    another's home."""
    root = os.path.abspath(os.path.expanduser(root))
    global HOME, TRACE_DIR
    with _AT:
        was = HOME, TRACE_DIR
        moved = was != (root, os.path.join(root, "groups"))
        if moved:
            HOME, TRACE_DIR = root, os.path.join(root, "groups")
        try:
            yield
        finally:
            if moved:
                HOME, TRACE_DIR = was


def home() -> str:
    """The home the groups' folder is in (a test that points TRACE_DIR elsewhere gets its files there too)."""
    return os.path.dirname(TRACE_DIR)


def group_key(gatherer_id: str) -> str:
    """The name of `gatherer_id`'s settings file: characters unsafe in a file name become `_`; an empty id maps to
    `unknown`."""
    key = _UNSAFE.sub("_", (gatherer_id or "").strip())
    return "unknown" if key in ("", ".", "..") else key


def group_dir(gatherer_id: str) -> str:
    """`gatherer_id`'s settings file, but its `.toml` (the settings package's group_file adds it)."""
    return os.path.join(TRACE_DIR, group_key(gatherer_id))


def log_db() -> str:
    """The log: every group's events."""
    return os.path.join(home(), "log.db")


def context_db() -> str:
    """The context side's own database."""
    return os.path.join(home(), "agents", "context.db")


def home_db() -> str:
    """The home's one database of events: the log."""
    return log_db()


def merged() -> bool:
    """Whether every group's work is in the home's one database: always, since step 21's home move."""
    return True


def db_path(gatherer_id: str) -> str:
    """The database the context side opens for `gatherer_id`: its own, every group's (the log attached to it)."""
    return context_db()


def log_dir() -> str:
    """The context side's logs, beside the agent layer's own (a test that points TRACE_DIR elsewhere gets its logs
    there too)."""
    return os.path.join(home(), "agents", "logs")


def group_log_dir(gatherer_id: str) -> str:
    """`gatherer_id`'s logs: server.log (what each request came to) and worker.log (its background builds)."""
    return os.path.join(log_dir(), "groups", group_key(gatherer_id))


def server_log(gatherer_id: str) -> str:
    return os.path.join(group_log_dir(gatherer_id), "server.log")


def worker_log(gatherer_id: str) -> str:
    return os.path.join(group_log_dir(gatherer_id), "worker.log")
