"""What the gatherer's model makes of the history picked in the History view -- a summary, memories, an AGENTS.md or a
skill -- kept as records, and saved where a harness reads them; and the picked history exported as a file:

    start(agents, gatherer, kind, rows, ask)    the gatherer's model asked, in the background, for one of KINDS made
                                                from the events `rows` (AgentAPI's `complete`) -- and what the reader
                                                asked of it: its record, `running` until the model's answer is in it
    extracts(gatherer), delete(agents, id)      the records, newest first; one removed (its job stopped, if it runs)
    save(id, target, dir, version)              a record's files written where a harness reads them (TARGETS):
                                                without `version`, only the plan -- each file, what it gets -- and its
                                                version, which writing it then must match
    export(agents, gatherer, rows, fmt)         those events as a file to save: one Markdown transcript, or the
                                                events as stored

The events, the transcript the model is given and the model's run are the agent layer's (AgentAPI); a record is a file
in <home>/dashboard/extracts/, and nothing here writes to a gatherer's database.

A record is saved where a harness reads it -- an AGENTS.md, a skill, memories -- as the harness says, its paths and
formats its own (harness_kit's `saves` and `save_files`: Claude Code's, so far); this module checks the record, the
directory and the reader's go-ahead (`plan`, `save`)."""

import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime
from typing import List, Optional

import harness_kit
from agent_layer.api import AgentAPI, AgentAPIError

from home_kit import home

MAX_ASK = 4000              # the longest the reader's own instructions may be
#: Seconds the model has to answer (its job's limit, history.py's): a record running longer, and a little more, is
#: shown failed.
TIMEOUT = 900
JOB_WAIT = 60.0             # seconds one wait for a job's end lasts, before it is waited for again
ABOUT = ("messages", "turns", "channels", "dirs", "tokens")     # what a job says its model is given, kept in its record

HISTORY = """You are given part of the history of one or more coding-agent sessions: what the \
user asked, what the agent said and did -- its tool calls and their output, clipped -- in order, by \
session, task and turn."""

#: kind -> (its name, the system message its call has).
KINDS = {
    "summary": ("Summary", HISTORY + """

Write a summary of it for the user, in Markdown. Lead with what was asked and where it ended up. Then, \
as far as the history shows them: what was done and how; the decisions made, and why; what was found \
or learned; the files, commands and systems involved, by name; what is unfinished or failed, and the \
open questions. Be specific -- names, numbers, paths -- and brief. Say only what the history supports; \
never invent."""),
    "memory": ("Memory", HISTORY + """

From it, write MEMORIES for future agent sessions -- each one fact a new agent needs to work the way \
this user wants, without this history. Keep only what outlives the work shown:
- `user`: who the user is -- their role, what they know, how they like to work;
- `feedback`: how the user wants things done or not done -- corrections, and approaches they confirmed;
- `project`: facts about the project and its environment that the code does not show -- goals, \
constraints, decisions and why, where things are, which commands and tools work;
- `reference`: pointers to outside resources -- a URL, a dashboard, a ticket, a document.
Leave out what was done once and is finished, what the code or its git history already records, and \
what only this work needed. One fact per memory; several facts, several memories. Fewer, sharper \
memories beat many: none at all when the history establishes nothing worth remembering.

Return ONLY a JSON array, no prose and no code fence -- [] when there is nothing:

[{"name": "<a short slug: lowercase words joined by hyphens>",
  "title": "<a few words naming it>",
  "description": "<one line: what it is and when it matters -- what decides whether a future agent reads it>",
  "type": "user" | "feedback" | "project" | "reference",
  "body": "<the fact, in Markdown, stated plainly; for feedback and project, followed by a **Why:** line \
(the reason the history gives) and a **How to apply:** line>"}]

Say only what the history supports; never invent."""),
    "agents": ("AGENTS.md", HISTORY + """

From it, write an AGENTS.md: the standing instructions coding agents (Claude Code, Codex, ...) read at the \
start of EVERY session in this project -- so every line costs every session, and must earn its place. Keep only what outlives \
the work shown and applies again and again:
- how to build, run and test, with the exact commands that worked;
- the project's conventions: layout, naming, style, the tools and libraries to use;
- rules the user set: what to always do, what never to do, and how they want to work;
- pitfalls to avoid, each with what to do instead.
Leave out what was done once and is finished, what only this work needed, and anything an agent can \
see at a glance from the code.

Return ONLY the file's Markdown: short sections by topic (`## Commands`, `## Conventions`, ...), each \
instruction one bullet, written as an instruction ("Run tests with `make test`", "Never edit \
generated files in `dist/`"), with its reason where the history gives one. No title, no preamble, no \
closing remarks. Say only what the history supports; when it establishes nothing worth keeping, say so \
in one line."""),
    "skill": ("Skill", HISTORY + """

From it, write an Agent Skill: the reusable procedure the history shows -- how the work was done, made \
general enough to do again -- so that an agent that loads the skill can do it without this history. \
Return ONLY the content of its SKILL.md, starting with its front matter:

---
name: <lowercase words joined by hyphens, at most 64 characters>
description: <what the skill does and when to use it -- the requests and situations that should bring \
it in -- at most 1024 characters>
---

# <Title>

and then its body, in Markdown: when to use it; what to have or check first; the steps, in order, with \
the exact commands, files and settings that worked; how to tell it worked; and the pitfalls the history \
ran into, with what fixed them. Keep what generalizes, and drop this occasion's particulars unless \
they are the point (a fixed path, a required flag). Say only what the history supports."""),
}

class ExtractError(ValueError):
    pass


# ---------------------------------------------------------------- the model's extracts, as jobs

def extracts_dir() -> str:
    return os.path.join(home.HOME, "dashboard", "extracts")


_ID = re.compile(r"[0-9a-f]{12}")
_lock = threading.Lock()


def _path(rid: str) -> str:
    if not _ID.fullmatch(rid or ""):
        raise ExtractError("no such extract")
    return os.path.join(extracts_dir(), rid + ".json")


def _save(rec: dict) -> None:
    os.makedirs(extracts_dir(), exist_ok=True)
    tmp = _path(rec["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rec, fh)
    os.replace(tmp, _path(rec["id"]))


def start(agents: AgentAPI, gatherer: str, kind: str, rows, ask: str = "") -> dict:
    """The gatherer's model asked for `kind` (KINDS) of the events `rows` (each a row, or a [first, last] run of them),
    with what the reader asked of it (`ask`), in the background: the record, `running` until the answer -- or the
    error -- is in it, its id its job's. Refused when the transcript is too long for one call (AgentAPI's
    `complete`)."""
    if kind not in KINDS:
        raise ExtractError(f"one of {', '.join(KINDS)}")
    ask = (ask or "").strip()
    if len(ask) > MAX_ASK:
        raise ExtractError(f"instructions can be at most {MAX_ASK:,} characters")
    name, system = KINDS[kind]
    request = (f"Make the {name if kind == 'agents' else name.lower()} the system message asks for, from the history below."
               + (f"\n\nWhat the user asks of it -- follow it where it differs from the system message:\n\n{ask}" if ask else ""))
    job_id = agents.complete(gatherer, rows, system, request=request, purpose="dashboard-" + kind)
    job = agents.job(job_id)
    rec = {"id": job_id, "gatherer": gatherer, "kind": kind, "ask": ask, "status": "running", "created": time.time(),
           "finished": None, "rows": job["rows"], **{k: job[k] for k in ABOUT}, "prompt_tokens": job["prompt_tokens"],
           "server": os.getpid(), "model": "", "output": "", "error": ""}
    _save(rec)
    threading.Thread(target=_finish, args=(agents, dict(rec)), daemon=True).start()
    return rec


def _finish(agents: AgentAPI, rec: dict) -> None:
    """The job's answer put in its record once the job is over -- unless the record was deleted meanwhile."""
    try:
        job = agents.job(rec["id"], wait=JOB_WAIT)
        while job["running"]:
            job = agents.job(rec["id"], wait=JOB_WAIT)
        rec.update(model=job["model"], output=job["output"], error=job["error"])
    except AgentAPIError as exc:                 # the job let go before its end was read
        rec["error"] = str(exc)
    if rec["kind"] == "memory" and not rec["error"]:
        try:
            rec["memories"] = memories(rec["output"])
        except ExtractError as exc:
            rec["error"] = str(exc)
    rec["status"] = "failed" if rec["error"] else "done"
    rec["finished"] = time.time()
    with _lock:
        if os.path.exists(_path(rec["id"])):     # not deleted meanwhile
            _save(rec)


def extracts(gatherer: str) -> List[dict]:
    """The gatherer's records, newest first. One left `running` by a dashboard that no longer runs, or
    for longer than its call may take, is shown failed: no one will finish it."""
    folder = extracts_dir()
    out = []
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                rec = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(rec, dict) or rec.get("gatherer") != gatherer:
            continue
        gone = rec.get("server") != os.getpid() and not home.alive(rec.get("server"))
        if rec.get("status") == "running" and (gone or time.time() - (rec.get("created") or 0) > TIMEOUT + 120):
            rec.update(status="failed", error="the dashboard stopped before the model answered")
        out.append(rec)
    out.sort(key=lambda r: r.get("created") or 0, reverse=True)
    return out


def delete(agents: AgentAPI, rid: str) -> dict:
    """The record removed, and its job stopped if it runs: {id}."""
    path = _path(rid)
    with _lock:
        if os.path.exists(path):
            os.remove(path)
    agents.stop_job(rid)
    return {"id": rid}


# ---------------------------------------------------------------- the picked history, as a file

def export(agents: AgentAPI, gatherer: str, rows, fmt: str = "md") -> dict:
    """The events `rows` as a file to save: {name, text} -- the transcript the model would be given, whole
    ("md"), or each event as stored, its payload parsed ("json")."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if fmt == "json":
        events = agents.stored_events(gatherer, rows)
        return {"name": f"history-{gatherer}-{stamp}.json",
                "text": json.dumps({"gatherer": gatherer, "events": events}, ensure_ascii=False, indent=1)}
    if fmt != "md":
        raise ExtractError("a format of md or json")
    return {"name": f"history-{gatherer}-{stamp}.md", "text": agents.history_text(gatherer, rows)}


# ---------------------------------------------------------------- saved where a harness reads it

#: Where a record can be saved: one directory's sessions, or every session of this user.
TARGETS = ("dir", "user")
MEMORY_TYPES = ("user", "feedback", "project", "reference")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _slug(text: str, most: int = 64) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", (text or "").lower()))[:most].strip("-")


def memories(output: str) -> List[dict]:
    """The model's memories (KINDS["memory"]), checked: [{name, title, description, type, body}], each
    name a slug, unique. Raises ExtractError when the answer is not that list."""
    text = (output or "").strip()
    fenced = re.fullmatch(r"```[a-z]*\n(.*)\n```", text, re.S)
    try:
        got = json.loads(fenced.group(1) if fenced else text)
    except ValueError:
        raise ExtractError("the model didn't return a list of memories. Try again.") from None
    if not isinstance(got, list):
        raise ExtractError("the model didn't return a list of memories. Try again.")
    out, names = [], set()
    for m in got:
        if not isinstance(m, dict) or not str(m.get("body") or "").strip():
            continue
        title = " ".join(str(m.get("title") or m.get("name") or "memory").split())[:80]
        name = _slug(str(m.get("name") or "")) or _slug(title) or "memory"
        base, n = name, 2
        while name in names:
            name, n = f"{base}-{n}", n + 1
        names.add(name)
        kind = str(m.get("type") or "").strip().lower()
        out.append({"name": name, "title": title, "description": " ".join(str(m.get("description") or title).split()),
                    "type": kind if kind in MEMORY_TYPES else "project", "body": str(m["body"]).strip()})
    return out


def _record(rid: str) -> dict:
    try:
        with open(_path(rid), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        raise ExtractError("no such extract") from None


def _read(path: str) -> Optional[str]:
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise ExtractError(f"cannot read {path}: {exc}") from None


def _skill_name(output: str) -> str:
    m = re.match(r"\s*---\n(.*?)\n---", output or "", re.S)
    found = re.search(r"^name:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", m.group(1), re.M) if m else None
    name = _slug(found.group(1)) if found else ""
    if not name:
        raise ExtractError("the skill has no name in its front matter. Try again.")
    return name


def plan(rid: str, target: str, directory: str = "", harness: Optional[str] = None) -> dict:
    """What saving record `rid` at `target` (TARGETS) where `harness` (else harness_kit's DEFAULT) reads it writes, as it
    would be written now -- its harness's to say (harness_kit's `saves`, `save_files`): {files: [{path, action (create /
    append / replace), text (what the file gets: all of it, or what is added at its end)}], where, note (what may keep
    it from being read, or ""), home (the harness's folder, for every directory), harness, version}. `directory` is the
    directory a "dir" target is; it must exist."""
    rec = _record(rid)
    if rec.get("status") != "done":
        raise ExtractError("only a finished extract can be saved")
    h = harness_kit.get(harness or harness_kit.DEFAULT)
    if h is None:
        raise ExtractError(f"no harness {harness!r}")
    kind = "agents" if rec.get("kind") == "claude" else rec.get("kind")       # "claude": one made as a CLAUDE.md, before
    if kind not in h.saves:
        raise ExtractError(f"{h.label} doesn't read a saved {kind} file. Download it instead.")
    if target not in TARGETS:
        raise ExtractError(f"a target of {' or '.join(TARGETS)}")
    if target == "user" and h.saves[kind].get("user") is not True:
        raise ExtractError(str(h.saves[kind].get("user") or f"a {kind} belongs in a directory. Save it to one."))
    if target == "dir":
        directory = os.path.expanduser((directory or "").strip())
        if not os.path.isabs(directory):
            raise ExtractError("give the directory's full path")
        if not os.path.isdir(directory):
            raise ExtractError(f"no directory {directory}")
        directory = os.path.realpath(directory)
    made = {"output": rec.get("output") or "", "memories": rec.get("memories") or []}
    if kind == "skill":
        made["name"] = _skill_name(rec.get("output") or "")
    try:
        got = h.save_files(kind, directory if target == "dir" else None, made)
    except harness_kit.SaveError as exc:
        raise ExtractError(str(exc)) from None
    files = got["files"]
    version = _hash(json.dumps([h.name, files, [_read(f["path"]) for f in files]]))
    return {"files": files, "where": got["where"], "note": got.get("note") or "", "home": got.get("home"),
            "harness": h.name, "version": version}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def save(rid: str, target: str, directory: str = "", version: str = "", harness: Optional[str] = None) -> dict:
    """Record `rid` saved at `target` where `harness` reads it -- what `plan` says, when it still says what the reader saw
    (`version`): {saved: [paths], where}. Without `version`, the plan alone. Each file is written whole
    to a file beside it, then put in place; the record keeps where it was saved."""
    got = plan(rid, target, directory, harness)
    if not version:
        return got
    if version != got["version"]:
        raise ExtractError("a file changed since the preview. Preview it again.")
    for f in got["files"]:
        os.makedirs(os.path.dirname(f["path"]), exist_ok=True)
        whole = ((_read(f["path"]) or "") + f["text"]) if f["action"] == "append" else f["text"]
        tmp = f["path"] + ".ag-dashboard"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(whole)
        os.replace(tmp, f["path"])
    saved = [f["path"] for f in got["files"]]
    with _lock:
        rec = _record(rid)
        rec["saved"] = rec.get("saved", []) + [{"at": time.time(), "where": got["where"], "paths": saved}]
        _save(rec)
    return {"saved": saved, "where": got["where"]}
