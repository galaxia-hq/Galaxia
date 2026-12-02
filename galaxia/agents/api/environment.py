"""The application's name for galaxia.agents.service.environment (DESIGN.md, "As built (22.4a)"): what ties a process to
an agent the agent layer runs, to leave out. Nothing of its own: the application layer imports galaxia's agents
through galaxia.agents.api alone."""

from galaxia.agents.service.environment import (without_agent)

__all__ = ["without_agent"]
