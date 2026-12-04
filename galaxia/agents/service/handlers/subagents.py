"""Subagents are actors (DESIGN.md, "Step 26"): the agent layer's calls an agent's subagents are made of, beside those
of `galaxia actors` (actors.py) -- answered by the agent layer's coordination (service/actors.py), each as its asker
(callers.py's `asker`) where an agent may make it.

    set_role(agent, role)       the platform's: a running agent made a coordinator agent (a lead, over its subagents'
                                folder) or an ordinary one again
"""

import contextlib
from typing import Any, Callable, Generator, Optional

from galaxia.agents.model.errors import Invalid, NotFound, Refused
from galaxia.agents.model.agent import COORDINATOR
from galaxia.agents.protocols.agent_api import AgentId, Version
from galaxia.agents.service.handlers.parts import AgentParts
from galaxia.agents.service.handlers.today import today_errors


@contextlib.contextmanager
def _refused() -> Generator[None, None, None]:
    """today_errors, and coordination's other refusals with a reason to show (a ValueError: CoordinationError):
    Refused, the reason its text."""
    try:
        with today_errors():
            yield
    except ValueError as exc:
        raise Refused(str(exc)) from exc


class SubagentCalls:
    parts: AgentParts
    _version: Callable[[], Version]                         # LocalAgentAPI's

    def _coordination(self) -> Any:
        coordination = self.parts.coordination
        if coordination is None:
            raise Refused("this platform runs no coordination")
        return coordination

    def set_role(self, agent: AgentId, role: Optional[str]) -> Version:
        """The running agent made a coordinator agent (`role` "coordinator") or an ordinary one again (None), from now
        on (coordination's `set_role`: its row's role and its role record follow; ordinary again, its scope dropped;
        nothing at launch changes). Its group's pages told where it changed. Invalid for another role; NotFound for no
        agent of that id started here."""
        if role not in (None, str(COORDINATOR)):
            raise Invalid(f"a role is {str(COORDINATOR)!r} or none, not {role!r}")
        coordination = self._coordination()
        with _refused():
            try:
                changed = coordination.set_role(str(agent), role)
            except ValueError as exc:
                raise NotFound(str(exc)) from exc
        if changed and self.parts.hub is not None:
            self.parts.hub.ring(None, what="list")
        return self._version()


__all__ = ["SubagentCalls"]
