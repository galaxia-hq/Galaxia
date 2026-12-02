"""The context side's change feed (DESIGN.md, "Steps 16-21", 3.4 and 3.5: agents/context.db's feed, step 21): what was
written of the context side's database -- a read logged ("read"), its counts ("counts"), a session claimed ("open"),
the policy's builds, tasks and boundary checks ("build", "tasks", "boundary", or a name of its own), a context source's
events ("events") -- and each call of the context model logged ("llm"), told to the home's context server
(run/context.sock), which tells each process that follows it (the agent service: what AgentAPI's watchers and the
home's streams wait on; galaxia/agents/knowledge/feed.py's ContextFollower). In place of ag's doorbell, a datagram to
each socket of a listeners/ folder, which it replaces.

    changed(group, what, properties, row, home)   one change told: True where the context server took it

A change says only that something was written, after it committed, never what: the follower reads that from the
databases. So one lost (the context server restarting, none running: a test's home) delays an update and never makes
one wrong; the agent service's fallback check (the files' sizes and times) covers it. Never raises, never waits long:
one short connection to a local socket, at most WAIT for it.
"""

import json
import os
import socket
import time
from typing import Any, Dict, Optional

VERSION = 1
WAIT = 0.25                     # the longest a change waits to be told


def changed(group: Optional[str], what: str, properties: Optional[Dict[str, Any]] = None, row: Optional[int] = None,
            home: Optional[str] = None) -> bool:
    try:
        from galaxia.core import home as homes
        if home is None:
            from .store import paths
            home = paths.home()
        path = homes.context_socket(home)
        if not os.path.exists(path):
            return False
        msg = {"op": "changed", "v": VERSION, "group": group, "what": what,
               "properties": {k: v for k, v in (properties or {}).items() if v is not None}, "at": time.time()}
        if row is not None:
            msg["row"] = row
        data = json.dumps(msg, ensure_ascii=False, default=str).encode("utf-8") + b"\n"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(WAIT)
            s.connect(path)
            s.sendall(data)
        return True
    except (OSError, ValueError, TypeError):
        return False
