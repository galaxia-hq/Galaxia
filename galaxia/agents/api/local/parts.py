"""What the platform's Server holds of agents, handed to LocalAgentAPI while the code that runs agents is still the
platform's (DESIGN.md, stages 1-3). Each field is typed by the module it comes from; none is imported here but the
application's side, AgentAPI's own (application.py)."""

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from galaxia.agents.model.application import Application, NoApplication


@dataclass
class AgentParts:
    sessions: Any                                   # galaxia.agents.runtime.sessions.Sessions
    hub: Any                                        # galaxia.agents.state.live.Hub
    crew: Any = None                                # galaxia.agents.coordination.coordination.Coordination
    known: Any = None                               # galaxia.agents.view.home.Kept
    calls: Any = None                               # the Server's call log (`_Calls`)
    dialog: Optional[Callable[[str], Optional[dict]]] = None   # what a session's terminal asks now; None: agents.py's
    live_updates: bool = False                      # following ag's notifications (a served platform)
    listener: Any = None                            # galaxia.agents.state.live.Listener, once watching (lifecycle.py)
    log_follower: Any = None                        # galaxia.agents.state.live.LogFollower, once watching (lifecycle.py)
    fallback: Any = None                            # galaxia.agents.state.live.Fallback, once watching
    follower: Any = None                            # galaxia.agents.state.follow.Follower, once watching: what each
    #                                                 read of the home takes its agents' states from
    migrating: Any = None                           # an older gatherer's tables being made new, once watching
    keeps_actions: bool = False                     # the reader's actions kept in the gatherers while this serves
    keeps_index: bool = False                       # the home's index kept in agent.db while this serves (home_index.py)
    #: the application's side (galaxia.agents.api.application), handed in by `build`: what coordination and groups read of
    #: the application's records and tell it of changes of groups; none given, the agent layer alone
    application: Application = field(default_factory=NoApplication)
