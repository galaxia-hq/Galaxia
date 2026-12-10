"""`galaxia server start | stop | status [--folder F]`, `galaxia server split [--to F]` and `galaxia server join` (DESIGN.md,
step 42: the home split), `galaxia server add <folder>` (step 43, I6), and (step 45, R4) `galaxia server add <home there>
--on <machine> --groups g1,g2 | --whole`, `galaxia server remove <name> [--purge]` and `galaxia server update <name>
[--full]` -- a server's Galaxia instances on other machines (galaxia/core/machines/remote.py) -- a split home's server:
the folder that holds the home's data (log.db, galaxia.db, agents/agents.db, agents/context.db; marked by role.json:
core/home.py's `is_server`), run by a supervisor of its own (galaxia/core/supervisor/, started as `galaxia start`
starts a home's) with the server's services alone -- the log service, whose process serves the database service too
(step 38), and db-watch (supervised.py's `server_declared`) -- each run with --home <the folder>. F: the server's
folder; by default the home's data folder, where the home is an instance (its data.json: core/home.py's `data`); a
whole home has none. The instance's own services -- machines, agents, context, web, and the agents' terminals -- are
its own supervisor's: `galaxia start` on it starts its server first, and `galaxia stop --all` leaves the server
running. `split` makes a whole home an instance, its data moved to a server's folder beside it (F: <home>-server by
default), and `join` makes it whole again -- while what runs there goes on (split.py, with `Live` below).

    folder_of(home, given)  the server's folder the command acts on (above); ServerError where there is none, or the
                            folder is not marked as a server's
    start(folder)           its supervisor started unless it runs, then its services, each unless it runs
                            (core/services' `start_all`) -> their Ensured; ServerError: no server's folder, or its
                            supervisor did not start. (Step 45, R1) Its machines service among them while its
                            machines.json lists a Galaxia instance on another machine; one running when it lists none
                            any more is stopped
    ensure(folder)          `start`, said: whether every service of it answers -- what `galaxia start` and `galaxia
                            restart` on an instance call first (supervised.py's `log_service`)
    stop(folder)            its supervisor ended, and its services with it -> whether it ended within STOP_WAIT (True
                            where none ran). An instance's agents go on running; what they write to the log meanwhile is
                            tried again for a while, then refused (galaxia/core/log/writer.py)
    runs(folder)            whether its supervisor runs and its log service answers
    connected(folder)       (a `with`) its supervisor's client and the environment its services run in, the supervisor
                            started where it does not run: what restarts an instance's log service or db-watch there
                            (supervised.py's `restart`)
    lines(folder)           what runs there, for a terminal: `galaxia server status`, and `galaxia status` on an
                            instance
    serving(folder, but)    (step 43, I6) the Galaxia instances connected to the server's router now, but `but` (an
                            instance's id): [{id, name, home}] -- what `stop` will not leave without their data
                            unless forced; [] where no router answers
    add(folder, server, port, start)   (step 43, I6) another instance of the server: a new folder whose data.json names
                            it, started (`galaxia --home <it> start`) where `start`, on `port` (else the first free
                            from 4200); its settings come from the server at its first start (I4), its harness ports
                            the first free ones -> its folder
    remote(folder, start)   (step 45, R4) the server's instances on other machines (core/machines/remote.py's Remote),
                            the server's services ensured as their lists change (`start`: started where they don't
                            run -- an instance there reaches the server through them; else only where they run).
                            `add --on <machine>`: one made there -- its code copied, installed and built in a folder of
                            its own, its home made with its data folder a copy of the server's, its link listed in the
                            server's machines.json and its copy, with what it holds (--groups or --whole: one said,
                            never assumed), in its copies.json, then started; `remove`: stopped there and taken off
                            both lists (--purge: its folders there removed too); `update`: brought to this checkout's
                            code, what changed restarted (--full: a supervisor's change, every agent of it ending);
                            `status` names each, its machine, its link up or down and what it holds
    Live                    what `galaxia server split | join` (split.py, step 42's part D: its Live) asks of what runs,
                            through the supervisors: runs(home), stop_data(folder), start_data(folder),
                            restart_instance(home)
    main(argv)              the command"""

import argparse
import contextlib
import os
import sys
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple

from galaxia.core import home as homes

STOP_WAIT = 60.0            # how long its supervisor's end is waited for (`stop`)
#: the words `lines` says a service by, by its kind (as `galaxia status` says them: platform.py)
WORDS = {"log_service": "log service", "machines": "machines"}


class ServerError(Exception):
    pass


def say(text: str) -> None:
    print(f"galaxia: {text}", file=sys.stderr, flush=True)


def folder_of(home: str, given: Optional[str] = None) -> str:
    """The server's folder (module doc): `given`, made absolute -- else the home's data folder, where the home is an
    instance. ServerError: none given and the home whole, or a folder not marked as a server's."""
    if given:
        folder = os.path.abspath(os.path.expanduser(given))
    elif homes.is_instance(home):
        folder = homes.data(home)
    else:
        raise ServerError(f"{home} is whole (no data.json): its data and its log service are its own (galaxia start, "
                          "galaxia status); name a server's folder with --folder")
    _check(folder)
    return folder


def _check(folder: str) -> None:
    """ServerError where `folder` is not marked as a server's (role.json): never a home's supervisor stopped, or a
    server's services started in a home, by a folder misnamed."""
    if not homes.is_server(folder):
        raise ServerError(f"{folder} is no server's folder (no role.json saying so): `galaxia server split` makes one "
                          "of a home's data")


@contextlib.contextmanager
def connected(folder: str) -> Iterator[Tuple[Any, Dict[str, str]]]:
    """(module doc) The server's supervisor's client, and the environment its services run in (`galaxia start`'s, its
    home the folder) -- the supervisor started first where it does not run. ServerError: no server's folder, or its
    supervisor did not start."""
    from galaxia.core.clients import supervisor as sv
    from . import supervised
    _check(folder)
    env = supervised._env(folder)
    if sv.running(folder) is None:
        try:
            sv.start(folder, env=env)
        except RuntimeError as exc:
            raise ServerError(f"the server's supervisor did not start: {exc}") from None
    client = sv.connect(folder)
    try:
        yield client, env
    finally:
        client.close()


def start(folder: str) -> List[Any]:
    """The server running (module doc): its supervisor, unless it runs, then its services in the order of their needs,
    each unless it runs, from the folder -> each one's Ensured (core/services')."""
    from galaxia.core import services
    from galaxia.core.machines import service as machines
    from . import supervised
    with connected(folder) as (client, env):
        listed = supervised.declared(folder)
        got = services.start_all(listed, folder, client, env, folder)
        if machines.SERVER_NAME not in {s.name for s in listed} \
                and any(p["name"] == machines.SERVER_NAME and p["state"] != "exited" for p in client.list()):
            services.stop(machines.server_declared(), client)       # (step 45: no instance listed now)
            say(f"the server at {folder}: stopped its machines service -- it lists no Galaxia instance on another "
                "machine now")
        return got


def ensure(folder: str) -> bool:
    """`start`, said: what it started (and where), and what does not answer -> whether every service answers."""
    from galaxia.core.clients import supervisor as sv
    try:
        got = start(folder)
    except ServerError as exc:
        say(str(exc))
        return False
    for e in got:
        if not e.answers:
            say(e.said)
    started = [e.service for e in got if e.started]
    if started:
        say(f"the server at {folder}: started {', '.join(started)} (its supervisor pid {sv.running(folder)})")
    return all(e.answers for e in got)


def stop(folder: str, wait: float = STOP_WAIT) -> bool:
    """The server's supervisor ended -- its services stopped with it (module doc) -> whether it ended within `wait`;
    True where none ran. ServerError: no server's folder."""
    from galaxia.core.clients import supervisor as sv
    _check(folder)
    if sv.running(folder) is None:
        return True
    client = sv.connect(folder)
    try:
        client.shutdown()
    except sv.Gone:
        pass                                        # (it ended meanwhile)
    finally:
        client.close()
    end = time.time() + wait
    while sv.running(folder) is not None and time.time() < end:
        time.sleep(0.1)
    return sv.running(folder) is None


def runs(folder: str) -> bool:
    """Whether the server's supervisor runs and its log service answers."""
    from galaxia.core import services
    from galaxia.core.clients import supervisor as sv
    from galaxia.core.log import service as log
    return sv.running(folder) is not None and services.answers(log.declared(), folder)


def lines(folder: str) -> List[str]:
    """What runs at the server's folder, for a terminal: the folder and its supervisor, then each of its services (as
    `galaxia status` says a home's: "absent" where it does not run)."""
    from . import supervised
    held = supervised.status(folder)
    if held is None:
        return [f"server:        {folder}  (not running: galaxia server start)"] + remote_lines(folder)
    out = [f"server:        {folder}  (supervisor pid {held['pid']})"]
    kind_of = {p["name"]: (p.get("labels") or {}).get("kind") for p in held["processes"]}
    for r in held["services"]:
        what = WORDS.get(kind_of.get(r.name) or "", r.name)
        line = f"  {what + ':':<16}{r.name}  " + (f"pid {r.pid}  {r.state}" if r.state != "absent" else "absent")
        line += f" (exit {r.code})" if r.state == "exited" else ""
        line += f"  restarted {r.restarts}x" if r.restarts else ""
        out.append(line)
    return out + remote_lines(folder)


def remote_lines(folder: str) -> List[str]:
    """(step 45, R4) The server's instances on other machines, for a terminal: [] where it keeps none."""
    from galaxia.core.machines import remote as remotes
    try:
        if not remotes.kept(folder):
            return []
        return remotes.lines(remotes.Remote(folder).status())
    except remotes.RemoteError as exc:
        return [f"  instances:     {exc}"]


class Live:
    """What a split or a join (split.py) asks of what runs, through the supervisors: a server's folder's own (`start`,
    `stop`), a whole home's log service and db-watch on the home's supervisor -- its agents going on -- and an
    instance's services that hold the databases' paths started again on the code on disk. A failure raises ServerError,
    in plain words."""

    def runs(self, home: str) -> bool:
        """Whether the home's supervisor runs."""
        from galaxia.core.clients import supervisor as sv
        return sv.running(home) is not None

    def stop_data(self, folder: str) -> None:
        """The log service and db-watch stopped where they run: a server's folder's supervisor ended (`stop`); a whole
        home's, each stopped on the home's supervisor -- db-watch first, the log service committing what it holds --
        its agents and other services going on."""
        from galaxia.core import services
        from galaxia.core.clients import supervisor as sv
        from . import supervised
        if homes.is_server(folder):
            if not stop(folder):
                raise ServerError(f"the server's supervisor at {folder} did not end in {STOP_WAIT:g} s")
            return
        if sv.running(folder) is None:
            return
        client = sv.connect(folder)
        try:
            for service in reversed(supervised.server_declared()):
                services.stop(service, client)
        finally:
            client.close()

    def start_data(self, folder: str) -> None:
        """The log service and db-watch started: a server's folder's by its own supervisor (`start`), a whole home's on
        the home's supervisor where it runs. ServerError: one does not answer."""
        from galaxia.core import services
        from galaxia.core.clients import supervisor as sv
        from . import supervised
        if homes.is_server(folder):
            got = start(folder)
        elif sv.running(folder) is None:
            return
        else:
            client = sv.connect(folder)
            try:
                got = services.start_all(supervised.server_declared(), folder, client, supervised._env(folder), folder)
            finally:
                client.close()
        failed = [e.said for e in got if not e.answers]
        if failed:
            raise ServerError("; ".join(failed))

    def restart_instance(self, home: str) -> None:
        """The home's agent service, context service and platform -- those that run -- started again on the code on
        disk (supervised.py's `restart`: the agents go on, taken back as it starts), each reading its databases'
        paths anew. ServerError: one did not start again (what it said, said above)."""
        from galaxia.core.clients import supervisor as sv
        from . import supervised
        if sv.running(home) is None:
            return
        client = sv.connect(home)
        try:
            running = {p["name"] for p in client.list() if p["state"] in ("running", "waiting")}
        finally:
            client.close()
        what = [name for name in ("agents", "context", supervised.WEB) if name in running]
        if what and supervised.restart(home, what, None, None, False) != 0:
            raise ServerError(f"{', '.join(what)}: not every one started again (said above)")


def serving(folder: str, but: Optional[str] = None) -> List[Dict[str, str]]:
    """(module doc) The instances connected to the server's router now, `but` left out."""
    from galaxia.core.router import server as router
    from galaxia.utils import rpc
    sock = homes.router_socket(folder)
    if not os.path.exists(sock):
        return []
    try:
        client = rpc.Client(sock, interface=router.interface(), timeout=5, reconnect=False, name="server-stop")
        try:
            got = client.call("instances", {}, timeout=5)
        finally:
            client.close()
    except rpc.Error:
        return []
    return [{"id": str(i.get("id")), "name": str(i.get("name") or i.get("id")), "home": str(i.get("home") or "")}
            for i in got.get("instances") or [] if i.get("connected") and str(i.get("id")) != (but or "")]


def _free_port(start: int = 4200, end: int = 4300) -> int:
    import socket
    for port in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise ServerError(f"no free port from {start} to {end - 1}: give one (--port)")


def add(folder: str, server: str, port: Optional[int] = None, start: bool = True) -> str:
    """(module doc) -> the new instance's folder."""
    import subprocess
    folder = os.path.abspath(os.path.expanduser(folder))
    if os.path.exists(folder) and os.listdir(folder):
        raise ServerError(f"{folder} is there already and not empty: give a new folder for the instance")
    if not homes.is_server(server):
        raise ServerError(f"{server} is not a server's folder")
    os.makedirs(folder, exist_ok=True)
    homes.point_data(folder, server)
    say(f"made the instance {os.path.basename(folder)} of {server} at {folder}")
    if not start:
        say(f"start it with: galaxia --home {folder} start")
        return folder
    port = port or _free_port()
    argv = [sys.executable, "-m", "galaxia.cli", "--home", folder, "start", "--port", str(port), "--no-open"]
    env = {k: v for k, v in os.environ.items() if k != "GALAXIA_HOME"}
    if subprocess.run(argv, env={**env, "GALAXIA_HOME": folder}).returncode != 0:
        raise ServerError(f"the instance at {folder} did not start: `galaxia --home {folder} start` says why")
    return folder


class Instances:
    """(step 45) The server's agents.db's `instances` (step 43's I1), as removing an instance on another machine drops its
    row and puts it back where the stop is refused (core/machines/remote.py's Remote has no database code of its own):
    through the server's database service."""
    COLUMNS = ("id", "name", "home", "machine", "first_seen", "started_at")

    def __init__(self, folder: str):
        self.folder = folder

    def _conn(self) -> Any:
        from galaxia.core import home as homes
        from galaxia.core.db import client as dbc
        path = homes.agents_db(self.folder)
        if not os.path.exists(path):
            return None
        return dbc.connect(path, home=self.folder, isolation_level=None, name="agents.db")

    def drop(self, instance: str) -> Optional[Dict[str, Any]]:
        conn = self._conn()
        if conn is None:
            return None
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'instances'").fetchone():
                    return None
                row = conn.execute(f"SELECT {', '.join(self.COLUMNS)} FROM instances WHERE id = ?", (instance,)).fetchone()
                if row is not None:
                    conn.execute("DELETE FROM instances WHERE id = ?", (instance,))
            finally:
                conn.execute("COMMIT")
            return dict(zip(self.COLUMNS, row)) if row is not None else None
        finally:
            conn.close()

    def left(self, instance: str) -> Tuple[int, int]:
        """(step 45) What a removed instance leaves in the list: its agents (sessions it started) and its app windows
        still open (opened by it -- app_opened's `galaxia` -- and not closed since), each closed or discarded from any
        instance from then on -> (agents, app windows); (0, 0) where they can't be read."""
        from galaxia.core import home as homes
        from galaxia.core.db import client as dbc
        agents = apps = 0
        for path, sql in (
                (homes.agents_db(self.folder), "SELECT count(*) FROM sessions WHERE instance = ?"),
                (homes.log_db(self.folder),
                 "SELECT count(DISTINCT o.p_instance) FROM events o WHERE ifnull(o.p_channel, '') = '' AND "
                 "o.event_type_id = (SELECT event_type_id FROM event_types WHERE name = 'app_opened') AND "
                 "json_extract(o.payload_json, '$.galaxia') = ?1 AND NOT EXISTS (SELECT 1 FROM events c WHERE "
                 "ifnull(c.p_channel, '') = '' AND c.event_type_id = (SELECT event_type_id FROM event_types WHERE "
                 "name = 'app_closed') AND c.p_instance = o.p_instance AND c.row_id > o.row_id)")):
            if not os.path.exists(path):
                continue
            conn = dbc.connect(path, read_only=True, home=self.folder, name=os.path.basename(path))
            try:
                n = conn.execute(sql, (instance,)).fetchone()[0]
            except Exception:  # noqa: BLE001 - not read: said as none
                n = 0
            finally:
                conn.close()
            if path.endswith("agents.db"):
                agents = n
            else:
                apps = n
        return agents, apps

    def put(self, row: Dict[str, Any]) -> None:
        conn = self._conn()
        if conn is None:
            return
        try:
            conn.execute(f"INSERT OR IGNORE INTO instances ({', '.join(self.COLUMNS)}) VALUES "
                         f"({', '.join('?' * len(self.COLUMNS))})", [row.get(k) for k in self.COLUMNS])
        finally:
            conn.close()


def remote(folder: str, start: bool = True) -> Any:
    """(module doc) The server's instances on other machines, their steps said on this terminal."""
    from galaxia.core.clients import supervisor as sv
    from galaxia.core.machines import remote as remotes

    def ensured() -> bool:
        if not start and sv.running(folder) is None:
            return True
        return ensure(folder)
    return remotes.Remote(folder, ensure=ensured, instances=Instances(folder))


def _remote(args: Any, home: str, folder: str) -> int:
    """`galaxia server add --on | remove | update` (module doc)."""
    from galaxia.core.machines import remote as remotes
    try:
        if args.what == "add":
            scope = remotes.scope_of([g for g in (args.groups or "").split(",") if g.strip()], args.whole)
            say(f"making a Galaxia instance of the server at {folder} on {args.on}, at {args.path} there")
            got = remote(folder, start=not args.no_start).add(
                args.path, args.on, scope, port=args.port, name=args.name, code=args.code, start=not args.no_start,
                near=home)
            say(f"the instance {got['name']} on {got['machine']}: "
                + (f"its platform answers at {got['address']} there" if got.get("address") else
                   f"made, not started (galaxia server update {got['name']} starts it)"))
            return 0
        if not args.path:
            say(f"{args.what}: name the instance (galaxia server status lists them)")
            return 2
        if args.what == "remove":
            got = remote(folder, start=False).remove(args.path, purge=args.purge, force=args.force)
            say(f"the instance {got['name']} on {got['machine']} is no longer the server's"
                + ("" if args.purge else f": its folders stay there ({got['home']}, {got['code']})"))
            return 0
        got = remote(folder).update(args.path, full=args.full)
        say(f"the instance {got['name']} on {got['machine']} runs this checkout's code"
            + (f" (at {str(got.get('commit'))[:8]})" if got.get("commit") else ""))
        return 0
    except remotes.RemoteError as exc:
        say(str(exc))
        return 1


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="galaxia server", description="A split home's server: the folder holding the home's data, run by a "
        "supervisor of its own with the log service (and the database service in it) and db-watch alone (DESIGN.md, "
        "step 42). Its instance -- the home -- runs the rest: `galaxia start` starts its server first.")
    ap.add_argument("what", choices=("start", "stop", "status", "split", "join", "add", "remove", "update"),
                    help="start: its supervisor and services, each unless it runs; stop: them ended (the instance's "
                         "agents go on; refused while other instances use it, unless --force); status: what runs "
                         "there; split: a whole home's data moved to a server's folder beside it, the home its "
                         "instance; join: the data moved back, the home whole again; add: another instance of the "
                         "server, in a new folder (the path), started -- with --on, on another machine; remove, "
                         "update: an instance on another machine, by its name")
    ap.add_argument("path", nargs="?", help="add: the new instance's folder (with --on: its home there); remove, "
                                            "update: the instance's name")
    ap.add_argument("--on", help="add: the machine the instance is made on (one `galaxia machines list` lists)")
    ap.add_argument("--groups", help="add --on: the groups whose data the instance holds, separated by commas")
    ap.add_argument("--whole", action="store_true", help="add --on: every group's data copied to that machine (your "
                                                         "call: nothing is copied by default)")
    ap.add_argument("--name", help="add --on: the instance's name (default: its home's folder name)")
    ap.add_argument("--code", help="add --on: where Galaxia's code goes there (default: <home there>-code)")
    ap.add_argument("--purge", action="store_true", help="remove: its home and code folder there removed too")
    ap.add_argument("--full", action="store_true", help="update: even where Galaxia's supervisor changed -- every "
                                                        "agent of the instance ends")
    ap.add_argument("--port", type=int, help="add: where its platform listens (default: the first free from 4200)")
    ap.add_argument("--no-start", action="store_true", help="add: made, not started")
    ap.add_argument("--force", action="store_true", help="stop: even while other instances use the server; remove: "
                                                         "even where it can't be stopped there")
    ap.add_argument("--to", help="split: the server's folder (default: <home>-server; new or empty, on the home's disk)")
    ap.add_argument("--folder", help="the server's folder (default: the home's data folder, where the home is an "
                                     "instance)")
    ap.add_argument("--home", help="Galaxia's home (default: GALAXIA_HOME, or ~/.galaxia)")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    home = os.path.abspath(os.path.expanduser(args.home)) if args.home else homes.galaxia_home()
    if args.what in ("split", "join"):
        from . import split
        try:
            if args.what == "split":
                return split.split(home, args.to, Live(), say)
            return split.join(home, Live(), say)
        except (ServerError, RuntimeError) as exc:
            say(f"{exc} -- what was moved stays where it now is: `galaxia server status` and `galaxia status` say "
                f"what runs")
            return 1
    try:
        folder = folder_of(home, args.folder)
        if args.what in ("remove", "update") or (args.what == "add" and args.on):
            return _remote(args, home, folder)
        if args.groups or args.whole or args.name or args.code:
            say("--groups, --whole, --name and --code go with --on: an instance on another machine")
            return 2
        if args.what == "add":
            if not args.path:
                say("add: give the new instance's folder (galaxia server add <folder>)")
                return 2
            add(args.path, folder, args.port, start=not args.no_start)
            return 0
        if args.what == "status":
            print("\n".join(lines(folder)))
            return 0 if runs(folder) else 1
        if args.what == "start":
            from galaxia.core.clients import supervisor as sv
            ran = runs(folder)
            if not ensure(folder):
                return 1
            if ran:
                say(f"the server runs at {folder} (its supervisor pid {sv.running(folder)})")
            return 0
        from galaxia.core.clients import supervisor as sv
        pid = sv.running(folder)
        if pid is None:
            say(f"no server runs at {folder}")
            return 0
        own = homes.home_id(home) if homes.is_instance(home) else None
        others = serving(folder, own)
        if others and not args.force:              # (I6: their data and router would go from under them)
            say(f"not stopped: the server at {folder} serves other Galaxia instances now -- "
                + ", ".join(f"{i['name']} (at {i['home']})" for i in others)
                + ". Stop them first (galaxia --home <it> stop --all), or give --force")
            return 1
        if not stop(folder):
            say(f"the server's supervisor (pid {pid}) did not end in {STOP_WAIT:g} s")
            return 1
        mine = homes.is_instance(home) and os.path.realpath(homes.data(home)) == os.path.realpath(folder)
        say(f"stopped the server at {folder}: its log service and db-watch"
            + ("; the instance's agents go on running, what they write to the log tried again for a while, then "
               "refused, until it runs again (galaxia server start)" if mine and sv.running(home) is not None else ""))
        return 0
    except (ServerError, RuntimeError) as exc:
        say(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
