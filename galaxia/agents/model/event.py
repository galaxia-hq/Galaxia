"""An event (DESIGN.md, "Step 20c": the domain): one row of the log, read -- its row, its type's name, when it was
stored, the agent it belongs to (its `channel`), its payload, its readable text and the properties it carries -- and a
new one to insert (NewEvent: its type by name, the store mapping it to the log's type id). The log is core's; the
agent layer's store reads it (galaxia/agents/store/log.py, the reducer's tail), and the policy interface keeps its
own shapes (ag_interface's Event, its type by id, and Row: the store translates). Standard library only."""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from .agent import AgentId
from .plain import new_dict


@dataclass(frozen=True)
class Event:
    row: int                                   # its row in the log
    type: str                                  # its type's name (event_types.py's)
    at: Optional[float]                        # when it was stored (seconds)
    agent: Optional[AgentId]                   # its channel: None, every agent of its group's
    payload: Any = None
    text: Optional[str] = None                 # its readable words, as its writer gave them
    properties: Dict[str, Any] = field(default_factory=new_dict)   # the rest it carries: cwd, kind, action, read_id, ...


@dataclass(frozen=True)
class NewEvent:
    type: str                                  # its type's name
    payload: Any
    id: Optional[str] = None                   # what makes it the same event stored again (None: a new one each time)
    agent: Optional[AgentId] = None            # its channel
    text: Optional[str] = None
    tokens: Optional[int] = None
    properties: Dict[str, Any] = field(default_factory=new_dict)
