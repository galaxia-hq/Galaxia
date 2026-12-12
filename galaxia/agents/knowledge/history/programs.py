"""A galaxia_exec program's run, as the platform recorded it (DESIGN.md, "Step 33", 7; the platform's agents/exec.ts):
what events.py's `_read` gives a galaxia_exec call's result, so that a reader of the events (Chat's backend) shows the
program's calls as it shows a Codex script's -- each with its own result (calls.py's `opened`: `ran`), under a row of
the program's own (calls.py's `program`) -- and its chat_say calls (`galaxia.say`) each a command in its place among
them, and the agent's message, at the result's place (after all of them).

    is_program(name)                 whether a call of the tool `name` (after any MCP prefix) is galaxia_exec
    run_of(conn, channel, row, given)
                                     the run of the galaxia_exec call given `given` (its input) whose result is row
                                     `row`: the latest exec_ended in `channel` before it whose code_sha256 is its code's,
                                     with its exec_call records in their order -- {run, ended, calls}; None where none
    split(run)                       (ran, views, said): its calls as a script's calls ([(id, name, input, (its
                                     output, failed))], and each one's {name, input, action, view}) -- chat_say's too,
                                     each a command in its place -- and its chat_say calls as the agent's messages
                                     ([(type, words)]), in their order
    call_id(call)                    an exec_call's id, `<run>:<n>` (exec.ts's CALL_ID): the one its row has here, and
                                     its executor's records of it (file_touched, executor.ran) -- so each is paired with
                                     it, whichever harness's agent ran the program, and wherever its call was (a Codex
                                     script's)
    view(call), shown(call)          an exec_call's view and output as a harness's own tool's (a command, a file)
    cut(call)                        whether its output was cut (exec.ts's KEPT_OUTPUT): not the call's whole output

The pairing: the platform writes a run's exec_ended -- and flushes it -- before the program's answer goes back to the
harness, so a call's run is always before its result, in the agent's own channel. Two runs of the same code (a retry):
each result takes the latest before it -- its own, the runs and their results coming in turn. A run in another channel
is never read.
"""

import hashlib
import json
import re
import sqlite3
from itertools import islice
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple, cast

from galaxia.agents import log as agent_log
from galaxia.agents.execution.harnesses import Shape
from galaxia.agents.model import event_types, message_types

#: The platform's tool (its agents/exec.ts's EXEC), by its name after any MCP prefix.
EXEC = message_types.EXEC
#: How many rows before a result its run is looked for (of every channel's: read back from the result through the
#: index of each type's rows, `_latest`, and no further than the run).
RUN_SPAN = 200_000
#: The most runs of one channel looked at for one result, the latest first.
RUNS_LOOKED_AT = 64
#: What a program's chat_say call's line starts with, its words' first line after it (`view`).
SAID = "chat_say:"


def is_program(name: Any) -> bool:
    return message_types.bare(name) == EXEC


def code_of(given: Any) -> Optional[str]:
    """The program of a galaxia_exec call's input (an object, or its JSON); None: none."""
    if isinstance(given, str):
        try:
            given = json.loads(given)
        except ValueError:
            return None
    code: Any = cast(Dict[str, Any], given).get("code") if isinstance(given, dict) else None
    return code if isinstance(code, str) else None


def _latest(conn: sqlite3.Connection, kind: str, channel: str, before: int, after: int
            ) -> Iterator[Tuple[int, Dict[str, Any]]]:
    """The records `kind` of `channel` between rows `after` and `before`, the latest first, one at a time: a reader that
    has what it looks for stops, and nothing further back is read. Each through the index of each type's rows by row
    (the log's events_type), the channel's own passed over (`+`: events_id, by event id, read for a span of rows, reads
    every row the channel has -- 80 ms a lookup on a session of 45,000 rows, two for each galaxia_exec call a page
    holds, where a run is a few rows before its result); one row a query (LIMIT 1), so that none past it is read --
    sqlite3 steps on to the next row as it hands one over, which here would read back through the whole span.
    Where the log has its index of each channel's events by type (`agent_log.type_index`, step 39), through that: the
    channel's own of the type alone -- by the types' index every channel's of them in the span were read, 50-220 ms a
    program on a log of 5 GB, as many lookups as a turn has programs."""
    by_type = agent_log.type_index(conn)
    while True:
        if by_type:
            got = conn.execute(
                f"SELECT e.row_id, e.payload_json FROM events e{by_type} WHERE ifnull(e.{agent_log.CHANNEL}, '') = ? "
                f"AND e.event_type_id = (SELECT event_type_id FROM event_types WHERE name = ?) AND e.row_id < ? "
                f"AND e.row_id >= ? ORDER BY e.row_id DESC LIMIT 1", (channel, kind, before, after)).fetchone()
        else:
            got = conn.execute(
                f"SELECT e.row_id, e.payload_json FROM events e WHERE e.event_type_id = "
                f"(SELECT event_type_id FROM event_types WHERE name = ?) AND e.row_id < ? AND e.row_id >= ? "
                f"AND ifnull(+e.{agent_log.CHANNEL}, '') = ? ORDER BY e.row_id DESC LIMIT 1",
                (kind, before, after, channel)).fetchone()
        if got is None:
            return
        before = got[0]
        payload = agent_log.parsed(got[1])
        if payload:
            yield got[0], payload


def run_of(conn: sqlite3.Connection, channel: str, row: int, given: Any) -> Optional[Dict[str, Any]]:
    """The run whose result is row `row` (module doc): {run, ended (its exec_ended), calls (its exec_calls, by n)} --
    read back from the result (`_latest`): its run, the first of the RUNS_LOOKED_AT latest whose code is the call's;
    its calls, till each one it says it made (its `calls`, n 1 to that) is found."""
    code = code_of(given)
    if code is None or not channel:
        return None
    sha = hashlib.sha256(code.encode("utf-8")).hexdigest()
    try:
        ended = next(((r, p) for r, p in islice(_latest(conn, event_types.EXEC_ENDED, channel, row, row - RUN_SPAN),
                                                RUNS_LOOKED_AT)
                      if p.get("code_sha256") == sha and isinstance(p.get("run"), str)), None)
        if ended is None:
            return None
        run, made = ended[1]["run"], ended[1].get("calls")
        whole = set(range(1, made + 1)) if type(made) is int else None   # (None: an end that says not: read them all)
        calls: List[Dict[str, Any]] = []
        found: Set[Any] = set()
        if whole != set():
            for _, p in _latest(conn, event_types.EXEC_CALL, channel, row, ended[0] - RUN_SPAN):
                if p.get("run") != run:
                    continue
                calls.append(p)
                found.add(p.get("n"))
                if whole is not None and whole <= found:
                    break
    except sqlite3.Error:
        return None
    calls.sort(key=_place)
    return {"run": run, "ended": ended[1], "calls": calls}


def runtime_runs(conn: sqlite3.Connection, channel: str, after: int, before: Optional[int],
                 ids: Set[str]) -> Dict[str, Dict[str, Any]]:
    """Read each requested run's completed calls and result in one pass over the turn's records."""
    upper = before if before is not None else 2**63 - 1
    runs: Dict[str, Dict[str, Any]] = {run: {"run": run, "calls": [], "ended": None} for run in ids}
    for _, payload in _latest(conn, event_types.EXEC_CALL, channel, upper, after):
        run = runs.get(payload.get("run"))
        if run is not None and payload.get("chat"):
            run["calls"].append(payload)
    for _, payload in _latest(conn, event_types.EXEC_ENDED, channel, upper, after):
        run = runs.get(payload.get("run"))
        if run is not None and payload.get("chat") and run["ended"] is None:
            run["ended"] = payload
    for run in runs.values():
        run["calls"].sort(key=_place)
    return runs


def _runtime_wrapper(conn: sqlite3.Connection, channel: str, before: int,
                     started: Dict[str, Any], binding: int) -> Optional[Dict[str, Any]]:
    """Find the model call that started the program, even if Codex yielded before it started."""
    from galaxia.utils.files.shell import CODE_MODE

    floor = max(binding, before - RUN_SPAN)
    step = next((row for row, p in _latest(conn, event_types.MODEL_CALL, channel, before, floor)
                 if p.get("kind") == "turn"), floor)
    wrappers = []
    for _, reply in _latest(conn, event_types.REPLY_PART, channel, before, step):
        p = agent_log.obj(reply.get("payload"))
        name = p.get("name")
        if p.get("call_id") and (is_program(name) or (name == CODE_MODE and isinstance(p.get("input"), str))):
            wrappers.append(p)
            if len(wrappers) > 1:
                return None
    if wrappers:
        return wrappers[0]

    # Code Mode can yield to the next model call while the tool is still starting. Beyond the current
    # answer, require the Python code to match and stay within this user turn.
    code = code_of(started)
    if code is None:
        return None
    recent, _ = next(_latest(conn, event_types.USER_MESSAGE, channel, step, floor), (floor, {}))
    match = None
    for _, reply in islice(_latest(conn, event_types.REPLY_PART, channel, step, recent), RUNS_LOOKED_AT):
        p = agent_log.obj(reply.get("payload"))
        source = p.get("input")
        if not (p.get("call_id") and p.get("name") == CODE_MODE and isinstance(source, str)):
            continue
        direct = direct_program_script(source)
        if len(direct) != 1:
            continue
        given = agent_log.obj(direct[0][1])
        description = given.get("description")
        if code_of(given) != code:
            continue
        if isinstance(description, str) and (" ".join(description.split()) or None) != started.get("description"):
            continue
        if match is not None:
            return None
        match = p
    return match


def direct_program_script(source: str) -> List[Tuple[str, Any]]:
    """The direct calls of a script with exactly one program invocation, or [] if its coverage is uncertain."""
    from galaxia.utils.files.shell import direct_tool_calls

    calls = direct_tool_calls(source)
    return calls if sum(is_program(name) for name, _ in calls) == 1 else []


def runtime_parent(conn: sqlite3.Connection, channel: str, before: int, started: Dict[str, Any],
                   binding: int) -> Optional[str]:
    """A wrapper Chat can hide whole because its only invocation started a recorded program."""
    wrapper = _runtime_wrapper(conn, channel, before, started, binding)
    if wrapper is None:
        return None
    if is_program(wrapper.get("name")):
        return wrapper["call_id"]
    calls = direct_program_script(wrapper["input"])
    return wrapper["call_id"] if len(calls) == 1 else None


def has_runtime_program(conn: sqlite3.Connection, channel: str, before: int, cid: str, binding: int) -> bool:
    """Whether the preceding run in this harness binding was started by this exact Code Mode call."""
    started = next(_latest(conn, event_types.EXEC_STARTED, channel, before, max(binding, before - RUN_SPAN)), None)
    if started is None:
        return False
    wrapper = _runtime_wrapper(conn, channel, started[0], started[1], binding)
    return wrapper is not None and wrapper.get("call_id") == cid


def runtime_parts(kind: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Project Codex runtime records by run ID, with completed commands in their program."""
    run = payload.get("run")
    if not isinstance(run, str):
        return []
    if kind == event_types.EXEC_STARTED:
        given = {k: payload[k] for k in ("description", "code") if k in payload}
        return [{"kind": "call", "id": run, "name": EXEC, "input": given, "view": {},
                 "label": " ".join(str(given.get("description") or "Program").split())[:200]}]
    if not payload.get("chat"):
        return []
    if kind == event_types.EXEC_ENDED:
        return [{"kind": "result", "id": run, "text": str(payload.get("output") or ""),
                 "error": not payload.get("ok"), "took": payload.get("took"), "exit": payload.get("exit")}]
    if kind != event_types.EXEC_CALL:
        return []
    spoken = message_types.said(payload.get("tool"), payload.get("input"))
    return [{"kind": "call", "id": call_id(payload), "name": payload.get("tool"), "view": view(payload)}] + (
        [{"kind": "text", "role": "assistant", "text": spoken[1], "message_type": spoken[0]}]
        if spoken and payload.get("ok") else [])


def _place(call: Dict[str, Any]) -> int:
    """An exec_call's place among its run's calls (its `n`; 0: none)."""
    n = call.get("n")
    return n if isinstance(n, int) else 0


def view(call: Dict[str, Any]) -> Dict[str, Any]:
    """An exec_call's view, as a harness's own tool's is (harness_kit's Shape): a machine call's by its tool -- a
    command (with the description the program gave it, Bash's), a file read, written or edited (replace, edit), a
    search; a chat_say (galaxia.say) its words' first line its line (`label`); any other, its tool's name alone."""
    short: Any = call.get("short")
    given: Dict[str, Any] = cast(Dict[str, Any], call["input"]) if isinstance(call.get("input"), dict) else {}
    title = str(call.get("tool") or "")
    spoken = message_types.said(title, given)
    if spoken is not None:
        first = next((x.strip() for x in spoken[1].split("\n") if x.strip()), "")
        return {"title": title, "label": f"{SAID} {first}"[:200]}
    if call.get("kind") != "machine":
        return {"title": title}
    if short == "run":                     # its description (exec.ts's DESCRIBED, for the user) its line, as Bash's
        said = given.get("description")
        return {"shape": Shape.SHELL, "title": title, "command": given.get("command") or "", "cwd": given.get("cwd"),
                **({"description": said.strip()} if isinstance(said, str) and said.strip() else {})}
    if short == "read":
        return {"shape": Shape.READ, "title": title, "path": given.get("path")}
    if short == "write":
        return {"shape": Shape.WRITE, "title": title, "path": given.get("path"), "content": given.get("content")}
    if short == "replace":
        return {"shape": Shape.EDIT, "title": title, "path": given.get("path"), "all": bool(given.get("all")),
                "edits": [{"old": given.get("old") or "", "new": given.get("new") or ""}]}
    if short == "edit":                    # several at once: each [old, new], or {old, new, all}
        edits: List[Dict[str, str]] = []
        every = False
        listed: Any = given.get("edits")
        for one in cast(List[Any], listed) if isinstance(listed, list) else []:
            if isinstance(one, dict):
                pair = cast(Dict[str, Any], one)
                old, new = pair.get("old"), pair.get("new")
                every = every or pair.get("all") is True
            elif isinstance(one, list) and len(cast(List[Any], one)) == 2:
                old, new = cast(List[Any], one)
            else:
                continue
            edits.append({"old": str(old or ""), "new": str(new or "")})
        return {"shape": Shape.EDIT, "title": title, "path": given.get("path"), "all": every, "edits": edits}
    if short in ("grep", "glob"):
        return {"shape": Shape.SEARCH, "title": title, "pattern": given.get("pattern"), "path": given.get("path"),
                "glob": given.get("glob"), "finds": "files" if short == "glob" or given.get("files") else "lines"}
    return {"title": title}


def shown(call: Dict[str, Any]) -> str:
    """An exec_call's output as a harness's own tool's would read: a command's what it printed, a file read its text
    (the executor answers JSON: {output, code}, {content, ...}); any other as it came."""
    output = str(call.get("output") or "")
    if call.get("kind") == "machine" and call.get("ok") and call.get("short") in ("run", "read"):
        got = agent_log.parsed(output)
        field = "output" if call.get("short") == "run" else "content"
        if got is not None and isinstance(got.get(field), str):
            return got[field]
    return output


def call_id(call: Dict[str, Any]) -> str:
    """An exec_call's id (module doc): `<run>:<n>`."""
    return f"{call.get('run')}:{call.get('n')}"


#: What exec.ts's `kept` puts after an exec_call's output it cut.
CUT = re.compile(r"\n\.\.\. \[\d+ characters cut\] \.\.\.$")


def cut(call: Dict[str, Any]) -> bool:
    return bool(CUT.search(str(call.get("output") or "")))


def split(run: Dict[str, Any]) -> Tuple[List[Tuple[Any, ...]], List[Dict[str, Any]], List[Tuple[str, str]]]:
    """A run's calls (module doc): (ran, views, said) -- an output cut (`cut`) said not the call's own, as a script's
    command's is where it is not told apart (galaxia/utils/files/shell.py's `own_output`). A chat_say call is in both:
    a command of the program's, in its place, and the agent's message (`said`), which Chat shows after them all -- one
    the platform refused (its tool not there, its words not taken: not `ok`) a failed command alone, never shown as a
    message the user was given."""
    ran: List[Tuple[Any, ...]] = []
    views: List[Dict[str, Any]] = []
    said: List[Tuple[str, str]] = []
    calls: List[Dict[str, Any]] = run.get("calls") or []
    for c in calls:
        name, given = str(c.get("tool") or ""), c.get("input")
        spoken = message_types.said(name, given)
        if spoken is not None and c.get("ok"):
            said.append(spoken)
        ran.append((call_id(c), name, given, (shown(c), not c.get("ok")) + ((False,) if cut(c) else ())))
        views.append({"name": name, "input": given, "action": None, "view": view(c)})
    return ran, views, said
