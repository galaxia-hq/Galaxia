"""The harness side's client of the context manager's server, for hooks in
Python (ag_client.ts is the same for plugins in Node or Bun).

    client = AgClient(harness)
    answer = await client.request("rewrite", {"gatherer": ..., "messages": [...]})

Where GALAXIA_CONTEXT_SOCKET names the home's context server (a Galaxia home's:
galaxia/agents/context/server.py, which the supervisor runs, one for every
harness) -- the home GALAXIA_HOME is in, its socket where that home keeps it, never
another's (`socket_path`: a test run in an agent's shell, on a home of its own,
never reaches the agent's) -- it connects there -- on first use, again once the connection has
ended -- and sends each request as one JSON line, matching each answer line to
its request by id, in whatever order they come (the server answers sessions
side by side). Otherwise it starts a server of its own, `python -m
galaxia.agents.context.worker`, on first use, again if it has exited, over its stdin and
stdout. The protocol is galaxia/agents/context/worker/__init__.py's either way; nothing
of the context manager is imported here. `harness` only names a server's log.

A request never raises: it returns the answer, or `{"error"}` when the server
is not there (its socket refuses, within CONNECT_WAIT), goes away, exits, cannot
start, keeps exiting (three starts in a minute), or does not answer in time --
so a broken server never blocks a model call. A read (`rewrite`, `read`,
`compaction`) the server never answered because its connection ended under it
-- the server restarted mid-call -- is told it once connected again, as a gap
in its read log (the context server's `gap`).

Environment: GALAXIA_CONTEXT_SOCKET; else GALAXIA_PYTHON (default: this Python),
GALAXIA_HOME (default ~/.galaxia), and a server's stderr goes to
<home>/agents/logs/<harness>_server.log.
"""

import asyncio
import itertools
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

#: The folder that holds galaxia/ (this file is <it>/galaxia/agents/context/client/ag_client.py): first on the PYTHONPATH
#: of the context side's processes started from here and from worker/jobs.py.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))


def home() -> str:
    """The context manager's home, as the server will see it: GALAXIA_HOME, or ~/.galaxia."""
    return os.path.abspath(os.path.expanduser(os.environ.get("GALAXIA_HOME") or "~/.galaxia"))


def socket_path() -> Optional[str]:
    """The home's context server's socket, where GALAXIA_CONTEXT_SOCKET names it and it is the one of the home GALAXIA_HOME
    is in (Galaxia's home holds ag's as its ag/: galaxia/core/home.py's `context_socket`); else None."""
    given, ag_home = os.environ.get(SOCKET_ENV), os.environ.get("GALAXIA_HOME")
    if not given or not ag_home:
        return None
    from galaxia.core import home as homes
    return given if given == homes.context_socket(home()) else None

TIMEOUT = 300.0
LIMIT = 1 << 30                                   # the longest line: a whole history, as JSON
SOCKET_ENV = "GALAXIA_CONTEXT_SOCKET"             # the home's context server (module doc)
CONNECT_WAIT = 1.0                                # how long a connection to it is tried for, before {"error"}
READS = ("read", "rewrite", "compaction")         # what is told as a gap when cut off (module doc)
GAPS_KEPT = 100                                   # the most gaps waiting to be told


class AgClient:
    """The server process for one harness, started on first use."""

    def __init__(self, harness: str, timeout: float = TIMEOUT, args: List[str] = ()):
        self.harness, self.timeout, self.args = harness, timeout, list(args)
        self.proc: Optional[asyncio.subprocess.Process] = None
        self.pending: Dict[int, asyncio.Future] = {}
        self.ids = itertools.count(1)
        self.starts: List[float] = []
        self.reader: Optional[asyncio.Task] = None
        self.socket_path = socket_path()
        self.writer: Optional[asyncio.StreamWriter] = None
        self.asked: Dict[int, dict] = {}              # a read waiting on the socket: what to tell of it, cut off
        self.gaps: List[dict] = []                    # reads cut off, told once connected again

    @property
    def log(self) -> str:
        return os.path.join(home(), "agents", "logs", f"{self.harness}_server.log")    # the context side's logs

    def command(self) -> List[str]:
        python = os.environ.get("GALAXIA_PYTHON") or sys.executable
        return [python, "-m", "galaxia.agents.context.worker"] + self.args

    async def start(self) -> Optional[asyncio.subprocess.Process]:
        now = time.monotonic()
        self.starts = [t for t in self.starts if now - t < 60]
        if len(self.starts) >= 3:
            return None                           # exits at once, over and over: give up
        self.starts.append(now)
        os.makedirs(os.path.dirname(self.log), exist_ok=True)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (REPO, os.environ.get("PYTHONPATH")) if p))
        with open(self.log, "ab") as log:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *self.command(), cwd=REPO, env=env, stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE, stderr=log, limit=LIMIT)
            except OSError as exc:
                self.fail(f"server failed to start: {exc}")
                return None
        self.reader = asyncio.get_running_loop().create_task(self.read(proc))
        return proc

    async def read(self, proc) -> None:
        """Hand each answer line to the request waiting for its id; when the
        server's stdout ends, answer every request still waiting."""
        while True:
            try:
                line = await proc.stdout.readline()
            except (ValueError, asyncio.LimitOverrunError):
                continue
            if not line:
                break
            try:
                answer = json.loads(line)
            except ValueError:
                continue
            waiting = self.pending.pop(answer.get("id"), None) if isinstance(answer, dict) else None
            if waiting is not None and not waiting.done():
                waiting.set_result(answer)            # else: answered after its request timed out
        code = await proc.wait()
        if self.proc is proc:
            self.proc = None
        self.fail(f"server exited ({code}); see {self.log}")

    def fail(self, why: str) -> None:
        for rid, waiting in list(self.pending.items()):
            if not waiting.done():
                waiting.set_result({"id": rid, "error": why})
        self.pending.clear()

    async def request(self, op: str, body: Optional[dict] = None, timeout: Optional[float] = None) -> dict:
        """One request; the answer, or `{"error"}` -- never raises."""
        if self.socket_path:
            return await self.request_socket(op, body, timeout)
        if self.proc is None or self.proc.returncode is not None:
            self.proc = await self.start()
        proc = self.proc
        if proc is None:
            return {"error": "the server keeps exiting; not restarted"}
        rid = next(self.ids)
        waiting = asyncio.get_running_loop().create_future()
        self.pending[rid] = waiting
        try:
            proc.stdin.write((json.dumps(dict(body or {}, id=rid, op=op), ensure_ascii=False) + "\n").encode("utf-8"))
            await proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError) as exc:
            self.pending.pop(rid, None)
            return {"id": rid, "error": f"server gone: {exc}"}
        try:
            return await asyncio.wait_for(asyncio.shield(waiting), timeout or self.timeout)
        except asyncio.TimeoutError:
            self.pending.pop(rid, None)
            return {"id": rid, "error": f"no answer in {timeout or self.timeout:.0f} s"}

    # ---- the home's context server, over its socket

    async def connect(self) -> Optional[str]:
        """Connected to the context server (the reader of its answers started, the gaps waiting told it): None, or
        why not."""
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(self.socket_path, limit=LIMIT),
                                                    CONNECT_WAIT)
        except (OSError, asyncio.TimeoutError) as exc:
            return f"the context server is not reachable at {self.socket_path}: {exc or 'no answer'}"
        self.writer = writer
        self.reader = asyncio.get_running_loop().create_task(self.read_socket(reader, writer))
        gaps, self.gaps = self.gaps, []
        for gap in gaps:
            rid = next(self.ids)
            self.pending[rid] = asyncio.get_running_loop().create_future()    # answered, and let go
            writer.write((json.dumps(dict(gap, id=rid, op="gap"), ensure_ascii=False) + "\n").encode("utf-8"))
        return None

    async def read_socket(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Each answer line handed to the request waiting for its id; once the connection ends, every request still
        waiting answered `{"error"}` -- a read among them kept as a gap, to be told (module doc)."""
        while True:
            try:
                line = await reader.readline()
            except (ValueError, asyncio.LimitOverrunError):
                continue
            except OSError:
                line = b""
            if not line:
                break
            try:
                answer = json.loads(line)
            except ValueError:
                continue
            rid = answer.get("id") if isinstance(answer, dict) else None
            self.asked.pop(rid, None)
            waiting = self.pending.pop(rid, None)
            if waiting is not None and not waiting.done():
                waiting.set_result(answer)
        if self.writer is writer:
            self.writer = None
        for rid, gap in list(self.asked.items()):
            if rid in self.pending:
                self.gaps = (self.gaps + [gap])[-GAPS_KEPT:]
        self.asked.clear()
        self.fail(f"the context server's connection ended ({self.socket_path}): sent unmanaged")
        try:
            writer.close()
        except (OSError, RuntimeError):
            pass

    async def request_socket(self, op: str, body: Optional[dict], timeout: Optional[float]) -> dict:
        if self.writer is None or self.writer.is_closing():
            why = await self.connect()
            if why:
                return {"error": why}
        rid = next(self.ids)
        waiting = asyncio.get_running_loop().create_future()
        self.pending[rid] = waiting
        body = dict(body or {})
        if op in READS:
            self.asked[rid] = {k: body[k] for k in ("gatherer", "properties", "process", "run") if k in body}
            self.asked[rid].update(at=datetime.now(timezone.utc).isoformat(), lost=op)
        try:
            head = {"id": rid, "op": op, **({"gatherer": body["gatherer"]} if "gatherer" in body else {})}
            self.writer.write((json.dumps({**head, **body, "id": rid, "op": op}, ensure_ascii=False)
                               + "\n").encode("utf-8"))      # its id, op and group first: routed as it is
            await self.writer.drain()
        except (OSError, RuntimeError) as exc:
            self.pending.pop(rid, None)
            self.asked.pop(rid, None)
            return {"id": rid, "error": f"the context server's connection: {exc}"}
        try:
            return await asyncio.wait_for(asyncio.shield(waiting), timeout or self.timeout)
        except asyncio.TimeoutError:
            self.pending.pop(rid, None)
            self.asked.pop(rid, None)
            return {"id": rid, "error": f"no answer in {timeout or self.timeout:.0f} s"}

    async def stop(self) -> None:
        """Close the server's stdin: it finishes what it is answering and exits (the home's context server: this
        connection closed, the server left running)."""
        writer, self.writer = self.writer, None
        if writer is not None:
            try:
                writer.close()
            except (OSError, RuntimeError):
                pass
        proc, self.proc = self.proc, None
        if proc is not None and proc.returncode is None:
            try:
                proc.stdin.close()
                await asyncio.wait_for(proc.wait(), 10)
            except (asyncio.TimeoutError, OSError):
                proc.kill()
