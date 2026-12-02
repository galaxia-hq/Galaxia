"""The context service (galaxia/agents/context/ops.py) in a test's own process, as the context side's tests ask it -- as
they asked ag's server over stdio before step 22.2: requests as the JSON lines of before (`{"id", "op", "gatherer",
...}`), answered as lines, in the ops' lanes, through the same translation the service's front makes of its clients of
before (galaxia/agents/context/legacy.py); and a hook's typed context client over a test's stand-in of before.

    server_for(factory=None)     Server: the ops of the test's home (the context side's paths.HOME), or of `factory`
    serve(server, lines, out)    each line a request, answered on `out` (text) as a line, in the ops' lanes; returns
                                 once every one is answered
    Server.answer(request)       one request of before answered at once, outside the lanes: its answer, with its id
    Typed                        a stand-in of before (its `request(op, body)`) that takes a hook's typed calls too
    Service(home).start()        the context service of a test's home, in processes of its own -- the home's log
                                 service and one worker on the home's context socket, as the agent service ensures it
                                 but for its pool and supervisor -- named in the environment (GALAXIA_CONTEXT_SOCKET,
                                 GALAXIA_HOME) for a hook's Context to find while it runs; `stop()` (twice: once)
    Requests(server)             a hook's context (calls/reach.py's Context) over a stand-in of before: each typed call
                                 made `request(op, body)` -- `group` named `gatherer`, what is None left out -- of
                                 `server`, or of the client `server.client(group)` (or `server(group)`) gives, one per
                                 group (`client(group)`, `by_group`)
"""

import inspect
import io
import json
import os
import signal
import subprocess
import sys
import time
from typing import Any, Callable, Dict, Optional, Tuple

from galaxia.agents.context import legacy, service
from galaxia.agents.context.ops import Ops
from galaxia.core.services.process import Started


class Server(Ops):
    """The ops, with `answer` and `handle`: a request of before answered at once (module doc)."""

    def answer(self, request: Dict[str, Any], stopped: Optional[Callable[[], bool]] = None) -> Dict[str, Any]:
        return dict(self.handle(request), id=request.get("id"))

    def handle(self, request: Dict[str, Any], stopped: Optional[Callable[[], bool]] = None) -> Dict[str, Any]:
        header, body, now = legacy.request_of(json.dumps(request, ensure_ascii=False).encode("utf-8"))
        if now is not None:
            now.pop("id", None)
            return now
        assert header is not None and body is not None
        interface = service.interface()
        op = interface.ops.get(header["op"])
        if op is None:
            return {"error": f"no op {header['op']!r} in context"}
        try:
            args = interface.args(op, json.loads(body))
            got = getattr(self, header["op"])(**args)
        except Exception as exc:  # noqa: BLE001 - as the server answers it
            from galaxia.utils.rpc import failure
            return {"error": legacy.words(failure(exc))}
        return got if isinstance(got, dict) else {}


def server_for(factory: Optional[Callable[[str], Any]] = None) -> Server:
    from galaxia.agents.context.ops import log_line
    made = service.make(Started(os.environ.get("GALAXIA_HOME") or "", "", None), factory, own=False)
    return Server(made.factory, log=log_line, describe=made.describe, sources=made.sources)


class _Out:
    def __init__(self, out: Any):
        self.out = out

    def write(self, data: bytes) -> None:
        self.out.write(data.decode("utf-8"))

    def flush(self) -> None:
        flush = getattr(self.out, "flush", None)
        if flush is not None:
            flush()


class _In:
    """`lines` read as stdin is, one at a time as each is asked for (a generator's may wait for what an answer does)."""

    def __init__(self, lines: Any):
        self.lines = iter(lines)

    def read1(self, n: int = -1) -> bytes:
        for line in self.lines:
            return (line + "\n").encode("utf-8")
        return b""


def serve(server: Ops, lines: Any, out: Any, linger: Any = None) -> None:
    """Each of `lines` (JSON text) a request of before, answered on `out` (module doc). What writing an answer raised
    (`out` broken) raised once every request read is answered."""
    legacy.serve_stdio(legacy.server(ops=server), _In(lines), _Out(out))


#: The context service's ops (context.json's): what a stand-in of before takes as typed calls.
OPS = frozenset(service.interface().ops)


def _body(args: Dict[str, Any]) -> Tuple[Any, Dict[str, Any]]:
    """A typed call's arguments as the body of before: `group` named `gatherer`, what is None left out -- but `cwd`,
    which a model call's always carried."""
    group = args.pop("group", None)
    return group, {"gatherer": group, **{k: v for k, v in args.items() if v is not None or k == "cwd"}}


class Typed:
    """A stand-in of before that takes a hook's typed calls (module doc): each made its `request(op, body)`."""

    def __getattr__(self, op: str) -> Any:
        if op not in OPS:
            raise AttributeError(op)

        async def call(**args: Any) -> Any:
            _, body = _body(args)
            return await self.request(op, body)  # type: ignore[attr-defined]
        return call

    async def close(self) -> None:
        stop = getattr(type(self), "stop", None)
        if stop is not None:
            got = stop(self)
            if hasattr(got, "__await__"):
                await got


class Requests:
    """A hook's context over a stand-in of before (module doc)."""

    def __init__(self, server: Any):
        self.server = server
        self.by_group: Dict[str, Any] = {}

    def client(self, group: str) -> Any:
        if inspect.isclass(self.server) or inspect.isfunction(self.server):     # (group) -> a client: one a group
            if group not in self.by_group:
                self.by_group[group] = self.server(group)
            return self.by_group[group]
        return self.server.client(group) if hasattr(self.server, "client") else self.server

    def __getattr__(self, op: str) -> Any:
        if op not in OPS:
            raise AttributeError(op)

        async def call(**args: Any) -> Any:
            group, body = _body(args)
            return await self.client(group).request(op, body)
        return call

    async def close(self) -> None:
        made = inspect.isclass(self.server) or inspect.isfunction(self.server)
        for c in list(self.by_group.values()) if made else [self.server]:
            stop = getattr(c, "stop", None)
            if stop is not None:
                await stop()
        self.by_group.clear()


class Service:
    """The context service of a test's home (module doc)."""

    def __init__(self, home: str):
        self.home = os.path.abspath(home)
        self.procs: list = []
        self.saved = {k: os.environ.get(k) for k in ("GALAXIA_HOME", service.ENV)}   # (what it sets, put back)

    def _start(self, argv: list, log: str) -> subprocess.Popen:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = {k: v for k, v in os.environ.items() if not k.startswith("GALAXIA_")}
        env.update(GALAXIA_HOME=self.home, PYTHONPATH=root)
        os.makedirs(os.path.join(self.home, "logs"), exist_ok=True)
        with open(os.path.join(self.home, "logs", log), "ab") as out:
            proc = subprocess.Popen([sys.executable, "-P", "-m", *argv], env=env, stdout=out, stderr=out, cwd=root,
                                    start_new_session=True)
        self.procs.append(proc)
        return proc

    def start(self) -> "Service":
        from galaxia.core import home as homes
        from galaxia.core.clients import log as log_client
        from galaxia.utils import rpc
        os.makedirs(homes.run(self.home, make=True), exist_ok=True)
        self._start(["galaxia.core.log.service", "--home", self.home], "log-service.log")
        if not log_client.wait_for(homes.log_socket(self.home), 20):
            raise RuntimeError("the test's log service did not answer")
        path = homes.context_socket(self.home)
        proc = self._start([service.RUN, "--home", self.home, "--socket", path], "context.log")
        end = time.time() + 30
        while rpc.ping(path, 0.5) is None:
            if proc.poll() is not None or time.time() > end:
                raise RuntimeError("the test's context service did not answer")
            time.sleep(0.05)
        os.environ.update({"GALAXIA_HOME": self.home, service.ENV: path})
        return self

    def stop(self) -> None:
        for proc in reversed(self.procs):
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(15)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait()
        self.procs.clear()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
