"""What the agent layer reads of an agent's calls beside their parts (events.py's `_read`; DESIGN.md "Step 11b: the
plan", phase 3): so that a reader of the events -- Chat's backend, which makes a turn's files and commands of them --
reads neither a harness's format nor its rules, nor a shell command, a patch or a script. Facts about each event,
never a view of a turn: which turn a call is in, what a file's lines were before it, how a file's changes are shown,
are the reader's.

    view(part), command(part)      a call as its harness's rules show it (data.parts' `view`); a shell call's command
                                   and the directory it runs in
    label(part, cwd)               a call in a line: a galaxia_exec program's description; a script's calls, its
                                   description, a command's line, ...
    program_said(part)             a galaxia_exec call's description (the user's: the platform's told.ts), one line
    writes(part)                   a shell call's files its command says it changes, read from no directory (what
                                   tells Chat's backend a script that writes files: the kind of work it does)
    call_reading(part, cwd, rules) what a call says it does to files, its paths read from `cwd` (the session's
                                   directory) -- {label, edits, read, search, shell, git, trees, writes, inner}
    result_reading(part, call, cwd, rules)
                                   what a call's result says of them: the lines a Read showed, what a command read
                                   (galaxia/utils/files/shell.py), a search's hits, a script's calls each with its own result
    touch_reading(conn, touch, channel, cwd)
                                   what ag's hook found a call did to a file, beside what git did then (`_git`):
                                   {ags, changed, trees}
    says_writes, temporary, ags, short_path, tool_name, HARNESS_FOLDERS, TEMPORARY

What git did to files in any of the group's sessions (`git`) is read once a touch is read with its call's
reading (`touch_reading`): found here, in the records, and kept by galaxia/utils/files/git_found.py -- in memory, by
the database's file, and on disk, in agents.db (`KEPT`).
"""
import functools
import sqlite3
import os
import re
import threading
from contextlib import AbstractContextManager
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from galaxia.agents.execution.harnesses import Harness, Shape, ToolCall
from galaxia.utils.files import readings
from galaxia.utils.files.readings import (  # the library's reading of a call's files, as the view hands it on
    CHANGES, TEMPORARY as TEMPORARY, TOUCH_ID, command, says_writes as says_writes, shown as shown,
    temporary as temporary, view)
from galaxia.utils.files.shell import own_output, resolve_path, runs_git, worktrees_added
from galaxia.utils.files import git_found

from galaxia.agents.knowledge.agents import agent_records
from galaxia.agents import db as store
from galaxia.agents import log as agent_log
from galaxia.agents.knowledge.history import parts as view_parts
from galaxia.agents.model import message_types
from galaxia.core import home as paths
from galaxia.core.log import query  # the log's read schema: direct reads (step 19)
from galaxia.agents.execution.harnesses import registry

COMMAND_OUTPUT = 4000      # the most of a command's output sent


def _harness_folders() -> Tuple[Any, ...]:
    """Every harness's own folders and files (harness_kit's `own_folders`), as given and resolved."""
    return tuple(sorted({p for h in registry.load().values() for f in h.own_folders()
                         for p in (os.path.abspath(f), os.path.realpath(f))}))


# the harnesses' own folders -- the sessions' transcripts, plans, memory -- and their settings files
HARNESS_FOLDERS = _harness_folders()


def ags(path: str) -> bool:
    """Whether `path` is in a folder whose changes are no call's unless a call says it writes the file (the library's
    rule, rules.json): Galaxia's home -- the one this view's store is in -- ~/.claude, ~/.codex."""
    return readings.ags(path, paths.HOME)


def under(path: str, roots: Iterable[str]) -> bool:
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


# ------------------------------------------------------------------ a call in a line

MCP_TOOL = re.compile(r"^mcp__([^_]+(?:_[^_]+)*)__(.+)$")                # an MCP server's tool: mcp__<server>__<tool>
# where a harness keeps its memory of a directory (harness_kit's `memory_folder`), and a file in it
MEMORY = re.compile("|".join(f"(?:{h.memory_folder})(?P<in{i}>/.*)?$" for i, h in enumerate(registry.load().values())
                             if h.memory_folder) or r"(?!)")


def tool_name(name: str) -> str:
    """A tool's name as read: an MCP server's as "server · tool"."""
    m = MCP_TOOL.match(name or "")
    return f"{m.group(1)} · {m.group(2)}" if m else name


def short_path(path: str, cwd: str) -> str:
    """A file's path in a call's line: from the session's directory; a file of a harness's memory of a directory as
    memory/<file>; else from the home folder (~), or whole."""
    if cwd and path.startswith(cwd.rstrip("/") + "/"):
        return path[len(cwd.rstrip("/")) + 1:]
    m = MEMORY.search(path)
    if m:
        return "memory" + next((v for v in m.groupdict().values() if v), "")
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def program_said(part: Dict[str, Any]) -> Optional[str]:
    """A galaxia_exec call's description (its input's: the user's, the platform's told.ts), in one line; None: not a
    program's call, or one given none."""
    if message_types.bare(part.get("name")) != message_types.EXEC:
        return None
    said = agent_log.obj(part.get("input")).get("description")
    line = " ".join(said.split()) if isinstance(said, str) else ""
    return line[:200] or None


def label(part: Dict[str, Any], cwd: str) -> str:
    """A call in a line, as its harness's rules show it (its view): a galaxia_exec program's description, while it runs
    and once its calls are known (`program_said`); a script's calls; its own description; a shell command's line; a
    subagent by its name; a question by what it asks; a skill loaded; the harness's own line for it; else its tool and
    what it worked on."""
    v, name = view(part), part.get("name") or ""
    inp = agent_log.obj(part.get("input"))
    shape = v.get("shape")
    told = program_said(part)
    if told:
        return told
    if part.get("calls"):                            # a script, as the calls it makes
        return " · ".join(label(c, cwd) or c.get("name") or "" for c in part["calls"])[:200]
    if shape == Shape.SCRIPT:                        # a script that calls no tool: its first line
        first = next((x.strip() for x in str(v.get("code") or "").split("\n") if x.strip()), "")
        return f"Script {first}".strip()[:200]
    said = v.get("description") or inp.get("description")
    if isinstance(said, str) and said.strip():
        return said.strip()[:200]
    if shape == Shape.SHELL:
        return re.sub(r"^cd \S+ && ", "", command(part)[0].strip().split("\n")[0])[:200]
    if shape == Shape.AGENT and v.get("name"):
        return f"Agent {v['name']}"[:200]
    if shape == Shape.ASK and v.get("arg"):
        return f"Ask: {v['arg']}"[:200]
    if shape == Shape.SKILL and v.get("name"):
        return f"Load skill {v['name']}{' ' + v['args'] if str(v.get('args') or '').strip() else ''}"[:200]
    if isinstance(v.get("label"), str) and v["label"]:
        return v["label"][:200]
    path = v.get("path") if shape in (Shape.READ, Shape.WRITE, Shape.EDIT) else inp.get("file_path") or inp.get("notebook_path")
    target = path if isinstance(path, str) and path else v.get("pattern") or v.get("query") or v.get("url") \
        or inp.get("pattern") or inp.get("query") or inp.get("url") or inp.get("skill") or inp.get("prompt") or ""
    if isinstance(target, str) and target == path:
        target = short_path(target, cwd)
    elif isinstance(target, str) and cwd and target.startswith(cwd.rstrip("/") + "/"):
        target = target[len(cwd.rstrip("/")) + 1:]
    return f"{tool_name(name)} {target if isinstance(target, str) else ''}".strip()[:200]


# ------------------------------------------------------------------ a call's reading of files

def opened(rules: Optional[Harness], part: Dict[str, Any], result: Optional[Dict[str, Any]]) -> List[Tuple[Any, ...]]:
    """[(call, its result)]: a script's calls (codex's code mode), each with its own result, as its harness's rules
    split them (`script_results`) -- or a galaxia_exec program's, as the platform recorded them (`ran`: programs.py's
    `split`, put in by events.py's `_read`) -- the last also with what the script printed (`printed`), shown as its
    output; any other call as it is. A call of the platform's chat_say in it is none of them: the agent's message
    (parts.py, which leaves it out of the script's `calls`, in their order -- so each other's view is still its own).
    A command's result that is the script's whole output, not its own (shell.py's `own_output`), says so (`own`:
    false): what it read of a file is somewhere in it, not known where (readings.py's `_found`). A script's call of
    galaxia_exec whose run is recorded (`programs`: events.py's `_programs_in`) is its program's calls, in its place."""
    inner: List[Tuple[Any, ...]]
    printed: Optional[str]
    if part.get("ran") is not None:                  # a program's, recorded: what it printed its last call's output --
        text = "" if result is None else str(result.get("text") or "")         # but none (the platform's words for
        inner, printed = list(part["ran"]), None if text.strip() == NO_OUTPUT else text  # it): its last call's own
    else:
        inner, printed = rules.script_results(ToolCall(part.get("id"), part.get("name") or "", part.get("input")),
                                              None if result is None else (result.get("text") or "",
                                                                           bool(result.get("error")))) \
            if part.get("calls") and rules is not None else ([], "")
    inner = [x for x in inner if message_types.said(x[1], x[2]) is None]
    for k, ran, _ in sorted(part.get("programs") or [], key=lambda x: -x[0]):   # a script's programs (a Codex agent's
        if 0 <= k < len(inner):                                                  # galaxia_exec calls): each in place of
            inner[k:k + 1] = [tuple(x) for x in ran]                             # its call, its calls (events.py)
    if not inner:
        return [(part, result)]
    views: List[Any] = list(part.get("calls") or [])
    out: List[Tuple[Any, ...]] = []
    for n, (iid, name, inp, got) in enumerate(inner, 1):
        own: Dict[str, Any] = views[n - 1] if n - 1 < len(views) else {}
        q: Dict[str, Any] = {k: v for k, v in part.items() if k not in ("calls", "ran", "files", "label", "writes")}
        q.update(id=iid, name=name, input=inp, view=own.get("view") or {}, action=own.get("action"))
        last = printed if n == len(inner) and printed is not None else None
        r = None if got is None else {k: v for k, v in dict(result or {}, text=got[0], error=got[1],
                                                               printed=got[0] if last is None else last,
                                                               **({} if own_output(got) else {"own": False})).items()
                                      if k not in ("shown", "exit", "took", "files", "spawned", "waited")}   # the script's
        out.append((q, r))
    return out


#: What the platform answers for a galaxia_exec program that printed nothing (its agents/exec.ts).
NO_OUTPUT = "(no output)"


def _labelled(reading: Dict[str, Any], part: Dict[str, Any], cwd: str) -> Dict[str, Any]:
    """A reading of a call (the library's) with each call's line in it (`label`), as the view has always handed it."""
    if "inner" in reading:
        for q in reading["inner"]:
            q["files"] = {"label": label(q, cwd), **q["files"]}
    return {"label": label(part, cwd), **reading}


def writes(part: Dict[str, Any]) -> List[str]:
    """The files a shell call's command says it changes (the library's `says_writes`), read from no directory -- each
    as the command names it, a relative one from where it runs -- sorted; [] for any other call (a write's, an edit's
    or a patch's view names its own). What a reader of the events tells a script that writes files by: Chat's backend,
    the kind of work a call does (its avatar's)."""
    line, workdir = command(part)
    return list(_writes(line, workdir or "")) if line else []


@functools.lru_cache(maxsize=4096)
def _writes(line: str, workdir: str) -> Tuple[str, ...]:
    """`writes`, kept: a command's reading never changes, and a page of events is read again and again."""
    return tuple(sorted(says_writes({"view": {"shape": Shape.SHELL, "command": line, "cwd": workdir}}, "")))


def call_reading(part: Dict[str, Any], cwd: str, rules: Optional[Harness]) -> Dict[str, Any]:
    """What a call says it does to files, its paths read from `cwd` (the session's directory, as the reader names it):
    galaxia/utils/files/readings.py's `call_reading` -- a script's calls (codex's code mode) split by its harness's
    rules (`opened`) -- with each call's line (`label`)."""
    return _labelled(readings.call_reading(part, cwd, opened(rules, part, None)), part, cwd)


def result_reading(part: Dict[str, Any], call: Optional[Dict[str, Any]], cwd: str,
                   rules: Optional[Harness]) -> Dict[str, Any]:
    """What a call's result (`part`) says of the files, by its call (`call`): the library's `result_reading`, a
    script's calls each with its own result (`opened`), each inner call with its line (`label`)."""
    if call is None:
        return {}
    got = readings.result_reading(call, part, cwd, opened(rules, call, part))
    for q in got.get("inner") or ():
        q["files"] = {"label": label(q, cwd), **q["files"]}
    return got


# ------------------------------------------------------------------ what git did, as ag's hook found it

class _AgentsDb:
    """Where git_found.py keeps what `git` found: the agent layer's database (db.py), its two tables made there at their
    first write (git_found.py's own, as their rows are)."""

    def reading(self) -> AbstractContextManager[Optional[sqlite3.Connection]]:
        return store.reading()

    def writing(self, timeout: float) -> AbstractContextManager[sqlite3.Connection]:
        return store.transaction(timeout=timeout)


KEPT = _AgentsDb()
#: Rows `git` reads on by their records, as before; more (a database read first, or long unread): by the touches' ids.
GIT_FAR = 50_000


def mark(conn: sqlite3.Connection, row_id: int) -> Optional[str]:
    """What row `row_id` of the database `conn` is open on is: when it was stored, its type and its channel; None: no
    such row (git_found.py's `mark`: a row kept as read up to that is another now was made again since)."""
    r = conn.execute("SELECT inserted_at, event_type_id, ifnull(p_channel, '') FROM events WHERE row_id = ?",
                     (row_id,)).fetchone()
    return None if r is None else f"{r[0]}|{r[1]}|{r[2]}"


def git(conn: sqlite3.Connection) -> Dict[str, Any]:
    """What git did to files in any of the group's sessions, as ag's hook found it: {calls: {id: (when stored,
    session)} -- the calls that ran git so as to change a checkout's files (`runs_git`: a pull, a merge, a checkout,
    `git worktree add` ...); changed: {path: [(when, session, call, how)]} -- the files they changed, and how (created,
    modified, deleted); trees: [{root, call, at}] -- the work trees `git worktree add` made, each told by the `.git` file
    it writes at the root ("gitdir: <repository>/.git/worktrees/<name>"), which the hook found a call (`call`: the one
    that made it, or one running then, of any session) created, recorded at `at`}. Kept, and read on from the last row
    read (galaxia/utils/files/git_found.py's `git`, handed what is found here): a group's calls and what they did to
    files are many, what git did far fewer. Kept on disk too: a platform started again reads on from where it was kept
    up to, not from the database's start. Of every session, as another's git changes the files a session's calls find
    changed."""
    types = query.type_ids(conn, ("tool_call", "file_touched"))
    if "file_touched" not in types:
        return git_found.NO_GIT
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    call, touch = types.get("tool_call", -1), types["file_touched"]

    def find(last: int, top: int, known: Iterable[str]) -> List[git_found.Found]:
        """What git did in rows `last` to `top`, `known` the calls found to run git before: the calls that ran it, then
        what it did as the touches found it -- read by their records, or by their ids past GIT_FAR rows."""
        found = _git_calls(conn, call, last, top)
        calls = dict.fromkeys(known, 0)                              # each, by the row it was found at
        for f in found:
            calls.setdefault(f[2], f[0])
        far = _git_far(conn, touch, last, top, calls) if top - last > GIT_FAR else None
        return sorted(found + (far if far is not None else _git_near(conn, touch, last, top, calls)),
                      key=lambda f: f[0])

    return git_found.git(path, query.high_water(conn), find, lambda row_id: mark(conn, row_id), KEPT)


def _git_calls(conn: sqlite3.Connection, call: int, last: int, top: int) -> List[git_found.Found]:
    """The calls of rows `last` to `top` that ran git so as to change files (`git`), as found: [git_found.Found]."""
    harnesses_of: Dict[str, Optional[str]] = {}        # each channel's harness, as its calls recorded it
    out: List[git_found.Found] = []
    for row_id, session, inserted, raw in conn.execute(
            "SELECT row_id, p_channel, inserted_at, payload_json FROM events WHERE event_type_id = ? AND row_id > ? "
            "AND row_id <= ? AND (text IS NULL OR text LIKE '%git%') ORDER BY row_id", (call, last, top)):
        session = session or ""
        if session not in harnesses_of:                # whether it ran git, read by its channel's harness's rules
            harnesses_of[session] = agent_records.harness_in(conn, session)
        for part in view_parts.parts("tool_call", raw, None, None, harnesses_of[session]):
            ran = [part] + list(part.get("calls") or [])                       # a script's calls, each
            if part.get("kind") == "call" and part.get("id") and any(runs_git(command(q)[0]) for q in ran):
                out.append((row_id, git_found.CALL, part["id"], agent_log.seconds(inserted), session, None, None))
    return out


def _git_near(conn: sqlite3.Connection, touch: int, last: int, top: int,
              calls: Dict[str, int]) -> List[git_found.Found]:
    """What git did as found in the files touched of rows `last` to `top`, read by their records -- `calls`, those that
    ran git, by the row each was found at: [git_found.Found]."""
    of: Callable[[str], str] = lambda key: f"json_extract(payload_json, '$.{key}')"      # noqa: E731
    out: List[git_found.Found] = []
    for row_id, session, inserted, cid, at_path, how, gitdir in conn.execute(
            f"SELECT row_id, p_channel, inserted_at, {of('call')}, {of('path')}, {of('how')}, "
            "CASE WHEN payload_json LIKE '%gitdir: %' THEN payload_json END "
            "FROM events WHERE event_type_id = ? AND row_id > ? AND row_id <= ? ORDER BY row_id", (touch, last, top)):
        at, session = agent_log.seconds(inserted), session or ""
        if calls.get(cid, row_id) < row_id and how in ("created", "modified", "deleted") and isinstance(at_path, str):
            out.append((row_id, git_found.CHANGED, cid, at, session, at_path, how))
        root = readings.git_tree(gitdir, cid, at_path, how)
        if root is not None:
            out.append((row_id, git_found.TREE, cid, at, session, root, None))
    return out


def _git_far(conn: sqlite3.Connection, touch: int, last: int, top: int,
             calls: Dict[str, int]) -> Optional[List[git_found.Found]]:
    """`_git_near`'s, read by the touches' ids (TOUCH_ID) from the index of ids alone -- the records of those git changed
    and of the `.git` files made read, no other: their records are the most of a database (every line a call read).
    None where a touch of those rows has no such id (not stored by ag's hook): read by their records then."""
    if not any(r[1] == "events_id" for r in conn.execute("PRAGMA index_list(events)")):
        return None
    ids: List[Tuple[Any, ...]] = []
    kept = 0
    for session, eid, row_id in conn.execute(
            "SELECT ifnull(p_channel, ''), event_id, row_id FROM events INDEXED BY events_id "
            "WHERE event_id >= 'file_touched:' AND event_id < 'file_touched;'"):
        if last < row_id <= top:
            m = TOUCH_ID.match(eid)
            if m is None:
                return None
            kept += 1
            cid, how, path = m.group(1), m.group(2), m.group(3)
            changed = calls.get(cid, row_id) < row_id and how in ("created", "modified", "deleted") and path != "-"
            tree = how == "created" and bool(cid) and path.endswith("/.git")
            if changed or tree:
                ids.append((row_id, session, cid, how, path, changed, tree))
    count = conn.execute("SELECT count(*) FROM events WHERE event_type_id = ? AND row_id > ? AND row_id <= ?",
                         (touch, last, top)).fetchone()[0]
    if count != kept:                                # a touch with another id, or none: by the records
        return None
    out: List[git_found.Found] = []
    for k in range(0, len(ids), 500):
        part = ids[k:k + 500]
        got = {r[0]: r[1:] for r in conn.execute(
            f"SELECT row_id, inserted_at, CASE WHEN event_type_id = ? AND payload_json LIKE '%gitdir: %' "
            f"THEN payload_json END FROM events WHERE row_id IN ({', '.join('?' * len(part))})",
            (touch, *[p[0] for p in part]))}
        for row_id, session, cid, how, path, changed, tree in part:
            inserted, raw = got[row_id]
            at = agent_log.seconds(inserted)
            if changed:
                out.append((row_id, git_found.CHANGED, cid, at, session, path, how))
            root = readings.git_tree(raw, cid, path, how) if tree else None
            if root is not None:
                out.append((row_id, git_found.TREE, cid, at, session, root, None))
    return out


def worktrees(conn: sqlite3.Connection, channel: str, cwd: str, harness: Optional[str]) -> FrozenSet[str]:
    """The work trees the session's calls add (`git worktree add`), read from `cwd`: its calls that name a work tree
    (by the type's index where cheaper), read by its harness's rules. Kept, by the database's file, the channel, the
    directory and the newest row: asked only where a touch found a file made in a work tree another call made."""
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = query.high_water(conn)
    key = (path, channel, cwd)
    with _TREES_LOCK:
        got = _TREES.get(key)
        if got is not None and got[0] == top:
            return got[1]
    tid = query.type_ids(conn, ["tool_call"]).get("tool_call")
    out: Set[str] = set()
    if tid is not None:
        for raw, text in conn.execute(
                f"SELECT payload_json, text FROM events WHERE event_type_id = ? AND ifnull(+{agent_log.CHANNEL}, '') = ? "
                f"AND instr(payload_json, 'worktree') > 0", (tid, channel)):
            for p in view_parts.parts("tool_call", raw, text, None, harness):       # (a script's own: not its calls')
                line, workdir = command(p)
                if p.get("kind") == "call" and p.get("id") and "worktree" in line:
                    for tree in worktrees_added(line, resolve_path(workdir, cwd) if workdir else cwd):
                        out.update((tree, os.path.realpath(tree)))
    with _TREES_LOCK:
        _TREES[key] = (top, frozenset(out))
        while len(_TREES) > 256:
            _TREES.pop(next(iter(_TREES)))
    return frozenset(out)


_TREES: Dict[Tuple[Any, ...], Tuple[Any, ...]] = {}
_TREES_LOCK = threading.Lock()


def touch_reading(conn: sqlite3.Connection, touch: Dict[str, Any], channel: str, cwd: str, harness: Optional[str]) -> Dict[str, Any]:
    """What ag's hook found a call did to a file (`touch`: a file_touched record's payload, {call, path, how, ...}),
    beside what git did then, in any session (`git`): {ags (the file is in ag's home: ag's own write), changed ([[when,
    same]]: git's changes of the same kind to the file in other calls, when each was stored and whether in this
    session), trees ([[root, at, by, mine]]: the work trees git made the file is in -- when, whether by this call, and
    whether the session's own calls add it (`worktrees`))} -- what tells a change git made from the call's own."""
    path, how, cid = touch.get("path"), touch.get("how"), touch.get("call")
    if not isinstance(path, str) or how not in CHANGES:
        return {}
    out: Dict[str, Any] = {"ags": ags(path)} if ags(path) else {}
    found = git(conn)
    changed = [[when, session == channel] for when, session, c, h in found["changed"].get(path, ()) if c != cid and h == how]
    trees = [w for w in found["trees"] if under(path, (w["root"],))]
    if changed:
        out["changed"] = changed
    if trees:
        mine: FrozenSet[str] = worktrees(conn, channel, cwd, harness) if how == "created" else frozenset()
        out["trees"] = [[w["root"], w["at"], w["call"] == cid, w["root"] in mine] for w in trees]
    return out
