"""The application's name for galaxia.agents.protocols.loopback (DESIGN.md, "As built (22.4a)"): AgentAPI through JSON,
in one process. Nothing of its own: the application layer imports galaxia's agents through galaxia.agents.api alone."""

from galaxia.agents.protocols.loopback import (ENV, LOOPBACK, Loopback, chosen)

__all__ = ["ENV", "LOOPBACK", "Loopback", "chosen"]
