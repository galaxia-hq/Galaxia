"""A watch (DESIGN.md, "Step 20c": the domain): what an agent asked to be told of another (`galaxia actors when`), until
it is told. The store keeps them (galaxia/agents/store/watches.py); coordination tells them (coordination/watches.py).
Standard library only."""

from dataclasses import dataclass
from typing import Optional

from .agent import GroupId


@dataclass(frozen=True)
class Watch:
    id: int                        # its number, as `galaxia actors watches` lists it
    group: GroupId                 # the watcher's group when it asked
    watcher: str                   # who asked
    target: str                    # whom it watches
    note: str = ""
    created: float = 0.0
    seen_running: bool = False     # the target was seen at work since
    fired: float = 0.0             # when the watcher was told (0: not yet)
    outcome: Optional[str] = None  # what it was told the target did
