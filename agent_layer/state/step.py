"""What an agent is doing, from ag's log alone (DESIGN.md, "The agent layer": `state`): one reducer,

    step(state, event) -> state

over the events of the agent's channel in row order -- what its harness's hook records (records.py: model_call,
reply_part, reply_end, call_failed, recap, session_file), what its harness's own record says (harness_kit's Facts:
message_*, asked, ask_settled, turn_stopped, task_*), the dashboard's actions on it (actions.py: chat_sent,
answer_given, terminal_input), the runtime's facts (facts.py: session_made, session_state, session_discarded), and its
conversation (every other type) -- and the clock, which comes in as an event too ({"type": "tick", "at": ...}), so a
deadline is a step like any other. Pure: no I/O, no clock read; the state given is never changed.

An event is a dict: {row, type, at (when ag stored it, in seconds), agent (its channel), payload (what the types this
reads carry; None for the conversation's), read_id, answer_id, text (a user message's words), hand_back (whether a
user message is a background agent's report)}. agent_layer/log/tail.py reads them so.

What the state remembers between events is its `memory`; what it says -- its status and the rest of ActorState -- is
worked out from that memory at `now`, the latest time it was told (an event's or a tick's), in this order:

  1. the turn: over when the answer the hook recorded last says so (its stop: GOES_ON, OVER, else whether it is an
     agent message) -- and so while the call after it stores it, its reasoning before its words --, else when the
     conversation's newest event is the agent's message; not while its harness holds a message for the turn's end
     (`held`), which it goes on with; a turn not over with nothing for STALE_SECONDS counts as over, unless a process
     known to have it still runs -- IDLE, else RUNNING; and CLOSED where the process that made its calls, or held it,
     is known gone (`Outside`);
  2. a RUNNING turn's newest call hung up on (Esc, HUNG_UP) with no message since: STOPPED ("esc"); the harness's
     record saying the turn stopped since its newest call or message -- on an error: ERROR; interrupted: STOPPED; over
     (a harness whose record ends turns): IDLE; its calls failing with no try for GIVE_UP_SECONDS (GIVE_UP_LONG where
     an error was answered and the record is followed): ERROR;
  3. what it asks that is not answered, dismissed or moved on from: a RUNNING turn waiting on it is ASKING (a question
     asked as the turn goes on leaves it RUNNING); an IDLE one's plan offered, where its terminal is the runtime's and
     nothing was typed there since: ASKING; a dialog its terminal shows that no hook reported, as it runs: ASKING;
  4. the runtime's session, where it has one: starting -- STARTING; a headless turn, or messages in the runtime's own
     queue for it -- RUNNING; a message sent from Chat its harness has not had for UNSEEN_SECONDS -- RUNNING; closed
     (ended, not kept, no process, nothing since) -- CLOSED, and put away (kept) not; its process ended in the middle
     of the turn, a new one running since with nothing -- STOPPED ("closed"); failed, nothing since -- FAILED; a menu
     its terminal shows as it starts -- ASKING, whatever else;
  5. an IDLE agent whose background tasks still run -- those started by the process it has, and, where no process
     is known to have it, with a sign of life in STALE_SECONDS -- is BACKGROUND.

`due` (Tracked's) is the next time the clock alone changes what it says: when to tick it. Statuses that depend on the
person (Finished, Saved) are the application's, not here.

A read of an agent (`as_read`) adds what the log does not hold, never kept: the runtime's row of its session, given as
the facts it is written as (`row_facts`) -- the runtime writes them in the background, and one that serves no page
writes none -- and what is seen outside the log (`Outside`): whether the process ag recorded with its calls, or that
holds it open, still runs; a dialog its terminal shows; the runtime's own queue for it. `Why` says what a status came
of, as the home lists it and Chat shows it.
"""

import dataclasses
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import harness_kit

from agent_layer.api.types import ActorState, Ask, AskKind, Failing, Option, StatusCode, Task, Turn
from agent_layer.log.data import APP_RECORDS, GOES_ON, HUNG_UP, OVER, RECORDS, STREAMING, TOLD

STALE_SECONDS = 1800             # an unfinished turn with no process known to run: over, after this long
UNSEEN_SECONDS = 15.0            # a message from Chat its harness has not had this long: not seen (its terminal may ask
                                 # something first: chat_view.py's), no longer shown at work (`_sent_pending`)
GIVE_UP_SECONDS = 90             # a failed call with no try since: given up (Claude Code waits at most ~40 s between
                                 # its tries)
GIVE_UP_LONG = 600               # the same for an error answered, where its record could still say (Retry-After)

TICK = "tick"
#: The runtime's facts (agent_layer/runtime/facts.py), which say what it did to a session, never what the agent says.
SESSION_MADE, SESSION_STATE, SESSION_DISCARDED = "session_made", "session_state", "session_discarded"
RUNTIME = (SESSION_MADE, SESSION_STATE, SESSION_DISCARDED)
#: Records: everything but the agent's conversation and what it is told.
NOT_CONVERSATION = frozenset(RECORDS + APP_RECORDS + RUNTIME)
#: The runtime's session states in which a process of its own has the session (facts.py's `status`).
WITH_PROCESS = ("starting", "running", "idle", "terminal")
CALLS_KEPT = 50                  # the most calls remembered (data.py's FAILED_READS)
SAID_KEPT = 20                   # the user's newest messages remembered, to tell one held stored since
SENT_BEFORE = 1.0                # a message stored this long before its harness's record says it was queued: it, sent
SETTLED_KEPT = 500               # how many settled asks are remembered (an ask settled before its own fact is stored)
OUTPUTS_KEPT = 200                # the most tasks' outputs remembered
QUEUE_KEPT = 20                  # the most messages held for its turn's end remembered (one never sent nor taken out
                                 # stays in its record's queue)
TEXT_CHARS = 600                 # the most of a message's, a recap's or an ask's words kept
ERROR_CHARS = 2000
LATER = 0.001                    # a deadline is passed once the time is beyond it


@dataclass
class Tracked(ActorState):
    """An ActorState with what the reducer remembers to work the next one out (`memory`), and the next time the clock
    alone changes it (`due`; None: never)."""
    memory: Dict[str, Any] = field(default_factory=dict)
    due: Optional[float] = None


@dataclass
class Outside:
    """What a read sees of an agent outside the log (module doc), never kept in its state."""
    alive: Optional[bool] = None     # the process that made its newest call, or holds it open, still runs (None: none
                                     # recorded, or it cannot be told)
    since: Optional[float] = None    # when that process began having it
    dialog: Optional[dict] = None    # a dialog its terminal shows that no hook reported, shown long enough: {id, at,
                                     # menu (one its harness shows as it starts), ...} (data.py's `shown_ask`)
    queued: bool = False             # messages wait in the runtime's own queue for its terminal


@dataclass
class Why:
    """What a state's status came of, beside it: what the home lists of an agent and Chat shows."""
    turn_over: bool = True           # its turn over: by its answer, or ended by a stop (Esc, its record, given up,
                                     # cut off)
    cut: Optional[float] = None      # when its newest call was hung up on (Esc), as its turn ran
    stop: Optional[dict] = None      # how its record says the turn stopped, where that ended it: {how, at, error, status}
    trouble: Optional[dict] = None   # its calls failing (`failing`)
    ask: Optional[dict] = None       # what it asks: an ask as remembered ({row, call, kind, async, at, ...}, `wait`), or
                                     # the dialog (`Outside`), `dialog` True
    tasks: List[tuple] = field(default_factory=list)   # its background tasks that run: (id, {kind, label, started,
                                     # event_at, written, active})


def fresh(agent: str) -> Tracked:
    """An agent nothing has been heard of yet."""
    return Tracked(agent=agent, v=0, status=StatusCode.IDLE, memory=_memory())


def _memory() -> Dict[str, Any]:
    return {
        "now": 0.0,              # the latest time told
        "row": 0,                # the row of the newest event read
        "harness": None,         # as its newest model call (or `harness` record) says
        "created": None,         # its first event of the conversation or of what it is told
        "events": 0,             # how many of those
        "last_event": None,      # when the newest came
        "event_row": 0,          # its row: what a call responds to
        "conversation": None,    # the type of the conversation's newest event (what it is told aside)
        "answers": {},           # what the model answered since: {answer: {row, type (its last part's), ended, stop}}
        "turned": 0,             # the row of the newest call of a turn since then
        "reads": 0,              # how many calls of its turns
        "last_read": None,       # when the newest came
        "answered": None,        # when an answer last came (a reply's part or end)
        "failed": None,          # when a call last failed
        "said_at": None,         # when the user's newest message was stored
        "said_row": 0,           # its row
        "calls": [],             # its newest calls, the newest last: [{id (its read: None until an answer or a failure
                                 # names it), at, event (the newest event it could answer), failed, status, error,
                                 # failed_at, failed_row, answered (some of its answer came), ended (all of it), done
                                 # (a later call carried its answer back: no word of it is to come)}]
        "followed": False,       # its harness's record followed by the hook
        "opened": 0.0,           # when a message last opened a turn, as the record says
        "asks": {},              # what it asked that is not settled: {call: {first, row, at, kind, async, call, text,
                                 # options}}
        "settled": [],           # the asks settled, newest last
        "stop": None,            # how its record says its newest turn stopped: {how, at, error, status}
        "tasks": {},             # its background tasks not ended: {task: {kind, label, started, output, event,
                                 # event_at, written}}
        "outputs": {},           # each task's output, as its first start said (a resumed agent's start may not)
        "queue": {},             # the messages its harness holds for its turn's end: {key: {words, at (queued)}}
        "said_lately": [],       # the user's newest messages stored, each [its words (as `said` compares them), at]
        "answer_end": None,      # the newest answer's end: {row, stop}
        "call_row": 0,           # the row of its newest call of a turn
        "said_row_any": 0,       # the row of its newest message of the user's (a report too) or tool's output
        "session": None,         # the runtime's session: {status, kept, ended, since, at, made, adopted, error}
        "discarded": False,
        "chat_at": None,         # when a message was last sent from Chat (not a "/" command)
        "answer_at": None,       # when the dashboard last answered what it asked
        "typed": None,           # when keys were last typed into its terminal from the page
        "recap": None,
        "turn": None,            # {n, began, ended, message, first, last, calls}
    }


def step(state: Optional[ActorState], event: Dict[str, Any]) -> Tracked:
    """The state after `event` (module doc): `state` None for an agent not heard of yet."""
    old = state if isinstance(state, Tracked) else _tracked(state, event)
    memory = memory_of(old)
    remember(memory, event)
    return seen(old, memory, memory["now"])


def memory_of(state: Optional[ActorState]) -> Dict[str, Any]:
    """A copy of what the state remembers, to step on (`remember`): a state kept before a field was remembered given its
    default; one not Tracked (nothing remembered) a fresh memory."""
    return {**_memory(), **state.memory} if isinstance(state, Tracked) else _memory()


def of_this_reducer(memory: Dict[str, Any]) -> bool:
    """Whether a memory kept (a snapshot's) is one this reducer made: it holds every field it remembers -- one from
    before a field was added has not remembered it all along."""
    return set(_memory()) <= set(memory)


def remember(memory: Dict[str, Any], event: Dict[str, Any]) -> None:
    """`event` taken into `memory` -- in place: `step` without its state worked out, for a reader that steps an agent's
    events on a memory of its own (a copy: `memory_of`) and works the state out once after them (`worked_out`)."""
    if event.get("type") != TICK:
        _apply(memory, event)
    at = event.get("at")
    if isinstance(at, (int, float)):
        memory["now"] = max(memory["now"], float(at))


def worked_out(state: Optional[ActorState], agent: str, memory: Dict[str, Any]) -> Tracked:
    """The state `memory` makes, at the latest time it was told, keeping `state`'s version (None: a new agent's)."""
    old = state if isinstance(state, Tracked) else _tracked(state, {"agent": agent})
    return seen(old, memory, memory["now"])


def _tracked(state: Optional[ActorState], event: Dict[str, Any]) -> Tracked:
    if state is None:
        return fresh(str(event.get("agent") or ""))
    return Tracked(**{f.name: getattr(state, f.name) for f in dataclasses.fields(ActorState)}, memory=_memory())


def public(state: ActorState) -> ActorState:
    """The ActorState alone, without what the reducer remembers."""
    return ActorState(**{f.name: getattr(state, f.name) for f in dataclasses.fields(ActorState)})


def listed(state: Tracked) -> bool:
    """Whether the agent is one a list shows: something of its conversation or of what it is told, or a session the
    runtime made, not discarded."""
    m = state.memory
    return not m.get("discarded") and bool(m.get("events") or m.get("session"))


# ---- what each event changes

def _apply(m: Dict[str, Any], e: Dict[str, Any]) -> None:
    kind, at, row = e.get("type"), _time(e.get("at")), e.get("row")
    payload = e.get("payload") if isinstance(e.get("payload"), dict) else {}
    if isinstance(row, int):
        m["row"] = max(m["row"], row)
    if kind in RUNTIME:
        _runtime(m, kind, payload, at)
    elif kind in NOT_CONVERSATION or "." in str(kind):
        _record(m, kind, payload, e, at, row)
    else:
        _conversation(m, kind, e, at, row)


def _conversation(m: Dict[str, Any], kind: str, e: Dict[str, Any], at: Optional[float], row) -> None:
    m["events"] += 1
    m["discarded"] = False
    if at is not None:
        m["created"] = at if m["created"] is None else min(m["created"], at)
        m["last_event"] = at if m["last_event"] is None else max(m["last_event"], at)
    if isinstance(row, int):
        m["event_row"] = row
    if kind in TOLD:                                  # told it: no call carries an answer back with it
        return
    turn = dict(m["turn"]) if m["turn"] else None
    if kind in ("user_message", "tool_output") and isinstance(row, int):
        m["said_row_any"] = row
    if kind == "user_message" and not e.get("hand_back"):
        words = said(e.get("text"))
        if words:
            m["said_lately"] = (m["said_lately"] + [[words, at]])[-SAID_KEPT:]
            if any(_held_by(q, words, at) for q in m["queue"].values()):
                m["queue"] = {k: q for k, q in m["queue"].items() if not _held_by(q, words, at)}   # stored: sent
        if turn is None or turn.get("ended") is not None or over(m) or hung_up(m) is not None \
                or (m["stop"] and (m["stop"]["at"] or 0) >= (turn.get("began") or 0)):
            turn = {"n": (turn or {}).get("n", 0) + 1, "began": at, "ended": None,
                    "message": " ".join(str(e.get("text") or "").split())[:TEXT_CHARS], "first": row, "last": row,
                    "calls": 0}
        m["said_at"], m["said_row"] = at, row if isinstance(row, int) else m["said_row"]
    m["conversation"], m["answers"], m["turned"] = kind, {}, 0
    calls = m["calls"]
    for i in range(len(calls) - 1):                   # stored by the newest call: those before it are through
        c = calls[i]                                  # (`_open`, written out: for each event, every call kept -- most
        if c["id"] is None and not c["failed"] and not c["ended"] and not c.get("done"):   # of a log's replay)
            m["calls"] = _kept_calls([dict(c, done=True) if _open(c) else c for c in calls[:-1]] + calls[-1:])
            break
    if turn is not None:
        turn["last"] = row if isinstance(row, int) else turn.get("last")
        turn["ended"] = at if kind == "agent_message" else None
        m["turn"] = turn


def _record(m: Dict[str, Any], kind: str, p: Dict[str, Any], e: Dict[str, Any], at: Optional[float], row) -> None:
    if kind == "model_call":
        m["harness"] = p.get("harness")
        if p.get("kind") == "turn":
            m["reads"] += 1
            m["last_read"] = at
            if isinstance(row, int):
                m["turned"] = m["call_row"] = row
            m["calls"] = _kept_calls(m["calls"] + [{
                "id": e.get("read_id"), "at": at, "event": m["event_row"], "failed": False, "status": None,
                "error": None, "failed_at": None, "failed_row": None, "answered": False, "ended": False,
                "done": False}])
            if m["turn"]:
                m["turn"] = dict(m["turn"], calls=m["turn"].get("calls", 0) + 1)
    elif kind == "harness":
        m["harness"] = p.get("harness")
    elif kind in ("reply_part", "reply_end"):
        m["answered"] = at if m["answered"] is None or at is None else max(m["answered"], at)
        answers = dict(m["answers"])
        key = str(e.get("answer_id") or "")
        got = dict(answers.get(key) or {"row": None, "type": None, "ended": False, "stop": None})
        if kind == "reply_part":
            got["row"], got["type"] = row, p.get("type")
        else:
            got["ended"], got["stop"] = True, p.get("stop")
        answers[key] = got
        m["answers"] = answers
        calls = list(m["calls"])
        ends = kind == "reply_end"
        i = _call_of(calls, e.get("read_id")) if ends else len(calls) - 1 if calls else None
        if i is not None and not (calls[i]["answered"] and (calls[i]["ended"] or not ends)):
            calls[i] = dict(calls[i], answered=True, ended=calls[i]["ended"] or ends)
            m["calls"] = _kept_calls(calls)
        if kind == "reply_end" and isinstance(row, int):
            m["answer_end"] = {"row": row, "stop": p.get("stop")}
        if kind == "reply_end" and p.get("stop") in OVER and m["turn"] and m["turn"].get("ended") is None:
            m["turn"] = dict(m["turn"], ended=at)
    elif kind == "call_failed":
        _failed(m, e.get("read_id"), p, at, row)
    elif kind == "session_file":
        m["followed"] = True
    elif kind == "recap":
        text = " ".join(str(p.get("text") or "").split())[:TEXT_CHARS]
        m["recap"] = text or None
    elif kind == "message_queued":
        if p.get("queued"):
            words = str(p.get("words") or p.get("text") or "")[:TEXT_CHARS]
            entry = {"words": words, "at": _time(p.get("at"))}
            if not any(_held_by(entry, w, when) for w, when in m["said_lately"]):   # not stored already: held
                m["queue"] = dict(list(dict(m["queue"], **{str(p["queued"]): entry}).items())[-QUEUE_KEPT:])
    elif kind in ("message_sent", "message_withdrawn"):
        if p.get("queued") is not None and str(p["queued"]) in m["queue"]:
            queue = dict(m["queue"])
            del queue[str(p["queued"])]
            m["queue"] = queue
        if kind == "message_sent" and not p.get("joins") and isinstance(p.get("at"), (int, float)):
            m["opened"] = max(m["opened"], float(p["at"]))
    elif kind == "asked":
        _asked(m, p, row)
    elif kind == "ask_settled":
        call = p.get("call")
        if call:
            if call in m["asks"]:
                asks = dict(m["asks"])
                del asks[call]
                m["asks"] = asks
            if call not in m["settled"]:
                m["settled"] = (m["settled"] + [call])[-SETTLED_KEPT:]
    elif kind == "turn_stopped":
        m["stop"] = {"how": p.get("how") or "over", "at": p.get("at"),
                     "error": _clip(p.get("error"), ERROR_CHARS) or None,
                     "status": p.get("status") if isinstance(p.get("status"), int) else None}
    elif kind in ("task_started", "task_ended", "task_activity"):
        _task(m, kind, p)
    elif kind == "chat_sent":
        text = str(p.get("text") or "").strip()
        if text and not text.startswith("/") and isinstance(p.get("at"), (int, float)):
            m["chat_at"] = max(m["chat_at"] or 0.0, float(p["at"]))
    elif kind == "answer_given":
        m["answer_at"] = max(m["answer_at"] or 0.0, _time(p.get("at")) or at or 0.0) or None
    elif kind == "terminal_input":
        m["typed"] = max(m["typed"] or 0.0, _time(p.get("at")) or at or 0.0) or None


def _kept_calls(calls: List[dict]) -> List[dict]:
    """The calls still to be read from: from the newest one through (answered whole, or carried back) on, CALLS_KEPT at
    most -- one before it can be neither the newest nor in a run of failures at it, and no word of it is to come."""
    through = max((i for i, c in enumerate(calls) if (c["ended"] or c.get("done")) and not c["failed"]), default=0)
    return calls[through:][-CALLS_KEPT:]


def _open(call: dict) -> bool:
    """Whether a call is still to hear of: no read named, neither failed nor answered whole, nor carried back."""
    return call["id"] is None and not call["failed"] and not call["ended"] and not call.get("done")


def _call_of(calls: List[dict], read_id) -> Optional[int]:
    """The call (its index) a read is of: the one it names -- or, its hook naming no read on its calls (as it does since
    it records a call as it comes in, before ag reads for it), the oldest still to hear of where the read fits among
    those named (ag reads a session's calls in order, and a read's id is above every earlier one's); an answer or a
    failure that names no read, the oldest still to hear of. None: none fits. A call whose answer a later call carried
    back is heard of no more (`_conversation`): a call ag never read leaves none waiting, to take another's read."""
    open_call = _open
    if read_id is None:
        return next((i for i, c in enumerate(calls) if open_call(c)), None)
    found = next((i for i, c in enumerate(calls) if c["id"] == read_id), None)
    if found is not None:
        return found
    below = max((i for i, c in enumerate(calls) if c["id"] is not None and c["id"] < read_id), default=-1)
    above = min((i for i, c in enumerate(calls) if c["id"] is not None and c["id"] > read_id), default=len(calls))
    found = next((i for i in range(below + 1, above) if open_call(calls[i])), None)
    if found is not None:
        calls[found] = dict(calls[found], id=read_id)
    return found


def _failed(m: Dict[str, Any], read_id, p: Dict[str, Any], at: Optional[float], row) -> None:
    """A call failed (`_call_of` finds which), at `at`."""
    m["failed"] = at if m["failed"] is None or at is None else max(m["failed"], at)
    calls = list(m["calls"])
    i = _call_of(calls, read_id)
    if i is None or calls[i]["failed"]:
        return
    calls[i] = dict(calls[i], failed=True, status=p.get("status"), error=_clip(p.get("error"), ERROR_CHARS) or "failed",
                    failed_at=at, failed_row=row)
    m["calls"] = _kept_calls(calls)


def _asked(m: Dict[str, Any], p: Dict[str, Any], row) -> None:
    call = p.get("call")
    if call and call in m["settled"]:
        return                                      # settled before its own fact was stored
    key = str(call) if call else f"row:{row}"
    kind = p.get("kind") or "question"
    if kind == "permission":
        text = p.get("said") or p.get("tool") or ""
        options: List[str] = []
    elif kind == "plan":
        text, options = p.get("plan") or "", []
    else:
        questions = [q for q in p.get("questions") or [] if isinstance(q, dict)]
        first = questions[0] if questions else {}
        text = first.get("question") or first.get("title") or ""
        options = [str(o.get("label") if isinstance(o, dict) else o) for o in first.get("options") or []
                   if isinstance(o, (dict, str))]
    before = m["asks"].get(key) or {}
    m["asks"] = dict(m["asks"], **{key: {
        "first": before.get("first", row), "row": row, "at": p.get("at"), "kind": kind, "async": bool(p.get("async")),
        "call": call, "text": _clip(text, ERROR_CHARS), "options": options[:20]}})


def _task(m: Dict[str, Any], kind: str, p: Dict[str, Any]) -> None:
    task = p.get("task")
    if not task:
        return
    task = str(task)
    tasks = m["tasks"]
    if kind == "task_started":
        output = m["outputs"].get(task) or p.get("output")      # as its first start said: a resumed agent's too
        if p.get("output") and task not in m["outputs"]:
            m["outputs"] = dict(list(dict(m["outputs"], **{task: p["output"]}).items())[-OUTPUTS_KEPT:])
        m["tasks"] = dict(tasks, **{task: {"kind": p.get("kind"), "label": p.get("label"), "started": p.get("at"),
                                           "output": output, "event": None, "event_at": None, "written": None}})
    elif task not in tasks:
        return
    elif kind == "task_ended":                      # an end from before it started (again) is not this run's
        started, ended = tasks[task]["started"], p.get("at")
        if started is None or ended is None or ended >= started:
            m["tasks"] = {k: v for k, v in tasks.items() if k != task}
    elif p.get("event"):
        m["tasks"] = dict(tasks, **{task: dict(tasks[task], event=_clip(p["event"], TEXT_CHARS), event_at=p.get("at"))})
    else:
        written = max(tasks[task]["written"] or 0, p.get("at") or 0) or None
        m["tasks"] = dict(tasks, **{task: dict(tasks[task], written=written)})


def _runtime(m: Dict[str, Any], kind: str, p: Dict[str, Any], at: Optional[float]) -> None:
    when = _time(p.get("at")) or at
    if kind == SESSION_DISCARDED:
        m["discarded"] = True
        return
    session = dict(m["session"] or {"status": "stopped", "kept": 0, "ended": 0, "since": None, "at": when,
                                    "made": when, "adopted": False, "error": None})
    m["discarded"] = False
    if kind == SESSION_MADE:
        session["made"], session["adopted"] = when, bool(p.get("adopted"))
    else:
        status = p.get("status") or session["status"]
        if status in WITH_PROCESS and session["status"] not in WITH_PROCESS:
            session["since"] = _time(p["since"]) if "since" in p else when   # a process of its own has it from now
            #                                                                    on (a row's: when that process started)
        elif status not in WITH_PROCESS:
            session["since"] = None
        session.update(status=status, at=when)
        for field_name, kept_as in (("kept", "kept"), ("ended", "ended"), ("last_error", "error")):
            if field_name in p:                     # (facts.py's carry them all; one without keeps what it was)
                session[kept_as] = p[field_name] or (None if field_name == "last_error" else 0)
    m["session"] = session


# ---- what the state says, at a time

def seen(state: Tracked, memory: Dict[str, Any], now: float, outside: Optional[Outside] = None) -> Tracked:
    """The state that `memory` makes at `now` (module doc), keeping `state`'s agent and version; `outside`: what a read
    sees of it outside the log (None: nothing)."""
    return _made(state, memory, _status(memory, now, outside))


def _made(state: Tracked, memory: Dict[str, Any], said: Dict[str, Any]) -> Tracked:
    m = memory
    turn = None
    if m["turn"]:
        t = m["turn"]
        turn = Turn(n=t.get("n", 0), began=t.get("began") or 0.0, ended=t.get("ended"), message=t.get("message") or "",
                    rows=(t.get("first") or 0, t.get("last") or 0), calls=t.get("calls", 0), stopped=said["stopped"])
    return Tracked(agent=state.agent, v=state.v, status=said["status"], turn=turn, asking=said["asking"],
                   failing=said["failing"], stopped=said["stopped"], queued=[q["words"] for q in said["held"]],
                   background=said["background"], recap=m["recap"], memory=memory, due=said["due"])


def step_all(state: Optional[ActorState], events: List[Dict[str, Any]]) -> Tracked:
    """The state after `events`, in order: as `step` on each, the state worked out once, after the last."""
    if not events:
        return state if isinstance(state, Tracked) else _tracked(state, {})
    memory = memory_of(state)
    for event in events:
        remember(memory, event)
    return worked_out(state, str(events[0].get("agent") or ""), memory)


def as_read(state: Optional[Tracked], agent: str, now: float, row: Optional[dict] = None,
            outside: Optional[Outside] = None) -> Tuple[Tracked, Why]:
    """The agent's state as a read at `now` finds it (module doc): `state` (None: nothing of it read) with the runtime's
    row of its session (`row`) given as the facts it is written as, and what is seen outside the log (`outside`); and
    what its status came of. Nothing given is changed."""
    old = state if state is not None else fresh(agent)
    memory = memory_of(old)
    for event in row_facts(row, memory, now) if row else ():
        _apply(memory, event)
    session = memory["session"]
    if row and session:                              # whether a process of the runtime's has it now, as its row says,
        process = bool(row.get("pid"))               # and when that started (None: not known);
        memory["session"] = dict(session, process=process, since=_time(row.get("since")) if process else None,
                                 terminal=bool(row.get("terminal")))   # and whether that is a terminal
    memory["now"] = max(memory["now"], now)
    said = _status(memory, now, outside)
    return _made(old, memory, said), said["why"]


def row_facts(row: dict, memory: Dict[str, Any], now: float) -> List[Dict[str, Any]]:
    """The runtime's row of a session (sessions.py's: its status, kept, ended, last_error, since; the messages sent from
    Chat, `sent`; the last answer typed from the page, `answer`; when keys were last typed into its terminal, `typed`)
    as the facts and actions the runtime writes of it -- those the state (`memory`) has not had yet. A session's state
    not as its row has it is given at `now`, its process's start at the row's `since`."""
    out: List[Dict[str, Any]] = []
    session = memory.get("session")
    made = _seconds(row.get("created_at"))
    if session is None:
        out.append({"type": SESSION_MADE, "payload": {"at": made or now, "harness": row.get("harness"), "adopted": False}})
    status = row.get("status") or (session or {}).get("status") or "stopped"   # (a row that says none: as it was)
    if session is None or (session["status"], session["kept"] or 0, session["ended"] or 0) \
            != (status, row.get("kept") or 0, row.get("ended") or 0) \
            or (session["error"] or None) != (row.get("last_error") or None):
        out.append({"type": SESSION_STATE, "payload": {
            "at": now, "since": row.get("since"), "status": status, "kept": row.get("kept") or 0,
            "ended": row.get("ended") or 0, "last_error": row.get("last_error")}})
    for sent in row.get("sent") or []:
        if isinstance(sent, dict) and isinstance(sent.get("at"), (int, float)) and sent["at"] > (memory["chat_at"] or 0):
            out.append({"type": "chat_sent", "payload": {"at": sent["at"], "text": sent.get("text"), "cid": sent.get("cid")}})
    answer = row.get("answer") if isinstance(row.get("answer"), dict) else None
    if answer and isinstance(answer.get("at"), (int, float)):
        out.append({"type": "answer_given", "payload": {"at": answer["at"], "call": answer.get("call")}})
        if answer.get("closed") and answer.get("call"):            # a permission answered here, its dialog seen closed
            out.append({"type": "ask_settled", "payload": {"call": answer["call"], "how": "answered", "by": "dashboard"}})
    if isinstance(row.get("typed"), (int, float)):
        out.append({"type": "terminal_input", "payload": {"at": row["typed"]}})
    return out


def over(m: Dict[str, Any]) -> bool:
    """Whether its turn is over, as what the model last answered says -- else the conversation's newest event (data.py's
    `turn_over`)."""
    pending = [a for a in m["answers"].values() if a["row"] is not None and (a["ended"] or m["turned"] <= a["row"])]
    if pending:                                     # (an answer that broke off as it streamed, a turn's call since: none)
        last = max(pending, key=lambda a: a["row"])
        why = last["stop"] if last["ended"] else STREAMING
        return False if why in GOES_ON else True if why in OVER else last["type"] == "agent_message"
    end = m["answer_end"]                           # an answer that ended after its newest call and after anything of
    if end and end["row"] >= m["call_row"] and end["row"] >= m["said_row_any"]:   # the user's or a tool's: as its stop
        return end["stop"] in OVER or end["stop"] not in GOES_ON                    # says, its reasoning stored before
    return m["conversation"] is None or m["conversation"] == "agent_message"      # its words no turn again


def last(m: Dict[str, Any]) -> Optional[float]:
    """Its latest activity: its newest call or answer; its newest event where it has neither (data.py's `last`)."""
    return max(m["last_read"] or 0, m["answered"] or 0) or (None if m["reads"] else m["last_event"])


def said(text) -> str:
    """A message's words, as two are compared: its spaces as one, and a command run with `!` as the harness gives it
    ("!ls" the same as "! ls"; data.py's `_said`)."""
    return " ".join(re.sub(r"^!\s*", "! ", str(text or "").strip()).split())[:TEXT_CHARS]


def _held_by(entry, words: str, at: Optional[float]) -> bool:
    """Whether a message stored at `at` (its words `words`, as `said` has them) is the held one `entry`: the same words,
    stored no earlier than SENT_BEFORE before it was queued."""
    return isinstance(entry, dict) and said(entry.get("words")) == words and entry.get("at") is not None \
        and at is not None and at >= entry["at"] - SENT_BEFORE


def held(m: Dict[str, Any]) -> List[dict]:
    """The messages its harness holds for its turn's end, and will send then ({words, at}): queued, neither sent nor
    taken out, not stored since -- nor queued before its session's process ended, where its harness's queue lives in
    its process (`queue_ends_with_process`: never sent, by that process or one after it)."""
    queue = [q if isinstance(q, dict) else {"words": str(q), "at": None} for q in m["queue"].values()]
    h = harness_kit.get(m["harness"] or harness_kit.DEFAULT)
    ended = (m["session"] or {}).get("ended") or 0.0
    if h is not None and h.queue_ends_with_process and ended:
        queue = [q for q in queue if not (q["at"] is not None and q["at"] < ended)]
    return queue


def heard(m: Dict[str, Any]) -> Optional[float]:
    """When anything was last heard of its turn: its latest activity, a call's failure -- ag reads a call when it comes
    to it, which can be minutes after the call came in, and a failure follows that read -- or its newest message."""
    return max(last(m) or 0, m["failed"] or 0, m["said_at"] or 0) or None


def began(m: Dict[str, Any]) -> Optional[float]:
    """When its newest call began, as far as ag saw: its newest call, else event, or the newest message stored."""
    read = m["last_read"] if m["reads"] else m["last_event"]
    return max(read or 0, m["said_at"] or 0) or None


def failing(m: Dict[str, Any]) -> Optional[dict]:
    """Its calls failing now (data.py's `failing`): the run of failed calls at its newest -- or at the one before, a try
    under way since at the same event. {at, first, attempts, status, error, retrying}; None if they are not."""
    calls = list(reversed(m["calls"]))
    if not calls:
        return None
    retrying = not calls[0]["failed"]
    if retrying:
        if calls[0]["answered"] or len(calls) < 2 or not calls[1]["failed"] or calls[1]["event"] != calls[0]["event"] \
                or calls[1]["status"] == HUNG_UP:
            return None
        calls = calls[1:]
    run = []
    for c in calls:
        if not c["failed"] or c["status"] == HUNG_UP or c["event"] != calls[0]["event"]:
            break
        run.append(c)
    if not run:
        return None
    return {"at": run[0]["failed_at"] or run[0]["at"], "first": run[-1]["failed_at"] or run[-1]["at"],
            "attempts": len(run), "status": run[0]["status"], "error": run[0]["error"], "retrying": retrying}


def give_up_after(failure: dict, followed: bool) -> float:
    return GIVE_UP_LONG if followed and failure["status"] is not None else GIVE_UP_SECONDS


def hung_up(m: Dict[str, Any]) -> Optional[float]:
    """When its newest call was hung up on (Esc) before its answer was through -- unless the user's message was stored
    since (a new call's: the harness hung up to send it); None if it was not."""
    newest = m["calls"][-1] if m["calls"] else None
    if not (newest and newest["failed"] and newest["status"] == HUNG_UP):
        return None
    if m["said_row"] > (newest["failed_row"] or 0):
        return None
    return newest["failed_at"] or newest["at"]


def _moved_on(m: Dict[str, Any], ask: dict) -> bool:
    return ask.get("at") is not None and ask["at"] < m["opened"]


def asking(m: Dict[str, Any], running: bool) -> Optional[dict]:
    """What it waits on the user for (data.py's `_asking`): a RUNNING turn's ask not settled, the newest -- else a
    question it asked as its turn goes on, the oldest; an IDLE one's plan offered, the oldest."""
    open_asks = [a for a in m["asks"].values() if not _moved_on(m, a)]
    if running:
        waits = [a for a in open_asks if a["call"] and not a["async"] and not str(a["call"]).startswith("plan:")]
        if waits:
            return dict(max(waits, key=lambda a: a["row"] or 0), wait=True)
        questions = [a for a in open_asks if a["kind"] == "question" and a["async"]]
        return dict(min(questions, key=lambda a: a["first"] or 0), wait=False) if questions else None
    plans = [a for a in open_asks if a["kind"] == "plan"]
    return dict(min(plans, key=lambda a: a["first"] or 0), wait=True, kind="plan", offer=True) if plans else None


def _status(m: Dict[str, Any], now: float, outside: Optional[Outside] = None) -> Dict[str, Any]:
    seen_now = outside or Outside()
    out: Dict[str, Any] = {"stopped": None, "asking": None, "failing": None, "background": [], "due": None}
    why = Why()
    due: List[float] = []
    waiting = held(m)
    turn_over = over(m) and not waiting             # its harness goes on with a message held for the turn's end
    activity = heard(m)
    # 1. the turn
    if seen_now.alive is False:
        status = StatusCode.CLOSED                  # the process that made its calls, or held it, is gone
    elif turn_over:
        status = StatusCode.IDLE
    elif seen_now.alive is True:
        status = StatusCode.RUNNING                 # its process runs: no time limit
    elif activity is None or now - activity > STALE_SECONDS:
        status = StatusCode.IDLE                    # left unfinished this long: over
    else:
        status = StatusCode.RUNNING
        due.append(activity + STALE_SECONDS + LATER)
    # 2. how a running turn stopped
    h = harness_kit.get(m["harness"] or harness_kit.DEFAULT)
    cut = hung_up(m) if status == StatusCode.RUNNING else None
    if cut is not None:
        status, turn_over = StatusCode.IDLE, True
    trouble = failing(m) if status == StatusCode.RUNNING else None
    stop = m["stop"] if (status == StatusCode.RUNNING or cut is not None) else None
    if stop and (stop["at"] is None or stop["at"] < (began(m) or 0)):
        stop = None                                 # the turn before's
    if stop and stop["how"] == "over" and not (h and h.record_ends_turns):
        stop = None                                 # its calls say when a turn is over
    stopped = None
    if stop and stop["how"] == "error":
        status, stopped, turn_over = StatusCode.ERROR, "error", True
    elif stop:
        status, trouble, turn_over = StatusCode.IDLE, None, True
        stopped = "esc" if stop["how"] == "interrupted" else None
    elif trouble and not trouble["retrying"]:
        after = give_up_after(trouble, m["followed"])
        if now - (trouble["at"] or now) > after:
            status, turn_over = StatusCode.ERROR, True   # no try since: given up
        else:
            due.append((trouble["at"] or now) + after + LATER)
    if cut is not None and stopped is None:
        stopped = "esc"
    # 3. what it asks
    ask = asking(m, status == StatusCode.RUNNING) if status in (StatusCode.RUNNING, StatusCode.IDLE) else None
    offer = None
    if ask and str(ask.get("call") or "").startswith("plan:"):
        offer, ask = ask, None                      # its plan proposed: asked where its terminal is the runtime's
    if ask:
        why.ask = ask
        if ask["wait"]:
            status = StatusCode.ASKING
    dialog = seen_now.dialog
    if dialog and status == StatusCode.RUNNING and not why.ask:
        why.ask, status = dict(dialog, wait=True, dialog=True), StatusCode.ASKING   # a dialog no hook reported
    # 4. the runtime's session
    session = m["session"]
    process = bool(session and session.get("process", session["status"] in WITH_PROCESS))
    if session:
        if offer and _terminal(session) and status == StatusCode.IDLE \
                and (session["since"] or 0) <= (offer.get("at") or 0) and not (m["typed"] and m["typed"] >= (offer.get("at") or 0)):
            why.ask, status = offer, StatusCode.ASKING
        sent = _sent_pending(m, session, now) if status != StatusCode.ASKING else None
        if session["status"] == "starting":
            status = StatusCode.STARTING
        elif session["status"] == "running" or seen_now.queued:
            status = StatusCode.RUNNING             # a headless turn, or messages wait in the runtime's queue for it
        elif sent is not None:
            status = StatusCode.RUNNING             # its terminal has a message from Chat its harness has not had
            due.append(sent + UNSEEN_SECONDS)
        elif status == StatusCode.CLOSED and session["kept"] and (last(m) or 0) <= session["kept"]:
            status = StatusCode.IDLE                # its process ended by the runtime's own end, kept: not closed
        elif session["ended"] and not session["kept"] and not process and seen_now.alive is not True \
                and (last(m) or 0) <= session["ended"]:
            status = StatusCode.CLOSED              # its process gone, seen ending, not used since
        elif status == StatusCode.RUNNING and session["ended"] and process \
                and max(last(m) or 0, m["said_at"] or 0) <= session["ended"] \
                and not (seen_now.alive and (seen_now.since or 0) < session["ended"]):
            status, stopped, turn_over = StatusCode.STOPPED, "closed", True   # its process ended mid-turn; a new one
            #                                                                    has had nothing (one open elsewhere
            #                                                                    since before may go on)
        elif status == StatusCode.IDLE and session["status"] == "failed" and (last(m) or 0) <= (session["at"] or 0):
            status = StatusCode.FAILED
    if dialog and dialog.get("menu") and not why.ask:
        why.ask, status = dict(dialog, wait=True, dialog=True), StatusCode.ASKING   # a menu as it starts: nothing goes
        #                                                                            on until it is answered
    # 5. background tasks
    tasks = _background(m, session, process, seen_now, status, now, due)
    out["background"] = [Task(id=k, text=str(t.get("label") or t.get("kind") or "")) for k, t in tasks]
    if tasks and status == StatusCode.IDLE:
        status = StatusCode.BACKGROUND
    if status == StatusCode.IDLE and stopped == "esc":
        status = StatusCode.STOPPED
    if trouble and status not in (StatusCode.ERROR, StatusCode.IDLE, StatusCode.STOPPED, StatusCode.CLOSED):
        out["failing"] = Failing(error=str(trouble["error"] or ""))
    elif status == StatusCode.ERROR:
        out["failing"] = Failing(error=str((stop or {}).get("error") or (trouble or {}).get("error") or ""))
    out["status"], out["stopped"] = status, stopped
    if why.ask:
        a = why.ask
        kind = (AskKind.MENU.value if a.get("menu") else AskKind.PERMISSION.value) if a.get("dialog") else \
            a.get("kind") if a.get("kind") in {k.value for k in AskKind} else AskKind.QUESTION.value
        options = [o if isinstance(o, str) else str(o.get("label") if isinstance(o, dict) else o)
                   for o in a.get("options") or []]
        out["asking"] = Ask(id=str(a.get("call") or a.get("id") or ""), kind=AskKind(kind),
                            text=a.get("text") or a.get("said") or a.get("title") or "",
                            options=[Option(id=str(i), label=label) for i, label in enumerate(options)])
    future = [d for d in due if d > now]
    out["due"] = min(future) if future else None
    out["held"] = waiting
    why.turn_over, why.cut, why.stop, why.trouble, why.tasks = turn_over, cut, stop, trouble, tasks
    out["why"] = why
    return out


def _terminal(session: dict) -> bool:
    """Whether the runtime runs the session in a terminal: as its row says at a read, else as its facts do."""
    return bool(session.get("terminal", session["status"] == "terminal"))


def _sent_pending(m: Dict[str, Any], session: dict, now: float) -> Optional[float]:
    """When the clock for a message sent from Chat to its terminal, not had by its harness, started (data.py's
    `_sent_pending`): sent after its latest activity, less than UNSEEN_SECONDS ago (or before its last answer typed
    from the page); None: none such."""
    if not _terminal(session) or not m["chat_at"] or m["chat_at"] <= (last(m) or 0):
        return None
    since = max(m["chat_at"], m["answer_at"] or 0)
    return since if now - since < UNSEEN_SECONDS else None


def _background(m: Dict[str, Any], session: Optional[dict], process: bool, seen_now: Outside, status: StatusCode,
                now: float, due: List[float]) -> List[tuple]:
    """Its background tasks that still run, each with `active` (its last sign of life): none once it is closed or put
    away; those the process it has now started (the runtime's, else the one seen outside the log); where no process is
    known to have it, those with a sign of life lately."""
    if status == StatusCode.CLOSED or (session and session["kept"] and not process):
        return []
    since = session["since"] if process else seen_now.since
    known = process or seen_now.alive is True
    out = []
    for key, t in m["tasks"].items():
        if since and t["started"] and t["started"] < since:
            continue                                # an earlier process's
        active = max((x for x in (t["started"], t["event_at"], t["written"]) if x), default=None)
        if not known:
            if active is None or now - active > STALE_SECONDS:
                continue
            due.append(active + STALE_SECONDS + LATER)
        out.append((key, dict(t, active=active)))
    return out


def _seconds(value) -> Optional[float]:
    """Seconds since the epoch, from a number or an ISO time (a row's `created_at`); None if neither."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and value:
        try:
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()
    return None


def _time(value) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _clip(value, chars: int) -> str:
    text = value if isinstance(value, str) else "" if value is None else str(value)
    return text if len(text) <= chars else text[:chars] + "…"
