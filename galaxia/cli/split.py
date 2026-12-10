"""`galaxia server split` and `galaxia server join` (DESIGN.md, step 42: the home split): a whole home's data moved to a
server's folder of its own beside it -- or back -- while what runs there goes on.

    split(home, to, live, say)   the home's four databases (log.db, galaxia.db, agents/agents.db, agents/context.db, each
                                 with its -wal and -shm) moved to the server's folder `to` (default <home>-server: core's
                                 home.py `server_folder`), in the same places; the folder marked a server's (role.json)
                                 and the home made its instance (data.json naming it). Refused for a home already split,
                                 a server's folder, a `to` that holds anything, or one on another file system than the
                                 home (the move is a rename, never a copy: a 6 GB log moves at once)
    join(home, live, say)        the inverse: the databases moved back from the home's server folder, data.json removed,
                                 the folder's role.json too (the folder itself left where anything else is in it)

WHILE GALAXIA RUNS (`live`: what runs is acted on through it; None: nothing runs, the files alone). The log service and
db-watch are stopped first, so nothing writes the files as they move -- the log service commits what it holds before it
ends -- then the files are renamed, each database with its -wal and -shm (a set SQLite finds by name beside it: nothing
is opened here, so the move never folds or loses a WAL; a reader holding one keeps the same files, renamed), the marks
written,
the server started (for a split: its supervisor, with the log service and db-watch; for a join: those two again on the
home's own supervisor), and the instance's services that hold the databases' paths started again on the code on disk:
agents (its agents go on, taken back as it starts), context, web. The agents' terminals are the home's supervisor's, so
they live through it; what a client asks meanwhile is answered as when an update restarts the log service. Anything that
fails part way is undone (the files moved back, the marks removed, the services started again as they were) and said.

Only what Galaxia's database service serves moves; the apps' own data (apps/<name>/data) and the home's backups of
galaxia.db (galaxia.db.v<N>-backup and the like) stay where they are.
"""

import os
from typing import Callable, List, Optional, Protocol, Tuple

from galaxia.core import home as homes

#: The databases a split moves, relative to the home and to the server's folder alike (core's home.py layout).
DATABASES = (homes.LOG_DB, "galaxia.db", os.path.join(homes.AGENT_FOLDER, homes.AGENT_DATABASE),
             os.path.join(homes.AGENT_FOLDER, homes.CONTEXT_DB))
SIDES = ("", "-wal", "-shm")


class Live(Protocol):
    """What a split or a join asks of what runs (cli/server.py's Live: the supervisors' own)."""

    def runs(self, home: str) -> bool: ...                       # the home's supervisor runs

    def stop_data(self, folder: str) -> None: ...                # the log service and db-watch stopped where they run

    def start_data(self, folder: str) -> None: ...               # ... and started: a server's folder its own supervisor

    def restart_instance(self, home: str) -> None: ...           # agents, context and web started again


def _present(folder: str) -> List[str]:
    return [rel for rel in DATABASES if os.path.exists(os.path.join(folder, rel))]


def _move(src: str, dst: str, done: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    """Each database's files renamed from `src` to `dst`, each rename made added to `done` as it is (so one that
    fails part way leaves what to undo) -> `done`."""
    for rel in DATABASES:
        for side in SIDES:
            a, b = os.path.join(src, rel + side), os.path.join(dst, rel + side)
            if not os.path.exists(a):
                continue
            if os.path.exists(b):
                raise RuntimeError(f"{b} is there already: nothing moved over it")
            os.makedirs(os.path.dirname(b), exist_ok=True)
            os.rename(a, b)
            done.append((a, b))
    return done


def _undo(done: List[Tuple[str, str]]) -> None:
    for a, b in reversed(done):
        if os.path.exists(b) and not os.path.exists(a):
            os.rename(b, a)


def _same_disk(a: str, b: str) -> bool:
    probe = b
    while not os.path.exists(probe):
        probe = os.path.dirname(probe)
    return os.stat(a).st_dev == os.stat(probe).st_dev


def split(home: str, to: Optional[str] = None, live: Optional[Live] = None,
          say: Callable[[str], None] = print) -> int:
    home = os.path.abspath(os.path.expanduser(home))
    if homes.is_server(home):
        say(f"{home} is a server's folder: there is nothing to split")
        return 1
    if homes.is_instance(home):
        say(f"{home} is split already: its data is in {homes.data(home)}")
        return 1
    to = os.path.abspath(os.path.expanduser(to or homes.server_folder(home)))
    if to == home or to.startswith(home + os.sep):
        say(f"{to} is inside the home: the server's folder must be beside it")
        return 1
    if os.path.exists(to) and os.listdir(to):
        say(f"{to} holds something already: give an empty or new folder (--to)")
        return 1
    if not _same_disk(home, to):
        say(f"{to} is on another file system than {home}: the databases are moved by renaming, never copied")
        return 1
    if not _present(home):
        say(f"{home} has no database yet: start it once first")
        return 1
    running = live is not None and live.runs(home)
    if running:
        say("stopping the log service and db-watch: nothing writes the databases while they move")
        live.stop_data(home)
    done: List[Tuple[str, str]] = []
    try:
        os.makedirs(to, exist_ok=True)
        _move(home, to, done)
        homes.mark_server(to)
        homes.point_data(home, to)
    except Exception as exc:
        _undo(done)
        homes.point_data(home, None)
        try:
            os.unlink(os.path.join(to, homes.ROLE_FILE))
        except OSError:
            pass
        say(f"not split: {exc}; everything is back where it was")
        if running:
            live.start_data(home)
        return 1
    say(f"the databases moved to {to}: " + ", ".join(_present(to)))
    if running:
        say("starting the server, then the home's agents, context and web services on it")
        live.start_data(to)
        live.restart_instance(home)
    say(f"{home} is now this server's instance; `galaxia server join` puts the data back")
    return 0


def join(home: str, live: Optional[Live] = None, say: Callable[[str], None] = print) -> int:
    home = os.path.abspath(os.path.expanduser(home))
    if not homes.is_instance(home):
        say(f"{home} is not split: its data is in itself")
        return 1
    server = homes.data(home)
    if _present(home):
        say(f"{home} holds databases of its own ({', '.join(_present(home))}): move them away first, nothing is "
            f"moved over them")
        return 1
    running = live is not None and live.runs(home)
    if running:
        say("stopping the server's log service and db-watch")
        live.stop_data(server)
    done: List[Tuple[str, str]] = []
    try:
        _move(server, home, done)
    except Exception as exc:
        _undo(done)
        say(f"not joined: {exc}; everything is back where it was")
        if running:
            live.start_data(server)
        return 1
    homes.point_data(home, None)
    try:
        os.unlink(os.path.join(server, homes.ROLE_FILE))
    except OSError:
        pass
    say(f"the databases moved back to {home}: " + ", ".join(_present(home)) + f" ({len(done)} files)")
    if running:
        live.start_data(home)
        live.restart_instance(home)
    return 0
