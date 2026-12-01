"""The doorbell, for a writer of events with no log service to write through (DESIGN.md, "Steps 16-21", 3.2): ag's
datagram (galaxia/agents/context/notify.py: its format), sent to each listener bound in the home's ag/listeners/ after a write
commits -- what the agent layer's Listener hears -- where the log service's `follow` tells of what it writes. Until
step 21, which leaves `follow` alone. Standard library only.

    ring(listeners, gatherer, what, properties, row)   one datagram to each listener there -> how many it reached
"""

import errno
import json
import os
import socket
import threading
import time
from typing import Any, Dict, Optional

VERSION = 1
_sock = None
_lock = threading.Lock()


def ring(listeners: str, gatherer: Optional[str], what: str, properties: Optional[Dict[str, Any]] = None,
         row: Optional[int] = None) -> int:
    global _sock
    try:
        names = [e.name for e in os.scandir(listeners) if e.name.endswith(".sock")]
    except OSError:
        return 0
    if not names:
        return 0
    msg = {"v": VERSION, "gatherer": gatherer, "what": what,
           "properties": {k: v for k, v in (properties or {}).items() if v is not None}, "at": time.time()}
    if row is not None:
        msg["row"] = row
    try:
        data = json.dumps(msg, default=str).encode()
        with _lock:
            if _sock is None:
                _sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                _sock.setblocking(False)
            sock = _sock
    except (OSError, TypeError, ValueError, AttributeError):
        return 0
    sent = 0
    for name in names:
        path = os.path.join(listeners, name)
        try:
            sock.sendto(data, path)
            sent += 1
        except OSError as exc:
            if exc.errno == errno.ECONNREFUSED:          # nobody bound: its listener is gone
                try:
                    os.unlink(path)
                except OSError:
                    pass
    return sent
