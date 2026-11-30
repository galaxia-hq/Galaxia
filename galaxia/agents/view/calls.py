"""What the agent layer reads of an agent's calls beside their parts (events.py's `_read`; DESIGN.md "Step 11b: the
plan", phase 3): so that a reader of the events -- Chat's backend, which makes a turn's files and commands of them --
reads neither a harness's format nor its rules, nor a shell command, a patch or a script. Facts about each event,
never a view of a turn: which turn a call is in, what a file's lines were before it, how a file's changes are shown,
are the reader's.

    view(part), command(part)      a call as its harness's rules show it (data.parts' `view`); a shell call's command
                                   and the directory it runs in
    label(part, cwd)               a call in a line: a script's calls, its description, a command's line, ...
    doing                          work.py's: the kind of work a call does (its avatar's)
    call_reading(part, cwd, rules) what a call says it does to files, its paths read from `cwd` (the session's
                                   directory) -- {label, edits, read, search, shell, git, trees, writes, inner}
    result_reading(part, call, cwd, rules)
                                   what a call's result says of them: the lines a Read showed, what a command read
                                   (galaxia/utils/files/shell.py), a search's hits, a script's calls each with its own result
    touch_reading(conn, touch, channel, cwd)
                                   what ag's hook found a call did to a file, beside what git did then (`_git`):
                                   {ags, changed, trees}
    says_writes, temporary, ags, short_path, tool_name, HARNESS_FOLDERS, TEMPORARY

What git did to files in any of the gatherer's sessions (`_git`) is read once a touch is read with its call's
reading (`touch_reading`), and kept: in memory, by the database's file, and on disk (git_found.py).
"""
import functools
import os
import re
import tempfile
import threading
from typing import Dict, List, Optional

from galaxia.agents import harnesses
from galaxia.agents.harnesses import Shape, ToolCall
from galaxia.utils.files.shell import (
    GLOB, GREP_PATH_LINE, READ_LINE, _patch_files, _resolve, runs_git, shell_changes, shell_reads, worktrees_added)

from galaxia.agents.state import records as agent_records
from galaxia.agents.store import log as agent_log
from galaxia.agents.view import parts as view_parts
from galaxia.agents.store import git_found
from galaxia.agents.view.work import doing  # noqa: F401 - one of the readings, as events.py takes them
from galaxia.agents.store import home as paths
from galaxia.core.log import query  # the log's read schema: direct reads (step 19)

COMMAND_OUTPUT = 4000      # the most of a command's output sent


def view(part: dict) -> dict:
    """How a call is shown, as its harness's rules read it (data.parts' `view`: harness_kit's ToolCall.view); {} where
    no rules read it."""
    v = part.get("view")
    return v if isinstance(v, dict) else {}


def command(part: dict) -> tuple:
    """A shell call's command and the directory it runs in (None: the session's), as its harness's rules read it; ("",
    None) for any other call."""
    v = view(part)
    if v.get("shape") != Shape.SHELL:
        return "", None
    return str(v.get("command") or ""), v["cwd"] if isinstance(v.get("cwd"), str) and v["cwd"] else None


def shown(result: Optional[dict]) -> str:
    """A call's output as it printed it: its harness's own lines about the run taken off (data.parts' `shown`)."""
    result = result or {}
    return str(result.get("shown", result.get("text")) or "")


def _temporary_roots() -> tuple:
    roots = set()
    for r in ("/tmp", "/private/tmp", "/var/tmp", "/var/folders", tempfile.gettempdir(), os.environ.get("TMPDIR") or ""):
        if r:                                                          # macOS's /tmp is /private/tmp: named
            roots |= {os.path.normpath(r), os.path.realpath(r)}        # either way, on any system
    return tuple(sorted(roots))


TEMPORARY = _temporary_roots()   # the temporary folders: /tmp, macOS's per-user /var/folders/..., $TMPDIR


def _harness_folders() -> tuple:
    """Every harness's own folders and files (harness_kit's `own_folders`), as given and resolved."""
    return tuple(sorted({p for h in harnesses.HARNESSES.values() for f in h.own_folders()
                         for p in (os.path.abspath(f), os.path.realpath(f))}))


# the harnesses' own folders -- the sessions' transcripts, plans, memory -- and their settings files
HARNESS_FOLDERS = _harness_folders()


def under(path: str, roots) -> bool:
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def ags(path: str) -> bool:
    """Whether `path` is in ag's home (<Galaxia's home>/ag: the store's home.HOME), whose files ag itself writes as
    calls run: its databases at every model call, its logs."""
    return _ags(path, paths.HOME)


@functools.lru_cache(maxsize=16384)
def _ags(path: str, home: str) -> bool:
    """`ags`, worked out once a path and home: a long turn's calls touch the same files again and again."""
    return under(path, {home, os.path.realpath(home)})


def says_writes(part: dict, cwd: str) -> set:
    """The files a call says it changes, as its harness's rules show it (its view): a write's or an edit's file, a
    patch's, or a shell command's that says so."""
    v = view(part)
    shape = v.get("shape")
    if shape == Shape.SHELL:
        line, workdir = command(part)
        return {p for p, _, _ in shell_changes(line, _resolve(workdir, cwd) if workdir else cwd)[0]}
    if shape in (Shape.WRITE, Shape.EDIT):
        return {_resolve(v["path"], cwd)} if isinstance(v.get("path"), str) and v["path"] else set()
    if shape == Shape.PATCH:
        return {_resolve(p, cwd) for p, _, _ in _patch_files(str(v.get("patch") or ""))}
    return set()


def temporary(path: str) -> bool:
    """Whether `path` is in a temporary folder: a scratchpad's, a test's -- not the work itself."""
    return under(path, TEMPORARY)


# ------------------------------------------------------------------ a call in a line

MCP_TOOL = re.compile(r"^mcp__([^_]+(?:_[^_]+)*)__(.+)$")                # an MCP server's tool: mcp__<server>__<tool>
# where a harness keeps its memory of a directory (harness_kit's `memory_folder`), and a file in it
MEMORY = re.compile("|".join(f"(?:{h.memory_folder})(?P<in{i}>/.*)?$" for i, h in enumerate(harnesses.HARNESSES.values())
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


def label(part: dict, cwd: str) -> str:
    """A call in a line, as its harness's rules show it (its view): a script's calls; its own description; a shell
    command's line; a subagent by its name; a question by what it asks; a skill loaded; the harness's own line for it;
    else its tool and what it worked on."""
    v, name = view(part), part.get("name") or ""
    inp = part.get("input") if isinstance(part.get("input"), dict) else {}
    shape = v.get("shape")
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

def opened(rules, part: dict, result: Optional[dict]) -> List[tuple]:
    """[(call, its result)]: a script's calls (codex's code mode), each with its own result, as its harness's rules
    split them (`script_results`) -- the last also with what the script printed (`printed`), shown as its output; any
    other call as it is."""
    inner, printed = rules.script_results(ToolCall(part.get("id"), part.get("name") or "", part.get("input")),
                                          None if result is None else (result.get("text") or "", bool(result.get("error")))) \
        if part.get("calls") and rules is not None else ([], "")
    if not inner:
        return [(part, result)]
    views = list(part.get("calls") or [])
    out = []
    for n, (iid, name, inp, got) in enumerate(inner, 1):
        own = views[n - 1] if n - 1 < len(views) else {}
        q = {k: v for k, v in part.items() if k not in ("calls", "files", "label", "doing")}
        q.update(id=iid, name=name, input=inp, view=own.get("view") or {}, action=own.get("action"))
        r = None if got is None else {k: v for k, v in dict(result, text=got[0], error=got[1],
                                                               printed=printed if n == len(inner) else got[0]).items()
                                      if k not in ("shown", "exit", "took", "files", "spawned")}   # the script's
        out.append((q, r))
    return out


def _own(part: dict, cwd: str) -> dict:
    """What one call (not a script) says it does to files, its paths read from `cwd` (call_reading's doc)."""
    v = view(part)
    shape = v.get("shape")
    out: dict = {"label": label(part, cwd)}
    if shape == Shape.READ and isinstance(v.get("path"), str) and v["path"]:
        out["read"] = _resolve(v["path"], cwd)
    elif shape in (Shape.WRITE, Shape.EDIT, Shape.PATCH):
        edits = []                                              # [path, old (None: the whole file), new, whole?]
        if shape == Shape.WRITE:
            edits.append((v.get("path"), None, str(v.get("content") or ""), True))
        elif shape == Shape.EDIT:
            for e in v.get("edits") or []:
                edits.append((v.get("path"), str(e.get("old") or ""), str(e.get("new") or ""), False))
        else:                                                   # a patch: each file's hunks
            for path, how, hunks in _patch_files(str(v.get("patch") or "")):
                if how == "add":
                    edits.append((path, None, "\n".join(line for _, new in hunks for line in new), True))
                else:
                    for old, new in hunks:
                        edits.append((path, "\n".join(old), "\n".join(new), False))
        out["edits"] = [[_resolve(p, cwd), old, new, whole] for p, old, new, whole in edits if isinstance(p, str) and p]
    elif shape == Shape.SEARCH:
        out["search"] = _resolve(str(v.get("path") or "."), cwd)
    line, workdir = command(part)
    if shape == Shape.SHELL:
        here = _resolve(workdir, cwd) if workdir else cwd
        changes, _ = shell_changes(line, here)
        reads, _ = shell_reads(line, "", here)                      # (what it reads while no output came yet)
        out["shell"] = {"here": here, "changes": [[p, how, list(what) if how == "pairs" else what]
                                                   for p, how, what in changes if not GLOB.search(p)],
                        "reads": [[p, how, n, got] for p, how, n, got in reads if not GLOB.search(p)]}
    if runs_git(line):
        out["git"] = True
    if "worktree" in line:
        trees = worktrees_added(line, _resolve(workdir, cwd) if workdir else cwd)
        if trees:
            out["trees"] = sorted({p for t in trees for p in (t, os.path.realpath(t))})
    writes = says_writes(part, cwd)
    if writes:
        out["writes"] = sorted(writes)
    return out


def call_reading(part: dict, cwd: str, rules) -> dict:
    """What a call says it does to files, its paths read from `cwd` (the session's directory, as the reader names it):
    {label (`label` from `cwd`), read (a Read's file), edits ([[path, old, new, whole]]: a write's, an edit's, a
    patch's), search (a search's folder), shell ({here, changes: utils' shell.py's shell_changes, [[path, how,
    what]], a pattern's left out; reads: its shell_reads with no output yet}), git (it runs git so as to change a
    checkout's files), trees (the work trees it adds), writes (the files it says it changes)} -- and a script's calls
    (codex's code mode), each read as itself: `inner` [{id, name, input, view, action, files}], none yet with its
    result."""
    got = opened(rules, part, None)
    if len(got) == 1 and got[0][0] is part:
        return _own(part, cwd)
    return {"label": label(part, cwd),
            "inner": [{**{k: q.get(k) for k in ("id", "name", "input", "view", "action")}, "files": _own(q, cwd)}
                      for q, _ in got]}


def _found(part: dict, result: dict, cwd: str) -> dict:
    """What one call's result says of the files (result_reading's doc)."""
    v = view(part)
    shape = v.get("shape")
    error = bool(result.get("error"))
    text = result.get("text") or ""
    out: dict = {}
    if shape == Shape.READ:
        out["lines"] = [] if error else [[int(m.group(1)), m.group(2)] for m in map(READ_LINE.match, text.split("\n")) if m]
    elif shape == Shape.SHELL:
        line, workdir = command(part)
        here = _resolve(workdir, cwd) if workdir else cwd
        found, _ = shell_reads(line, "" if error else shown(result), here)
        out["reads"] = [[p, how, n, got] for p, how, n, got in found if not GLOB.search(p)]
    elif shape == Shape.SEARCH:
        root = _resolve(str(v.get("path") or "."), cwd)
        hits = []
        for line in text.split("\n") if not error else []:
            m = GREP_PATH_LINE.match(line)
            if m:
                hits.append([_resolve(m.group(1), root), int(m.group(2)), m.group(3)])
            elif line.strip().startswith("/") and " " not in line.strip():
                hits.append([_resolve(line.strip(), root), None, None])
        out["hits"] = hits
    return out


def result_reading(part: dict, call: Optional[dict], cwd: str, rules) -> dict:
    """What a call's result (`part`) says of the files, by its call (`call`: its part, as call_reading reads it):
    {lines (a Read's numbered lines, [[n, text]]), reads (a command's: utils' shell.py's shell_reads, [[path, how,
    n, got]]), hits (a search's: [[path, n, text]], n None for a file listed by name)} -- and a script's calls each
    with its own result (`inner`: [{id, name, input, view, action, files, result: {text, error, printed} or None,
    found}], `found` what that result says)."""
    if call is None:
        return {}
    got = opened(rules, call, part)
    if len(got) == 1 and got[0][0] is call:
        return _found(call, part, cwd)
    return {"inner": [{**{k: q.get(k) for k in ("id", "name", "input", "view", "action")}, "files": _own(q, cwd),
                       "result": None if r is None else {k: r.get(k) for k in ("text", "error", "printed")},
                       "found": {} if r is None else _found(q, r, cwd)} for q, r in got]}


# ------------------------------------------------------------------ what git did, as ag's hook found it

class _GitRead:
    """What `_git` has of one database, in this process: what it found up to row `last`; `waiting`, of that, found
    since row `kept` (what git_found.py keeps up to), not kept yet -- `fresh`: in place of what is kept."""

    def __init__(self, last: int = 0, found=(), fresh: bool = True):
        self.got: dict = {"calls": {}, "changed": {}, "trees": []}
        self.last = self.kept = last
        self.waiting: list = []
        self.fresh = fresh
        for f in found:
            _git_take(self.got, f)


_GIT: Dict[str, _GitRead] = {}   # a gatherer's database -> what `_git` has of it
_GIT_LOCK = threading.Lock()


def _git_take(got: dict, f) -> None:
    """One thing `_git` found (git_found.Found) taken into what it has (`got`)."""
    _, kind, cid, at, session, path, how = f
    if kind == git_found.CALL:
        got["calls"][cid] = (at, session)
    elif kind == git_found.CHANGED:
        got["changed"].setdefault(path, []).append((at, session, cid, how))
    elif kind == git_found.TREE:
        got["trees"].append({"root": path, "call": cid, "at": at})


#: ag's hook's id of a file touched (file_touches' `touched`): the call, how, the file -- what `_git`'s first read of a
#: database reads its touches by, from the index of ids alone (`_git_far`), not their records.
TOUCH_ID = re.compile(r"^file_touched:(.*?):(read|hit|created|modified|deleted|-):(.*)$", re.S)
#: Rows `_git` reads on by their records, as before; more (a database read first, or long unread): by the touches' ids.
GIT_FAR = 50_000
NO_GIT = {"calls": {}, "changed": {}, "trees": []}


def git(conn) -> dict:
    """What git did to files in any of the gatherer's sessions, as ag's hook found it: {calls: {id: (when stored,
    session)} -- the calls that ran git so as to change a checkout's files (`runs_git`: a pull, a merge, a checkout,
    `git worktree add` ...); changed: {path: [(when, session, call, how)]} -- the files they changed, and how (created,
    modified, deleted); trees: [{root, call, at}] -- the work trees `git worktree add` made, each told by the `.git` file
    it writes at the root ("gitdir: <repository>/.git/worktrees/<name>"), which the hook found a call (`call`: the one
    that made it, or one running then, of any session) created, recorded at `at`}. Kept, and read on from the last row
    read: a gatherer's calls and what they did to files are many, what git did far fewer. Kept on disk too
    (git_found.py): a platform started again reads on from where it was kept up to, not from the database's start.
    Of every session, as another's git changes the files a session's calls find changed."""
    types = query.type_ids(conn, ("tool_call", "file_touched"))
    if "file_touched" not in types:
        return NO_GIT
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = query.high_water(conn)
    with _GIT_LOCK:
        held = _GIT.get(path)
        if held is None:                             # not read in this process: as kept
            last, found = git_found.load(conn, path)
            held = _GIT[path] = _GitRead(last, found, fresh=not last)
        if top < held.last:                          # not the database read before: made again since
            held = _GIT[path] = _GitRead()
        if top == held.last:
            return held.got
        call, touch = types.get("tool_call", -1), types["file_touched"]
        found = _git_calls(conn, call, held.last, top)
        calls = dict.fromkeys(held.got["calls"], 0)                  # each, by the row it was found at
        for f in found:
            calls.setdefault(f[2], f[0])
        far = _git_far(conn, touch, held.last, top, calls) if top - held.last > GIT_FAR else None
        found = sorted(found + (far if far is not None else _git_near(conn, touch, held.last, top, calls)),
                       key=lambda f: f[0])
        for f in found:
            _git_take(held.got, f)
        held.last = top
        held.waiting += found
        if held.waiting or held.fresh or top - held.kept >= git_found.KEEP_ROWS:
            if git_found.save(conn, path, top, held.waiting, held.fresh):
                held.waiting, held.fresh, held.kept = [], False, top
        return held.got


def _git_calls(conn, call: int, last: int, top: int) -> list:
    """The calls of rows `last` to `top` that ran git so as to change files (`git`), as found: [git_found.Found]."""
    harness_of: Dict[str, Optional[str]] = {}        # each channel's harness, as its calls recorded it
    out = []
    for row_id, session, inserted, raw in conn.execute(
            "SELECT row_id, p_channel, inserted_at, payload_json FROM events WHERE event_type_id = ? AND row_id > ? "
            "AND row_id <= ? AND (text IS NULL OR text LIKE '%git%') ORDER BY row_id", (call, last, top)):
        session = session or ""
        if session not in harness_of:                # whether it ran git, read by its channel's harness's rules
            harness_of[session] = agent_records.harness_in(conn, session)
        for part in view_parts.parts("tool_call", raw, None, None, harness_of[session]):
            ran = [part] + list(part.get("calls") or [])                       # a script's calls, each
            if part.get("kind") == "call" and part.get("id") and any(runs_git(command(q)[0]) for q in ran):
                out.append((row_id, git_found.CALL, part["id"], agent_log.seconds(inserted), session, None, None))
    return out


def _git_tree(raw, cid, path, how) -> Optional[str]:
    """The root of the work tree a touch (its record `raw`) found made, by the `.git` file created there; else None."""
    t = agent_log.parsed(raw) if raw else None
    lines = t["detail"].get("lines") if isinstance(t, dict) and isinstance(t.get("detail"), dict) else None
    if lines and how == "created" and cid and isinstance(path, str) and path.endswith("/.git") \
            and str(lines[0]).startswith("gitdir: "):
        return path[:-len("/.git")]
    return None


def _git_near(conn, touch: int, last: int, top: int, calls: Dict[str, int]) -> list:
    """What git did as found in the files touched of rows `last` to `top`, read by their records -- `calls`, those that
    ran git, by the row each was found at: [git_found.Found]."""
    of = lambda key: f"json_extract(payload_json, '$.{key}')"      # noqa: E731
    out = []
    for row_id, session, inserted, cid, at_path, how, gitdir in conn.execute(
            f"SELECT row_id, p_channel, inserted_at, {of('call')}, {of('path')}, {of('how')}, "
            "CASE WHEN payload_json LIKE '%gitdir: %' THEN payload_json END "
            "FROM events WHERE event_type_id = ? AND row_id > ? AND row_id <= ? ORDER BY row_id", (touch, last, top)):
        at, session = agent_log.seconds(inserted), session or ""
        if calls.get(cid, row_id) < row_id and how in ("created", "modified", "deleted") and isinstance(at_path, str):
            out.append((row_id, git_found.CHANGED, cid, at, session, at_path, how))
        root = _git_tree(gitdir, cid, at_path, how)
        if root is not None:
            out.append((row_id, git_found.TREE, cid, at, session, root, None))
    return out


def _git_far(conn, touch: int, last: int, top: int, calls: Dict[str, int]) -> Optional[list]:
    """`_git_near`'s, read by the touches' ids (TOUCH_ID) from the index of ids alone -- the records of those git changed
    and of the `.git` files made read, no other: their records are the most of a database (every line a call read).
    None where a touch of those rows has no such id (not stored by ag's hook): read by their records then."""
    if not any(r[1] == "events_id" for r in conn.execute("PRAGMA index_list(events)")):
        return None
    ids, kept = [], 0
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
    out = []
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
            root = _git_tree(raw, cid, path, how) if tree else None
            if root is not None:
                out.append((row_id, git_found.TREE, cid, at, session, root, None))
    return out


#: How changes are told by a touch (file_touches' `how`): what changes a file.
CHANGES = ("created", "modified", "deleted")


def worktrees(conn, channel: str, cwd: str, harness: Optional[str]) -> frozenset:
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
    out = set()
    if tid is not None:
        for raw, text in conn.execute(
                f"SELECT payload_json, text FROM events WHERE event_type_id = ? AND ifnull(+{agent_log.CHANNEL}, '') = ? "
                f"AND instr(payload_json, 'worktree') > 0", (tid, channel)):
            for p in view_parts.parts("tool_call", raw, text, None, harness):       # (a script's own: not its calls')
                line, workdir = command(p)
                if p.get("kind") == "call" and p.get("id") and "worktree" in line:
                    for tree in worktrees_added(line, _resolve(workdir, cwd) if workdir else cwd):
                        out.update((tree, os.path.realpath(tree)))
    with _TREES_LOCK:
        _TREES[key] = (top, frozenset(out))
        while len(_TREES) > 256:
            _TREES.pop(next(iter(_TREES)))
    return frozenset(out)


_TREES: Dict[tuple, tuple] = {}
_TREES_LOCK = threading.Lock()


def touch_reading(conn, touch: dict, channel: str, cwd: str, harness: Optional[str]) -> dict:
    """What ag's hook found a call did to a file (`touch`: a file_touched record's payload, {call, path, how, ...}),
    beside what git did then, in any session (`git`): {ags (the file is in ag's home: ag's own write), changed ([[when,
    same]]: git's changes of the same kind to the file in other calls, when each was stored and whether in this
    session), trees ([[root, at, by, mine]]: the work trees git made the file is in -- when, whether by this call, and
    whether the session's own calls add it (`worktrees`))} -- what tells a change git made from the call's own."""
    path, how, cid = touch.get("path"), touch.get("how"), touch.get("call")
    if not isinstance(path, str) or how not in CHANGES:
        return {}
    out: dict = {"ags": ags(path)} if ags(path) else {}
    found = git(conn)
    changed = [[when, session == channel] for when, session, c, h in found["changed"].get(path, ()) if c != cid and h == how]
    trees = [w for w in found["trees"] if under(path, (w["root"],))]
    if changed:
        out["changed"] = changed
    if trees:
        mine = worktrees(conn, channel, cwd, harness) if how == "created" else frozenset()
        out["trees"] = [[w["root"], w["at"], w["call"] == cid, w["root"] in mine] for w in trees]
    return out
