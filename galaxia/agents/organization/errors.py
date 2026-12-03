"""What organization refuses (DESIGN.md, "Step 19b": coordination): an agent's `galaxia actors` asked what cannot be
done, its command printing the text. Every module of organization raises it; reach.py names it for the rest. It is a
SessionError -- the runtime's, which the agent service makes AgentAPI's Refused (service/handlers/today.py) -- and so
is what a new group's context refuses (`SessionError`, named here for groups.py): the one import of execution left in
organization, until step 22.5 puts what the runtime refuses in model/ (tests/test_layers.py names it)."""

from galaxia.agents.execution.runtime.errors import SessionError as SessionError


class CoordinationError(SessionError):
    """What an actor asked that cannot be done: its command prints the text."""
