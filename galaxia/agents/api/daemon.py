"""The application's name for galaxia.agents.service.files (DESIGN.md, "As built (22.4a)"): where a home's agent service
is, whether it runs, and its stop. Nothing of its own: the application layer imports galaxia's agents through
galaxia.agents.api alone."""

from galaxia.agents.service.files import (LOG, STOP_WAIT, ALREADY_RUNS, paths, running, stop)

__all__ = ["LOG", "STOP_WAIT", "ALREADY_RUNS", "paths", "running", "stop"]
