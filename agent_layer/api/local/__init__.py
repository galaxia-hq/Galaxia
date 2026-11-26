"""AgentAPI in the dashboard's own process (DESIGN.md, stage 1): each call done with today's code -- the dashboard's
Sessions, Coordination and hub, moved into the agent layer as they were (stage 3). What it and they still
import of application_layer is listed in tests/test_layers.py, until stage 3's untangling.

    LocalAgentAPI(parts)    parts: what the agent side holds (parts.py)
    build(...)              the agent side of the dashboard's process, made (side.py)
    alone(starting)         one over none of a server's parts: the log's reads alone

One module per area of AgentAPI, each a class LocalAgentAPI is made of, so areas move onto it side by side (DESIGN.md,
stage 2). A command answers the hub's version once it is done: the change it made has been rung by then, so the
`changes` feed has it at that version or before.
"""

from .agents import AgentsCalls
from .app_events import AppEventsCalls
from .feeds import FeedsCalls
from .history import HistoryCalls
from .lifecycle import LifecycleCalls
from .organization import OrganizationCalls
from .parts import AgentParts
from .settings import SettingsCalls
from .terminal import TerminalCalls


class LocalAgentAPI(AgentsCalls, TerminalCalls, OrganizationCalls, HistoryCalls, AppEventsCalls, SettingsCalls,
                    FeedsCalls, LifecycleCalls):
    """AgentAPI over today's code (module doc)."""

    def __init__(self, parts: AgentParts):
        self.parts = parts

    def _version(self) -> int:
        """The version the `changes` feed is at: the hub's count of changes rung (0 over parts with no hub: what runs
        without the dashboard's server, its calls of the log alone)."""
        return self.parts.hub.version if self.parts.hub is not None else 0


def build(live_updates: bool, contributions=None, application=None) -> "LocalAgentAPI":
    """The agent side of the dashboard's process, made (side.py): `contributions`, what it gives each agent at launch
    (contributions.py); `application`, its side, which coordination reads and tells of changes of groups
    (application.py)."""
    from .side import build as made
    return made(live_updates, contributions, application)


def alone(starting: bool = False) -> "LocalAgentAPI":
    """AgentAPI over none of a server's parts: what reads agents with no server -- a page written with its data in it
    (`ag dashboard --out`), an app host made alone -- by the calls of the log alone. `starting`: the agent layer starting
    on its home, as `ag dashboard --out` does -- what it kept before in the dashboard's places copied into its own folder
    first, once, as `build` does (home_kit's own.py)."""
    if starting:
        from home_kit import own
        own.copy_once()
    return LocalAgentAPI(AgentParts(sessions=None, hub=None))


__all__ = ["AgentParts", "LocalAgentAPI", "alone", "build"]
