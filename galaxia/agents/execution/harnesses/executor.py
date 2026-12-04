"""An agent's executor, as its harness's translation reaches it (DESIGN.md, "Step 23": agents' tools run by apps): the
executor app's tools -- `run`, `output`, `input`, `stop`, `read`, `write`, `replace`, `list`, `stat`, `remove`, `move`,
`mkdir`, `grep`, `glob` -- are ordinary MCP tools of the agent, `<prefix><tool>`, called through the tool server its
contributions name (the platform's gateway endpoint for that agent), which routes each to the agent's executor.

    Machine                     what a run's machine tools go to (`Run.machine`, from the runtime's `machine_of`): the
                                agent, the tool server's url, the tools' prefix there, where the agent works
    register(home, m), registered(home, agent), forget(home, agent)
                                the relay's word of an agent's machine: <home>/run/executors/<agent>.json, written as
                                the agent is launched, read by the relay's /x/<agent>/ routes on each connection
    route(relay, agent, kind)   the relay's address of an agent's translation: <relay>/x/<agent>/<kind> (ws:// for
                                "exec")
    ExecutorError, result_of(result)
                                the executor's refusal, in its words; an MCP tool result as its answer
    Where                       where a translation's paths are: the harness's own folder, on the home, and its
                                executor's, on that executor's machine (`await Where.learn(executor, mine)`): a path
                                the harness gives in its own folder is the same path in the executor's (`there`)
    again(ask)                  `await ask()`, asked again while the executor's machine is lost (LOST): for a call
                                safe to ask twice -- a `run` given its `call`, which the executor answers with the
                                command that call started; an `output`

The executor's tools are called by the relay's client of them (model_calls/machines.py's Executor: `await
call(tool, args)` -> its answer), which the translations are given. Standard library only."""

import asyncio
import json
import os
import re
import tempfile
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

#: The folder of the home's run/ the relay reads agents' machines from.
FOLDER = "executors"
#: An agent's id as the relay's routes take it.
AGENT = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


@dataclass
class Machine:
    """Where a run's machine tools go: the agent (`agent`, its id: the relay's /x/<agent>/), the MCP endpoint its
    executor's tools are called through (`url`, a tool server of its contributions) and their names' prefix there
    (`prefix`), where it works (`cwd`: its commands' first folder) and the folders it may also use (`other_folders`), what
    its commands' environment has of its own over the executor's (`env`: who the agent is, its platform); its
    harness's name and version (`harness`, `version`: whose translation serves it, and as which version's)."""
    agent: str
    url: str
    prefix: str
    cwd: str
    harness: str = ""
    other_folders: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    version: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def of(cls, data: Any) -> Optional["Machine"]:
        if not isinstance(data, dict) or not all(isinstance(data.get(k), str) for k in ("agent", "url", "prefix", "cwd")):
            return None
        others = [f for f in data.get("other_folders") or [] if isinstance(f, str)]
        env = {str(k): str(v) for k, v in (data.get("env") or {}).items()} if isinstance(data.get("env"), dict) else {}
        return cls(data["agent"], data["url"], data["prefix"], data["cwd"], str(data.get("harness") or ""), others,
                   env, str(data.get("version") or ""))


def _path(home: str, agent: str) -> str:
    if not AGENT.match(agent or ""):
        raise ValueError(f"not an agent's id: {agent!r}")
    return os.path.join(home, "run", FOLDER, f"{agent}.json")


def register(home: str, machine: Machine) -> str:
    """The relay told where `machine.agent`'s machine tools go (module doc): its file written anew, whole (a temporary
    file renamed over it) -> its path."""
    path = _path(home, machine.agent)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".machine-", dir=os.path.dirname(path))
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            json.dump(machine.as_dict(), fh)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise
    return path


def registered(home: str, agent: str) -> Optional[Machine]:
    """Where `agent`'s machine tools go, as its last launch told the relay; None: nowhere (it runs its own)."""
    try:
        with open(_path(home, agent), encoding="utf-8") as fh:
            return Machine.of(json.load(fh))
    except (OSError, ValueError):
        return None


def forget(home: str, agent: str) -> None:
    """`agent` launched with its own machine tools: the relay's word of an executor for it taken back."""
    try:
        os.remove(_path(home, agent))
    except (OSError, ValueError):
        pass


def route(relay: str, agent: str, kind: str) -> str:
    """The relay's (`relay`, http://127.0.0.1:<port>) address of `agent`'s translation of kind `kind` ("mcp", "exec")."""
    base = f"{relay.rstrip('/')}/x/{agent}/{kind}"
    return "ws" + base[len("http"):] if kind == "exec" and base.startswith("http") else base


#: An executor call cut off by its machine's link going (the platform's words: the backend's stream there ended), or
#: refused while that machine is unreachable: what `again` asks again.
LOST = re.compile(r"the other side ended|is unreachable since")
#: How long `again` goes on asking (s), and its first pause between two asks (each doubled, to LOST_PAUSE_MOST).
LOST_WAIT, LOST_PAUSE, LOST_PAUSE_MOST = 120.0, 1.0, 8.0


async def again(ask: Any, wait: Optional[float] = None) -> Any:
    """`await ask()`; asked again while its executor's machine is lost (LOST) -- a dropped link is back in seconds,
    and a command there runs on meanwhile -- with growing pauses, for up to `wait` seconds (LOST_WAIT). Only for a call
    safe to ask twice: a `run` given its `call` (the executor answers the command that call started, and starts no
    other), an `output`. Past that, or for any other refusal, its error raised."""
    deadline = time.monotonic() + (LOST_WAIT if wait is None else wait)
    pause = LOST_PAUSE
    while True:
        try:
            return await ask()
        except ExecutorError as exc:
            if not LOST.search(str(exc)) or time.monotonic() + pause > deadline:
                raise
        await asyncio.sleep(pause)
        pause = min(pause * 2, LOST_PAUSE_MOST)


class ExecutorError(Exception):
    """The executor's refusal of a call (its result an error: a path outside its folders, a file changed since it was
    read, no such command), or no answer from it: in its words."""


def result_of(result: Any) -> Any:
    """An MCP tool result ({content, isError}) as the executor's answer: its text, JSON read. ExecutorError for an
    error result, its text its words."""
    if not isinstance(result, dict):
        raise ExecutorError(f"the executor answered no tool result: {str(result)[:200]}")
    text = "\n".join(c.get("text") or "" for c in result.get("content") or []
                     if isinstance(c, dict) and c.get("type") == "text")
    if result.get("isError"):
        raise ExecutorError(text or "the executor refused it")
    try:
        return json.loads(text)
    except ValueError:
        return text


class Where:
    """Where an agent's machine tools act: the folder its harness was started in, on the home (`mine`: the paths its
    model is told of and gives), and its executor's folder on the executor's machine (`folder`, as the executor says it:
    `learn`) -- not the same folder where the executor is another machine's, or a window opened at another folder. A
    path the harness gives in its own folder is the same path in the executor's (`there`); any other is as it is. Its
    commands start in the executor's folder."""

    def __init__(self, mine: str, folder: Optional[str]):
        self.mine = os.path.normpath(mine) if mine else ""
        self.folder = os.path.normpath(folder) if folder else self.mine

    @property
    def moved(self) -> bool:
        """Whether the executor's folder is another than the harness's own."""
        return bool(self.mine) and self.folder != self.mine

    def there(self, path: str) -> str:
        """`path` (absolute) as the executor's: in the harness's own folder, the same path in the executor's."""
        if not self.moved or not os.path.isabs(path):
            return path
        path = os.path.normpath(path)
        if path == self.mine:
            return self.folder
        if path.startswith(self.mine.rstrip(os.sep) + os.sep):
            return os.path.join(self.folder, path[len(self.mine.rstrip(os.sep)) + 1:])
        return path

    @classmethod
    async def learn(cls, executor: Any, mine: str) -> "Where":
        """Its executor's folder, as the executor says it (`stat` of ".": a relative path is from its folder); the
        harness's own where it says none (no folder, or not there)."""
        try:
            got = await executor.call("stat", {"path": "."})
        except ExecutorError:
            return cls(mine, None)
        path = got.get("path") if isinstance(got, dict) else None
        ok = isinstance(path, str) and os.path.isabs(path) and got.get("exists") is not False
        return cls(mine, path if ok else None)
