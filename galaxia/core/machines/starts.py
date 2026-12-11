"""The starts the user asks for on Settings -> Galaxias (DESIGN.md, "Step 34"; the machines service's `starting` and
`start`), each only on the user's click, after a confirmation saying the machine, the folder and the exact command
(`starting`, which runs nothing) -- never from a look (found.py) or a page's load:

    server   a new Galaxia server: on this machine, a home at `folder` started from this checkout (`galaxia --home
             FOLDER start --port PORT`); on another, step 27's serve (servers.py), its home `folder`
    found    a server found stopped at `path` (here, or on a machine, by its supervisor there once): its own
             agents/bin/galaxia --home PATH start --port PORT
    client   this machine a client of a server found running at `path` on `machine`, in `folder`: `galaxia client
             connect SERVER --home PATH --folder FOLDER REACH...`

    server_here / found_server / client_here   each start planned -> {what, machine, folder, port, argv, command};
                               ValueError: why it can't be started (said)
    port_free(port)            whether `port` is free here (127.0.0.1)
    held(folder)               what Galaxia a folder holds already (a home, a client, a node), in words; None: none
    run_here(argv, home, wait) a start here, as a job runs it -> (exit code, its last lines)
    FOUND                      the script a found server is started by there (servers.py's transport)

A server starts in the user's login shell's environment (servers.py's LOGIN_ENV, as step 27's start does there); a
client in the machines service's own; each with none of this home's own GALAXIA_* variables -- a new Galaxia under no
other's supervisor -- but the clients' folder's (GALAXIA_CLIENTS).
"""

import os
import shlex
import socket
import sys
from typing import Any, Dict, List, Optional

import subprocess
import tempfile

from . import client as clients
from . import store
from .servers import LOGIN_ENV

WAIT = 300.0                    # seconds a start has (a client's connect, a home's first start)
#: what a found home starts itself with: its own galaxia, beside its agents (servers.py's join reads it too)
OWN_GALAXIA = os.path.join("agents", "bin", "galaxia")


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    """Whether nothing answers on `port` here: a server just stopped leaves it bindable again (its closed connections
    waiting out their time are no listener), so the port is asked, not bound."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect((host, port))
        return False
    except OSError:
        return True
    finally:
        s.close()


held = clients.held       # (what a folder holds already: client.py's, which `galaxia client connect --folder` asks too)


def said(argv: List[str]) -> str:
    return " ".join(shlex.quote(a) for a in argv)


def _galaxia_here() -> List[str]:
    """This checkout's galaxia, as the machines service runs it, in the user's login shell's environment."""
    return [sys.executable, "-c", LOGIN_ENV, sys.executable, "-P", "-m", "galaxia.cli"]


#: a found server started there ($1 its home, $2 the port): its own galaxia, in the user's login shell's environment
FOUND = ("h=$(eval echo \"$1\")\n"
         "cd \"$h\" || exit 4\n"
         "GALAXIA_HOME=\"$h\" python3 -c " + shlex.quote(LOGIN_ENV) +
         " \"$h/agents/bin/galaxia\" --home \"$h\" start --port \"$2\" --no-open </dev/null 2>&1 | tail -n 20\n")


def run_here(argv: List[str], home: Optional[str], wait: float) -> "tuple[int, str]":
    """`argv` run here as a start's job does: none of this home's GALAXIA_* variables (but GALAXIA_CLIENTS), its
    GALAXIA_HOME `home` where it starts one, in a session of its own; its output kept in a file, not a pipe (a
    supervisor it starts keeps none open) -> (exit code, its last lines)."""
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith(("GALAXIA_", "AG_")) and k != clients.ENV) and k != "PYTHONPATH"}
    if home:
        env["GALAXIA_HOME"] = home
    with tempfile.TemporaryFile() as out:
        try:
            got = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 timeout=wait, start_new_session=True, cwd=os.path.expanduser("~"))
            code = got.returncode
        except subprocess.TimeoutExpired:
            code = -1
        out.seek(0)
        tail = out.read().decode("utf-8", "replace").strip().splitlines()[-20:]
    return code, "\n".join(tail) if code != -1 else f"no end in {int(wait)} s"


def _port(port: Any) -> int:
    try:
        got = int(port)
    except (TypeError, ValueError):
        raise ValueError(f"a port: a number from 1024 to 65535, not {port!r}") from None
    if not 1024 <= got <= 65535:
        raise ValueError(f"a port: a number from 1024 to 65535, not {got}")
    return got


def prepare_move(home: str, machine: str, folder: str) -> Dict[str, Any]:
    argv = ["server", "standby", "--home", home, "--on", machine, "--whole", "--", folder]
    return {"what": "prepare-move", "machine": machine, "folder": folder, "port": None,
            "argv": [*_galaxia_here(), *argv], "command": said(["galaxia", *argv])}


def switch_move(home: str, name: str, what: str = "switch-move") -> Dict[str, Any]:
    command = {"switch-move": "switch", "abort-move": "abort-switch", "stage-replicas": "stage-replicas",
               "prepare-client": "prepare-client"}[what]
    argv = ["server", command, "--home", home, "--", name]
    return {"what": what, "machine": store.LOCAL, "folder": home, "port": None,
            "argv": [*_galaxia_here(), *argv], "command": said(["galaxia", *argv])}


def server_here(folder: str, port: Any) -> Dict[str, Any]:
    real = os.path.abspath(os.path.expanduser((folder or "").strip()))
    if not (folder or "").strip():
        raise ValueError("the new server's folder: a full path here")
    what = held(real)
    if what:
        raise ValueError(f"{real} holds {what} already: name an empty folder, or a new one")
    p = _port(port)
    if not port_free(p):
        raise ValueError(f"port {p} is in use here: pick another")
    argv = [*_galaxia_here(), "--home", real, "start", "--port", str(p), "--no-open"]
    return {"what": "server", "machine": store.LOCAL, "folder": real, "port": p, "argv": argv,
            "command": f"galaxia --home {shlex.quote(real)} start --port {p} --no-open"}


def found_server(machine: str, path: str, port: Any) -> Dict[str, Any]:
    p = _port(port)
    if machine == store.LOCAL and not port_free(p):
        raise ValueError(f"port {p} is in use here: pick another")
    own = os.path.join(path, OWN_GALAXIA)
    argv = [sys.executable, "-c", LOGIN_ENV, own, "--home", path, "start", "--port", str(p), "--no-open"]
    return {"what": "found", "machine": machine, "folder": path, "port": p, "argv": argv,
            "command": said([own, "--home", path, "start", "--port", str(p), "--no-open"])}


def client_here(server: str, reach: List[str], home: str, folder: str) -> Dict[str, Any]:
    if not (folder or "").strip():
        raise ValueError("the client's folder: a full path here")
    real = os.path.abspath(os.path.expanduser(folder.strip()))
    what = held(real)
    if what and not (clients.mark(real) or {}).get("server") == server:
        raise ValueError(f"{real} holds {what} already: name an empty folder, or a new one")
    # (its own environment: a client's processes need nothing of the login shell's, and its folder's root is kept)
    argv = [sys.executable, "-P", "-m", "galaxia.cli", "client", "connect", server, "--home", home, "--folder", real,
            *reach]
    shown = ["galaxia", "client", "connect", server, "--home", home, "--folder", real, *reach]
    return {"what": "client", "machine": store.LOCAL, "folder": real, "port": None, "argv": argv,
            "command": said(shown)}
