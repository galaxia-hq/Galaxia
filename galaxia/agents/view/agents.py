"""Who exists (the view, DESIGN.md "Step 19b"): the agents the agent layer started, as AgentAPI's `session` and
`sessions` give them -- each with what its runtime holds of it now (its queue, its terminal, its process) -- the home's
groups, and what a new agent can run on here.

    sessions(registry)                 every agent started here, newest first
    session(registry, agent)           one of them; NotFound for one not started here
    group_names()                      the home's groups, by name (but those merged into another)
    has_calls(group, agent)            whether it has made a model call (its harness has saved it then)
    runs_under(group)                  the group ag runs a write of `group`'s under (an agent on its own's: the one it left)
    harnesses(), models(harness)       what a new agent can run on here, and a harness's models
    start_options()                    what a new agent can start with: permission modes, terminals, harnesses
    harness_info()                     what the page shows of each harness: its label, mark, what it can do
    agents_of(conn, now, only)         each agent of a database as the home lists it, read by its SQL (`only`: those
                                       channels): its events, reads, sizes, process, tasks, name, harness, last message
    process_of(conn, channel), names_of(conn, tables), app_records(conn, group, types), has_conversation(group, channel)
                                       its process; each channel's name; the app host's records; whether it has a
                                       conversation (a model call, or an event of its conversation)

`registry` is the runtime's (runtime/registry.py's Sessions); None, where none runs (a page made with no server): no
agent started here.
"""

from typing import Any, Dict, List, Optional, Sequence

from galaxia.agents import harnesses as kinds
from galaxia.agents.model.errors import NotFound
from galaxia.agents.model.agent import NOTHING_RUNNING, Listed
from galaxia.agents.model.types import AgentId, Harness
from galaxia.agents.runtime import sessions as runtime
from galaxia.agents.store import agent_records
from galaxia.agents.store import db as store, groups as store_groups, log as agent_log
from galaxia.core import home as paths
from galaxia.agents.view import placement
from galaxia.utils.processes import recorded
from galaxia.agents.harnesses import registry


def sessions(registry: Any) -> List[Listed]:
    """Every session started from the platform, newest first, as its table has it (the registry's `list`)."""
    return registry.list() if registry is not None else []


def session(registry: Any, agent: AgentId) -> Listed:
    """The agent's session, as `sessions` lists it."""
    row = next((x for x in sessions(registry) if x.agent.id == agent), None)
    if row is None:
        raise NotFound(f"no session {agent} started from the platform")
    return row


def session_of(listed: Listed) -> Dict[str, Any]:
    """An agent as AgentAPI's `session` and `sessions` give it (the wire's, until step 20c's phase 5 types it): its
    row's fields under the table's names (Agent.session()), and -- the registry's, not the store's alone -- what the
    runtime holds of it now."""
    out = listed.agent.session()
    now = listed.now
    if now is NOTHING_RUNNING:                  # (most: the runtime runs nothing for it)
        out.update(queued=[], terminal=False, answer=None, typed=None, stopped_at=None, shown=None, box=None,
                   fullscreen=False, pid=None, since=None, sent=[])
    elif now is not None:
        out.update(queued=list(now.queued), terminal=now.terminal,
                   answer=now.answer.said() if now.answer is not None else None, typed=now.typed,
                   stopped_at=now.stopped_at, shown=now.shown, box=now.box, fullscreen=now.fullscreen, pid=now.pid,
                   since=now.since, sent=[{"cid": m.cid, "text": m.text, "at": m.at} for m in now.sent])
    return out


def group_names() -> List[str]:
    """The home's groups, by name (groups.py's `group_names`): each with a log or a config of its own, but those
    merged into another."""
    return store_groups.group_names()


def has_calls(group: str, agent: AgentId) -> bool:
    """Whether the agent has made a model call (sessions.py's `_has_calls`): its harness has saved it then."""
    return runtime._has_calls(group, agent)


def runs_under(group: str) -> str:
    """The group ag runs a write of `group`'s under (groups.py's `runs_under`): `group` -- or, an agent on its own's
    (`self:<id>`), the group it left: ag keeps a log for the home's groups alone."""
    return store_groups.runs_under(group)


def harnesses() -> List[Harness]:
    """Those a new session can run on here (sessions.py's `available`), as harness_kit knows each: its label,
    whether it runs in a terminal and headless; harness_kit's DEFAULT first, the one `start` takes for none."""
    out = []
    for name in sorted(runtime.available(), key=lambda n: n != kinds.DEFAULT):
        h = kinds.get(name)
        if h is not None:
            out.append(Harness(name=name, label=h.label or name, default=name == kinds.DEFAULT,
                               terminal=h.runs_in_terminal, headless=bool(h.headless)))
    return out


def models(harness: str) -> Dict[str, Any]:
    """As the harness lists them (sessions.py's `models`)."""
    return runtime.models(harness)


def start_options() -> Dict[str, Any]:
    return {"permission_modes": list(runtime.PERMISSION_MODES), "terminals": runtime.TERMINALS,
            "harnesses": runtime.available()}



def running_builds(conn) -> set:
    if "_builds" not in agent_log.tables(conn):
        return set()
    return {r[0] for r in conn.execute("SELECT channel_key FROM _builds WHERE status = 'running'")}


_HARNESS_INFO: Optional[Dict[str, dict]] = None


def harness_info() -> Dict[str, dict]:
    """What the page shows of each harness harness_kit knows, by its name -- the page names none itself:
        label       its name, for a person
        mark        its mark, an SVG (galaxia/agents/harnesses/<folder>/mark.svg); None: it has none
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
    if _HARNESS_INFO is None:                       # (each harness's info: its plugin's, the registry's)
        _HARNESS_INFO = {n: {"label": i.label, "mark": i.mark, "runs": i.terminal, "fullscreen": i.fullscreen,
                             "stopped": dict(i.stopped_says), "ask_says": dict(i.ask_says),
                             "asks_shown_again": i.asks_shown_again, "reply_block": i.reply_block, "mcp": i.mcp,
                             "memory_folder": i.memory_folder, "saves": dict(i.saves)}
                         for n in registry.load() for p in [registry.get(n)] if p is not None for i in [p.info]}
    return _HARNESS_INFO


def has_conversation(group: str, channel: str) -> bool:
    """Whether `gatherer` holds a conversation of the agent `channel`: a model call of it (`_reads`), or an event of its
    conversation. What it was only told (TOLD: an app's notes of what the user does in it, written before its first
    call) and the records of it (its name, its app attached) are none. sqlite3.Error: the database could not be read."""
    conn = store.group_db(group)
    if conn is None:
        return False
    try:
        if agent_log.CHANNEL in agent_log.columns(conn, "_reads") and conn.execute(
                f"SELECT 1 FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ? LIMIT 1", (channel,)).fetchone():
            return True
        if agent_log.CHANNEL not in agent_log.columns(conn, "events"):
            return False
        return conn.execute(f"SELECT 1 FROM events e WHERE ifnull(e.{agent_log.CHANNEL}, '') = ? AND {agent_log.NOT_RECORD} "
                            f"AND e.event_type_id NOT IN (SELECT event_type_id FROM event_types WHERE name IN ({agent_log.TOLD_SQL})) "
                            f"LIMIT 1", (channel,)).fetchone() is not None
    finally:
        conn.close()


def agents_of(conn, now: float, only: Optional[set] = None) -> List[dict]:
    """The gatherer's agents (`only`: those channels of them alone)."""
    if agent_log.CHANNEL not in agent_log.columns(conn, "events"):
        return []
    sizes = [c for c in ("est_tokens", "real_tokens", "limit_tokens") if c in agent_log.columns(conn, "_reads")]
    out: Dict[str, dict] = {}
    asked = tuple(only or ())                        # by ifnull(channel, ''), as ag's indexes have it: not every event read
    which = lambda e: "" if only is None else f" AND ifnull({e}{agent_log.CHANNEL}, '') IN ({', '.join('?' * len(asked))})"  # noqa: E731
    for r in conn.execute(f"SELECT {agent_log.CHANNEL} AS ch, count(*) AS n, min(inserted_at) AS first, max(inserted_at) AS last FROM events e "
                          f"WHERE {agent_log.CHANNEL} IS NOT NULL AND {agent_log.NOT_RECORD}{which('e.')} GROUP BY {agent_log.CHANNEL}", asked):
        out[r["ch"]] = {"channel": r["ch"], "events": r["n"], "created": agent_log.seconds(r["first"]), "last_event": agent_log.seconds(r["last"]), "reads": 0,
                        "last_read": None, "cwd": None, "tasks": 0, "est_tokens": None, "real_tokens": None,
                        "limit_tokens": None, "sent_tokens": None, "pid": None, "alive": None}
    if agent_log.CHANNEL in agent_log.columns(conn, "_reads"):
        cols = agent_log.columns(conn, "_reads")
        for r in conn.execute(f"SELECT {agent_log.CHANNEL} AS ch, count(*) AS n, max(read_at) AS last FROM _reads WHERE 1{which('')} "
                              f"GROUP BY {agent_log.CHANNEL}", asked):
            if r["ch"] in out:
                out[r["ch"]].update(reads=r["n"], last_read=agent_log.seconds(r["last"]))
        cwd = "p_cwd" in cols
        process = [c for c in ("pid", "pid_started") if c in cols]
        for ch, a in out.items():
            last = conn.execute(f"SELECT {', '.join(['read_id'] + sizes + (['p_cwd'] if cwd else []))} FROM _reads "
                                f"WHERE ifnull({agent_log.CHANNEL}, '') = ? ORDER BY read_id DESC LIMIT 1", (ch,)).fetchone()
            if last is not None:
                a.update({k: last[k] for k in sizes}, cwd=last["p_cwd"] if cwd else None,
                         sent_tokens=read_sent(conn, last["read_id"]))
            if len(process) == 2:                    # the newest call that named its process
                a.update(_called_from(conn, ch))
    for ch, held in _holders(conn).items():          # which process has each session open (ag's launcher, its calls)
        if ch in out:
            out[ch].update(held)
    if "tasks" in agent_log.tables(conn):
        for r in conn.execute("SELECT channel_key AS ch, count(*) AS n FROM tasks GROUP BY channel_key"):
            if r["ch"] in out:
                out[r["ch"]]["tasks"] = r["n"]
    answered = {}                                    # each agent's newest answer, recorded as it came (`reply_*`)
    for ch, t in conn.execute(f"SELECT e.{agent_log.CHANNEL}, max(e.inserted_at) FROM events e JOIN event_types t ON "
                              f"t.event_type_id = {'e' if only is None else '+e'}.event_type_id WHERE t.name IN ('reply_part', "
                              f"'reply_end') AND e.{agent_log.CHANNEL} IS NOT NULL{which('e.')} GROUP BY e.{agent_log.CHANNEL}", asked):
        answered[ch] = max(answered.get(ch) or 0, agent_log.seconds(t) or 0) or None
    building = running_builds(conn)
    last_user, user_at = {}, {}                      # each agent's newest user message: what it was last asked --
    words = "e.p_words" if "p_words" in agent_log.columns(conn, "events") else "NULL"   # as the user typed it, where it was kept
    for ch, text, payload, said, stored in conn.execute(   # not a background agent's report, which comes as one (HANDBACK)
            f"SELECT e.{agent_log.CHANNEL}, e.text, e.payload_json, {words}, e.inserted_at FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"WHERE t.name = 'user_message' AND e.row_id IN (SELECT max(e2.row_id) FROM events e2 "
            f"JOIN event_types t2 ON t2.event_type_id = e2.event_type_id WHERE t2.name = 'user_message' "
            f"AND ifnull(e2.text, '') NOT LIKE '%[Subagent hand-back]%'{agent_log.kept(agent_log.tables(conn), 'e2')} GROUP BY e2.{agent_log.CHANNEL})"):
        last_user[ch] = (said, None) if said is not None else (None, (text if text else agent_log.readable(payload)) or "")
        user_at[ch] = agent_log.seconds(stored)               # and when ag stored it: as a read began, before its context is built
    tables = agent_log.tables(conn)
    recaps = {}                                      # each agent's newest recap (Claude Code's, while the user was away)
    found = [(ch, at, (agent_log.parsed(raw) or {}).get("text")) for ch, at, raw in conn.execute(
        f"SELECT e.{agent_log.CHANNEL}, e.inserted_at, e.payload_json FROM events e WHERE e.row_id IN (SELECT max(x.row_id) FROM "
        f"events x JOIN event_types t ON t.event_type_id = x.event_type_id WHERE t.name = 'recap' GROUP BY x.{agent_log.CHANNEL})")]
    for ch, made, text in found:
        if ch and (ch not in recaps or (agent_log.seconds(made) or 0) >= (recaps[ch]["at"] or 0)):
            recaps[ch] = {"text": " ".join((text or "").split())[:600], "at": agent_log.seconds(made)}
    names = names_of(conn, tables)
    for ch, a in out.items():
        a["harness"] = agent_records.harness_in(conn, ch)
        typed, text = last_user.get(ch, (None, ""))
        said = typed if typed is not None else kinds.words(text, a["harness"])[1]   # as the user typed it
        a["last_user_message"] = " ".join(said.split())[:600] or None
        a["recap"] = recaps.get(ch)
        a["name"] = names.get(ch)
        # its latest activity: its newest call or answer, not a side call's events; its newest event only where it has
        # neither (a harness whose calls ag does not see). One with an answer and no call -- its read log left behind by
        # `ag home merge`, which copies a group's events alone -- is active as of that answer, not of what was stored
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
    if agent_log.CHANNEL in agent_log.columns(conn, "_reads") and {"pid", "pid_started"} <= agent_log.columns(conn, "_reads"):
        out.update(_called_from(conn, channel))
    out.update(_holders(conn, channel).get(channel) or {})
    return out


def _called_from(conn, channel: str) -> dict:
    """The process of the channel's newest call that named one: {pid, alive, since (its first call)}; {} for none."""
    p = conn.execute(f"SELECT pid, pid_started FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ? AND pid IS NOT NULL "
                     f"ORDER BY read_id DESC LIMIT 1", (channel,)).fetchone()
    if p is None:
        return {}
    since = conn.execute(f"SELECT min(read_at) FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ? AND pid = ? AND pid_started = ?",
                         (channel, p[0], p[1])).fetchone()[0]
    return {"pid": p[0], "alive": recorded.alive(p[0], p[1]), "since": agent_log.seconds(since)}


def _holders(conn, channel: Optional[str] = None) -> Dict[str, dict]:
    """The sessions a process that still runs (or cannot be told not to) holds open (ag's `_open`), by session (`channel`:
    its alone): {holder: {pid, by}, pid, alive: True, since: when it opened it}."""
    if "_open" not in agent_log.tables(conn):
        return {}
    rows = conn.execute("SELECT session, pid, pid_started, opened_by, opened_at FROM _open"
                        + (" WHERE session = ?" if channel is not None else ""), (channel,) if channel is not None else ())
    return {ch: {"holder": {"pid": pid, "by": by}, "pid": pid, "alive": True, "since": agent_log.seconds(opened)}
            for ch, pid, started, by, opened in rows if recorded.alive(pid, started) is not False}


def app_records(conn, group: Optional[str], types: Sequence[str]) -> List[dict]:
    """The records of `types` (some of APP_RECORDS) the app host kept of the group's app instances, oldest first:
    each {type, app, instance, payload} -- the payload as JSON read, None where it is no object. What the application
    reads an instance's state from, as `_status` reads an agent's from its facts: its notifications, sent and not
    settled since, its instance not closed (application_layer/server/views/home.py's `open_notices`). Read by type (its index):
    few rows. In the home's one database, `gatherer`'s instances alone: those in it now (`_instances_of`). [] for no
    types."""
    if not types or agent_log.CHANNEL not in agent_log.columns(conn, "events") or not {"p_app", "p_instance"} <= agent_log.columns(conn, "events"):
        return []
    mine = _instances_of(conn, group) if group is not None and paths.merged() else None
    kinds = tuple(types)
    rows = conn.execute(f"SELECT t.name, e.p_app, e.p_instance, e.payload_json FROM events e JOIN event_types t "
                        f"ON t.event_type_id = e.event_type_id WHERE t.name IN ({', '.join('?' * len(kinds))}) "
                        "ORDER BY e.row_id", kinds).fetchall()
    return [{"type": kind, "app": app, "instance": instance, "payload": agent_log.parsed(raw)}
            for kind, app, instance, raw in rows if mine is None or instance in mine]


def _instances_of(conn, group: str) -> set:
    """The app instances in `gatherer` now, by id (placement.py's `apps`): opened in it, or moved to it since -- as the
    app host reads them, so a notification is listed in the group that lists its app."""
    return placement.of(conn).instances(group)


def names_of(conn, tables: set) -> Dict[str, dict]:
    """Each channel's name, {text, by}: the reader's newest (`by` "user", given in the platform: naming.py), else the
    newest another gave (codex's title for its thread, Claude Code's for its session) -- from the `name` records. A
    reader's "" takes theirs back."""
    given = []
    for ch, at, raw in conn.execute(f"SELECT e.{agent_log.CHANNEL}, e.inserted_at, e.payload_json FROM events e JOIN event_types t "
                                    f"ON t.event_type_id = e.event_type_id WHERE t.name = 'name' ORDER BY e.row_id"):
        got = agent_log.parsed(raw) or {}
        given.append((ch, got.get("by"), got.get("text"), at))
    users, others = {}, {}
    for ch, by, text, _named in sorted(given, key=lambda g: agent_log.seconds(g[3]) or 0):
        if ch:
            (users if by == "user" else others)[ch] = {"text": " ".join((text or "").split())[:120], "by": by}
    return {**others, **{ch: n for ch, n in users.items() if n["text"]}}


def read_sent(conn, read_id: int) -> int:
    """ag's count of all read `read_id` sent: what it returned, added up."""
    return conn.execute("SELECT coalesce(sum(e.tokens), 0) + coalesce(sum(m.tokens), 0) FROM _read_items i "
                        "LEFT JOIN events e ON e.row_id = i.row_id LEFT JOIN _made_items m ON m.made_id = i.made_id "
                        "WHERE i.read_id = ?", (read_id,)).fetchone()[0]
