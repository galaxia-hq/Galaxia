"""The agent layer's own records (DESIGN.md, "Step 19b": Records), as its store keeps them and its parts pass them to one
another -- typed, never rows. Standard library only.

    Agent        an agent this layer started: its group, harness, folder on disk, what it last did, its role and the app
                 it is attached to (two things, kept apart: a ROLE of the agent layer's own -- a coordinator, or none --
                 and an ATTACHMENT, the app instance it works with, which the agent layer only keeps)
    Attachment   an app's instance an agent is attached to: the app's name and the instance's id
    Watch        what an agent asked to be told of another (`ag actors when`), until it is told

An agent's GROUP is what it shares context with. In the home's one database it is the log's record of it, the latest
`group` event of its channel (galaxia/agents/store/groups.py) -- the one record of a group's members, which context is
built from; `started_in`, the group it was started in, is what its group is until it has such a record (a home with a
database per group: always).

`session()` is the agent as AgentAPI's `session` and `sessions` give it, and as the application's contributions are
asked with it: its columns under their names, its role and attachment as one `role` (an attachment as its JSON:
roles.py's `role`), its group as `gatherer`.
"""

import json
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .types import COORDINATOR


@dataclass(frozen=True)
class Attachment:
    app: str                       # the app's name
    instance: str                  # its instance's id

    def role(self) -> str:
        """As a role was kept before the two were apart, and as AgentAPI's `role` still says it: {"app", "key"}."""
        return json.dumps({"app": self.app, "key": self.instance})


@dataclass
class Agent:
    id: str                        # the session's id: its channel in the log, as the agent layer started it
    group: str                     # its group now (module doc)
    harness: str
    cwd: str
    permission_mode: str
    created_at: str                # ISO, UTC
    turns: int = 0                 # how many turns it has had (0: none; it starts anew, not resumed)
    status: str = "stopped"        # what the runtime last did with it: starting, running, idle, terminal, stopped, failed
    last_error: Optional[str] = None
    kept: float = 0.0              # when it was closed and kept to open again (0: not)
    model: Optional[str] = None
    started_as: Optional[str] = None   # the id it was started under, where its harness keeps it under another
    ended: float = 0.0             # when its process last ended (0: it runs, or never ran)
    role: Optional[str] = None     # COORDINATOR or None
    attached: Optional[Attachment] = None
    over: Optional[str] = None     # a coordinator's node of the list (until the platform keeps it: step 19b, phase 4)
    harness_id: Optional[str] = None   # the harness's own id for it, where that is not `id`
    started_in: str = ""           # the group it was started in (module doc)

    @property
    def coordinator(self) -> bool:
        return self.role == COORDINATOR

    @classmethod
    def from_session(cls, s: Dict[str, Any]) -> "Agent":
        """The agent AgentAPI's `session` gave as `s` (`session`'s inverse): its role taken apart (roles.py's `parse`),
        the fields it lacks their defaults."""
        from .roles import parse
        role, attached = parse(s.get("role"))
        group = str(s.get("gatherer") or "")
        return cls(id=s["session_id"], group=group, harness=s.get("harness") or "", cwd=s.get("cwd") or "",
                   permission_mode=s.get("permission_mode") or "auto", created_at=s.get("created_at") or "",
                   turns=s.get("turns") or 0, status=s.get("status") or "stopped", last_error=s.get("last_error"),
                   kept=s.get("kept") or 0, model=s.get("model"), started_as=s.get("started_as"),
                   ended=s.get("ended") or 0, role=role, attached=attached, over=s.get("over"),
                   harness_id=s.get("harness_id"), started_in=group)

    def session(self) -> Dict[str, Any]:
        """The agent as AgentAPI's `session` gives it (module doc)."""
        return {"session_id": self.id, "gatherer": self.group, "harness": self.harness, "cwd": self.cwd,
                "permission_mode": self.permission_mode, "created_at": self.created_at, "turns": self.turns,
                "status": self.status, "last_error": self.last_error, "kept": self.kept, "model": self.model,
                "started_as": self.started_as, "ended": self.ended,
                "role": self.attached.role() if self.attached is not None else self.role,
                "over": self.over, "harness_id": self.harness_id}


@dataclass(frozen=True)
class Watch:
    id: int                        # its number, as `ag actors watches` lists it
    group: str                     # the watcher's group when it asked
    watcher: str                   # who asked
    target: str                    # whom it watches
    note: str = ""
    created: float = 0.0
    seen_running: bool = False     # the target was seen at work since
    fired: float = 0.0             # when the watcher was told (0: not yet)
    outcome: Optional[str] = None  # what it was told the target did
