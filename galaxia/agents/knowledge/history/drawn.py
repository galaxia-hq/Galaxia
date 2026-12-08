"""Chat's turns read from the end (DESIGN.md, step 36: "Chat reads what it shows"): what Chat draws of an agent's
conversation, read without the rest of it -- its turns as Chat's view counts them, and of a turn what Chat draws of it
whole and the rest as an outline. AgentAPI's events page asks for these (`openings`, `tail`: events.py's `page`).

    starts(conn, channel)                the rows that start the agent's turns, as Chat's view starts them (heads.ts's
                                         turnStarts): each message of the user's own with words of its own, the
                                         session's first whoever wrote it -- a message another agent sent, an app's
                                         notice, a watch's news a row of the turn it came in (givenAsRow). [(row, words)]
    opening_list(conn, channel)          each turn's start: {row, at, text (its words' first 300 characters), sender}
    tail(conn, channel, steps, ...)      a page of the latest turn (or the one a row is in) as Chat draws it: its start,
                                         its newest `steps` conversation events, every result's call among them, its
                                         persistent messages and its last message, whole (`events`) -- the rest of it
                                         an outline (`outline`: `outlined`)
    outlined(event)                      an event's outline: its parts as the passes read them, each text a digest
                                         (`digest`) -- what a turn's replies are, their kinds, types, places and calls,
                                         without their words

A digest is DIGEST and the first 20 hex digits of the SHA-1 of the text's UTF-8, stripped as Python's str.strip and
@galaxia/turns' strip do ("": a text with nothing but white space): two texts the passes take for one have one digest,
so what they compare of an outline's texts (a message said twice, a message its harness held) compares the same.
"""

import hashlib
import json
import sqlite3
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, cast

from galaxia.agents import log as agent_log
from galaxia.agents.knowledge.agents import agent_records
from galaxia.agents.knowledge.history import events as ev
from galaxia.agents.knowledge.history import parts as parts_of
from galaxia.agents.knowledge.history import senders
from galaxia.agents.log import seconds
from galaxia.agents.execution import harnesses
from galaxia.core.log import query

DIGEST = "\u0000#"
#: How many of a turn's newest conversation events a tail holds whole, by default.
TAIL = 60
#: Of the steps Chat may draw at a turn's end (a message of the agent's, a thought with words, another's message), how
#: many of the newest a tail holds whole, whatever came after them: the panel's laid.ts draws the latest LATEST_SHOWN
#: (2), a minimized pane's card its latest MINI_STEPS (10, mini/model.ts) and its last message.
LATEST = 12
#: The parts' keys whose text an outline leaves out (its digest in its place).
TEXTS = frozenset({"text", "shown", "output", "words", "instructions"})
#: What a page of a turn reads none of: the records (read apart) and what the view reads none of (kinds.ts's
#: SKIP_FIRST).
SKIP = ("file_touched", "model_call", "task_activity", "reply_part", "reply_end", "chat_sending", "exec_call",
        "exec_ended", "app_call")
PERSISTENT = "persistent_message"


def digest(text: Any) -> Any:
    """A text's digest (module doc); anything not a text as it is."""
    if not isinstance(text, str):
        return text
    t = text.strip()
    return DIGEST + hashlib.sha1(t.encode("utf-8")).hexdigest()[:20] if t else ""


def starts(conn: sqlite3.Connection, channel: str) -> List[Tuple[int, str]]:
    """The rows that start the agent's turns, with their words (module doc), as heads.ts's turnStarts finds them over
    the events the view keeps (esc.ts's leftOutRows: `left_out`'s left out): a user message with words of the user's
    in its parts -- the first whoever wrote it, then each the user's own: whose a message is as `_read` says it
    (senders.py's `sender`: its delivery's row, its words, a firing of a prompt it scheduled by its words and when it
    was stored). Its parts read only where it would start one by who wrote it (`_said_by_user`)."""
    gone = left_out(conn, channel)
    said = [(r, w) for r, w in _user_words(conn, channel) if r not in gone]
    if not said:
        return []
    rows = senders.delivered_rows(conn, [channel]).get(channel, {})
    delivered = senders.deliveries(conn, [channel]).get(channel, {})
    fired = senders.firings(conn, [channel]).get(channel, {})
    harness = ev.agent_harness(conn, channel)
    out: List[Tuple[int, str]] = []
    for row, words in said:
        if out:
            at = None
            if fired and senders.said(words) in fired:        # (its words a scheduled prompt's: when it was stored)
                got_at = conn.execute("SELECT inserted_at FROM events WHERE row_id = ?", (row,)).fetchone()
                at = seconds(got_at[0]) if got_at else None
            got = senders.sender(words, delivered, row, rows, fired, at)
            if not (got is None or (got.get("from") == "app" and got.get("by_user") is True)):
                continue                                       # (another's: a row of the turn it came in)
        if _said_by_user(conn, row, harness):
            out.append((row, words))
    return out


def _said_by_user(conn: sqlite3.Connection, row: int, harness: Optional[str]) -> bool:
    """Whether the user message of row `row` has words of the user's among its parts, as its harness's rules read it
    (parts.py's: a note of the harness's own -- tools loaded, an image alone -- has none)."""
    got = conn.execute("SELECT p_kind, payload_json, text FROM events WHERE row_id = ?", (row,)).fetchone()
    if got is None:
        return False
    kind, payload, text = got
    return any(p.get("kind") == "text" and p.get("role") == "user"
               for p in parts_of.parts("user_message", payload, text, harness=harness, kind=kind))


def _user_words(conn: sqlite3.Connection, channel: str) -> List[Tuple[int, str]]:
    """The channel's user messages with words of their own -- of any kind, as heads.ts's turnStarts takes them -- oldest
    first, each with its words (stored, else as its harness's rules read them)."""
    tid = query.type_ids(conn, ["user_message"]).get("user_message")
    if tid is None:
        return []
    cols = ev.agent_log.columns(conn, "events")
    kind = "e.p_kind" if "p_kind" in cols else "NULL"
    said = "e.p_words" if "p_words" in cols else "NULL"
    harness = None
    out: List[Tuple[int, str]] = []
    for row, stored, words, text in conn.execute(
            f"SELECT e.row_id, {kind}, {said}, e.text FROM events e WHERE ifnull(e.{ev.agent_log.CHANNEL}, '') = ? "
            f"AND +e.event_type_id = ? ORDER BY e.row_id", (channel, tid)):
        if not stored or words is None:
            harness = harness or ev.agent_harness(conn, channel) or ""
            read_kind, read_words = harnesses.words(text or "", harness or None)
            stored, words = stored or read_kind, words if words is not None else read_words
        if isinstance(words, str) and words.strip():
            out.append((row, words))
    return out


def left_out(conn: sqlite3.Connection, channel: str) -> Set[int]:
    """The rows of the conversation the view leaves out (esc.ts's leftOutRows): withdrawn, every one with no read, and of
    a call that took its message back (said, failed, not kept or sent again) its rows from the message on."""
    gone = ev.withdrawn(conn, channel)
    if not gone:
        return set()
    back = agent_records.withdrawn_reads(conn, channel, agent_log.tables(conn),
                                         agent_records.interrupts(agent_records.record_of(conn, channel)))
    taken = {read: h.said_row for read, h in back.items() if h.said and h.failed and (not h.kept or h.again)}
    return {w["row"] for w in gone
            if w["read"] is None or (w["read"] in taken and taken[w["read"]] is not None and w["row"] >= taken[w["read"]])}


def opening_list(conn: sqlite3.Connection, channel: str) -> List[Dict[str, Any]]:
    """Each turn's start (module doc)."""
    got = starts(conn, channel)
    if not got:
        return []
    ats = dict(conn.execute(f"SELECT row_id, inserted_at FROM events WHERE row_id IN ({','.join('?' * len(got))})",
                            [r for r, _ in got]))
    rows = senders.delivered_rows(conn, [channel]).get(channel, {})
    delivered = senders.deliveries(conn, [channel]).get(channel, {})
    out: List[Dict[str, Any]] = []
    for k, (row, words) in enumerate(got):
        item: Dict[str, Any] = {"row": row, "at": seconds(ats.get(row)), "text": words[:300]}
        if k == 0:
            sender = senders.sender(words, delivered, row, rows)
            if sender is not None:
                item["sender"] = sender
        out.append(item)
    return out


def tail(conn: sqlite3.Connection, channel: str, steps: int = TAIL, before: Optional[int] = None,
         preview: Optional[int] = ev.PREVIEW, uncut: Optional[Sequence[str]] = None,
         reads_after: Optional[int] = None) -> Dict[str, Any]:
    """A page of the latest turn -- the one before row `before` -- as Chat draws it (module doc): an events page (events.py's
    `page`'s keys) whose `events` are what is drawn of the turn, whole, and `outline` the rest of its conversation's events,
    outlined; `first` its start, `tail_from` the first row of its newest events, `turn_count` the turns up to it."""
    top = query.high_water(conn)
    upper = top if before is None else min(top, int(before) - 1)
    out: Dict[str, Any] = {"events": [], "outline": [], "first": 1, "next": upper, "more": False, "newest": top,
                           "remade": False, "withdrawn": [], "reads": [], "reads_next": max(reads_after or 0, 0),
                           "reads_more": False, "spans": [], "tail_from": None, "turn_count": 0, "senders": []}
    got = [r for r, _ in starts(conn, channel) if r <= upper]
    first = got[-1] if got else 1
    out.update(first=first, turn_count=len(got), withdrawn=ev.withdrawn(conn, channel))
    evs = ev.span(conn, channel, first, upper, SKIP, preview, uncut)
    if not evs:
        return out
    newest = [k for k, e in enumerate(evs) if e["row"] != first]
    cut = newest[-steps] if len(newest) > steps else (newest[0] if newest else len(evs))
    drawn_as = [k for k in newest if any(_said(p) or _thought(p) or _received(p) for p in _parts(evs[k]))]
    if drawn_as:                                           # (the latest steps Chat may draw, whatever came after them)
        cut = min(cut, drawn_as[-LATEST] if len(drawn_as) > LATEST else drawn_as[0])
    keep: Set[int] = {0} if evs[0]["row"] == first else set()
    keep.update(range(cut, len(evs)))
    calls: Set[Any] = {p.get("id") for k in keep for p in _parts(evs[k]) if p.get("kind") == "result" and p.get("id")}
    texts = [k for k, e in enumerate(evs) if any(_said(p) for p in _parts(e))]
    for k, e in enumerate(evs):
        if k in keep:
            continue
        if any(p.get("kind") == "call" and p.get("id") in calls for p in _parts(e)):
            keep.add(k)                                    # (a result of the newest: its call)
        elif any(_said(p) and p.get("message_type") == PERSISTENT for p in _parts(e)):
            keep.add(k)                                    # (a persistent message: drawn where it came)
    if texts and texts[-1] not in keep:
        keep.add(texts[-1])                                # (its last message)
    out["events"] = [e for k, e in enumerate(evs) if k in keep]
    out["outline"], out["senders"] = _shared([outlined(e) for k, e in enumerate(evs) if k not in keep])
    out["tail_from"] = evs[cut]["row"] if cut < len(evs) else None
    if reads_after is not None:
        out["reads"], out["reads_next"], out["reads_more"] = ev.reads(conn, channel, int(reads_after), first, ev.MOST)
    return out


def _shared(outline: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """The outline with each message's sender said once (most are a few agents', over and over): each part's `sender`
    its index in the list given beside it (`senders`), which @galaxia/turns puts back as the page comes in."""
    index: Dict[str, int] = {}
    told: List[Dict[str, Any]] = []
    for e in outline:
        for p in _parts(e):
            if isinstance(p.get("sender"), dict):
                s = _dict(p.get("sender"))
                key = json.dumps(s, sort_keys=True)
                if key not in index:
                    index[key] = len(told)
                    told.append(s)
                p["sender"] = index[key]
    return outline, told


def _parts(event: Dict[str, Any]) -> List[Dict[str, Any]]:
    """An event's parts (none: [])."""
    got = event.get("parts")
    return [p for p in cast(List[Any], got) if isinstance(p, dict)] if isinstance(got, list) else []


def _dict(value: Any) -> Dict[str, Any]:
    """`value` where it is a dict, else {}."""
    return cast(Dict[str, Any], value) if isinstance(value, dict) else {}


def _thought(part: Dict[str, Any]) -> bool:
    """Whether a part is a thought of the agent's with words (heads.ts's reply of kind thinking)."""
    return part.get("kind") == "thinking" and bool(str(part.get("text") or "").strip())


def _received(part: Dict[str, Any]) -> bool:
    """Whether a part is another's message given to the agent (heads.ts's givenAsRow: a received row, a notice)."""
    return part.get("kind") == "text" and part.get("role") == "user" and isinstance(part.get("sender"), dict)


def _said(part: Dict[str, Any]) -> bool:
    """Whether a part is a message of the agent's (heads.ts's reply of kind text)."""
    return part.get("kind") == "text" and part.get("role") == "assistant" and bool(str(part.get("text") or "").strip())


def outlined(event: Dict[str, Any]) -> Dict[str, Any]:
    """An event's outline (module doc): its row, type, time, the properties the passes read (its kind, its words'
    digest, the call it loaded a skill by) and its parts' outlines (`_part`)."""
    props = _dict(event.get("properties"))
    kept = {k: (digest(props[k]) if k == "words" else props[k]) for k in ("kind", "words") if k in props}
    if props.get("kind") == "skill" and "call_id" in props:
        kept["call_id"] = props["call_id"]                 # (the call its skill was loaded by: lean.ts's loaded_by)
    return {"row": event["row"], "type": event["type"], "at": event["at"], "properties": kept,
            "parts": [_part(p) for p in _parts(event)], "outline": True}


#: What an outline keeps of a part as it is: what the passes tell parts apart by, short.
KEEP = ("kind", "role", "id", "name", "message_type", "error", "loaded_by")
#: Of a note's `said.detail`, what heads.ts's note reads (parts.ts's NEEDS): its texts digests.
DETAIL = ("from", "name", "args", "text", "instructions")


def _part(part: Dict[str, Any]) -> Dict[str, Any]:
    """A part's outline: what a pass reads of it (KEEP), its texts digests -- a call's input left out but a skill's
    (the name its note is drawn by) and a script's (a text: what says its calls are a script's, its digest), its view
    its shape (and a skill's name), a program's calls each its view's; a result's subagent started, waits and pages
    made; a note's said (its kind, and the detail its note reads); a message's sender."""
    out: Dict[str, Any] = {k: part[k] for k in KEEP if k in part}
    if "text" in part and part.get("kind") != "result":   # (a result's words: its output, drawn of the newest alone)
        out["text"] = digest(part["text"])
    shape = _shape(part)
    view = _dict(part.get("view"))
    if isinstance(part.get("view"), dict):
        out["view"] = {"shape": shape, **({"name": view["name"]} if shape == "skill" and "name" in view else {})}
    if "input" in part:
        v = part["input"]
        out["input"] = digest(v) if isinstance(v, str) else (v if shape == "skill" else None)
    calls = part.get("calls")
    if isinstance(calls, list):
        out["calls"] = [{"view": {"shape": _shape(c), **({"name": _dict(c.get("view")).get("name")}
                                                         if _shape(c) == "skill" else {})}}
                        for c in (_dict(x) for x in cast(List[Any], calls) if isinstance(x, dict))]
    spawned = _dict(part.get("spawned"))
    if spawned:
        out["spawned"] = {k: spawned[k] for k in ("id", "name", "later", "actor") if k in spawned}
    waited = part.get("waited")
    if isinstance(waited, list):
        out["waited"] = [{"id": w.get("id"), "text": digest(w.get("text"))}
                         for w in (_dict(x) for x in cast(List[Any], waited) if isinstance(x, dict))]
    if part.get("artifacts"):
        out["artifacts"] = part["artifacts"]
    if isinstance(part.get("said"), dict):
        said = _dict(part.get("said"))
        detail = _dict(said.get("detail"))
        out["said"] = {"kind": said.get("kind"),
                       "detail": {k: (digest(detail[k]) if k in TEXTS else detail[k]) for k in DETAIL if k in detail}}
    sender = _dict(part.get("sender"))
    if isinstance(part.get("sender"), dict):               # (who it is from: not its words, the message's own)
        out["sender"] = {k: (digest(v) if k in TEXTS else v) for k, v in sender.items()}
    return out


def _shape(part: Dict[str, Any]) -> Any:
    return _dict(part.get("view")).get("shape") if isinstance(part.get("view"), dict) else None
