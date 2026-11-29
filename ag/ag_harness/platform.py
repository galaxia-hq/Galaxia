"""The platform serving a home, as it names itself there: a program that runs ag's agents on the home and answers them
-- `ag actors`, `ag apps`, `ag tasks`, `ag groups` and agapps are its clients -- writes the home's PLATFORM file as it
starts and removes it as it stops, so that those commands find it outside an agent (in one, AG_PLATFORM says where),
and `ag home merge` does not change the home under it. ag writes none itself, and knows nothing of the platform but
this file:

    <home>/platform.json    {url, pid, started}: where it listens (http://HOST:PORT); its process; when that process
                            started (seconds since the epoch, as `ps` tells it; null where it can't), so that a file left
                            behind by one that ended -- its pid since another process's -- names none

    path(home)              the file (`home`: AG_HOME's, else ~/.ag, read now)
    serving(url, home)      this process named the platform serving `home`, until it exits -> the file
    stopped(url, home)      the file removed, if it names this process at `url`
    named(home)             what the file says, {url, pid, started}; None for none, or one that can't be read
    running(home)           the same, while its process runs; else None

Standard library only, but for ag's own ways of telling whether a process runs and when it started (harness_kit's
`running`, migrate's `_process`)."""

import atexit
import json
import os
from typing import Optional

PLATFORM = "platform.json"      # (ag/cli/config.py's `platform_file` and agapps read it by this name: the commands
                                # import nothing of the harness's side)
SAME_START = 2.0                # seconds two readings of a process's start may differ by (ps gives whole seconds)


def _home(home: Optional[str]) -> str:
    return os.path.abspath(os.path.expanduser(home or os.environ.get("AG_HOME") or "~/.ag"))


def path(home: Optional[str] = None) -> str:
    return os.path.join(_home(home), PLATFORM)


def serving(url: str, home: Optional[str] = None) -> str:
    """This process named the platform serving `home` at `url` (module doc), the file removed as it exits -> its path."""
    from .store.migrate import _process
    found = _process(os.getpid())
    where = path(home)
    os.makedirs(os.path.dirname(where), exist_ok=True)
    tmp = f"{where}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"url": url.rstrip("/"), "pid": os.getpid(), "started": found[0] if found else None}, fh)
    os.replace(tmp, where)
    atexit.register(stopped, url, home)
    return where


def stopped(url: str, home: Optional[str] = None) -> None:
    """The file removed, if it still names this process at `url`: not another's since."""
    said = named(home)
    if said and said.get("pid") == os.getpid() and said.get("url") == url.rstrip("/"):
        try:
            os.remove(path(home))
        except OSError:
            pass


def named(home: Optional[str] = None) -> Optional[dict]:
    """What the home's file says: {url, pid, started}; None when there is none, or it can't be read."""
    try:
        with open(path(home), encoding="utf-8") as fh:
            said = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(said, dict) or not isinstance(said.get("url"), str):
        return None
    return said


def running(home: Optional[str] = None) -> Optional[dict]:
    """What the file says, while the process it names runs -- the one that started when it says; else None."""
    said = named(home)
    if said is None:
        return None
    from galaxia.agents.harnesses.processes import running as alive
    pid = said.get("pid")
    if not isinstance(pid, int) or pid <= 0 or not alive(pid):
        return None
    started = said.get("started")
    if isinstance(started, (int, float)):
        from .store.migrate import _process
        found = _process(pid)
        if found is None or abs(found[0] - started) > SAME_START:
            return None
    return said
