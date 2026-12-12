"""Authorize cross-instance launches using the data server's current replica scope."""

import hashlib
import os
import socket
import tempfile
from typing import Any, Dict, Optional

from galaxia.core.db import changes, scope
from galaxia.core.link import channels
from galaxia.utils import rpc
from galaxia.utils.rpc.interface import compatible

AUTH_VERSION = "1.2"
GROUP_KEYS = {
    "agents.create": "gatherer",
    "agents.stageImages": "gatherer",
    "apps.open": "gatherer",
    "apps.start": "group",
}
PREFIX = "gx-route-"


def _mark(instance: str, local: bool) -> str:
    return ("here-" if local else "copy-") + hashlib.sha256(instance.encode()).hexdigest()[:32]


def connect(path: str, instance: str, *, local: bool = False) -> tuple[socket.socket, bool]:
    """Bind a source address on the server machine. A forwarded client cannot choose this address."""
    with tempfile.TemporaryDirectory(prefix=PREFIX, dir="/tmp") as folder:
        return channels.connect({"path": path}, source=os.path.join(folder, _mark(instance, local)))


def binding(sock: socket.socket, instance: str) -> Optional[str]:
    """The local link or configured replica, from the kernel rather than the request body."""
    try:
        address = sock.getpeername()
    except OSError:
        return None
    folder, name = os.path.split(address)
    if os.path.dirname(folder) != "/tmp" or not os.path.basename(folder).startswith(PREFIX):
        return None
    if name == _mark(instance, True):
        return "local"
    if name == _mark(instance, False):
        return "copy"
    # Legacy routes can use an unverified logical name. A launch needs a matching binding.
    return None


def group_key(op: str, args: Any) -> Optional[str]:
    if op != "platform" or not isinstance(args, dict):
        return None
    operation = args.get("op")
    return GROUP_KEYS.get(operation) if isinstance(operation, str) else None


def require_server(op: str, args: Any, version: str) -> None:
    if group_key(op, args) is not None and not compatible(version, AUTH_VERSION):
        raise rpc.Unavailable("Update the data server before launching on another Galaxia client.")


def allows(copies: Dict[str, Dict[str, Any]], instance: str, bound: Optional[str], group: str, alone: bool) -> bool:
    replica = copies.get(instance)
    if bound == "local":
        return replica is None
    if bound != "copy" or replica is None:
        return False
    groups = scope.scope_of(replica)
    return groups is None or (not alone and group in groups)


def authorize(folder: Optional[str], sender: rpc.Link, receiver: rpc.Link, key: str, args: Any) -> None:
    body = args.get("args")
    group = body.get(key) if isinstance(body, dict) else None
    if not isinstance(group, str) or not group.strip():
        raise rpc.Error("Choose a group for this launch.", kind="launch_forbidden")
    try:
        copies = changes.copies(folder) if folder else None
    except ValueError:
        copies = None
    if copies is None:
        raise rpc.Error("The data server could not verify launch permissions.", kind="launch_forbidden")
    for link in (sender, receiver):
        if not allows(copies, link.data["instance"], link.data.get("launch_binding"), group.strip(),
                      bool(body.get("alone"))):
            raise rpc.Error("Choose a group shared with both Galaxia clients.", kind="launch_forbidden")
