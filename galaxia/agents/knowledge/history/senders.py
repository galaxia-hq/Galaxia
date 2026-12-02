"""Who each message an agent was given is from, where another agent sent it or a watch's news told it (DESIGN.md, "As
built (22.4b)"): the runtime's `delivered` record of it -- what was typed, and its Sender (model/sender.py), kept in the
receiver's channel as the message was delivered -- or, for a message delivered before step 22.4b, which has none, what
its envelope says: the agent layer's one reader of the envelope (`opened`), for those alone.

    deliveries(conn, channels)   {channel: {its words: Sender}} of the `delivered` records of those channels (None:
                                 every one) -- a message is known by its words, said as `said` says them
    sender(text, delivered)      who the message `text` is from: its delivery's Sender, else (a message of before) what
                                 its envelope says (`opened`); None: neither -- the user's own, or an app's
    senders(group, asked)        {channel: Sender or None} of each agent's message `asked` names (the home's `asked`)
    opened(text)                 a message's envelope read back (events before step 22.4b): the Sender it says, or None

ENVELOPE and UPDATE are the envelope's words as service/messages.py writes them, and as messages of before said them
("the gatherer agent", "ag actors"). Standard library only, but for the agent layer's own.
"""

import json
import re
import sqlite3
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple, cast

from galaxia.agents import db as store
from galaxia.agents import log as agent_log
from galaxia.agents.model import event_types
from galaxia.agents.model import sender as senders
from galaxia.agents.model.agent import GroupId
from galaxia.agents.model.plain import is_object
from galaxia.agents.model.sender import Sender

# The envelope's first line, as service/messages.py writes it -- also with its lines made one, as the home's
# `last_user_message` has a message, and as those from before coordinator agents had nodes said it ("the gatherer
# agent", answered to `coordinator`); a watch's news. (Chat's panel and the list read them by the same patterns:
# frontend/packages/ui/src/envelope.ts, which tests/test_platform_coordination.py holds to these.)
ENVELOPE = re.compile(r'^Message from (the (?:gatherer|coordinator) agent(?: over (everything|"(?:[^"\\]|\\.)*"))?|'
                      r'actor ([\w-]+)(?:, ("(?:[^"\\]|\\.)*"))?)'
                      r'(?: \(answer it with: (?:(?:galaxia|ag) actors send ([\w-]+) )?[^\n]*?\))?:\s+([\s\S]*)$')
UPDATE = re.compile(r'^Update \(you asked with `(?:galaxia|ag) actors when`, watch (\d+)\): actor ([\w-]+)(?: \(("(?:[^"\\]|\\.)*")\))?'
                    r' is done: ([^\n]*?)\.(?:\s+([\s\S]*))?$')
#: What a coordinator agent's envelope of before named to answer to, for none of its own (organization's reach.py
#: ALIASES, as the envelopes said them)
ALIASES = ("gatherer", "gatherer-agent", "coordinator")
#: The `delivered` records read so far, by the database's file and the type's id there: the newest row read, and
#: {channel: {words: Sender}} (`deliveries`); one lock for every reader
@dataclass
class Read:
    row: int = 0                                                  # the newest row read
    by_channel: Dict[str, Dict[str, Sender]] = field(default_factory=lambda: dict[str, Dict[str, Sender]]())


KEPT: Dict[Tuple[str, int], Read] = {}
LOCK = threading.Lock()


def said(text: Optional[str]) -> str:
    """A message's words, to match what was delivered with what the harness had: its spaces as one (agent_records.py's
    `_said`, Chat's `said`)."""
    return " ".join((text or "").split())


def opened(text: Optional[str]) -> Optional[Sender]:
    """A message's envelope read back (a message delivered before step 22.4b: none since is read so): the Sender its
    first line says -- a coordinator agent's id None in one of before, its `over` None too -- or None for a message in
    no envelope."""
    m = UPDATE.match(text or "")
    if m is not None:
        try:
            name = json.loads(m.group(3)) if m.group(3) else None
        except ValueError:
            name = None
        return {"from": senders.UPDATE, "id": m.group(2), "name": name, "how": m.group(4), "watch": int(m.group(1)),
                "text": m.group(5) or ""}
    m = ENVELOPE.match(text or "")
    if m is None:
        return None
    if m.group(1).startswith("the "):                  # a coordinator agent's: its old names too
        over = m.group(2)
        try:
            over = json.loads(over) if over and over != "everything" else over
        except ValueError:
            over = None
        reply = m.group(5)
        return {"from": senders.COORDINATOR, "id": None if not reply or reply.lower() in ALIASES else reply,
                "name": None, "over": over, "text": m.group(6)}
    try:
        name = json.loads(m.group(4)) if m.group(4) else None
    except ValueError:
        name = None
    return {"from": senders.ACTOR, "id": m.group(3), "name": name, "text": m.group(6)}


def deliveries(conn: sqlite3.Connection, channels: Optional[Iterable[str]] = None) -> Dict[str, Dict[str, Sender]]:
    """{channel: {a message's words (`said`): its Sender}} of the `delivered` records of `channels` (None: every one),
    oldest first (a later one of the same words, the later sender); {} where the database has none. Kept, by the
    database's file (KEPT): a read reads those stored since the last alone -- a page of events asks it for its
    channel, and reading them whole each time cost 5 ms a page with 889 records in a 3.7 GB log; a database made again
    (fewer rows than read), read again whole."""
    found = conn.execute("SELECT event_type_id FROM event_types WHERE name = ?", (event_types.DELIVERED,)).fetchone()
    if found is None or agent_log.CHANNEL not in agent_log.columns(conn, "events"):
        return {}
    path = next((str(r[2]) for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    with LOCK:
        kept = KEPT.get((path, found[0])) if path else None
        if kept is None or kept.row > top:
            kept = Read()
        for row_id, channel, raw in conn.execute(
                f"SELECT e.row_id, ifnull(e.{agent_log.CHANNEL}, ''), e.payload_json FROM events e WHERE "
                f"e.event_type_id = ? AND e.row_id > ? ORDER BY e.row_id", (found[0], kept.row)):
            kept.row = max(kept.row, int(row_id))
            payload: Any = agent_log.parsed(raw)
            if not is_object(payload):
                continue
            given: Any = payload.get("sender")
            text: Any = payload.get("text")
            if senders.is_sender(given) and isinstance(text, str):
                kept.by_channel.setdefault(str(channel), {})[said(text)] = cast(Sender, dict(given))
        if path:
            KEPT[(path, found[0])] = kept
        got = kept.by_channel
        wanted = got if channels is None else [c for c in set(channels) if c in got]
        return {c: dict(got[c]) for c in wanted}


def sender(text: Optional[str], delivered: Mapping[str, Sender]) -> Optional[Sender]:
    """Who the message `text` (an agent's message, its words as its harness's rules read them) is from: the Sender of
    its delivery (`delivered`: its channel's, `deliveries`), its words the same -- else, a message delivered before
    step 22.4b, what its envelope says; None: neither (the user's own, an app's)."""
    if text is None:
        return None
    got = delivered.get(said(text)) if delivered else None
    return dict(got) if got is not None else opened(text)


def senders_of(group: GroupId, asked: Mapping[str, Optional[str]]) -> Dict[str, Optional[Sender]]:
    """{channel: who its message is from (`sender`), or None} of each channel's message `asked` names -- the home's
    `asked` of each agent of `group` -- its deliveries read in one look."""
    wanted = {c: t for c, t in asked.items() if t}
    out: Dict[str, Optional[Sender]] = {c: None for c in asked}
    if not wanted:
        return out
    conn = store.group_db(group)
    try:
        delivered = deliveries(conn, wanted) if conn is not None else {}
    except sqlite3.Error:
        delivered = {}
    finally:
        if conn is not None:
            conn.close()
    for channel, text in wanted.items():
        out[channel] = sender(text, delivered.get(channel, {}))
    return out


__all__ = ["ALIASES", "ENVELOPE", "UPDATE", "deliveries", "opened", "said", "sender", "senders_of"]
