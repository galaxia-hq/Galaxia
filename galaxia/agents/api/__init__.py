"""AgentAPI: the one interface the application layer uses (DESIGN.md, "AgentAPI"). Import from here only: its calls
(protocol.py), and the wire's types they take and answer (types.py, generated from its data: the agent layer's own
model, galaxia/agents/model/, is mapped to and from these by the view and api/local), named here for the application,
which imports nothing of galaxia's agents but this. Its errors and the services the application gives it (its side,
`Application`, and EDIT, a launch hook's moment) are the model's."""

from galaxia.agents.model.agent import COORDINATOR
from galaxia.agents.model.errors import AgentAPIError, Gone, Invalid, NotFound, Refused
from galaxia.agents.model.plain import plain
from galaxia.agents.model.ports import EDIT, Application

from .protocol import PROTOCOL_VERSION, AgentAPI
from .types import (AgentId, AgentNow, AgentsMoved, AgentSummary, App, AppAgent, AppInstance, Change, ContextSize,
                    Contributions, Covering, Driver, Event, GroupChange, GroupMade, GroupMerged, Harness, Hook,
                    ModelSet, PollerSpec, Renamed, Ring, Scope, Sent, StartSpec, Started, StatusCode, ToolServer,
                    Version)

__all__ = [
    "AgentAPI", "PROTOCOL_VERSION",
    "AgentAPIError", "NotFound", "Refused", "Gone", "Invalid",
    "AgentId", "AgentNow", "AgentSummary", "Change", "ContextSize", "Contributions", "Covering", "Driver", "Event",
    "Harness", "Hook", "ModelSet", "PollerSpec", "Renamed", "Ring", "Scope", "Sent", "StartSpec", "Started",
    "StatusCode", "ToolServer",
    "Version", "COORDINATOR", "EDIT", "plain",
    "Application", "App", "AppAgent", "AppInstance", "GroupChange", "GroupMade", "AgentsMoved", "GroupMerged",
]
