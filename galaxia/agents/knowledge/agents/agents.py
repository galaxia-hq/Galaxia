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
    app_records(conn, group, types), has_conversation(group, channel)
                                       the app host's records of a group's instances; whether an agent has a
                                       conversation (a model call, or an event of its conversation): the store's
                                       home_reads.py's reads, for a group

Each agent of a database as the home lists it -- its events, reads, sizes, process, tasks, name, harness, last message
-- is the store's home_reads.py `agents_of`, read by its SQL (step 20c, phase 5).

`registry` is the runtime's (runtime/registry.py's Sessions); None, where none runs (a page made with no server): no
agent started here.
"""

import sqlite3
from typing import Any, Dict, List, Optional, Sequence, Set

from galaxia.agents import harnesses as kinds
from galaxia.agents.model.errors import NotFound
from galaxia.agents.model.agent import GroupId, HarnessName, Listed, NOTHING_RUNNING
from galaxia.agents.protocols.agent_api import AgentId, Harness
from galaxia.agents.runtime import sessions as runtime
from galaxia.agents.store import db as store, groups as store_groups, home_reads
from galaxia.core import home as paths
from galaxia.agents.view import placement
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


def has_calls(group: GroupId, agent: AgentId) -> bool:
    """Whether the agent has made a model call (sessions.py's `has_calls`): its harness has saved it then."""
    return runtime.has_calls(group, agent)


def runs_under(group: GroupId) -> str:
    """The group ag runs a write of `group`'s under (groups.py's `runs_under`): `group` -- or, an agent on its own's
    (`self:<id>`), the group it left: ag keeps a log for the home's groups alone."""
    return store_groups.runs_under(group)


def harnesses() -> List[Harness]:
    """Those a new session can run on here (sessions.py's `available`), as harness_kit knows each: its label,
    whether it runs in a terminal and headless; harness_kit's DEFAULT first, the one `start` takes for none."""
    out: List[Harness] = []
    for name in sorted(runtime.available(), key=lambda n: n != kinds.DEFAULT):
        h = kinds.get(HarnessName(name))
        if h is not None:
            out.append(Harness(name=name, label=h.label or name, default=name == kinds.DEFAULT,
                               terminal=h.runs_in_terminal, headless=bool(h.headless)))
    return out


def models(harness: str) -> Dict[str, Any]:
    """As the harness lists them (sessions.py's `models`): `harness` the wire's, named."""
    return runtime.models(HarnessName(harness))


def start_options() -> Dict[str, Any]:
    return {"permission_modes": list(runtime.PERMISSION_MODES), "terminals": runtime.TERMINALS,
            "harnesses": runtime.available()}



_HARNESS_INFO: Optional[Dict[str, Dict[str, Any]]] = None


def harness_info() -> Dict[str, Dict[str, Any]]:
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
        _HARNESS_INFO = {n: {"label": i.label, "mark": i.mark, "runs": i.terminal, "fullscreen": i.fullscreen,  # pyright: ignore[reportConstantRedefinition]
                             "stopped": dict(i.stopped_says), "ask_says": dict(i.ask_says),
                             "asks_shown_again": i.asks_shown_again, "reply_block": i.reply_block, "mcp": i.mcp,
                             "memory_folder": i.memory_folder, "saves": dict(i.saves)}
                         for n in registry.load() for p in [registry.get(HarnessName(n))] if p is not None for i in [p.info]}
    return _HARNESS_INFO


def has_conversation(group: GroupId, channel: str) -> bool:
    """Whether `group` holds a conversation of the agent `channel` (the store's home_reads.py `has_conversation`): a
    model call of it, or an event of its conversation. sqlite3.Error: the database could not be read."""
    conn = store.group_db(group)
    if conn is None:
        return False
    try:
        return home_reads.has_conversation(conn, channel)
    finally:
        conn.close()


def app_records(conn: sqlite3.Connection, group: Optional[GroupId], types: Sequence[str]) -> List[home_reads.AppRecordRead]:
    """The records of `types` (some of APP_RECORDS) the app host kept of the group's app instances, oldest first
    (the store's home_reads.py `app_records`): what the application reads an instance's state from, as `_status` reads an
    agent's from its facts -- its notifications, sent and not settled since, its instance not closed
    (application_layer/server/views/home.py's `open_notices`). In the home's one database, `group`'s instances alone:
    those in it now (`_instances_of`). [] for no types."""
    mine = _instances_of(conn, group) if group is not None and paths.merged() else None
    return home_reads.app_records(conn, types, mine)


def _instances_of(conn: sqlite3.Connection, group: GroupId) -> Set[Any]:
    """The app instances in `gatherer` now, by id (placement.py's `apps`): opened in it, or moved to it since -- as the
    app host reads them, so a notification is listed in the group that lists its app."""
    return placement.of(conn).instances(group)
