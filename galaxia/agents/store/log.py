"""The log as the agent layer reads it (DESIGN.md, "Step 19b": the store): the names it gives the log's rows -- the
records, which are no conversation (the hooks', the harness's record's, the platform's, the runtime's, the apps'), the
channel's column, the conditions on a row that SQL is made of -- and what any read of ag's tables needs: a column's or
a table's presence, a row's time and payload, an event's readable words. Core's log is the file (galaxia/core/log/);
these are the agent layer's words for its rows.

    CHANNEL, RECORDS, APP_RECORDS, TOLD          the channel's column; the records' types; what is told an agent
    NOT_RECORD, BY_CHANNEL, TOLD_SQL, kept(tables, alias)
                                                 SQL: an event of the conversation; a channel's records by type on its
                                                 own index; what is told; an event not taken back (`_withdrawn`)
    columns(conn, table), tables(conn), channels_kept(conn), file_of(conn)
    seconds(value), parsed(raw), readable(payload_json)
    NOTHING_YET, HOME_SOURCE, say(line)          what a view says of a group with nothing stored; the home's one
                                                 database as a source; a line in the platform's log, once a minute
"""


import json
import sys
import time
from datetime import datetime, timezone
from typing import Dict, Optional


CHANNEL = "p_channel"          # the channel property's column (ag.ag_policies.tools.channel)
# A channel's events and reads are found by ifnull(CHANNEL, '') = ?, as ag's indexes on them have it (schema.index):
# by the bare column, SQLite cannot use them and reads every event of the gatherer.


#: The events a harness's hook records of a session besides its conversation (ag's
#: integrations/tools/ag_orchestrator/records.py) and the platform of what it did: read for what they say, never shown
#: as the conversation.
RECORDS = ("model_call", "reply_part", "reply_end", "call_failed", "recap", "name", "harness", "session_file", "asked",
           "ask_settled", "turn_stopped", "task_started", "task_ended", "task_activity", "message_queued", "message_sent",
           "message_withdrawn", "file_touched", "chat_sent", "answer_given", "terminal_input", "actor_message", "role",
           "group", "folder", "filed", "session_made", "session_state", "session_discarded")   # the runtime's: facts.py
#   ("folder" and "filed": the application's records of its list's folders, in the log until step 21's home move --
#   application_layer/server/folders/kept.py)
#: The apps' records: the app host's own of their instances and agents -- an instance opened, closed, named or moved to
#: another group, an agent attached or detached, told of what it may use, a tool call passed to an app, a notification
#: sent and settled (the application's galaxia_app names the same, its HOST_RECORDS: tests/test_platform_views_home.py
#: checks they agree) -- and each app's own types, named `<app>.<what>`: records like the harness's, never the
#: conversation.
APP_RECORDS = ("app_opened", "app_closed", "app_attached", "app_detached", "app_call", "app_notified",
               "app_notice_settled", "app_named", "app_regrouped", "app_access")
#: SQL: an event (`e`) that is the conversation, not a record.
NOT_RECORD = ("e.event_type_id NOT IN (SELECT event_type_id FROM event_types WHERE name IN ("
              + ", ".join(f"'{t}'" for t in RECORDS + APP_RECORDS) + ") OR instr(name, '.') > 0)")
#: SQL: an event (`e`) joined to its type (`t`) for one channel's records of a type, SQLite kept on the channel's index
#: (events_id) by the `+`. Joined on e.event_type_id itself it searches by type, through every channel's records newer
#: than the row asked for -- once per actor, so the list slowed with every record in the gatherer.
BY_CHANNEL = "t.event_type_id = +e.event_type_id"
#: What the agent is told, not what it says or is asked: an app's or a stream's message (`context_stream`), a change of
#: its environment (`environment_update`) -- kept in its channel until a model call of it carries them.
TOLD = ("environment_update", "context_stream")
TOLD_SQL = ", ".join(f"'{t}'" for t in TOLD)


def columns(conn, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


#: What an actor's views answer before its gatherer has stored anything: ag adds the channel's column
#: with the first event, so a gatherer made (`ag new`) whose first session has sent nothing has none.
NOTHING_YET = {"error": "Nothing stored yet. The session hasn't sent a message through ag."}


def channels_kept(conn) -> bool:
    return CHANNEL in columns(conn, "events")


def tables(conn) -> set:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def seconds(value) -> Optional[float]:
    """Seconds since the epoch, from an ISO time or a number; None if neither."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.timestamp()


def file_of(conn) -> str:
    return conn.execute("PRAGMA database_list").fetchone()[2]


HOME_SOURCE = ""                                     # the home's one database, as galaxia/agents/state/tail.py names it
_SAID: Dict[str, float] = {}                         # a line said -> when: each said at most once a minute


def say(line: str) -> None:
    if time.time() - _SAID.get(line, 0.0) >= 60.0:
        _SAID[line] = time.time()
        print(f"platform: {line}", file=sys.stderr, flush=True)


def parsed(raw):
    try:
        got = json.loads(raw) if raw else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None


def kept(tables: set, alias: str = "e") -> str:
    """A condition on the events row `alias`: not one the harness took back (ag's `_withdrawn`: stored for a call it
    hung up on, and not sent again -- Claude Code put the user's message back in its input box). Nothing for a file
    from before ag kept them."""
    return f" AND {alias}.row_id NOT IN (SELECT row_id FROM _withdrawn)" if "_withdrawn" in tables else ""


def readable(payload_json: Optional[str]) -> str:
    """The words in an event's payload, for one ag stores no text for (reasoning, an empty
    message): the text and thinking of its content blocks (pi's, Claude Code's), a codex
    item's summary or content; the payload itself when there are none; "" for none at all."""
    try:
        p = json.loads(payload_json) if payload_json else None
    except ValueError:
        return payload_json or ""
    if not isinstance(p, dict):
        return payload_json or ""
    words = []
    for key in ("content", "summary", "parts"):
        for block in p.get(key) or [] if isinstance(p.get(key), list) else []:
            if isinstance(block, dict):
                words += [block[k] for k in ("text", "thinking") if isinstance(block.get(k), str) and block[k].strip()]
    if words:
        return "\n\n".join(words)
    has_blocks = any(isinstance(p.get(k), list) for k in ("content", "summary", "parts"))
    return "" if has_blocks else payload_json
