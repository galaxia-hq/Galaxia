"""The application's name for galaxia.agents.service.where (DESIGN.md, "As built (22.4a)"): Galaxia's home, which the
agent layer keeps to in this process. Nothing of its own: the application layer imports galaxia's agents through
galaxia.agents.api alone."""

from galaxia.agents.service.where import (home, ag_home, point_at, group_key)

__all__ = ["home", "ag_home", "point_at", "group_key"]
