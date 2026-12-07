"""The server's services at local endpoints on a client (DESIGN.md, "Step 32", 32.2a): a process on a client --
`endpoints-<server>`, run by the client's supervisor (galaxia/core/machines/client.py), off unless asked (`galaxia
client connect --endpoints`) until 32.2b's run tokens check who calls -- that serves, on this machine, a Unix socket
for each of its server's services it carries, and splices each connection to that service's own socket on the
server's machine, through the client's link. Standard library and galaxia.core alone.

    python -m galaxia.core.machines.endpoints FOLDER SERVER LINK

FOLDER the client's folder, SERVER its server's name, LINK the client's socket for it (run/machines/<server>/
supervisor.sock, or where core/home.py's machine_socket moves it: told, as the window is told its, since where it is
moved depends on the temporary folder the client's machines service runs with). What it carries (CARRIED): the context
service -- what an agent's relay calls -- and the agent API -- an agent's own `galaxia actors`. Not the log service:
nothing on a client writes the log itself (the relay records through the context service, apps through the platform).
The platform's endpoint is the client's window, as before.

WHERE. Each at <node>/run/server/<name>.sock -- <node> the folder its server places things in on this client
(windows/<server>/node), so the server finds them from the client's entry -- 0600 in a 0700 folder; where that path is
too long for a socket, in a 0700 folder of its own in the temporary folder, named by a hash of <node>'s real path (as a
home's sockets are moved: core/home.py's socket_path). Said in <node>/run/server/endpoints.json: {name: its socket}.

WHAT A CONNECTION IS. Each accepted connection is spliced to the service's socket there -- as the join found it
(servers.json's `sockets` for SERVER: core/machines/servers.py's JOIN, the server's own Galaxia placing them) -- by a
stream the client's link opens: the supervisor's `connect` to that path on the server's machine, through the client's
socket for its server (run/machines/<server>/supervisor.sock), with this process's own supervisor token (it runs as a
client of the client's supervisor that may connect, as the window does). Either side's end ends both: the link's end
(its pipe closed, its machine unreachable) ends every connection carried over it. A connection made while the link
is down is closed at once; the endpoint stays, and carries again once the link is back. Nothing listens on a network
port.
"""

import hashlib
import json
import os
import signal
import socket
import sys
import tempfile
import threading
from typing import Dict, List, Optional

if not __package__:              # run as a script
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from galaxia.core import home as homes  # noqa: E402
from galaxia.core.clients import supervisor as sv  # noqa: E402

CARRIED = ("context", "agents")
SERVER_DIR = os.path.join("run", "server")
SAID = "endpoints.json"
CHUNK = 64 * 1024
TOKEN_ENV = "GALAXIA_SUPERVISOR_TOKEN"


def say(text: str) -> None:
    print(f"endpoints: {text}", flush=True)


def endpoint_path(node: str, name: str) -> str:
    """Service `name`'s socket on this client (module doc's WHERE)."""
    sock = os.path.join(node, SERVER_DIR, f"{name}.sock")
    if len(os.fsencode(os.path.realpath(sock))) >= homes.SOCKET_MAX:
        key = hashlib.sha256(os.fsencode(os.path.realpath(node))).hexdigest()[:16]
        return os.path.join(tempfile.gettempdir(), f"galaxia-{key}-server", f"{name}.sock")
    return sock


def said(node: str) -> Dict[str, str]:
    """Where a client's endpoints are, as it said it -- {} where it serves none."""
    try:
        with open(os.path.join(node, SERVER_DIR, SAID), encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in got.items()} if isinstance(got, dict) else {}


def _pump(src: socket.socket, dst: socket.socket) -> None:
    try:
        while True:
            data = src.recv(CHUNK)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    for s in (dst, src):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class Endpoint:
    """One service's socket here, its connections spliced to `there` through the link at `link` (module doc)."""

    def __init__(self, name: str, here: str, there: str, link: str, token: str):
        self.name, self.here, self.there, self.link, self.token = name, here, there, link, token
        self.live: List[socket.socket] = []
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        os.makedirs(os.path.dirname(here), mode=0o700, exist_ok=True)
        os.chmod(os.path.dirname(here), 0o700)
        try:
            os.unlink(here)
        except FileNotFoundError:
            pass
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o177)
        try:
            self.sock.bind(here)
        finally:
            os.umask(old)
        os.chmod(here, 0o600)
        self.sock.listen(16)
        threading.Thread(target=self._accept, name=f"endpoint-{name}", daemon=True).start()

    def _accept(self) -> None:
        while not self.stopped.is_set():
            try:
                conn, _ = self.sock.accept()
            except OSError:
                break
            threading.Thread(target=self._carry, args=(conn,), name=f"endpoint-{self.name}-carry",
                             daemon=True).start()

    def _carry(self, conn: socket.socket) -> None:
        try:
            up = sv.raw(self.link, self.token, "connect", {"path": self.there}, may_connect=True)
        except Exception as exc:  # noqa: BLE001 - the link down, or refused: this connection closed, the endpoint kept
            say(f"{self.name}: not carried ({type(exc).__name__}: {exc})")
            conn.close()
            return
        with self.lock:
            self.live += [conn, up]
        back = threading.Thread(target=_pump, args=(up, conn), daemon=True)
        back.start()
        _pump(conn, up)
        back.join()
        with self.lock:
            for s in (conn, up):
                if s in self.live:
                    self.live.remove(s)
        conn.close()
        up.close()

    def close(self) -> None:
        self.stopped.set()
        try:
            self.sock.close()
        except OSError:
            pass
        try:
            os.unlink(self.here)
        except OSError:
            pass
        with self.lock:
            live, self.live = list(self.live), []
        for s in live:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def serve(folder: str, server: str, token: str, carried: Optional[Dict[str, str]] = None,
          link: Optional[str] = None) -> List[Endpoint]:
    """Each service carried (`carried`: {name: its socket there}; by default the join's, CARRIED of them) served at its
    endpoint here, and where said (module doc)."""
    node = os.path.join(folder, "windows", server, "node")
    if carried is None:
        from galaxia.core.machines import servers
        record = servers.Kept(folder).read().get(server) or {}
        sockets = record.get("sockets") or {}
        carried = {n: str(sockets[n]) for n in CARRIED if sockets.get(n)}
        if not carried:
            raise RuntimeError(f"no sockets of {server}'s services are known here: join it again "
                               f"(galaxia client connect {server})")
    link = link or homes.machine_socket(folder, server)
    os.makedirs(os.path.join(node, SERVER_DIR), mode=0o700, exist_ok=True)     # (its sockets there, or said there)
    made = [Endpoint(name, endpoint_path(node, name), there, link, token) for name, there in carried.items()]
    path = os.path.join(node, SERVER_DIR, SAID)
    with open(path + ".new", "w", encoding="utf-8") as fh:
        json.dump({e.name: e.here for e in made}, fh)
    os.replace(path + ".new", path)
    return made


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) not in (2, 3):
        print("usage: python -m galaxia.core.machines.endpoints FOLDER SERVER [LINK]", file=sys.stderr)
        return 2
    folder, server = os.path.abspath(args[0]), args[1]
    link = args[2] if len(args) == 3 else None
    token = os.environ.get(TOKEN_ENV, "")
    if not token:
        print(f"endpoints: no {TOKEN_ENV}: run it as a client of the client's supervisor", file=sys.stderr)
        return 2
    made = serve(folder, server, token, link=link)
    say(", ".join(f"{e.name} at {e.here} -> {e.there}" for e in made))
    done = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    done.wait()
    for e in made:
        e.close()
    try:                                    # (none served now: none said)
        os.remove(os.path.join(folder, "windows", server, "node", SERVER_DIR, SAID))
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
