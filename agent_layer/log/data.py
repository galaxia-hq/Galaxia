"""What the platform shows, read from the context manager's home -- every gatherer's
database, opened read-only, and ag's own logs -- as plain JSON-ready dicts.

    home()                        every gatherer and its agents (channels), with their
                                  status; the hook servers ag started
    agent(gatherer, channel)      one agent over time: each read's size (ag's own count,
                                  the provider's, the harness's limit), its rebuilds, its
                                  tasks and how many had begun by each read, its builds,
                                  and the Gatherer's model calls made for it; and
                                  every token it was sent across its calls, by kind; and
                                  what the user wrote to it as it worked (`typed`)
    read(gatherer, read_id)       what one read put in the agent's context, by kind
    context(gatherer, read_id)    every item of it, in order, with its text
    history(gatherer, channel, a, b)  the agent's own events from row a to b: a task's messages
    transcript(gatherer, channel, ...)  its conversation, each event as harness-free parts

An agent is a channel of a gatherer: one harness session (codex's thread, Claude Code's
session, ...), some of them started from the page (sessions.py); which harness, as its hook recorded it with each call
(`model_call`; a session from before, as its gatherer's old tables were copied: `harness`).

Its STATUS is agent_layer/state's: the reducer's state of it (step.py), read with the home (`_with_states`) -- with its
session's row, and what is seen of its process (the one that made its newest call, `_reads.pid`, or holds it open,
`_open`: `alive`, `since`, `holder`) and of the platform's terminal of it -- in the page's words (WORDS: CLOSED,
IDLE, RUNNING, BACKGROUND, ASKING, ERROR), with what it came of: `turn_over`, how its turn `stopped` (Esc, or its
harness's error), its calls `failing`, what it is `asking` (the fact asked, read whole: `ask_view`; or a dialog its
terminal shows, `shown_ask`), its `background` tasks, `taken_back` (the message Esc took back, `taken_back`), and
`running`: RUNNING or BACKGROUND, or a build running for it. Answered from the page (sessions.py's `answer`), its
`answer` says whether Claude Code's result for the call holds what was picked (`recorded`; None: no result yet).
Its `last` is its latest activity: a call (its read), or an
answer to one, recorded as it came (`reply_part`, `reply_end`) -- the reply that ends a turn among them, which no
call stores until the user writes again -- what the page compares with when the reader last
looked at it, to show it FINISHED. Not the events stored: a side call of Claude Code's (a recap, a prompt
suggestion) stores the conversation's -- the reply that ended the turn among them, minutes after it came --
which is no activity of the agent's; only an agent with no reads (a history loaded whole) goes by its newest
event. A REBUILD is a
read whose context comes from another build than the agent's read before it: the condensed
history was replaced.

A BACKGROUND TASK is one the harness started and went on without (`background`): a command run in the
background, an agent, a monitor, a workflow. Its hook records that it started (`task_started`: its tool's result
said so, or a SendMessage resumed an agent; codex's, its rollout), its signs of life (`task_activity`: its output
growing, a monitor's event, an agent waiting on its own background work) and its end (`task_ended`: a notification
with a status, an agent's report handed back, TaskStop's result, a monitor that expired) -- which of them still run is
the reducer's to say.

Each read has these sizes: `sent_tokens`, ag's own count of everything it sent (what the
read returned, `_read_items`, added up, by the sizes stored now -- what read() breaks down);
`preamble_tokens`, its count of what the harness sent besides (None: not recorded);
`recorded_tokens`, ag's count of all the call sent, preamble included, as the read log kept it
at the call (`_reads.sent_tokens`, less what the harness left out; None: not kept) -- what ag
believed then, which a size set since (a provider's count, a thinking block no longer sent and
set to 0) does not change; `est_tokens`, the
policy's count of it against its budget (which leaves out the agent's preamble and the
sections' fixed overview); and `real_tokens`, the provider's count. A database written
before a column existed reads as None there. Nothing here writes anything.
"""

import bisect
import glob
import json
import os
import re
import sqlite3
import sys
import threading
import time
import zlib
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from home_kit import home as paths
from agent_layer.coordination import folders, gatherer_folders, placement
from agent_layer.runtime import answers, merges, sessions
from agent_layer.state import live
from home_kit import store
import harness_kit
from harness_kit import USERS, Kind
from harness_kit.base import output_of as _output  # noqa: F401 - a tool result's words, as files.py reads them

RUNNING_SECONDS = 120          # (no longer decides anything; kept for the page's older copies)
RUNNING, IDLE, CLOSED, BACKGROUND, ASKING, ERROR = "running", "idle", "closed", "background", "asking", "error"
ASK_CHARS = 4000               # the most of a question's words `ask_view` returns
PLAN_CHARS = 20000             # the most of a plan it returns
#: A call the harness hung up on before its answer was through, as ag's hook server reports it (its HUNG_UP: nginx's
#: "client closed request"): the user stopped it (Esc) -- not a failure.
HUNG_UP = 499
ERROR_CHARS = 2000             # the most of an error's words it returns
#: An answer's stop reason, as the provider gives it: the turn goes on (a tool to run, a paused
#: turn, or ag's "streaming": the parts of an answer complete while the rest still streams), or is
#: over. Any other (Codex's `completed` on every answer, none) tells nothing: its last event does.
STREAMING = "streaming"
GOES_ON = {"tool_use", "pause_turn", STREAMING}
OVER = {"end_turn", "stop_sequence", "max_tokens", "refusal"}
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
#: What the harness's own record of a session says (its file: Claude Code's under its projects folder, codex's
#: rollout), as the hook records it while it follows the record (ag's session_files.py; harness_kit's Facts): the
#: record followed (`session_file`), then a fact per thing the record says that no model call carries.
FACTS = ("session_file", "message_queued", "message_sent", "message_withdrawn", "asked", "ask_settled", "turn_stopped",
         "task_started", "task_ended", "task_activity")
FACTS_READ = 400               # the newest of an actor's facts read for its status
#: A background task's signs of life, recorded every few seconds while its output grows: read apart from its other facts
#: (the newest ACTIVITY_READ), so that a task left running never pushes its own start, or what is asked, out of FACTS_READ.
ACTIVITY, ACTIVITY_READ = "task_activity", 200
MESSAGES_READ = 200            # the newest of its messages' facts read for what the user wrote as it worked
SENT_SECONDS = 30.0            # a message sent from the queue: shown as written until ag stores it, at most this long
PROMPT_SECONDS = 120.0         # one sent between turns: the same
CHAT_SECONDS = 60.0            # one sent from Chat the harness has not had: shown as pending at most this long
GROUP_TITLES: Callable[[], Dict[str, str]] = dict   # the user's titles of groups, {group: title}: the application's,
#                                                   given at build (agent_layer/api/application.py's `group_titles`)
COORDINATOR_NAME = "Coordinator agent"   # a coordinator agent's name where its node's is not known (coordinators.py's `names`)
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


def members(conn, gatherer: str) -> Optional[set]:
    """The channels of `gatherer` in its database: None -- every one -- while each gatherer has a database of its own;
    in the home's one database (ag's `paths.merged`), those whose latest `group` record names it (placement.py)."""
    if not paths.merged():
        return None
    return placement.of(conn).members(gatherer)


ALONE = placement.ALONE          # an actor on its own: its group of one (groups.py's `alone`)


def groups_now() -> Dict[str, Any]:
    """In the home's one database: {channel: its group now} (coordination.py's watches); {} before."""
    return dict(placement.now().groups)


def alone_names() -> List[str]:
    """In the home's one database, the groups of one of the actors on their own (`self:<channel>`); [] before."""
    return placement.now().alone()


def changed() -> Dict[str, float]:
    """In the home's one database: {group: when what it holds last changed} (placement.py's `changed`). The list hides
    a group with nothing for a week only once this is a week old too, so one just changed -- its actors all long idle --
    stays in view. {} before."""
    return dict(placement.now().changed)


def _columns(conn, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


#: What an actor's views answer before its gatherer has stored anything: ag adds the channel's column
#: with the first event, so a gatherer made (`ag new`) whose first session has sent nothing has none.
NOTHING_YET = {"error": "Nothing stored yet. The session hasn't sent a message through ag."}


def _channels_kept(conn) -> bool:
    return CHANNEL in _columns(conn, "events")


def _tables(conn) -> set:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _seconds(value) -> Optional[float]:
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


def gatherer_names(every: bool = False) -> List[str]:
    """The home's groups, by name: each a directory of ag's holding a database or a config -- but those merged into
    another (merges.py), unless `every`."""
    root = paths.gatherers_dir()
    if not os.path.isdir(root):
        return []
    gone = set() if every else set(merges.stored())
    return sorted(n for n in os.listdir(root)                 # a database, or a config: made, no session yet
                  if n not in gone and any(os.path.exists(os.path.join(root, n, f)) for f in ("context.db", "gatherer.toml")))


def _made(gatherer: str) -> Optional[float]:
    """When the gatherer's config was written: when it was made, for one no session has run in yet."""
    try:
        return os.path.getmtime(os.path.join(paths.gatherer_dir(gatherer), "gatherer.toml"))
    except OSError:
        return None


def _policy(gatherer: str) -> Optional[str]:
    try:
        with open(os.path.join(paths.gatherer_dir(gatherer), "gatherer.toml"), encoding="utf-8") as fh:
            for line in fh:
                if line.strip().startswith("policy"):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return None


def _running_builds(conn) -> set:
    if "_builds" not in _tables(conn):
        return set()
    return {r[0] for r in conn.execute("SELECT channel_key FROM _builds WHERE status = 'running'")}


def _hook_servers() -> List[dict]:
    try:
        return paths.hook_servers()
    except Exception:  # noqa: BLE001 - the platform shows what it can
        return []


def home(started: Optional[List[dict]] = None, kept: Optional["Kept"] = None,
         app_record_types: Sequence[str] = ()) -> dict:
    """Every gatherer and its agents, each newest created first (`created`: its first event), and
    the hook servers ag started, the folders the actors and the gatherers are kept in (folders.py,
    gatherer_folders.py), and what each harness is (`harness_info`). With each gatherer read, the records of
    `app_record_types` the app host kept of its app instances (`app_records`, as the function of that name reads
    them), which the application reads their state from. What is the reader's own -- the gatherers they hid and
    named, the actors they saved, put in tasks and last looked at, the apps' notifications, the avatars -- is the
    application's, which folds it in (application_layer/server/views/home.py).
    `started` is the sessions started from the page (sessions.py's `list`; else its table, read):
    each one's agent carries it as `session`, and one with no events yet -- its gatherer perhaps
    not made yet -- is listed all the same. `kept`: the agents as read before, read again only as far as
    they changed (`Kept`); else every agent is read."""
    now = time.time()
    gatherers = []
    started = sessions.stored() if started is None else started
    named: Dict[str, Dict[str, dict]] = {}   # the names of sessions started here with no message yet, which `_agents` lists not
    theirs: Dict[str, set] = {}          # each group's sessions started here
    stored: Dict[str, Dict[str, dict]] = {}   # and its stored answers (`answers_given`)
    for s in started:
        theirs.setdefault(s["gatherer"], set()).add(s["session_id"])
    read = _Reading()
    try:
        place = read.placement()
        lone = place.alone()             # each actor on its own: a group of one, listed as one (`alone`)
        names = gatherer_names() + lone
        for name in names:
            try:
                conn = read.conn(name)
            except sqlite3.Error as exc:
                gatherers.append({"name": name, "policy": _policy(name), "error": str(exc), "agents": [], "last": None})
                continue
            if conn is None:             # made (`ag new`), no session has run in it yet
                gatherers.append({"name": name, "policy": _policy(name), "agents": [], "last": None})
                continue
            try:
                agents = kept.agents(conn, name, now) if kept is not None else _agents(conn, now, members(conn, name))
                if theirs.get(name, set()) - {a["channel"] for a in agents}:
                    named[name] = read.names(conn)
                if name in theirs:
                    stored[name] = read.answers(conn)
                records = read.app_records(conn, name, app_record_types)
            except sqlite3.Error as exc:
                gatherers.append({"name": name, "policy": _policy(name), "error": str(exc), "agents": [], "last": None})
                continue
            gatherers.append({"name": name, "policy": _policy(name), "agents": agents, "app_records": records,
                              "last": max((a["last"] or 0 for a in agents), default=0) or None,
                              **({"alone": True} if name in lone else {})})
    finally:
        read.close()
    _with_started(gatherers, started, now, named, newest=kept is not None, stored=stored)
    changes = dict(place.changed)        # when what each holds last changed: an actor or a folder moved in or out, ...
    for g in gatherers:
        if g["name"] in changes:
            g["changed"] = changes[g["name"]]
    # an actor on its own with nothing to list: one started on its own, its record in, then forgotten before its first
    # message (sessions.py's `discard`) -- its group of one stays named in the database, but holds no one
    gatherers = [g for g in gatherers if not (g.get("alone") and not g["agents"])]
    wakes = {}                           # the actors whose status changes at a time of their own, with nothing written
    running = {}                         # and the processes seen running: watched, rung once one ends (`Kept`)
    for g in gatherers:
        for a in g["agents"]:
            wake, process = a.pop("wake", None), a.pop("watch", None)
            if wake:
                wakes[(g["name"], a["channel"])] = wake
            if process:
                running[(g["name"], a["channel"])] = process
    live.wake_at(wakes)
    if kept is not None:
        live.watch_processes(running)
    for g in gatherers:                  # when it was made: its first event, else its config's time
        g["created"] = min((a["created"] for a in g["agents"] if a.get("created")), default=None) or _made(g["name"])
    gatherers.sort(key=lambda g: g.get("created") or 0, reverse=True)
    return {"home": paths.GALAXIA, "merged": paths.merged(), "now": now, "running_seconds": RUNNING_SECONDS, "gatherers": gatherers,
            "hook_servers": _hook_servers(), "folders": folders.stored(), "gatherer_folders": gatherer_folders.stored(),
            "places": folders.places(), "harness_info": harness_info(), "harness_default": harness_kit.DEFAULT}


class _Reading:
    """What one read of the home opens and works out once, not once a group: each database it reads, opened once (in
    the home's one database every group's is the one file), its placement (placement.py's: each group's members, its
    app instances, the groups of one), each channel's name (`_names`, for the sessions with no message yet), its
    sessions' stored answers (`answers_given`) and its app records (`app_records`), read once and handed each group its
    own. In no transaction of its own: the index begins each read's under its lock (home_index.py's `agents`) -- one
    begun before it may be older than what another read caught the index up to, which the index's check takes for a
    database made again, and reads from its start."""

    def __init__(self):
        self.opened: Dict[str, Optional[sqlite3.Connection]] = {}
        self.failed: Dict[str, sqlite3.Error] = {}
        self.named: Dict[str, Dict[str, dict]] = {}
        self.stored: Dict[str, Dict[str, dict]] = {}
        self.records: Dict[str, Dict[Optional[str], List[dict]]] = {}

    def conn(self, gatherer: str) -> Optional[sqlite3.Connection]:
        """The gatherer's database, read-only; None while it has none. sqlite3.Error: it could not be opened (tried
        once: each group of it told the same)."""
        path = paths.db_path(gatherer)
        if path in self.failed:
            raise self.failed[path]
        if path not in self.opened:
            try:
                conn = store.gatherer(gatherer)
            except sqlite3.Error as exc:
                self.failed[path] = exc
                raise
            self.opened[path] = conn
        return self.opened[path]

    def placement(self) -> "placement.Placement":
        """The home's one database's placement (placement.py's `now`, on the read's connection); NONE before."""
        if not paths.merged():
            return placement.NONE
        try:
            conn = self.conn("")
        except sqlite3.Error:
            return placement.now()             # (raises as `now` does)
        return placement.of(conn) if conn is not None else placement.NONE

    def names(self, conn) -> Dict[str, dict]:
        key = _file(conn)
        if key not in self.named:
            self.named[key] = _names(conn, _tables(conn))
        return self.named[key]

    def answers(self, conn) -> Dict[str, dict]:
        key = _file(conn)
        if key not in self.stored:
            self.stored[key] = answers_given(conn)
        return self.stored[key]

    def app_records(self, conn, gatherer: str, types: Sequence[str]) -> List[dict]:
        """`app_records(conn, gatherer, types)`: the database's read once, each group handed its instances'."""
        if not types:
            return []
        key = _file(conn)
        if key not in self.records:
            merged = paths.merged()
            apps = placement.of(conn).apps if merged else {}
            by: Dict[Optional[str], List[dict]] = {}
            for r in app_records(conn, None, types):
                if merged:
                    group = apps.get(r["instance"]) if r["instance"] else None
                    if group is not None:
                        by.setdefault(group, []).append(r)
                else:
                    by.setdefault(None, []).append(r)
            self.records[key] = by
        return list(self.records[key].get(gatherer if paths.merged() else None, ()))

    def close(self) -> None:
        for conn in self.opened.values():
            if conn is not None:
                conn.close()
        self.opened.clear()


def _file(conn) -> str:
    return conn.execute("PRAGMA database_list").fetchone()[2]


_HARNESS_INFO: Optional[Dict[str, dict]] = None


def harness_info() -> Dict[str, dict]:
    """What the page shows of each harness harness_kit knows, by its name -- the page names none itself:
        label       its name, for a person
        mark        its mark, an SVG (harness_kit/marks/<name>.svg); None: it has none
        runs        whether a session can be started on it from here (its `command`): Chat may message one
        fullscreen  the screen its terminal runs in: its full screen, else its classic one, scrolled by the page
        stopped     how its terminal says a turn stopped short (`stopped_says`)
        ask_says    how a reader answers what it asks: its words, the ways to take a plan (`ask_says`)
        asks_shown_again  whether a terminal opened after it asked still asks it (`asks_shown_again`): else what it
                    asked is answered in a message, not from the page
        reply_block a block its model writes in a reply that its terminal draws apart, as a card (`reply_block`)
        mcp         whether a run of it can be given an MCP server's tools (`mcp_args`): a DocWriter's, a Browser's
        memory_folder  where it keeps its memory of a directory, a pattern of the folder's path (`memory_folder`)
        saves       what History can save where it reads it, by kind (`saves`)
    Read once: what harness_kit says does not change while the platform runs."""
    global _HARNESS_INFO
    if _HARNESS_INFO is None:
        _HARNESS_INFO = {n: {"label": h.label or n, "mark": h.mark(), "runs": h.runs_in_terminal,
                             "fullscreen": h.fullscreen, "stopped": dict(h.stopped_says), "ask_says": dict(h.ask_says),
                             "asks_shown_again": h.asks_shown_again,
                             "reply_block": h.reply_block, "mcp": h.mcp_args("x", "http://x") is not None,
                             "memory_folder": h.memory_folder, "saves": dict(h.saves)}
                         for n, h in harness_kit.HARNESSES.items()}
    return _HARNESS_INFO


def actors(gatherer: str, channels: set, started: List[dict]) -> List[dict]:
    """The agents `channels` of `gatherer`, each as home() has it, with `started`'s sessions of them (sessions.py's
    `list`) -- read for them alone, so at a small part of its cost; nothing is watched from it from now on (home()'s
    wakes stay as they were). sqlite3.Error: the gatherer's database could not be read."""
    now = time.time()
    conn = store.gatherer(gatherer)
    try:
        agents = _indexed(conn, now, set(channels)) if conn is not None else []
    finally:
        if conn is not None:
            conn.close()
    g = [{"name": gatherer, "agents": agents, "last": None}]
    _with_started(g, [s for s in started if s["gatherer"] == gatherer and s["session_id"] in channels], now)
    for a in g[0]["agents"]:                     # what home() would watch: not from here
        a.pop("wake", None)
        a.pop("watch", None)
    return g[0]["agents"]


def agent_now(gatherer: str, channel: str, started: List[dict]) -> Optional[dict]:
    """The agent's record as home() lists it -- `actors`' read of it alone, with `started`'s sessions of it -- or None:
    the gatherer lists no such agent. What AgentAPI's agent_now makes its AgentNow of. sqlite3.Error: the gatherer's
    database could not be read."""
    return next(iter(actors(gatherer, {channel}, started)), None)


def has_conversation(gatherer: str, channel: str) -> bool:
    """Whether `gatherer` holds a conversation of the agent `channel`: a model call of it (`_reads`), or an event of its
    conversation. What it was only told (TOLD: an app's notes of what the user does in it, written before its first
    call) and the records of it (its name, its app attached) are none. sqlite3.Error: the database could not be read."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return False
    try:
        if CHANNEL in _columns(conn, "_reads") and conn.execute(
                f"SELECT 1 FROM _reads WHERE ifnull({CHANNEL}, '') = ? LIMIT 1", (channel,)).fetchone():
            return True
        if CHANNEL not in _columns(conn, "events"):
            return False
        return conn.execute(f"SELECT 1 FROM events e WHERE ifnull(e.{CHANNEL}, '') = ? AND {NOT_RECORD} "
                            f"AND e.event_type_id NOT IN (SELECT event_type_id FROM event_types WHERE name IN ({TOLD_SQL})) "
                            f"LIMIT 1", (channel,)).fetchone() is not None
    finally:
        conn.close()


def gatherer_actors(gatherer: str, started: List[dict]) -> List[dict]:
    """Every agent of `gatherer`, each as home() has it, with `started`'s sessions of it (sessions.py's `list`) -- the
    gatherer read alone; nothing is watched from it from now on (home()'s wakes stay as they were). [] for a gatherer
    with no database yet but for its sessions started here. sqlite3.Error: its database could not be read."""
    now = time.time()
    conn = store.gatherer(gatherer)
    named: Dict[str, Dict[str, dict]] = {}
    try:
        agents = _indexed(conn, now, members(conn, gatherer)) if conn is not None else []
        mine = [s for s in started if s["gatherer"] == gatherer]
        if conn is not None and {s["session_id"] for s in mine} - {a["channel"] for a in agents}:
            named[gatherer] = _names(conn, _tables(conn))
    finally:
        if conn is not None:
            conn.close()
    g = [{"name": gatherer, "agents": agents, "last": None}]
    _with_started(g, mine, now, named)
    for a in g[0]["agents"]:                     # what home() would watch: not from here
        a.pop("wake", None)
        a.pop("watch", None)
    return g[0]["agents"]


def _indexed(conn, now: float, only: Optional[set]) -> List[dict]:
    """The agents `only` of `conn`'s database (None: every one), as `_agents` reads them: from its index (home_index.py),
    caught up first -- what the database's size no longer costs."""
    from agent_layer.log import home_index
    return home_index.of(conn).agents(conn, only, now)


class Kept:
    """The home's agents, kept between its reads (home()'s `kept`): each database's index (home_index.py), brought up to
    date at every read from the rows written since -- by row id, so a notification lost delays a change and never loses
    it -- and told by ag's notifications only of what changes in place with no new row: a read's sizes counted after its
    call (ag's "counts", which names the read, not its channel). Nothing is read whole again for what time alone
    changes: each recorded process's liveness is asked at every read, and the processes seen running are watched
    (live.py's `watch_processes`), which rings once one ends; a turn gone stale is the reducer's, rung at its time
    (`wake_at`). Only what ag records of each agent is kept: nothing of the reader's own (what they hid, named, saved or
    looked at: the application's, read with every home) nor the apps' records, read with every home too."""

    def changed(self, gatherer: Optional[str], channel: Optional[str], what: str = "", row: Optional[int] = None) -> None:
        """Something of `gatherer` (its directory's name; None: any) changed, for `channel` (None: not named) -- `what`
        ag wrote, `row` its row (ag/ag_tools/notify.py's)."""
        if what == "counts":
            from agent_layer.log import home_index
            home_index.counted(paths.db_path(gatherer) if gatherer else None, channel, row)

    def agents(self, conn, gatherer: str, now: float) -> List[dict]:
        """The gatherer's agents as `_agents` reads them, newest created first: the caller's to change. sqlite3.Error:
        its database could not be read."""
        from agent_layer.log import home_index
        return home_index.of(conn).agents(conn, members(conn, gatherer), now)


def _with_started(gatherers: List[dict], started: List[dict], now: Optional[float] = None,
                  named: Optional[Dict[str, Dict[str, dict]]] = None, newest: bool = False,
                  stored: Optional[Dict[str, Dict[str, dict]]] = None) -> None:
    """Each session started here on its agent (`session`); one with no message yet listed all the same, with the name
    the reader gave it (`named`: {gatherer: _names}), if any. Then every agent's status (`_with_states`). `newest`: the
    home's index was caught up by this read (home()'s, with a `Kept`), so what an answer became is looked for again
    only in an agent written to since it was last looked for (`answer_result`'s `newest`). `stored`: each
    gatherer's stored answers, read for all its sessions at once ({gatherer: answers_given}); else each session's
    read for it (`_answer_given`)."""
    now = time.time() if now is None else now
    by_name = {g["name"]: g for g in gatherers}
    from agent_layer.coordination import coordinators  # here: it reads this module's
    crews = coordinators.names(started, GROUP_TITLES() or {})    # each coordinator agent named after its node:
    #                                                               "Figures coordinator"; over a group, its title
    for s in started:
        g = by_name.get(s["gatherer"])
        if g is None:                    # a new gatherer: ag makes it on the session's first call -- or an actor's
            #                              group of one, started on its own before its record is in (groups.py's)
            g = by_name[s["gatherer"]] = {"name": s["gatherer"], "policy": None, "agents": [], "last": None,
                                          **({"alone": True} if str(s["gatherer"]).startswith(ALONE) else {})}
            gatherers.append(g)
        a = next((x for x in g["agents"] if x["channel"] == s["session_id"]), None)
        if a is None:
            a = {"channel": s["session_id"], "events": 0, "last_event": None, "reads": 0, "last_read": None,
                 "cwd": s["cwd"], "tasks": 0, "est_tokens": None, "real_tokens": None, "limit_tokens": None,
                 "sent_tokens": None, "harness": s["harness"], "last_user_message": None, "recap": None,
                 "name": ((named or {}).get(s["gatherer"]) or {}).get(s["session_id"]),
                 "created": None, "last": _seconds(s["created_at"]), "building": False}
            g["agents"].append(a)
        a["session"] = s
        if s.get("role"):                        # a coordinator agent: named after its node unless the reader named it
            a["role"] = s["role"]
            if s.get("over"):                    # the node it is over (coordinators.py); none: its group
                a["over"] = s["over"]
            if s["role"] == sessions.COORDINATOR and (a.get("name") or {}).get("by") != "user":
                a["name"] = {"text": crews.get(s["session_id"], COORDINATOR_NAME), "by": "platform"}
        given = s.get("answer") or (stored[s["gatherer"]].get(a["channel"]) if stored and s["gatherer"] in stored
                                    else _answer_given(s["gatherer"], a["channel"]))   # kept, should it restart
        if given:                                # the last answer typed from the page: what the harness made of it
            row = _newest_row(s["gatherer"], a["channel"]) if newest else None
            result = answer_result(s["gatherer"], a["channel"], given["call"], newest=row)
            a["answer"] = {**given, "result": _clip(result, ASK_CHARS) if result else None,
                           "recorded": answers.recorded(result, given.get("expect") or [])}
        if a.get("holder") and paths.runs_under(a["holder"]["pid"], s.get("pid")):
            a["holder"]["platform"] = True          # the platform's own agent or terminal (or a process under it)
        a["created"] = min((x for x in (a["created"], _seconds(s["created_at"])) if x), default=None)
    _with_states(gatherers, now)
    for g in gatherers:                  # newest created first, as `_agents` has them
        for a in g["agents"]:
            a["chattable"] = chattable(a)
            g["last"] = max(g["last"] or 0, a["last"] or 0) or None
        g["agents"].sort(key=lambda a: a.get("created") or 0, reverse=True)


#: The page's word for each status of the reducer's (agent_layer/state/step.py): a session starting is at work, a turn
#: stopped (Esc, cut off) or a session that could not start is idle -- `stopped` says how.
WORDS = {"starting": RUNNING, "running": RUNNING, "background": BACKGROUND, "asking": ASKING, "idle": IDLE,
         "stopped": IDLE, "failed": IDLE, "error": ERROR, "closed": CLOSED}


def _with_states(gatherers: List[dict], now: float) -> None:
    """Each agent's status, as the reducer has it (agent_layer/state: its state read now, with its session's row and
    what is seen of its process and terminal -- step.py's `as_read`), in the words the page reads (`_with_state`). The
    states of each database's agents read once."""
    from agent_layer.state import follow
    merged = paths.merged()
    by_source: Dict[str, List[Tuple[str, dict]]] = {}
    for g in gatherers:
        for a in g["agents"]:
            by_source.setdefault(HOME_SOURCE if merged else g["name"], []).append((g["name"], a))
    for source, agents in by_source.items():
        try:
            states = follow.states(source, {a["channel"] for _, a in agents}, now)
        except Exception as exc:  # noqa: BLE001 - the home read all the same, its statuses as nothing of them read
            states = {}
            _say(f"the statuses of {source or 'the home'}'s agents not read: {exc!r}")
        opened: List[Optional[sqlite3.Connection]] = []   # its database, opened once a status names what only it says
        #                                                     in full: what is asked, the message Esc took back

        def database(group=agents[0][0]) -> Optional[sqlite3.Connection]:
            if not opened:
                opened.append(store.gatherer(source or group))
            return opened[0]
        try:
            for _, a in agents:
                _with_state(a, states.get(a["channel"]), now, database)
        finally:
            if opened and opened[0] is not None:
                opened[0].close()


HOME_SOURCE = ""                                     # the home's one database, as agent_layer/log/tail.py names it
_SAID: Dict[str, float] = {}                         # a line said -> when: each said at most once a minute


def _say(line: str) -> None:
    if time.time() - _SAID.get(line, 0.0) >= 60.0:
        _SAID[line] = time.time()
        print(f"platform: {line}", file=sys.stderr, flush=True)


def _with_state(a: dict, state, now: float, database: Callable[[], Optional[sqlite3.Connection]]) -> None:
    """The agent's status fields from its state (agent_layer/state/step.py's; None: nothing of it read): `status` (in
    the page's words, WORDS), `turn_over`, `stopped` (how its turn stopped: {kind "interrupted" or "error", at, text,
    status}), `failing` (its calls failing: {at, first, attempts, status, error, retrying}), `asking` (what it waits
    on the user for, as `ask_view` or `shown_ask` has it), `background` (its tasks that still run, each with `active`,
    its last sign of life), `running` (at work, or a build running for it), `taken_back` (the message Esc took back,
    `taken_back`'s), `wake` (when the clock alone changes it); and `state`, the state's own words of what the status
    came of (AgentAPI's AgentNow: Chat's view takes them from here, not a reducer of its own) -- {code (its StatusCode),
    cut_off (how its turn was cut off: "esc", "closed"), cut (when its newest call was hung up on, as its turn ran),
    stop (how its record says the turn stopped, where that ended it), takes_back (its harness puts a message Esc stopped
    before any of its answer back in its box: `esc_takes_back`), queue_ends (the messages its harness holds go with
    its process: `queue_ends_with_process`)} -- of the harness its calls named, None where none did."""
    from agent_layer.state import step as reducer
    s = a.get("session")
    outside = reducer.Outside(alive=a.get("alive"), since=a.get("since"),
                              dialog=shown_ask(s.get("shown"), s.get("harness"), now) if s else None,
                              queued=bool(s and s.get("queued")))
    got, why = reducer.as_read(state, a["channel"], now, s, outside)
    a["status"] = WORDS[got.status.value]
    runs_on = harness_kit.get(a.get("harness") or "")             # (its harness's, where its calls named one)
    a["state"] = {"code": got.status.value, "cut_off": got.stopped, "cut": why.cut,
                  "stop": dict(why.stop) if why.stop else None,
                  "takes_back": bool(runs_on and runs_on.esc_takes_back),
                  "queue_ends": bool(runs_on and runs_on.queue_ends_with_process)}
    a["turn_over"] = why.turn_over
    stop = why.stop
    a["stopped"] = {"kind": stop["how"], "at": stop["at"], "text": stop["error"], "status": stop["status"]} \
        if stop and stop["how"] in ("error", "interrupted") else None
    if why.cut is not None and not (a["stopped"] and a["stopped"]["kind"] == "interrupted"):
        a["stopped"] = {"kind": "interrupted", "at": why.cut}   # its coming changes the actor, and the page's Chat
        #                                                          loads the turn it marks again
    a["failing"] = dict(why.trouble) if why.trouble else None
    a["asking"] = _ask_of(why.ask, a.get("harness"), database)
    a["background"] = [{"id": key, "kind": t.get("kind"), "label": t.get("label"), "started": t.get("started"),
                        "output": t.get("output"), "event": t.get("event"), "event_at": t.get("event_at"),
                        "written": t.get("written"), "active": t.get("active")} for key, t in why.tasks]
    a["running"] = bool(a.get("building")) or a["status"] in (RUNNING, BACKGROUND)
    a["taken_back"], wake = None, got.due
    h = harness_kit.get(a.get("harness") or harness_kit.DEFAULT)
    conn = database() if why.cut is not None and h and h.esc_takes_back else None
    if conn is not None:
        try:
            a["taken_back"], back = taken_back(conn, a["channel"], _tables(conn), record_of(conn, a["channel"]), now)
        except sqlite3.Error:
            back = None
        wake = min(x for x in (wake, back) if x) if (wake or back) else None
    if wake:
        a["wake"] = wake


def _ask_of(ask: Optional[dict], harness: Optional[str],
            database: Callable[[], Optional[sqlite3.Connection]]) -> Optional[dict]:
    """What an ask of the reducer's (step.py's `Why.ask`) asks, for the page: a dialog as its terminal shows it
    (`shown_ask`'s); else the `asked` fact it was remembered from, read whole (`ask_view`) -- a question or permission
    its turn waits on, a question asked as it goes on, the plan its turn proposed; None: nothing asked."""
    if not ask:
        return None
    if ask.get("dialog"):
        return {k: v for k, v in ask.items() if k not in ("wait", "dialog")}
    f, conn = None, database() if ask.get("row") is not None else None
    if conn is not None:
        try:
            r = conn.execute("SELECT payload_json FROM events WHERE row_id = ?", (ask["row"],)).fetchone()
        except sqlite3.Error:
            r = None
        f = _json(r[0]) if r else None
    f = f or {"call": ask.get("call"), "kind": ask.get("kind"), "at": ask.get("at")}
    if ask.get("offer"):
        return ask_view({"kind": "plan", "call": f.get("call"), "at": f.get("at"), "plan": f.get("plan") or ""}, harness)
    return ask_view({**f, "kind": f.get("kind") or ask.get("kind") or "question", "async": not ask.get("wait")}, harness)


def chattable(a: dict) -> bool:
    """Whether the page may message the agent: a session of a harness the platform runs (sessions.py's
    HARNESSES), with a directory to resume it in, that no other process has open (its `holder`, else the
    process its last call named) -- the platform's own agent or terminal aside, and any process under it
    (codex's real codex, under its wrapper)."""
    if a.get("harness") not in (*sessions.HARNESSES, None) or not (a.get("cwd") or a.get("session")):
        return False
    held = a.get("holder")
    if held:
        return bool(held.get("platform"))
    return a.get("alive") is not True or bool(a.get("session") and paths.runs_under(a.get("pid"), a["session"].get("pid")))


def _agents(conn, now: float, only: Optional[set] = None) -> List[dict]:
    """The gatherer's agents (`only`: those channels of them alone)."""
    if CHANNEL not in _columns(conn, "events"):
        return []
    sizes = [c for c in ("est_tokens", "real_tokens", "limit_tokens") if c in _columns(conn, "_reads")]
    out: Dict[str, dict] = {}
    asked = tuple(only or ())                        # by ifnull(channel, ''), as ag's indexes have it: not every event read
    which = lambda e: "" if only is None else f" AND ifnull({e}{CHANNEL}, '') IN ({', '.join('?' * len(asked))})"  # noqa: E731
    for r in conn.execute(f"SELECT {CHANNEL} AS ch, count(*) AS n, min(inserted_at) AS first, max(inserted_at) AS last FROM events e "
                          f"WHERE {CHANNEL} IS NOT NULL AND {NOT_RECORD}{which('e.')} GROUP BY {CHANNEL}", asked):
        out[r["ch"]] = {"channel": r["ch"], "events": r["n"], "created": _seconds(r["first"]), "last_event": _seconds(r["last"]), "reads": 0,
                        "last_read": None, "cwd": None, "tasks": 0, "est_tokens": None, "real_tokens": None,
                        "limit_tokens": None, "sent_tokens": None, "pid": None, "alive": None}
    if CHANNEL in _columns(conn, "_reads"):
        cols = _columns(conn, "_reads")
        for r in conn.execute(f"SELECT {CHANNEL} AS ch, count(*) AS n, max(read_at) AS last FROM _reads WHERE 1{which('')} "
                              f"GROUP BY {CHANNEL}", asked):
            if r["ch"] in out:
                out[r["ch"]].update(reads=r["n"], last_read=_seconds(r["last"]))
        cwd = "p_cwd" in cols
        process = [c for c in ("pid", "pid_started") if c in cols]
        for ch, a in out.items():
            last = conn.execute(f"SELECT {', '.join(['read_id'] + sizes + (['p_cwd'] if cwd else []))} FROM _reads "
                                f"WHERE ifnull({CHANNEL}, '') = ? ORDER BY read_id DESC LIMIT 1", (ch,)).fetchone()
            if last is not None:
                a.update({k: last[k] for k in sizes}, cwd=last["p_cwd"] if cwd else None,
                         sent_tokens=_sent(conn, last["read_id"]))
            if len(process) == 2:                    # the newest call that named its process
                a.update(_called_from(conn, ch))
    for ch, held in _holders(conn).items():          # which process has each session open (ag's launcher, its calls)
        if ch in out:
            out[ch].update(held)
    if "tasks" in _tables(conn):
        for r in conn.execute("SELECT channel_key AS ch, count(*) AS n FROM tasks GROUP BY channel_key"):
            if r["ch"] in out:
                out[r["ch"]]["tasks"] = r["n"]
    answered = {}                                    # each agent's newest answer, recorded as it came (`reply_*`)
    for ch, t in conn.execute(f"SELECT e.{CHANNEL}, max(e.inserted_at) FROM events e JOIN event_types t ON "
                              f"t.event_type_id = {'e' if only is None else '+e'}.event_type_id WHERE t.name IN ('reply_part', "
                              f"'reply_end') AND e.{CHANNEL} IS NOT NULL{which('e.')} GROUP BY e.{CHANNEL}", asked):
        answered[ch] = max(answered.get(ch) or 0, _seconds(t) or 0) or None
    building = _running_builds(conn)
    last_user, user_at = {}, {}                      # each agent's newest user message: what it was last asked --
    words = "e.p_words" if "p_words" in _columns(conn, "events") else "NULL"   # as the user typed it, where it was kept
    for ch, text, payload, said, stored in conn.execute(   # not a background agent's report, which comes as one (HANDBACK)
            f"SELECT e.{CHANNEL}, e.text, e.payload_json, {words}, e.inserted_at FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"WHERE t.name = 'user_message' AND e.row_id IN (SELECT max(e2.row_id) FROM events e2 "
            f"JOIN event_types t2 ON t2.event_type_id = e2.event_type_id WHERE t2.name = 'user_message' "
            f"AND ifnull(e2.text, '') NOT LIKE '%[Subagent hand-back]%'{kept(_tables(conn), 'e2')} GROUP BY e2.{CHANNEL})"):
        last_user[ch] = (said, None) if said is not None else (None, (text if text else readable(payload)) or "")
        user_at[ch] = _seconds(stored)               # and when ag stored it: as a read began, before its context is built
    tables = _tables(conn)
    recaps = {}                                      # each agent's newest recap (Claude Code's, while the user was away)
    found = [(ch, at, (_json(raw) or {}).get("text")) for ch, at, raw in conn.execute(
        f"SELECT e.{CHANNEL}, e.inserted_at, e.payload_json FROM events e WHERE e.row_id IN (SELECT max(x.row_id) FROM "
        f"events x JOIN event_types t ON t.event_type_id = x.event_type_id WHERE t.name = 'recap' GROUP BY x.{CHANNEL})")]
    for ch, made, text in found:
        if ch and (ch not in recaps or (_seconds(made) or 0) >= (recaps[ch]["at"] or 0)):
            recaps[ch] = {"text": " ".join((text or "").split())[:600], "at": _seconds(made)}
    names = _names(conn, tables)
    for ch, a in out.items():
        a["harness"] = _harness(conn, ch)
        typed, text = last_user.get(ch, (None, ""))
        said = typed if typed is not None else harness_kit.words(text, a["harness"])[1]   # as the user typed it
        a["last_user_message"] = " ".join(said.split())[:600] or None
        a["recap"] = recaps.get(ch)
        a["name"] = names.get(ch)
        # its latest activity: its newest call or answer, not a side call's events; its newest event only where it has
        # neither (a harness whose calls ag does not see). One with an answer and no call -- its read log left behind by
        # `ag home merge`, which copies a gatherer's events alone -- is active as of that answer, not of what was stored
        # after it (the answer's own events, an app's note), so a reader who looked at it since sees it not Finished
        a["last"] = max(a["last_read"] or 0, answered.get(ch) or 0) or (None if a["reads"] else a["last_event"])
        a["building"] = ch in building
        a["said_at"] = user_at.get(ch)       # when the newest message was stored: as a read began, before it is recorded
    return sorted(out.values(), key=lambda a: a["created"] or 0, reverse=True)   # in place: newest created first


def process_of(conn, channel: str) -> dict:
    """The process ag recorded with the channel's newest call that named one -- or that holds it open now, which comes
    first -- as `_agents` has it: {pid, alive (None: none recorded, or it cannot be told), since (when it began having
    it), holder ({pid, by}: the one that holds it)}; {} for none."""
    out: dict = {}
    if CHANNEL in _columns(conn, "_reads") and {"pid", "pid_started"} <= _columns(conn, "_reads"):
        out.update(_called_from(conn, channel))
    out.update(_holders(conn, channel).get(channel) or {})
    return out


def _called_from(conn, channel: str) -> dict:
    """The process of the channel's newest call that named one: {pid, alive, since (its first call)}; {} for none."""
    p = conn.execute(f"SELECT pid, pid_started FROM _reads WHERE ifnull({CHANNEL}, '') = ? AND pid IS NOT NULL "
                     f"ORDER BY read_id DESC LIMIT 1", (channel,)).fetchone()
    if p is None:
        return {}
    since = conn.execute(f"SELECT min(read_at) FROM _reads WHERE ifnull({CHANNEL}, '') = ? AND pid = ? AND pid_started = ?",
                         (channel, p[0], p[1])).fetchone()[0]
    return {"pid": p[0], "alive": paths.process_alive(p[0], p[1]), "since": _seconds(since)}


def _holders(conn, channel: Optional[str] = None) -> Dict[str, dict]:
    """The sessions a process that still runs (or cannot be told not to) holds open (ag's `_open`), by session (`channel`:
    its alone): {holder: {pid, by}, pid, alive: True, since: when it opened it}."""
    if "_open" not in _tables(conn):
        return {}
    rows = conn.execute("SELECT session, pid, pid_started, opened_by, opened_at FROM _open"
                        + (" WHERE session = ?" if channel is not None else ""), (channel,) if channel is not None else ())
    return {ch: {"holder": {"pid": pid, "by": by}, "pid": pid, "alive": True, "since": _seconds(opened)}
            for ch, pid, started, by, opened in rows if paths.process_alive(pid, started) is not False}


def app_records(conn, gatherer: Optional[str], types: Sequence[str]) -> List[dict]:
    """The records of `types` (some of APP_RECORDS) the app host kept of the gatherer's app instances, oldest first:
    each {type, app, instance, payload} -- the payload as JSON read, None where it is no object. What the application
    reads an instance's state from, as `_status` reads an agent's from its facts: its notifications, sent and not
    settled since, its instance not closed (application_layer/server/views/home.py's `open_notices`). Read by type (its index):
    few rows. In the home's one database, `gatherer`'s instances alone: those in it now (`_instances_of`). [] for no
    types."""
    if not types or CHANNEL not in _columns(conn, "events") or not {"p_app", "p_instance"} <= _columns(conn, "events"):
        return []
    mine = _instances_of(conn, gatherer) if gatherer is not None and paths.merged() else None
    kinds = tuple(types)
    rows = conn.execute(f"SELECT t.name, e.p_app, e.p_instance, e.payload_json FROM events e JOIN event_types t "
                        f"ON t.event_type_id = e.event_type_id WHERE t.name IN ({', '.join('?' * len(kinds))}) "
                        "ORDER BY e.row_id", kinds).fetchall()
    return [{"type": kind, "app": app, "instance": instance, "payload": _json(raw)}
            for kind, app, instance, raw in rows if mine is None or instance in mine]


def _instances_of(conn, gatherer: str) -> set:
    """The app instances in `gatherer` now, by id (placement.py's `apps`): opened in it, or moved to it since -- as the
    app host reads them, so a notification is listed in the group that lists its app."""
    return placement.of(conn).instances(gatherer)


def _names(conn, tables: set) -> Dict[str, dict]:
    """Each channel's name, {text, by}: the reader's newest (`by` "user", given in the platform: naming.py), else the
    newest another gave (codex's title for its thread, Claude Code's for its session) -- from the `name` records. A
    reader's "" takes theirs back."""
    given = []
    for ch, at, raw in conn.execute(f"SELECT e.{CHANNEL}, e.inserted_at, e.payload_json FROM events e JOIN event_types t "
                                    f"ON t.event_type_id = e.event_type_id WHERE t.name = 'name' ORDER BY e.row_id"):
        got = _json(raw) or {}
        given.append((ch, got.get("by"), got.get("text"), at))
    users, others = {}, {}
    for ch, by, text, _named in sorted(given, key=lambda g: _seconds(g[3]) or 0):
        if ch:
            (users if by == "user" else others)[ch] = {"text": " ".join((text or "").split())[:120], "by": by}
    return {**others, **{ch: n for ch, n in users.items() if n["text"]}}


def _json(raw):
    try:
        got = json.loads(raw) if raw else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None


def replies(conn, channel: str, tables: Optional[set] = None) -> List[dict]:
    """What the model answered that no call of the channel has carried back yet, oldest first, each {answer,
    received_at, type, payload_json, text, stop}: the answers recorded as they came (`reply_part`, `reply_end`) after
    the channel's newest event of the conversation -- the call that carries an answer back stores it as conversation,
    after it. `stop`: why its answer stopped (its `reply_end`'s), "streaming" while it has none; an answer that broke
    off as it streamed -- no end, and a turn's call since -- is left out."""
    out = []
    if "p_answer_id" not in _columns(conn, "events"):
        return out
    # (what is told the agent -- an app's or a stream's message, a change of its environment -- is no call carrying an
    # answer back: an app telling it what the user does, after its answer, leaves the answer pending, its turn over)
    since, top = _conversation_since(conn, channel)
    by = (f"e.row_id > ? AND ifnull(+e.{CHANNEL}, '') = ?", (since, channel)) if top - since <= NEWEST_NEAR else \
        (f"ifnull(e.{CHANNEL}, '') = ? AND e.row_id > ?", (channel, since))     # (by the rows' order where few)
    rows = conn.execute(f"SELECT e.row_id, t.name, e.inserted_at, e.payload_json, e.p_answer_id FROM events e JOIN event_types t "
                        f"ON {BY_CHANNEL} WHERE {by[0]} AND "
                        f"t.name IN ('reply_part', 'reply_end', 'model_call') ORDER BY e.row_id", by[1]).fetchall()
    ends = {r[4]: (_json(r[3]) or {}).get("stop") for r in rows if r[1] == "reply_end"}
    turned = max((r[0] for r in rows if r[1] == "model_call" and (_json(r[3]) or {}).get("kind") == "turn"), default=0)
    last_part = {}
    for r in rows:
        if r[1] == "reply_part":
            last_part[r[4]] = r[0]
    for r in rows:
        if r[1] != "reply_part" or (r[4] not in ends and turned > last_part[r[4]]):
            continue                                 # a part of an answer that broke off: a turn's call came since
        part = _json(r[3]) or {}
        out.append({"answer": r[4], "received_at": r[2], "type": part.get("type"),
                    "payload_json": json.dumps(part.get("payload")), "text": part.get("text"),
                    "stop": ends[r[4]] if r[4] in ends else STREAMING})
    return out


_SINCE: Dict[tuple, tuple] = {}   # (database, channel) -> (the newest row of the database then, its newest event of the
_SINCE_LOCK = threading.Lock()    # conversation then)
#: Rows (of every channel) a channel's newest event of the conversation is first looked for among, back from its newest
#: row by their order (`_conversation_since`): where a session at work has it. Not there, a channel of few rows is read
#: by its own index -- one with none (an actor just started) would else be looked for back to the database's first row.
SINCE_BACK = 5_000


def _conversation_since(conn, channel: str) -> Tuple[int, int]:
    """(The channel's newest event of the conversation -- not a record, nor what is told the agent: `replies` --, the
    database's newest row): kept (in memory, by the database's file), and read on from the newest row the last read
    saw, by the rows' own order, as `_newest`; read again where the database has fewer rows than then (made again), or
    many more (NEWEST_NEAR): back by the rows' order from the channel's newest row, SINCE_BACK rows of them -- where a
    session at work has it -- then, not found there, by the channel's own index where it has few rows (NEWEST_BY_TYPE:
    an actor just started, with no conversation yet, or one long idle), never back through every channel's rows to the
    database's first; a long channel on back by the rows' order."""
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    told = f"e.event_type_id NOT IN (SELECT event_type_id FROM event_types WHERE name IN ({TOLD_SQL}))"
    with _SINCE_LOCK:
        held = _SINCE.get((path, channel)) if path else None
    if held is not None and held[0] <= top and top - held[0] <= NEWEST_NEAR:
        new = conn.execute(f"SELECT max(e.row_id) FROM events e WHERE e.row_id > ? AND ifnull(+e.{CHANNEL}, '') = ? "
                           f"AND {NOT_RECORD} AND {told}", (held[0], channel)).fetchone()[0]
        since = max(held[1], new or 0)
    else:
        newest, mine = conn.execute(f"SELECT max(row_id), count(*) FROM events WHERE ifnull({CHANNEL}, '') = ?",
                                    (channel,)).fetchone()          # (its index alone)
        newest = newest or 0

        def back(low: int):                      # back by the rows' order from the channel's newest, down to `low`
            return conn.execute(f"SELECT e.row_id FROM events e WHERE e.row_id <= ? AND e.row_id > ? AND "
                                f"ifnull(+e.{CHANNEL}, '') = ? AND {NOT_RECORD} AND {told} ORDER BY e.row_id DESC "
                                f"LIMIT 1", (newest, low, channel)).fetchone()
        got = back(max(0, newest - SINCE_BACK))
        if got is None and newest > SINCE_BACK:
            if mine <= NEWEST_BY_TYPE:           # few rows of its own: each of them, by its index
                got = conn.execute(f"SELECT max(e.row_id) FROM events e WHERE ifnull(e.{CHANNEL}, '') = ? AND "
                                   f"{NOT_RECORD} AND {told}", (channel,)).fetchone()
                got = got if got and got[0] is not None else None
            else:
                got = back(0)
        since = got[0] if got else 0
    if path:
        with _SINCE_LOCK:
            _SINCE[(path, channel)] = (max(top, since), since)
            while len(_SINCE) > NEWEST_KEPT:
                _SINCE.pop(next(iter(_SINCE)))
    return since, top


#: (row_id, inserted_at, payload_json, p_read_id, p_kind, p_words, text): an event as `_rows_of` keeps it.
ROW_ID, ROW_AT, ROW_PAYLOAD, ROW_READ, ROW_KIND, ROW_WORDS, ROW_TEXT = range(7)
_ROWS: Dict[tuple, tuple] = {}    # (database, channel, type) -> (the newest row of the database then, its rows)
_ROWS_LOCK = threading.Lock()


def _rows_of(conn, channel: str, name: str) -> tuple:
    """Every one of the channel's events of type `name` (few of a session's: its failed calls, its user's messages),
    oldest first, each (row_id, inserted_at, payload_json, p_read_id, p_kind, p_words, text) -- NULL for a column an
    older file lacks. Kept (in memory, by the database's file), and read on from the newest row the last read saw, by
    the rows' own order, as `_newest`; read by the channel's index again where the database has fewer rows than then
    (made again), or many more (NEWEST_NEAR)."""
    cols = _columns(conn, "events")
    col = lambda c: f"e.{c}" if c in cols else "NULL"            # noqa: E731
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    key = (path, channel, name)
    with _ROWS_LOCK:
        held = _ROWS.get(key) if path else None
    sel = (f"SELECT e.row_id, e.inserted_at, e.payload_json, {col('p_read_id')}, {col('p_kind')}, {col('p_words')}, "
           f"e.text FROM events e JOIN event_types t ON {BY_CHANNEL} WHERE ")
    if held is not None and held[0] <= top and top - held[0] <= NEWEST_NEAR:
        after = max(held[0], held[1][-1][ROW_ID] if held[1] else 0)
        rows = held[1] + tuple(tuple(r) for r in conn.execute(
            sel + f"e.row_id > ? AND ifnull(+e.{CHANNEL}, '') = ? AND t.name = ? ORDER BY e.row_id", (after, channel, name)))
    elif _by_type(conn, channel, [name]):           # a long channel: its few of them by their type
        rows = tuple(tuple(r) for r in conn.execute(
            sel.replace(f"ON {BY_CHANNEL}", "ON t.event_type_id = e.event_type_id")
            + f"t.name = ? AND ifnull(+e.{CHANNEL}, '') = ? ORDER BY e.row_id", (name, channel)))
    else:
        rows = tuple(tuple(r) for r in conn.execute(
            sel + f"ifnull(e.{CHANNEL}, '') = ? AND t.name = ? ORDER BY e.row_id", (channel, name)))
    if path:
        with _ROWS_LOCK:
            _ROWS.pop(key, None)
            _ROWS[key] = (top, rows)
            while len(_ROWS) > NEWEST_KEPT:
                _ROWS.pop(next(iter(_ROWS)))
    return rows


def ask_view(f: Optional[dict], harness: Optional[str] = None) -> Optional[dict]:
    """What an `asked` fact asks, for the page: {id (what an answer names: its call, or a permission's own key), kind,
    harness (whose dialog answers it: answers.py), async (the turn goes on while it asks), at, call, questions (clipped,
    each {id, header, question, multiSelect, options: [{label, description}]}: a question's title for its words, an
    option given as its label alone, as some harnesses record them) or plan} -- a permission's {id, kind "permission",
    tool, call (its tool call's id; None: not known), said (what the call is for, in a line), input (what it would run
    with), view (how its harness shows the call: harness_kit's ToolCall.view), agent (the subagent asking; None: the
    session)}; None for None."""
    if not f:
        return None
    out = {"id": f.get("call"), "kind": f.get("kind") or "question", "harness": harness, "async": bool(f.get("async")),
           "at": f.get("at"), "call": f.get("call")}
    if out["kind"] == "permission":
        return {**out, "call": f.get("tool_call"), "tool": str(f.get("tool") or ""), "said": _clip(f.get("said"), ASK_CHARS) or "",
                "input": f.get("input") if isinstance(f.get("input"), dict) else {},
                "view": f.get("view") if isinstance(f.get("view"), dict) else {}, "agent": f.get("agent")}
    if out["kind"] == "plan":
        out["plan"] = _clip(f.get("plan"), PLAN_CHARS)
        return out
    out["questions"] = []
    for q in f.get("questions") or []:
        if not isinstance(q, dict):
            continue
        options = [o if isinstance(o, dict) else {"label": str(o)} for o in q.get("options") or [] if isinstance(o, (dict, str))]
        out["questions"].append({"id": q.get("id"), "header": q.get("header"),
                                 "question": _clip(q.get("question") or q.get("title"), ASK_CHARS),
                                 "multiSelect": bool(q.get("multiSelect")),
                                 "options": [{"label": o.get("label"), "description": _clip(o.get("description"), ASK_CHARS)}
                                             for o in options]})
    return out


#: How long a permission dialog the platform's terminal shows (sessions.py's `shown`) goes unrecorded before it counts:
#: its hook, where it calls one, records it sooner.
SHOWN_SECONDS = sessions.SHOWN_SECONDS


def shown_ask(shown: Optional[dict], harness: Optional[str], now: Optional[float] = None) -> Optional[dict]:
    """A dialog the platform's terminal shows that no hook reported, shown SHOWN_SECONDS: a permission (some the
    harness asks of a person alone: Claude Code's auto mode, when its check gave no verdict), or a menu its harness
    shows as it starts, before its message box (`menu`: an update it offers, a folder to trust, a project's MCP
    server). What it asks, as its screen has it -- {id, kind "dialog", harness, at, title, said (its question), lines
    (what it shows), options, cursor (the option its cursor is on), menu, restarts (options its harness ends after, to
    update itself, and is started again)}. Answered by picking an option (sessions.py's `_pick`). None for none."""
    now = time.time() if now is None else now
    if not shown or now - (shown.get("since") or now) < SHOWN_SECONDS:
        return None
    key = zlib.crc32(json.dumps([shown.get("title"), shown.get("question"), shown.get("lines")]).encode())
    return {"id": f"dialog:{key:08x}", "kind": "dialog", "harness": harness, "async": False, "at": shown.get("since"),
            "call": None, "title": shown.get("title") or "", "said": shown.get("question") or "",
            "lines": list(shown.get("lines") or [])[:40], "options": list(shown.get("options") or []),
            "cursor": shown.get("cursor"), "menu": bool(shown.get("menu")), "restarts": list(shown.get("restarts") or [])}


def asking_of(gatherer: str, channel: str, cwd: Optional[str] = None) -> Optional[dict]:
    """What the agent waits on the user for now, as its hook recorded it -- what its turn waits on, or a question asked
    as it goes on; its turn over, the plan it proposed (agent_layer/state/step.py's `asking`) -- as `ask_view` has it,
    None if nothing; `cwd`, where the session runs (no longer needed)."""
    from agent_layer.state import follow, step as reducer
    source = HOME_SOURCE if paths.merged() else gatherer
    state = follow.states(source, {channel}).get(channel)
    if state is None:
        return None
    m = state.memory
    ask = reducer.asking(m, not reducer.over(m))
    if ask is None:
        return None
    conn = store.gatherer(gatherer)
    try:
        return _ask_of(ask, m.get("harness"), lambda: conn)
    finally:
        if conn is not None:
            conn.close()


_RECORDED: Dict[Tuple[str, str, str], str] = {}   # (database, channel, call) -> the record's result for it: kept once read
_RECORDED_LOCK = threading.Lock()                  # (home reads run in threads of their own)
RECORDED_KEPT = 4096                               # the most kept (the oldest let go first)


def _newest_row(gatherer: str, channel: str) -> Optional[int]:
    """The channel's newest row, as the home's index has it (home_index.py's `newest`): caught up by the read asking."""
    from agent_layer.log import home_index
    return home_index.newest(paths.db_path(gatherer), channel)


def answer_result(gatherer: str, channel: str, call: Optional[str], newest: Optional[int] = None) -> Optional[str]:
    """What the harness recorded as the answer to `call` -- as its own record says (`Record.result`), else the words of
    the tool's result once a call has carried it -- None before either has. The record's, once there, is kept: the home
    asks again on every read, for each session the platform answered, closed ones included, and the record's first
    result for a call is the one it keeps (`Record`). `newest`: the channel's newest row now, where the caller knows it
    (the home's index): what was found before -- a tool's result, or none -- is kept with the channel in the index
    (home_index.py's `look`, its snapshot too) as of the channel's newest row then, and looked for again only once the
    channel has a newer one (both come as rows of the channel), and then among the tools' results stored since alone:
    a permission's answer, which no result ever carries, searched every tool's result of its channel on each read of
    the home."""
    from agent_layer.log import home_index
    if not call:
        return None
    key = (paths.db_path(gatherer), channel, call)
    with _RECORDED_LOCK:
        if key in _RECORDED:
            return _RECORDED[key]
    looked = home_index.looked(key[0], channel, call) if newest is not None else None
    if looked is not None and looked[0] >= newest:
        return looked[1]
    conn = store.gatherer(gatherer)
    if conn is None:
        return None
    try:
        if not _channels_kept(conn):
            return None
        got = record_of(conn, channel).result(call)
        if got is not None:
            with _RECORDED_LOCK:
                _RECORDED[key] = got
                while len(_RECORDED) > RECORDED_KEPT:
                    del _RECORDED[next(iter(_RECORDED))]
            return got
        found = _result_in(conn, channel, call, after=looked[0]) or looked[1] if looked is not None \
            else _result_in(conn, channel, call)
    finally:
        conn.close()
    if newest is not None:
        home_index.look(key[0], channel, call, newest, found)
    return found


def kept(tables: set, alias: str = "e") -> str:
    """A condition on the events row `alias`: not one the harness took back (ag's `_withdrawn`: stored for a call it
    hung up on, and not sent again -- Claude Code put the user's message back in its input box). Nothing for a file
    from before ag kept them."""
    return f" AND {alias}.row_id NOT IN (SELECT row_id FROM _withdrawn)" if "_withdrawn" in tables else ""


TAKEN_SECONDS = 2.0     # a call hung up on, nothing of it in Claude Code's record this long: its message taken back


def interrupts(rec: "Record") -> List[float]:
    """When Claude Code's record says the user interrupted a turn (Esc), of its newest facts."""
    return [f["at"] for t, f in rec.facts if t == "turn_stopped" and f.get("how") == "interrupted"
            and isinstance(f.get("at"), (int, float))]


#: The facts of the harness's record `on_esc` reads, besides its interrupts.
ESC_FACTS = ("message_sent", "message_queued", "message_withdrawn")


def on_esc(facts: List[tuple], stops: List[float], said: str, failed_at: float, after: Optional[float],
           until: float = float("inf")) -> Tuple[bool, bool]:
    """What Claude Code's record (`facts`, oldest first, of ESC_FACTS; `stops`: when it says the user interrupted a turn)
    says of a call hung up on (Esc) whose newest row is the user's message `said`, its hang-up stored at `failed_at`:
    (kept, queued). From when it sent `said` as a turn's first message (the newest such send by the hang-up; not in its
    record: from `after`, when ag read the call) --
    kept: it says the turn was interrupted since, before it sent another and before the next call's read (`until`). It
      writes that only where it keeps the message: its answer's words had come, or a message was queued (`queued`). It
      can be before ag has read the call: an Esc as ag still read it.
    queued: a message was queued since and not taken out of its queue by the hang-up: on Esc Claude Code stops the turn,
      keeping its message, and sends the queued one at once -- before any of the answer too, where it would otherwise
      take the message back into its input box."""
    sends = [(f["at"], f.get("words") or f.get("text") or "") for t, f in facts
             if t == "message_sent" and f.get("how") == "prompt" and isinstance(f.get("at"), (int, float))]
    sent = max((at for at, w in sends if _said(w) == _said(said) and at <= failed_at), default=None)
    start = sent if sent is not None else after
    if start is None:
        return False, False
    end = min([until] + [at for at, _ in sends if at > start])
    kept = any(start <= s < end for s in stops)
    waiting = set()
    for t, f in facts:
        at = f.get("at")
        if t == "message_queued" and isinstance(at, (int, float)) and start <= at <= failed_at:
            waiting.add(f.get("queued"))
        elif t == "message_withdrawn" and not (isinstance(at, (int, float)) and at > failed_at):
            waiting.discard(f.get("queued"))
    return kept, bool(waiting)


#: How many of the user's messages after a withdrawn one `sent_again` looks through: the harness sends it again with
#: its next call, so among the first few.
AGAIN_READ = 3


def sent_again(conn, channel: str, row: int, words: str) -> bool:
    """Whether the user's message of row `row` (its words `words`) was stored again as a newer row of the channel: the
    harness sent it again in another form (Claude Code's newline, joining it with the next message: to_events.py's
    `merged_key`), the old row left withdrawn -- among the next AGAIN_READ user messages."""
    harness = _harness(conn, channel)
    said = {"p_kind", "p_words"} <= _columns(conn, "events")
    messages = _rows_of(conn, channel, "user_message")         # (kept, read on)
    after = [m for m in messages[bisect.bisect_right([m[ROW_ID] for m in messages], row):][:AGAIN_READ]]
    for kind, w, text in ((m[ROW_KIND], m[ROW_WORDS], m[ROW_TEXT]) if said else (None, None, m[ROW_TEXT]) for m in after):
        k, w = (kind, w) if kind and w is not None else harness_kit.words(text or "", harness)
        if k == Kind.USER and _said(w) == _said(words):
            return True
    return False


def withdrawn_reads(conn, channel: str, tables: set, stops: List[float], read_id: Optional[int] = None) -> Dict[int, dict]:
    """The calls hung up on whose events ag withdrew (`_withdrawn`), by their read (only `read_id`'s, if given): {said:
    the user's words of the newest user message among them that opened a turn (else None), said_row: its row, reached:
    what of the answer had reached the harness in words, as the hook server saw it relayed (its `call_failed`'s: "text",
    "tool", "nothing"; None from a hook before it said), kept: its text had, a message was queued since it sent `said`
    and waited at the hang-up (`queued`), or Claude Code's record says the turn was interrupted (`stops`: when) before
    the next call's read -- since it sent `said` (`on_esc`), else once the call had gone to the model (its read done) --,
    queued: as `on_esc` says, again: the harness sent `said` again as a newer row (`sent_again`), failed: the hook has
    stored how the call failed (its `call_failed`) -- until then, which it writes just after it withdraws, what it
    reached is not known, and nothing of it taken back}.
    The hook withdraws a call's events on any Esc, those it stored again (the turns before, sent with it) among them.
    Claude Code keeps them all -- and records the turn interrupted -- once some of the answer's words had come, or with a
    message queued; before, it takes the user's message back into its input box (`said`; the events after it with it),
    recording nothing. A message it kept is no longer withdrawn once it sends it again as it was; sent again joined with
    the queued one after it, with the newline it adds (to_events.py's `merged_key`), ag can store it as a new row
    (`again`), the old one left withdrawn."""
    if "_withdrawn" not in tables:
        return {}
    harness = _harness(conn, channel)
    words = "e.p_kind, e.p_words" if {"p_kind", "p_words"} <= _columns(conn, "events") else "NULL, NULL"
    out: Dict[int, dict] = {}
    for read, row, typ, kind, said, text in conn.execute(
            f"SELECT w.read_id, e.row_id, t.name, {words}, e.text FROM _withdrawn w CROSS JOIN events e ON e.row_id = "
            f"w.row_id JOIN event_types t ON t.event_type_id = e.event_type_id WHERE ifnull(+e.{CHANNEL}, '') = ? AND w.read_id "
            f"{'= ?' if read_id is not None else 'IS NOT NULL'} ORDER BY e.row_id",
            (channel, *([read_id] if read_id is not None else []))):
        r = out.setdefault(read, {"said": None, "said_row": None, "reached": None, "kept": False, "queued": False,
                                  "again": False, "failed": False})
        if typ == "user_message":
            k, w = (kind, said) if kind and said is not None else harness_kit.words(text or "", harness)
            if k == Kind.USER and w.strip():                 # the newest: the turns before it come first
                r["said"], r["said_row"] = w.strip(), row
    failed_at: Dict[int, float] = {}
    if out and "p_read_id" in _columns(conn, "events"):
        for read, raw, at in ((f[ROW_READ], f[ROW_PAYLOAD], f[ROW_AT]) for f in _rows_of(conn, channel, "call_failed")
                              if f[ROW_READ] is not None and f[ROW_READ] >= min(out)):   # (kept, read on: in order)
            got = _json(raw) or {}
            if read in out:
                out[read]["failed"] = True
                failed_at.setdefault(read, _seconds(at))
            if read in out and got.get("status") == HUNG_UP and got.get("reached"):
                out[read]["reached"] = got["reached"]
                out[read]["kept"] = got["reached"] == "text"
    if out and CHANNEL in _columns(conn, "_reads"):
        reads = [(rid, _seconds(at)) for rid, at in conn.execute(
            f"SELECT read_id, read_at FROM _reads WHERE ifnull({CHANNEL}, '') = ? AND read_id >= ? ORDER BY read_id",
            (channel, min(out)))]
        facts = _facts(conn, channel, ESC_FACTS) if any(r["said"] for r in out.values()) else []
        for read, r in out.items():
            began = next((at for rid, at in reads if rid == read), None)
            until = next((at for rid, at in reads if rid > read), None) or float("inf")
            if r["said"]:
                r["again"] = sent_again(conn, channel, r["said_row"], r["said"])
                kept, r["queued"] = on_esc(facts, stops, r["said"], failed_at.get(read) or until, began, until)
                kept = kept or r["queued"]                   # kept, its interrupt in its record a moment later
            else:
                kept = began is not None and any(began <= s < until for s in stops)
            r["kept"] = r["kept"] or kept
    return out


def taken_back(conn, channel: str, tables: set, rec: "Record", now: float) -> tuple:
    """The message Claude Code put back in its input box, stopped (Esc) before any of its answer came: ({text (the user's
    words), at (when ag kept the hang-up), since (when ag read the call before: a key that stopped the turn typed after
    it, and nothing since, left the message in the box untouched -- sessions.py's `took_back`)}, None) -- the user's
    message withdrawn with the agent's newest call, hung up on (`hung_up`), which opened the turn: at once where the hook
    server saw none of the answer's words reach Claude Code (`withdrawn_reads`' `reached`); else -- a tool call begun,
    no text; a hook from before it said -- with nothing in Claude Code's record of the turn being interrupted for
    TAKEN_SECONDS since (`kept`). Until then (None, when to look again). (None, None) for any other call hung up on, one
    whose text had come or with a message queued (`kept`), or where its record is not followed (not known)."""
    last = _newest_reads(conn, channel, 2) or []
    r = last[0] if last else None
    if r is None or r["error_status"] != HUNG_UP:
        return None, None
    got = withdrawn_reads(conn, channel, tables, interrupts(rec), r["read_id"]).get(r["read_id"])
    if not got or not got["said"] or got["kept"]:
        return None, None
    since = _seconds(last[1]["read_at"]) if len(last) > 1 else None
    if got["reached"] == "nothing":                  # none of its answer's words came: taken back, as the hook saw
        return {"text": got["said"], "at": _seconds(r["read_at"]) or now, "since": since}, None
    if not rec.followed:
        return None, None
    at = max((f[ROW_AT] for f in _rows_of(conn, channel, "call_failed") if f[ROW_READ] == r["read_id"]), default=None) \
        if "p_read_id" in _columns(conn, "events") else None
    at = _seconds(at) or _seconds(r["read_at"]) or now
    if now - at < TAKEN_SECONDS:
        return None, at + TAKEN_SECONDS
    return {"text": got["said"], "at": at, "since": since}, None


def _newest_reads(conn, channel: str, n: int) -> Optional[List[dict]]:
    """The channel's `n` newest reads, newest first, each {read_id, read_at, row_id, real_tokens, error_status, error}:
    how its call failed, as the hook recorded it (`call_failed`, by its read). None in a file from before reads had
    channels."""
    cols = _columns(conn, "_reads")
    if CHANNEL not in cols:
        return None
    counted = "real_tokens" if "real_tokens" in cols else "NULL AS real_tokens"
    rows = [{**dict(r), "error_status": None, "error": None} for r in conn.execute(
        f"SELECT read_id, read_at, row_id, {counted} FROM _reads WHERE ifnull({CHANNEL}, '') = ? "
        f"ORDER BY read_id DESC LIMIT ?", (channel, n))]
    if rows and "p_read_id" in _columns(conn, "events"):
        for read, raw in ((f[ROW_READ], f[ROW_PAYLOAD]) for f in _rows_of(conn, channel, "call_failed")
                          if f[ROW_READ] is not None and f[ROW_READ] >= rows[-1]["read_id"]):   # (kept, read on)
            got = _json(raw) or {}
            for r in rows:
                if r["read_id"] == read and r["error"] is None:
                    r["error_status"], r["error"] = got.get("status"), got.get("error") or "failed"
    return rows


class Record:
    """What the harness's own record of a session says (FACTS: as the hook recorded it, following the record), from its
    newest facts (`record_of`) -- what an answer became, what a subagent reported; what it says of the agent's status is
    agent_layer/state's.

        followed          whether the hook follows the session's record: what it says is known as it is written
        settled(call)     how an asking call ended there: "answered", "dismissed" (Esc; codex: its turn ended first),
                          or None -- not yet, or not known
        result(call)      what the harness recorded as its answer (a question's, a plan's), None before it has
        reports()         what each subagent answered, as its own record had it once it ended
    """

    def __init__(self, facts: List[tuple] = ()):
        self.facts = list(facts)                        # [(type, payload)], oldest first
        self.followed = any(t == "session_file" for t, _ in self.facts)
        self._settled: Dict[str, dict] = {}
        self._results: Dict[str, str] = {}
        for t, f in self.facts:                         # the first word of each: the record's Esc before the call
            if t == "ask_settled" and f.get("call"):    # that carries the rejected result back
                self._settled.setdefault(f["call"], f)
                if f.get("result") is not None:
                    self._results.setdefault(f["call"], f["result"])

    def settled(self, call: Optional[str]) -> Optional[str]:
        got = self._settled.get(call) if call else None
        return got.get("how") or "answered" if got else None

    def result(self, call: Optional[str]) -> Optional[str]:
        return self._results.get(call) if call else None

    def reports(self) -> Dict[str, str]:
        """{an agent's path: what it answered, as its own record had it once it ended}, the newest of each."""
        return {f["path"]: f["report"] for t, f in self.facts
                if t == "task_ended" and f.get("path") and isinstance(f.get("report"), str) and f["report"].strip()}


def _facts(conn, channel: str, types=FACTS, n: int = FACTS_READ) -> List[tuple]:
    """The channel's newest `n` facts of `types`, oldest first: [(type, payload)] -- its tasks' activity apart, the newest
    ACTIVITY_READ of it, each in its place among the rest."""
    if CHANNEL not in _columns(conn, "events"):
        return []
    rows = _newest(conn, channel, [t for t in types if t != ACTIVITY], n)
    if ACTIVITY in types:
        rows += _newest(conn, channel, [ACTIVITY], ACTIVITY_READ)
    return [(t, _json(raw) or {}) for _, t, raw in sorted(rows, key=lambda r: r[0])]


#: Rows of the database (of every channel) after a kept read of a channel's newest facts few enough to read on from
#: it by their own order (`_newest`): more, read again by the channel's index.
NEWEST_NEAR = 200_000
NEWEST_KEPT = 512             # reads of newest facts kept, the latest used last
#: A channel's rows past which its newest facts, read first, are read by their type (the types' index: every
#: channel's of them) where those are fewer than half its rows, not by the channel's (every one of its rows read): a long
#: session's first read. A channel of fewer rows: by its own, never through every channel's.
NEWEST_BY_TYPE = 50_000
_NEWEST: Dict[tuple, tuple] = {}   # (database, channel, types, n) -> (the newest row of the database then, its rows)
_NEWEST_LOCK = threading.Lock()


def _newest(conn, channel: str, types: List[str], n: int) -> List[tuple]:
    """The channel's newest `n` facts of `types`: [(row_id, type, payload_json)], the newest first. Kept (in memory, by
    the database's file): a read again reads only the rows after the newest the last read saw -- by the channel's
    index, every one of its events, else -- as ag only adds rows after the newest; read whole when the database has
    fewer rows than then (made again), or many more (NEWEST_NEAR)."""
    if not types:
        return []
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    key = (path, channel, tuple(types), n)
    with _NEWEST_LOCK:
        held = _NEWEST.get(key) if path else None
    marks = ", ".join("?" * len(types))
    if held is not None and held[0] <= top and top - held[0] <= NEWEST_NEAR:
        seen = {r[0] for r in held[1]}           # (read whole then, it may have had some after its newest row)
        new = [r for r in conn.execute(
            f"SELECT e.row_id, t.name, e.payload_json FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"WHERE e.row_id > ? AND ifnull(+e.{CHANNEL}, '') = ? AND t.name IN ({marks}) ORDER BY e.row_id DESC LIMIT ?",
            (held[0], channel, *types, n)) if r[0] not in seen]
        rows = tuple(new) + held[1][:max(0, n - len(new))]
    else:
        ids = [r[0] for r in conn.execute(f"SELECT event_type_id FROM event_types WHERE name IN ({marks})", types)]
        of = ", ".join("?" * len(ids))
        few = bool(ids) and _by_type(conn, channel, types)
        if not ids:                              # (no such type in the database: none)
            rows = ()
        elif few:                                # facts few in the database: by their type, not every row of the channel
            rows = tuple(conn.execute(
                f"SELECT e.row_id, t.name, e.payload_json FROM events e JOIN event_types t ON t.event_type_id = "
                f"e.event_type_id WHERE e.event_type_id IN ({of}) AND ifnull(+e.{CHANNEL}, '') = ? "
                f"ORDER BY e.row_id DESC LIMIT ?", (*ids, channel, n)).fetchall())
        else:
            rows = tuple(conn.execute(f"SELECT e.row_id, t.name, e.payload_json FROM events e JOIN event_types t ON "
                                      f"{BY_CHANNEL} WHERE ifnull(e.{CHANNEL}, '') = ? AND t.name IN ({marks}) "
                                      f"ORDER BY e.row_id DESC LIMIT ?", (channel, *types, n)).fetchall())
    if path:
        with _NEWEST_LOCK:
            _NEWEST.pop(key, None)
            _NEWEST[key] = (top, rows)
            while len(_NEWEST) > NEWEST_KEPT:
                _NEWEST.pop(next(iter(_NEWEST)))
    return list(rows)


def _by_type(conn, channel: str, types: Sequence[str]) -> bool:
    """Whether the channel's events of `types` are read first by their type (the types' index: every channel's of
    them), not by the channel's index (every one of its rows read): a channel past NEWEST_BY_TYPE rows whose events of
    those types (every channel's) are fewer than half its rows -- each count by an index alone."""
    marks = ", ".join("?" * len(types))
    mine = conn.execute(f"SELECT count(*) FROM events WHERE ifnull({CHANNEL}, '') = ?", (channel,)).fetchone()[0]
    return mine > NEWEST_BY_TYPE and conn.execute(
        f"SELECT count(*) FROM events WHERE event_type_id IN (SELECT event_type_id FROM event_types WHERE name IN "
        f"({marks}))", tuple(types)).fetchone()[0] * 2 < mine


def forget_newest(path: Optional[str] = None) -> None:
    """The newest facts kept (`_newest`) forgotten: those of the database `path`, or all -- for a database that had rows
    put in below its newest (a recorded run's replay), which no read on from the newest finds."""
    with _NEWEST_LOCK:
        for key in [k for k in _NEWEST if path is None or k[0] == path]:
            del _NEWEST[key]
    for kept, lock in ((_ROWS, _ROWS_LOCK), (_SINCE, _SINCE_LOCK)):
        with lock:
            for key in [k for k in kept if path is None or k[0] == path]:
                del kept[key]


def record_of(conn, channel: str) -> Record:
    """What the harness's own record of the channel's session says (`Record`), from its newest facts."""
    return Record(_facts(conn, channel))


def typed(conn, channel: str, now: Optional[float] = None) -> List[dict]:
    """What the user wrote to the session while it worked, and sent between turns, as its record says: [{text, at,
    sent, joins}], oldest first -- the messages queued and not sent yet (`sent` None), the ones sent from the queue in
    the last SENT_SECONDS (`sent`: when; ag may not have stored them yet), `joins` when sent as part of the turn it was
    written in (mid-turn, or held until it ended), not as the next turn's first; and the messages sent between turns
    in the last PROMPT_SECONDS, each the next turn's first (`sent` its `at`). Each in the user's words. And a message
    sent from Chat (the platform's `chat_sent`) that the harness has not had yet -- no message of its words queued,
    sent or stored since -- in the last CHAT_SECONDS (`chat`: True, `sent` None); not a "/" command of the harness's,
    which it runs itself and may never send on (the page shows none pending)."""
    now = time.time() if now is None else now
    queued: Dict[str, dict] = {}
    prompts, chats, heard = [], [], []
    for t, f in _facts(conn, channel, ("message_queued", "message_sent", "message_withdrawn", "chat_sent"), MESSAGES_READ):
        if t == "chat_sent":
            if f.get("text") and not f["text"].startswith("/") and f.get("at") is not None and now - f["at"] <= CHAT_SECONDS:
                chats.append(f)
            continue
        if t in ("message_queued", "message_sent"):
            heard.append((f.get("at") or 0, _said(f.get("words") or f.get("text"))))
        if t == "message_queued" and f.get("queued"):
            queued[f["queued"]] = {"text": f.get("words") or f.get("text") or "", "at": f.get("at"), "sent": None, "joins": False}
        elif t == "message_withdrawn":
            queued.pop(f.get("queued"), None)
        elif t == "message_sent" and f.get("queued") in queued:
            queued[f["queued"]].update(sent=f.get("at"), joins=bool(f.get("joins")))
        elif t == "message_sent" and f.get("how") == "prompt" and f.get("at") is not None:
            prompts.append({"text": f.get("words") or f.get("text") or "", "at": f["at"], "sent": f["at"], "joins": False})
    got = [q for q in queued.values() if q["sent"] is None or now - q["sent"] <= SENT_SECONDS]
    got += [p for p in prompts if now - p["at"] <= PROMPT_SECONDS]
    if chats:                                        # the user's messages ag stored since: had, if not by the record
        words = "e.p_words" if "p_words" in _columns(conn, "events") else "NULL"
        heard += [(_seconds(at) or 0, _said(said or text)) for at, said, text in conn.execute(
            f"SELECT e.inserted_at, {words}, e.text FROM events e JOIN event_types t ON {BY_CHANNEL} WHERE "
            f"ifnull(e.{CHANNEL}, '') = ? AND t.name = 'user_message' ORDER BY e.row_id DESC LIMIT 20", (channel,))]
    for c in chats:
        said = _said(c["text"])
        if not any(at >= c["at"] - 1 and (w == said or said in w) for at, w in heard):
            got.append({"text": c["text"], "at": c["at"], "sent": None, "joins": False, "chat": True})
    return sorted(got, key=lambda q: q["at"] or 0)


def _said(text: Optional[str]) -> str:
    """A message's words, to match what was sent with what the harness had: its spaces as one, and a command run with `!`
    as the harness gives it ("!ls" the same as "! ls", as the page's `typedAs`)."""
    return " ".join(re.sub(r"^!\s*", "! ", (text or "").strip()).split())


def answer_of(conn, channel: str) -> Optional[dict]:
    """The newest answer the platform gave what the harness asks (its `answer_given`): {call, summary, expect, at}."""
    got = _facts(conn, channel, ("answer_given",), 1)
    return {k: got[0][1].get(k) for k in ("call", "summary", "expect", "at")} if got else None


_ANSWERS_READ: Dict[Tuple[str, str], Optional[dict]] = {}   # (database, channel) -> its stored answer, read once


def _answer_given(gatherer: str, channel: str) -> Optional[dict]:
    """The session's newest stored answer (`answer_of`), read once for each: only this platform stores one, and it
    keeps the answers it gives since it started (sessions.py's `answered`, the session row's `answer`, which the
    caller takes first) -- so the stored one is only what came before, and it does not change. The home reads
    every session started here on each change, closed ones included: one connection and query each, read again,
    was most of a read of the home."""
    key = (paths.db_path(gatherer), channel)
    if key in _ANSWERS_READ:
        return _ANSWERS_READ[key]
    conn = store.gatherer(gatherer)
    if conn is None:
        return None                                  # no database yet: read once there is one
    try:
        got = answer_of(conn, channel) if CHANNEL in _columns(conn, "events") else None
    except sqlite3.Error:
        return None                                  # read again next time
    finally:
        conn.close()
    _ANSWERS_READ[key] = got
    return got


#: database -> (the newest row of its stored answers read, {channel: its newest stored answer}): every channel's, read on
#: from that row (`answers_given`)
_ANSWERS: Dict[str, Tuple[int, Dict[str, dict]]] = {}
_ANSWERS_LOCK = threading.Lock()
ANSWERS_KEPT = 64                                    # the most databases kept


def answers_given(conn) -> Dict[str, dict]:
    """Every channel's newest stored answer in the database `conn`, as `answer_of` reads each ({channel: {call, summary,
    expect, at}}): by the type's index -- few rows, every channel's -- and kept, read on from the newest row read (a
    database with fewer rows than that, made again: from its start). Once a read of the home, for every session started
    here: `answer_of` of each read a long session's every event by its channel's index, once a session, which was most
    of the home's first read."""
    if CHANNEL not in _columns(conn, "events"):
        return {}
    path = _file(conn)
    top = conn.execute("SELECT max(row_id) FROM events").fetchone()[0] or 0
    with _ANSWERS_LOCK:
        after, got = _ANSWERS.get(path, (0, {}))
    if after > top:
        after, got = 0, {}
    rows = conn.execute(f"SELECT e.row_id, ifnull(e.{CHANNEL}, ''), e.payload_json FROM events e WHERE e.event_type_id IN "
                        f"(SELECT event_type_id FROM event_types WHERE name = 'answer_given') AND e.row_id > ? "
                        f"ORDER BY e.row_id", (after,)).fetchall()
    if rows:
        got = dict(got)
        for _, ch, raw in rows:
            p = _json(raw) or {}
            got[ch] = {k: p.get(k) for k in ("call", "summary", "expect", "at")}
        after = rows[-1][0]
    with _ANSWERS_LOCK:
        _ANSWERS.pop(path, None)
        _ANSWERS[path] = (after, got)
        while len(_ANSWERS) > ANSWERS_KEPT:
            _ANSWERS.pop(next(iter(_ANSWERS)))
    return got


def typed_at(gatherer: str, channel: str) -> Optional[float]:
    """When keys were last typed into the session's terminal from a page, as the platform kept it (`terminal_input`)."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return None
    try:
        got = _facts(conn, channel, ("terminal_input",), 1)
        return got[0][1].get("at") if got else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def meanwhile(conn, channel: str) -> List[dict]:
    """The messages written while a turn ran that the harness held until it ended, and sent then, unwrapped, as the next
    request's -- part of that turn too: [{text (as the harness sent it), words (as the user wrote it: a long one without
    the tags of what was pasted), sent, written (when it was queued)}], in order; then those it holds now, queued and
    neither sent nor taken out ({text, words, sent: None, joins_after}): sent after
    `joins_after` (its record's), one joins its turn -- the message stored then is one of them before its record says
    it was sent."""
    out: List[dict] = []
    pending: Dict[str, dict] = {}
    for t, f in _facts(conn, channel, ("message_queued", "message_sent", "message_withdrawn"), MESSAGES_READ):
        q = f.get("queued")
        if t == "message_queued" and q:
            pending[q] = {"text": f.get("text") or f.get("words") or "", "words": f.get("words") or f.get("text") or "",
                          "sent": None, "joins_after": f.get("joins_after")}
        elif t in ("message_sent", "message_withdrawn"):
            pending.pop(q, None)
            if t == "message_sent" and f.get("how") == "next" and f.get("joins") and f.get("at") is not None:
                out.append({"text": f.get("text") or "", "words": f.get("words") or f.get("text") or "",
                            "sent": f.get("at"), "written": f.get("written")})
    return out + [q for q in pending.values() if isinstance(q["joins_after"], (int, float))]


def _result(gatherer: str, channel: str, call: Optional[str]) -> Optional[str]:
    """The words of the tool's result for `call` once a call has carried it, None before."""
    conn = store.gatherer(gatherer) if call else None
    if conn is None:
        return None
    try:
        if not _channels_kept(conn):
            return None
        return _result_in(conn, channel, call)
    finally:
        conn.close()


def _result_in(conn, channel: str, call: str, after: Optional[int] = None) -> Optional[str]:
    """`_result`, on the database `conn` (one that keeps channels); `after`: among the rows after that one alone."""
    if after is None:
        # by the channel's index (BY_CHANNEL), not the type's: by the type, every tool's result in the home was searched
        # for the call -- 55,000 in a 2.9 GB home, 0.4 s on every read of the home, for an answer no result ever carries
        # (a permission's: its call is the platform's key, not a tool call's id)
        r = conn.execute(f"SELECT e.text, e.payload_json FROM events e JOIN event_types t ON {BY_CHANNEL} "
                         f"WHERE t.name = 'tool_output' AND ifnull(e.{CHANNEL}, '') = ? AND instr(e.payload_json, ?) > 0 "
                         "ORDER BY e.row_id DESC LIMIT 1", (channel, json.dumps(call))).fetchone()
    else:
        # the tools' results stored since, by the type's index from that row on (every channel's, few): by the channel's,
        # every one of a long session's events is read for its row
        r = conn.execute(f"SELECT e.text, e.payload_json FROM events e WHERE e.event_type_id IN "
                         f"(SELECT event_type_id FROM event_types WHERE name = 'tool_output') AND e.row_id > ? "
                         f"AND +ifnull(e.{CHANNEL}, '') = ? AND instr(e.payload_json, ?) > 0 ORDER BY e.row_id DESC LIMIT 1",
                         (after, channel, json.dumps(call))).fetchone()
    return (r["text"] or readable(r["payload_json"]) or "") if r else None


def _harness(conn, channel: str) -> Optional[str]:
    """The harness the channel runs on: as its hook recorded it with its newest model call (`model_call`), or for a
    session from before, as its gatherer's old tables were copied into records (`harness`); None: neither says."""
    said = _newest(conn, channel, ["model_call", "harness"], 1)     # (kept: read on from the newest row)
    return (_json(said[0][2]) or {}).get("harness") if said else None


def harness_of(gatherer: str, channel: str) -> Optional[str]:
    """The harness a channel of the gatherer runs on (`_harness`), its database opened for it; None: not known."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return None
    try:
        return _harness(conn, channel) if CHANNEL in _columns(conn, "events") else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


_USAGE: Dict[tuple, dict] = {}      # (database, channel) -> (its last read, its usage): reads only add up


def _channel_items(tables: set) -> str:
    """SQL, a subquery over `:channel`, for the items every read of a channel returned: (read_id, position, row_id,
    made_id). ag keeps them as stays (each item's run through its context's reads: those with the same properties),
    and the stays that span a read are its items; an older file's read log is one row per item, as an older ag left
    it (`_read_items` a table) or as ag keeps it aside until it is moved (`_read_items_old`)."""
    channel = f"ifnull(r.{CHANNEL}, '') = :channel"
    if "_read_items" in tables:                     # a table: not moved to stays (yet)
        return f"(SELECT i.read_id, i.position, i.row_id, i.made_id FROM _read_items i JOIN _reads r ON r.read_id = i.read_id AND {channel})"
    old = (" UNION ALL SELECT i.read_id, i.position, i.row_id, i.made_id FROM _read_items_old i "
           f"JOIN _reads r ON r.read_id = i.read_id AND {channel}") if "_read_items_old" in tables else ""
    return ("(SELECT r.read_id, s.position, s.row_id, s.made_id FROM _reads r JOIN _stays s ON s.context_id = r.context_id "
            f"AND s.from_read <= r.read_id AND (s.to_read IS NULL OR s.to_read >= r.read_id) WHERE {channel}{old})")


#: Each read's sum from the stays without listing any read's items: a stay adds its item's size at the read it
#: came in at and takes it off after the last read it was in; each read's sum is what has been added up to it, in
#: its context.
SENT_BY_STAYS = f"""
WITH r AS (SELECT read_id, context_id, lead(read_id) OVER (PARTITION BY context_id ORDER BY read_id) AS nxt
           FROM _reads WHERE ifnull({CHANNEL}, '') = :channel),
s AS (SELECT s.from_read, s.to_read, coalesce(e.tokens, m.tokens, 0) AS tok FROM _stays s
      LEFT JOIN events e ON e.row_id = s.row_id LEFT JOIN _made_items m ON m.made_id = s.made_id
      WHERE s.context_id IN (SELECT context_id FROM r)),
d AS (SELECT from_read AS at, tok FROM s UNION ALL SELECT r.nxt, -s.tok FROM s JOIN r ON r.read_id = s.to_read
      WHERE r.nxt IS NOT NULL),
g AS (SELECT at, sum(tok) AS t FROM d GROUP BY at)
SELECT r.read_id, sum(coalesce(g.t, 0)) OVER (PARTITION BY r.context_id ORDER BY r.read_id) FROM r LEFT JOIN g ON g.at = r.read_id"""


def _sent_by_read(conn, channel: str, tables: set) -> Dict[int, int]:
    """{read_id: ag's count of all it returned} for each read of the channel, by the sizes stored now."""
    if "_stays" in tables and not {"_read_items", "_read_items_old"} & tables:
        return dict(conn.execute(SENT_BY_STAYS, {"channel": channel}))
    return dict(conn.execute(
        f"SELECT i.read_id, coalesce(sum(e.tokens), 0) + coalesce(sum(m.tokens), 0) FROM {_channel_items(tables)} i "
        "LEFT JOIN events e ON e.row_id = i.row_id LEFT JOIN _made_items m ON m.made_id = i.made_id GROUP BY i.read_id",
        {"channel": channel}))


def _usage(conn, channel: str, tables: set) -> dict:
    """Every item every read of the channel sent, added up by kind and name -- each message
    counted once per call it went in -- with the harness's preamble of each call (PREAMBLE):
    {tokens, entries: [{group, name, items, tokens}], not_counted}, the groups as read() names
    them (an event before its read's cut is KEPT, after it RECENT); `not_counted` is what the
    provider counted beyond them, over the calls it counted. Kept until the channel's next read:
    a long agent's sum is a scan of every read."""
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    last = conn.execute(f"SELECT max(read_id) FROM _reads WHERE ifnull({CHANNEL}, '') = ?", (channel,)).fetchone()[0]
    kept = _USAGE.get((path, channel))
    if kept and kept[0] == last:
        return dict(kept[1])
    cut = ("LEFT JOIN _builds b ON b.build_id = CAST(r.basis AS INTEGER) " if "_builds" in tables else "")
    since = "b.open_from_row IS NULL OR i.row_id >= b.open_from_row" if cut else "1"
    rows = conn.execute(
        f"SELECT CASE WHEN i.row_id IS NULL THEN 'made' WHEN {since} THEN 'recent' ELSE 'kept' END AS kind, "
        "coalesce(t.name, m.name, '?') AS item, count(*) AS n, sum(coalesce(e.tokens, m.tokens, 0)) AS tok "
        f"FROM {_channel_items(tables)} i JOIN _reads r ON r.read_id = i.read_id {cut}"
        "LEFT JOIN events e ON e.row_id = i.row_id LEFT JOIN event_types t ON t.event_type_id = e.event_type_id "
        "LEFT JOIN _made_items m ON m.made_id = i.made_id GROUP BY 1, 2", {"channel": channel}).fetchall()
    entries = [{"group": RECENT if r["kind"] == "recent" else KEPT if r["kind"] == "kept"
                else AG_KINDS.get(r["item"], "ag's sections"), "name": r["item"], "items": r["n"], "tokens": r["tok"] or 0}
               for r in rows]
    cols = _columns(conn, "_reads")
    pre = "preamble_json" if "preamble_json" in cols else "NULL"
    real = "real_tokens" if "real_tokens" in cols else "NULL"
    per_read = conn.execute(f"SELECT read_id, {pre}, {real} FROM _reads WHERE ifnull({CHANNEL}, '') = ?", (channel,)).fetchall()
    ids = {r[0]: _preamble_ids(r[1]) for r in per_read}
    known = _preambles(conn, [i for v in ids.values() for i in v])
    by_name: Dict[str, dict] = {}
    for v in ids.values():
        for i in v:
            if i in known:
                e = by_name.setdefault(known[i]["name"], {"group": PREAMBLE, "name": known[i]["name"], "items": 0, "tokens": 0})
                e["items"] += 1
                e["tokens"] += known[i]["tokens"]
    entries += list(by_name.values())
    sent = _sent_by_read(conn, channel, tables)
    not_counted = sum(max(0, r[2] - sent.get(r[0], 0) - sum(known[i]["tokens"] for i in ids[r[0]] if i in known))
                      for r in per_read if r[2])
    usage = {"tokens": sum(e["tokens"] for e in entries), "entries": entries, "not_counted": not_counted}
    _USAGE[(path, channel)] = (last, usage)
    return dict(usage)


def _sent(conn, read_id: int) -> int:
    """ag's count of all read `read_id` sent: what it returned, added up."""
    return conn.execute("SELECT coalesce(sum(e.tokens), 0) + coalesce(sum(m.tokens), 0) FROM _read_items i "
                        "LEFT JOIN events e ON e.row_id = i.row_id LEFT JOIN _made_items m ON m.made_id = i.made_id "
                        "WHERE i.read_id = ?", (read_id,)).fetchone()[0]


# ---------------------------------------------------------------- one agent over time

def agent(gatherer: str, channel: str, llm: Optional[List[dict]] = None) -> dict:
    """One agent over time, as the module says. `llm` is the Gatherer's model calls
    (`llm_calls()`), when the caller has them already."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        if not _channels_kept(conn):
            return dict(NOTHING_YET)
        return _agent(conn, gatherer, channel, llm if llm is not None else llm_calls())
    finally:
        conn.close()


def _agent(conn, gatherer: str, channel: str, llm: List[dict]) -> dict:
    tables, read_cols = _tables(conn), _columns(conn, "_reads")
    sizes = [c for c in ("est_tokens", "real_tokens", "limit_tokens") if c in read_cols]
    recorded = "sent_tokens" if "sent_tokens" in read_cols else "NULL"
    reads = []
    for r in conn.execute(f"SELECT read_id, read_at, row_id, basis{''.join(', ' + c for c in sizes)}, "
                          f"{recorded} AS recorded FROM _reads WHERE ifnull({CHANNEL}, '') = ? ORDER BY read_id", (channel,)):
        reads.append({"read_id": r["read_id"], "at": _seconds(r["read_at"]), "row_id": r["row_id"],
                      "basis": r["basis"], "recorded_tokens": r["recorded"],
                      **{k: (r[k] if k in sizes else None) for k in ("est_tokens", "real_tokens", "limit_tokens")}})
    tasks = []
    if "tasks" in tables:
        times = dict(conn.execute(f"SELECT row_id, inserted_at FROM events WHERE ifnull({CHANNEL}, '') = ?", (channel,)))
        for r in conn.execute("SELECT task_index, name, description, first_row, last_row, tokens FROM tasks "
                              "WHERE channel_key = ? ORDER BY task_index", (channel,)):
            tasks.append({"index": r["task_index"], "name": r["name"], "description": r["description"],
                          "first_row": r["first_row"], "last_row": r["last_row"], "tokens": r["tokens"],
                          "started": _seconds(times.get(r["first_row"])), "ended": _seconds(times.get(r["last_row"]))})
    sent = _sent_by_read(conn, channel, tables)     # ag's count of all it sent: what each read returned, added up
    pre = dict(conn.execute(f"SELECT read_id, preamble_json FROM _reads WHERE ifnull({CHANNEL}, '') = ?", (channel,))) \
        if "preamble_json" in read_cols else {}
    known = _preambles(conn, [i for raw in pre.values() for i in _preamble_ids(raw)])
    for r in reads:
        r["sent_tokens"] = sent.get(r["read_id"])
        ids = _preamble_ids(pre.get(r["read_id"]))
        # the harness's preamble the call stated (None: none recorded -- a call from before ag kept it)
        r["preamble_tokens"] = sum(known[i]["tokens"] for i in ids if i in known) if ids else None
    starts = sorted(t["started"] for t in tasks if t["started"] is not None)
    for i, r in enumerate(reads):          # the tasks begun by then (a read may answer an older event)
        r["tasks"] = sum(1 for s in starts if r["at"] is not None and s <= r["at"])
        r["rebuild"] = i > 0 and r["basis"] != reads[i - 1]["basis"]
    builds = []
    if "_builds" in tables:
        cols = _columns(conn, "_builds")
        for r in conn.execute(f"SELECT build_id, status, started_at, finished_at, through_row, error"
                              f"{', reason' if 'reason' in cols else ''} FROM _builds WHERE channel_key = ? "
                              f"ORDER BY build_id", (channel,)):
            builds.append({"build_id": r["build_id"], "status": r["status"], "started": _seconds(r["started_at"]),
                           "finished": _seconds(r["finished_at"]), "through_row": r["through_row"],
                           "error": r["error"], "reason": r["reason"] if "reason" in cols else None})
    checks = []
    if "_boundaries" in tables:
        for r in conn.execute("SELECT row_id, asked_at, decided_at, new_task, why FROM _boundaries "
                              "WHERE channel_key = ? ORDER BY row_id", (channel,)):
            checks.append({"row_id": r["row_id"], "asked": _seconds(r["asked_at"]), "decided": _seconds(r["decided_at"]),
                           "new_task": bool(r["new_task"]) if r["new_task"] is not None else None, "why": r["why"]})
    mine = [c for c in llm if _belongs(c, gatherer, channel, builds, checks)]
    usage = _usage(conn, channel, tables)
    usage.update(calls=len(reads), real_tokens=sum(r["real_tokens"] or 0 for r in reads),
                 real_calls=sum(1 for r in reads if r["real_tokens"]))
    harness = _harness(conn, channel)
    return {"gatherer": gatherer, "channel": channel, "harness": harness, "reads": reads,
            "pending": _pending(conn, channel, tables),
            "typed": _unstored(conn, channel, typed(conn, channel)),
            "after_read": _after_read(conn, channel, tables, reads[-1]["row_id"] if reads else None),
            "tasks": tasks, "builds": builds,
            "checks": checks, "rebuilds": sum(1 for r in reads if r["rebuild"]), "llm": _llm_summary(mine), "usage": usage,
            "llm_attributed_by_time": sum(1 for c in mine if not c.get("job"))}


def _unstored(conn, channel: str, typed: List[dict]) -> List[dict]:
    """What the user wrote to the session as it worked (`typed`), less each message that opened a turn ag has stored since. ag
    stores a call's messages before the call goes on to the model, so every turn that ended before a message was sent
    was stored before it: a user message stored after it is its own, or a later one's -- and so is a call ag read after
    it: a message sent again, as it was taken back (Esc), is kept again where it was first stored, at its first time.
    (Matched by when, not by its words: ag may store them otherwise, an image's say.)"""
    opening = [q["sent"] for q in typed if q["sent"] is not None and not q["joins"]]
    if not opening:
        return typed
    got = conn.execute(f"SELECT e.inserted_at FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
                       f"WHERE ifnull(e.{CHANNEL}, '') = ? AND t.name = 'user_message' ORDER BY e.row_id DESC LIMIT 1",
                       (channel,)).fetchone()
    read = (_newest_reads(conn, channel, 1) or [None])[0]
    stored = max([t for t in (_seconds(got[0]) if got else None, _seconds(read["read_at"]) if read else None) if t],
                 default=None)
    return [q for q in typed if q["sent"] is None or q["joins"] or stored is None or stored < q["sent"]]


#: What the model answered that no call has carried back yet (the store's `_pending`): the latest context's tail.
PENDING = "Pending"
#: An event stored after the one the latest read responded to: in no read's context yet.
AFTER_READ = "Stored since the latest call"
_tokenizer = None


def _count(text: str) -> int:
    """ag's own count of a pending event's text (pending rows keep none): tiktoken's o200k_base, as
    the store's default; characters / 4 without tiktoken."""
    global _tokenizer
    if not text:
        return 0
    if _tokenizer is None:
        try:
            import tiktoken
            _tokenizer = tiktoken.get_encoding("o200k_base")
        except Exception:  # noqa: BLE001 - no tiktoken, or no encoding file
            _tokenizer = False
    if _tokenizer:
        try:
            return len(_tokenizer.encode(text, disallowed_special=()))
        except Exception:  # noqa: BLE001
            pass
    return max(1, len(text) // 4)


def _pending(conn, channel: str, tables: set) -> List[dict]:
    """The channel's pending events, oldest first, as `context` lists items (group PENDING): each one's
    type, size by ag's own count, time and text (at most TEXT_CHARS; `clipped` says how much more).
    [] when the channel has none: its last call carried them all (`replies`)."""
    items = []
    for r in replies(conn, channel, tables):
        text = r["text"] if r["text"] else readable(r["payload_json"])
        items.append({"position": None, "group": PENDING, "name": r["type"], "tokens": _count(r["text"] or ""),
                      "row_id": None, "made_id": None, "at": _seconds(r["received_at"]),
                      "clipped": max(0, len(text or "") - TEXT_CHARS), "text": (text or "")[:TEXT_CHARS]})
    return items


def _after_read(conn, channel: str, tables: set, row_id: Optional[int]) -> List[dict]:
    """What the channel has that its latest read's context does not, oldest first: the events stored
    after the one that read responded to (`row_id`) -- by a call that logged no read, such as a
    harness's read-only side call, which stores the turn's final answer and clears it from pending --
    merged by time (`inserted_at`, `received_at`) with the pending events. Just the pending ones
    before any read (`row_id` None)."""
    items = []
    if row_id is not None:
        for r in conn.execute(
                "SELECT e.row_id, t.name AS type, e.tokens, e.text, e.payload_json, e.inserted_at FROM events e "
                f"LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE ifnull(e.{CHANNEL}, '') = ? AND e.row_id > ? "
                f"AND {NOT_RECORD} ORDER BY e.row_id LIMIT ?", (channel, row_id, HISTORY_ITEMS)):
            text = r["text"] if r["text"] else readable(r["payload_json"])
            items.append({"position": None, "group": AFTER_READ, "name": r["type"] or "?", "tokens": r["tokens"] or 0,
                          "row_id": r["row_id"], "made_id": None, "at": _seconds(r["inserted_at"]),
                          "clipped": max(0, len(text or "") - TEXT_CHARS), "text": (text or "")[:TEXT_CHARS]})
    stored = len(items)
    items += _pending(conn, channel, tables)
    order = sorted(range(len(items)), key=lambda i: (items[i]["at"] or 0, i >= stored, i))   # a tie: stored first
    return [items[i] for i in order]


# ---------------------------------------------------------------- what a read held

#: The agent's own events, verbatim: since the cut of the build the read was made from (all of
#: them before any build), and those kept from before it (its preamble, the pinned rows).
RECENT, KEPT = "Recent history", "Kept from before the cut"
#: What the harness sent besides its messages (its system prompt, its tools), as it stated them.
PREAMBLE = "Harness preamble"


def _preamble_ids(raw) -> List[int]:
    try:
        ids = json.loads(raw) if raw else []
    except ValueError:
        return []
    return [i for i in ids if isinstance(i, int)] if isinstance(ids, list) else []


def _preambles(conn, ids) -> Dict[int, dict]:
    """The _preambles with these ids: {id: {name, text, tokens}}; {} in a file from before them."""
    ids = sorted(set(ids))
    if not ids or "_preambles" not in _tables(conn):
        return {}
    rows = conn.execute(f"SELECT preamble_id, name, text, tokens FROM _preambles WHERE preamble_id IN ({', '.join('?' * len(ids))})", ids)
    return {r[0]: {"name": r[1], "text": r[2], "tokens": r[3] or 0} for r in rows}
#: ag's own messages by name, as the read's breakdown groups them; any other name is a section of its own.
AG_KINDS = {"environment_update": "File-change notices", "parallel_request": "Other agents' requests",
            "context_stream": "Stream messages", "gatherer_guide": "Gatherer guide"}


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


def _items(conn, read_id: int):
    """(the read's row, the cut of its build or None, its items in order): each item's place,
    group (RECENT / KEPT for the agent's own events, AG_KINDS or "ag's sections" for ag's),
    name (the event type, or the made item's name), size (the manager's own count), the event
    row or made item it is, and its text (an event's readable text, else its payload; a made
    item's text)."""
    meta = conn.execute("SELECT * FROM _reads WHERE read_id = ?", (read_id,)).fetchone()
    cut = None                           # where the build the read was made from cut the history
    if meta is not None and meta["basis"] and str(meta["basis"]).isdigit() and "_builds" in _tables(conn):
        found = conn.execute("SELECT open_from_row FROM _builds WHERE build_id = ?", (int(meta["basis"]),)).fetchone()
        cut = found[0] if found else None
    rows = conn.execute(
        "SELECT i.position, i.row_id, i.made_id, t.name AS type, e.tokens AS etok, e.text AS etext, "
        "e.payload_json AS payload, e.inserted_at AS at, m.name AS made, m.tokens AS mtok, m.item_json AS item "
        "FROM _read_items i LEFT JOIN events e ON e.row_id = i.row_id "
        "LEFT JOIN event_types t ON t.event_type_id = e.event_type_id "
        "LEFT JOIN _made_items m ON m.made_id = i.made_id WHERE i.read_id = ? ORDER BY i.position",
        (read_id,)).fetchall()
    items = []
    for r in rows:
        if r["row_id"] is not None:              # the agent's own, verbatim
            group = RECENT if cut is None or r["row_id"] >= cut else KEPT
            name, tokens, text = r["type"] or "?", r["etok"] or 0, r["etext"] if r["etext"] else readable(r["payload"])
        else:
            name, tokens = r["made"] or "?", r["mtok"] or 0
            group = AG_KINDS.get(name, "ag's sections")
            try:
                made = json.loads(r["item"]) if r["item"] else {}
            except ValueError:
                made = {}
            text = made.get("text") if isinstance(made, dict) and isinstance(made.get("text"), str) else r["item"]
        items.append({"position": r["position"], "group": group, "name": name, "tokens": tokens,
                      "row_id": r["row_id"], "made_id": r["made_id"], "at": _seconds(r["at"]), "text": text or ""})
    return meta, cut, items


def read(gatherer: str, read_id: int) -> dict:
    """What read `read_id` put in the context: each item's kind and size (the manager's own
    count; all of them add up to its `sent_tokens`), grouped as the agent's own events,
    verbatim, by event type -- RECENT (since the cut of the read's build) and KEPT (before
    it) -- and ag's own messages, by name."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        meta, cut, items = _items(conn, read_id)
        groups: Dict[str, dict] = {}
        for it in items:
            g = groups.setdefault(it["group"], {"group": it["group"], "tokens": 0, "items": 0, "by_name": {}})
            g["tokens"] += it["tokens"]
            g["items"] += 1
            n = g["by_name"].setdefault(it["name"], {"name": it["name"], "tokens": 0, "items": 0})
            n["tokens"] += it["tokens"]
            n["items"] += 1
        return {"read_id": read_id, "cut": cut, "at": _seconds(meta["read_at"]) if meta else None,
                "real_tokens": meta["real_tokens"] if meta is not None and "real_tokens" in meta.keys() else None,
                "groups": [dict(g, by_name=sorted(g["by_name"].values(), key=lambda n: -n["tokens"]))
                           for g in sorted(groups.values(), key=lambda g: -g["tokens"])]}
    finally:
        conn.close()


TEXT_CHARS = 20000          # the most of one item's text `context` returns; the rest is counted, not sent


HISTORY_ITEMS = 3000        # the most events `history` returns at once


def history(gatherer: str, channel: str, first_row: int, last_row: Optional[int] = None) -> dict:
    """The channel's own events from row `first_row` to `last_row` (None: to its newest), in
    order, as `context` lists items: each one's type, size, time and text (at most
    TEXT_CHARS; `clipped` says how much more), at most HISTORY_ITEMS of them (`more` counts
    the rest) -- a task's messages, or those since the last task. To its newest, they end with
    the channel's pending events (`_pending`): what the model answered that no call has stored yet."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        if not _channels_kept(conn):
            return dict(NOTHING_YET)
        top = last_row if last_row is not None else 2 ** 62
        where = f"ifnull(e.{CHANNEL}, '') = ? AND e.row_id >= ? AND e.row_id <= ? AND {NOT_RECORD}"
        n = conn.execute(f"SELECT count(*) FROM events e WHERE {where}", (channel, first_row, top)).fetchone()[0]
        items = []
        for r in conn.execute(
                "SELECT e.row_id, t.name AS type, e.tokens, e.text, e.payload_json, e.inserted_at FROM events e "
                f"LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE {where} ORDER BY e.row_id LIMIT ?",
                (channel, first_row, top, HISTORY_ITEMS)):
            text = r["text"] if r["text"] else readable(r["payload_json"])
            items.append({"row_id": r["row_id"], "name": r["type"] or "?", "tokens": r["tokens"] or 0,
                          "at": _seconds(r["inserted_at"]), "clipped": max(0, len(text or "") - TEXT_CHARS),
                          "text": (text or "")[:TEXT_CHARS]})
        if last_row is None:               # to its newest: what the model answered since, no call has carried yet
            items += _pending(conn, channel, _tables(conn))
        return {"first_row": first_row, "last_row": last_row, "items": items, "more": max(0, n - len(items))}
    finally:
        conn.close()


# ---------------------------------------------------------------- the transcript: the conversation as parts

TRANSCRIPT_ITEMS = 400      # the most events `transcript` returns at once
#: Which role an event's text has, by its type: what the transcript shows it as.
ROLES = {"user_message": "user", "agent_message": "assistant", "agent_reasoning": "thinking",
         "tool_call": "assistant", "tool_output": "user"}


def _clip(value, chars: int = TEXT_CHARS):
    """`value` with every string in it at most `chars` long: a tool's input, as the page shows it."""
    if isinstance(value, str):
        return value if len(value) <= chars else value[:chars] + f"\n… ({len(value) - chars:,} more characters)"
    if isinstance(value, list):
        return [_clip(v, chars) for v in value]
    if isinstance(value, dict):
        return {k: _clip(v, chars) for k, v in value.items()}
    return value


def parts(event_type: str, payload_json: Optional[str], text: Optional[str],
          chars: Optional[int] = TEXT_CHARS, harness: Optional[str] = None, kind: Optional[str] = None) -> List[dict]:
    """An event as the transcript shows it, whatever harness wrote it: its parts, each one of
        {"kind": "text", "role": user/assistant/system, "text"}
        {"kind": "thinking", "text"}                ("" when it is encrypted)
        {"kind": "call", "id", "name", "input", "action"?, "view"?}
                                                    a tool call (input: its object, or a string), what it does and
                                                    how it is shown, as its harness's rules read it (harness_kit's
                                                    Action, ToolCall.view); a script that calls tools (codex's code
                                                    mode) also has `calls`: [{name, input, action, view}], the calls
                                                    it makes (input None: not written out)
        {"kind": "result", "id", "error", "text", "shown"?, "exit"?, "took"?}
                                                    a tool's result, `id` its call's; its harness's lines about the
                                                    run taken off (`shown`), and what they said (ToolResult's)
        {"kind": "note", "name", "text", "said"?}   anything else: the harness's or ag's own messages; an attachment
                                                    (`name` "image", "document"). `said`, where its harness's rules
                                                    read it: {kind (a Kind), detail} (harness_kit's Part)
    The channel's harness's own format (`harness`, as `_harness` has it) is read by its rules (harness_kit's `read_one`;
    `kind`, the Kind the event was stored as, for a piece its neighbours decided) and drawn here the same for every
    harness (`_view`); a format its rules do not read (pi's, opencode's) is drawn from its content blocks, and anything
    else shows as its readable text. A channel whose harness is not known is read by DEFAULT's rules (whose channels
    they were, before the harness was recorded). Each text, input and what was said is clipped at `chars` (None: kept
    whole)."""
    try:
        p = json.loads(payload_json) if payload_json else None
    except ValueError:
        p = None
    role = ROLES.get(event_type)
    h = harness_kit.get(harness or harness_kit.DEFAULT)
    if role is None:                         # not the conversation: a system message, the harness's or ag's notices
        out = [{"kind": "note", "name": event_type, "text": text or readable(payload_json)}]
        said = next(iter(_read(h, p, kind)), None)
        if said is not None and said.text is not None:
            out[0]["said"] = _reading(said)
    else:
        read = _read(h, p, kind)
        out = [v for x in read for v in _view(x, role)]
        if not out and isinstance(p, dict) and isinstance(p.get("content"), list):
            out = _blocks_view(p["content"], "system" if p.get("role") in ("system", "developer") else role)
        if not out:                          # a format this does not read: its words, as its type says
            words = text or readable(payload_json)
            if event_type == "agent_reasoning":
                out.append({"kind": "thinking", "text": words if words != payload_json else ""})
            elif words:
                out.append({"kind": "text", "role": role, "text": words})
    for part in out if chars is not None else []:
        for k in ("text", "input", "calls", "said", "view", "shown"):
            if k in part:
                part[k] = _clip(part[k], chars)
    return out


def _read(h: Optional["harness_kit.Harness"], payload, kind: Optional[str] = None) -> List["harness_kit.Part"]:
    """A stored piece as `h`'s rules read it on its own ([] where there are none, or it is no piece of theirs)."""
    if h is None or not isinstance(payload, dict):
        return []
    try:
        return h.read_one(payload, kind)
    except Exception:  # noqa: BLE001 - a piece the rules trip on is drawn as its words, not an error
        return []


def _reading(x: "harness_kit.Part") -> dict:
    """What a harness's rules read of a note: its Kind, and what that kind says besides (Part.detail)."""
    return {"kind": x.kind, "detail": {k: v for k, v in x.detail.items() if k != "block"}}


def _view(x: "harness_kit.Part", role: str) -> List[dict]:
    """A piece, as its harness's rules read it (harness_kit's Part), as the transcript draws it -- the same for every
    harness: a tool call (and the calls of a script), a result, thinking, an attachment, the user's or the model's
    words in the role they came in (a system message's as the system's), and the harness's own text a note."""
    if x.tool is not None:
        bare = lambda v: {k: x for k, x in (v or {}).items() if x is not None}     # noqa: E731 - what it says, no more
        call = {"kind": "call", "id": x.tool.id, "name": x.tool.name, "input": x.tool.input, "action": x.tool.action,
                "view": bare(x.tool.view)}
        if x.tool.calls:
            call["calls"] = [{"name": c.name, "input": c.input, "action": c.action, "view": bare(c.view)} for c in x.tool.calls]
        return [call]
    if x.result is not None:
        r = x.result
        return [{"kind": "result", "id": r.call_id, "error": r.error, "text": r.output,
                 **{k: v for k, v in (("shown", r.shown), ("exit", r.exit), ("took", r.took)) if v is not None}}]
    if x.kind == Kind.REASONING:
        return [{"kind": "thinking", "text": x.detail.get("thinking", x.text) or ""}]
    if x.attachment:
        return [{"kind": "note", "name": x.attachment, "text": f"[{x.attachment}]"}]
    if not (x.text or "").strip():
        return []
    if x.kind in USERS or x.kind == Kind.AGENT:
        return [{"kind": "text", "role": "system" if x.role in ("system", "developer") else role, "text": x.text}]
    return [{"kind": "note", "name": "context", "text": x.text, "said": _reading(x)}]


def _blocks_view(content: list, speaker: str) -> List[dict]:
    """Content blocks of a format no harness's rules read (pi's; an item codex sends untyped), as the transcript draws
    them: their words and thinking, any calls and results among them, an image as a note."""
    out = []
    for b in content:
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t in ("text", "input_text", "output_text"):
            if (b.get("text") or "").strip():
                out.append({"kind": "text", "role": speaker, "text": b["text"]})
        elif t in ("thinking", "redacted_thinking", "reasoning_text"):
            out.append({"kind": "thinking", "text": b.get("thinking") or b.get("text") or ""})
        elif t in ("tool_use", "server_tool_use"):
            out.append({"kind": "call", "id": b.get("id"), "name": b.get("name") or "tool", "input": b.get("input")})
        elif t in ("tool_result", "web_search_tool_result"):
            out.append({"kind": "result", "id": b.get("tool_use_id"), "error": bool(b.get("is_error")),
                        "text": _output(b.get("content"))})
        elif t in ("image", "input_image"):
            out.append({"kind": "note", "name": "image", "text": "[image]"})
    return out


def transcript(gatherer: str, channel: str, after: Optional[int] = None, before: Optional[int] = None) -> dict:
    """The channel's conversation as the transcript shows it: each event's row, type, time and
    `parts` (`parts`), oldest first, at most TRANSCRIPT_ITEMS of them -- those after row `after`,
    else the newest before row `before` (None: the newest of all). `earlier` says whether the
    channel has events before the first; reaching its newest, the items end with its pending
    events (row None): what the model answered that no call has stored yet."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        if not _channels_kept(conn):
            return dict(NOTHING_YET)
        cols = ("SELECT e.row_id, t.name AS type, e.text, e.payload_json, e.inserted_at FROM events e "
                f"LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE ifnull(e.{CHANNEL}, '') = ? AND {NOT_RECORD} ")
        if after is not None:
            rows = conn.execute(cols + "AND e.row_id > ? ORDER BY e.row_id LIMIT ?",
                                (channel, after, TRANSCRIPT_ITEMS + 1)).fetchall()
            newest = len(rows) <= TRANSCRIPT_ITEMS
            rows = rows[:TRANSCRIPT_ITEMS]
        else:
            rows = conn.execute(cols + "AND e.row_id < ? ORDER BY e.row_id DESC LIMIT ?",
                                (channel, before if before is not None else 2 ** 62, TRANSCRIPT_ITEMS)).fetchall()[::-1]
            newest = before is None
        harness = _harness(conn, channel)
        items = [{"row_id": r["row_id"], "type": r["type"] or "?", "at": _seconds(r["inserted_at"]),
                  "parts": parts(r["type"] or "?", r["payload_json"], r["text"], harness=harness)} for r in rows]
        earlier = False
        if items:
            earlier = conn.execute(f"SELECT 1 FROM events e WHERE ifnull(e.{CHANNEL}, '') = ? AND e.row_id < ? AND {NOT_RECORD} LIMIT 1",
                                   (channel, items[0]["row_id"])).fetchone() is not None
        elif after is not None:
            earlier = True
        if newest:
            for r in replies(conn, channel):
                items.append({"row_id": None, "type": r["type"], "at": _seconds(r["received_at"]),
                              "parts": parts(r["type"], r["payload_json"], r["text"], harness=harness)})
        return {"items": items, "earlier": earlier, "newest": newest}
    finally:
        conn.close()


def context(gatherer: str, read_id: int) -> dict:
    """Every item read `read_id` put in the context, in the order the model got them: its
    group, name, size and text (at most TEXT_CHARS of it; `clipped` says how much more)."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"error": f"no database for gatherer {gatherer!r}"}
    try:
        meta, cut, items = _items(conn, read_id)
        ids = _preamble_ids(meta["preamble_json"]) if meta is not None and "preamble_json" in meta.keys() else []
        known = _preambles(conn, ids)
        preamble = [{"position": None, "group": PREAMBLE, "name": known[i]["name"], "tokens": known[i]["tokens"],
                     "row_id": None, "made_id": None, "at": None, "text": known[i]["text"]} for i in ids if i in known]
        for it in preamble + items:
            it["clipped"] = max(0, len(it["text"]) - TEXT_CHARS)
            it["text"] = it["text"][:TEXT_CHARS]
        real = meta["real_tokens"] if meta is not None and "real_tokens" in meta.keys() else None
        counted = sum(it["tokens"] for it in preamble + items)
        return {"read_id": read_id, "cut": cut, "at": _seconds(meta["read_at"]) if meta else None,
                "basis": meta["basis"] if meta is not None else None, "real_tokens": real,
                "tokens": sum(it["tokens"] for it in items), "preamble": preamble,
                "not_counted": max(0, real - counted) if real else None, "items": items}
    finally:
        conn.close()


# ---------------------------------------------------------------- the Gatherer's own model calls

def llm_calls() -> List[dict]:
    """The Gatherer's model calls, as its call log keeps them (<home>/logs/llm): each one's
    purpose, model, start, seconds, tokens in and out, error, and the job it ran for when
    the worker named it (`job`: gatherer, job, id, properties)."""
    out = []
    for path in sorted(glob.glob(os.path.join(paths.llm_log_dir(), "*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                rec = json.load(fh)
        except (OSError, ValueError):
            continue
        usage = rec.get("usage") or {}
        tin = usage.get("prompt_tokens", usage.get("input_tokens"))
        tout = usage.get("completion_tokens", usage.get("output_tokens"))
        out.append({"purpose": rec.get("purpose"), "model": rec.get("model"), "started": _seconds(rec.get("started")),
                    "seconds": rec.get("seconds"), "tokens_in": tin if isinstance(tin, int) else 0,
                    "tokens_out": tout if isinstance(tout, int) else 0, "error": rec.get("error"),
                    "job": rec.get("job") if isinstance(rec.get("job"), dict) else None})
    return out


def _belongs(call: dict, gatherer: str, channel: str, builds: List[dict], checks: List[dict]) -> bool:
    """Whether a model call was made for this agent: as its job says, else (a log from before
    jobs were named) by time -- within one of its builds, or one of its new-task checks."""
    job = call.get("job")
    if job:
        return job.get("gatherer") == gatherer and (job.get("properties") or {}).get("channel") in (channel, None)
    t = call.get("started")
    if t is None:
        return False
    if call.get("purpose") == "boundary":
        return any(c["asked"] and c["asked"] - 1 <= t <= (c["decided"] or c["asked"]) + 1 for c in checks)
    return any(b["started"] and b["started"] - 1 <= t <= (b["finished"] or time.time()) + 1 for b in builds)


def _cost(model: Optional[str], tin: int, tout: int) -> Optional[float]:
    """The call's cost in USD by LiteLLM's price table, None when it has no price for the model."""
    if not model or "/" not in model or model.split("/", 1)[0] in ("codex", "claude-code"):
        return None
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")    # the price table it ships: no fetch
    os.environ.setdefault("LITELLM_LOG", "ERROR")
    try:
        import litellm
        a, b = litellm.cost_per_token(model=model, prompt_tokens=tin, completion_tokens=tout)
        return float(a) + float(b)
    except Exception:  # noqa: BLE001 - an unpriced model costs "unknown", not an error
        return None


def _llm_summary(calls: List[dict]) -> dict:
    by: Dict[str, dict] = {}
    for c in calls:
        p = by.setdefault(c["purpose"] or "?", {"purpose": c["purpose"] or "?", "calls": 0, "tokens_in": 0,
                                                "tokens_out": 0, "seconds": 0.0, "errors": 0, "cost": 0.0,
                                                "unpriced": 0, "models": set()})
        p["calls"] += 1
        p["tokens_in"] += c["tokens_in"]
        p["tokens_out"] += c["tokens_out"]
        p["seconds"] += c["seconds"] or 0
        p["errors"] += 1 if c["error"] else 0
        p["models"].add(c["model"] or "?")
        cost = _cost(c["model"], c["tokens_in"], c["tokens_out"])
        if cost is None:
            p["unpriced"] += 1
        else:
            p["cost"] += cost
    rows = [dict(p, models=sorted(p["models"]), seconds=round(p["seconds"], 1)) for p in by.values()]
    rows.sort(key=lambda p: -p["calls"])
    total = {k: sum(p[k] for p in rows) for k in ("calls", "tokens_in", "tokens_out", "errors", "cost", "unpriced")}
    return {"by_purpose": rows, "total": total,
            "calls": [{k: c[k] for k in ("purpose", "started", "seconds", "tokens_in", "tokens_out")} for c in calls]}


def snapshot(app_record_types: Sequence[str] = ()) -> dict:
    """The agents' part of a page that stands alone (`galaxia --out`): the home (`home`, with the app records
    of `app_record_types`), every agent over time, and the last read's contents of each (by kind, and item by item).
    The application folds in its own (application_layer/server/views/home.py's `snapshot`: the reader's records, the avatars)."""
    h = home(app_record_types=app_record_types)
    llm = llm_calls()
    agents, reads, contexts = {}, {}, {}
    for g in h["gatherers"]:
        for a in g["agents"]:
            detail = agent(g["name"], a["channel"], llm)
            agents[f"{g['name']}\u0000{a['channel']}"] = detail
            if detail.get("reads"):
                rid = detail["reads"][-1]["read_id"]
                reads[f"{g['name']}\u0000{rid}"] = read(g["name"], rid)
                contexts[f"{g['name']}\u0000{rid}"] = context(g["name"], rid)
    return {"home": h, "agents": agents, "reads": reads, "contexts": contexts}
