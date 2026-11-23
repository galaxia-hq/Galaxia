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
    dialog: Optional[Callable[[str], Optional[dict]]] = None   # what a session's terminal asks now; None: agents.py's
    live_updates: bool = False                      # following ag's notifications (a served dashboard)
    listener: Any = None                            # ag_dashboard.live.Listener, once watching (lifecycle.py)
    fallback: Any = None                            # ag_dashboard.live.Fallback, once watching
    migrating: Any = None                           # an older gatherer's tables being made new, once watching
    keeps_actions: bool = False                     # the reader's actions kept in the gatherers while this serves
