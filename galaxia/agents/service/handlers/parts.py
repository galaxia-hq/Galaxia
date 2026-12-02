"""What the platform's Server holds of agents, handed to LocalAgentAPI while the code that runs agents is still the
platform's (DESIGN.md, stages 1-3). Each field is typed by the module it comes from; none is imported here but the
application's side, AgentAPI's own (application.py)."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Optional

from galaxia.agents.model.ask import Asked
from galaxia.agents.model.ports import Application, NoApplication

if TYPE_CHECKING:
    from galaxia.agents.coordination.actors import Coordination
    from galaxia.agents.state.follow import Follower
    from galaxia.agents.view.feed import ContextFollower, Fallback, LogFollower
    from galaxia.agents.view.home import Kept


@dataclass
class AgentParts:
    sessions: Any                                   # the runtime's registry (runtime/registry.py's Sessions); None: the
    #                                                 agent layer alone (its log), whose calls of agents fail
    hub: Any                                        # the view's feed (view/feed.py's Hub); None: as `sessions`
    coordination: Optional["Coordination"] = None   # coordination (coordination/actors.py)
    known: Optional["Kept"] = None                  # the home's agents kept between reads (view/home.py)
    calls: Any = None                               # the Server's call log (`_Calls`)
    dialog: Optional[Callable[[str], Optional[Asked]]] = None   # what a session's terminal asks now; None: agents.py's
    live_updates: bool = False                      # following ag's notifications (a served platform)
    listener: Optional["ContextFollower"] = None    # the context side's feed followed, once watching (lifecycle.py)
    log_follower: Optional["LogFollower"] = None    # the log service's feed followed, once watching (lifecycle.py)
    fallback: Optional["Fallback"] = None           # the files compared, once watching
    follower: Optional["Follower"] = None           # the reducer's follower, once watching: what each
    #                                                 read of the home takes its agents' states from
    keeps_actions: bool = False                     # the reader's actions kept in the gatherers while this serves
    keeps_index: bool = False                       # the home's index kept in agent.db while this serves (home_index.py)
    #: the application's side (model/ports.py's Application), handed in by `build`: what coordination and groups read of
    #: the application's records and tell it of changes of groups; none given, the agent layer alone. The
    #: application's own answers and takes the wire's types: kept as ports.py's ApplicationPort, the domain's
    application: Application = field(default_factory=NoApplication)

    def __post_init__(self) -> None:
        from .ports import ApplicationPort
        if not isinstance(self.application, (ApplicationPort, NoApplication)):
            self.application = ApplicationPort(self.application)
