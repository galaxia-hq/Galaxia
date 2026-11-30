"""AgentAPI: the one interface the application layer uses (DESIGN.md, "AgentAPI"). Import from here only: its calls
(protocol.py), and the agent layer's model they take and answer (galaxia/agents/model/), named here for the
application, which imports nothing of galaxia's agents but this."""

from galaxia.agents.model.application import (AgentsMoved, App, AppAgent, AppInstance, Application, GroupChange,
                                              GroupMade, GroupMerged)
from galaxia.agents.model.contributions import EDIT
from galaxia.agents.model.errors import AgentAPIError, Gone, Invalid, NotFound, Refused
from galaxia.agents.model.roles import role, role_of
from galaxia.agents.model.types import (COORDINATOR, ActorState, AgentId, AgentNow, AgentSummary, Ask, AskKind, Change,
                                        ContextSize, Contributions, Covering, Driver, Event, Failing, Harness, Hook,
                                        ModelSet, Option, PollerSpec, Renamed, Ring, Scope, Sent, StartSpec, Started,
                                        StatusCode, Task, ToolServer, Version, plain)

from .protocol import PROTOCOL_VERSION, AgentAPI

__all__ = [
    "AgentAPI", "PROTOCOL_VERSION",
    "AgentAPIError", "NotFound", "Refused", "Gone", "Invalid",
    "ActorState", "AgentId", "AgentNow", "AgentSummary", "Ask", "AskKind", "Change", "ContextSize", "Contributions",
    "Covering", "Driver", "Event", "Failing", "Harness", "Hook", "ModelSet", "Option",
    "PollerSpec", "Renamed", "Ring", "Scope", "Sent", "StartSpec", "Started", "StatusCode", "Task", "ToolServer",
    "Version", "COORDINATOR", "EDIT", "plain",
    "Application", "App", "AppAgent", "AppInstance", "GroupChange", "GroupMade", "AgentsMoved", "GroupMerged",
    "role", "role_of",
]
