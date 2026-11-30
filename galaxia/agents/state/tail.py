"""The log's events in row order, after a row: what `state` follows (galaxia/agents/state/follow.py) -- read as the view
reads ag's tables, each database opened read-only.

    sources()                  the databases the home's events are in: [source] -- "" for the home's one database
                               (ag's `merged`), else each group's own, by its name (groups.py's `group_names`)
    opened(source)             one of them, read-only; None while it has no database
    newest_row(conn)           the newest row it holds (0: none)
    events_after(conn, after, limit, channels)
                               its events after row `after`, oldest first, `limit` at most -- of `channels` alone, if
                               given -- each as `state`'s `step` takes it: {row, type, at, agent, payload, read_id,
                               answer_id, text, hand_back}

Only what `step` reads of each is read: the payload of the types whose payload it reads (PAYLOADS), the kind and the
harness of a model call, the type of an answer's part, a user message's words (clipped) and whether it is a background
agent's report -- never a tool's output or what was read into a call.
"""

import json
import sqlite3
from typing import Any, Dict, List, Optional, Sequence

from galaxia.agents.store import home as paths
from galaxia.agents.store import db as store

from galaxia.agents.store import groups as store_groups
from galaxia.agents.store import log as agent_log
from galaxia.core.log import query  # the log's read schema: direct reads (step 19)
from galaxia.agents.model import event_types

HOME_SOURCE = ""
#: The types whose payload `step` reads whole: the records of the hook and of the harness's record, the platform's
#: actions and the runtime's facts.
PAYLOADS = (event_types.REPLY_END, event_types.CALL_FAILED, event_types.RECAP, event_types.SESSION_FILE,
            event_types.MESSAGE_QUEUED, event_types.MESSAGE_SENT, event_types.MESSAGE_WITHDRAWN,
            event_types.ASKED, event_types.ASK_SETTLED, event_types.TURN_STOPPED, event_types.TASK_STARTED,
            event_types.TASK_ENDED, event_types.TASK_ACTIVITY, event_types.CHAT_SENT,
            event_types.ANSWER_GIVEN, event_types.TERMINAL_INPUT, event_types.SESSION_MADE, event_types.SESSION_STATE,
            event_types.SESSION_DISCARDED)
WORDS_CHARS = 600
HAND_BACK = "%[Subagent hand-back]%"     # a background agent's report, which comes as a user message (home_index.py's)


def sources() -> List[str]:
    """The databases the home's events are in (module doc)."""
    return [HOME_SOURCE] if paths.merged() else store_groups.group_names()


def opened(source: str) -> Optional[sqlite3.Connection]:
    """The source's database, read-only; None while there is none."""
    return store.group_db(source or "home")


def newest_row(conn: sqlite3.Connection) -> int:
    if "events" not in agent_log.tables(conn):
        return 0
    return query.high_water(conn)


def events_after(conn: sqlite3.Connection, after: int, limit: int,
                 channels: Optional[Sequence[str]] = None, near: bool = False,
                 upto: Optional[int] = None) -> List[Dict[str, Any]]:
    """The events after row `after`, oldest first, `limit` at most; `channels`: theirs alone, by the channel's index
    (module doc) -- or, `near` (few rows after `after`, of every channel), by the rows' own order from there: the
    channel's index is read whole, every one of its events, whatever `after` is. To row `upto` at most (None: the
    newest). [] for a database with no channels."""
    if "events" not in agent_log.tables(conn):
        return []
    cols = agent_log.columns(conn, "events")
    if agent_log.CHANNEL not in cols:
        return []
    column = lambda name: f"e.{name}" if name in cols else "NULL"      # noqa: E731 - a column an older file lacks
    whole = ", ".join(f"'{t}'" for t in PAYLOADS)
    theirs = tuple(channels or ())
    plus = "+" if near else ""
    mine = f" AND ifnull({plus}e.{agent_log.CHANNEL}, '') IN ({', '.join('?' * len(theirs))})" if channels is not None else ""
    if channels is not None and not theirs:
        return []
    said = f"coalesce({column('p_words')}, e.text)"
    rows = conn.execute(
        f"SELECT e.row_id, t.name, e.inserted_at, e.{agent_log.CHANNEL}, "
        f"CASE WHEN t.name IN ({whole}) THEN e.payload_json "
        f"WHEN t.name = 'reply_part' THEN json_object('type', json_extract(e.payload_json, '$.type')) "
        f"WHEN t.name IN ('model_call', 'harness') THEN json_object('kind', json_extract(e.payload_json, '$.kind'), "
        f"'harness', json_extract(e.payload_json, '$.harness')) END, "
        f"CASE WHEN t.name = 'user_message' THEN substr({said}, 1, {WORDS_CHARS}) END, "
        f"CASE WHEN t.name = 'user_message' THEN ifnull(e.text, '') LIKE ? END, "
        f"{column('p_read_id')}, {column('p_answer_id')} "
        f"FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
        f"WHERE e.row_id > ?{' AND e.row_id <= ?' if upto is not None else ''}{mine} ORDER BY e.row_id LIMIT ?",
        (HAND_BACK, after, *([upto] if upto is not None else []), *theirs, limit)).fetchall()
    return [{"row": r[0], "type": r[1], "at": agent_log.seconds(r[2]), "agent": r[3], "payload": _payload(r[4]),
             "text": r[5], "hand_back": bool(r[6]), "read_id": r[7], "answer_id": r[8]} for r in rows]


def _payload(raw) -> Optional[dict]:
    if not raw:
        return None
    try:
        got = json.loads(raw)
    except ValueError:
        return None
    return got if isinstance(got, dict) else None
