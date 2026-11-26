"""What the gatherer's model makes of the history picked in the History view -- a summary, memories, an AGENTS.md or a
skill -- kept as records, and saved where a harness reads them; and the picked history exported as a file:

    start(agents, gatherer, kind, rows, ask)    the gatherer's model asked, in the background, for one of KINDS made
                                                from the events `rows` (AgentAPI's `complete`) -- and what the reader
                                                asked of it: its record, `running` until the model's answer is in it
    extracts(gatherer), delete(agents, id)      the records, newest first; one removed (its job stopped, if it runs)
    record(id), put(rec)                        one record, or None; one written as the History view made it (its
                                                model run through the system tier's history.complete and job)
    save(agents, id, target, dir, version)      a record's files written where a harness reads them: without
                                                `version`, only the plan -- each file, what it gets -- and its
                                                version, which writing it then must match
    export(agents, gatherer, rows, fmt)         those events as a file to save: one Markdown transcript, or the
                                                events as stored (agent_pane.py's, which the Chat app's call shares)

The events, the transcript the model is given and the model's run are the agent layer's (AgentAPI); a record is a file
in <home>/galaxia/extracts/, and nothing here writes to a gatherer's database.

A record is saved where a harness reads it -- an AGENTS.md, a skill, memories -- by the agent layer, as the harness
says, its paths and formats its own (AgentAPI's `save_for_harness`: harness_kit's `saves` and `save_files`, Claude
Code's so far); this module checks the record and keeps where it was saved.

These records, and the routes that keep them, moved into the Chat app's own backend (DESIGN.md, "Apps: plan" G, step
2; "The end", step 4c): apps/chat/backend keeps them in Chat's data folder (its records.ts: list, get, put, delete, the
running record's owner), what <home>/galaxia/extracts/ held copied in once. The History view, ported to the page's
`galaxia` (DESIGN.md, "The end", step 4), runs the model and saves through the system tier itself (history.complete,
job, stop, save; its memories checked by its own kinds.ts), and keeps its records through its host alone (list, get,
delete, save a record: `extracts`, `record`, `delete`, `put` here, over GET /api/extracts, GET and POST
/api/history/record, POST /api/history/delete, until Chat's frame points its host at Chat's backend).

REMOVED AT THE SWITCH (step 4c, Chat in a frame): this module, its routes (api/history.py's /api/extracts,
/api/history/record, /api/history/extract, /api/history/delete, /api/history/save), models.py's Extract, and
galaxia_home.py's extracts/ -- once nothing calls them; until then `start` and `save` stay for the old routes."""

import json
import os
import re
import threading
import time
from typing import List, Optional

from agent_layer.api import AgentAPI, AgentAPIError

from . import galaxia_home
from .agent_pane import export, start_job  # noqa: F401 - export: the picked history as a file, the pane's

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
    return galaxia_home.extracts_folder()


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
    job = start_job(agents, gatherer, rows, system, request, "dashboard-" + kind)
    rec = {"id": job["id"], "gatherer": gatherer, "kind": kind, "ask": ask, "status": "running", "created": time.time(),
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
        gone = rec.get("server") != os.getpid() and not galaxia_home.alive(rec.get("server"))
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


# ---------------------------------------------------------------- saved where a harness reads it

MEMORY_TYPES = ("user", "feedback", "project", "reference")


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


def record(rid: str) -> Optional[dict]:
    """Record `rid` as kept, or None: none (deleted, or never made)."""
    try:
        return _record(rid)
    except ExtractError:
        return None


STATUSES = ("running", "done", "failed")


def put(rec) -> dict:
    """A record written as the History view made it or finished it (its model's run its own: history.complete, job):
    {id, gatherer, kind (KINDS, or "claude"), status (running, done, failed), ...} -- checked, and one running marked
    this dashboard's, so that `extracts` shows it failed once this dashboard is gone (its job went with it). -> it, as
    kept."""
    if not isinstance(rec, dict):
        raise ExtractError("a record is an object")
    _path(str(rec.get("id") or ""))                                  # an id of ours, or refused
    if not isinstance(rec.get("gatherer"), str) or not rec["gatherer"]:
        raise ExtractError("a record names its gatherer")
    if rec.get("kind") not in (*KINDS, "claude"):
        raise ExtractError(f"a record's kind is one of {', '.join(KINDS)}")
    if rec.get("status") not in STATUSES:
        raise ExtractError(f"a record's status is one of {', '.join(STATUSES)}")
    rec = {**rec, **({"server": os.getpid()} if rec["status"] == "running" else {})}
    with _lock:
        _save(rec)
    return rec


def plan(agents: AgentAPI, rid: str, target: str, directory: str = "", harness: Optional[str] = None) -> dict:
    """What saving record `rid` at `target` ("dir" or "user") where `harness` (else harness_kit's DEFAULT) reads it
    writes, as it would be written now -- the agent layer's to say (AgentAPI's `save_for_harness`): {files: [{path,
    action (create / append / replace), text (what the file gets: all of it, or what is added at its end)}], where, note
    (what may keep it from being read, or ""), home (the harness's folder, for every directory), harness, version}.
    `directory` is the directory a "dir" target is; it must exist."""
    return save(agents, rid, target, directory, "", harness)


def save(agents: AgentAPI, rid: str, target: str, directory: str = "", version: str = "",
         harness: Optional[str] = None) -> dict:
    """Record `rid` saved at `target` where `harness` reads it -- what `plan` says, when it still says what the reader
    saw (`version`): {saved: [paths], where}. Without `version`, the plan alone. The record keeps where it was saved."""
    rec = _record(rid)
    if rec.get("status") != "done":
        raise ExtractError("only a finished extract can be saved")
    kind = "agents" if rec.get("kind") == "claude" else str(rec.get("kind"))   # "claude": one made as a CLAUDE.md, before
    made = {"output": rec.get("output") or "", "memories": rec.get("memories") or []}
    try:
        got = agents.save_for_harness(kind, made, target, directory=directory, harness=harness, version=version)
    except AgentAPIError as exc:
        raise ExtractError(str(exc)) from None
    if not version:
        return got
    with _lock:
        rec = _record(rid)
        rec["saved"] = rec.get("saved", []) + [{"at": time.time(), "where": got["where"], "paths": got["saved"]}]
        _save(rec)
    return got
