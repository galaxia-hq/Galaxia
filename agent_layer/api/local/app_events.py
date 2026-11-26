"""Apps' events: insert, app_events (DESIGN.md, "AgentAPI"), done with today's code until stage 3 moves it into the
agent layer: `ag home insert`, run as the dashboard runs ag (sessions.py's `ag_command`, `agent_env`) under the group ag
runs the group's writes under (groups.py's `runs_under`); and the reads the apps' host made of a group's database
(store.py's `gatherer`), each event as it is stored -- its `at` as ag keeps it (an ISO time), as the apps read it.

The apps' other transitional calls (DESIGN.md, "Transitional calls"), what the application layer's apps read and do of
agents until the stage that removes them:

    runs_under(group)             the group ag runs a group's writes under (stage 3)
    has_calls(agent, group=)      whether the agent has made a model call (stage 4)
    set_role(agent, role)         the role of an app's own agent: the app and instance it is of (stage 5)
    group_names()                 the home's groups (stage 3)
    has_log(group)                whether a group has its log yet: where the host's records of it can be written
                                  (stage 6)
    merged()                      whether every group's log is the home's one database (`ag home merge`) (stage 6)
    writers(directories, since)   the agents that changed files under the directories since then (stage 6)
"""

import json
import os
import re
import subprocess
from typing import Any, Callable, Dict, List, Optional, Sequence

from agent_layer.coordination import groups
from agent_layer.log import data, files
from agent_layer.runtime import sessions
from home_kit import home, store

from ..errors import Invalid, NotFound, Refused
from ..types import AgentId, Event, EventTypeSpec, Version, plain
from .parts import AgentParts
from .today import today_errors

NO_LOG = "no database for gatherer"                # what `ag home insert` says of a group with no log yet
PROPERTY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")   # a property's name, as ag's column for it (p_<name>) takes it


class AppEventsCalls:
    parts: AgentParts
    _version: Callable[[], Version]

    # -- AgentAPI ------------------------------------------------------------------------------------------------------

    def insert(self, group: str, events: Sequence[Dict[str, Any]], *, agent: Optional[AgentId] = None,
               properties: Optional[Dict[str, Any]] = None, types: Sequence[EventTypeSpec] = ()) -> Version:
        """`ag home insert` under the group ag runs `group`'s writes under (`runs_under`), the types declared first:
        each EventTypeSpec handed to ag as the JSON it makes its EventType of ({name, properties: [{name, required,
        identifies}]}). What ag says of a refusal, in its own words: NotFound for a group with no database yet, else
        Refused. Invalid: a type that is not an EventTypeSpec."""
        odd = [t for t in types if not isinstance(t, EventTypeSpec)]
        if odd:
            raise Invalid(f"types: each an EventTypeSpec, not {str(odd[0])[:120]}")
        given = {**(properties or {}), **({"channel": agent} if agent else {})}
        with today_errors():                                # no ag to run: a SessionError, Refused
            command = sessions.ag_command()
        try:
            done = subprocess.run([*command, "home", "insert", groups.runs_under(group), "--properties",
                                   json.dumps(given), "--types", json.dumps(plain(list(types))), "--events",
                                   json.dumps(list(events))],
                                  env=sessions.agent_env(), capture_output=True, text=True, timeout=60,
                                  stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            raise Refused(str(exc)) from exc
        if done.returncode:
            said = (done.stdout or done.stderr).strip()[-300:] or f"exited {done.returncode}"
            raise (NotFound if NO_LOG in said else Refused)(said)
        return self._version()

    def app_events(self, group: str, types: Sequence[str], *, after: int = 0, agent: Optional[AgentId] = None,
                   agents: Optional[Sequence[AgentId]] = None, properties: Optional[Dict[str, str]] = None,
                   limit: Optional[int] = None) -> List[Event]:
        """The group's database's events (store.py's: in the home's one database, every group's), each with every
        property ag keeps beside it. A property `properties` names that the database keeps for no event: none."""
        wanted = dict(properties or {})
        if any(not PROPERTY.fullmatch(str(name)) for name in wanted):
            raise Invalid(f"not a property's name: {', '.join(sorted(str(n) for n in wanted))}")
        if not types or (agents is not None and not agents):
            return []
        conn = store.gatherer(group)
        if conn is None:
            return []
        try:
            columns = {r[1] for r in conn.execute("PRAGMA table_info(events)")}
            names = {r[0]: r[1] for r in conn.execute(
                f"SELECT event_type_id, name FROM event_types WHERE name IN ({_marks(types)})", list(types))}
            if not names or any(f"p_{name}" not in columns for name in wanted):
                return []
            where, args = ["e.row_id > ?", f"e.event_type_id IN ({_marks(names)})"], [after, *names]
            for name, value in wanted.items():
                where.append(f"e.p_{name} = ?")
                args.append(value)
            if agents is not None:
                where.append(f"e.{data.CHANNEL} IN ({_marks(agents)})")
                args += list(agents)
            if agent is not None:
                where.append(f"e.{data.CHANNEL} = ?")
                args.append(agent)
            if limit is not None:
                args.append(limit)
            kept = [c for c in sorted(columns) if c.startswith("p_")]
            rows = conn.execute(
                f"SELECT e.row_id, e.event_type_id, e.payload_json, e.text, e.inserted_at"
                f"{''.join(', e.' + c for c in kept)} FROM events e WHERE {' AND '.join(where)} ORDER BY e.row_id"
                + (" LIMIT ?" if limit is not None else ""), args).fetchall()
        finally:
            conn.close()
        out = []
        for r in rows:
            try:
                payload = json.loads(r["payload_json"])
            except (TypeError, ValueError):
                payload = None
            beside = {c[2:]: r[c] for c in kept if r[c] is not None}
            out.append(Event(row=r["row_id"], type=names[r["event_type_id"]], at=r["inserted_at"],
                             agent=beside.get("channel"), text=r["text"], payload=payload, properties=beside))
        return out

    # -- transitional (module doc) -------------------------------------------------------------------------------------

    def runs_under(self, group: str) -> str:
        """The group ag runs a write of `group`'s under (groups.py's `runs_under`): `group` -- or, an agent on its own's
        (`self:<id>`), the group it left: ag keeps a log for the home's groups alone."""
        return groups.runs_under(group)

    def has_calls(self, agent: AgentId, *, group: str) -> bool:
        """Whether the agent has made a model call (sessions.py's `_has_calls`): its harness has saved it then."""
        return sessions._has_calls(group, agent)

    def set_role(self, agent: AgentId, role: Optional[str]) -> Version:
        """The role of an agent the dashboard started (sessions.py's `set_role`): an app's own agent's, the app and
        instance it is of, once another app took the instance over."""
        if self.parts.sessions is None:
            raise NotFound(f"no session {agent} started from the dashboard")
        self.parts.sessions.set_role(agent, role)
        return self._version()

    def group_names(self) -> List[str]:
        """The home's groups, by name (data.py's `gatherer_names`): each with a log or a config of its own, but those
        merged into another."""
        return data.gatherer_names()

    def has_log(self, group: str) -> bool:
        """Whether `group` has its log yet -- ag's database of it, its own or the home's one (home.py's `db_path`): a
        new group has none until its first agent's first event, and the apps' host holds its records till then."""
        return os.path.exists(home.db_path(group))

    def merged(self) -> bool:
        """Whether every group's log is the home's one database, once `ag home merge` made it (home.py's `merged`):
        what an app tells a group's agents with no channel then names the group, or the home's every agent would get
        it."""
        return home.merged()

    def writers(self, directories: Sequence[str], since: float) -> Dict[str, List[Dict[str, Any]]]:
        """The agents that changed a file under any of the directories since `since` (seconds), by the file's path from
        its directory: [{gatherer, channel, at, how}], each agent's latest change, the latest first (files.py's
        `writers`)."""
        return files.writers(list(directories), since)


def _marks(values) -> str:
    return ", ".join("?" for _ in values)
