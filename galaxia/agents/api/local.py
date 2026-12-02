"""The application's name for galaxia.agents.service.handlers (DESIGN.md, "As built (22.4a)"): AgentAPI in this process
-- the agent side made and wired here (a test's platform), or over none of its parts (a host made alone). Nothing of
its own: the application layer imports galaxia's agents through galaxia.agents.api alone."""

from galaxia.agents.service.handlers import (AgentParts, LocalAgentAPI, alone, build)

__all__ = ["AgentParts", "LocalAgentAPI", "alone", "build"]
