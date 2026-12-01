"""The home's agents at once (the view, DESIGN.md "Step 19b"): every group and its agents, with their status, as one
read -- what the platform folds its own records into for the page (its folders, avatars, what the reader saw) -- and the
same written into a page with no server.

    agents(registry, known, app_record_types)   every group and its agents (`home`), read with no change of groups
                                                half made (the store's groups.py `settled`); with each group, the
                                                records of `app_record_types` the app host kept of its instances
    home(started, kept, app_record_types)       the same, of the sessions `started`
    actors(group, channels, started), group_agents(group, started)
                                                some agents of a group, or all of them, as the home lists them: read
                                                for them alone
    agent_now(registry, group, agent), home_records(registry, group, agents)
                                                AgentAPI's: one agent's now, some agents' records
    now_of(group, record)                       an agent's record as AgentAPI's AgentNow
    Kept                                        the home's agents kept between reads (home_index.py's index of each
                                                database, caught up from the rows written since)
    snapshot(app_record_types)                  the agents' part of a page with no server

An agent is a channel of a group: one harness session (codex's thread, Claude Code's session, ...), some of them
started from the page (the runtime's sessions); which harness, as its hook recorded it with each call. Its record --
each read's size, its name, what it was last asked, its recap, its latest activity (`last`: its newest call, or an
answer recorded as it came -- not the events a side call of the harness stores) -- is the store's home_reads.py
`agents_of` (the database read by its SQL) or home_index.py's (kept, read on), an AgentRead; filled by `with_started`
(its session) and status.py's `with_states` (its status) as the read's Entry (records.py), and made the wire's record
once, at the end (records.py's `wire`).

`known`: the agents kept between reads (Kept), the agent service's; None, read whole -- each database once, every group
taking its members of it.
"""

import os
from dataclasses import dataclass
import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from galaxia.agents import harnesses
from galaxia.agents.coordination import scopes
from galaxia.agents.model import status as status_words
from galaxia.agents.model.errors import NotFound, Refused
from galaxia.agents.model.agent import Answered, Listed
from galaxia.agents.api.types import AgentId, AgentNow, AgentTerminal, StatusCode
from galaxia.agents.runtime import answers, sessions
from galaxia.agents.store import agent_records
from galaxia.agents.store import db as store, groups as store_groups, home_reads, log as agent_log
from galaxia.agents.store.home_reads import AgentRead, NameRead
from galaxia.core import home as paths
from galaxia.agents.view import placement
from galaxia.agents.view import feed
from galaxia.agents.view import agents as view_agents, parts as view_parts, reads as view_reads, status as view_status
from galaxia.agents.view.records import Entry, wire, wire_all
from galaxia.agents.model.agent import DEFAULT_HARNESS

from . import agents as who


@dataclass(frozen=True)
class Given:
    """What a read of the home is given of the agent layer's other parts, where the service wired them: the state
    follower that keeps the agents' states (state/follow.py's Follower; None: each read replays them from the log), and
    the user's titles of groups, {group: title} (the application's side's `group_titles`: a coordinator agent over a
    group named after its title)."""
    follower: Any = None
    titles: Callable[[], Dict[str, str]] = dict


NOTHING = Given()                       # a read given nothing: no follower, no titles (a page with no server, a test)


def agents(registry, known, app_record_types: Sequence[str] = (), given: Given = NOTHING) -> Dict[str, Any]:
    """Refused: the platform's database stayed locked (sqlite's OperationalError), the home not read now."""
    try:
        with store_groups.settled():
            return home(who.sessions(registry), known, app_record_types, given)
    except sqlite3.OperationalError as exc:
        raise Refused(str(exc)) from exc


def _made(group: str) -> Optional[float]:
    """When the gatherer's config was written: when it was made, for one no session has run in yet."""
    try:
        return os.path.getmtime(os.path.join(paths.group_dir(group), "gatherer.toml"))
    except OSError:
        return None


def _policy(group: str) -> Optional[str]:
    try:
        with open(os.path.join(paths.group_dir(group), "gatherer.toml"), encoding="utf-8") as fh:
            for line in fh:
                if line.strip().startswith("policy"):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return None


def _hook_servers() -> List[dict]:
    try:
        return paths.hook_servers()
    except Exception:  # noqa: BLE001 - the platform shows what it can
        return []


def home(started: Optional[List[Listed]] = None, kept: Optional["Kept"] = None,
         app_record_types: Sequence[str] = (), given: Given = NOTHING) -> dict:
    """Every group and its agents, each newest created first (`created`: its first event), and
    the hook servers ag started, and what each harness is (`harness_info`). With each group read, the records of
    `app_record_types` the app host kept of its app instances (`app_records`, as the function of that name reads
    them), which the application reads their state from. What is the reader's own -- the gatherers they hid and
    named, the actors they saved, put in tasks and last looked at, the folders they keep them in, the apps'
    notifications, the avatars -- is the application's, which folds it in (application_layer/server/views/home.py).
    `started` is the sessions started from the page (sessions.py's `list`; else its table, read):
    each one's agent carries it as `session`, and one with no events yet -- its group perhaps
    not made yet -- is listed all the same. `kept`: the agents as read before, read again only as far as
    they changed (`Kept`); else every agent is read."""
    now = time.time()
    groups = []
    started = sessions.stored() if started is None else started
    named: Dict[str, Dict[str, NameRead]] = {}   # the names of sessions started here with no message yet, which `_agents` lists not
    theirs: Dict[str, set] = {}          # each group's sessions started here
    stored: Dict[str, Dict[str, Answered]] = {}   # and its stored answers (`answers_given`)
    for s in started:
        theirs.setdefault(s.agent.group, set()).add(s.agent.id)
    read = _Reading()
    try:
        place = read.placement()
        lone = place.alone()             # each actor on its own: a group of one, listed as one (`alone`)
        names = store_groups.group_names() + lone
        for name in names:
            try:
                conn = read.conn(name)
            except sqlite3.Error as exc:
                groups.append({"name": name, "policy": _policy(name), "error": str(exc), "agents": [], "last": None})
                continue
            if conn is None:             # made (`ag new`), no session has run in it yet
                groups.append({"name": name, "policy": _policy(name), "agents": [], "last": None})
                continue
            try:
                agents = kept.agents(conn, name, now) if kept is not None else read.agents(conn, name, now)
                if theirs.get(name, set()) - {a.channel for a in agents}:
                    named[name] = read.names(conn)
                if name in theirs:
                    stored[name] = read.answers(conn)
                records = read.app_records(conn, name, app_record_types)
            except sqlite3.Error as exc:
                groups.append({"name": name, "policy": _policy(name), "error": str(exc), "agents": [], "last": None})
                continue
            groups.append({"name": name, "policy": _policy(name), "agents": [Entry(read=a) for a in agents],
                           "app_records": records, "last": max((a.last or 0 for a in agents), default=0) or None,
                           **({"alone": True} if name in lone else {})})
    finally:
        read.close()
    with_started(groups, started, now, named, newest=kept is not None, stored=stored, reading=given)
    changes = dict(place.changed)        # when what each holds last changed: an actor or a folder moved in or out, ...
    for g in groups:
        if g["name"] in changes:
            g["changed"] = changes[g["name"]]
    # an actor on its own with nothing to list: one started on its own, its record in, then forgotten before its first
    # message (sessions.py's `discard`) -- its group of one stays named in the database, but holds no one
    groups = [g for g in groups if not (g.get("alone") and not g["agents"])]
    wakes = {}                           # the actors whose status changes at a time of their own, with nothing written
    running = {}                         # and the processes seen running: watched, rung once one ends (`Kept`)
    for g in groups:
        for a in g["agents"]:
            if a.wake:
                wakes[(g["name"], a.channel)] = a.wake
            if a.read.watch:
                running[(g["name"], a.channel)] = a.read.watch
    feed.wake_at(wakes)
    if kept is not None:
        feed.watch_processes(running)
    for g in groups:                  # when it was made: its first event, else its config's time
        g["created"] = min((a.read.created for a in g["agents"] if a.read.created), default=None) or _made(g["name"])
    groups.sort(key=lambda g: g.get("created") or 0, reverse=True)
    wire_all(groups)                     # the wire's records of them, made once
    return {"home": paths.GALAXIA, "merged": paths.merged(), "now": now,
            "running_seconds": status_words.RUNNING_SECONDS, "gatherers": groups,
            "hook_servers": _hook_servers(), "harness_info": view_agents.harness_info(), "harness_default": DEFAULT_HARNESS}


class _Reading:
    """What one read of the home opens and works out once, not once a group: each database it reads, opened once (in
    the home's one database every group's is the one file), its placement (placement.py's: each group's members, its
    app instances, the groups of one), its agents where nothing is kept between reads (`agents`), each channel's name (`_names`, for the sessions with no message yet), its
    sessions' stored answers (`answers_given`) and its app records (`app_records`), read once and handed each group its
    own. In no transaction of its own: the index begins each read's under its lock (home_index.py's `agents`) -- one
    begun before it may be older than what another read caught the index up to, which the index's check takes for a
    database made again, and reads from its start."""

    def __init__(self):
        self.opened: Dict[str, Optional[sqlite3.Connection]] = {}
        self.failed: Dict[str, sqlite3.Error] = {}
        self.named: Dict[str, Dict[str, NameRead]] = {}
        self.stored: Dict[str, Dict[str, Answered]] = {}
        self.records: Dict[str, Dict[Optional[str], List[home_reads.AppRecordRead]]] = {}
        self.every: Dict[str, List[AgentRead]] = {}      # each database's agents, read once (`agents`)

    def conn(self, group: str) -> Optional[sqlite3.Connection]:
        """The group's database, read-only; None while it has none. sqlite3.Error: it could not be opened (tried
        once: each group of it told the same)."""
        path = paths.db_path(group)
        if path in self.failed:
            raise self.failed[path]
        if path not in self.opened:
            try:
                conn = store.group_db(group)
            except sqlite3.Error as exc:
                self.failed[path] = exc
                raise
            self.opened[path] = conn
        return self.opened[path]

    def agents(self, conn, group: str, now: float) -> List[AgentRead]:
        """The group's agents as the store's home_reads.py `agents_of` reads them, with nothing kept between reads: in the
        home's one database, the database read once for every group of it and each group given its members -- not
        read again for each group (its whole-database queries, a home's every group's names, recaps and user
        messages, once a group: seconds a read on a home of many groups); a group's own database, read for it."""
        only = placement.members(conn, group)
        if only is None:
            return home_reads.agents_of(conn, now, None)
        key = agent_log.file_of(conn)
        if key not in self.every:
            self.every[key] = home_reads.agents_of(conn, now, None)
        return [a for a in self.every[key] if a.channel in only]

    def placement(self) -> "placement.Placement":
        """The home's one database's placement (placement.py's `now`, on the read's connection); NONE before."""
        if not paths.merged():
            return placement.NONE
        try:
            conn = self.conn("")
        except sqlite3.Error:
            return placement.now()             # (raises as `now` does)
        return placement.of(conn) if conn is not None else placement.NONE

    def names(self, conn) -> Dict[str, NameRead]:
        key = agent_log.file_of(conn)
        if key not in self.named:
            self.named[key] = home_reads.names_of(conn)
        return self.named[key]

    def answers(self, conn) -> Dict[str, Answered]:
        key = agent_log.file_of(conn)
        if key not in self.stored:
            self.stored[key] = agent_records.answers_given(conn)
        return self.stored[key]

    def app_records(self, conn, group: str, types: Sequence[str]) -> List[dict]:
        """`app_records(conn, gatherer, types)`: the database's read once, each group handed its instances' (as the
        wire says each)."""
        if not types:
            return []
        key = agent_log.file_of(conn)
        if key not in self.records:
            merged = paths.merged()
            apps = placement.of(conn).apps if merged else {}
            by: Dict[Optional[str], List[home_reads.AppRecordRead]] = {}
            for r in home_reads.app_records(conn, types):
                if merged:
                    in_group = apps.get(r.instance) if r.instance else None
                    if in_group is not None:
                        by.setdefault(in_group, []).append(r)
                else:
                    by.setdefault(None, []).append(r)
            self.records[key] = by
        return [r.wire() for r in self.records[key].get(group if paths.merged() else None, ())]

    def close(self) -> None:
        for conn in self.opened.values():
            if conn is not None:
                conn.close()
        self.opened.clear()


def actors(group: str, channels: set, started: List[Listed], given: Given = NOTHING) -> List[dict]:
    """The agents `channels` of `gatherer`, each as home() has it, with `started`'s sessions of them (sessions.py's
    `list`) -- read for them alone, so at a small part of its cost; nothing is watched from it from now on (home()'s
    wakes stay as they were). sqlite3.Error: the group's database could not be read."""
    now = time.time()
    conn = store.group_db(group)
    try:
        agents = indexed(conn, now, set(channels)) if conn is not None else []
    finally:
        if conn is not None:
            conn.close()
    g = [{"name": group, "agents": [Entry(read=a) for a in agents], "last": None}]
    with_started(g, [s for s in started if s.agent.group == group and s.agent.id in channels], now,
                 reading=given)
    return [wire(a) for a in g[0]["agents"]]       # (what home() would watch: not from here)


def agent_record(group: str, channel: str, started: List[Listed], given: Given = NOTHING) -> Optional[dict]:
    """The agent's record as home() lists it -- `actors`' read of it alone, with `started`'s sessions of it -- or None:
    the group lists no such agent. What AgentAPI's agent_now makes its AgentNow of. sqlite3.Error: the group's
    database could not be read."""
    return next(iter(actors(group, {channel}, started, given)), None)


def agent_now(registry, group: str, agent: AgentId, given: Given = NOTHING) -> AgentNow:
    """home.py's `agent_record`, with the platform's sessions (none, where it runs none): NotFound where the home lists
    no such agent of the group; Refused where its database could not be read."""
    try:
        record = agent_record(group, agent, who.sessions(registry), given)
    except sqlite3.Error as exc:
        raise Refused(f"{group}'s records were not read: {exc}") from exc
    if record is None:
        raise NotFound(f"no agent {agent} in {group}")
    return now_of(group, record)


#: The state's own code of a status in the page's words, for a record from before records carried it (`now_of`).
_CODES = {"running": "running", "background": "background", "asking": "asking", "idle": "idle", "error": "error",
          "closed": "closed"}


def now_of(group: str, record: Dict[str, Any]) -> AgentNow:
    """The agent's record as the home lists it (its `status` and the rest, its `state` -- the state's own words -- and
    its `session`, the runtime's row) as AgentAPI's AgentNow."""
    state: Dict[str, Any] = record.get("state") or {}
    s: Dict[str, Any] = record.get("session") or {}
    queued: List[Any] = s.get("queued") or []
    status = str(record.get("status") or "idle")
    return AgentNow(agent=str(record["channel"]), group=group, status=status,
                    code=StatusCode(state.get("code") or _CODES.get(status, "idle")),
                    turn_over=bool(record.get("turn_over", True)), running=bool(record.get("running")),
                    stopped=record.get("stopped"), cut_off=state.get("cut_off"), cut=state.get("cut"),
                    stop=state.get("stop"), failing=record.get("failing"), asking=record.get("asking"),
                    background=list(record.get("background") or []), taken_back=record.get("taken_back"),
                    queued=[str(q) for q in queued], sent=list(s.get("sent") or []),
                    ended=float(s.get("ended") or 0.0),
                    terminal=AgentTerminal(open=bool(s.get("terminal")), shown=s.get("shown"), box=s.get("box"),
                                           stopped_at=s.get("stopped_at"), typed=s.get("typed")),
                    harness=record.get("harness") or None, esc_takes_back=bool(state.get("takes_back")),
                    queue_ends_with_process=bool(state.get("queue_ends")))


def home_records(registry, group: str, agents: Sequence[AgentId], given: Given = NOTHING) -> List[Dict[str, Any]]:
    """The records of those agents of the group, each with its session, as the home lists them
    (`actors`): read for them alone."""
    try:
        return actors(group, set(agents), who.sessions(registry), given)
    except sqlite3.Error as exc:
        raise Refused(f"{group}'s records were not read: {exc}") from exc


def group_agents(group: str, started: List[Listed], given: Given = NOTHING) -> List[dict]:
    """Every agent of `gatherer`, each as home() has it, with `started`'s sessions of it (sessions.py's `list`) -- the
    group read alone; nothing is watched from it from now on (home()'s wakes stay as they were). [] for a group
    with no database yet but for its sessions started here. sqlite3.Error: its database could not be read."""
    now = time.time()
    conn = store.group_db(group)
    named: Dict[str, Dict[str, NameRead]] = {}
    try:
        agents = indexed(conn, now, placement.members(conn, group)) if conn is not None else []
        mine = [s for s in started if s.agent.group == group]
        if conn is not None and {s.agent.id for s in mine} - {a.channel for a in agents}:
            named[group] = home_reads.names_of(conn)
    finally:
        if conn is not None:
            conn.close()
    g = [{"name": group, "agents": [Entry(read=a) for a in agents], "last": None}]
    with_started(g, mine, now, named, reading=given)
    return [wire(a) for a in g[0]["agents"]]       # (what home() would watch: not from here)


def indexed(conn, now: float, only: Optional[set]) -> List[AgentRead]:
    """The agents `only` of `conn`'s database (None: every one), as `_agents` reads them: from its index (home_index.py),
    caught up first -- what the database's size no longer costs."""
    from galaxia.agents.view import home_index
    return home_index.of(conn).agents(conn, only, now)


class Kept:
    """The home's agents, kept between its reads (home()'s `kept`): each database's index (home_index.py), brought up to
    date at every read from the rows written since -- by row id, so a notification lost delays a change and never loses
    it -- and told by ag's notifications only of what changes in place with no new row: a read's sizes counted after its
    call (ag's "counts", which names the read, not its channel). Nothing is read whole again for what time alone
    changes: each recorded process's liveness is asked at every read, and the processes seen running are watched
    (feed.py's `watch_processes`), which rings once one ends; a turn gone stale is the reducer's, rung at its time
    (`wake_at`). Only what ag records of each agent is kept: nothing of the reader's own (what they hid, named, saved or
    looked at: the application's, read with every home) nor the apps' records, read with every home too."""

    def changed(self, group: Optional[str], channel: Optional[str], what: str = "", row: Optional[int] = None) -> None:
        """Something of `gatherer` (its directory's name; None: any) changed, for `channel` (None: not named) -- `what`
        ag wrote, `row` its row (ag/ag_tools/notify.py's)."""
        if what == "counts":
            from galaxia.agents.view import home_index
            home_index.counted(paths.db_path(group) if group else None, channel, row)

    def agents(self, conn, group: str, now: float) -> List[AgentRead]:
        """The group's agents as `_agents` reads them, newest created first: the caller's to change. sqlite3.Error:
        its database could not be read."""
        from galaxia.agents.view import home_index
        return home_index.of(conn).agents(conn, placement.members(conn, group), now)


def with_started(groups: List[dict], started: List[Listed], now: Optional[float] = None,
                 named: Optional[Dict[str, Dict[str, NameRead]]] = None, newest: bool = False,
                 stored: Optional[Dict[str, Dict[str, Answered]]] = None, reading: Given = NOTHING) -> None:
    """Each session started here on its agent's record (each group's `agents` the read's Entries: its `session`); one
    with no message yet listed all the same, with the name the reader gave it (`named`: {gatherer: names}), if any. Then
    every agent's status (status.py's `with_states`). `newest`: the home's index was caught up by this read (home()'s,
    with a `Kept`), so what an answer became is looked for again only in an agent written to since it was last looked
    for (`answer_result`'s `newest`). `stored`: each group's stored answers, read for all its sessions at once
    ({group: answers_given}); else each session's read for it (`_answer_given`)."""
    now = time.time() if now is None else now
    by_name = {g["name"]: g for g in groups}
    coordinators = scopes.names([s.agent for s in started], reading.titles() or {})    # each coordinator agent named after its scope:
    #                                                               "Figures coordinator"; over a group, its title
    listed_in: Dict[str, Dict[str, Entry]] = {}     # each group's agents by id, as a session asks for its own
    for listed in started:
        s, now_held = listed.agent, listed.now
        g = by_name.get(s.group)
        if g is None:                    # a new group: ag makes it on the session's first call -- or an actor's
            #                              group of one, started on its own before its record is in (groups.py's)
            g = by_name[s.group] = {"name": s.group, "policy": None, "agents": [], "last": None,
                                    **({"alone": True} if str(s.group).startswith(placement.ALONE) else {})}
            groups.append(g)
        mine = listed_in.get(s.group)
        if mine is None:
            mine = listed_in[s.group] = {x.read.channel: x for x in reversed(g["agents"])}   # (the first of a channel)
        a = mine.get(s.id)
        if a is None:
            a = mine[s.id] = Entry(read=AgentRead(channel=s.id, cwd=s.cwd, harness=s.harness,
                                                  name=((named or {}).get(s.group) or {}).get(s.id),
                                                  last=agent_log.seconds(s.created_at), started=True))
            g["agents"].append(a)
        session = a.session = view_agents.session_of(listed)
        role = session["role"]                   # (as AgentAPI says it: an attachment's, its JSON)
        if role:                                 # a coordinator agent: named after its scope unless the reader named it
            a.role = role
            if role == sessions.COORDINATOR and (a.read.name.by if a.read.name is not None else None) != "user":
                a.read.name = NameRead(text=coordinators.get(s.id, scopes.COORDINATOR_NAME), by="platform")
        given = (now_held.answer if now_held is not None else None) or \
            (stored[s.group].get(a.channel) if stored and s.group in stored
             else agent_records.answer_given(s.group, a.channel))   # kept, should it restart
        if given:                                # the last answer typed from the page: what the harness made of it
            row = view_status.newest_row(s.group, a.channel) if newest else None
            result = view_status.answer_result(s.group, a.channel, given.call, newest=row)
            a.answer = {**given.said(), "result": view_parts.clip(result, view_status.ASK_CHARS) if result else None,
                        "recorded": answers.recorded(result, given.expect or [])}
        if a.read.holder is not None and paths.runs_under(a.read.holder.pid,
                                                          now_held.pid if now_held is not None else None):
            a.read.holder.platform = True          # the platform's own agent or terminal (or a process under it)
        a.read.created = min((x for x in (a.read.created, agent_log.seconds(s.created_at)) if x), default=None)
    view_status.with_states(groups, now, reading.follower, {listed.agent.id: listed for listed in started})
    for g in groups:                  # newest created first, as `_agents` has them
        for a in g["agents"]:
            a.chattable = view_status.chattable(a)
            g["last"] = max(g["last"] or 0, a.read.last or 0) or None
        g["agents"].sort(key=lambda a: a.read.created or 0, reverse=True)


def snapshot(app_record_types: Sequence[str] = (), given: Given = NOTHING) -> dict:
    """The agents' part of a page that stands alone (`galaxia --out`): the home (`home`, with the app records
    of `app_record_types`), every agent over time, and the last read's contents of each (by kind, and item by item).
    The application folds in its own (application_layer/server/views/home.py's `snapshot`: the reader's records, the avatars)."""
    h = home(app_record_types=app_record_types, given=given)
    llm = view_reads.llm_calls()
    agents, reads, contexts = {}, {}, {}
    for g in h["gatherers"]:
        for a in g["agents"]:
            detail = view_reads.agent(g["name"], a["channel"], llm)
            agents[f"{g['name']}\u0000{a['channel']}"] = detail
            if detail.get("reads"):
                rid = detail["reads"][-1]["read_id"]
                reads[f"{g['name']}\u0000{rid}"] = view_reads.read(g["name"], rid)
                contexts[f"{g['name']}\u0000{rid}"] = view_reads.context(g["name"], rid)
    return {"home": h, "agents": agents, "reads": reads, "contexts": contexts}
