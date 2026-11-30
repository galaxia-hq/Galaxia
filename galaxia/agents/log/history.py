"""The History view's data, as ag's log holds it (the page: the History view): a gatherer's history laid out to be
looked through and picked from -- each event, light, and the tasks ag has segmented it into -- searched; what the reader
picks, rendered as one transcript; and the gatherer's model run over it, as a job. What the platform keeps of those
jobs' answers -- its extracts, saved where a harness reads them -- is extracts.py's.

    outline(gatherer, channel, after)    the events after row `after` (every channel's, or one's): each
                                         one's row, channel, type, size, time and first PREVIEW
                                         characters; the tasks ag has segmented them into, and each
                                         channel's latest build
    build(gatherer, channel)             ag asked to build the channel's history again, in its background
                                         worker, once there is enough new (BUILD_MESSAGES)
    event(gatherer, row_id)              one event, as the transcript shows it: a tool call, opened
    search(gatherer, channel, q)         the events whose words hold `q`, each with the words around it
    render(gatherer, rows, clip)         those events as one Markdown transcript, by actor, task and turn
    stored(gatherer, rows)               those events as stored, each payload parsed
    complete(gatherer, rows, system, request, purpose)
                                         the gatherer's model asked, in the background, for what `system` says
                                         of them: the job, what its model is given; its answer in it once it
                                         is over (`job`); stopped by `stop_job`

The model is ag's own ([policies.llm]), asked through ag's command (`ag home complete`) as the
platform runs ag for everything else, never imported: the call is logged with the Gatherer's
others, and put to the gatherer -- and to the actor, when every row picked is one actor's. Nothing
here writes to a gatherer's database."""

import json
import os
import re
import signal
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from galaxia.agents import harnesses
from galaxia.agents.log import data
from galaxia.agents.view import calls as readings
from galaxia.agents.runtime import sessions
from galaxia.agents.store import home, db as store

CHANNEL = data.CHANNEL
PREVIEW = 300               # the characters of an event's words the outline carries
OUTLINE_ITEMS = 5000        # the most events `outline` returns at once (`more`: there are others)
SEARCH_HITS = 2000          # the most events `search` returns
SNIPPET = 90                # the characters `search` keeps on either side of a match
MAX_ROWS = 200_000          # the most rows one request may pick

#: What an event's parts keep, rendered for the model (`render`'s clip): a message's words, a tool's
#: input, its output, the agent's thinking, a note (the harness's system text, ag's notices) -- each cut
#: in the middle past it. TIGHT when the history is too long for one call that way; None keeps all.
CLIP = {"text": 12000, "input": 1500, "output": 2000, "thinking": 1000, "note": 400}
TIGHT = {"text": 6000, "input": 400, "output": 400, "thinking": 0, "note": 150}
#: The longest transcript one call is given (about 125K tokens): a longer pick is refused.
PROMPT_CHARS = 500_000
TIMEOUT = 900               # seconds the model has to answer


class HistoryError(ValueError):
    pass


# ---------------------------------------------------------------- the outline, and search

def _call_label(payload: Optional[str], text: Optional[str], cwd: str, harness: Optional[str]) -> str:
    """A tool call in a line, as the Files view names it: its own description, else its command, else its tool
    and what it worked on; "" when the event holds no call. `harness`: its channel's (data.py's `_harness`)."""
    labels = [readings.label(p, cwd) for p in data.parts("tool_call", payload, text, chars=None, harness=harness)
              if p.get("kind") == "call"]
    return "; ".join(x for x in labels if x)[:PREVIEW]


def _preview(text: Optional[str], payload: Optional[str]) -> str:
    words = text if text else data.readable(payload)
    return " ".join((words or "").split())[:PREVIEW]


def _which(conn, gatherer: str, channel: Optional[str], column: str = f"e.{CHANNEL}") -> Tuple[str, list]:
    """(" AND ...", its args): the named channel's rows alone; with none, in the home's one database, the gatherer's
    group's (data.members) -- ("", []) for every channel of a database the gatherer has to itself."""
    if channel is not None:
        return f" AND ifnull({column}, '') = ?", [channel]
    mine = data.members(conn, gatherer)
    if mine is None:
        return "", []
    return f" AND ifnull({column}, '') IN ({', '.join('?' * len(mine))})", sorted(mine)


def _tasks(conn, gatherer: str, channel: Optional[str]) -> List[dict]:
    if "tasks" not in data._tables(conn):
        return []
    which, args = _which(conn, gatherer, channel, "channel_key")
    where = f"WHERE 1{which}" if which else ""
    return [{"channel": r["channel_key"], "index": r["task_index"], "name": r["name"], "description": r["description"],
             "first_row": r["first_row"], "last_row": r["last_row"], "tokens": r["tokens"]}
            for r in conn.execute(f"SELECT channel_key, task_index, name, description, first_row, last_row, tokens "
                                  f"FROM tasks {where} ORDER BY channel_key, task_index", args)]


#: The user messages a channel needs since its last build before the History view asks ag for another
#: (`build`): fewer, and they and their answers stay the running task as they are.
BUILD_MESSAGES = 10


def _builds(conn, gatherer: str, channel: Optional[str]) -> Dict[str, dict]:
    """Each channel's latest build of its own history -- {build_id, status, reason, started, finished, error}
    -- and how many user messages it has after the last row those went through (`since`). A join is not one:
    it ranks the other channels' tasks, and splits nothing of the channel's own."""
    tables = data._tables(conn)
    which, args = _which(conn, gatherer, channel)
    where = f"WHERE e.{CHANNEL} IS NOT NULL{which}"
    cols = data._columns(conn, "_builds") if "_builds" in tables else set()
    own = "WHERE coalesce(reason, '') != 'join'" if "reason" in cols else ""
    through = dict(conn.execute(f"SELECT channel_key, max(through_row) FROM _builds {own} GROUP BY channel_key")) \
        if "_builds" in tables else {}
    out: Dict[str, dict] = {}
    for ch, row_id in conn.execute(
            f"SELECT e.{CHANNEL}, e.row_id FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"{where} AND t.name = 'user_message'", args):
        o = out.setdefault(ch, {"since": 0})
        o["since"] += row_id > (through.get(ch) or 0)
    if "_builds" in tables:
        for r in conn.execute(f"SELECT channel_key, build_id, status, started_at, finished_at, error"
                              f"{', reason' if 'reason' in cols else ''} FROM _builds WHERE build_id IN "
                              f"(SELECT max(build_id) FROM _builds {own} GROUP BY channel_key)"):
            if r["channel_key"] in out:
                out[r["channel_key"]].update(build_id=r["build_id"], status=r["status"], started=data._seconds(r["started_at"]),
                                             finished=data._seconds(r["finished_at"]), error=r["error"],
                                             reason=r["reason"] if "reason" in cols else None)
    return out


def outline(gatherer: str, channel: Optional[str] = None, after: int = 0) -> dict:
    """The gatherer's events after row `after` -- the channel's only, when one is named -- oldest first,
    at most OUTLINE_ITEMS of them (`more`: there are others after): each one's row, channel, type,
    size, time and the first PREVIEW characters of its words -- a user message's as ag cleaned it, where it has; a
    tool call's, what it is for (`_call_label`),
    its input left for when it is opened; every task ag has made of them; and each channel's latest build
    (`_builds`)."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        if not data._channels_kept(conn):
            return dict(data.NOTHING_YET)
        which, mine = _which(conn, gatherer, channel)
        where, args = f"e.row_id > ? AND e.{CHANNEL} IS NOT NULL AND {data.NOT_RECORD}{which}", [after, *mine]
        # a user message as ag stored it cleaned -- the harness's wrapper around it taken off -- where it has
        cleaned = "cleaned_messages" in data._tables(conn)
        words = "coalesce(c.text, e.text)" if cleaned else "e.text"
        rows = conn.execute(
            f"SELECT e.row_id, e.{CHANNEL} AS ch, t.name AS type, e.tokens, e.inserted_at, substr({words}, 1, {PREVIEW * 2}) AS text, "
            f"CASE WHEN e.text IS NULL OR e.text = '' OR t.name = 'tool_call' THEN e.payload_json END AS payload FROM events e "
            f"LEFT JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"{'LEFT JOIN cleaned_messages c ON c.row_id = e.row_id' if cleaned else ''} WHERE {where} ORDER BY e.row_id LIMIT ?",
            (*args, OUTLINE_ITEMS + 1)).fetchall()
        cwd = {}
        if "p_cwd" in data._columns(conn, "_reads") and CHANNEL in data._columns(conn, "_reads"):
            cwd = dict(conn.execute(f"SELECT {CHANNEL}, p_cwd FROM _reads WHERE read_id IN "
                                    f"(SELECT max(read_id) FROM _reads WHERE p_cwd IS NOT NULL GROUP BY {CHANNEL})"))
        harness_of = {ch: data._harness(conn, ch) for ch in {r["ch"] for r in rows[:OUTLINE_ITEMS] if r["type"] == "tool_call"}}
        events = [{"row_id": r["row_id"], "channel": r["ch"], "type": r["type"] or "?", "tokens": r["tokens"] or 0,
                   "at": data._seconds(r["inserted_at"]),
                   "text": (_call_label(r["payload"], r["text"], cwd.get(r["ch"]) or "", harness_of.get(r["ch"]))
                            if r["type"] == "tool_call" else "")
                   or _preview(harnesses.words(r["text"])[1] if r["type"] == "user_message" and r["text"] else r["text"],
                               r["payload"])}
                  for r in rows[:OUTLINE_ITEMS]]
        return {"events": events, "tasks": _tasks(conn, gatherer, channel), "builds": _builds(conn, gatherer, channel),
                "more": len(rows) > OUTLINE_ITEMS}
    finally:
        conn.close()


def event(gatherer: str, row_id: int) -> dict:
    """One event as the transcript shows it -- {row_id, type, parts} (data.parts, each text clipped at TEXT_CHARS):
    a tool call opened in the list, its input whole where its stored text is cut."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        r = conn.execute("SELECT e.row_id, t.name AS type, e.text, e.payload_json FROM events e "
                         "LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE e.row_id = ?", (row_id,)).fetchone()
        if r is None:
            return {"error": f"no event {row_id}"}
        return {"row_id": r["row_id"], "type": r["type"], "parts": data.parts(r["type"] or "?", r["payload_json"], r["text"])}
    finally:
        conn.close()


def search(gatherer: str, channel: Optional[str], q: str) -> dict:
    """The events -- the channel's only, when one is named -- whose words hold `q` (any case), oldest
    first, at most SEARCH_HITS (`more`: there are others): each one's row and the words around its
    first match."""
    q = (q or "").strip()
    if not q:
        return {"hits": [], "more": False}
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        if not data._channels_kept(conn):
            return {"hits": [], "more": False}
        like = "%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"
        words = "CASE WHEN e.text IS NULL OR e.text = '' THEN e.payload_json ELSE e.text END"
        which, mine = _which(conn, gatherer, channel)
        where, args = f"e.{CHANNEL} IS NOT NULL AND {data.NOT_RECORD} AND {words} LIKE ? ESCAPE '\\'{which}", [like, *mine]
        rows = conn.execute(f"SELECT e.row_id, e.text, e.payload_json FROM events e WHERE {where} ORDER BY e.row_id LIMIT ?",
                            (*args, SEARCH_HITS + 1)).fetchall()
        hits = []
        for r in rows[:SEARCH_HITS]:
            words = r["text"] if r["text"] else data.readable(r["payload_json"]) or r["payload_json"] or ""
            at = words.lower().find(q.lower())
            if at < 0:                           # the match is in the payload's JSON, not its words
                words, at = r["payload_json"] or "", (r["payload_json"] or "").lower().find(q.lower())
            start, end = max(0, at - SNIPPET), at + len(q) + SNIPPET
            near = words[start:end].replace("\\n", " ").replace("\\t", " ")    # a call's JSON: its escapes, as spaces
            snippet = ("…" if start else "") + " ".join(near.split()) + ("…" if end < len(words) else "")
            hits.append({"row_id": r["row_id"], "snippet": snippet})
        return {"hits": hits, "more": len(rows) > SEARCH_HITS}
    finally:
        conn.close()


# ---------------------------------------------------------------- the picked history, as one transcript

def _rows(rows) -> List[int]:
    """The rows picked, sorted, each once: given each as a number, or a run of them as [first, last]."""
    got, n = set(), 0
    for r in rows if isinstance(rows, list) else []:
        try:
            a, b = (int(r[0]), int(r[1])) if isinstance(r, list) and len(r) == 2 else (int(r), int(r))
        except (TypeError, ValueError):
            raise HistoryError("rows are the events' row numbers, or [first, last] runs of them") from None
        n += max(0, b - a + 1)
        if n > MAX_ROWS:                         # before a run is counted out, however long it says it is
            raise HistoryError(f"at most {MAX_ROWS:,} events at once")
        got.update(range(a, b + 1))
    if not got:
        raise HistoryError("nothing picked. Pick some of the history first.")
    return sorted(got)


def _fetch(conn, rows: List[int]) -> list:
    """The events with these rows that belong to a channel, as stored, oldest first."""
    got = []
    for i in range(0, len(rows), 900):                       # SQLite's limit on the ?s of one statement
        chunk = rows[i:i + 900]
        got += conn.execute(
            f"SELECT e.row_id, e.{CHANNEL} AS ch, t.name AS type, e.tokens, e.text, e.payload_json, e.inserted_at "
            f"FROM events e LEFT JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"WHERE e.row_id IN ({', '.join('?' * len(chunk))}) AND e.{CHANNEL} IS NOT NULL", chunk).fetchall()
    return sorted(got, key=lambda r: r["row_id"])


def _cut(text: str, n: Optional[int]) -> str:
    """`text` at most `n` characters, its middle left out (None: all of it)."""
    if n is None or len(text) <= n:
        return text
    if n <= 0:
        return ""
    head = n * 3 // 4
    return f"{text[:head]}\n… [{len(text) - n:,} characters left out] …\n{text[len(text) - (n - head):]}"


def _fenced(text: str) -> str:
    """`text` as a code block, its fence longer than any run of backticks in it."""
    run = max((len(m) for m in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, run + 1)
    return f"{fence}\n{text}\n{fence}"


def _input(value, n: Optional[int]) -> str:
    if isinstance(value, dict) and isinstance(value.get("command"), str):
        words = value["command"]
    elif isinstance(value, str):
        words = value
    else:
        words = json.dumps(value, ensure_ascii=False, indent=1)
    return _cut(words, n)


def _part(p: dict, clip: Optional[dict]) -> str:
    n = (lambda k: None if clip is None else clip[k])        # noqa: E731
    kind = p["kind"]
    if kind == "text" and p.get("role") in ("user", "assistant"):
        return f"**{'User' if p['role'] == 'user' else 'Assistant'}:**\n\n{_cut(p['text'], n('text'))}"
    if kind == "call":
        return f"**Tool call** `{p.get('name') or 'tool'}`:\n\n{_fenced(_input(p.get('input'), n('input')))}"
    if kind == "result":
        out = _cut(p.get("text") or "", n("output"))
        return f"**Tool output{' (error)' if p.get('error') else ''}:**\n\n{_fenced(out) if out.strip() else '(none)'}"
    if kind == "thinking":
        words = _cut((p.get("text") or "").strip(), n("thinking"))
        return f"*Thinking:* {words}" if words else ""
    words = _cut((p.get("text") or "").strip(), n("note"))     # a note, or the harness's system text
    return f"> [{p.get('name') or 'system'}] " + words.replace("\n", "\n> ") if words else ""


def render(gatherer: str, rows, clip: Optional[dict] = CLIP) -> Tuple[str, dict]:
    """The events `rows` of the gatherer as one Markdown transcript, oldest first: each actor's under
    its heading, and in it, each task's (as ag has segmented the history, where it has) and each turn's
    -- a user message and all that answered it, numbered as in the whole history -- each event's parts
    clipped as `clip` says (CLIP; None: whole). With what it holds: {messages, turns, channels, dirs (the
    actors' working directories), tokens}."""
    rows = _rows(rows)
    conn = store.gatherer(gatherer)
    if conn is None:
        raise HistoryError(f"no database for gatherer {gatherer!r}")
    try:
        if not data._channels_kept(conn):
            raise HistoryError("nothing stored yet in this gatherer")
        picked = _fetch(conn, rows)
        if not picked:
            raise HistoryError("none of the rows picked is in this gatherer")
        order: Dict[str, int] = {}                           # each actor where its first picked event is
        for r in picked:
            order.setdefault(r["ch"], len(order))
        picked.sort(key=lambda r: (order[r["ch"]], r["row_id"]))
        user_rows = {ch: [x[0] for x in conn.execute(
            f"SELECT e.row_id FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"WHERE ifnull(e.{CHANNEL}, '') = ? AND t.name = 'user_message' ORDER BY e.row_id", (ch,))] for ch in order}
        tasks = {ch: _tasks(conn, gatherer, ch) for ch in order}
        cwd = {}
        if CHANNEL in data._columns(conn, "_reads") and "p_cwd" in data._columns(conn, "_reads"):
            for ch in order:
                got = conn.execute(f"SELECT p_cwd FROM _reads WHERE ifnull({CHANNEL}, '') = ? AND p_cwd IS NOT NULL "
                                   "ORDER BY read_id DESC LIMIT 1", (ch,)).fetchone()
                cwd[ch] = got[0] if got else None
    finally:
        conn.close()
    out, turns, now = [], set(), {"ch": None, "task": None, "turn": None}
    for r in picked:
        ch = r["ch"]
        if ch != now["ch"]:
            now.update(ch=ch, task=None, turn=None)
            out.append(f"# Session {ch}" + (f" (in {cwd[ch]})" if cwd.get(ch) else ""))
        ts = tasks[ch]
        task = next((t for i, t in enumerate(ts) if t["first_row"] <= r["row_id"]
                     and (r["row_id"] <= t["last_row"] or i == len(ts) - 1)), None)
        if task is not None and task is not now["task"]:
            now["task"] = task
            out.append(f"## Task {task['index'] + 1}: {task['name']}" + (f"\n\n{task['description']}" if task.get("description") else ""))
        n = sum(1 for u in user_rows[ch] if u <= r["row_id"])            # the turn: user messages up to here
        if n != now["turn"]:
            now["turn"] = n
            turns.add((ch, n))
            stamp = data._seconds(r["inserted_at"])
            when = datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if stamp else ""
            out.append(f"### Turn {n}" + (f" ({when})" if when else "") if n else "### Before the first message")
        words = [w for w in (_part(p, clip) for p in data.parts(r["type"] or "?", r["payload_json"], r["text"], chars=None)) if w]
        out += words
    about = {"messages": len(picked), "turns": len(turns), "channels": list(order),
             "dirs": list(dict.fromkeys(cwd[ch] for ch in order if cwd.get(ch))),
             "tokens": sum(r["tokens"] or 0 for r in picked)}
    return "\n\n".join(out) + "\n", about


def stored(gatherer: str, rows) -> List[dict]:
    """The events `rows` as stored, oldest first: each one's row_id, channel, type, at (as stored), tokens, text and
    payload (parsed, where it parses)."""
    rows = _rows(rows)
    conn = store.gatherer(gatherer)
    if conn is None:
        raise HistoryError(f"no database for gatherer {gatherer!r}")
    try:
        got = _fetch(conn, rows)
    finally:
        conn.close()
    events = []
    for r in got:
        try:
            payload = json.loads(r["payload_json"]) if r["payload_json"] else None
        except ValueError:
            payload = r["payload_json"]
        events.append({"row_id": r["row_id"], "channel": r["ch"], "type": r["type"], "at": r["inserted_at"],
                       "tokens": r["tokens"], "text": r["text"], "payload": payload})
    return events


def build(gatherer: str, channel: str) -> dict:
    """ag asked to build the channel's history (the context code's `build`: it runs the policy, its LLM calls and
    plugins; the channel named as its property) -- of the home's context server, where the agent service runs one
    (galaxia/agents/context/: under the supervisor), else as `ag home build` in a process of its own: an
    ordinary build, in ag's background worker, adopted at the channel's next user message -- once it has
    BUILD_MESSAGES user messages since its last. What ag says came of it: {started},
    {running}, {few}, {failed} or {}."""
    if not channel:
        raise HistoryError("which actor's history to build")
    from galaxia.agents.context import client as context
    try:
        answer = context.ask({"op": "build", "gatherer": gatherer, "properties": {"channel": channel},
                              "min_messages": BUILD_MESSAGES}, home.GALAXIA)
    except context.ContextUnreachable as exc:
        raise HistoryError(f"could not ask the context server: {exc}") from None
    if answer is not None:
        if answer.get("error"):
            raise HistoryError(str(answer["error"]))
        return answer
    try:
        done = subprocess.run([*sessions.home_command(), "build", gatherer, "--properties",
                               json.dumps({"channel": channel}), "--min-messages", str(BUILD_MESSAGES)],
                              env=sessions.agent_env(), capture_output=True,
                              text=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, sessions.SessionError) as exc:
        raise HistoryError(f"could not run ag: {exc}") from None
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise HistoryError((done.stderr or done.stdout).strip()[-300:] or f"ag home build exited {done.returncode}") from None


# ---------------------------------------------------------------- the gatherer's model over picked events, as jobs

JOBS_KEPT = 100             # the most jobs over that `job` still answers for (the oldest let go first)
_lock = threading.Lock()
_jobs: Dict[str, dict] = {}                    # each job by its id: what its model is given; once over, its answer
_over: Dict[str, threading.Event] = {}         # each running job's: set as it ends
_procs: Dict[str, subprocess.Popen] = {}       # each running job's `ag home complete`


def _ranges(rows: List[int]) -> List[List[int]]:
    """Sorted rows as [first, last] runs of consecutive ones: a job's picks, kept small."""
    out: List[List[int]] = []
    for r in rows:
        if out and r == out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return out


def complete(gatherer: str, rows, system: str, request: str = "", purpose: str = "complete") -> dict:
    """The gatherer's model asked, in the background, for what `system` (its system message) says of the events
    `rows` -- `request` before them in its prompt -- logged as `purpose`: the job, {id, gatherer, purpose, rows (as
    [first, last] runs), messages, turns, channels, dirs, tokens (`render`'s), prompt_tokens, running, model, output,
    error, finished}, its answer in it once it is over (`job`). Refused (HistoryError) when the transcript is too long
    for one call even clipped tightly (TIGHT)."""
    rows = _rows(rows)
    text, about = render(gatherer, rows)
    if len(text) > PROMPT_CHARS:
        text, about = render(gatherer, rows, TIGHT)
    if len(text) > PROMPT_CHARS:
        raise HistoryError(f"too much history for one call: about {len(text) // 4:,} tokens with tool output shortened, "
                           f"over the {PROMPT_CHARS // 4:,} limit. Pick less.")
    prompt = (f"{request}\n\n" if request else "") + f"# The history\n\n{text}"
    job = {"id": uuid.uuid4().hex[:12], "gatherer": gatherer, "purpose": purpose, "rows": _ranges(rows), **about,
           "prompt_tokens": len(prompt) // 4, "running": True, "model": "", "output": "", "error": "", "finished": None}
    with _lock:
        _jobs[job["id"]], _over[job["id"]] = job, threading.Event()
    threading.Thread(target=_run, args=(dict(job), system, prompt), daemon=True).start()
    return dict(job)


def _run(job: dict, system: str, prompt: str) -> None:
    """The job: `ag home complete` with the prompt on its input, its answer put in the job."""
    ag_job = {"gatherer": job["gatherer"], "job": job["purpose"], "id": job["id"],
              "properties": {"channel": job["channels"][0]} if len(job["channels"]) == 1 else {}}
    out, err = "", ""
    try:
        argv = [*sessions.home_command(), "complete", "--purpose", job["purpose"],
                "--system", system, "--timeout", str(TIMEOUT), "--json"]
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                env={**sessions.agent_env(), "AG_JOB": json.dumps(ag_job)}, start_new_session=True)
        with _lock:
            _procs[job["id"]] = proc
        try:
            out, err = proc.communicate(prompt, timeout=TIMEOUT + 60)
        except subprocess.TimeoutExpired:
            _kill(proc)
            out, err = proc.communicate()
            err = f"no answer within {TIMEOUT}s"
        try:
            answer = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
        except ValueError:
            answer = {}
        job["model"] = answer.get("model") or ""
        job["output"] = answer.get("text") or ""
        job["error"] = answer.get("error") or ("" if job["output"] else (err.strip()[-600:] or
                                                                          f"ag exited {proc.returncode}"))
        if proc.returncode and proc.returncode < 0:
            job["error"] = "stopped"
    except (OSError, sessions.SessionError) as exc:
        job["error"] = f"could not run ag: {exc}"
    finally:
        with _lock:
            _procs.pop(job["id"], None)
    job.update(running=False, finished=time.time())
    with _lock:
        _jobs[job["id"]] = job
        over = _over.pop(job["id"], None)
        ended = [i for i, j in _jobs.items() if not j["running"]]
        for i in ended[:-JOBS_KEPT]:
            del _jobs[i]
    if over is not None:
        over.set()


def job(job_id: str, wait: float = 0) -> Optional[dict]:
    """The job `job_id` (`complete`'s) as it is once it is over, or `wait` seconds have passed (0: now); None for no
    such job, or one over so long ago it was let go (JOBS_KEPT)."""
    with _lock:
        over = _over.get(job_id)
    if over is not None and wait > 0:
        over.wait(wait)
    with _lock:
        got = _jobs.get(job_id)
        return dict(got) if got is not None else None


def stop_job(job_id: str) -> None:
    """The job's process stopped, if it runs: its answer then says it was ("stopped")."""
    with _lock:
        proc = _procs.get(job_id)
    if proc is not None:
        _kill(proc)


def _kill(proc: subprocess.Popen) -> None:
    """The job's process and every one it started (the model's CLI): its own session's group."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (OSError, AttributeError):
        try:
            proc.kill()
        except OSError:
            pass
