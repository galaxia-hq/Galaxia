"""Apps' events: app_events (DESIGN.md, "AgentAPI"): the reads the apps' host made of a group's database (store.py's
`gatherer`), each event as it is stored -- its `at` as ag keeps it (an ISO time), as the apps read it. Their writes are
the platform's own, to the log service (application_layer/server/events_log.py: AgentAPI's `insert` gone, step 19),
as are the home's paths it asked here (`has_log`, `merged`: core's home.py `log_db`).

The apps' other transitional calls (DESIGN.md, "Transitional calls"), what the application layer's apps read and do of
agents until the stage that removes them:

    runs_under(group)             the group ag runs a group's writes under (stage 3)
    has_calls(agent, group=)      whether the agent has made a model call (stage 4)
    set_role(agent, role)         the role of an app's own agent: the app and instance it is of (stage 5)
    group_names()                 the home's groups (stage 3)
    writers(directories, since)   the agents that changed files under the directories since then (stage 6)
"""

from typing import Any, Callable, Dict, List, Optional, Sequence

from galaxia.agents.model.errors import NotFound
from galaxia.agents.model.types import AgentId, AppEvent, Version
from galaxia.agents.view import agents as view_agents, events as view_events, files

from .parts import AgentParts
from .today import today_errors



class AppEventsCalls:
    parts: AgentParts
    _version: Callable[[], Version]

    # -- AgentAPI ------------------------------------------------------------------------------------------------------

    def app_events(self, group: str, types: Sequence[str], *, after: int = 0, agent: Optional[AgentId] = None,
                   agents: Optional[Sequence[AgentId]] = None, properties: Optional[Dict[str, str]] = None,
                   limit: Optional[int] = None) -> List[AppEvent]:
        """The group's events of `types`, each with every property ag keeps beside it (the view's
        events.app_events)."""
        return view_events.app_events(group, types, after=after, agent=agent, agents=agents, properties=properties,
                                      limit=limit)

    # -- transitional (module doc) -------------------------------------------------------------------------------------

    def runs_under(self, group: str) -> str:
        """The group ag runs a write of `group`'s under (the view's agents.runs_under)."""
        return view_agents.runs_under(group)

    def has_calls(self, agent: AgentId, *, group: str) -> bool:
        """Whether the agent has made a model call (the view's agents.has_calls)."""
        return view_agents.has_calls(group, agent)

    def set_role(self, agent: AgentId, role: Optional[str]) -> Version:
        """The role of an agent the platform started (sessions.py's `set_role`): the agent layer's own, or none --
        Refused for an app's (its own agent's: the platform's to record since step 20c's phase 5)."""
        if self.parts.sessions is None:
            raise NotFound(f"no session {agent} started from the platform")
        with today_errors():
            self.parts.sessions.set_role(agent, role)
        return self._version()

    def group_names(self) -> List[str]:
        """The home's groups, by name (the view's agents.group_names)."""
        return view_agents.group_names()

    def writers(self, directories: Sequence[str], since: float) -> Dict[str, List[Dict[str, Any]]]:
        """The agents that changed a file under any of the directories since `since` (seconds), by the file's path from
        its directory: [{gatherer, channel, at, how}], each agent's latest change, the latest first (files.py's
        `writers`)."""
        return files.writers(list(directories), since)

