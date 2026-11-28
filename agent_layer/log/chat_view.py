"""Chat's view of an actor's conversation (CHAT_VIEW.md): what Chat draws, made from one read of the gatherer at one
moment, so its parts never disagree.

    view(conn, channel, session=None, now=None) -> {
      turns:      files.py's turns, each with `began` (when its message was sent) and `cid` (the send from Chat it is,
                  if one is: `send_id`), and each message written while it ran (`more`) with its `cid` too
      opening:    a turn sent and not stored yet -- {text, cid, began, seen} (`seen`: the harness's record has it) --
                  or None
      current:    {state, turn, doing, failing, asking}: the latest turn's state -- opening, working, asking, done,
                  stopped (`stopped`: how) or idle (no turn) -- and `turn` its n ("opening" for the opening)
      waiting:    what waits for the agent's next step: [{text, cid, how}] -- "queued" in the harness, held for its
                  turn's end; "chat", sent from Chat while it worked, not yet in its record; "dashboard", in the
                  dashboard's own queue for its terminal
      taken_back: the message Esc took back before any of its answer came (data.py's `taken_back`), {text, cid, at}
      version:    what changed it: the same version, the same view
      turns_from, turns_count: which of the turns `turns` are -- the latest files.WINDOW, unless asked for others
    }

The latest turn's state is the agent's status, as agent_layer/state has it (`_state`: the reducer over the channel's
events read here, with the session's row and what is seen of its process and terminal -- the same status the home
lists): at work while its turn runs -- its harness holding a message for the turn's end goes on with it; stopped when
Esc or an error stopped it, or its session's process ended while it ran; asking while it waits on the user -- and,
before all but a stop, while its terminal shows a menu as it starts (an update its harness offers, a folder to trust),
which holds back the message it was started with; else done. Chat's own: a turn sent and not stored yet is opening,
one its terminal stopped before the harness recorded it stopped (`_stop_on`), and a turn whose message Esc took back
is gone -- the turn before it done.

A send from Chat is linked to the message it became once, in order (`_links`): the stored message of its words after
it -- or, a message taken back (Esc) and sent again, the send after the take-back, ag restoring the old row at its old
time. Its id is the send's (`send_id`) until sends carry one of their own (CHAT_VIEW.md, step 3).
"""

import array
import collections
import copy
import functools
import threading
import time
from typing import Dict, List, Optional, Tuple

import harness_kit

from agent_layer.log import data, files, tail
from agent_layer.state import follow
from agent_layer.state import step as reducer
from home_kit import store

OPENING, WORKING, ASKING, DONE, STOPPED, IDLE = "opening", "working", "asking", "done", "stopped", "idle"
#: A send from Chat the harness has not had for this long: said so (its terminal may be asking something first).
UNSEEN_SECONDS = reducer.UNSEEN_SECONDS
#: How much later than the message it became a send may say it was sent (seconds): none, as the dashboard keeps a send
#: before it types it (sessions.py's `send`); a gatherer's sends from before that were kept once typed, ~0.2 s after.
#: Small: the same words sent again soon after are another send.
SENT_BEFORE = 1.0
#: How far back the record's sends and queue are read.
RECORD_READ = 200


def send_id(at: float) -> str:
    """The id of a send from Chat (its `chat_sent`), until sends carry their own: when it was sent."""
    return f"chat:{at:.6f}"


@functools.lru_cache(maxsize=8192)
def _said(text: Optional[str]) -> str:
    """A message's words as they are matched (data.py's `_said`): each message is matched with every send and record
    of its words, so a long conversation's are worked out once each."""
    return data._said(text)


def _sends(conn, channel: str, session: Optional[dict]) -> List[dict]:
    """The messages sent from Chat, oldest first: [{cid, text, at}] -- as the gatherer keeps them (`chat_sent`), and as
    the dashboard has them in memory from the moment each came, before it typed it (the session's `sent`), one by its
    id. Not "/" commands, which the harness runs itself."""
    out: Dict[str, dict] = {}
    for _, f in data._facts(conn, channel, ("chat_sent",), RECORD_READ):
        if isinstance(f.get("at"), (int, float)) and f.get("text") and not str(f["text"]).startswith("/"):
            cid = f.get("cid") or send_id(f["at"])
            out[cid] = {"cid": cid, "text": f["text"], "at": float(f["at"])}
    for s in (session or {}).get("sent") or []:
        if s.get("cid") and s["cid"] not in out and s.get("text") and isinstance(s.get("at"), (int, float)):
            out[s["cid"]] = {"cid": s["cid"], "text": s["text"], "at": float(s["at"])}
    return sorted(out.values(), key=lambda s: s["at"])


def _record(conn, channel: str) -> Tuple[List[dict], List[dict]]:
    """What the harness's record says of the user's messages: (sent as a turn's first message -- [{text, sent}] --,
    queued and not yet sent nor taken out -- [{text, queued}]), each in the user's words: not as the harness keeps a
    long one, in the tags of what was pasted, which the messages Chat shows and the sends from it are without."""
    prompts, pending = [], {}
    for t, f in data._facts(conn, channel, ("message_queued", "message_sent", "message_withdrawn"), RECORD_READ):
        q = f.get("queued")
        if t == "message_queued" and q:
            pending[q] = {"text": f.get("words") or f.get("text") or "", "queued": f.get("at")}
        elif t in ("message_sent", "message_withdrawn"):
            pending.pop(q, None)
            if t == "message_sent" and f.get("how") == "prompt" and isinstance(f.get("at"), (int, float)):
                prompts.append({"text": f.get("words") or f.get("text") or "", "sent": float(f["at"])})
    return prompts, list(pending.values())


def _hang_ups(conn, channel: str) -> List[dict]:
    """The calls of the channel hung up on (Esc), oldest first: [{read, row, reached, withdrawn, at, until}] -- the read's
    newest row (its user's message, for a call that opened a turn), what of the answer had reached the harness and
    whether the hook had what the call stored withdrawn (the hook's `call_failed`: "text", "tool", "nothing"; True or
    False; None from a hook before it said), when the hook stored it, and when ag read the channel's next call (inf:
    none yet)."""
    if "p_read_id" not in data._columns(conn, "events") or data.CHANNEL not in data._columns(conn, "_reads"):
        return []
    out = []
    for read, row_id, at, raw in _failed_calls(conn, channel):
        until = conn.execute(f"SELECT min(n.read_at) FROM _reads n WHERE ifnull(n.{data.CHANNEL}, '') = ? "
                             f"AND n.read_id > ?", (channel, read)).fetchone()[0]
        got = data._json(raw) or {}
        if got.get("status") == data.HUNG_UP:
            out.append({"read": read, "row": row_id, "reached": got.get("reached"), "withdrawn": got.get("withdrawn"),
                        "at": data._seconds(at) or 0.0, "until": data._seconds(until) or float("inf")})
    return out


_FAILED: Dict[tuple, tuple] = {}     # (database, channel) -> (its newest row read, the channel's call_failed rows)
_FAILED_LOCK = threading.Lock()


def _failed_calls(conn, channel: str) -> tuple:
    """The channel's calls that failed, as the hook stored them (`call_failed`), oldest first: ((read, its newest row,
    stored at, payload), ...). Kept (by the database's file), and read on from the newest row the last read saw, by
    the rows' own order -- the channel's index read whole, every one of its events, else."""
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    with _FAILED_LOCK:
        held = _FAILED.get((path, channel)) if path else None
    near = held is not None and held[0] <= top and top - held[0] <= NEAR_ROWS
    where = (f"e.row_id > ? AND ifnull(+e.{data.CHANNEL}, '') = ?", (held[0], channel)) if near else \
        (f"ifnull(e.{data.CHANNEL}, '') = ?", (channel,))
    rows = tuple(conn.execute(
        f"SELECT e.p_read_id, r.row_id, e.inserted_at, e.payload_json, e.row_id FROM events e JOIN event_types t ON "
        f"t.event_type_id = +e.event_type_id JOIN _reads r ON r.read_id = e.p_read_id WHERE {where[0]} AND "
        f"t.name = 'call_failed' ORDER BY e.row_id", where[1]).fetchall())
    if near:
        seen = {r[4] for r in held[1]}
        rows = held[1] + tuple(r for r in rows if r[4] not in seen)
    if path:
        with _FAILED_LOCK:
            _FAILED[(path, channel)] = (top, rows)
            while len(_FAILED) > KEPT_REPLAYS:
                _FAILED.pop(next(iter(_FAILED)))
    return tuple(r[:4] for r in rows)


def _read_after(conn, channel: str, read_id: int, row_id: int) -> Optional[float]:
    """When ag read the call after `read_id` that carried the message of row `row_id` again (its newest row), None if
    none has: a message taken back and sent again, until the harness's record says when it was."""
    r = conn.execute(f"SELECT read_at FROM _reads WHERE ifnull({data.CHANNEL}, '') = ? AND read_id > ? AND row_id = ? "
                     f"ORDER BY read_id LIMIT 1", (channel, read_id, row_id)).fetchone()
    return data._seconds(r[0]) if r else None


def _withdrawn(conn, tables: set, row_id: int) -> bool:
    """Whether the event of row `row_id` is withdrawn: in no read until the harness sends it again as it was."""
    return "_withdrawn" in tables and conn.execute("SELECT 1 FROM _withdrawn WHERE row_id = ?", (row_id,)).fetchone() \
        is not None


def _words_of(conn, row_id: Optional[int]) -> Optional[str]:
    """The user's words of a stored user message (its `p_words`, else its text unwrapped by its harness's rules), None
    for any other row."""
    if row_id is None:
        return None
    cols = data._columns(conn, "events")
    words = "e.p_words" if "p_words" in cols else "NULL"
    r = conn.execute(f"SELECT t.name, {words}, e.text, e.{data.CHANNEL} FROM events e JOIN event_types t "
                     f"ON t.event_type_id = e.event_type_id WHERE e.row_id = ?", (row_id,)).fetchone()
    if r is None or r[0] != "user_message":
        return None
    if r[1] is not None:
        return r[1]
    return harness_kit.words(r[2] or "", data._harness(conn, r[3] or ""))[1]


def _took(b: dict, words: Optional[str], shown: List[tuple], prompts: List[dict], takes_back: bool) -> bool:
    """Whether a hang-up (`_hang_ups`) took its message back -- Esc before any of its answer, the hook withdrawing what
    it stored -- as its hook says (`withdrawn`), unless the harness's record says it kept it (`kept`: data.py's
    `on_esc` -- interrupted after sending it, or with a message queued). From a hook before it said: its message not
    shown (withdrawn); or,
    shown -- of a harness that puts the message back in its box (`esc_takes_back`), none of the answer come (`reached`
    "nothing", or not said) -- when the harness sent the same words again after it and no newer message of them is
    stored: ag keeps the old row for the message sent again, at its old time. Not else: a call later in its turn, or a
    side call the harness gave up on, is hung up on before any of its answer too."""
    if words is None or b.get("kept"):
        return False
    if b["withdrawn"] is not None:
        return b["reached"] == "nothing" and bool(b["withdrawn"])
    if b["row"] not in {m[0] for m in shown}:
        return b["reached"] == "nothing"
    if not takes_back or b["reached"] not in ("nothing", None):
        return False
    again = any(_said(p["text"]) == _said(words) and p["sent"] > b["at"] for p in prompts)
    newer = any(row is not None and row > b["row"] and _said(text) == _said(words) for row, text, _ in shown)
    return again and not newer


def _messages(turns: List[dict]) -> List[tuple]:
    """The user's messages Chat shows, each (row, words, stored at): each turn's, and those written while it ran."""
    out = []
    for t in turns:
        out.append((t.get("row_id"), t.get("text") or "", t.get("at")))
        for m in t.get("more") or []:
            out.append((m.get("row_id"), m.get("text") or "", m.get("at")))
    return out


def _stored(q: dict, shown: List[tuple]) -> bool:
    """Whether a message the harness's record has as queued (`_record`'s held) was stored since it was queued: sent,
    then, whatever its record says -- the fact of its sending can be lost (the hook could not store it), and a queue
    entry never closed would otherwise hold every turn after it open (`_state`)."""
    return q.get("queued") is not None and any(
        _said(text) == _said(q["text"]) and at is not None and at >= q["queued"] - SENT_BEFORE for _, text, at in shown)


def _lost_with(h, session: Optional[dict]):
    """(when a message was queued -> whether it went with the harness's process): queued before the session's last
    process ended, by a harness whose queue lives in its process (`queue_ends_with_process`) -- never sent, by that
    process or one after it. A time not known: not lost."""
    ended = (session or {}).get("ended") or 0.0
    if not (h is not None and h.queue_ends_with_process and ended):
        return lambda at: False
    return lambda at: isinstance(at, (int, float)) and at < ended


def _sorted_out(sends: List[dict], shown: List[tuple], backs: List[dict]) -> Tuple[Dict[int, dict], Dict[str, dict]]:
    """Each send from Chat, sorted out: (the send each shown message is, by its row; the sends Esc took back, by id, each
    with the hang-up that did). A message is the newest send of its words before it was stored (SENT_BEFORE), not
    another's -- one Esc took back and the harness sent again (ag keeps its old row, at its old time), the first send of
    its words after the latest hang-up that took it back. A hang-up that took its message back (`took`) took back the
    newest send of its words before it."""
    used: set = set()
    took: Dict[str, dict] = {}
    for b in backs:
        if not b["took"]:
            continue
        s = next((s for s in reversed(sends) if s["cid"] not in used and s["at"] <= b["at"]
                  and _said(s["text"]) == _said(b["words"])), None)
        if s is not None:
            used.add(s["cid"])
            took[s["cid"]] = b
    last_back = {}
    for b in backs:
        if b["took"]:
            last_back[b["row"]] = b["at"]
    links: Dict[int, dict] = {}
    for row_id, text, at in sorted(shown, key=lambda m: last_back.get(m[0], m[2] or 0.0)):
        same = [s for s in sends if s["cid"] not in used and _said(s["text"]) == _said(text)]
        if row_id in last_back:
            got = next((s for s in same if s["at"] >= last_back[row_id]), None)
        else:
            got = next((s for s in reversed(same) if at is None or s["at"] <= at + SENT_BEFORE), None)
        if got is not None:
            used.add(got["cid"])
            links[row_id] = got
    return links, took


def _status(conn, channel: str, session: Optional[dict], now: float) -> Tuple[reducer.Tracked, reducer.Why]:
    """The agent's state as agent_layer/state has it, and what it came of (step.py's `as_read`): its events read from
    `conn`, from their start (`replayed`), with the session's row and what is seen of its process (`data.process_of`)
    and of its terminal (a dialog no hook reported: `data.shown_ask`; the dashboard's queue for it)."""
    state = replayed(conn, channel) if data.CHANNEL in data._columns(conn, "events") else None
    process = data.process_of(conn, channel)
    return reducer.as_read(state, channel, now, session, _outside(session, process, now))


#: A stretch of rows read by their own order (not the channel's index: every one of its rows) where it holds no more
#: than this many rows for each of the channel's (`replayed`, files.py's `_chunked`).
DENSE = 4
#: How many channels' reducer memories are kept (`replayed`), the latest read last.
KEPT_REPLAYS = 32
#: Rows of the database after the row a memory was kept at, of every channel, few enough to read them by their own
#: order (tail.events_after's `near`): more, by the channel's index.
NEAR_ROWS = 200_000
_REPLAYS: "collections.OrderedDict[tuple, tuple]" = collections.OrderedDict()   # (database, channel) -> (row, memory)
#: The reducer's memory is kept on disk too (files.py's `disk_keep`), as it moves on this many rows since last kept.
SAVE_ROWS = 2000
_SAVED: Dict[tuple, int] = {}                        # (database, channel) -> the row its memory was last kept on disk at
_REPLAYS_LOCK = threading.Lock()


def replayed(conn, channel: str) -> Optional[reducer.Tracked]:
    """The channel's state from its events in `conn`, from their start, as agent_layer/state replays them
    (follow.replayed) -- the reducer's memory of them kept (in memory, by the database's file and the channel), and
    stepped on from the row it was kept at: the events after it alone read. None: it has no events."""
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    key = (path, channel)
    with _REPLAYS_LOCK:
        held = _REPLAYS.get(key) if path else None
    if held is None and path:                        # not read in this process: as kept on disk (files.py's)
        got = files.disk_kept(conn, "replay", key)
        if got is not None and isinstance(got[1], tuple) and len(got[1]) == 2 and isinstance(got[1][0], dict) \
                and reducer.of_this_reducer(got[1][0]):
            held = (got[0], got[1][0], got[1][1])
            _SAVED[key] = got[0]
    after, memory = 0, reducer.memory_of(None)
    if held is not None and held[0] <= top:          # (more rows than there are: made again)
        after, memory = held[0], copy.deepcopy(held[1])
    heard = held is not None and held[0] <= top and held[2]
    near = bool(after) and top - after <= NEAR_ROWS
    rows = None if near else array.array("q", (r[0] for r in conn.execute(     # (the channel's index alone)
        f"SELECT row_id FROM events WHERE ifnull({data.CHANNEL}, '') = ? AND row_id > ? ORDER BY row_id",
        (channel, after))))
    at = 0
    while True:                                      # far behind: a batch at a time, each by its own stretch of rows
        upto = rows[min(at + follow.BATCH, len(rows)) - 1] if rows else None   # -- the rows' own order where it
        dense = upto is not None and upto - after <= DENSE * follow.BATCH      # is dense with the channel's
        events = tail.events_after(conn, after, follow.BATCH, [channel], near=near or dense, upto=upto)
        for e in events:
            reducer.remember(memory, e)
            heard = True
        if events:
            after = events[-1]["row"]
        at += follow.BATCH
        if len(events) < follow.BATCH and (rows is None or at >= len(rows)):
            break
    if path:
        kept = copy.deepcopy(memory)                 # (never changed: a read steps on a copy of its own)
        with _REPLAYS_LOCK:
            _REPLAYS[key] = (after, kept, heard)
            _REPLAYS.move_to_end(key)
            while len(_REPLAYS) > KEPT_REPLAYS:
                _REPLAYS.popitem(last=False)
        if after - _SAVED.get(key, -SAVE_ROWS) >= SAVE_ROWS:    # on disk too, every SAVE_ROWS rows of it
            files.disk_keep(conn, "replay", key, after, (kept, heard))
            _SAVED[key] = after
    return reducer.worked_out(None, channel, memory) if heard else None


def forget(path: Optional[str] = None) -> None:
    """The reducer's memories and the failed calls kept (`replayed`, `_failed_calls`) forgotten: of the database `path`, or all -- for a database that had rows
    put in below its newest (a recorded run's replay), which no read on from the newest finds."""
    with _REPLAYS_LOCK:
        for key in [k for k in _REPLAYS if path is None or k[0] == path]:
            del _REPLAYS[key]
        for key in [k for k in _SAVED if path is None or k[0] == path]:
            del _SAVED[key]
    files.disk_forget(path=path)
    with _FAILED_LOCK:
        for key in [k for k in _FAILED if path is None or k[0] == path]:
            del _FAILED[key]


def _outside(session: Optional[dict], process: dict, now: float) -> reducer.Outside:
    s = session or {}
    return reducer.Outside(alive=process.get("alive"), since=process.get("since"),
                           dialog=data.shown_ask(s.get("shown"), s.get("harness"), now) if session else None,
                           queued=bool(s.get("queued")))


def _asked(conn, ask: Optional[dict]) -> Optional[dict]:
    """What an ask of the reducer's (step.py's `Why.ask`) asks, as its harness's record has it -- the `asked` fact,
    read whole -- or the dialog its terminal shows."""
    if not ask:
        return None
    if ask.get("dialog"):
        return {k: v for k, v in ask.items() if k not in ("wait", "dialog")}
    r = conn.execute("SELECT payload_json FROM events WHERE row_id = ?", (ask["row"],)).fetchone() \
        if ask.get("row") is not None else None
    return (data._json(r[0]) if r else None) or {k: ask.get(k) for k in ("call", "kind", "at")}


def _stop_on(opening: Optional[dict], session: Optional[dict]) -> tuple:
    """A turn opening that the harness has recorded nothing of, a key that stops a turn typed into its terminal since
    (the session's `stopped_at`), as the terminal's message box shows it after: empty -- the harness stopped it, before
    any call that would record it (a codex session's first message: its thread is made by that call) -- the opening
    stopped; holding it -- the harness took it back into its box -- the opening gone, taken back. (opening, taken back)."""
    stop, box = (session or {}).get("stopped_at"), (session or {}).get("box")
    if opening is None or opening.get("seen") or not stop or stop <= opening["began"]:
        return opening, None
    if box == "empty":
        return dict(opening, unseen=False, stopped={"kind": "interrupted", "at": stop, "text": None, "status": None,
                                                   "reason": None}), None
    if box == "holds":
        return None, {"text": opening["text"], "at": stop, "cid": opening.get("cid"), "since": opening["began"]}
    return opening, None


def _state(conn, turns: List[dict], opening: Optional[dict], backs: List[dict], state: reducer.Tracked,
           why: reducer.Why) -> dict:
    """The latest turn's state (module doc), from the agent's status (`_status`): stopped by Esc (`stopped` "esc": the
    record's interruption, or a hang-up -- one that took the turn's message back leaves the turn before it done), by an
    error, or by its process's end while it ran (cut off, or closed); asking; at work while its turn runs; else done.
    Before those, Chat's own: a turn opening its terminal stopped (`_stop_on`), a menu as it starts, a turn opening."""
    out = {"state": IDLE, "turn": None, "doing": None, "failing": None, "asking": None, "stopped": None}
    if opening is not None and opening.get("stopped"):
        return dict(out, state=STOPPED, turn="opening", stopped=opening["stopped"])
    ask = why.ask
    if state.status == reducer.StatusCode.ASKING and ask and ask.get("dialog") and ask.get("menu"):
        return dict(out, state=ASKING, asking=_asked(conn, ask),   # a menu as it starts: nothing goes on till it is
                    turn="opening" if opening is not None else turns[-1]["n"] if turns else None)   # answered
    if opening is not None:
        return dict(out, state=OPENING, turn="opening")
    if not turns:
        return out
    latest = turns[-1]
    out["turn"] = latest["n"]
    code, said = state.status, latest.get("stopped") or {}
    if state.stopped == "closed" or (code == reducer.StatusCode.CLOSED and not why.turn_over):
        return dict(out, state=STOPPED, stopped={"kind": "closed"})   # its process ended as this turn worked
    if state.stopped == "esc":
        hung = backs[-1] if backs and why.cut is not None else None
        if hung is not None and hung["took"] and hung["row"] not in {m[0] for m in _messages(turns)}:
            return dict(out, state=DONE)                 # its message taken back: the turn before was over
        stop = why.stop or {}
        return dict(out, state=STOPPED, stopped=said if said.get("kind") == "interrupted" else {
            "kind": "interrupted", "at": stop.get("at") if why.cut is None else hung["at"] if hung else why.cut,
            "text": None, "status": None, "reason": None})
    if code == reducer.StatusCode.ERROR:
        stop, trouble = why.stop or {}, why.trouble or {}
        return dict(out, state=STOPPED, stopped=said if said.get("kind") == "error" else {
            "kind": "error", "at": stop.get("at") or trouble.get("at"), "text": stop.get("error") or trouble.get("error"),
            "status": stop.get("status") if stop else trouble.get("status"), "reason": None})
    if code == reducer.StatusCode.ASKING:
        return dict(out, state=ASKING, asking=_asked(conn, ask))
    if code in (reducer.StatusCode.RUNNING, reducer.StatusCode.STARTING) and not why.turn_over:
        return dict(out, state=WORKING, doing=latest.get("now"), failing=dict(why.trouble) if why.trouble else None)
    return dict(out, state=DONE)


def view(conn, channel: str, session: Optional[dict] = None, now: Optional[float] = None,
         turns_from: Optional[int] = None, turns_to: Optional[int] = None) -> dict:
    """Chat's view of the channel's conversation (module doc). `session`: the dashboard's row of the actor's session
    (sessions.py's: `queued`, `ended`, `sent`, ...), if it has one. Of its turns, those from `turns_from` to `turns_to`
    -- None: the latest files.WINDOW, to the end (files.py's `windowed`: `turns_from` the first one's number,
    `turns_count` how many there are); each made of them all, its state of the latest."""
    now = time.time() if now is None else now
    tables = data._tables(conn)
    got = files.files_of(conn, channel, files.NO_TURN)
    turns = [dict(t) for t in got.get("turns") or []]
    sends = _sends(conn, channel, session)
    prompts, held = _record(conn, channel)
    h = harness_kit.get(data._harness(conn, channel) or "")
    takes_back = bool(h and h.esc_takes_back)
    rec = data.record_of(conn, channel)
    stops, facts = data.interrupts(rec), data._facts(conn, channel, data.ESC_FACTS)
    backs = []
    for b in _hang_ups(conn, channel):                   # each, whether it took its message back (`_took`)
        words = _words_of(conn, b["row"])
        if words is not None:                            # what the harness's record says of it: kept -- but sent again
            b["kept"] = any(data.on_esc(facts, stops, words, b["at"], None, b["until"])) and not (   # as a newer row,
                _withdrawn(conn, tables, b["row"]) and data.sent_again(conn, channel, b["row"], words))   # this one gone
        backs.append(dict(b, words=words, took=_took(b, words, _messages(turns), prompts, takes_back)))
    links, took = _sorted_out(sends, _messages(turns), backs)
    last_back = {b["row"]: b for b in backs if b["took"]}   # each message's latest take-back
    for t in turns:
        s = links.get(t.get("row_id"))
        b = last_back.get(t.get("row_id"))
        if b is not None:                                # taken back and sent again: ag keeps its row, at its old time
            prompt = next((p for p in prompts if _said(p["text"]) == _said(t.get("text"))   # -- the send after it
                           and p["sent"] >= b["at"]), None)
            again = prompt["sent"] if prompt else _read_after(conn, channel, b["read"], b["row"])
        else:
            prompt = next((p for p in prompts if _said(p["text"]) == _said(t.get("text"))
                           and t.get("at") is not None and abs(p["sent"] - t["at"]) <= SENT_BEFORE), None)
            again = prompt["sent"] if prompt else None
        t["cid"] = s["cid"] if s else None
        t["began"] = s["at"] if s else (again if again is not None else t.get("at"))
        t["more"] = [dict(m, cid=(links.get(m.get("row_id")) or {}).get("cid")) for m in t.get("more") or []]
        t["unsent"] = b is not None and s is None and again is None
    if turns and turns[-1]["unsent"]:                    # back as ag stores the call that sends it again, not yet sent
        turns.pop()                                      # by what the harness's record says nor read: shown once it is
    for t in turns:
        del t["unsent"]
    shown = _messages(turns)
    lost = _lost_with(h, session)
    dropped = [q for q in held if not _stored(q, shown) and lost(q.get("queued"))]   # held as its process ended
    held = [q for q in held if not _stored(q, shown) and not lost(q.get("queued"))]   # what the harness holds now
    back, _ = data.taken_back(conn, channel, tables, rec, now)
    if back is not None:                                 # the send it was: the one the newest hang-up took back
        s = next((s for s in reversed(sends) if s["cid"] in took and _said(s["text"]) == _said(back["text"])), None)
        back = {"text": back["text"], "at": back.get("at"), "cid": s["cid"] if s else None, "since": back.get("since")}
    done = {s["cid"] for s in links.values()} | set(took)
    pending = [s for s in sends if s["cid"] not in done]
    stored = max((t.get("began") or 0.0 for t in turns), default=0.0)
    pending = [s for s in pending if s["at"] > stored - SENT_BEFORE]   # older: never stored (a send that went nowhere)
    state, why = _status(conn, channel, session, now)
    at_work = bool(turns) and _state(conn, turns, None, backs, state, why)["state"] in (WORKING, ASKING)
    gone = set()                                         # the record's sends a take-back took back: the newest of its
    for b in backs:                                      # words before it
        if b["took"]:
            i = next((i for i in range(len(prompts) - 1, -1, -1) if i not in gone and prompts[i]["sent"] <= b["at"]
                      and _said(prompts[i]["text"]) == _said(b["words"])), None)
            if i is not None:
                gone.add(i)
    # the record's sends of a turn's first message, not stored yet nor taken back: the harness has it
    fresh = [p for i, p in enumerate(prompts) if i not in gone and p["sent"] > stored + 0.001 and not any(
        _said(p["text"]) == _said(t.get("text")) and t.get("at") is not None and t["at"] >= p["sent"] - 1 for t in turns)]
    opening, waiting = None, []
    for s in pending:
        if any(_said(q["text"]) == _said(s["text"]) for q in held + dropped):
            continue                                     # the harness holds it: below, as its queue has it -- or held it
                                                         # as its process ended: gone with it
        if opening is None and not at_work:
            seen = any(_said(p["text"]) == _said(s["text"]) for p in fresh)
            opening = {"text": s["text"], "cid": s["cid"], "began": s["at"], "seen": seen,
                       "unseen": not seen and now - s["at"] > UNSEEN_SECONDS}
        else:
            waiting.append({"text": s["text"], "cid": s["cid"], "how": "chat"})
    if opening is None and not at_work:                  # sent in its terminal: the harness's record has it
        p = next((p for p in fresh if not any(_said(p["text"]) == _said(s["text"]) for s in sends)), None)
        if p is not None:
            opening = {"text": p["text"], "cid": None, "began": p["sent"], "seen": True, "unseen": False}
    opening, stopped_back = _stop_on(opening, session)
    back = back or stopped_back
    for q in held:                                       # held by the harness
        s = next((s for s in pending if _said(s["text"]) == _said(q["text"])), None)
        waiting.append({"text": q["text"], "cid": s["cid"] if s else None, "how": "queued"})
    # held, sent with its turn's end, not stored yet: waits on -- not one queued in a process that had ended before:
    for m in data.meanwhile(conn, channel):              # a guess its record put right after (`_took`)
        said = m.get("words") or m["text"]
        if m["sent"] is not None and m["sent"] > stored - SENT_BEFORE and not lost(m.get("written")) and not any(
                _said(text) == _said(said) and at is not None and at >= m["sent"] - SENT_BEFORE for _, text, at in shown):
            s = next((s for s in pending if _said(s["text"]) == _said(said)), None)
            waiting.append({"text": said, "cid": s["cid"] if s else None, "how": "queued"})
    for text in (session or {}).get("queued") or []:
        waiting.append({"text": text, "cid": None, "how": "dashboard"})
    current = _state(conn, turns, opening, backs, state, why)
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    withdrawn = conn.execute("SELECT count(*) FROM _withdrawn").fetchone()[0] if "_withdrawn" in tables else 0
    return files.windowed({"turns": turns, "opening": opening, "current": current, "waiting": waiting, "taken_back": back,
                           "version": [top, withdrawn, (session or {}).get("ended"), len((session or {}).get("queued") or []),
                                       len(sends), bool(opening and opening.get("unseen"))]}, turns_from, turns_to)


def of(gatherer: str, channel: str, session: Optional[dict] = None, now: Optional[float] = None,
       turns_from: Optional[int] = None, turns_to: Optional[int] = None) -> dict:
    """`view`, of the gatherer as it is now -- with no database for it yet (made by its first call), of the session's
    sends alone (`unstored`)."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return unstored(session, now)
    try:
        return view(conn, channel, session, now, turns_from, turns_to)
    finally:
        conn.close()


def unstored(session: Optional[dict], now: Optional[float] = None) -> dict:
    """The view of a conversation nothing of which is stored yet: the session's first send from Chat opening its turn
    (not seen by the harness: its record is in no database yet), the rest waiting; no turn else."""
    now = time.time() if now is None else now
    sends = sorted(((session or {}).get("sent") or []), key=lambda s: s.get("at") or 0)
    opening = None
    if sends:
        s = sends[0]
        opening = {"text": s["text"], "cid": s.get("cid"), "began": s["at"], "seen": False,
                   "unseen": now - s["at"] > UNSEEN_SECONDS}
    opening, back = _stop_on(opening, session)
    waiting = [{"text": s["text"], "cid": s.get("cid"), "how": "chat"} for s in sends[1:]]
    waiting += [{"text": t, "cid": None, "how": "dashboard"} for t in (session or {}).get("queued") or []]
    stopped = (opening or {}).get("stopped")
    _, why = reducer.as_read(None, (session or {}).get("session_id") or "", now, session, _outside(session, {}, now))
    menu = None if stopped or not (why.ask and why.ask.get("menu")) else _asked(None, why.ask)
    current = {"state": STOPPED if stopped else ASKING if menu else OPENING if opening else IDLE,
               "turn": "opening" if opening else None, "doing": None, "failing": None, "asking": menu, "stopped": stopped}
    return {"turns": [], "turns_from": 0, "turns_count": 0, "opening": opening, "current": current, "waiting": waiting,
            "taken_back": back, "version": [0, 0, (session or {}).get("ended"), len(waiting), len(sends), bool(opening and opening["unseen"])]}
