"""AgentAPI: the one interface the application layer uses to reach agents (DESIGN.md, "AgentAPI"), described as data --
galaxia/agents/protocols/agent_api.json -- and generated from it by utils/rpc's generator (protocols/agent_api.py,
`python -m galaxia.utils.rpc.generate galaxia/agents/protocols/agent_api.json`): named here, as the application has
always imported it.

In-process (local/); and, the agent layer in its own process, the same calls over the home's run/galaxia.sock in
utils/rpc's frames, each value turned into JSON by model/plain.py, its types the wire's (protocols/agent_api.py).

Every command answers the Version its effect appears at in `changes` (`start`, `send`, `rename` and `set_model` in a
type of their own, with it). Errors are errors.py's.

    PROTOCOL_VERSION    what the two sides check as they connect: agent_api's version, "<major>.<minor>" (the data's
                        `version`: a change to a call or a type moves it on; a platform and an agent service of
                        different majors refuse each other)
    AgentAPI            the Protocol: every op the data declares (the generated Handlers)
"""

from galaxia.agents.protocols.agent_api import VERSION as PROTOCOL_VERSION, Handlers as AgentAPI

__all__ = ["AgentAPI", "PROTOCOL_VERSION"]
