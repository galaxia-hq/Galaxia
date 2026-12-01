"""What coordination refuses (DESIGN.md, "Step 19b": coordination): an agent's `galaxia actors` asked what cannot be done,
its command printing the text. Every module of coordination raises it; reach.py names it for the rest."""

from galaxia.agents.runtime.errors import SessionError


class CoordinationError(SessionError):
    """What an actor asked that cannot be done: its command prints the text."""
