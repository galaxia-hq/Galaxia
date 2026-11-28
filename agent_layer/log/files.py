"""The files a session worked on, one turn at a time: for each file, the calls that touched it,
each with what it did -- the lines it read (by the Read tool, or by a shell command that only
prints part of a file: `sed -n`, `cat`, `head`, `tail`, `nl`, `grep -n`), the matches it found, or
what it changed, at the lines where: by an edit tool, or by a shell command whose change can be
read from it (`cat > F <<EOF`, `tee`, `sed -i`, a Python script that replaces constant strings in a
file and writes it back).

A codex code-mode call (`exec`: a script that calls the other tools) is read as the calls its script
makes (commands.opened_script), each in the list of commands and touching files as itself would.

A turn is what follows one of the user's messages, up to the next -- not counting one written while
the turn ran (Claude Code sent it mid-turn, or held it until the turn ended), which is part of it. Each call is read from the
event's parts (data.parts), so whichever harness wrote it; only the tools' names differ.

Where ag's hook server checked a call against the disk as it ran (`file_touched` events, recorded by
ag/integrations/tools/ag_orchestrator/file_touches/), that is what is shown of it: the files it read, kept where the
file says so, each marked checked (what the call showed of it is on disk) or not; what it changed,
at the lines the file itself says; and the files that changed while it ran, which it doesn't name.
A change it found to a file in ag's home (the databases and logs ag writes as calls run) is left out
unless the call says it writes the file -- as the hook server now does itself, for what it kept before.
What git changed (a pull, a merge, a checkout, a new work tree: `_git`) is told apart from the call's own
changes: the files changed by a call that ran git, and by any other call as one ran git, in any session.

Any other call (one from before the hook checked calls) is read from what the model saw alone
(harness_kit/shell.py): a Read's lines carry their numbers, but an edit carries only the text it
replaced. An edit is placed by finding that text among the lines seen of the file so far in the
session (earlier turns too); one that is not found is listed apart. The files themselves are never
read here: they show what the agent saw then, not what is there now.

And across the groups, who changed which files lately (`writers`): what the Files app lists beside each file
(AgentAPI's `writers`), and `ag actors who` (coordination.py)."""
import array
import base64
import bisect
import binascii
import collections
import dataclasses
import difflib
import functools
import glob
import hashlib
import json
import os
import pickle
import re
import sqlite3
import sys
import tempfile
import threading
import time
from typing import Dict, List, Optional, Tuple

import harness_kit
from harness_kit import Kind, Shape, ToolCall

from agent_layer.log import data, git_found, work
from home_kit import own, store
from home_kit import home as paths
from harness_kit.shell import (  # noqa: F401 - python_changes: tested here
    GLOB, GREP_PATH_LINE, READ_LINE, _patch_files, _resolve, python_changes, runs_git, shell_changes, shell_reads,
    worktrees_added)

MAX_ROWS = 4000            # the most lines one file shows in a turn
HELD_SECONDS = 30          # a message held until its turn ended: stored this close to when Claude Code sent it
LINE_CHARS = 400           # the most of one line's text sent
COMMAND_OUTPUT = 4000      # the most of a command's output sent
CONTEXT = 2                # the lines known around a change shown with it
GIT_WINDOW = 600.0         # seconds: how long ag's watcher keeps a change it saw (file_touches/watch.py's KEEP_SECONDS) --
                           # a call of another session's stored this close to one running git may have been found to
                           # make git's changes
SAME_ANSWER = 1.0          # seconds: calls of one session stored this close were made in one answer, run side by side
def _view(part: dict) -> dict:
    """How a call is shown, as its harness's rules read it (data.parts' `view`: harness_kit's ToolCall.view); {} where
    no rules read it."""
    v = part.get("view")
    return v if isinstance(v, dict) else {}


def _command(part: dict) -> tuple:
    """A shell call's command and the directory it runs in (None: the session's), as its harness's rules read it; ("",
    None) for any other call."""
    v = _view(part)
    if v.get("shape") != Shape.SHELL:
        return "", None
    return str(v.get("command") or ""), v["cwd"] if isinstance(v.get("cwd"), str) and v["cwd"] else None


def _shown(result: Optional[dict]) -> str:
    """A call's output as it printed it: its harness's own lines about the run taken off (data.parts' `shown`)."""
    result = result or {}
    return str(result.get("shown", result.get("text")) or "")


def _unsplit(shell: bool, text: str) -> dict:
    """A file a call read whose lines can't be told apart from the rest of its output (`cat a; cat b`),
    or one a Read showed no numbered lines of: the call's whole output (`text`, as it printed it), said to be that."""
    text = (text or "").rstrip("\n")
    if not text:
        return {"t": "note", "text": "read, but the output was empty"}
    note = ("the command's full output, with this file's lines somewhere in it"
            if shell else "the call's full output, without line numbers")
    return {"t": "output", "note": note, "lines": text.split("\n")}


def _temporary_roots() -> tuple:
    roots = set()
    for r in ("/tmp", "/private/tmp", "/var/tmp", "/var/folders", tempfile.gettempdir(), os.environ.get("TMPDIR") or ""):
        if r:                                                          # macOS's /tmp is /private/tmp: named
            roots |= {os.path.normpath(r), os.path.realpath(r)}        # either way, on any system
    return tuple(sorted(roots))


TEMPORARY = _temporary_roots()   # the temporary folders: /tmp, macOS's per-user /var/folders/..., $TMPDIR


def _harness_folders() -> tuple:
    """Every harness's own folders and files (harness_kit's `own_folders`), as given and resolved."""
    return tuple(sorted({p for h in harness_kit.HARNESSES.values() for f in h.own_folders()
                         for p in (os.path.abspath(f), os.path.realpath(f))}))


# the harnesses' own folders -- the sessions' transcripts, plans, memory -- and their settings files
HARNESS_FOLDERS = _harness_folders()


def _under(path: str, roots) -> bool:
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def ags(path: str) -> bool:
    """Whether `path` is in ag's home (<Galaxia's home>/ag: home_kit's home.HOME), whose files ag itself writes as
    calls run: its databases at every model call, its logs."""
    return _ags(path, paths.HOME)


@functools.lru_cache(maxsize=16384)
def _ags(path: str, home: str) -> bool:
    """`ags`, worked out once a path and home: a long turn's calls touch the same files again and again."""
    return _under(path, {home, os.path.realpath(home)})


def says_writes(part: dict, cwd: str) -> set:
    """The files a call says it changes, as its harness's rules show it (its view): a write's or an edit's file, a
    patch's, or a shell command's that says so."""
    v = _view(part)
    shape = v.get("shape")
    if shape == Shape.SHELL:
        command, workdir = _command(part)
        return {p for p, _, _ in shell_changes(command, _resolve(workdir, cwd) if workdir else cwd)[0]}
    if shape in (Shape.WRITE, Shape.EDIT):
        return {_resolve(v["path"], cwd)} if isinstance(v.get("path"), str) and v["path"] else set()
    if shape == Shape.PATCH:
        return {_resolve(p, cwd) for p, _, _ in _patch_files(str(v.get("patch") or ""))}
    return set()


def temporary(path: str) -> bool:
    """Whether `path` is in a temporary folder: a scratchpad's, a test's -- not the work itself."""
    return _under(path, TEMPORARY)



# ------------------------------------------------------------------ a file's lines, as known

class Sheet:
    """A file's lines by number, as far as they were seen in the session, kept current through the
    changes made to it: each {text}."""

    def __init__(self):
        self.rows: Dict[int, dict] = {}

    def text(self, n: int) -> Optional[str]:
        r = self.rows.get(n)
        return None if r is None else r["text"]

    def replace(self, at: int, old: List[str], new: List[str]) -> None:
        """Lines at..at+len(old)-1 replaced by `new`; the lines after moved along."""
        shift, end = len(new) - len(old), at + len(old)
        rows = {n if n < at else n + shift: r for n, r in self.rows.items() if n < at or n >= end}
        for i, t in enumerate(new):
            rows[at + i] = {"text": t}
        self.rows = rows


def place(known: Sheet, old: str, new: str):
    """Where `old` is among the lines known of a file: (first line, the whole lines it lies in, those
    lines with `new` in its place), or None when it is not there in full."""
    if not old:
        return None
    k = old.count("\n") + 1
    head = old.split("\n")[0]
    for a in sorted(known.rows):
        first = known.rows[a]["text"]
        if head not in first:
            continue
        span = [known.text(a + i) for i in range(k)]
        if any(t is None for t in span):
            continue
        joined = "\n".join(span)
        i = joined.find(old)
        if i < 0 or i > len(span[0]) or i + len(old) < len(joined) - len(span[-1]):
            continue
        return a, span, (joined[:i] + new + joined[i + len(old):]).split("\n")
    return None


# ------------------------------------------------------------------ the session, turn by turn

#: What the agent said and did: shown though a call that carried it was hung up on (`_events`).
AGENTS_OWN = ("agent_message", "agent_reasoning", "tool_call", "tool_output")


def _of(channel: str, after: int, before: Optional[int] = None, dense: bool = False) -> tuple:
    """SQL: the channel's events (`e`) from row `after` (0: all) to row `before` (None: the newest) -- (the condition,
    its arguments): from that row on by the rows' own order, the channel's index read whole being every one of its
    events; all of them, or a stretch of them (`before`), by that index -- its rows alone read, not every channel's
    between -- `dense`: a stretch the channel's rows are most of, by the rows' own order (the channel's index read whole
    at each stretch is every one of its events)."""
    if before is not None and dense:
        return f"e.row_id >= ? AND e.row_id < ? AND ifnull(+e.{data.CHANNEL}, '') = ?", (after, before, channel)
    if before is not None:
        return f"ifnull(e.{data.CHANNEL}, '') = ? AND e.row_id >= ? AND e.row_id < ?", (channel, after, before)
    if after:
        return f"e.row_id >= ? AND ifnull(+e.{data.CHANNEL}, '') = ?", (after, channel)
    return f"ifnull(e.{data.CHANNEL}, '') = ?", (channel,)


def _kept(conn, channel: str, stops: List[dict], tables: set) -> str:
    """SQL: the channel's events (`e`, its type `t`) kept, for `_events` -- not those a hang-up withdrew (its doc)."""
    if "_withdrawn" not in tables:
        return ""
    back = data.withdrawn_reads(conn, channel, tables, [s["at"] for s in stops if s["kind"] == "interrupted"])
    taken = " OR ".join(f"(w.read_id = {int(r)} AND w.row_id >= {int(w['said_row'])})"
                        for r, w in back.items() if w["said"] and w["failed"] and (not w["kept"] or w["again"]))
    own = ", ".join(f"'{t}'" for t in AGENTS_OWN)
    return (f" AND (t.name IN ({own}) OR e.row_id NOT IN (SELECT w.row_id FROM _withdrawn w WHERE w.read_id IS NULL"
            + (f" OR {taken}" if taken else "") + "))")


def _left_out(conn, channel: str, kept: str, before: int) -> frozenset:
    """The rows of the channel's events before row `before` that `_events` leaves out by `kept` (`_kept`): withdrawn --
    from the withdrawn rows (few), each its event by its row (CROSS JOIN: never the channel's every row, `_withdrawn`
    looked up for each)."""
    if not kept:
        return frozenset()
    return frozenset(r[0] for r in conn.execute(
        f"SELECT e.row_id FROM _withdrawn w0 CROSS JOIN events e ON e.row_id = w0.row_id LEFT JOIN event_types t "
        f"ON t.event_type_id = e.event_type_id WHERE w0.row_id < ? AND ifnull(+e.{data.CHANNEL}, '') = ? "
        f"AND NOT (1{kept})", (before, channel)))


def _events(conn, channel: str, stops: List[dict] = (), after: int = 0, pending: bool = True, kept: Optional[str] = None,
            before: Optional[int] = None, dense: bool = False):
    """The channel's events, oldest first, then what it has pending: (row_id, type, at, parts, said) -- parts unclipped,
    the lines of a long read all there; `said`, a user message's (kind, words) as its harness's rules read them when
    it was stored (its `kind` and `words` properties), else None: read here, from its parts. Not the user's message the
    harness took back (Esc before any of its answer came), nor what came with it (`_withdrawn`; data.py's
    `withdrawn_reads`): a call hung up on withdraws all it stored -- the turns before it, sent with it, among them, and
    the agent's own (AGENTS_OWN) -- but the harness keeps all that, and all of the call where the answer had begun, its
    record saying the turn was interrupted after (`stops`) -- unless it sent the message again as a newer row (`again`).
    A skill's instructions (its `kind` SKILL) carry in their note
    part the call that loaded them (`loaded_by`: its `call_id` property), which names the skill where they don't. From
    row `after` to row `before` (`_of`)."""
    columns = data._columns(conn, "events")
    said = "e.p_kind, e.p_words" if {"p_kind", "p_words"} <= columns else "NULL AS p_kind, NULL AS p_words"
    said += ", e.p_call_id" if "p_call_id" in columns else ", NULL AS p_call_id"
    if kept is None:
        kept = _kept(conn, channel, stops, data._tables(conn))
    # after a row: by the rows from there (the channel's index read whole would be every one of its events)
    where = _of(channel, after, before, dense)
    rows = conn.execute(
        f"SELECT e.row_id, t.name AS type, e.text, e.payload_json, e.inserted_at, {said} FROM events e "
        f"LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE {where[0]} "
        f"AND {data.NOT_RECORD}{kept} ORDER BY e.row_id", where[1]).fetchall()
    harness = data._harness(conn, channel)
    for r in rows:
        parts = data.parts(r["type"] or "?", r["payload_json"], r["text"], None, harness, r["p_kind"])
        if r["p_kind"] == Kind.SKILL and r["p_call_id"]:
            for p in parts:
                if p["kind"] == "note":
                    p["loaded_by"] = r["p_call_id"]
        yield (r["row_id"], r["type"] or "?", data._seconds(r["inserted_at"]), parts,
               (r["p_kind"], r["p_words"]) if r["p_kind"] and r["p_words"] is not None else None)
    for r in data.replies(conn, channel) if pending else ():
        yield None, r["type"], data._seconds(r["received_at"]), data.parts(r["type"], r["payload_json"], r["text"], None, harness), None


def _sent(conn, channel: str, after: int = 0, before: Optional[int] = None, dense: bool = False) -> List[tuple]:
    """The messages the session sent other actors of its gatherer (`ag actors send`, `new`), as the dashboard kept them
    (coordination.py's `actor_message`), oldest first: [(row_id, {kind, to, to_name, text, at})]."""
    out = []
    where = _of(channel, after, before, dense)
    for row_id, raw in conn.execute(f"SELECT e.row_id, e.payload_json FROM events e JOIN event_types t ON {data.BY_CHANNEL} "
                                    f"WHERE {where[0]} AND t.name = 'actor_message' ORDER BY e.row_id", where[1]):
        m = data._json(raw) or {}
        if isinstance(m.get("text"), str):
            out.append((row_id, {k: m.get(k) for k in ("kind", "to", "to_name", "text", "at")}))
    return out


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


def _git(conn) -> dict:
    """What git did to files in any of the gatherer's sessions, as ag's hook found it: {calls: {id: (when stored,
    session)} -- the calls that ran git so as to change a checkout's files (`runs_git`: a pull, a merge, a checkout,
    `git worktree add` ...); changed: {path: [(when, session, call, how)]} -- the files they changed, and how (created,
    modified, deleted); trees: [{root, call, at}] -- the work trees `git worktree add` made, each told by the `.git` file
    it writes at the root ("gitdir: <repository>/.git/worktrees/<name>"), which the hook found a call (`call`: the one
    that made it, or one running then, of any session) created, recorded at `at`}. Kept, and read on from the last row
    read: a gatherer's calls and what they did to files are many, what git did far fewer. Kept on disk too
    (git_found.py): a dashboard started again reads on from where it was kept up to, not from the database's start.
    Of every session, as another's git changes the files a session's calls find changed. Read only where a turn's change
    is weighed (`_pass`'s `by_git`): never for Chat's view."""
    types = dict(conn.execute("SELECT name, event_type_id FROM event_types WHERE name IN ('tool_call', 'file_touched')"))
    if "file_touched" not in types:
        return NO_GIT
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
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


def _lazy_git(conn, touched: bool):
    """`_git`, read once asked (a turn's change weighed), and only where the session's calls touched files."""
    got: list = []

    def git() -> dict:
        if not got:
            got.append(_git(conn) if touched else NO_GIT)
        return got[0]
    return git


def _git_calls(conn, call: int, last: int, top: int) -> list:
    """The calls of rows `last` to `top` that ran git so as to change files (`_git`), as found: [git_found.Found]."""
    harnesses: Dict[str, Optional[str]] = {}         # each channel's harness, as its calls recorded it
    out = []
    for row_id, session, inserted, raw in conn.execute(
            "SELECT row_id, p_channel, inserted_at, payload_json FROM events WHERE event_type_id = ? AND row_id > ? "
            "AND row_id <= ? AND (text IS NULL OR text LIKE '%git%') ORDER BY row_id", (call, last, top)):
        session = session or ""
        if session not in harnesses:                 # whether it ran git, read by its channel's harness's rules
            harnesses[session] = data._harness(conn, session)
        for part in data.parts("tool_call", raw, None, None, harnesses[session]):
            ran = [part] + list(part.get("calls") or [])                       # a script's calls, each
            if part.get("kind") == "call" and part.get("id") and any(runs_git(_command(q)[0]) for q in ran):
                out.append((row_id, git_found.CALL, part["id"], data._seconds(inserted), session, None, None))
    return out


def _git_tree(raw, cid, path, how) -> Optional[str]:
    """The root of the work tree a touch (its record `raw`) found made, by the `.git` file created there; else None."""
    t = data._json(raw) if raw else None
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
        at, session = data._seconds(inserted), session or ""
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
            at = data._seconds(inserted)
            if changed:
                out.append((row_id, git_found.CHANGED, cid, at, session, path, how))
            root = _git_tree(raw, cid, path, how) if tree else None
            if root is not None:
                out.append((row_id, git_found.TREE, cid, at, session, root, None))
    return out


TOUCH_KINDS = {"read": "read", "hit": "hit", "created": "write", "modified": "edit", "deleted": "delete"}
STOPS_READ = 1000          # the newest of a session's turns stopped short, as its record says, read


def _stops(conn, channel: str) -> List[dict]:
    """How the session's turns stopped short, as its harness's own record said as it was written (`turn_stopped`, as
    data.Record.stopped reads the newest): [{kind: "interrupted" (Esc) or "error" (it gave up on a model call), at,
    text: the error's words, status: its HTTP status, reason: why codex aborted it ("interrupted", "budget_limited")}],
    oldest first. Not the turns that ended as they do."""
    out = []
    for _, f in data._facts(conn, channel, ("turn_stopped",), STOPS_READ):
        if f.get("how") in ("interrupted", "error") and isinstance(f.get("at"), (int, float)):
            out.append({"kind": f["how"], "at": f["at"], "text": data._clip(f.get("error"), data.ERROR_CHARS) or None,
                        "status": f.get("status") if isinstance(f.get("status"), int) else None,
                        "reason": f.get("reason") if isinstance(f.get("reason"), str) else None})
    return out


def _interrupted(part: dict) -> bool:
    """Whether a note of the harness's in the conversation is its note that the user stopped the turn (Esc), sent with
    the next, as its rules read it (INTERRUPT: Claude Code's "[Request interrupted by user]", codex's <turn_aborted>)."""
    return (part.get("said") or {}).get("kind") == Kind.INTERRUPT


def _turn_starts(evs: list, held: List[dict]) -> tuple:
    """Where the session's turns start, of its events (`_events`'): ([(index, row_id, at, text, kind)], more) -- `more`,
    what the user wrote while a turn ran, by the turn's number: [{row_id, at, text, kind}]. A message written while a turn
    ran is part of it, not a turn of its own: one Claude Code sent mid-turn (wrapped), or held until the turn ended and
    sent then, as its record says (`held`, data.py's `meanwhile`: matched by its words, stored as it was sent -- or, one
    it holds and has not said it sent, stored after its `joins_after` -- taken out of it as matched); and codex's answers to
    what it asked as it worked (ASK_REPLY), which it sends as the user's while the turn runs."""
    starts, more = [], {}
    for i, (row_id, typ, at, parts, stored) in enumerate(evs):
        said = [p["text"] for p in parts if p["kind"] == "text" and p.get("role") == "user"]
        if said and typ == "user_message":
            kind, text = stored or harness_kit.words(said[0])   # the user's words, its harness's wrapper off
            meanwhile = kind in (Kind.MID_TURN, Kind.ASK_REPLY)
            if not meanwhile and at is not None:
                q = next((q for q in held if q["text"].strip() == said[0].strip()
                          and (abs(at - q["sent"]) <= HELD_SECONDS if q["sent"] is not None else at >= q["joins_after"])),
                         None)
                if q is not None:
                    held.remove(q)
                    meanwhile = True
            if meanwhile and starts:
                more.setdefault(len(starts) - 1, []).append({"row_id": row_id, "at": at, "text": text.rstrip(), "kind": kind})
            else:
                starts.append((i, row_id, at, text, kind))
    return starts, more


def _runs(numbered: List[tuple]) -> List[tuple]:
    """Numbered lines [(n, text)] as runs of consecutive lines: [(start, [text, ...])]."""
    runs: List[tuple] = []
    for n, t in numbered:
        if runs and runs[-1][0] + len(runs[-1][1]) == n:
            runs[-1][1].append(t)
        else:
            runs.append((n, [t]))
    return runs


class _Turn:
    def __init__(self, n, row_id, at, text):
        self.head = {"n": n, "row_id": row_id, "at": at, "text": text, "replies": [], "now": None, "more": [],
                     "last": None, "end": None, "stopped": None,   # end: its last event's time
                     "calls": 0}                                   # as many as `commands` lists
        self.acts: Dict[str, dict] = {}              # its calls, by id, for what it is doing (work.summary)
        self.skill: Optional[list] = None            # its last call counted, a Skill's: [the skill asked, loaded yet]
        self.files: Dict[str, dict] = {}
        self.commands: List[dict] = []
        self.order: List[str] = []
        self.current: Optional[dict] = None              # the call being read, as `commands` lists it
        self.went_on: Optional[float] = None             # when a message written as it ran last joined it (ag stored it)
        self.at_call: Optional[float] = None             # when it was made (its sources' `at`)
        self.marks: List[tuple] = []                     # (place among the session's calls, its `calls` counted by then)

    def file(self, path: str) -> dict:
        f = self.files.get(path)
        if f is None:
            f = self.files[path] = {"path": path, "sources": [], "kinds": set(), "git": set(), "created": False}
            self.order.append(path)
        return f

    def source(self, f: dict, via: str, kind: str, call: dict, error: bool, git: bool = False) -> int:
        """A call that touched `f`: the same call again (a read and a hit, five replacements) is one -- what git did as it
        ran (`git`) one apart, its kinds the file's `git`, not its `kinds`."""
        last = f["sources"][-1] if f["sources"] else None
        f["git" if git else "kinds"].add(kind)
        if self.current is not None and f["path"] not in self.current["files"]:
            self.current["files"].append(f["path"])
        if last and last["call"] is call and bool(last.get("git")) == git:
            last["kinds"] = sorted(set(last["kinds"]) | {kind})
            return len(f["sources"]) - 1
        f["sources"].append({"via": via, "kind": kind, "kinds": [kind], "error": error, "call": call, "blocks": [],
                             "at": self.at_call, **({"git": True} if git else {})})
        return len(f["sources"]) - 1

    def checked(self, f: dict, src: int, checked: Optional[bool], named: bool) -> None:
        """What the disk said of call `src`'s use of `f`: its lines there (True), not (False), not
        matched (None); `named`: the call names the file (else it changed while the call ran)."""
        s = f["sources"][src]
        if checked is not None:
            s["checked"] = checked if s.get("checked") is None else s["checked"] and checked
        else:
            s.setdefault("checked", None)
        if not named:
            s["unnamed"] = True

    @staticmethod
    def block(f: dict, src: int, b: dict) -> None:
        """What call `src` did to `f`: lines it read, matches it found, a change; matches gathered in one."""
        blocks = f["sources"][src]["blocks"]
        if b["t"] == "hits" and blocks and blocks[-1]["t"] == "hits":
            blocks[-1]["rows"] += b["rows"]
        else:
            blocks.append(b)


def _label(part: dict, cwd: str) -> str:
    """A call in a line, as its harness's rules show it (its view): a script's calls; its own description; a shell
    command's line; a subagent by its name; a question by what it asks; a skill loaded; the harness's own line for it;
    else its tool and what it worked on."""
    v, name = _view(part), part.get("name") or ""
    inp = part.get("input") if isinstance(part.get("input"), dict) else {}
    shape = v.get("shape")
    if part.get("calls"):                            # a script, as the calls it makes
        return " · ".join(_label(c, cwd) or c.get("name") or "" for c in part["calls"])[:200]
    if shape == Shape.SCRIPT:                        # a script that calls no tool: its first line
        first = next((x.strip() for x in str(v.get("code") or "").split("\n") if x.strip()), "")
        return f"Script {first}".strip()[:200]
    said = v.get("description") or inp.get("description")
    if isinstance(said, str) and said.strip():
        return said.strip()[:200]
    if shape == Shape.SHELL:
        return re.sub(r"^cd \S+ && ", "", _command(part)[0].strip().split("\n")[0])[:200]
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


MCP_TOOL = re.compile(r"^mcp__([^_]+(?:_[^_]+)*)__(.+)$")                # an MCP server's tool: mcp__<server>__<tool>
# where a harness keeps its memory of a directory (harness_kit's `memory_folder`), and a file in it
MEMORY = re.compile("|".join(f"(?:{h.memory_folder})(?P<in{i}>/.*)?$" for i, h in enumerate(harness_kit.HARNESSES.values())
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


def _opened(rules, part: dict, result: Optional[dict]) -> List[tuple]:
    """[(call, its result)]: a script's calls (codex's code mode), each with its own result, as its harness's rules
    split them (`script_results`) and the hook server checked them -- the last also with what the script printed
    (`printed`), shown as its output; any other call as it is."""
    inner, printed = rules.script_results(ToolCall(part.get("id"), part.get("name") or "", part.get("input")),
                                          None if result is None else (result.get("text") or "", bool(result.get("error")))) \
        if part.get("calls") and rules is not None else ([], "")
    if not inner:
        return [(part, result)]
    views = list(part.get("calls") or [])
    out = []
    for n, (iid, name, inp, got) in enumerate(inner, 1):
        own = views[n - 1] if n - 1 < len(views) else {}
        q = {k: v for k, v in part.items() if k != "calls"}
        q.update(id=iid, name=name, input=inp, view=own.get("view") or {}, action=own.get("action"))
        r = None if got is None else {k: v for k, v in dict(result, text=got[0], error=got[1],
                                                               printed=printed if n == len(inner) else got[0]).items()
                                      if k not in ("shown", "exit", "took")}       # the script's, not this call's
        out.append((q, r))
    return out


def _call_view(part: dict) -> dict:
    """A call as its source shows it: its tool, its input and its view (data.parts'), clipped."""
    return {"name": part.get("name"), "input": data._clip(part.get("input"), COMMAND_OUTPUT),
            "view": data._clip(_view(part), COMMAND_OUTPUT)}


# ------------------------------------------------------------------ the harness's notes, as the conversation shows them


def _json(text) -> Optional[dict]:
    """A tool's result that is a JSON object, as one; None for any other."""
    try:
        got = json.loads(text) if isinstance(text, str) else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None


NOTES = {Kind.SKILL: "skill", Kind.AGENT_REPORT: "report", Kind.PEER_MESSAGE: "peer", Kind.LOCAL_COMMAND: "command",
         Kind.COMMAND_OUTPUT: "printed"}
#: What a note's kind says that Chat shows (Part.detail), read by its harness's rules: one they read no more of (Claude
#: Code's <local-command-stdout>, its COMMAND_OUTPUT with no `text`) is not shown as one.
NEEDS = {"skill": ("instructions",), "report": ("text",), "peer": ("text",), "command": ("name",), "printed": ("text",)}


def _note(part: dict, loaded_by: Optional[dict] = None) -> Optional[dict]:
    """What a note of the harness's in the conversation is (`part`, as data.parts gives it), as the Chat view shows it --
    by its Kind and what that kind says, as its harness's rules read it (`said`: harness_kit's Part); None for a note
    of another kind:
        {kind: "skill", name, args, text}   a skill's instructions, loaded by the Skill tool or the user's /name -- or,
                                            stored as a skill's (`_events`), loaded by `loaded_by`, the Skill call
                                            ({} where it is not known), named by it where its instructions don't
        {kind: "report", from, text}        another session's message: a subagent's report as it hands back (codex's
                                            FINAL_ANSWER from another of its agents, `from` its agent path)
        {kind: "peer", name, text}          another session's message: one another Claude session sent this one
        {kind: "command", name}             a command the user ran that Claude Code runs itself (/context, /mcp): not
                                            shown, only matched with what was sent from the page
        {kind: "printed", text}             what a command the user ran with ! printed"""
    read = part.get("said") or {}
    kind, said = NOTES.get(read.get("kind")), read.get("detail") or {}
    if kind is None or not set(NEEDS[kind]) <= set(said):        # its rules read no more of it than its kind
        return None
    text = lambda k: str(said.get(k) or "")                     # noqa: E731
    if kind == "skill":
        inp = (loaded_by or {}).get("input") if isinstance((loaded_by or {}).get("input"), dict) else {}
        return {"kind": kind, "name": text("name") or str(inp.get("skill") or ""),
                "args": text("args") or str(inp.get("args") or ""), "text": text("instructions")}
    if kind == "report":
        return {"kind": kind, "from": text("from"), "text": text("text")}
    if kind == "peer":
        return {"kind": kind, "name": text("name"), "text": text("text")}
    if kind == "command":
        return {"kind": kind, "name": text("name")}
    if kind == "printed":
        return {"kind": kind, "text": text("text")[:COMMAND_OUTPUT]}
    return None


def _loaded(part: dict) -> List[tuple]:
    """The files a note of the harness's gives the agent the lines of, as its rules read it (Part.detail's `loaded`):
    [(path, [(n, line)], how)]."""
    return [tuple(x) for x in ((part.get("said") or {}).get("detail") or {}).get("loaded") or []]


def _changed(blocks: List[dict]) -> Optional[List[int]]:
    """The lines a call's changes to a file added and removed, [added, removed], counted as a diff counts them (the
    lines an edit's old and new text share left out); None when it made no change that can be counted: a read, a
    search, a file written whole over lines not seen."""
    added = removed = 0
    counted = False
    for b in blocks:
        if b["t"] == "diff":
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, b["old"], b["new"], autojunk=False).get_opcodes():
                if op != "equal":
                    removed, added = removed + i2 - i1, added + j2 - j1
            counted = True
        elif b["t"] == "append" or b["t"] == "write" and b.get("created"):
            ends = not b.get("cut") and b["lines"][-1:] == [""]     # its last newline: the end of a line, not one
            added += len(b["lines"]) + b.get("cut", 0) - ends
            counted = True
    return [added, removed] if counted else None


def _plus(a: Optional[List[int]], b: Optional[List[int]]) -> Optional[List[int]]:
    """Two counts of lines [added, removed] together; None for neither."""
    return a if b is None else b if a is None else [a[0] + b[0], a[1] + b[1]]


def files(gatherer: str, channel: str, turn: Optional[int] = None, cwd: str = "") -> dict:
    """The session's turns ({n, row_id, at, text, more, replies, now, last, work}: what the user asked, and what they wrote while it
    ran ({row_id, at, text}: sent mid-turn, or held until it ended; data.py's `meanwhile`) -- part of it, not a turn of its own; what the agent
    said back and thought, in order -- each {kind: "text", text} or {kind: "thinking", texts} (a run of
    thinking between two replies, its readable words: none when encrypted), and among them a subagent's report
    handed back (`_note`): {kind: "report", name (what the subagent was started for, else ""), text} -- each with
    `after`, how many of the turn's calls (as `calls` counts them) came before it; `ran`, the commands the user ran that Claude Code runs itself (/context,
    /mcp: not shown, but what was sent from the page is matched with them); `output`, what a command the user
    ran with ! printed, when it is one; what it was doing
    last -- {kind: "thinking"}, {kind: "call", id, text} (a call with no result yet), or None; and its latest
    call while nothing readable was said or thought after it -- {id, text, call, running, error, output} -- or
    None; and what its calls are doing and how they ended, work.summary's; `stopped`, how it stopped short -- interrupted
    (Esc), as the note the harness sent with the next turn says or its own record (`_stops`), or on an error it gave up
    on, as its record says: {kind, at (None: not known), text, status}, as data.py's actor's `stopped` -- or None, as
    for a turn that went on after the stop with a message written as it ran (Esc with one queued sends it at once);
    `calls`, as many as its list of calls below has), and for turn `turn` (None: the latest) the files it worked on, in
    the order first touched, each
        {path, kinds (read, edit, write, hit), created, changed (the lines its changes added and removed, [added,
         removed]: `_changed`; None for none counted),
         sources: [{via, kind, kinds, error, call, blocks, changed}]: the calls that touched it, in order, each
         with what it did to it -- blocks of {t: "lines", start (None: not known), lines} (read),
         {t: "hits", rows: [[n, text]]}, {t: "diff", at (None: not found), old, new, above, below
         ([[n, text]]: known lines around it)}, {t: "write", lines, created}, {t: "append", lines},
         {t: "image", row_id, id} (fetched by `image`), {t: "note", text}}; `call` None for a file Claude Code
         gave the agent the lines of itself (`_loaded`: one the user @-mentioned, a CLAUDE.md, its memory)
    `sent`, when it messaged other actors in it (`_sent`): [{kind, to, to_name, text, at}];
    and every call it made, in order: {text, error, running, call, output, files (the paths it touched), did (each
    one's kinds, by path), changed (the lines its changes added and removed, as above)} -- a skill
    loaded with them, as its Skill call, its instructions its output, or as a call of its own when the user typed its /name.
    Each source has `at`, when its call was made (None for what was not a call).
    A source the hook server checked on disk also has `checked` (True: what the call showed of the file
    is on disk; False: it is not; None: nothing to match), and `unnamed` when the file changed while
    the call ran but the call doesn't name it; its kinds may be "delete" too. A change git made as the call
    ran (`by_git`) is a source of its own with `git` true, its kinds the file's `git`, not its `kinds`, its
    lines not in the file's nor the command's `changed`, and the command's `git` ({path: kinds}) rather than
    its `did`. A file in a temporary folder (`temporary`) has `temporary` true.
    Relative paths in shell commands are taken from `cwd` (the session's directory). `home`: the
    user's home folder, which the page shows as ~.
    Of the turns, only the latest WINDOW (`windowed`): `turns_from`, the first one's number; `turns_count`, how many
    there are -- the rest as Chat's view gives them (chat_view.py's `turns_from`, `turns_to`)."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        return windowed(files_of(conn, channel, turn, cwd))
    finally:
        conn.close()


#: How many of a session's latest turns `files` and Chat's view give at first: the turns before them as the reader
#: scrolls up to them (Chat's view of those, by their numbers).
WINDOW = 20


def windowed(out: dict, start: Optional[int] = None, stop: Optional[int] = None) -> dict:
    """`out` (`files_of`'s, or Chat's view) with only its turns `start` to `stop` -- None: the latest WINDOW, and to
    the end -- each a copy of its own: `turns_from` the first one's number, `turns_count` how many there are in all."""
    turns = out.get("turns") or []
    count = len(turns)
    stop = count if stop is None else max(0, min(int(stop), count))
    start = max(0, stop - WINDOW) if start is None else max(0, min(int(start), stop))
    return dict(out, turns=[dict(t) for t in turns[start:stop]], turns_from=start, turns_count=count)


#: How many of a session's latest turns each read reads again (`files_of`): what came later may still change them -- a
#: call's result, a message the harness held, Esc, a subagent's report; the turns before them are kept as read (`_Carry`).
TAIL_TURNS = 4
#: How many turns more than TAIL_TURNS are read again before what is kept moves on, by them all at once: not every read.
STEP_TURNS = 8
#: How many sessions' earlier turns are kept, the latest read last.
KEPT_SESSIONS = 8


class _Stale(Exception):
    """What was kept of a session's earlier turns (`_Carry`) no longer holds: the session is read again from its start."""


class _Known:
    """Each file's lines as last seen (Sheet), over one pass on top of those kept (`base`, never changed): a file's own
    copy made as the pass first touches it."""

    def __init__(self, base: Optional[Dict[str, Sheet]] = None):
        self.base: Dict[str, Sheet] = base or {}
        self.mine: Dict[str, Sheet] = {}
        self.gone: set = set()

    def setdefault(self, path: str, new: Sheet) -> Sheet:
        got = self.mine.get(path)
        if got is None:
            was = self.base.get(path) if path not in self.gone else None
            if was is not None:
                new = Sheet()
                new.rows = dict(was.rows)
            got = self.mine[path] = new
        return got

    def __getitem__(self, path: str) -> Sheet:
        return self.setdefault(path, Sheet())

    def __setitem__(self, path: str, sheet: Sheet) -> None:
        self.mine[path] = sheet

    def pop(self, path: str, default=None):
        self.gone.add(path)
        return self.mine.pop(path, default)

    def flat(self) -> Dict[str, Sheet]:
        """What is known after the pass: those kept but dropped, those it touched in their place."""
        out = {p: v for p, v in self.base.items() if p not in self.gone}
        out.update(self.mine)
        return out


@dataclasses.dataclass(frozen=True)
class _Carry:
    """A session's earlier turns as one pass over them left them (`_pass`), up to row `row` -- the first of the turns
    after, its first message's: a read of the session reads only what came from there on, and passes over it on top of
    this. Never changed once made: a pass copies what it changes of it."""
    row: int                     # the first row of the turns after
    top: int                     # the newest row of the database when it was made
    heads: tuple                 # the earlier turns' heads, as `files` gives them -- but for the record's stops
    went_on: tuple               # when a message written as each ran last joined it (_Turn.went_on)
    ats: tuple                   # when each was asked (its head's `at`, 0 for none), and whether they are in order
    in_order: bool
    known: Dict[str, Sheet]      # each file's lines as last seen
    calls: Dict[str, dict]       # the calls an event after may name: the last turn's, and those with no result
    ids: frozenset               # every earlier call's id
    pending: frozenset           # those with no result
    agents: Dict[str, str]       # a subagent's id: what it was started for
    spawned: Dict[str, dict]     # a codex subagent's path: {n: the turn that started it, given: its report handed back}
    mine: frozenset              # the work trees the session's calls made
    used: frozenset              # the messages the harness held (data.meanwhile) the earlier turns' were matched with
    asked: tuple                 # the earlier turns' first messages: ((at, the text sent, stripped), ...)
    left_out: frozenset          # the earlier rows left out, withdrawn (`_left_out`)
    marks: tuple = ()            # where what was kept was on the way here, every MARK_TURNS turns or so (_Mark)


#: How many turns apart what is kept is marked on its way (`_Mark`): an earlier turn's files are read from the mark
#: before it to the one after it.
MARK_TURNS = 24


@dataclasses.dataclass(frozen=True)
class _Mark:
    """What was kept of a session's earlier turns at one point on its way (`_Carry`), as a pass over the turns after it
    needs it -- not their heads, nor what tells a later event finds it stale: an earlier turn's files are read from the
    mark before it (`_older`), its calls' results and files touched all before the mark after it (a later event naming
    one finds what is kept stale, its marks with it)."""
    row: int
    first: int                   # how many turns came before
    known: Dict[str, Sheet]
    calls: Dict[str, dict]
    agents: Dict[str, str]
    spawned: Dict[str, dict]
    used: frozenset


_KEPT: "collections.OrderedDict[tuple, _Carry]" = collections.OrderedDict()   # (database, channel, cwd) -> its carry
_KEPT_LOCK = threading.Lock()

#: What is kept of sessions is kept on disk too (`disk_keep`), in the agent layer's own folder of the home (home_kit's
#: own.py): <it>/DISK_FOLDER/<the database's digest>-<the session's>.pickle -- a read after the agent layer starts again
#: reads on from there, not from the session's start. Dropped as in memory (a late result or file touched of an earlier
#: call, an earlier event withdrawn, a message held by the harness: `_Stale`; the database made again: its row kept up
#: to not the same, `git_found.mark`), and on any change of what made it (`disk_format`: the code that reads a session).
DISK_FOLDER = "chat_kept"
#: The most sessions kept on disk, the least lately written let go first.
DISK_KEPT = 64
#: Raised when what is kept changes in a way its code's digest would not tell.
DISK_FORMAT = 1
_FORMAT: List[str] = []
#: What is read back of a file kept: nothing else (a file there that is not one of these is not read).
_KEPT_TYPES = {("builtins", n) for n in ("dict", "list", "tuple", "set", "frozenset", "str", "int", "float", "bool",
                                         "bytes", "complex")}


def disk_format() -> str:
    """The digest of what makes what is kept: DISK_FORMAT, Python's version, and the code that reads a session --
    this package's modules and harness_kit's (its rules): any change to them, and what is kept is read again."""
    if not _FORMAT:
        h = hashlib.sha1(f"{DISK_FORMAT}|{sys.version_info[:2]}".encode())
        here = os.path.dirname(os.path.abspath(__file__))
        state = os.path.join(os.path.dirname(here), "state")
        for f in sorted(glob.glob(os.path.join(here, "*.py")) + glob.glob(os.path.join(state, "*.py"))
                        + glob.glob(os.path.join(os.path.dirname(harness_kit.__file__), "**", "*.py"), recursive=True)):
            with open(f, "rb") as fh:
                h.update(fh.read())
        _FORMAT.append(h.hexdigest())
    return _FORMAT[0]


class _Unpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) in _KEPT_TYPES or (module == __name__ and name in ("_Carry", "_Mark", "Sheet")):
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f"not kept: {module}.{name}")


def _disk_path(kind: str, key: tuple) -> str:
    db = hashlib.sha1(str(key[0]).encode()).hexdigest()[:16]
    rest = hashlib.sha1(repr((kind,) + tuple(key[1:])).encode()).hexdigest()[:16]
    return os.path.join(own.folder(), DISK_FOLDER, f"{db}-{rest}.pickle")


_WRITES: "collections.OrderedDict[str, tuple]" = collections.OrderedDict()   # a file to keep -> what, the latest
_WRITES_LOCK = threading.Condition()
_WRITER: List[threading.Thread] = []


def disk_keep(conn, kind: str, key: tuple, row: int, value, wait: bool = False) -> None:
    """`value`, what is kept of `kind` ("files": a session's earlier turns; chat_view.py's reducer memory) for `key`
    (the database's file first), up to row `row` of the database (`conn`), kept on disk (DISK_FOLDER) -- by a thread of
    its own, the latest of each kept (what is kept is never changed once made), so that a read does not wait on it;
    `wait`: before this returns. Not kept where the folder can't be written: only a cache."""
    path = _disk_path(kind, key)
    item = {"format": disk_format(), "kind": kind, "key": key, "row": row, "mark": git_found.mark(conn, row),
            "value": value}
    with _WRITES_LOCK:
        _WRITES.pop(path, None)
        _WRITES[path] = item
        if not _WRITER or not _WRITER[0].is_alive():
            _WRITER[:] = [threading.Thread(target=_write_kept, name="chat-kept", daemon=True)]
            _WRITER[0].start()
        _WRITES_LOCK.notify_all()
        while wait and path in _WRITES:
            _WRITES_LOCK.wait(1.0)


def disk_kept_written() -> None:
    """Every `disk_keep` asked for so far written (a test's, before it looks)."""
    with _WRITES_LOCK:
        while _WRITES or _BUSY:
            _WRITES_LOCK.wait(1.0)


_BUSY: List[str] = []


def _write_kept() -> None:
    while True:
        with _WRITES_LOCK:
            while not _WRITES:
                if not _WRITES_LOCK.wait(30.0):
                    _WRITER.clear()
                    return
            path, item = _WRITES.popitem(last=False)
            _BUSY.append(path)
        try:
            _write_one(path, item)
        finally:
            with _WRITES_LOCK:
                _BUSY.remove(path)
                _WRITES_LOCK.notify_all()


def _write_one(path: str, item: dict) -> None:
    folder = os.path.dirname(path)
    try:
        os.makedirs(folder, exist_ok=True)
        blob = pickle.dumps(item, protocol=pickle.HIGHEST_PROTOCOL)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        new = not os.path.exists(path)
        os.replace(tmp, path)
        kept = glob.glob(os.path.join(folder, "*.pickle")) if new else ()   # (a session's first: the least lately
        if len(kept) > DISK_KEPT:                                            # written let go of)
            for old in sorted(kept, key=lambda k: os.stat(k).st_mtime)[:len(kept) - DISK_KEPT]:
                os.remove(old)
    except OSError:
        pass


def disk_kept(conn, kind: str, key: tuple):
    """What `disk_keep` kept of `kind` for `key`, as (its row, it) -- None: nothing, or of other code (`disk_format`),
    or of a database made again since (row `row` not the same, `git_found.mark`)."""
    with _WRITES_LOCK:
        got = _WRITES.get(_disk_path(kind, key))     # (asked to be kept, not written yet: as it will be)
    try:
        if got is None:
            with open(_disk_path(kind, key), "rb") as f:
                got = _Unpickler(f).load()
    except FileNotFoundError:
        return None
    except (OSError, pickle.UnpicklingError, EOFError, AttributeError, ValueError, TypeError, IndexError):
        return None
    if not isinstance(got, dict) or got.get("format") != disk_format() or got.get("kind") != kind \
            or got.get("key") != key or not isinstance(got.get("row"), int):
        return None
    if git_found.mark(conn, got["row"]) != got.get("mark"):
        return None
    return got["row"], got["value"]


def disk_forget(kind: Optional[str] = None, key: Optional[tuple] = None, path: Optional[str] = None) -> None:
    """What is kept on disk let go of: of `kind` for `key`; else of the database `path`; else all."""
    with _WRITES_LOCK:                               # (and what waits to be written)
        for p in [p for p in _WRITES if (kind is None or p == _disk_path(kind, key or ())) and
                  (path is None or os.path.basename(p).startswith(hashlib.sha1(str(path).encode()).hexdigest()[:16]))]:
            del _WRITES[p]
    disk_kept_written()
    if kind is not None and key is not None:
        found = [_disk_path(kind, key)]
    else:
        db = hashlib.sha1(str(path).encode()).hexdigest()[:16] if path is not None else "*"
        found = glob.glob(os.path.join(own.folder(), DISK_FOLDER, f"{db}-*.pickle"))
    for f in found:
        try:
            os.remove(f)
        except OSError:
            pass


def _held_key(q: dict) -> tuple:
    return (q.get("text"), q.get("sent"), q.get("joins_after"), q.get("written"))


def _matches(q: dict, at: Optional[float], text: str) -> bool:
    """Whether a message stored at `at` (its text as sent: `text`, stripped) is the one the harness held (`q`), as
    `_turn_starts` matches them."""
    return at is not None and q["text"].strip() == text and (
        abs(at - q["sent"]) <= HELD_SECONDS if q["sent"] is not None else at >= q["joins_after"])


def _held_earlier(carry: _Carry, held: List[dict]) -> bool:
    """Whether a message the harness held (`held`, those no earlier message was matched with) is one of the earlier
    turns' first messages: read from the session's start, that turn would be part of the one before. Only the latest
    are looked at: a held message is matched with one sent about when it was sent, or after it was queued."""
    for q in held:
        since = (q["sent"] - HELD_SECONDS) if q["sent"] is not None else q["joins_after"]
        if since is None:
            continue
        for at, text in reversed(carry.asked):
            if at is not None and at < since - 86400:            # (a day before: a clock put back between them)
                break
            if _matches(q, at, text):
                return True
    return False


def _boundary(evs: list, starts: list, first: int, rows: List[tuple], least: int) -> Optional[int]:
    """Where in `evs` (a session's events from the turn `first` on, their turns `starts`) what is kept may move on to:
    the index of the first event of the latest turn but TAIL_TURNS, at least STEP_TURNS turns on -- and no further
    than turn `least` -- whose first event is a message stored (a row) with nothing before it that comes with it (a note
    stored ahead of it), no call before it whose result or file touched (`rows`: (row, call)) came after it. None: none
    such."""
    last = len(starts) - TAIL_TURNS
    if last < STEP_TURNS:
        return None
    called, ended = {}, {}
    for row_id, _typ, _at, parts, _said in evs:
        for p in parts:
            if p["kind"] == "call" and p.get("id") and row_id is not None:
                called.setdefault(p["id"], row_id)
            elif p["kind"] == "result" and p.get("id") and row_id is not None:
                ended[p["id"]] = max(ended.get(p["id"], 0), row_id)
    for row, call in rows:
        if call:
            ended[call] = max(ended.get(call, 0), row)
    spans = [(c, ended[i]) for i, c in called.items() if i in ended]
    for k in range(last, STEP_TURNS - 1, -1):
        if first + k > least:
            continue
        i, row_id = starts[k][0], starts[k][1]
        if row_id is None or i == 0 or all(p["kind"] == "note" for p in evs[i - 1][3]):
            continue
        if any(c < row_id <= e for c, e in spans):
            continue
        return i
    return None


#: `files_of`'s turn for the turns alone, no turn's files: Chat's view, which weighs no change (nor reads `_git`).
NO_TURN = -1


def files_of(conn, channel: str, turn: Optional[int] = None, cwd: str = "", keep: bool = True) -> dict:
    """`files`, from a connection to the gatherer (left open): what one read of it at one moment says -- as Chat's view
    makes it (chat_view.py), and the recorded runs' replays. A long session's earlier turns are kept as read
    (`_Carry`, in memory, by the database's file, the channel and `cwd`): a read reads its events from the latest few
    turns on, and passes over them on top of what is kept -- the same as a pass from its start would make of them, but
    where what came later than it was kept changed an earlier turn (a result of its call, a file it touched, its event
    withdrawn, its message held by the harness), then read from the start again. `keep` false: from its start, nothing
    kept; so too for an earlier turn than those read again (`turn`; NO_TURN: the turns alone)."""
    stops = _stops(conn, channel)
    tables = data._tables(conn)
    kept = _kept(conn, channel, stops, tables)
    ctx = {"channel": channel, "cwd": cwd, "stops": stops, "held": data.meanwhile(conn, channel),
           "reports": data.record_of(conn, channel).reports(),
           "rules": harness_kit.get(data._harness(conn, channel) or harness_kit.DEFAULT)}
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "") if keep else ""
    key = (path, channel, cwd)
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    carry = None
    if path:
        with _KEPT_LOCK:
            carry = _KEPT.get(key)
        if carry is None:                            # not read in this process: as kept on disk
            got = disk_kept(conn, "files", key)
            carry = got[1] if got is not None and isinstance(got[1], _Carry) else None
            if carry is not None:
                with _KEPT_LOCK:
                    _KEPT[key] = carry
        if carry is not None and (top < carry.top or _left_out(conn, channel, kept, carry.row) != carry.left_out):
            carry = None                             # made again, or an earlier event withdrawn (or no longer)
            _forget(key)
    # a turn's files, one of those kept (or, nothing kept yet, it may be): read apart once what is kept is read on
    older = bool(path) and turn not in (None, NO_TURN) and (carry is None or turn < len(carry.heads))
    chunk = CHUNK_ROWS
    while True:
        try:
            out, left, carry = _read(conn, ctx, kept, carry, NO_TURN if older else turn, key if path else None, top,
                                     chunk)
            break
        except _Stale:                               # from the start, in longer stretches: at last in one
            _forget(key)
            if chunk is None:
                path, older = "", False              # (and then nothing kept: nothing to go stale)
            carry, chunk = None, chunk * 4 if chunk and chunk * 4 < top else None
    if not older:
        return out
    if carry is not None and turn < len(carry.heads):
        try:                                         # one of those kept: from the mark before it to the one after
            got = _older(conn, ctx, kept, carry, turn, left["mine"])
        except _Stale:
            got = None
        if got is not None:
            return dict(out, turn=turn, files=got["files"], commands=got["commands"])
        return _read(conn, ctx, kept, None, turn, None, top, None)[0]
    try:                                             # one of the latest after all: read again, it kept in full
        return _read(conn, ctx, kept, carry, turn, key, top, None)[0]
    except _Stale:
        _forget(key)
        return _read(conn, ctx, kept, None, turn, None, top, None)[0]


def _forget(key: tuple) -> None:
    with _KEPT_LOCK:
        _KEPT.pop(key, None)
    disk_forget("files", key)


def forget(path: Optional[str] = None) -> None:
    """What is kept of sessions' earlier turns (`_Carry`) forgotten: of the database `path`, or all -- for a database
    that had rows put in below its newest (a recorded run's replay), which no read on from the newest finds."""
    with _KEPT_LOCK:
        for key in [k for k in _KEPT if path is None or k[0] == path]:
            del _KEPT[key]
    disk_forget(path=path)


DENSE = 4                    # a stretch read by the rows' own order where they are this many for each of the channel's
#: How many of a session's rows (of its events and records) one read of them holds at most, about, where what is kept
#: moves on through them (`_chunked`): a session read from its start, or from what was kept long before, a stretch at a
#: time -- never all its events at once. A stretch with too few turns to move on by is read longer, twice as long.
CHUNK_ROWS = 20_000


def _read(conn, ctx: dict, kept: str, carry: Optional[_Carry], turn: Optional[int], key: Optional[tuple],
          top: int, chunk: Optional[int] = CHUNK_ROWS) -> dict:
    """`files_of`'s read, from `carry` on (None: from the start); what is kept moved on, with `key`, where it may -- in
    stretches of `chunk` rows (None: in one) while more than that are after it."""
    was = carry
    if key is not None and chunk:
        carry = _chunked(conn, ctx, kept, carry, turn, key, top, chunk)
    evs, rows, sent, ctx = _span(conn, ctx, kept, carry)
    if key is not None:
        got = _moved(conn, ctx, kept, carry, evs, rows, sent, turn, top, key)
        if got is not None:
            carry, evs, sent = got
    out, left = _pass(dict(ctx, sent=sent), evs, carry, turn, True)
    if key is not None and carry is not was:         # kept on disk as it moved on, the read having held
        disk_keep(conn, "files", key, carry.top, carry)
    return out, left, carry


def _older(conn, ctx: dict, kept: str, carry: _Carry, turn: int, mine) -> dict:
    """Turn `turn`'s files, `files_of`'s, of the turns kept (`carry`'s): read from the mark before it (`_Mark`; none:
    from the session's start) to the mark after it (or `carry`'s row), on top of what that mark kept -- its calls'
    results and files touched all come before the mark after it. `mine`: the work trees all the session's calls make."""
    marks = carry.marks
    m = next((m for m in reversed(marks) if m.first <= turn), None)
    end = min([x.row for x in marks if x.first > turn] + [carry.row])
    base = None if m is None else dataclasses.replace(
        carry, row=m.row, heads=carry.heads[:m.first], went_on=carry.went_on[:m.first], ats=carry.ats[:m.first],
        known=m.known, calls=m.calls, ids=frozenset(), pending=frozenset(), agents=m.agents, spawned=m.spawned,
        mine=frozenset(), used=m.used, asked=carry.asked[:m.first], marks=())
    # (a stretch of few rows by their own order: not the channel's index read whole for it)
    evs, _, sent, c = _span(conn, ctx, kept, base, end, end - (m.row if m is not None else 0) <= DENSE * CHUNK_ROWS)
    return _pass(dict(c, sent=sent, mine=mine), evs, base, turn, False)[0]


def _span(conn, ctx: dict, kept: str, carry: Optional[_Carry], before: Optional[int] = None,
          dense: bool = False) -> tuple:
    """The session's events from `carry` on (None: from its start) -- to row `before` (None: to its end, what it has
    pending with them) --, the files its calls touched and the messages it sent: (events, touches, sent, `ctx` with
    them). _Stale where a file touched is of an earlier turn's call."""
    channel = ctx["channel"]
    after = carry.row if carry is not None else 0
    evs = list(_events(conn, channel, ctx["stops"], after, pending=before is None, kept=kept, before=before, dense=dense))
    rows = _touch_rows(conn, channel, after, before, dense)
    if carry is not None and any(call in carry.ids for _, call, _ in rows):
        raise _Stale("a file touched by an earlier turn's call")
    touched: Dict[str, List[dict]] = {}
    for _, call, t in rows:
        touched.setdefault(call, []).append(t)
    sent = _sent(conn, channel, after, before, dense)
    return evs, rows, sent, dict(ctx, touched=touched, git=_lazy_git(conn, bool(touched)))


def _moved(conn, ctx: dict, kept: str, carry: Optional[_Carry], evs: list, rows: list, sent: list,
           turn: Optional[int], top: int, key: tuple) -> Optional[tuple]:
    """What is kept moved on over the events `evs` (`_span`'s, from `carry` on), where it may (`_boundary`), MARK_TURNS
    turns at most at a time, each a mark (`_Mark`): (the carry made, kept with `key`, the events after it, the messages
    sent after it); None where it may not."""
    channel, moved = ctx["channel"], None
    while True:
        first = len(carry.heads) if carry is not None else 0
        held = [q for q in ctx["held"] if carry is None or _held_key(q) not in carry.used]
        if carry is not None and _held_earlier(carry, held):
            raise _Stale("a message of an earlier turn's held by the harness")
        starts, _ = _turn_starts(evs, list(held))
        least, spans = turn if turn not in (None, NO_TURN) else first + len(starts), [(r, c) for r, c, _ in rows]
        j = _boundary(evs, starts, first, spans, least)          # as far as it may, as before -- in steps of
        if j is None:                                            # MARK_TURNS where that is further
            return moved
        step = max(MARK_TURNS, STEP_TURNS)
        if next(k for k, st in enumerate(starts) if st[0] == j) > step:
            j = _boundary(evs, starts, first, spans, first + step) or j
        row = evs[j][0]                              # those turns passed over once, kept
        _, run = _pass(dict(ctx, sent=[m for m in sent if m[0] < row]), evs[:j], carry, -1, False)
        carry = _carried(carry, run, row, top, _left_out(conn, channel, kept, row))
        with _KEPT_LOCK:
            _KEPT[key] = carry
            _KEPT.move_to_end(key)
            while len(_KEPT) > KEPT_SESSIONS:
                _KEPT.popitem(last=False)
        evs, sent, rows = evs[j:], [m for m in sent if m[0] >= row], [r for r in rows if r[0] >= row]
        moved = carry, evs, sent


def _chunked(conn, ctx: dict, kept: str, carry: Optional[_Carry], turn: Optional[int], key: tuple, top: int,
             chunk: int) -> Optional[_Carry]:
    """What is kept moved on through the session's rows from `carry` (None: its start), `chunk` of them at a time, while
    more than that come after it (CHUNK_ROWS): the carry it reached. A stretch it may not move on in (too few turns, a
    call's result after its end) is read again longer."""
    if carry is not None and top - carry.top <= chunk:
        return carry                                 # (read on from it as it was made: no more rows than a stretch)
    after = carry.row if carry is not None else 0
    rows = array.array("q", (r[0] for r in conn.execute(            # (the channel's index alone)
        f"SELECT row_id FROM events WHERE ifnull({data.CHANNEL}, '') = ? AND row_id >= ? ORDER BY row_id",
        (ctx["channel"], after))))
    tried = _TRIED.get(key)                          # rows read through since it was made, it not moving on
    since = max(carry.top, tried[1] if tried and tried[0] == carry.row else 0) if carry is not None else 0
    if carry is not None and len(rows) - bisect.bisect_right(rows, since) <= chunk:
        return carry
    at, size = 0, chunk
    while at + size < len(rows):
        dense = rows[at + size] - rows[at] <= DENSE * size        # (chat_view.py's DENSE)
        evs, touched, sent, c = _span(conn, ctx, kept, carry, rows[at + size], dense)
        got = _moved(conn, c, kept, carry, evs, touched, sent, turn, top, key)
        del evs, touched, sent, c
        if got is None:
            size *= 2
            continue
        carry, size = got[0], chunk
        at = bisect.bisect_left(rows, carry.row)
    if carry is not None and rows:
        _TRIED[key] = (carry.row, rows[-1])
    return carry


_TRIED: Dict[tuple, tuple] = {}   # (database, channel, cwd) -> (the row of what is kept, the last row `_chunked` read on
                                  # from it to, finding nowhere to move on)


def _carried(carry: Optional[_Carry], run: dict, row: int, top: int, left_out: frozenset) -> _Carry:
    """What a pass over the turns before row `row` (`run`, on top of `carry`) leaves to carry on."""
    base = carry.heads if carry is not None else ()
    heads = tuple(run["owned"].get(n, base[n]) for n in range(len(base))) + tuple(h.head for h in run["heads"])
    ats = tuple((h.get("at") or 0) for h in heads)
    ids = {p["id"] for _, p in run["order"] if p.get("kind") == "call" and p.get("id")}
    last = run["heads"][-1] if run["heads"] else None
    pending = (carry.pending if carry is not None else frozenset()) | {i for i in ids if i not in run["results"]}
    lasts = {p["id"] for t, p in run["order"] if t is last and p.get("kind") == "call" and p.get("id")}
    calls = {i: p for i, p in run["calls"].items() if i in pending or i in lasts}
    asked = (carry.asked if carry is not None else ()) + tuple(
        (at, text.strip()) for at, text in run["asked"])
    return _Carry(row=row, top=top, heads=heads,
                  went_on=(carry.went_on if carry is not None else ()) + tuple(h.went_on for h in run["heads"]),
                  ats=ats, in_order=all(a <= b for a, b in zip(ats, ats[1:])), known=run["known"].flat(), calls=calls,
                  ids=(carry.ids if carry is not None else frozenset()) | ids, pending=frozenset(pending),
                  agents=dict(run["agents"]), spawned={k: dict(v) for k, v in run["spawned"].items()},
                  mine=frozenset(run["mine"]), used=(carry.used if carry is not None else frozenset()) | run["used"],
                  asked=asked, left_out=left_out, marks=_marked(carry, run, row, heads, calls))


def _marked(carry: Optional[_Carry], run: dict, row: int, heads: tuple, calls: Dict[str, dict]) -> tuple:
    """`carry`'s marks, and one where a pass moved what is kept on to row `row` (`run`; the calls it keeps, `calls`),
    MARK_TURNS on from the last."""
    marks = carry.marks if carry is not None else ()
    if marks and len(heads) - marks[-1].first < MARK_TURNS:
        return marks
    known = run["known"].flat()
    return marks + (_Mark(row=row, first=len(heads), known=known, calls=calls, agents=dict(run["agents"]),
                          spawned={k: dict(v) for k, v in run["spawned"].items()},
                          used=(carry.used if carry is not None else frozenset()) | run["used"]),)


def _touch_rows(conn, channel: str, after: int = 0, before: Optional[int] = None, dense: bool = False) -> List[tuple]:
    """What the hook server found each of the session's calls did to files (from row `after` on): [(its row, the call's
    id, {path (None: it touched none), how, checked, named, detail})], oldest first -- as it recorded them (`file_touched`;
    an older gatherer's `_touches` copied there once). A call not checked has none."""
    out = []
    flag = lambda v: None if v is None else int(bool(v))          # noqa: E731 - 1, 0 or None, as the page reads them
    where = _of(channel, after, before, dense)
    for row, raw in conn.execute(f"SELECT e.row_id, e.payload_json FROM events e JOIN event_types t ON {data.BY_CHANNEL} "
                                 f"WHERE {where[0]} AND t.name = 'file_touched' ORDER BY e.row_id", where[1]):
        t = data._json(raw) or {}
        if t.get("call"):
            out.append((row, t["call"], {"path": t.get("path"), "how": t.get("how"), "checked": flag(t.get("checked")),
                                         "named": flag(t.get("named")),
                                         "detail": t["detail"] if isinstance(t.get("detail"), dict) else {}}))
    return out


def _pass(ctx: dict, evs: list, carry: Optional[_Carry], turn: Optional[int], final: bool) -> tuple:
    """One pass over a session's events `evs` -- all of them, or those from `carry`'s row on, on top of it: (`files`'
    answer, what the pass left: {heads, owned, order, calls, results, agents, spawned, mine, used, asked, known}). The
    turn `turn` (None: the latest; -1: none) kept in full. `final`: the session's events to its end, its pending
    answers among them -- the record's stops and its subagents' reports then put in."""
    channel, cwd, stops, touched, sent = ctx["channel"], ctx["cwd"], ctx["stops"], ctx["touched"], ctx["sent"]
    git_of, reports, rules = ctx["git"], ctx["reports"], ctx["rules"]
    base = carry.heads if carry is not None else ()
    first = len(base)
    owned: Dict[int, dict] = {}                      # an earlier turn's head this pass changes: its own copy
    known = _Known(carry.known if carry is not None else None)   # each file's lines as last seen, over the session
    calls: Dict[str, dict] = dict(carry.calls) if carry is not None else {}   # a call waiting for its result, by id
    mine: set = set(carry.mine) if carry is not None else set()   # the work trees the session's calls make
    mine |= set(ctx.get("mine") or ())               # (all of them, for an earlier turn read apart: `_older`)
    want = None

    def earlier(n: int) -> dict:
        h = owned.get(n)
        if h is None:
            h = owned[n] = dict(base[n], replies=list(base[n]["replies"]))
        return h

    def replies_of(n: Optional[int]) -> list:
        """The replies of turn `n` (None: of none, before the first message: kept nowhere)."""
        if n is None:
            return []
        return heads[n - first].head["replies"] if n >= first else earlier(n)["replies"]

    def knows(path) -> Sheet:
        return known.setdefault(path, Sheet())

    def change(rec, view, via: str, path: str, old: Optional[str], new: str, whole: bool, error: bool) -> None:
        """One change to a file, by an edit tool or a shell command: the whole new text (`whole`), or
        `old` replaced by `new`, placed among its lines seen so far (`at`: None when not found), with
        CONTEXT lines of what is known around it."""
        k = knows(path)
        src = f = None
        if rec:
            f = rec.file(path)
            src = rec.source(f, via, "write" if whole else "edit", view, error)
        if error:
            return
        if whole:
            lines = new.split("\n")
            if rec:
                f["created"] = f["created"] or not k.rows
                rec.block(f, src, {"t": "write", "lines": [l[:LINE_CHARS] for l in lines[:MAX_ROWS]],
                                   "cut": max(0, len(lines) - MAX_ROWS), "created": not k.rows})
            known[path] = Sheet()
            known[path].rows = {i + 1: {"text": t} for i, t in enumerate(lines)}
            return
        spot = place(k, old, new)
        if spot is None:
            if rec:
                rec.block(f, src, {"t": "diff", "at": None, "old": old[:COMMAND_OUTPUT].split("\n"),
                                   "new": new[:COMMAND_OUTPUT].split("\n")})
            return
        at, before, after = spot
        if rec:
            above = [[n, k.text(n)] for n in range(at - CONTEXT, at) if k.text(n) is not None]
            below = [[n + len(after) - len(before), k.text(n)] for n in range(at + len(before), at + len(before) + CONTEXT)
                     if k.text(n) is not None]
            rec.block(f, src, {"t": "diff", "at": at, "old": before, "new": after, "above": above, "below": below})
        k.replace(at, before, after)

    def by_git(part: dict, path: str, how: str, named, says, ran: bool) -> Optional[str]:
        """Whether git made the change (`how`: created, modified, deleted) ag's hook found call `part` made to `path`,
        not the call itself (unless it says it writes the file: `says`): "ran" -- the call ran git so as to change a
        checkout's files (`ran`: a pull, a merge, a checkout, `git worktree add` ...), or was found to create the `.git`
        of a new work tree the file is in; "meanwhile" -- the call doesn't name the file, and git made that change as the
        call ran, in another call: of this session, stored with it (SAME_ANSWER), of another, within the watcher's window
        (GIT_WINDOW) -- or, the file created, it is in a work tree made then, by no call of this session's (a checkout
        only creates); None: neither (`git`, `mine`)."""
        at, cid, git = part.get("_at"), part.get("id"), git_of()
        near = lambda when, session: at is not None and when is not None \
            and abs(at - when) <= (SAME_ANSWER if session == channel else GIT_WINDOW)    # noqa: E731
        if ran or any(cid == w["call"] and _under(path, (w["root"],)) for w in git["trees"]):
            whose = "ran"
        elif named == 0 and (any(c != cid and h == how and near(when, s) for when, s, c, h in git["changed"].get(path, ()))
                             or how == "created" and any(_under(path, (w["root"],)) and w["root"] not in mine
                                                         and near(w["at"], None) for w in git["trees"])):
            whose = "meanwhile"
        else:
            return None
        return None if says(path) else whose

    def from_disk(rec, view, via: str, part: dict, result: dict, rows: List[dict], error: bool) -> None:
        """A call as the hook server found it on disk (`_touches`): the files it read and changed."""
        said = []                                           # the files the call says it writes, once asked
        ran = runs_git(_command(part)[0])

        def says(path: str) -> bool:
            if not said:
                said.append(says_writes(part, cwd))
            return path in said[0]

        for r in rows:
            path, how, d = r["path"], r["how"], r["detail"]
            if path is None or how not in TOUCH_KINDS:
                continue
            if how == "read":                               # what is known of the file, for calls not checked
                for start, lines in d.get("lines") or []:
                    for i, line in enumerate(lines if start is not None else []):
                        knows(path).rows[start + i] = {"text": line}
            elif how == "created" and not d.get("cut"):
                known[path] = Sheet()
                known[path].rows = {i + 1: {"text": t} for i, t in enumerate(d.get("lines") or [])}
            elif how in ("modified", "deleted"):
                known.pop(path, None)
            changing = how in ("created", "modified", "deleted")
            if changing and ags(path) and not says(path):
                continue                                    # ag's own write: kept before the hook server left them out
            if not rec:
                continue
            gits = by_git(part, path, how, r["named"], says, ran) if changing else None
            f = rec.file(path)
            src = rec.source(f, via, TOUCH_KINDS[how], view, error, bool(gits))
            unnamed = changing and r["named"] == 0
            rec.checked(f, src, None if r["checked"] is None else bool(r["checked"]), not unnamed)
            if gits == "meanwhile":
                rec.block(f, src, {"t": "note", "text": "changed by git in another call while this ran"})
            elif unnamed:
                rec.block(f, src, {"t": "note", "text": "changed while this ran, though the call doesn't name it"})
            if how == "read":
                if d.get("image") and result.get("row_id") is not None:
                    rec.block(f, src, {"t": "image", "row_id": result["row_id"], "id": part.get("id")})
                elif d.get("unsplit"):
                    rec.block(f, src, _unsplit(_view(part).get("shape") == Shape.SHELL, _shown(result)))
                for start, lines in d.get("lines") or []:
                    rec.block(f, src, {"t": "lines", "start": start, "lines": lines})
            elif how == "hit":
                if d.get("listed"):
                    rec.block(f, src, {"t": "note", "text": "listed by name"})
                if d.get("hits"):
                    rec.block(f, src, {"t": "hits", "rows": d["hits"]})
            elif how == "created":
                f["created"] = f["created"] or not gits
                rec.block(f, src, {"t": "write", "lines": d.get("lines") or [], "cut": d.get("cut", 0), "created": True})
            elif how == "modified":
                for h in d.get("hunks") or []:
                    if h.get("more"):
                        rec.block(f, src, {"t": "note", "text": "more changes not shown"})
                    else:
                        rec.block(f, src, {"t": "diff", "at": h.get("at"), "old": h.get("old") or [], "new": h.get("new") or [],
                                           "above": h.get("above") or [], "below": h.get("below") or []})
                if not d.get("hunks"):
                    rec.block(f, src, {"t": "note", "text": "changed at unknown lines. It wasn't seen before "
                                                            "or isn't text."})
            else:
                rec.block(f, src, {"t": "note", "text": "deleted"})

    def loaded(t: Optional[_Turn], part: dict) -> None:
        """A file Claude Code gave the agent the lines of in a note (`_loaded`): read, at its line numbers."""
        path = part["path"]
        for n, line in part["rows"]:
            knows(path).rows[n] = {"text": line}
        rec = t if t is not None and t is want else None
        if rec:
            rec.current = None                                  # no call of the agent's
            f = rec.file(path)
            src = rec.source(f, part["via"], "read", None, False)
            for start, lines in _runs(part["rows"]):
                rec.block(f, src, {"t": "lines", "start": start, "lines": lines})

    def skilled(t: Optional[_Turn], n: dict) -> None:
        """A skill Claude Code loaded (`_note`), among the turn's calls: the Skill call that loaded it, its instructions
        as its output; else, the user having typed its /name, a call of its own."""
        if t is not None:                                       # counted as `commands` lists it, in every turn
            asked = t.skill[0] if t.skill and not t.skill[1] else ""
            if asked and (asked == n["name"] or asked.endswith(":" + n["name"])):
                t.skill[1] = True
            else:
                t.head["calls"] += 1
                t.skill = [n["name"], True]
        rec = t if t is not None and t is want else None
        if rec is None:
            return
        rec.current = None
        last = rec.commands[-1] if rec.commands else None
        v = ((last or {}).get("call") or {}).get("view") or {}
        asked = str(v.get("name") or "") if v.get("shape") == Shape.SKILL else ""
        if asked and (asked == n["name"] or asked.endswith(":" + n["name"])) and not last.get("loaded"):
            last.update(output=n["text"][:COMMAND_OUTPUT], loaded=True)
            return
        rec.commands.append({"text": f"Load skill {n['name']}{' ' + n['args'] if n['args'] else ''}"[:200], "error": False,
                             "running": False, "call": {"name": "skill", "input": {"skill": n["name"], "args": n["args"]},
                                                        "view": {"shape": Shape.SKILL, "title": "Skill", "name": n["name"],
                                                                 "args": n["args"]}},
                             "output": n["text"][:COMMAND_OUTPUT], "files": [], "loaded": True})

    def apply(t: Optional[_Turn], part: dict, result: Optional[dict]) -> None:
        name, v = part.get("name") or "", _view(part)
        shape = v.get("shape")
        error = bool(result and result.get("error"))
        text, shown = (result or {}).get("text") or "", _shown(result)
        if t is not None and shape != Shape.TODO:                  # counted as `commands` lists it, in every turn
            t.head["calls"] += 1
            t.skill = [str(v.get("name") or ""), False] if shape == Shape.SKILL else None
        rec = t if t is not None and t is want else None          # only the asked-for turn is kept in full
        view = _call_view(part) if rec else None
        if rec:                                                 # every call, in order, with the files it touched
            rec.current = None if shape == Shape.TODO else {
                "text": _label(part, cwd), "error": error, "running": result is None, "call": view,
                "output": (result or {}).get("printed", shown)[:COMMAND_OUTPUT], "exit": (result or {}).get("exit"),
                "took": (result or {}).get("took"), "files": []}
            if rec.current:
                rec.commands.append(rec.current)
        rows = touched.get(part.get("id")) if part.get("id") and result is not None else None
        if rows is not None:                                    # checked on disk as it ran: as found there
            desc = v.get("description") if isinstance(v.get("description"), str) else ""
            command = _command(part)[0]
            via = desc.strip()[:200] or (re.sub(r"^cd \S+ && ", "", command.split("\n")[0])[:200] if command else name)
            from_disk(rec, view, via, part, result, rows, error)
            return
        if shape == Shape.READ and isinstance(v.get("path"), str) and v["path"]:
            path = _resolve(v["path"], cwd)
            got = [] if error else [(int(m.group(1)), m.group(2)) for m in map(READ_LINE.match, text.split("\n")) if m]
            for n, line in got:
                knows(path).rows[n] = {"text": line}
            if rec:
                f = rec.file(path)
                image = text.strip() == "[image]"
                src = rec.source(f, name, "read", view, error)       # an image is read like any file: its content an image
                if image and result.get("row_id") is not None:
                    rec.block(f, src, {"t": "image", "row_id": result["row_id"], "id": part.get("id")})
                for start, lines in _runs(got):
                    rec.block(f, src, {"t": "lines", "start": start, "lines": lines})
            return
        if shape in (Shape.WRITE, Shape.EDIT, Shape.PATCH):
            edits = []                                              # (path, old, new, whole file?)
            if shape == Shape.WRITE:
                edits.append((v.get("path"), None, str(v.get("content") or ""), True))
            elif shape == Shape.EDIT:
                for e in v.get("edits") or []:
                    edits.append((v.get("path"), str(e.get("old") or ""), str(e.get("new") or ""), False))
            else:                                                   # a patch: each file's hunks
                for path, how, hunks in _patch_files(str(v.get("patch") or "")):
                    if how == "add":
                        edits.append((path, None, "\n".join(l for _, new in hunks for l in new), True))
                    else:
                        for old, new in hunks:
                            edits.append((path, "\n".join(old), "\n".join(new), False))
            for path, old, new, whole in edits:
                if isinstance(path, str) and path:
                    change(rec, view, name, _resolve(path, cwd), old, new, whole, error)
            return
        if shape == Shape.SHELL:
            command, workdir = _command(part)
            here = _resolve(workdir, cwd) if workdir else cwd
            found, _ = shell_reads(command, "" if error else shown, here)
            changes, _ = shell_changes(command, here)
            found = [x for x in found if not GLOB.search(x[0])]      # a pattern: which files, not known here
            changes = [c for c in changes if not GLOB.search(c[0])]
            for path, how, n, got in found:
                if how == "lines" and n is not None:
                    for i, line in enumerate(got):
                        knows(path).rows[n + i] = {"text": line}
                elif how == "hit" and n not in knows(path).rows:  # a match is its whole line
                    knows(path).rows[n] = {"text": got}
            desc = v.get("description") if isinstance(v.get("description"), str) else ""
            via = desc or re.sub(r"^cd \S+ && ", "", command.split("\n")[0])[:200]
            for path, how, what in changes:
                if how == "write":
                    change(rec, view, via, path, None, what, True, error)
                elif how == "pairs":
                    for old, new in what:
                        change(rec, view, via, path, old, new, False, error)
                else:                                       # added to, or changed in a way the command doesn't say
                    if rec:
                        f = rec.file(path)
                        src = rec.source(f, via, "edit", view, error)
                        rec.block(f, src, {"t": "append", "lines": what[:COMMAND_OUTPUT].split("\n")} if how == "append"
                                  else {"t": "note", "text": f"changed by {what} at unknown lines"})
                    if how == "changed" and not error:
                        known.pop(path, None)               # its lines are no longer known
            if rec:
                noted = set()
                for path, how, n, got in found:
                    f = rec.file(path)
                    if how == "hit":
                        rec.block(f, rec.source(f, via, "hit", view, error), {"t": "hits", "rows": [[n, got[:LINE_CHARS]]]})
                    elif how == "maybe":                    # searched with others: whose each match is, not known
                        src = rec.source(f, via, "hit", view, error)
                        if path not in noted:
                            noted.add(path)
                            rec.block(f, src, {"t": "note", "text": "searched together with other files, so its "
                                                                    "matches can't be told apart"})
                    else:
                        src = rec.source(f, via, "read", view, error)
                        if how == "lines":                  # start None: where in the file is not known
                            rec.block(f, src, {"t": "lines", "start": n, "lines": got})
                        else:
                            rec.block(f, src, _unsplit(True, shown))
            return
        if shape == Shape.SEARCH and rec is None:
            return
        if shape == Shape.SEARCH:
            root = _resolve(str(v.get("path") or "."), cwd)
            via = f"{name} {v.get('pattern') or ''}"
            for line in text.split("\n") if not error else []:
                m = GREP_PATH_LINE.match(line)
                if m:
                    p = _resolve(m.group(1), root)
                    f = rec.file(p)
                    src = rec.source(f, via, "hit", view, error)
                    rec.block(f, src, {"t": "hits", "rows": [[int(m.group(2)), m.group(3)[:LINE_CHARS]]]})
                elif line.strip().startswith("/") and " " not in line.strip():
                    f = rec.file(_resolve(line.strip(), root))
                    rec.block(f, rec.source(f, via, "hit", view, error),
                              {"t": "note", "text": "listed by name"})
            return

    # the turns, first: which one is wanted
    held = [q for q in ctx["held"] if carry is None or _held_key(q) not in carry.used]
    was = {_held_key(q) for q in held}
    starts, more = _turn_starts(evs, held)
    used = frozenset(was - {_held_key(q) for q in held})          # matched with a message here
    if carry is not None and (not starts or starts[0][1] != carry.row):
        raise _Stale("the first turn after those kept is no longer one")
    heads = [_Turn(first + n, row_id, at, t) for n, (i, row_id, at, t, kind) in enumerate(starts)]
    for h, start in zip(heads, starts):
        h.head["kind"] = start[4]
    for n, got in more.items():
        heads[n].head["more"] = got
    for row_id, m in sent:                           # what it sent other actors: in the turn it was sent in
        n = next((n for n in range(len(starts) - 1, -1, -1) if starts[n][1] is not None and starts[n][1] <= row_id), None)
        if n is not None:
            heads[n].head.setdefault("sent", []).append(m)
    joined = {m["row_id"] for got in more.values() for m in got}
    total = first + len(heads)
    pick = None
    if turn != -1 and total:
        pick = total - 1 if turn is None else max(0, min(turn, total - 1))
        want = heads[pick - first] if pick >= first else None
    # then every call, in order, each with its result, keeping what is known of each file
    begins = {i: heads[n] for n, (i, *_rest) in enumerate(starts)}
    # Claude Code's notes stored just before a user's message came with it (ag stores them ahead of it): the files they
    # give the agent are that turn's
    ahead, nxt = [None] * len(evs), None
    for i in range(len(evs) - 1, -1, -1):
        if i in begins:
            nxt = begins[i]
        elif any(p["kind"] != "note" for p in evs[i][3]):
            nxt = None
        ahead[i] = nxt
    cur: Optional[_Turn] = None
    order: List[tuple] = []                          # (turn, call part), in the order called
    results: Dict[str, dict] = {}
    agents: Dict[str, str] = dict(carry.agents) if carry is not None else {}   # a subagent's id: what it was started for
    # a codex subagent's path: the turn that started it, its report there
    spawned: Dict[str, dict] = {k: dict(v) for k, v in carry.spawned.items()} if carry is not None else {}
    for i, (row_id, typ, at, parts, _said) in enumerate(evs):
        cur = begins.get(i, cur)
        if row_id in joined and cur is not None:     # it went on, with a message written as it ran: not stopped short by
            cur.head["stopped"] = None               # a stop before -- Esc sends a message queued at once, and Claude
            cur.went_on = at                         # Code says nothing of the interrupt then
        head = cur.head if cur is not None else {"replies": [], "now": None, "last": None}   # before the first message: kept nowhere
        acts = cur.acts if cur is not None else {}
        if at and (head.get("end") or 0) < at:
            head["end"] = at
        for p in parts:
            if p["kind"] == "call":
                p["_at"] = at                            # when it was made: its sources' `at`
                order.append((cur, p))
                if p.get("id"):
                    calls[p["id"]] = p
                label = _label(p, cwd)
                head["now"] = {"kind": "call", "id": p.get("id"), "text": label}
                head["last"] = {"id": p.get("id"), "text": label, "call": _call_view(p), "running": True, "error": False, "output": ""}
                acts[p.get("id") or f"#{len(acts)}"] = {"id": p.get("id"), "kind": work.doing(p.get("action"), _view(p)),
                                                         "ended": None, "ok": True}
            elif p["kind"] == "result" and p.get("id"):
                if carry is not None and p["id"] in carry.ids:   # an earlier turn's call's: they are not what was kept
                    raise _Stale(f"a result of an earlier turn's call {p['id']}")
                results[p["id"]] = dict(p, row_id=row_id)      # where it is stored: its image is fetched from there
                if p["id"] in acts and acts[p["id"]]["ended"] is None:
                    a = acts[p["id"]]
                    a.update(ended=at or 0, seq=len(results), ok=work.ok(a["kind"], bool(p.get("error")), p.get("text") or ""))
                if (head["now"] or {}).get("id") == p["id"]:
                    head["now"] = None
                if (head["last"] or {}).get("id") == p["id"]:
                    head["last"].update(running=False, error=bool(p.get("error")), output=_shown(p)[:COMMAND_OUTPUT],
                                        exit=p.get("exit"), took=p.get("took"))
                started = calls.get(p["id"]) or {}
                made = rules.spawned(ToolCall(started.get("id"), started.get("name") or "", started.get("input")),
                                     p.get("text") or "") if started and rules is not None else None
                if made and made.get("id"):                  # a subagent it started: what its report is shown by
                    agents[made["id"]] = made.get("name") or ""
                    if made.get("later"):                    # its report handed back with a later call: where it started
                        spawned[made["id"]] = {"n": head.get("n"), "given": False}
            elif p["kind"] == "text" and p.get("role") == "assistant" and p["text"].strip():
                head["replies"].append({"kind": "text", "text": p["text"], "_o": len(order)})
                head["now"] = head["last"] = None
            elif p["kind"] == "thinking":                    # a run of thinking between two replies: one, its words gathered
                said = head["replies"]
                if not said or said[-1]["kind"] != "thinking":
                    said.append({"kind": "thinking", "texts": [], "_o": len(order)})
                if p["text"].strip():
                    said[-1]["texts"].append(p["text"])
                    head["last"] = None                      # shown after the call: the call is no longer the last
                head["now"] = {"kind": "thinking"}
            elif p["kind"] == "note":                        # Claude Code's own: a report, a message, a skill loaded, a ! command's output
                n = _note(p, calls.get(p["loaded_by"]) or {} if p.get("loaded_by") else None)
                if n is None:
                    if _interrupted(p):                     # stopped (Esc), as its next turn told the model
                        head["stopped"] = {"kind": "interrupted", "at": None, "text": None, "status": None, "reason": None}
                elif n["kind"] == "report":
                    by = n.pop("from")
                    n["_o"] = len(order)
                    n["name"] = agents.get(by, "")
                    start = spawned.get(by)
                    if start is None:
                        head["replies"].append(n)
                    elif not start["given"]:                 # codex's, handed back with a later call: where it started
                        start["given"] = True
                        replies_of(start["n"]).append(n)
                elif n["kind"] == "peer" and n["text"]:      # (codex's between its agents: by the sender's task name)
                    head["replies"].append(dict(n, name=agents.get(n["name"], n["name"]), _o=len(order)))
                elif n["kind"] == "skill":                   # among the calls, not the conversation (skilled)
                    order.append((cur, n))
                    if ((head["last"] or {}).get("call") or {}).get("name") == "Skill":
                        head["last"]["output"] = n["text"][:COMMAND_OUTPUT]
                elif n["kind"] == "command":
                    head.setdefault("ran", []).append(n["name"])
                else:
                    head["output"] = n["text"]               # what a ! command printed: under it
                for path, rows, how in _loaded(p):
                    order.append((ahead[i] or cur, {"kind": "loaded", "path": path, "rows": rows, "via": how}))
    if final and any(not x["given"] for x in spawned.values()):   # ended, its report not handed back yet: from its record
        for path, x in spawned.items():
            said = reports.get(path) if not x["given"] else None
            if said:
                replies_of(x["n"]).append({"kind": "report", "name": agents.get(path, ""), "text": said})
    for p in calls.values():                         # the work trees the session's calls make
        command, workdir = _command(p)
        for tree in worktrees_added(command, _resolve(workdir, cwd) if workdir else cwd) if "worktree" in command else []:
            mine.update((tree, os.path.realpath(tree)))
    for i, (t, p) in enumerate(order):
        if t is not None:
            t.at_call = p.get("_at")
        if p["kind"] == "loaded":
            loaded(t, p)
        elif p["kind"] == "skill":
            skilled(t, p)
        else:                                        # a codex script: the calls it makes
            for q, r in _opened(rules, p, results.get(p.get("id")) if p.get("id") else None):
                apply(t, q, r)
        if t is not None:
            t.marks.append((i, t.head["calls"]))
    for h in heads:                                  # each reply's place among its turn's calls: as many came before it
        places = [m[0] for m in h.marks]
        for r in h.head["replies"]:
            o = r.pop("_o", None)
            k = bisect.bisect_left(places, o) if o is not None else len(places)
            r["after"] = h.marks[k - 1][1] if k else 0
    for s in stops if final else ():                 # the record's, by when: in the turn it fell in, where the
        h = next((h for h in reversed(heads) if (h.head["at"] or 0) <= s["at"]), None)   # conversation doesn't say
        if h is not None:
            if h.head["stopped"] is None and not (h.went_on and s["at"] < h.went_on):
                h.head["stopped"] = s
            continue
        n = _turn_at(carry, s["at"]) if carry is not None else None
        if n is not None and (owned.get(n) or base[n])["stopped"] is None \
                and not (carry.went_on[n] and s["at"] < carry.went_on[n]):
            earlier(n)["stopped"] = s
    for h in heads:                                  # its newest call, while nothing readable was said or thought after it
        h.head["work"] = dict(work.summary(list(h.acts.values())), **({} if h.head["last"] else {"last": None}))
    left = {"heads": heads, "owned": owned, "order": order, "calls": calls, "results": results, "agents": agents,
            "spawned": spawned, "mine": mine, "used": used, "asked": [(st[2], _first_text(evs[st[0]])) for st in starts],
            "known": known}
    out = {"turns": [owned.get(n, base[n]) for n in range(first)] + [h.head for h in heads],
           "turn": pick, "files": [], "commands": [], "home": os.path.expanduser("~")}
    if want is None:
        return out, left
    by_call = {id(c["call"]): c for c in want.commands if c.get("call") is not None}
    for path in want.order:
        f = want.files[path]
        for src in f["sources"]:                     # the lines each change added and removed: by call, file, command
            src["changed"] = _changed(src["blocks"])
            if not src.get("git"):                   # (git's not counted: not the agent's)
                f["changed"] = _plus(f.get("changed"), src["changed"])
            c = by_call.get(id(src["call"])) if src["call"] is not None else None
            if c is not None:                        # and what each command did to each of its files, and git as it ran
                if not src.get("git"):
                    c["changed"] = _plus(c.get("changed"), src["changed"])
                did = c.setdefault("git" if src.get("git") else "did", {})
                did[path] = sorted(set(did.get(path, [])) | set(src["kinds"]))
        room = MAX_ROWS                              # the most lines one file shows, over all its calls
        for src in f["sources"]:
            for b in src["blocks"]:
                key = "rows" if b["t"] == "hits" else "lines" if b["t"] in ("lines", "append", "output") else None
                if key:
                    b["cut"] = max(0, len(b[key]) - room)
                    b[key] = [x[:LINE_CHARS] if isinstance(x, str) else x for x in b[key][:room]]
                    room = max(0, room - len(b[key]))
        out["files"].append({"path": path, "kinds": sorted(f["kinds"]), "git": sorted(f["git"]), "created": f["created"],
                             "changed": f.get("changed"), "temporary": temporary(path), "sources": f["sources"]})
    out["commands"] = want.commands
    return out, left



def _first_text(ev: tuple) -> str:
    """A user's message event's text as sent (its first text part), as `_turn_starts` matches it with one held."""
    return next((p["text"] for p in ev[3] if p["kind"] == "text" and p.get("role") == "user"), "")


def _turn_at(carry: _Carry, at: float) -> Optional[int]:
    """The latest of the earlier turns asked at or before `at`, as `_pass` finds the turn a stop fell in."""
    if carry.in_order:
        k = bisect.bisect_right(carry.ats, at)
        return k - 1 if k else None
    return next((n for n in range(len(carry.ats) - 1, -1, -1) if carry.ats[n] <= at), None)

IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}



CHANGED_KINDS = {"edit", "write", "delete"}


def changes(gatherer: str, channel: str, path: str, since: float, cwd: str = "") -> dict:
    """What the session did to the file `path` since `since` (seconds): {path, changes, home}, `changes` the calls
    that wrote, edited or deleted it since then, the oldest first -- each a source of `files`' ({via, kinds, error,
    call, blocks, changed, checked, at}) with its turn's `turn` (n) and `asked` (what the user asked in it). The
    file is the same by its path as given or followed through links (/tmp, /private/tmp)."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        return _changes(conn, channel, path, since, cwd)
    finally:
        conn.close()


def _changes(conn, channel: str, path: str, since: float, cwd: str) -> dict:
    got = files_of(conn, channel, None, cwd)
    same = {os.path.abspath(path), os.path.realpath(path)}
    out: List[dict] = []
    for t in got["turns"]:
        if (t.get("end") or t.get("at") or 0) < since:
            continue                                 # over before then
        those = got if t["n"] == got["turn"] else files_of(conn, channel, t["n"], cwd)
        for f in those.get("files", []):
            if f["path"] not in same and os.path.realpath(f["path"]) not in same:
                continue
            out += [dict(src, turn=t["n"], asked=t["text"]) for src in f["sources"]
                    if CHANGED_KINDS & set(src["kinds"]) and (src.get("at") or 0) >= since]
    return {"path": path, "changes": out, "home": got.get("home")}

def image(gatherer: str, row_id: int, call_id: str) -> Optional[tuple]:
    """The image a call's result holds, as stored in event `row_id`: (media type, bytes), or None.
    Claude Code's {"type": "image", "source": {"media_type", "data"}}, or codex's input_image with a
    data URL."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return None
    try:
        row = conn.execute("SELECT payload_json FROM events WHERE row_id = ?", (row_id,)).fetchone()
    finally:
        conn.close()
    try:
        payload = json.loads(row["payload_json"]) if row else None
    except (TypeError, ValueError):
        return None

    def found(value, inside: bool):
        if isinstance(value, list):
            for v in value:
                got = found(v, inside)
                if got:
                    return got
        elif isinstance(value, dict):
            mine = inside or value.get("tool_use_id") == call_id or value.get("call_id") == call_id
            src = value.get("source")
            if mine and value.get("type") == "image" and isinstance(src, dict) and src.get("type") == "base64":
                return src.get("media_type"), src.get("data")
            url = value.get("image_url")
            if mine and value.get("type") == "input_image" and isinstance(url, str) and url.startswith("data:"):
                head, _, body = url.partition(",")
                return head[5:].split(";")[0], body
            for v in value.values():
                if isinstance(v, (list, dict)):
                    got = found(v, mine)
                    if got:
                        return got
        return None

    got = found(payload, False)
    if not got or got[0] not in IMAGE_TYPES or not isinstance(got[1], str):
        return None
    try:
        return got[0], base64.b64decode(got[1], validate=False)
    except (ValueError, binascii.Error):
        return None


# ---------------------------------------------------------------- who changed which files lately (the Files app's list)

GUESS_SPAN = 600.0          # seconds: how far apart another actor's change, its call naming the file, may be from a
                            # change no call of an actor's names, to be taken as the one that made it (`_made_by_another`)


def writers(directories: List[str], since: float) -> Dict[str, List[dict]]:
    """The actors that changed a file under any of `directories` since `since` (seconds), by the file's path from
    its directory: [{gatherer, channel, at, how}], each actor's latest change, the latest first -- what ag's hook found
    each tool call did on disk (every gatherer's `file_touched` events; an older gatherer's `_touches`, copied there
    once). Read newest first, by the events' type, and only back to GUESS_SPAN before `since`: the events are in the
    order they came (copied ones, in theirs, before any that came after). A change no call of the actor's names --
    the file changed while its command ran -- is left out when another actor's call that names the file made it
    (`_made_by_another`)."""
    prefixes = [d.rstrip("/") + "/" for d in set(directories)]
    found: Dict[str, List[dict]] = {}               # by path: its changes
    names = data.gatherer_names()
    for gatherer in names[:1] if data.paths.merged() else names:        # the home's one database: read once
        conn = store.gatherer(gatherer)
        if conn is None:
            continue
        try:
            owner = {ch: g for g in names for ch in data.members(conn, g)} if data.paths.merged() else None
            kind = conn.execute("SELECT event_type_id FROM event_types WHERE name = 'file_touched'").fetchone()
            if kind is None:
                continue
            for r in conn.execute(f"SELECT {data.CHANNEL} AS session, inserted_at, payload_json FROM events "
                                  "WHERE event_type_id = ? ORDER BY row_id DESC", (kind[0],)):
                at = data._seconds(r["inserted_at"])
                if at is None or at < since - GUESS_SPAN:
                    break
                t = data._json(r["payload_json"]) or {}
                path = t.get("path")
                if t.get("how") not in ("created", "modified", "deleted") or not isinstance(path, str):
                    continue
                mine = gatherer if owner is None else owner.get(r["session"])    # its group's, in the one database
                if mine is not None and any(path.startswith(prefix) for prefix in prefixes):
                    found.setdefault(path, []).append({"gatherer": mine, "channel": r["session"], "at": at,
                                                       "how": t["how"], "named": t.get("named"),
                                                       "lines": _touched_lines(t.get("detail"))})
        except sqlite3.Error:                       # being written, or not ag's: the next listing
            continue
        finally:
            conn.close()
    out: Dict[str, Dict[tuple, dict]] = {}
    for path, changes in found.items():
        for c in changes:
            if c["at"] < since or _made_by_another(c, changes):
                continue
            key = (c["gatherer"], c["channel"])
            for prefix in prefixes:
                if path.startswith(prefix):
                    kept = out.setdefault(path[len(prefix):], {})
                    if key not in kept or c["at"] > kept[key]["at"]:
                        kept[key] = {"gatherer": c["gatherer"], "channel": c["channel"], "at": c["at"], "how": c["how"]}
    return {rel: sorted(by.values(), key=lambda w: -w["at"]) for rel, by in out.items()}


def _touched_lines(detail) -> Tuple[frozenset, frozenset]:
    """The lines a change took out and put in, by its `file_touched` detail (a change's hunks, a file made's lines):
    each stripped, a blank one left out. Neither: not known (a file not seen before, not text)."""
    d = detail if isinstance(detail, dict) else {}
    out, put = set(), set()
    for h in d.get("hunks") or []:
        if isinstance(h, dict):
            out.update(s.strip() for s in h.get("old") or [] if isinstance(s, str) and s.strip())
            put.update(s.strip() for s in h.get("new") or [] if isinstance(s, str) and s.strip())
    put.update(s.strip() for s in d.get("lines") or [] if isinstance(s, str) and s.strip())
    return frozenset(out), frozenset(put)


def _guessed(c: dict) -> bool:
    """Whether change `c` is one no call of its actor's names: the file changed while its command ran (`named`
    false; None, an older record's: not known, taken as named)."""
    return c.get("named") is not None and not c["named"]


def _made_by_another(c: dict, changes: List[dict]) -> bool:
    """Whether change `c`, one no call of its actor's names (`_guessed`), was another actor's: one whose call names
    the file made the same kind of change (a deletion, or else a change) at most GUESS_SPAN seconds from it, its
    lines holding `c`'s -- every line `c` took out among those it took out, every line `c` put in among those it
    put in (taken together, when several made it). Lines not known, on either side: the same kind of change is
    enough. A revert of another actor's change is its own: its lines are the other way round."""
    if not _guessed(c):
        return False
    deleted = c["how"] == "deleted"
    others = [o for o in changes if not _guessed(o) and (o["gatherer"], o["channel"]) != (c["gatherer"], c["channel"])
              and (o["how"] == "deleted") == deleted and abs(o["at"] - c["at"]) <= GUESS_SPAN]
    if not others:
        return False
    out, put = c["lines"]
    if not (out or put) or any(not (o["lines"][0] or o["lines"][1]) for o in others):
        return True
    return out <= frozenset().union(*(o["lines"][0] for o in others)) and put <= frozenset().union(*(o["lines"][1] for o in others))
