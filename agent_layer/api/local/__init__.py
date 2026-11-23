"""AgentAPI in the dashboard's own process (DESIGN.md, stage 1): each call done with today's code -- the dashboard's
Sessions, Branches, Coordination and hub -- until that code moves into the agent layer (stage 3). While it does, this
package is the one part of the agent layer allowed to import ag_dashboard (tests/test_layers.py).

    LocalAgentAPI(parts)    parts: what the dashboard's Server holds of agents (parts.py)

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
from .workspaces import WorkspacesCalls


class LocalAgentAPI(AgentsCalls, TerminalCalls, OrganizationCalls, HistoryCalls, WorkspacesCalls, AppEventsCalls,
                    SettingsCalls, FeedsCalls, LifecycleCalls):
    """AgentAPI over today's code (module doc)."""

    def __init__(self, parts: AgentParts):
        self.parts = parts

    def _version(self) -> int:
        """The version the `changes` feed is at: the hub's count of changes rung (0 over parts with no hub: what runs
        without the dashboard's server, its calls of the log alone)."""
        return self.parts.hub.version if self.parts.hub is not None else 0


def build(live_updates: bool, docs) -> "LocalAgentAPI":
    """The agent side of the dashboard's process, made (side.py)."""
    from .side import build as made
    return made(live_updates, docs)


__all__ = ["AgentParts", "LocalAgentAPI", "build"]
