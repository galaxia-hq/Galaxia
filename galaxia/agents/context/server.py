"""The context server, one per home (DESIGN.md, "Steps 16-21", 3.3): the context manager's server for every harness of
the home at once, on a Unix socket, `run/context.sock` (galaxia/core/home.py's `context_socket`). The hook servers'
clients and pi's and opencode's plugins connect to it (galaxia/agents/context/client/ag_client.py, ag_client.ts:
GALAXIA_CONTEXT_SOCKET), where each started servers of its own over stdio before. The agent service starts it through
the supervisor (`ensure`), which starts it again if it dies; a client of one gone answers its calls `{"error"}`, the
harness's own messages going through.

    python -P -m galaxia.agents.context.server --home <Galaxia's home>

The same JSON-lines messages as ag's server (galaxia/agents/context/worker/: its ops, `build` and `gap` among them), each
connection's answered with its own ids in whatever order they are ready. Each group's requests are answered by a
worker of the group's own -- ag's server over stdio, started on the group's first request (ag_client's AgClient, as a
hook server started one per group before), let go of after IDLE unused -- whose lanes run the group's conversations
side by side, one at a time each. So it is serialized per group and per conversation with no process-wide lock, and
the groups' builds run in processes of their own: in one interpreter, four groups calling at once took 117 ms a call
where one took 10 (Python's lock, and SQLite's connections in one process, taken in turn). Its workers write events
through the home's log service (GALAXIA_LOG_SOCKET, named here whatever the spec it was started with says: one of an
agent service from before step 19's): while it is down, a call's insert fails at once and the call is answered
{"error"}, built from nothing -- the harness's own messages go out, the worker's log says why. This process only routes -- an
asyncio loop, one thread -- each line as it came, its id put in place (HEAD, TAIL), never parsed whole.
"""

import argparse
import asyncio
import json
import os
import re
import signal
import socket
import sys
import time
from typing import Any, Dict, List, Optional, Set, Tuple, cast

from galaxia.agents.model.plain import as_object
from galaxia.core import home as homes

NAME = "context"                   # its name in the supervisor
LOG = "context-server.log"         # in the home's logs/
ENV = "GALAXIA_CONTEXT_SOCKET"     # where a harness's client finds it (ag_client.py, ag_client.ts)
START_WAIT = 3.0                   # how long `ensure` waits for one it started to answer, at most: the agent service's
#                                    start waits on it no longer (its clients answer {"error"} until it does)
STOP_WAIT = 10.0                   # how long the supervisor gives it to answer what it has, at its stop
IDLE = 600.0                       # a group's worker unused this long is let go of (started again on its next request)
LIMIT = 1 << 30                    # the longest line: a whole history, as JSON
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


def say(text: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} context server {os.getpid()}: {text}", flush=True)


# -------------------------------------------------------------------------------------------- started by the service


def ensure(home: str) -> Optional[str]:
    """The home's context server started through the supervisor this process holds its processes through, unless it
    runs, and waited for until it answers; its socket then named in this process's environment (ENV), which the
    harnesses it launches and their hook servers inherit. -> what to say of it, or None (no supervisor here)."""
    from galaxia.core.clients import supervisor as sv
    client = sv.current()
    if client is None:
        return None
    path = homes.context_socket(home)
    listed = next((p for p in client.list() if p["name"] == NAME), None)
    started = ""
    if listed is None or listed["state"] == "exited":
        if listed is not None:
            client.collect(NAME)
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        env = sv.without_own(dict(os.environ))
        env["PYTHONPATH"] = os.pathsep.join([root] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep)
                                                      if p and p != root])
        env.update(GALAXIA_HOME=home)
        env.pop(ENV, None)
        got = client.start({"name": NAME, "argv": [sys.executable, "-P", "-m", "galaxia.agents.context.server",
                                                   "--home", home],
                            "env": env, "cwd": home, "restart": "always", "stop_wait": STOP_WAIT,
                            "log": os.path.join(homes.logs(home), LOG), "labels": {"kind": "context_server"}})
        started = f" (started, pid {got['pid']})"
    end = time.time() + START_WAIT
    while time.time() < end:
        if ping(path):
            os.environ[ENV] = path
            return f"the context server answers at {path}{started}"
        time.sleep(0.05)
    os.environ[ENV] = path                          # (it may yet: its clients answer {"error"} until it does)
    return f"the context server did not answer at {path} in {START_WAIT:g} s{started}; its log: " \
           f"{os.path.join(homes.logs(home), LOG)}"


def ping(path: str, timeout: float = 1.0) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall(b'{"id": 0, "op": "ping"}\n')
            return b"pong" in s.recv(4096)
    except OSError:
        return False


# -------------------------------------------------------------------------------------------- the router

#: A request as the clients write it, id, op and group first (ag_client.py, ag_client.ts): routed as it is, its id the
#: router's own put in place of the client's, never parsed whole -- a rewrite carries the whole history.
HEAD = re.compile(rb'^\{\s*"id"\s*:\s*(-?\d+)\s*,\s*"op"\s*:\s*"([A-Za-z_]+)"\s*,\s*"gatherer"\s*:\s*"([A-Za-z0-9._-]+)"')
#: An answer as ag's server writes it, its id last (`dict(result, id=...)`).
TAIL = re.compile(rb'"id"\s*:\s*(-?\d+)\s*\}\s*$')
STARTS = 3                         # a worker that exits this many times within a minute is not started again then


class Worker:
    """One group's worker: ag's server over stdio (`python -m galaxia.agents.context.worker`), started on first use and again
    if it has exited (but STARTS times in a minute), each request written to it with an id of its own and its answer
    sent back to the connection that asked, with the id it was asked with."""

    def __init__(self, router: "Router", group: str):
        self.router, self.group = router, group
        self.proc: Optional[asyncio.subprocess.Process] = None
        self.pending: Dict[int, Tuple[Optional[asyncio.StreamWriter], Any]] = {}   # its id -> (the connection's writer,
        #                                                                            the id it asked with)
        self.starts: List[float] = []
        key = _UNSAFE.sub("_", group)[:80] or "unknown"
        self.log = os.path.join(homes.logs(router.home), "context", f"{key}.log")

    async def start(self) -> Optional[str]:
        now = time.monotonic()
        self.starts = [t for t in self.starts if now - t < 60]
        if len(self.starts) >= STARTS:
            return f"the worker of group {self.group} keeps exiting; not started again yet (its log: {self.log})"
        self.starts.append(now)
        os.makedirs(os.path.dirname(self.log), exist_ok=True)
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (root, os.environ.get("PYTHONPATH")) if p))
        with open(self.log, "ab") as log:
            try:
                self.proc = await asyncio.create_subprocess_exec(   # (a session of its own: the server's stop
                    sys.executable, "-P", "-m", "galaxia.agents.context.worker", cwd=root, env=env,   # signal is its own;
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=log, limit=LIMIT,  # its
                    start_new_session=True)       # workers end once their input does: answered what they had)
            except OSError as exc:
                return f"the worker of group {self.group} did not start: {exc}"
        asyncio.ensure_future(self.read(self.proc))
        return None

    async def send(self, writer: asyncio.StreamWriter, theirs: Any, line: bytes, own: int) -> Optional[str]:
        """`line` (its id already `own`) to the worker, started if it is not running: None, or why it was not sent."""
        if self.proc is None or self.proc.returncode is not None:
            why = await self.start()
            if why:
                return why
        proc = self.proc
        if proc is None or proc.stdin is None:
            return f"the worker of group {self.group} did not start"
        self.pending[own] = (writer, theirs)
        try:
            proc.stdin.write(line + b"\n")
            await proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError, RuntimeError) as exc:
            self.pending.pop(own, None)
            return f"the worker of group {self.group} is gone: {exc}"
        return None

    async def read(self, proc: asyncio.subprocess.Process) -> None:
        out = cast(asyncio.StreamReader, proc.stdout)      # (started with a pipe for it)
        while True:
            try:
                line = await out.readline()
            except (ValueError, asyncio.LimitOverrunError):
                continue
            if not line:
                break
            line = line.rstrip(b"\n")
            found = TAIL.search(line, max(0, len(line) - 64))      # (its end alone: a context may be MBs)
            if found:
                own = int(found.group(1))
                writer, theirs = self.pending.pop(own, (None, None))
                if writer is not None:
                    self.router.write(writer, line[:found.start(1)] + json.dumps(theirs).encode() + line[found.end(1):])
                continue
            try:
                answer = as_object(json.loads(line))
            except ValueError:
                continue
            said: Any = answer.get("id") if answer is not None else None
            writer, theirs = self.pending.pop(said, (None, None)) if answer is not None else (None, None)
            if writer is not None and answer is not None:
                self.router.write(writer, json.dumps(dict(answer, id=theirs), ensure_ascii=False).encode("utf-8"))
        code = await proc.wait()
        if self.proc is proc:
            self.proc = None
        pending, self.pending = self.pending, {}
        for writer, theirs in pending.values():
            if writer is None:
                continue
            self.router.write(writer, json.dumps({"id": theirs, "error": f"the worker of group {self.group} exited "
                                                                          f"({code}); see {self.log}"}).encode())

    async def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None and proc.returncode is None:
            try:
                if proc.stdin is not None:
                    proc.stdin.close()
                await asyncio.wait_for(proc.wait(), 10)
            except (asyncio.TimeoutError, OSError):
                proc.kill()


class Router:
    """Each request to the worker of its group (module doc), its answer back to its connection with its own id."""

    def __init__(self, home: str):
        self.home = home
        self.workers: Dict[str, Worker] = {}        # group -> its worker
        self.used: Dict[str, float] = {}             # group -> when its worker last had a request
        self.ids = 0
        self.followers: Set[asyncio.StreamWriter] = set()   # the connections that follow the context side's feed

    def write(self, writer: asyncio.StreamWriter, line: bytes) -> None:
        if not writer.is_closing():
            writer.write(line + b"\n")

    async def route(self, writer: asyncio.StreamWriter, raw: bytes) -> None:
        self.ids += 1
        own = self.ids
        head = HEAD.match(raw)
        if head:                                     # (the clients' own way: routed as it is)
            theirs, op, group = int(head.group(1)), head.group(2).decode(), head.group(3).decode()
            line = raw[:head.start(1)] + str(own).encode() + raw[head.end(1):]
        else:
            try:
                parsed: Any = json.loads(raw)
            except ValueError as exc:
                self.write(writer, json.dumps({"id": None, "error": f"not JSON: {exc}"}).encode())
                return
            request = as_object(parsed)
            if request is None:
                self.write(writer, json.dumps({"id": None, "error": "not an object"}).encode())
                return
            theirs, op, group = request.get("id"), request.get("op"), request.get("gatherer")
            if op == "ping":
                self.write(writer, json.dumps({"id": theirs, "pong": True}).encode())
                return
            if op == "follow":                       # the context side's feed (galaxia/agents/context/feed.py)
                self.followers.add(writer)
                self.write(writer, json.dumps({"id": theirs, "following": True}).encode())
                return
            if op == "changed":                      # ... one change of it, told to each follower; no answer
                said = {k: request[k] for k in ("v", "group", "what", "properties", "row", "at") if k in request}
                told = json.dumps({"changed": said}, ensure_ascii=False).encode("utf-8")
                for w in list(self.followers):
                    if w.is_closing():
                        self.followers.discard(w)
                    else:
                        self.write(w, told)
                return
            if not isinstance(group, str) or not group:
                self.write(writer, json.dumps({"id": theirs, "error": "no gatherer"}).encode())
                return
            line = json.dumps(dict(request, id=own), ensure_ascii=False).encode("utf-8")
        worker = self.workers.get(group)
        if worker is None:
            worker = self.workers[group] = Worker(self, group)
        self.used[group] = time.monotonic()
        why = await worker.send(writer, theirs, line, own)
        if why:
            self.write(writer, json.dumps({"id": theirs, "error": why}).encode())

    async def connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                try:
                    raw = await reader.readline()
                except (ValueError, asyncio.LimitOverrunError):
                    continue
                except OSError:
                    break
                if not raw:
                    break
                raw = raw.strip()
                if raw:
                    await self.route(writer, raw)
                    try:
                        await writer.drain()
                    except (OSError, RuntimeError):
                        break
        finally:
            self.followers.discard(writer)
            for worker in self.workers.values():     # what this connection asked: answered to no one
                for own, (w, _) in list(worker.pending.items()):
                    if w is writer:
                        worker.pending.pop(own, None)
            try:
                writer.close()
            except (OSError, RuntimeError):
                pass

    async def idle_out(self) -> None:
        while True:
            await asyncio.sleep(min(IDLE, 60.0))
            now = time.monotonic()
            for group, at in list(self.used.items()):
                worker = self.workers.get(group)
                if worker is not None and now - at > IDLE and not worker.pending:
                    del self.workers[group]
                    self.used.pop(group, None)
                    await worker.stop()

    async def close(self) -> None:
        await asyncio.gather(*(w.stop() for w in self.workers.values()), return_exceptions=True)
        self.workers.clear()


async def serve(home: str) -> None:
    from galaxia.core import lifeline
    path = homes.context_socket(home)
    homes.run(home, make=True)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    router = Router(home)
    before = os.umask(0o177)
    try:
        server = await asyncio.start_unix_server(router.connection, path=path, limit=LIMIT)
    finally:
        os.umask(before)
    os.chmod(path, 0o600)
    inode = os.stat(path).st_ino
    stopping = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        loop.add_signal_handler(sig, stopping.set)
    lifeline.watch()
    idle = asyncio.ensure_future(router.idle_out())
    say(f"serving {path} for {home}: each group's requests to a worker of its own; the context side's feed")
    while not stopping.is_set():
        try:
            await asyncio.wait_for(stopping.wait(), 2.0)
        except asyncio.TimeoutError:
            pass
        try:
            if os.stat(path).st_ino != inode:
                break
        except OSError:
            break                                   # its socket gone (its home removed): it ends
    say("stopping: its workers answer what they have, then end")
    idle.cancel()
    server.close()
    try:
        if os.stat(path).st_ino == inode:
            os.unlink(path)
    except OSError:
        pass
    await router.close()
    say("stopped")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m galaxia.agents.context.server")
    ap.add_argument("--home", required=True, help="Galaxia's home")
    a = ap.parse_args(argv)
    home = os.path.abspath(os.path.expanduser(a.home))
    os.environ["GALAXIA_HOME"] = home
    os.environ.pop(ENV, None)                       # (its workers' own clients: none of this server's)
    from galaxia.core.clients import log as log_client
    os.environ[log_client.ENV] = homes.log_socket(home)     # its workers write events through the log service alone
    from galaxia.agents.context import home as ag_home
    h = ag_home.home()
    h.ensure()
    for line in h.problems():
        say(f"warning: {line}")
    asyncio.run(serve(home))
    return 0


if __name__ == "__main__":
    sys.exit(main())
