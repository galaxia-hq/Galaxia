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
worked out from that memory at `now`, the latest time it was told (an event's or a tick's), by the rules of data.py's
module doc, in its order:

  1. the turn: over when the answer the hook recorded last says so (its stop: GOES_ON, OVER, else whether it is an
     agent message), else when the conversation's newest event is the agent's message; a turn not over with nothing
     for STALE_SECONDS counts as over (no process is asked: the runtime's facts say only of the processes it runs) --
     IDLE, else RUNNING;
  2. a RUNNING turn's newest call hung up on (Esc, HUNG_UP) with no message since: STOPPED ("esc"); the harness's
     record saying the turn stopped since its newest call or message -- on an error: ERROR; interrupted: STOPPED; over
     (a harness whose record ends turns): IDLE; its calls failing with no try for GIVE_UP_SECONDS (GIVE_UP_LONG where
     an error was answered and the record is followed): ERROR;
  3. what it asks that is not answered, dismissed or moved on from: a RUNNING turn waiting on it is ASKING (a question
     asked as the turn goes on leaves it RUNNING); an IDLE one's plan offered, where its terminal is the runtime's and
     nothing was typed there since: ASKING;
  4. the runtime's session, where it has one: starting -- STARTING; a headless turn -- RUNNING; a message sent from
     Chat its harness has not had for UNSEEN_SECONDS -- RUNNING; closed (ended, not kept, no process, nothing since)
     -- CLOSED; its process ended in the middle of the turn, a new one running since with nothing -- STOPPED
     ("closed"); failed, nothing since -- FAILED;
  5. an IDLE agent whose background tasks still run -- those started by the process it has, and, where no process
     of the runtime's has it, with a sign of life in STALE_SECONDS -- is BACKGROUND.

`due` (Tracked's) is the next time the clock alone changes what it says: when to tick it. Statuses that depend on the
person (Finished, Saved) are the application's, not here.
"""

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import harness_kit

from agent_layer.api.types import ActorState, Ask, AskKind, Failing, Option, StatusCode, Task, Turn
from agent_layer.log.data import (APP_RECORDS, GIVE_UP_LONG, GIVE_UP_SECONDS, GOES_ON, HUNG_UP, OVER, RECORDS,
                                  STALE_SECONDS, STREAMING, TOLD, UNSEEN_SECONDS)

TICK = "tick"
#: The runtime's facts (agent_layer/runtime/facts.py), which say what it did to a session, never what the agent says.
SESSION_MADE, SESSION_STATE, SESSION_DISCARDED = "session_made", "session_state", "session_discarded"
RUNTIME = (SESSION_MADE, SESSION_STATE, SESSION_DISCARDED)
#: Records: everything but the agent's conversation and what it is told.
NOT_CONVERSATION = frozenset(RECORDS + APP_RECORDS + RUNTIME)
#: The runtime's session states in which a process of its own has the session (facts.py's `status`).
WITH_PROCESS = ("starting", "running", "idle", "terminal")
CALLS_KEPT = 50                  # the most calls remembered (data.py's FAILED_READS)
SETTLED_KEPT = 500               # how many settled asks are remembered (an ask settled before its own fact is stored)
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
        "tasks": {},             # its background tasks not ended: {task: {kind, label, started, event_at, written}}
        "queue": {},             # the messages its harness holds for its turn's end: {key: words}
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
    memory = dict(old.memory)
    if event.get("type") != TICK:
        _apply(memory, event)
    at = event.get("at")
    if isinstance(at, (int, float)):
        memory["now"] = max(memory["now"], float(at))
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
    if kind == "user_message" and not e.get("hand_back"):
        if turn is None or turn.get("ended") is not None or over(m) or hung_up(m) is not None \
                or (m["stop"] and (m["stop"]["at"] or 0) >= (turn.get("began") or 0)):
            turn = {"n": (turn or {}).get("n", 0) + 1, "began": at, "ended": None,
                    "message": " ".join(str(e.get("text") or "").split())[:TEXT_CHARS], "first": row, "last": row,
                    "calls": 0}
        m["said_at"], m["said_row"] = at, row if isinstance(row, int) else m["said_row"]
    m["conversation"], m["answers"], m["turned"] = kind, {}, 0
    if any(_open(c) for c in m["calls"][:-1]):        # stored by the newest call: those before it are through
        m["calls"] = _kept_calls([dict(c, done=True) if _open(c) else c for c in m["calls"][:-1]] + m["calls"][-1:])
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
                m["turned"] = row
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
            m["queue"] = dict(list(dict(m["queue"], **{str(p["queued"]): words}).items())[-QUEUE_KEPT:])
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
        m["answer_at"] = _time(p.get("at")) or at
    elif kind == "terminal_input":
        m["typed"] = _time(p.get("at")) or at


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
        m["tasks"] = dict(tasks, **{task: {"kind": p.get("kind"), "label": p.get("label"), "started": p.get("at"),
                                           "event_at": None, "written": None}})
    elif task not in tasks:
        return
    elif kind == "task_ended":                      # an end from before it started (again) is not this run's
        started, ended = tasks[task]["started"], p.get("at")
        if started is None or ended is None or ended >= started:
            m["tasks"] = {k: v for k, v in tasks.items() if k != task}
    elif p.get("event"):
        m["tasks"] = dict(tasks, **{task: dict(tasks[task], event_at=p.get("at"))})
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
            session["since"] = when                 # a process of its own has it from now on
        elif status not in WITH_PROCESS:
            session["since"] = None
        session.update(status=status, at=when)
        for field_name, kept_as in (("kept", "kept"), ("ended", "ended"), ("last_error", "error")):
            if field_name in p:                     # (facts.py's carry them all; one without keeps what it was)
                session[kept_as] = p[field_name] or (None if field_name == "last_error" else 0)
    m["session"] = session


# ---- what the state says, at a time

def seen(state: Tracked, memory: Dict[str, Any], now: float) -> Tracked:
    """The state that `memory` makes at `now` (module doc), keeping `state`'s agent and version."""
    said = _status(memory, now)
    m = memory
    turn = None
    if m["turn"]:
        t = m["turn"]
        turn = Turn(n=t.get("n", 0), began=t.get("began") or 0.0, ended=t.get("ended"), message=t.get("message") or "",
                    rows=(t.get("first") or 0, t.get("last") or 0), calls=t.get("calls", 0), stopped=said["stopped"])
    return Tracked(agent=state.agent, v=state.v, status=said["status"], turn=turn, asking=said["asking"],
                   failing=said["failing"], stopped=said["stopped"], queued=list(m["queue"].values()),
                   background=said["background"], recap=m["recap"], memory=memory, due=said["due"])


def over(m: Dict[str, Any]) -> bool:
    """Whether its turn is over, as what the model last answered says -- else the conversation's newest event (data.py's
    `turn_over`)."""
    pending = [a for a in m["answers"].values() if a["row"] is not None and (a["ended"] or m["turned"] <= a["row"])]
    if pending:                                     # (an answer that broke off as it streamed, a turn's call since: none)
        last = max(pending, key=lambda a: a["row"])
        why = last["stop"] if last["ended"] else STREAMING
        return False if why in GOES_ON else True if why in OVER else last["type"] == "agent_message"
    return m["conversation"] is None or m["conversation"] == "agent_message"


def last(m: Dict[str, Any]) -> Optional[float]:
    """Its latest activity: its newest call or answer; its newest event where it has neither (data.py's `last`)."""
    return max(m["last_read"] or 0, m["answered"] or 0) or (None if m["reads"] else m["last_event"])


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


def _status(m: Dict[str, Any], now: float) -> Dict[str, Any]:
    out: Dict[str, Any] = {"stopped": None, "asking": None, "failing": None, "background": [], "due": None}
    due: List[float] = []
    turn_over = over(m)
    activity = heard(m)
    # 1. the turn
    if turn_over:
        status = StatusCode.IDLE
    elif activity is None or now - activity > STALE_SECONDS:
        status = StatusCode.IDLE                    # left unfinished this long: over
    else:
        status = StatusCode.RUNNING
        due.append(activity + STALE_SECONDS + LATER)
    # 2. how a running turn stopped
    h = harness_kit.get(m["harness"] or harness_kit.DEFAULT)
    cut = hung_up(m) if status == StatusCode.RUNNING else None
    if cut is not None:
        status = StatusCode.IDLE
    trouble = failing(m) if status == StatusCode.RUNNING else None
    stop = m["stop"] if (status == StatusCode.RUNNING or cut is not None) else None
    if stop and (stop["at"] is None or stop["at"] < (began(m) or 0)):
        stop = None                                 # the turn before's
    if stop and stop["how"] == "over" and not (h and h.record_ends_turns):
        stop = None                                 # its calls say when a turn is over
    stopped = None
    if stop and stop["how"] == "error":
        status, stopped = StatusCode.ERROR, "error"
    elif stop:
        status, trouble = StatusCode.IDLE, None
        stopped = "esc" if stop["how"] == "interrupted" else None
    elif trouble and not trouble["retrying"]:
        after = give_up_after(trouble, m["followed"])
        if now - (trouble["at"] or now) > after:
            status = StatusCode.ERROR               # no try since: given up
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
        out["asking"] = ask
        if ask["wait"]:
            status = StatusCode.ASKING
    # 4. the runtime's session
    session = m["session"]
    process = bool(session and session["status"] in WITH_PROCESS)
    if session:
        if offer and session["status"] == "terminal" and status == StatusCode.IDLE \
                and (session["since"] or 0) <= (offer.get("at") or 0) and not (m["typed"] and m["typed"] >= (offer.get("at") or 0)):
            out["asking"], status = offer, StatusCode.ASKING
        sent = _sent_pending(m, session, now) if status != StatusCode.ASKING else None
        if session["status"] == "starting":
            status = StatusCode.STARTING
        elif session["status"] == "running":
            status = StatusCode.RUNNING
        elif sent is not None:
            status = StatusCode.RUNNING             # its terminal has a message from Chat its harness has not had
            due.append(sent + UNSEEN_SECONDS)
        elif session["ended"] and not session["kept"] and not process and (last(m) or 0) <= session["ended"]:
            status = StatusCode.CLOSED              # its process gone, seen ending, not used since
        elif status == StatusCode.RUNNING and session["ended"] and process \
                and max(last(m) or 0, m["said_at"] or 0) <= session["ended"]:
            status, stopped = StatusCode.STOPPED, "closed"   # its process ended mid-turn; a new one has had nothing
        elif status == StatusCode.IDLE and session["status"] == "failed" and (last(m) or 0) <= (session["at"] or 0):
            status = StatusCode.FAILED
    # 5. background tasks
    tasks = _background(m, session, process, status, now, due)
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
    if out["asking"]:
        a = out["asking"]
        kind = a["kind"] if a["kind"] in {k.value for k in AskKind} else AskKind.QUESTION.value
        out["asking"] = Ask(id=str(a["call"] or ""), kind=AskKind(kind), text=a["text"] or "",
                            options=[Option(id=str(i), label=label) for i, label in enumerate(a.get("options") or [])])
    future = [d for d in due if d > now]
    out["due"] = min(future) if future else None
    return out


def _sent_pending(m: Dict[str, Any], session: dict, now: float) -> Optional[float]:
    """When the clock for a message sent from Chat to its terminal, not had by its harness, started (data.py's
    `_sent_pending`): sent after its latest activity, less than UNSEEN_SECONDS ago (or before its last answer typed
    from the page); None: none such."""
    if session["status"] != "terminal" or not m["chat_at"] or m["chat_at"] <= (last(m) or 0):
        return None
    since = max(m["chat_at"], m["answer_at"] or 0)
    return since if now - since < UNSEEN_SECONDS else None


def _background(m: Dict[str, Any], session: Optional[dict], process: bool, status: StatusCode, now: float,
                due: List[float]) -> List[tuple]:
    """Its background tasks that still run (data.py's `_settle_background`): none once it is closed or put away; those
    the process it has now started; where no process of the runtime's has it, those with a sign of life lately."""
    if status == StatusCode.CLOSED or (session and session["kept"] and not process):
        return []
    since = session["since"] if process else None
    out = []
    for key, t in m["tasks"].items():
        if since and t["started"] and t["started"] < since:
            continue                                # an earlier process's
        active = max((x for x in (t["started"], t["event_at"], t["written"]) if x), default=None)
        if not process:
            if active is None or now - active > STALE_SECONDS:
                continue
            due.append(active + STALE_SECONDS + LATER)
        out.append((key, t))
    return out


def _time(value) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _clip(value, chars: int) -> str:
    text = value if isinstance(value, str) else "" if value is None else str(value)
    return text if len(text) <= chars else text[:chars] + "…"
