"""A process as it is recorded: {"pid", "started"}, `started` the boot's id and the process's start in clock ticks
since boot, as /proc gives them ("<boot id>:<ticks>"), so a later process given the same pid -- another start, another
boot -- is not taken for it. Linux only (/proc): elsewhere nothing can be told (None). Standard library only.

    identity(pid)                          {"pid", "started"} of a running process, or None
    alive(pid, started, start_unreadable)  whether that same process still runs: True, False, or None

One copy for every side that records processes and asks after them: ag's store (the process of each call's read,
`_reads`), execution's claims (who holds a session open: agents.db's `claims`), the hook server (who sent a request:
peer.py), and the agent layer (whether the process that holds a session, or made its newest call, still runs).
"""

import os
from typing import Optional

PROC = "/proc"


def _boot_id() -> Optional[str]:
    try:
        with open(os.path.join(PROC, "sys", "kernel", "random", "boot_id"), encoding="ascii") as fh:
            return fh.read().strip()
    except OSError:
        return None


def _stat(pid) -> Optional[list]:
    """The fields of /proc/<pid>/stat after the command (which may hold spaces and ')'); None when it can't be read:
    no such process, no /proc, or a pid that is no number."""
    try:
        with open(os.path.join(PROC, str(int(pid)), "stat"), encoding="ascii", errors="replace") as fh:
            return fh.read().rsplit(")", 1)[-1].split()
    except (OSError, ValueError, TypeError):
        return None


def identity(pid) -> Optional[dict]:
    """{"pid", "started": "<boot id>:<start time in clock ticks since boot>"} of process `pid` (a number, or its
    digits), or None if it does not run, or that cannot be told (no /proc)."""
    fields = _stat(pid)
    boot = _boot_id()
    if fields is None or len(fields) < 20 or boot is None:
        return None
    return {"pid": int(pid), "started": f"{boot}:{fields[19]}"}      # field 22 of stat: starttime


def alive(pid, started, start_unreadable: Optional[bool] = None) -> Optional[bool]:
    """Whether the process recorded as `pid` (an int), started at `started` ("<boot id>:<ticks>"), still runs: True;
    False when no process has that pid, or a later one does (another start, another boot); None when it cannot be
    told -- nothing recorded (`pid` no int, `started` no string), or no /proc.

    `start_unreadable`: what a process with that pid whose start can't be read (no boot id, a stat too short) counts
    as. None by default: that can't be told (the agent layer's copy, store/home.py's `process_alive`, said so). False:
    not that process (ag's copy, ag_harness/store/processes.py's `alive`, and the hook server's, peer.py's, said so;
    their callers pass it)."""
    if not isinstance(pid, int) or not isinstance(started, str) or not os.path.isdir(PROC):
        return None
    fields = _stat(pid)
    if fields is None:
        return False
    boot = _boot_id()
    if boot is None or len(fields) < 20:
        return start_unreadable
    return started == f"{boot}:{fields[19]}"
