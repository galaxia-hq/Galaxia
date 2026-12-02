"""What a layer declares of the processes it runs (DESIGN.md, "Step 22", "How it runs"): a Service, a Pool and a Job,
as data -- running.py starts them through the supervisor, from one place. Standard library and galaxia.core alone.

    Service(name, run, socket, needs, restart, stop_wait, log, labels, pool, args, env, start_wait, stop_order, client)
                 a long-running process serving `socket` (python -P -m <run> --home H --socket S): its name in the
                 supervisor; what must answer before it starts (`needs`, other services' names); its restart rule and
                 its stop's grace; its log, in the home's logs/; `pool`: run as a pool's front and workers
    Pool(workers, key, idle, front)
                 `workers` processes of the service's `run`, behind a front on its socket (front.py): a request goes
                 to the worker its header's `key` field is held by, else the least busy, and the key stays there while
                 it is active (`idle` seconds after its last answer); `front`, the module run as the front (a service's
                 own front, made of front.py's Front: the context service's takes its clients of before too)
    Job(name, run, log)
                 one-off work through the supervisor (python -P -m <run> <args>), its output in its log
    socket_path(home, name)   a socket's path in the home's run/, or -- too long for a socket -- in the temporary
                 folder, named by a hash of the home's real path (core's home.py's rule, its `_socket`)
"""

import hashlib
import os
import tempfile
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

from galaxia.core import home as homes

SOCKET_MAX = homes.SOCKET_MAX


FRONT = "galaxia.core.services.front"


@dataclass(frozen=True)
class Pool:
    workers: int = 4
    key: str = "key"            # the header's field a request is routed by (rpc's "key": a group)
    idle: float = 600.0         # a key with nothing in flight this long is let go of: its next request may go elsewhere
    front: str = FRONT          # the module run as its front: core's, or a service's own made of it (front.py's Front)


@dataclass(frozen=True)
class Service:
    name: str
    run: str
    socket: str                 # its socket's file name in the home's run/ (socket_path)
    needs: Tuple[str, ...] = ()
    restart: str = "always"
    stop_wait: float = 10.0
    log: str = ""               # its log's file name in the home's logs/ (none: <name>.log)
    labels: Dict[str, Any] = field(default_factory=lambda: {})
    pool: Optional[Pool] = None
    args: Tuple[str, ...] = ()  # more of its command line, after --home and --socket
    env: Dict[str, str] = field(default_factory=lambda: {})     # more of its environment
    start_wait: float = 10.0    # how long `ensure` waits for one it started to answer
    stop_order: int = 0         # the supervisor's: at its end, the lowest stopped first
    client: bool = False        # given a supervisor token of its own (a pool's front always is; its workers where
    #                             this says so: what starts jobs through the supervisor)

    @property
    def log_name(self) -> str:
        return self.log or f"{self.name}.log"


@dataclass(frozen=True)
class Job:
    name: str
    run: str
    log: str = ""               # its log's file name in the home's logs/jobs/ (none: <name>.log)
    env: Dict[str, str] = field(default_factory=lambda: {})

    @property
    def log_name(self) -> str:
        return self.log or f"{self.name}.log"


def socket_path(home: str, name: str) -> str:
    """`name` in the home's run/, or in the temporary folder where that path is too long for a socket (module doc)."""
    sock, real = os.path.join(home, homes.RUN, name), os.path.realpath(home)
    if len(os.fsencode(os.path.join(real, homes.RUN, name))) >= SOCKET_MAX:
        key = hashlib.sha256(os.fsencode(real)).hexdigest()[:16]
        stem = name[:-5] if name.endswith(".sock") else name
        return os.path.join(tempfile.gettempdir(), f"galaxia-{key}-{stem}.sock")
    if len(os.fsencode(sock)) >= SOCKET_MAX:
        return os.path.join(real, homes.RUN, name)
    return sock


def worker_socket(home: str, service: Service, n: int) -> str:
    """Where a pool's worker `n` (from 1) listens: <socket>-<n>.sock."""
    stem = service.socket[:-5] if service.socket.endswith(".sock") else service.socket
    return socket_path(home, f"{stem}-{n}.sock")


def worker_name(service: Service, n: int) -> str:
    return f"{service.name}.{n}"
