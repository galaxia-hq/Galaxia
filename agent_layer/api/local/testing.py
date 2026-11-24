"""For tests only: the agent side behind the AgentAPI a dashboard holds -- a LocalAgentAPI, or the one a Loopback
reaches through JSON (agent_layer/api/loopback.py). No module of the application reaches it (tests/test_layers.py):
the application has AgentAPI's calls alone.

    local(api)      the LocalAgentAPI
    parts(api)      its parts (parts.py): its sessions, hub, coordination, branches, the agents kept between reads, ...
    version(api)    its hub's count of changes: how far its `rings` have gone
"""

from . import AgentParts, LocalAgentAPI


def local(api) -> LocalAgentAPI:
    return api.__dict__.get("_local", api)


def parts(api) -> AgentParts:
    return local(api).parts


def version(api) -> int:
    return local(api)._version()
