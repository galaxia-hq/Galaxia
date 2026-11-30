"""AgentAPI: the one interface the application layer uses to reach agents (DESIGN.md, "AgentAPI"), described as data --
data/agent_api.json, definition.py -- and generated from it (calls.py, `python -m galaxia.agents.api.generate`): named
here, as the application has always imported it.

In-process (local/); and, the agent layer in its own process, the same calls as JSON lines over the home's agent.sock,
each value turned into JSON by types.py. A query answering `Dict[str, Any]` answers what today's code does, and gets a
type of its own in types.py as its implementation moves into the agent layer (DESIGN.md, stage 3).

Every command answers the Version its effect appears at in `changes` (`start`, `send`, `rename` and `set_model` in a
type of their own, with it). Errors are errors.py's.

While today's code does the calls (local/), it knows an agent by its session in the platform's table and by its group:
where the caller knows more of an agent than that table has, it says so -- `group`, `harness`, `cwd` -- until `state`
knows every agent (stage 4), and those keywords go.

    PROTOCOL_VERSION    what the two sides check as they connect: a change to a call or a type moves it on (the data's
                        `protocol`)
    AgentAPI            the Protocol: AgentAPI's calls
"""

from .calls import PROTOCOL_VERSION, AgentAPI

__all__ = ["AgentAPI", "PROTOCOL_VERSION"]
