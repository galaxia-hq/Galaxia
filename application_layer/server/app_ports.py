"""Each app's panel on a port of its own (application_layer/app_kit/DESIGN.md, "Panels"): its origin is
http://127.0.0.1:<port> -- another port, another origin, so its page can't read the dashboard's or call its /api -- and
the dashboard listens there too, answering only that app's panel files and its backend's routes (api/apps.py's
`Origins`, which knows a request's app by the port it came in on).

A port is chosen once per home, the first time the app is found, and kept in <home>/dashboard/app_ports.json
({name: port}): the panel's origin, and so what the browser keeps for it (its localStorage, its IndexedDB), is the same
after a restart. The system chooses it (a free port of its own range, which no browser refuses to load), unless the one
kept is taken as the dashboard starts (another program has it now): then another is chosen, and kept instead. An app
uninstalled keeps its line, for when it is installed again. This module alone reads and writes the file.

Not `<name>.localhost`, as before 2026-11-24: Safari asks macOS to resolve a page's name, and macOS doesn't resolve
*.localhost, so no panel loaded in Safari. What a port doesn't keep apart is cookies, which a browser keeps by host
alone: every app's panel and the dashboard share 127.0.0.1's (neither the dashboard nor any app sets one; an app must
not count on one being its own).

    Ports(listening)      one dashboard's: its apps' ports; `listening`, it listens on each (the server's), else it
                          only names them (a host made alone: its origins)
      .origin(name)       the app's panel's origin, its port chosen and kept now if it has none
      .listen(names)      a socket listening on the port of each app named that has none yet -> the new ones (and each
                          given to the server, once it serves: `serve`)
      .serve(add)         the sockets listened on so far, for the server to serve as it starts; each one after them
                          handed to `add`
      .name_at(port)      the app whose port it is, of those listened on (None: none)
      .close()            every socket closed"""

import json
import os
import socket
import sys
import threading
from typing import Callable, Dict, Iterable, List, Optional

from home_kit import home

HOST = "127.0.0.1"                 # where every app's port is: this machine only, as the origin names it
_lock = threading.Lock()           # the file, for every Ports of this process


def path() -> str:
    return os.path.join(home.HOME, "dashboard", "app_ports.json")


def kept() -> Dict[str, int]:
    """{name: port} as the home keeps them."""
    try:
        with open(path(), encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(got, dict):
        return {}
    return {k: v for k, v in got.items() if isinstance(k, str) and isinstance(v, int) and 0 < v < 65536}


def keep(name: str, port: int) -> None:
    """App `name`'s port kept as `port`."""
    with _lock:
        got = kept()
        if got.get(name) == port:
            return
        got[name] = port
        os.makedirs(os.path.dirname(path()), exist_ok=True)
        tmp = f"{path()}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1, sort_keys=True)
        os.replace(tmp, path())


def _bind(port: int) -> socket.socket:
    """A socket listening at HOST:`port` (0: one the system chooses), as the dashboard's own is bound (server.py)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name != "nt":      # Windows' SO_REUSEADDR would let this bind a port another program is listening on
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, port))
        sock.listen(2048)
    except BaseException:
        sock.close()
        raise
    return sock


class Ports:
    """One dashboard's apps' ports (module doc)."""

    def __init__(self, listening: bool = False):
        self.listening = listening
        self.lock = threading.Lock()
        self.ports: Dict[str, int] = {}                    # each app's port, as this dashboard has it now
        self.sockets: Dict[str, socket.socket] = {}        # those listened on
        self.names: Dict[int, str] = {}                    # their apps, by port
        self.add: Optional[Callable[[socket.socket], None]] = None   # the server's, once it serves

    def port(self, name: str) -> int:
        """The app's port: as this dashboard has it, else as the home keeps it, else one chosen now and kept."""
        with self.lock:
            if name in self.ports:
                return self.ports[name]
            got = kept().get(name)
            if got is None:
                sock = _bind(0)            # free now: the system's choice, of its own range
                got = sock.getsockname()[1]
                sock.close()
                keep(name, got)
            self.ports[name] = got
            return got

    def origin(self, name: str) -> str:
        return f"http://{HOST}:{self.port(name)}"

    def listen(self, names: Iterable[str]) -> List[socket.socket]:
        """A socket listening on the port of each app of `names` that has none yet: the one kept, unless it is taken
        (another chosen then, and kept) -> the new sockets, each also handed to the server if it serves already."""
        new = []
        with self.lock:
            for name in names:
                if name in self.sockets:
                    continue
                want = self.ports.get(name) or kept().get(name)
                sock = None
                if want:
                    try:
                        sock = _bind(want)
                    except OSError as exc:
                        print(f"dashboard: {name}'s port {want} is taken ({exc}): another chosen", file=sys.stderr,
                              flush=True)
                if sock is None:
                    sock = _bind(0)
                port = sock.getsockname()[1]
                if port != want:
                    keep(name, port)
                self.ports[name], self.sockets[name], self.names[port] = port, sock, name
                new.append(sock)
            add = self.add
        if add is not None:
            for sock in new:
                add(sock)
        return new

    def serve(self, add: Callable[[socket.socket], None]) -> List[socket.socket]:
        """The sockets listened on so far, for the server to serve as it starts; each one listened on after this
        handed to `add`."""
        with self.lock:
            self.add = add
            return list(self.sockets.values())

    def name_at(self, port: int) -> Optional[str]:
        """The app whose port `port` is, of those listened on."""
        return self.names.get(port)

    def close(self) -> None:
        with self.lock:
            socks, self.sockets, self.names, self.add = list(self.sockets.values()), {}, {}, None
        for sock in socks:
            try:
                sock.close()
            except OSError:
                pass
