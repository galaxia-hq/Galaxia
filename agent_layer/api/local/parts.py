"""What the dashboard's Server holds of agents, handed to LocalAgentAPI while the code that runs agents is still the
dashboard's (DESIGN.md, stages 1-3). Each field is typed by the module it comes from; none is imported here."""

from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class AgentParts:
    sessions: Any                                   # ag_dashboard.sessions.Sessions
    hub: Any                                        # ag_dashboard.live.Hub
    crew: Any = None                                # ag_dashboard.coordination.Coordination
    branches: Any = None                            # ag_dashboard.branches.Branches, None without live updates
    known: Any = None                               # ag_dashboard.data.Kept
    calls: Any = None                               # the Server's call log (`_Calls`)
    dialog: Optional[Callable[[str], Optional[dict]]] = None   # what a session's terminal asks now (Server.dialog)
