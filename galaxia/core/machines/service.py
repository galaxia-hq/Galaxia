"""The machines service (DESIGN.md, "Step 23", 5): the machines other than the home (<home>/machines.json: store.py),
and a link kept up to each. Standard library, galaxia.core and galaxia.utils alone.

    python -P -m galaxia.core.machines.service --home <Galaxia's home> --socket <path>

DECLARED (`declared()`): core's service "machines", needing none, restarted if it dies; `galaxia start` starts it with
the rest (galaxia/cli/supervised.py). With no machine listed it holds nothing but its socket.

ITS INTERFACE: utils/rpc's, machines.json (its client generated beside it, machines_client.py): add, remove, list,
state, watch (a feed: each machine's State, then each change); and (1.1) machines added and removed by kind, as jobs
(jobs.py): create, delete, jobs, answer, details -- what it made for each kept in <home>/machines_made.json (made.py);
and (1.2, step 27) a Galaxia home started on a machine listed, as a job too (servers.py): serve, unserve, servers --
each kept in <home>/servers.json; and (1.3, step 27.3) this machine lent to such a home, and taken back: lend, unlend;
and (1.4, "Step 25", 1, "Trouble") a machine's link tried again at once: retry; and (1.5, step 32.1) a home running on
a machine joined, for this machine to be its client: join -- and each machine said to be a client that dialed in
(`dialed`: reached the way back) or one this home reaches itself.

THE WAY BACK (27.3). A channel a machine's far end opens (its run/back.sock: galaxia/core/link/back.py) is a command
the home on that machine runs here -- answered (Machine's `back`) only while this machine is lent to it (servers.py's
LENDING), its environment this service's less GALAXIA_* and AG_*; refused otherwise. Taking it back ends each such
command at once.

A MACHINE'S LINK. For each machine listed it keeps a link up (Machine): runs its `reach` -- the command that runs a
Python 3 there, given -I -S -q -i so that it runs each line as it comes --, sends the loader and, where the machine has
not this version, the bundle (bundle.py, loader.py), whose far end starts the machine's supervisor if none runs (with
the home's owner token) and says hello; then carries every connection to run/machines/<name>/supervisor.sock over the
pipe (galaxia/core/link). A link that ends -- its pipe closed, nothing heard for a while, its reach failed -- is tried
again with backoff (BACKOFF: 1 s, doubling to 60, from 1 s again after a link that held STEADY s); meanwhile the
machine is `unreachable` since then, and its supervisor there and what it runs run on. Its reach's standard error, and
what its far end says, go to the home's logs/machines/<name>.log.

ITS TROUBLE, SAID (1.4). A try that fails keeps in the machine's state what its reach wrote to that log during the try
(`said`: causes.py's lines of it, the reach's own words alone, what looks like a secret cut out), the cause they name in
plain words where it is one known (`hint`), and when it is tried next (`next`; none while a try is on). `retry` wakes
the backoff's wait: tried at once, its backoff from BACKOFF's first again -- as the service's stop wakes it.

ITS STOP is quick: a `watch` ends as the server stops (its client follows it again once the service is back), where it
would hold the server's graceful stop -- each request read answered first -- for all its STOP_WAIT, and have the
supervisor kill it (an update's restart waited 10 s on it each time); a link still starting has its reach ended first,
so that the start's wait on its pipe ends with it (Machine's `close`).

WHO MAY DO WHAT THERE. A connection to a machine's socket says hello as it would to the home's supervisor, with its
token; the near end asks the home's supervisor whose that is (`whois`) and says hello to the machine's supervisor as its
owner acting as that client (`hello {as, connect}`) -- with the owner's token there, which its far end read -- so a
client reaches there what it started there, and no more, as on the home; the home's owner, everything. A token the
home's supervisor does not know is refused, as one that is not a token, before anything reaches the machine.
"""

import errno
import json
import os
import queue
import shutil
import signal
import socket
import subprocess
import threading
import time
from typing import Any, Dict, Iterator, List, Optional, Sequence

from galaxia.core import home as homes
from galaxia.core.clients import supervisor as sv
from galaxia.core.link import back as way_back
from galaxia.core.link import link as near
from galaxia.core.services import Service as Declared
from galaxia.core.services import process
from galaxia.utils import rpc

from . import bundle, causes, store
from .jobs import Jobs
from .made import Made
from .runner import Runner
from .servers import Servers

NAME = "machines"                   # its name in the supervisor
SOCKET = homes.MACHINES_SOCKET      # in the home's run/
LOG = "machines.log"                # in the home's logs/
INTERFACE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "machines.json")
BACKOFF = (1.0, 60.0)               # a link tried again after the first, doubling to the second
STEADY = 60.0                       # a link that held this long: the next tried after BACKOFF's first again
START_WAIT = 10.0                   # how long `ensure` waits for it to answer
STOP_WAIT = 10.0
HELLO_WAIT = 10.0                   # how long a connection to a machine's socket has to say hello
END_WAIT = 3.0                      # a reach told to end (its stdin closed, then SIGTERM): how long before SIGKILL


def say(text: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} machines {os.getpid()}: {text}", flush=True)


def _line(obj: Dict[str, Any]) -> bytes:
    return json.dumps(obj, separators=(",", ":")).encode() + b"\n"


#: (27.3) what a command the way back runs here does not inherit: what ties this service to its own home
NOT_LENT = ("GALAXIA_", "AG_")


def _lent_env() -> Dict[str, str]:
    """The environment a command the way back runs here gets: this service's, less what names its own home -- what it
    runs is another home's."""
    return {k: v for k, v in os.environ.items() if not k.startswith(NOT_LENT)}


class Machine:
    """One machine listed: its socket on the home, its link kept up, its state (module doc)."""

    def __init__(self, owner: "Machines", entry: store.Entry):
        self.owner, self.entry, self.name = owner, entry, entry["name"]
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.link: Optional[near.Link] = None
        self.proc: Optional[subprocess.Popen] = None
        self.token: Optional[str] = None             # its supervisor's owner's token, as its far end said
        self.backs: set = set()                      # (27.3) the way back's commands running here for it
        self.wake = threading.Event()                # (1.4) the backoff's wait woken: retry, or the stop
        self.tried: Optional[tuple] = None           # (1.4) this try's log and where its words in it began
        self.state: Dict[str, Any] = {"name": self.name, "state": "connecting", "since": time.time(), "why": None,
                                      "tries": 0, "pid": None, "started": None, "version": None, "sent": None,
                                      "python": None, "there": None, "machine": None,
                                      "said": None, "hint": None, "next": None}
        home = owner.home
        folder = homes.machine_run(home, self.name)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        self.socket = homes.machine_socket(home, self.name)
        self.listener = near.Listener(self.socket, self.admit, name=f"machine-{self.name}")
        self.thread = threading.Thread(target=self.keep, name=f"machine-{self.name}", daemon=True)
        self.thread.start()

    # -- its state

    def _set(self, **changed: Any) -> None:
        with self.lock:
            self.state.update(changed)
            now = dict(self.state)
        self.owner.changed(now)

    def current(self) -> Dict[str, Any]:
        with self.lock:
            return dict(self.state)

    # -- its link, kept up

    def keep(self) -> None:
        delay = BACKOFF[0]
        while not self.stopped.is_set():
            self.wake.clear()
            began = time.monotonic()
            self.tried = None
            try:
                why = self.once()
            except Exception as exc:  # noqa: BLE001 - one try's trouble, said; tried again
                why = f"{type(exc).__name__}: {exc}"
            if self.stopped.is_set():
                break
            held = time.monotonic() - began
            if held >= STEADY:
                delay = BACKOFF[0]
            words = self._words()
            told = dict(why=why, said=causes.said(words) or None, hint=causes.hint(words, why),
                        next=time.time() + delay)
            if self.current()["state"] != "unreachable":
                self._set(state="unreachable", since=time.time(), **told)
            else:
                self._set(**told)
            say(f"{self.name}: unreachable ({why}); tried again in {delay:g} s")
            if self.wake.wait(delay):
                if self.stopped.is_set():
                    break
                say(f"{self.name}: tried again now, as asked")
                delay = BACKOFF[0]
                continue
            delay = min(BACKOFF[1], delay * 2)

    def retry(self) -> Dict[str, Any]:
        """(1.4) Its link tried at once, where it is down and waits out its backoff (one being tried, or up: nothing
        to do) -> its state."""
        now = self.current()
        if now["state"] != "reachable" and now["next"] is not None:
            self.wake.set()
        return now

    def _words(self) -> str:
        """What its reach wrote to its log during the try just ended (its last causes.READ_BYTES): '' for none."""
        if self.tried is None:
            return ""
        path, began = self.tried
        try:
            with open(path, "rb") as fh:
                end = fh.seek(0, os.SEEK_END)
                fh.seek(max(began, end - causes.READ_BYTES))
                return fh.read().decode("utf-8", "replace")
        except OSError:
            return ""

    def once(self) -> str:
        """One link: its reach started, the far end started through it, its connections carried until it ends ->
        why it ended."""
        self._set(tries=self.current()["tries"] + 1, next=None)
        logs = os.path.join(homes.logs(self.owner.home), "machines")
        os.makedirs(logs, exist_ok=True)
        argv = bundle.command(self.entry["reach"])
        with open(os.path.join(logs, f"{self.name}.log"), "ab") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} machines: {' '.join(argv[:-4])} ...\n".encode())
            log.flush()
            self.tried = (log.name, log.tell())
            try:
                proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                                        close_fds=True, cwd=self.owner.home, start_new_session=True)
            except OSError as exc:
                return f"its reach did not start: {exc}"
        self.proc = proc
        assert proc.stdin is not None and proc.stdout is not None
        try:
            hello, leftover, done = bundle.start(proc.stdin.fileno(), proc.stdout.fileno(), self.entry["home"],
                                                 self.owner.owner_token())
        except bundle.Failed as exc:
            self._end(proc)
            code = proc.poll()
            return f"its far end did not start: {exc}" + (f" (its reach ended: {code})" if code else "")
        link = near.Link(proc.stdout.fileno(), proc.stdin.fileno(), leftover, name=f"machine-{self.name}",
                         opener=self.back)
        with self.lock:
            self.link, self.token = link, str(hello["token"])
        link.start()
        self._set(state="reachable", since=time.time(), why=None, pid=hello.get("pid"),
                  started=bool(hello.get("started")), version=done["version"], sent=done["sent"],
                  python=done["python"], there=done["home"], machine=hello.get("machine"), said=None, hint=None,
                  next=None)
        say(f"{self.name}: reachable -- its supervisor pid {hello.get('pid')} "
            f"({'started now' if hello.get('started') else 'running'}), bundle {done['version']}"
            f" ({'sent' if done['sent'] else 'there already'})")
        while not link.wait(0.5):
            if self.stopped.is_set():
                link.stop("its machine was removed")
                link.wait(5.0)
                break
        why = link.why or "the link ended"
        with self.lock:
            self.link = None
        self._end(proc)
        if proc.poll():
            why += f" (its reach ended: {proc.poll()})"
        return why

    def _end(self, proc: subprocess.Popen) -> None:
        """Its reach ended: its stdin closed (the far end's pipe's end), then SIGTERM, then SIGKILL -- each to its
        whole process group (its own session): a reach may be a wrapper whose child holds the pipes (`gcloud compute
        ssh` runs `ssh`), which would otherwise outlive it and keep the link up."""
        for pipe in (proc.stdin, proc.stdout):
            try:
                if pipe is not None:
                    pipe.close()
            except OSError:
                pass
        for sig in (None, signal.SIGTERM, signal.SIGKILL):
            if sig is not None:
                try:
                    os.killpg(proc.pid, sig)
                except OSError:
                    pass
            try:
                proc.wait(END_WAIT)
                return
            except subprocess.TimeoutExpired:
                continue

    # -- the way back (27.3)

    def back(self, to: Any) -> Any:
        """A channel its far end opened: the way back (galaxia/core/link/back.py) -- a command run here for the home
        on that machine, only while this machine is lent to it (servers.py's LENDING) -> (its socket, connecting).
        OSError: refused."""
        if to != "back":
            raise OSError(errno.EINVAL, f"this end connects nothing to {to!r}")
        if self.stopped.is_set() or not self.owner.lends(self.name):
            raise OSError(errno.EPERM, f"this machine is not lent to the Galaxia home on {self.name} (Settings -> "
                                       "Machines lends it)")
        here, there = socket.socketpair()
        runner = way_back.Runner(there, env=_lent_env(), on_end=self._back_ended)
        with self.lock:
            self.backs.add(runner)
        runner.start()
        return here, False

    def _back_ended(self, runner: Any) -> None:
        with self.lock:
            self.backs.discard(runner)

    def end_backs(self) -> int:
        """What the way back runs here for it ended now -> how many."""
        with self.lock:
            backs, self.backs = list(self.backs), set()
        for r in backs:
            r.stop()
        return len(backs)

    def close(self) -> None:
        """Its link closed and its socket on the home removed (removed, or the service's end) -- a link still starting
        (its far end not said hello yet: an ssh that hangs) its reach's process group told to end first, its pipes
        left open here: their end wakes the start's wait on them (bundle's `_ready`), where closing them here would
        not -- a selector stops watching a file closed under it, and waits on to its START_WAIT."""
        self.stopped.set()
        self.wake.set()
        with self.lock:
            link, proc = self.link, self.proc
        if link is not None:
            link.stop("its machine was removed")
        elif proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                pass
        self.listener.close()
        self.end_backs()
        self.thread.join(15.0)
        if proc is not None and proc.poll() is None:
            self._end(proc)

    # -- who may do what there

    def admit(self, conn: Any) -> None:
        """A connection to its socket: its hello read, its token's client asked of the home's supervisor, and said
        hello to the machine's supervisor as that client, through the link (module doc) -- or refused."""
        try:
            line, rest = near.read_line(conn, HELLO_WAIT)
        except EOFError:
            conn.close()
            return
        try:
            hello = json.loads(line)
        except ValueError:
            hello = None
        rid = hello.get("id") if isinstance(hello, dict) else None

        def refuse(words: str) -> None:
            try:
                conn.sendall(_line({"id": rid, "error": words}))
            except OSError:
                pass
            conn.close()
        if not isinstance(hello, dict) or hello.get("op") != "hello":
            return refuse("say hello first, with a token")
        try:
            who = self.owner.whois(str(hello.get("token") or ""))
        except (sv.Refused, OSError) as exc:
            return refuse(f"the home's supervisor did not say whose the token is: {exc}")
        if who["client"] is None:
            return refuse("not a token of the home's supervisor's")
        acting = hello.get("as")
        if who["client"] == "owner":
            as_client, may_connect = acting, hello.get("connect") is True
        elif acting is not None:
            return refuse("only the owner says hello as another client")
        else:
            as_client, may_connect = who["client"], bool(who["connect"])
        with self.lock:
            link, token, state = self.link, self.token, dict(self.state)
        if link is None or link.ended.is_set() or not token:
            since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(state["since"]))
            return refuse(f"machine {self.name} is {state['state']} since {since}"
                          + (f": {state['why']}" if state.get("why") else ""))
        said: Dict[str, Any] = {"id": rid, "op": "hello", "token": token}
        if as_client is not None:
            said.update({"as": as_client, "connect": may_connect})

        def refusal(error: str) -> bytes:
            return _line({"id": rid, "error": f"machine {self.name}'s supervisor: {error}"})
        link.channel(conn, "supervisor", _line(said) + rest, refusal)


class Machines:
    """machines.json's ops (machines_client.Handlers), and each machine listed kept (module doc). `runner`: what runs
    the commands of an add or a remove by kind (a test's own)."""

    def __init__(self, home: str, runner: Any = None):
        self.home = home
        self.lock = threading.Lock()
        self.machines: Dict[str, Machine] = {}
        self.watchers: List["queue.Queue[Dict[str, Any]]"] = []
        self.client_lock = threading.Lock()
        self._client: Optional[sv.Client] = None
        self.server: Optional[rpc.Server] = None     # (what serves it, once it does: its `stopping` ends a watch)
        folder = os.path.dirname(homes.machine_run(home, "x"))
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        try:
            listed = store.load(home)
        except ValueError as exc:
            say(f"no machine kept: {exc}")
            listed = []
        for entry in listed:
            try:
                self._keep(entry)
            except OSError as exc:                   # (its socket not made: said, the others kept)
                say(f"{entry['name']} not kept: {exc}")
        say(f"keeping {len(listed)} machine{'s' if len(listed) != 1 else ''}"
            + (f": {', '.join(e['name'] for e in listed)}" if listed else ""))
        self.made = Made(home)
        if self.made.carried:
            say(f"{self.made.carried} machine{'s' if self.made.carried != 1 else ''} the Sandboxes app added carried "
                f"over into {self.made.path}")
        self.work = Jobs(self, runner or Runner(), self.made)
        self.served = Servers(self.work, home, on_unlent=self._unlent)

    def _keep(self, entry: store.Entry) -> Machine:
        m = Machine(self, entry)
        with self.lock:
            self.machines[entry["name"]] = m
        self.changed(m.current())
        return m

    def owner_token(self) -> Optional[str]:
        try:
            with open(homes.supervisor_token(self.home), encoding="utf-8") as fh:
                return fh.read().strip() or None
        except OSError:
            return None

    def whois(self, token: str) -> Dict[str, Any]:
        """Whose `token` is, as the home's supervisor says (its owner's client, connected again if lost)."""
        with self.client_lock:
            client = self._client
            if client is None or client.lost is not None:
                client = self._client = sv.connect(self.home)
        return client.whois(token)

    def changed(self, state: Dict[str, Any]) -> None:
        with self.lock:
            watchers = list(self.watchers)
        for q in watchers:
            q.put(dict(state))

    # -- the ops (machines.json)

    def add(self, name: str, reach: Sequence[str], home: str = store.DEFAULT_HOME, client: bool = False
            ) -> store.Entry:
        try:
            entry = store.add(self.home, name, list(reach), home, client)
        except ValueError as exc:
            raise rpc.Refused(str(exc)) from None
        try:
            self._keep(entry)
        except OSError as exc:
            store.remove(self.home, name)
            raise rpc.Refused(f"{name}'s socket on the home: {exc}") from None
        say(f"{name} added: {' '.join(entry['reach'])}, its home there {entry['home']}")
        return entry

    def remove(self, name: str) -> bool:
        listed = store.remove(self.home, name)
        with self.lock:
            m = self.machines.pop(name, None)
        if m is not None:
            m.close()
            shutil.rmtree(homes.machine_run(self.home, name), ignore_errors=True)
            self.changed(dict(m.current(), state="unreachable", since=time.time(), why="removed"))
            say(f"{name} removed: what runs there runs on")
        return listed or m is not None

    def list(self) -> List[store.Entry]:
        return [dict(e, dialed=store.dialed(e)) for e in store.load(self.home)]

    def listed(self) -> Dict[str, Dict[str, Any]]:
        """Each machine listed, by name: its entry and its link's state (jobs.py's view of the list)."""
        with self.lock:
            states = {name: m.current() for name, m in self.machines.items()}
        return {e["name"]: {**(states.get(e["name"]) or {"state": "connecting"}), **e} for e in store.load(self.home)}

    # -- by kind, as jobs (jobs.py)

    def create(self, name: str, kind: str, fields: Optional[Dict[str, Any]] = None, folder: Optional[str] = None,
               to: Optional[str] = None, home: str = store.DEFAULT_HOME) -> Dict[str, Any]:
        return self.work.create(name, kind, fields or {}, folder, to, home)

    def delete(self, name: str) -> Dict[str, Any]:
        return self.work.delete(name)

    def jobs(self) -> List[Dict[str, Any]]:
        return self.work.jobs()

    def answer(self, job: str, choice: str, folder: Optional[str] = None) -> Dict[str, Any]:
        return self.work.answer(job, choice, folder)

    def details(self) -> List[Dict[str, Any]]:
        return self.work.details()

    # -- a Galaxia home on a machine (servers.py, step 27)

    def serve(self, name: str, home: Optional[str] = None, port: Optional[int] = None,
              to: Optional[str] = None) -> Dict[str, Any]:
        return self.served.serve(name, home, port, to)

    def unserve(self, name: str) -> Dict[str, Any]:
        return self.served.unserve(name)

    def servers(self) -> List[Dict[str, Any]]:
        return self.served.servers()

    def join(self, name: str, home: Optional[str] = None, code: Optional[str] = None) -> Dict[str, Any]:
        return self.served.join(name, home, code)

    # -- this machine lent to a home on a machine (servers.py's LENDING, 27.3)

    def lend(self, name: str, named: Optional[str] = None) -> Dict[str, Any]:
        return self.served.lend(name, named)

    def unlend(self, name: str) -> Dict[str, Any]:
        return self.served.unlend(name)

    def lends(self, name: str) -> bool:
        return self.served.lent(name)

    def _unlent(self, name: str) -> None:
        with self.lock:
            m = self.machines.get(name)
        ended = m.end_backs() if m is not None else 0
        if ended:
            say(f"{name}: no longer lent -- {ended} command{'s' if ended != 1 else ''} it ran here ended")

    def retry(self, name: str) -> Dict[str, Any]:
        """(1.4) Machine `name`'s link tried at once (Machine's `retry`) -> its state as it was asked."""
        with self.lock:
            m = self.machines.get(name)
        if m is None:
            raise rpc.NotFound(f"no machine {name} is listed")
        return m.retry()

    def state(self, name: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.lock:
            kept = list(self.machines.values())
        if name is not None:
            kept = [m for m in kept if m.name == name]
            if not kept:
                raise rpc.NotFound(f"no machine {name} is listed")
        return [m.current() for m in kept]

    def watch(self) -> Iterator[Dict[str, Any]]:
        request = rpc.current()
        q: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        with self.lock:
            self.watchers.append(q)
            kept = list(self.machines.values())
        try:
            for m in kept:
                yield m.current()
            while (request is None or not request.stopped()) and not self.stopping():
                try:
                    yield q.get(timeout=1.0)
                except queue.Empty:
                    continue
        finally:
            with self.lock:
                if q in self.watchers:
                    self.watchers.remove(q)

    def stopping(self) -> bool:
        """Whether the server serving it is stopping (module doc, "its stop")."""
        return self.server is not None and self.server.stopping

    def close(self) -> None:
        with self.lock:
            kept, self.machines = list(self.machines.values()), {}
        for m in kept:
            m.close()
        with self.client_lock:
            if self._client is not None:
                self._client.close()


_interface: Optional[rpc.Interface] = None


def interface() -> rpc.Interface:
    global _interface
    if _interface is None:
        _interface = rpc.Interface.load(INTERFACE_FILE)
    return _interface


def declared() -> Declared:
    """The machines service as core/services runs it: needing none, restarted if it dies."""
    return Declared(NAME, "galaxia.core.machines.service", SOCKET, needs=(), restart="always", stop_wait=STOP_WAIT,
                    log=LOG, labels={"kind": "machines"}, start_wait=START_WAIT)


def main(argv: Optional[List[str]] = None) -> int:
    made: List[Machines] = []

    def handlers(started: process.Started) -> Machines:
        made.append(Machines(started.home))
        return made[-1]
    try:
        return process.main(interface(), handlers, argv, name=NAME, stop_wait=STOP_WAIT,
                            served=lambda started, server: setattr(made[-1], "server", server))
    finally:
        for m in made:
            m.close()


if __name__ == "__main__":
    import sys
    sys.exit(main())
