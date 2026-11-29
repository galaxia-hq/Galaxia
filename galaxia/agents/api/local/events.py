"""An agent's events and what is its own beside them (DESIGN.md, "Step 11b: the plan"): `events`, `event_body` (the
History group) and `agent_now` (the Agents group) -- the queries an app makes its own view of an agent from, as Chat's
backend does, where the agent layer makes no conversation of them.

    events(agent, group=, ...)     a page of its events from a cursor (galaxia/agents/log/events.py's `page`)
    event_body(agent, row, path)   one body of an event, whole: what a page's preview cut
    agent_now(agent, group=)       its record as the home lists it, read for it alone (data.py's `agent_now`), as an
                                   AgentNow: the status the Sidebar shows, the runtime's queue and terminal
"""

import sqlite3
from typing import Any, Optional, Sequence

from galaxia.agents.log import data
from galaxia.agents.log import events as log_events
from galaxia.agents.store import db as store

from galaxia.agents.model.errors import NotFound, Refused
from galaxia.agents.model.types import AgentId, AgentNow, EventPage
from .parts import AgentParts


class EventsCalls:
    parts: AgentParts

    def events(self, agent: AgentId, *, group: str, after: int = 0, before: Optional[int] = None,
               types: Optional[Sequence[str]] = None, skip: Optional[Sequence[str]] = None,
               turns: Optional[int] = None, limit: int = log_events.LIMIT,
               preview: Optional[int] = log_events.PREVIEW, stored: bool = False,
               reads_after: Optional[int] = None, cwd: Optional[str] = None,
               calls: Optional[Sequence[str]] = None) -> EventPage:
        """events.py's `page` of the group's database (store.py's: in the home's one database, every group's); a group
        with no database yet, an empty page."""
        conn = store.gatherer(group)
        if conn is None:
            return EventPage.from_dict(log_events.empty(after, reads_after))
        try:
            got = log_events.page(conn, agent, after=after, before=before, types=types, skip=skip, turns=turns,
                                  limit=limit, preview=preview, stored=stored, reads_after=reads_after, cwd=cwd,
                                  calls=calls)
        finally:
            conn.close()
        return EventPage.from_dict(got)

    def event_body(self, agent: AgentId, row: int, path: Sequence[Any], *, group: str) -> Any:
        """events.py's `body`: NotFound as it says."""
        conn = store.gatherer(group)
        if conn is None:
            raise NotFound(f"no database for {group}")
        try:
            return log_events.body(conn, agent, row, list(path))
        except log_events.NoSuch as exc:
            raise NotFound(str(exc)) from exc
        finally:
            conn.close()

    def agent_now(self, agent: AgentId, *, group: str) -> AgentNow:
        """data.py's `agent_now`, with the platform's sessions (none, where it runs none): NotFound where the home lists
        no such agent of the group; Refused where its database could not be read."""
        started = self.parts.sessions.list() if self.parts.sessions is not None else []
        try:
            record = data.agent_now(group, agent, started)
        except sqlite3.Error as exc:
            raise Refused(f"{group}'s records were not read: {exc}") from exc
        if record is None:
            raise NotFound(f"no agent {agent} in {group}")
        return AgentNow.from_record(group, record)
