"""AgentAPI as the application imports it (DESIGN.md, "AgentAPI"; "Step 22: the agent layer by its parts", 22.4a): the
application layer imports nothing of galaxia's agents but this package and the contracts (galaxia/agents/protocols/).
Since step 22.4a it holds no code of its own: each name, and each of its modules, is the agent layer's own, named here
--

    AgentAPI, PROTOCOL_VERSION    the calls (protocols/agent_api.py's Handlers, generated from agent_api.json) and their
                                  version, "<major>.<minor>"
    the wire's types              protocols/agent_api.py's (AgentId, AgentNow, StartSpec, ...)
    the errors, EDIT, Application, COORDINATOR, plain    the model's (model/errors.py, ports.py, agent.py, plain.py)
    client     protocols/agent_client.py: the platform's client of the agent service (`chosen`, SocketAgentAPI, ...)
    loopback   protocols/loopback.py: AgentAPI through JSON, in one process
    daemon     service/files.py: where a home's agent service is, whether it runs, `stop`
    environment  service/environment.py: what ties a process to an agent, to leave out
    where      service/where.py: Galaxia's home, which the agent layer keeps to in this process
    local      service/handlers/: AgentAPI in this process (`build`, `alone`) -- a test's platform, a host made alone

Every call is declared once, in agent_api.json; every command answers the Version its effect appears at in `changes`."""

from galaxia.agents.model.agent import COORDINATOR
from galaxia.agents.model.errors import AgentAPIError, Gone, Invalid, NotFound, Refused
from galaxia.agents.model.plain import plain
from galaxia.agents.model.ports import EDIT, Application

from galaxia.agents.protocols.agent_api import (AgentId, AgentNow, AgentsMoved, AgentSummary, App, AppAgent,
                                                AppInstance, Change, ContextSize, Contributions, Covering, Driver,
                                                Event, GroupChange, GroupMade, GroupMerged, Harness, Hook, ModelSet,
                                                PollerSpec, Renamed, Ring, Scope, Sent, StartSpec, Started,
                                                StatusCode, ToolServer, Version)

from galaxia.agents.protocols.agent_api import VERSION as PROTOCOL_VERSION, Handlers as AgentAPI

__all__ = [
    "AgentAPI", "PROTOCOL_VERSION",
    "AgentAPIError", "NotFound", "Refused", "Gone", "Invalid",
    "AgentId", "AgentNow", "AgentSummary", "Change", "ContextSize", "Contributions", "Covering", "Driver", "Event",
    "Harness", "Hook", "ModelSet", "PollerSpec", "Renamed", "Ring", "Scope", "Sent", "StartSpec", "Started",
    "StatusCode", "ToolServer",
    "Version", "COORDINATOR", "EDIT", "plain",
    "Application", "App", "AppAgent", "AppInstance", "GroupChange", "GroupMade", "AgentsMoved", "GroupMerged",
]
