"""AgentAPI in the platform's own process (DESIGN.md, stage 1): each call done with today's code -- the platform's
Sessions, Coordination and hub, moved into the agent layer as they were (stage 3). What it and they still
import of application_layer is listed in tests/test_layers.py, until stage 3's untangling.

    LocalAgentAPI(parts)    parts: what the agent side holds (parts.py)
    build(...)              the agent side in this process, made and wired (service.py's `build`)
    alone()                 one over none of a server's parts: the log's reads alone

One module per area of AgentAPI, each a class LocalAgentAPI is made of, so areas move onto it side by side (DESIGN.md,
stage 2). A command answers the hub's version once it is done: the change it made has been rung by then, so the
`changes` feed has it at that version or before.
"""

from typing import Optional

from galaxia.agents.model.ports import Application, ContributionsProvider

from .agents import AgentsCalls
from .app_events import AppEventsCalls
from .events import EventsCalls
from .feeds import FeedsCalls
from .history import HistoryCalls
from .lifecycle import LifecycleCalls
from .organization import OrganizationCalls
from .parts import AgentParts
from .settings import SettingsCalls
from .terminal import TerminalCalls


class LocalAgentAPI(AgentsCalls, TerminalCalls, OrganizationCalls, HistoryCalls, EventsCalls, AppEventsCalls,
                    SettingsCalls, FeedsCalls, LifecycleCalls):
    """AgentAPI over today's code (module doc)."""

    def __init__(self, parts: AgentParts):
        self.parts = parts

    def _given(self):
        """What a read of the home is given of the other parts now (the view's home.py Given): the state follower,
        once watching, and the application's titles of groups."""
        from galaxia.agents.view.home import Given
        return Given(follower=self.parts.follower, titles=self.parts.application.group_titles)

    def _version(self) -> int:
        """The version the `changes` feed is at: the hub's count of changes rung (0 over parts with no hub: what runs
        without the platform's server, its calls of the log alone)."""
        return self.parts.hub.version if self.parts.hub is not None else 0


def build(live_updates: bool, contributions: Optional[ContributionsProvider] = None,
          application: Optional[Application] = None) -> "LocalAgentAPI":
    """The agent side in this process, made and wired by the agent service (galaxia/agents/service.py's `build`: the one
    place its parts are made): `contributions`, what it gives each agent at launch (contributions.py); `application`,
    its side, which coordination reads and tells of changes of groups (application.py)."""
    from galaxia.agents import service
    return service.build(live_updates, contributions, application)


def alone() -> "LocalAgentAPI":
    """AgentAPI over none of a server's parts: what reads agents with no server -- a page written with its data in it
    (`galaxia --out`), an app host made alone -- by the calls of the log alone."""
    return LocalAgentAPI(AgentParts(sessions=None, hub=None))


__all__ = ["AgentParts", "LocalAgentAPI", "alone", "build"]
