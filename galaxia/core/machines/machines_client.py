"""machines 1.0's clients and types: GENERATED from galaxia/core/machines/machines.json by `python -m
galaxia.utils.rpc.generate` -- not edited by hand (`--check`, and its test, fail when it is stale).

    Handlers         what a server of it implements (a Protocol): each op a method, its arguments by name
    Client           its ops over client.py's Client (`connect(path, **options)`); AsyncClient over aio.py's
                     (`aconnect(path, **options)`, connected on its first call)
    ERRORS           its own errors' classes, by kind (rpc's own are rpc's)
"""

from typing import Any, Dict, Iterator, List, Literal, Optional, Protocol, Sequence, Type, Union, cast

try:
    from typing_extensions import NotRequired, TypedDict
except ImportError:                                  # (the standard library's, where it is not there)
    from typing import NotRequired, TypedDict

from galaxia.utils import rpc
from galaxia.utils.rpc import aio

INTERFACE = "machines"
VERSION = "1.0"

#: A JSON number as it came, whole or not (json.dumps writes each as it is: 0 is not 0.0)
Number = Union[int, float]


#: how a machine is reached now
Reach = Literal["connecting", "reachable", "unreachable"]


class Machine(TypedDict):
    """a machine, as machines.json lists it"""
    name: str
    """its name: letters, digits, '.', '_', '-' (not 'local')"""
    reach: List[str]
    """the command that runs a Python 3 on it, its program to follow: ["ssh", "vm", "python3"], ["ssh", "vm", "docker",
    "exec", "-i", "sbx-7", "python3"] (a trailing "-" dropped)"""
    home: str
    """its Galaxia folder there (~ its user's home): the bundle, its supervisor's run/ and logs/"""


class State(TypedDict):
    """a machine as its link is now"""
    name: str
    state: Reach
    since: Number
    """since when (time.time())"""
    why: Optional[str]
    """why it is unreachable: how its last link ended, or its last try failed"""
    tries: int
    """links tried since the service started"""
    pid: Optional[int]
    """its supervisor's pid there (its last link's)"""
    started: Optional[bool]
    """whether its last link started its supervisor"""
    version: Optional[str]
    """the bundle its far end runs"""
    sent: Optional[bool]
    """whether its last link sent the bundle (it had not that version)"""
    python: Optional[List[int]]
    """its Python's version"""
    there: Optional[str]
    """its Galaxia folder's real path there"""
    machine: Optional[str]
    """its host name, as it says"""


ERRORS: Dict[str, Type[rpc.Error]] = {}


class Handlers(Protocol):
    """What a server of machines implements: each op, its arguments by name."""

    def add(self, name: str, reach: Sequence[str], home: str = "~/.galaxia-node") -> Machine:
        """A machine listed and a link kept up to it from now on. Refused: a name not one, or taken, or a reach not a
        command."""
        ...

    def remove(self, name: str) -> bool:
        """A machine no longer listed: its link closed, its socket on the home removed. What runs in its supervisor
        there runs on. Whether there was one."""
        ...

    def list(self) -> List[Machine]:
        """The machines listed, as machines.json says."""
        ...

    def state(self, name: Optional[str] = None) -> List[State]:
        """Each machine's link as it is now (`name`: that one's alone; not_found where it is not listed)."""
        ...

    def watch(self) -> Iterator[State]:
        """Each machine's State, then each again as it changes (a machine removed: its last State, `unreachable`, its
        `why` saying so), until the watcher hangs up."""
        ...


class Client:
    """machines's ops, typed, over rpc.Client."""

    def __init__(self, link: rpc.Client) -> None:
        self.rpc = link

    def add(self, name: str, reach: Sequence[str], home: str = "~/.galaxia-node", *, timeout: Optional[float] = None
            ) -> Machine:
        """A machine listed and a link kept up to it from now on. Refused: a name not one, or taken, or a reach not a
        command."""
        return cast(Machine, self.rpc.call("add", {"name": name, "reach": reach, "home": home}, timeout=timeout))

    def remove(self, name: str, *, timeout: Optional[float] = None) -> bool:
        """A machine no longer listed: its link closed, its socket on the home removed. What runs in its supervisor
        there runs on. Whether there was one."""
        return cast(bool, self.rpc.call("remove", {"name": name}, timeout=timeout))

    def list(self, *, timeout: Optional[float] = None) -> List[Machine]:
        """The machines listed, as machines.json says."""
        return cast(List[Machine], self.rpc.call("list", {}, timeout=timeout))

    def state(self, name: Optional[str] = None, *, timeout: Optional[float] = None) -> List[State]:
        """Each machine's link as it is now (`name`: that one's alone; not_found where it is not listed)."""
        return cast(List[State], self.rpc.call("state", {"name": name}, timeout=timeout))

    def watch(self, *, timeout: Optional[float] = None) -> rpc.Feed[State]:
        """Each machine's State, then each again as it changes (a machine removed: its last State, `unreachable`, its
        `why` saying so), until the watcher hangs up."""
        return self.rpc.feed("watch", {}, timeout=timeout)


class AsyncClient:
    """machines's ops, typed, over aio.AsyncClient (connected on its first call)."""

    def __init__(self, link: aio.AsyncClient) -> None:
        self.rpc = link

    async def add(self, name: str, reach: Sequence[str], home: str = "~/.galaxia-node", *,
                  timeout: Optional[float] = None) -> Machine:
        """A machine listed and a link kept up to it from now on. Refused: a name not one, or taken, or a reach not a
        command."""
        return cast(Machine, await self.rpc.call("add", {"name": name, "reach": reach, "home": home}, timeout=timeout))

    async def remove(self, name: str, *, timeout: Optional[float] = None) -> bool:
        """A machine no longer listed: its link closed, its socket on the home removed. What runs in its supervisor
        there runs on. Whether there was one."""
        return cast(bool, await self.rpc.call("remove", {"name": name}, timeout=timeout))

    async def list(self, *, timeout: Optional[float] = None) -> List[Machine]:
        """The machines listed, as machines.json says."""
        return cast(List[Machine], await self.rpc.call("list", {}, timeout=timeout))

    async def state(self, name: Optional[str] = None, *, timeout: Optional[float] = None) -> List[State]:
        """Each machine's link as it is now (`name`: that one's alone; not_found where it is not listed)."""
        return cast(List[State], await self.rpc.call("state", {"name": name}, timeout=timeout))

    async def watch(self, *, timeout: Optional[float] = None) -> aio.AsyncFeed:
        """Each machine's State, then each again as it changes (a machine removed: its last State, `unreachable`, its
        `why` saying so), until the watcher hangs up."""
        return await self.rpc.feed("watch", {}, timeout=timeout)


def connect(path: str, **options: Any) -> Client:
    """A Client of the machines server at `path`, connected (client.py's options)."""
    return Client(rpc.connect(path, interface=INTERFACE, version=VERSION, errors=ERRORS, **options))


def aconnect(path: str, **options: Any) -> AsyncClient:
    """An AsyncClient of the machines server at `path`, connected on its first call (aio.py's options)."""
    return AsyncClient(aio.AsyncClient(path, interface=INTERFACE, version=VERSION, errors=ERRORS, **options))
