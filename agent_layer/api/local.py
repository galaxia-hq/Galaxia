"""AgentAPI in the dashboard's own process (DESIGN.md, stage 1): each call done with today's code -- the dashboard's
Sessions, Branches, Coordination and hub -- until that code moves into the agent layer (stage 3). While it does, this is
the one module of the agent layer allowed to import ag_dashboard (tests/test_layers.py).

    LocalAgentAPI(parts)    parts: the agent-side objects the dashboard's Server holds (AgentParts)

Calls are added area by area as the application layer's routes move onto them (DESIGN.md, stage 2). A command answers
the hub's version once it is done: the change it made has been rung by then, so the `changes` feed has it at that
version or before.
"""

from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class AgentParts:
    """What the dashboard's Server holds of agents, handed to LocalAgentAPI (each typed by the module it comes from)."""
    sessions: Any                                   # ag_dashboard.sessions.Sessions
    hub: Any                                        # ag_dashboard.live.Hub
    crew: Any = None                                # ag_dashboard.coordination.Coordination
    branches: Any = None                            # ag_dashboard.branches.Branches, None without live updates
    known: Any = None                               # ag_dashboard.data.Kept
    calls: Any = None                               # the server's call log (`_Calls`)
    dialog: Optional[Callable[[str], Optional[dict]]] = None   # what a session's terminal asks now (Server.dialog)


class LocalAgentAPI:
    """AgentAPI over today's code (module doc)."""

    def __init__(self, parts: AgentParts):
        self.parts = parts

    def _version(self) -> int:
        """The version the `changes` feed is at: the hub's count of changes rung."""
        return self.parts.hub.version
