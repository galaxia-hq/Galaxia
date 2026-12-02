"""The home's agents as a group's log says them (DESIGN.md, "Step 20c", phase 5: the home read on read models): the
SQL the view's home read runs, each answer the store's typed record -- what the view's home.py fills with the sessions
started here and every agent's status, and makes the wire's records of once, at the end (the view's records.py).

    AgentRead                 an agent of a database as the home lists it, read from its log: its events and model
                              calls, their sizes, its process (the one of its newest call that named one, `called`; the
                              one that holds it open, `holder`), its harness, last message, recap and name, its latest
                              activity -- or, `started`, one started here with no event yet, of its row alone
    agents_of(conn, now, only)  each agent of the database (`only`: those channels), newest created first
    process_of(conn, channel)   the process of its newest call that named one, or that holds it open now: Process
    names_of(conn)            each channel's name: NameRead
    app_records(conn, types, instances)
                              the records of `types` the app host kept of its instances, oldest first (`instances`:
                              those alone): AppRecordRead
    has_conversation(conn, channel)
                              whether the database holds a conversation of the agent (a model call, or an event of its
                              conversation)
    read_sent(conn, read_id), running_builds(conn)
                              what a read sent, all told; the channels a build runs for

Each record a slots dataclass, read by attribute; `wire` the JSON a part of the home's record says of it (NameRead's,
RecapRead's, HolderRead's: a holder of the platform's own marked `platform`)."""

import sqlite3
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, cast

from galaxia.agents import harnesses as kinds
from galaxia.agents.model.agent import HarnessName
from galaxia.agents.knowledge.agents import agent_records
from galaxia.agents import log as agent_log
from galaxia.utils.processes import recorded

def _alive(pid: Any, started: Any) -> Optional[bool]:
    """Whether the process recorded runs (the utility's `alive`, asked as it is now: its pid and start untyped)."""
    got: Optional[bool] = cast(Any, recorded).alive(pid, started)
    return got


@dataclass(slots=True)
class NameRead:
    """A channel's name: the reader's (`by` "user"), else the newest another gave (its harness's, the platform's)."""
    text: str
    by: Optional[str]

    def wire(self) -> Dict[str, Any]:
        return {"text": self.text, "by": self.by}


@dataclass(slots=True)
class RecapRead:
    """What its harness said it did while the user was away, cut to a line, and when."""
    text: str
    at: Optional[float]

    def wire(self) -> Dict[str, Any]:
        return {"text": self.text, "at": self.at}


@dataclass(slots=True)
class HolderRead:
    """The process that holds its session open (ag's `_open`): its pid, what opened it -- and, the view's to mark, whether
    it is the platform's own (its terminal, or a process under it)."""
    pid: int
    by: Optional[str]
    platform: bool = False

    def wire(self) -> Dict[str, Any]:
        return {"pid": self.pid, "by": self.by, "platform": True} if self.platform else {"pid": self.pid, "by": self.by}


@dataclass(slots=True)
class Process:
    """The process ag recorded with an agent's newest call that named one (`called`), or that holds it open now
    (`holder`): its pid, whether it runs (None: not known), since when it has it."""
    pid: Optional[int] = None
    alive: Optional[bool] = None
    since: Optional[float] = None
    called: bool = False
    holder: Optional[HolderRead] = None


@dataclass(slots=True)
class AgentRead:
    """An agent of a database as the home lists it (module doc). `pid`, `alive` and `since` are its process's: of its
    newest call that named one (`called`), or of the process that holds it open (`holder`), which comes first; `since`
    said only where one of them is known. `watch`, the process seen running, which the home's reads watch (the index's).
    `started`: one started here with no event yet (the view's, of its row alone): no `pid`, `alive` nor `said_at` then."""
    channel: str
    events: int = 0
    created: Optional[float] = None
    last_event: Optional[float] = None
    reads: int = 0
    last_read: Optional[float] = None
    cwd: Optional[str] = None
    tasks: int = 0
    est_tokens: Optional[int] = None
    real_tokens: Optional[int] = None
    limit_tokens: Optional[int] = None
    sent_tokens: Optional[int] = None
    pid: Optional[int] = None
    alive: Optional[bool] = None
    since: Optional[float] = None
    called: bool = False
    holder: Optional[HolderRead] = None
    harness: Optional[HarnessName] = None
    last_user_message: Optional[str] = None
    recap: Optional[RecapRead] = None
    name: Optional[NameRead] = None
    last: Optional[float] = None
    building: bool = False
    said_at: Optional[float] = None
    watch: Optional[Tuple[Any, Any]] = None
    started: bool = False

    def took(self, p: "Process") -> None:
        """Its process as `_called_from` / `_holders` found it, as the wire's `update`s laid it out."""
        if p.called:
            self.pid, self.alive, self.since, self.called = p.pid, p.alive, p.since, True
        if p.holder is not None:
            self.holder, self.pid, self.alive, self.since = p.holder, p.pid, True, p.since


@dataclass(slots=True)
class AppRecordRead:
    """A record the app host kept of one of a group's app instances: its type, app, instance and payload (as JSON
    read, None where it is no object)."""
    type: str
    app: Optional[str]
    instance: Optional[str]
    payload: Any

    def wire(self) -> Dict[str, Any]:
        return {"type": self.type, "app": self.app, "instance": self.instance, "payload": self.payload}


def running_builds(conn: sqlite3.Connection) -> Set[str]:
    if "_builds" not in agent_log.tables(conn):
        return set()
    return {str(r[0]) for r in conn.execute("SELECT channel_key FROM _builds WHERE status = 'running'")}


def has_conversation(conn: sqlite3.Connection, channel: str) -> bool:
    """Whether the database holds a conversation of the agent `channel`: a model call of it (`_reads`), or an event of its
    conversation. What it was only told (TOLD: an app's notes of what the user does in it, written before its first
    call) and the records of it (its name, its app attached) are none. sqlite3.Error: the database could not be read."""
    if agent_log.CHANNEL in agent_log.columns(conn, "_reads") and conn.execute(
            f"SELECT 1 FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ? LIMIT 1", (channel,)).fetchone():
        return True
    if agent_log.CHANNEL not in agent_log.columns(conn, "events"):
        return False
    return conn.execute(f"SELECT 1 FROM events e WHERE ifnull(e.{agent_log.CHANNEL}, '') = ? AND {agent_log.NOT_RECORD} "
                        f"AND e.event_type_id NOT IN (SELECT event_type_id FROM event_types WHERE name IN ({agent_log.TOLD_SQL})) "
                        f"LIMIT 1", (channel,)).fetchone() is not None


def agents_of(conn: sqlite3.Connection, now: float, only: Optional[Set[str]] = None) -> List[AgentRead]:
    """The database's agents (`only`: those channels of them alone), newest created first."""
    if agent_log.CHANNEL not in agent_log.columns(conn, "events"):
        return []
    sizes = [c for c in ("est_tokens", "real_tokens", "limit_tokens") if c in agent_log.columns(conn, "_reads")]
    out: Dict[str, AgentRead] = {}
    asked = tuple(only or ())                        # by ifnull(channel, ''), as ag's indexes have it: not every event read
    def which(e: str) -> str:
        return "" if only is None else f" AND ifnull({e}{agent_log.CHANNEL}, '') IN ({', '.join('?' * len(asked))})"
    for r in conn.execute(f"SELECT {agent_log.CHANNEL} AS ch, count(*) AS n, min(inserted_at) AS first, max(inserted_at) AS last FROM events e "
                          f"WHERE {agent_log.CHANNEL} IS NOT NULL AND {agent_log.NOT_RECORD}{which('e.')} GROUP BY {agent_log.CHANNEL}", asked):
        out[r["ch"]] = AgentRead(channel=r["ch"], events=r["n"], created=agent_log.seconds(r["first"]),
                                 last_event=agent_log.seconds(r["last"]))
    if agent_log.CHANNEL in agent_log.columns(conn, "_reads"):
        cols = agent_log.columns(conn, "_reads")
        for r in conn.execute(f"SELECT {agent_log.CHANNEL} AS ch, count(*) AS n, max(read_at) AS last FROM _reads WHERE 1{which('')} "
                              f"GROUP BY {agent_log.CHANNEL}", asked):
            if r["ch"] in out:
                a = out[r["ch"]]
                a.reads, a.last_read = r["n"], agent_log.seconds(r["last"])
        cwd = "p_cwd" in cols
        process = [c for c in ("pid", "pid_started") if c in cols]
        for ch, a in out.items():
            last = conn.execute(f"SELECT {', '.join(['read_id'] + sizes + (['p_cwd'] if cwd else []))} FROM _reads "
                                f"WHERE ifnull({agent_log.CHANNEL}, '') = ? ORDER BY read_id DESC LIMIT 1", (ch,)).fetchone()
            if last is not None:
                for k in sizes:
                    setattr(a, k, last[k])
                a.cwd = last["p_cwd"] if cwd else None
                a.sent_tokens = read_sent(conn, last["read_id"])
            if len(process) == 2:                    # the newest call that named its process
                a.took(_called_from(conn, ch))
    for ch, held in _holders(conn).items():          # which process has each session open (ag's launcher, its calls)
        if ch in out:
            out[ch].took(held)
    if "tasks" in agent_log.tables(conn):
        for r in conn.execute("SELECT channel_key AS ch, count(*) AS n FROM tasks GROUP BY channel_key"):
            if r["ch"] in out:
                out[r["ch"]].tasks = r["n"]
    answered: Dict[str, Optional[float]] = {}        # each agent's newest answer, recorded as it came (`reply_*`)
    for ch, t in conn.execute(f"SELECT e.{agent_log.CHANNEL}, max(e.inserted_at) FROM events e JOIN event_types t ON "
                              f"t.event_type_id = {'e' if only is None else '+e'}.event_type_id WHERE t.name IN ('reply_part', "
                              f"'reply_end') AND e.{agent_log.CHANNEL} IS NOT NULL{which('e.')} GROUP BY e.{agent_log.CHANNEL}", asked):
        answered[ch] = max(answered.get(ch) or 0, agent_log.seconds(t) or 0) or None
    building = running_builds(conn)
    last_user: Dict[str, Tuple[Optional[str], Optional[str]]] = {}   # each agent's newest user message: what it was
    user_at: Dict[str, Optional[float]] = {}         # last asked -- as the user typed it, where it was kept
    words = "e.p_words" if "p_words" in agent_log.columns(conn, "events") else "NULL"
    for ch, text, payload, said, stored in conn.execute(   # not a background agent's report, which comes as one (HANDBACK)
            f"SELECT e.{agent_log.CHANNEL}, e.text, e.payload_json, {words}, e.inserted_at FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"WHERE t.name = 'user_message' AND e.row_id IN (SELECT max(e2.row_id) FROM events e2 "
            f"JOIN event_types t2 ON t2.event_type_id = e2.event_type_id WHERE t2.name = 'user_message' "
            f"AND ifnull(e2.text, '') NOT LIKE '%[Subagent hand-back]%'{agent_log.kept(agent_log.tables(conn), 'e2')} GROUP BY e2.{agent_log.CHANNEL})"):
        last_user[ch] = (said, None) if said is not None else (None, (text if text else agent_log.readable(payload)) or "")
        user_at[ch] = agent_log.seconds(stored)               # and when ag stored it: as a read began, before its context is built
    recaps: Dict[str, RecapRead] = {}                # each agent's newest recap (Claude Code's, while the user was away)
    found = [(ch, at, (agent_log.parsed(raw) or {}).get("text")) for ch, at, raw in conn.execute(
        f"SELECT e.{agent_log.CHANNEL}, e.inserted_at, e.payload_json FROM events e WHERE e.row_id IN (SELECT max(x.row_id) FROM "
        f"events x JOIN event_types t ON t.event_type_id = x.event_type_id WHERE t.name = 'recap' GROUP BY x.{agent_log.CHANNEL})")]
    for ch, made, text in found:
        if ch and (ch not in recaps or (agent_log.seconds(made) or 0) >= (recaps[ch].at or 0)):
            recaps[ch] = RecapRead(text=" ".join((text or "").split())[:600], at=agent_log.seconds(made))
    names = names_of(conn)
    for ch, a in out.items():
        a.harness = agent_records.harness_in(conn, ch)
        typed, text = last_user.get(ch, (None, ""))
        said = typed if typed is not None else kinds.words(text or "", a.harness)[1]   # as the user typed it
        a.last_user_message = " ".join(said.split())[:600] or None
        a.recap = recaps.get(ch)
        a.name = names.get(ch)
        # its latest activity: its newest call or answer, not a side call's events; its newest event only where it has
        # neither (a harness whose calls ag does not see). One with an answer and no call -- its read log left behind by
        # `ag home merge`, which copies a group's events alone -- is active as of that answer, not of what was stored
        # after it (the answer's own events, an app's note), so a reader who looked at it since sees it not Finished
        a.last = max(a.last_read or 0, answered.get(ch) or 0) or (None if a.reads else a.last_event)
        a.building = ch in building
        a.said_at = user_at.get(ch)          # when the newest message was stored: as a read began, before it is recorded
    return sorted(out.values(), key=lambda a: a.created or 0, reverse=True)   # newest created first


def process_of(conn: sqlite3.Connection, channel: str) -> Process:
    """The process ag recorded with the channel's newest call that named one -- or that holds it open now, which comes
    first: its pid, alive (None: none recorded, or it cannot be told), since (when it began having it) and holder (the
    one that holds it); none of them for none."""
    out = Process()
    if agent_log.CHANNEL in agent_log.columns(conn, "_reads") and {"pid", "pid_started"} <= agent_log.columns(conn, "_reads"):
        got = _called_from(conn, channel)
        if got.called:
            out = got
    held = _holders(conn, channel).get(channel)
    if held is not None:
        out.pid, out.alive, out.since, out.holder = held.pid, held.alive, held.since, held.holder
    return out


def _called_from(conn: sqlite3.Connection, channel: str) -> Process:
    """The process of the channel's newest call that named one: its pid, whether it runs, since (its first call); none
    (not `called`) for none."""
    p = conn.execute(f"SELECT pid, pid_started FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ? AND pid IS NOT NULL "
                     f"ORDER BY read_id DESC LIMIT 1", (channel,)).fetchone()
    if p is None:
        return Process()
    since = conn.execute(f"SELECT min(read_at) FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ? AND pid = ? AND pid_started = ?",
                         (channel, p[0], p[1])).fetchone()[0]
    return Process(pid=p[0], alive=_alive(p[0], p[1]), since=agent_log.seconds(since), called=True)


def _holders(conn: sqlite3.Connection, channel: Optional[str] = None) -> Dict[str, Process]:
    """The sessions a process that still runs (or cannot be told not to) holds open (ag's `_open`), by session (`channel`:
    its alone): its holder, pid, alive (True), since (when it opened it)."""
    if "_open" not in agent_log.tables(conn):
        return {}
    rows = conn.execute("SELECT session, pid, pid_started, opened_by, opened_at FROM _open"
                        + (" WHERE session = ?" if channel is not None else ""), (channel,) if channel is not None else ())
    return {ch: Process(pid=pid, alive=True, since=agent_log.seconds(opened), holder=HolderRead(pid=pid, by=by))
            for ch, pid, started, by, opened in rows if _alive(pid, started) is not False}


def session_holder(conn: sqlite3.Connection, session_id: str) -> Optional[HolderRead]:
    """The process that has the session open, as the group says, and still runs -- its `_open` row (a launcher's claim,
    or a call's), else the process its newest call named; None: none, or none that can be told (the runtime's check
    before it opens a session: sessions.py's `holder`). sqlite3.Error as the database raises it."""
    tables = agent_log.tables(conn)
    rows: List[Tuple[Any, Any, str]] = []
    if "_open" in tables:
        rows += [(r[0], r[1], r[2]) for r in conn.execute(
            "SELECT pid, pid_started, opened_by FROM _open WHERE session = ?", (session_id,))]
    cols: Set[str] = {r[1] for r in conn.execute("PRAGMA table_info(_reads)")} if "_reads" in tables else set()
    if {"pid", "pid_started", "p_channel"} <= cols:
        rows += [(r[0], r[1], "call") for r in conn.execute(
            "SELECT pid, pid_started FROM _reads WHERE ifnull(p_channel, '') = ? AND pid IS NOT NULL ORDER BY read_id DESC LIMIT 1",
            (session_id,))]
    for pid, started, by in rows:
        if _alive(pid, started):
            return HolderRead(pid=pid, by=by)
    return None


def app_records(conn: sqlite3.Connection, types: Sequence[str], instances: Optional[Set[str]] = None) -> List[AppRecordRead]:
    """The records of `types` (some of APP_RECORDS) the app host kept of app instances, oldest first -- of `instances`
    alone, where given. Read by type (its index): few rows. [] for no types, or a database that keeps no app's
    columns."""
    if not types or agent_log.CHANNEL not in agent_log.columns(conn, "events") or not {"p_app", "p_instance"} <= agent_log.columns(conn, "events"):
        return []
    asked = tuple(types)
    rows = conn.execute(f"SELECT t.name, e.p_app, e.p_instance, e.payload_json FROM events e JOIN event_types t "
                        f"ON t.event_type_id = e.event_type_id WHERE t.name IN ({', '.join('?' * len(asked))}) "
                        "ORDER BY e.row_id", asked).fetchall()
    return [AppRecordRead(type=kind, app=app, instance=instance, payload=agent_log.parsed(raw))
            for kind, app, instance, raw in rows if instances is None or instance in instances]


def names_of(conn: sqlite3.Connection) -> Dict[str, NameRead]:
    """Each channel's name: the reader's newest (`by` "user", given in the platform: naming.py), else the newest another
    gave (codex's title for its thread, Claude Code's for its session) -- from the `name` records. A reader's "" takes
    theirs back."""
    given: List[Tuple[Any, Any, Any, Any]] = []
    for ch, at, raw in conn.execute(f"SELECT e.{agent_log.CHANNEL}, e.inserted_at, e.payload_json FROM events e JOIN event_types t "
                                    f"ON t.event_type_id = e.event_type_id WHERE t.name = 'name' ORDER BY e.row_id"):
        got: Dict[str, Any] = agent_log.parsed(raw) or {}
        given.append((ch, got.get("by"), got.get("text"), at))
    users: Dict[str, NameRead] = {}
    others: Dict[str, NameRead] = {}
    for ch, by, text, _named in sorted(given, key=lambda g: agent_log.seconds(g[3]) or 0):
        if ch:
            (users if by == "user" else others)[ch] = NameRead(text=" ".join((text or "").split())[:120], by=by)
    return {**others, **{ch: n for ch, n in users.items() if n.text}}


def read_sent(conn: sqlite3.Connection, read_id: int) -> int:
    """ag's count of all read `read_id` sent: what it returned, added up."""
    return conn.execute("SELECT coalesce(sum(e.tokens), 0) + coalesce(sum(m.tokens), 0) FROM _read_items i "
                        "LEFT JOIN events e ON e.row_id = i.row_id LEFT JOIN _made_items m ON m.made_id = i.made_id "
                        "WHERE i.read_id = ?", (read_id,)).fetchone()[0]
