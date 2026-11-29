"""The agent layer's own asks of the home's context server (server.py), synchronous: one request on a connection of
its own, its answer waited for. Only where the context server is this process's -- the agent service started it
through the supervisor, and named its socket (server.py's ENV, `ensure`) -- else None, and the caller does as before.

    ask(request, timeout)  its answer; None: no context server here; ContextUnreachable: it did not answer
"""

import json
import os
import socket
from typing import Any, Dict, Optional

from .server import ENV


class ContextUnreachable(OSError):
    """The context server named did not answer: what went wrong."""


def ask(request: Dict[str, Any], timeout: float = 60.0) -> Optional[Dict[str, Any]]:
    path = os.environ.get(ENV)
    if not path:
        return None
    line = json.dumps(dict(request, id=1), ensure_ascii=False).encode("utf-8") + b"\n"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall(line)
            got = b""
            while not got.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                got += chunk
    except OSError as exc:
        raise ContextUnreachable(f"the context server at {path}: {exc}") from None
    try:
        answer = json.loads(got)
    except ValueError:
        raise ContextUnreachable(f"the context server at {path} answered no JSON") from None
    answer.pop("id", None)
    return answer
