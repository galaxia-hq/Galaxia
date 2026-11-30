"""An agent (DESIGN.md, "Step 20c": the domain): a harness session the agent layer runs, or has seen in the log -- its
id, its group, its harness, its folder on disk, its role (the agent layer's own: a coordinator, or none) and the app
instance it is attached to (an Attachment: kept apart from its role), how it is driven, and the variables its
environment names it by. The store keeps one per agent it started (galaxia/agents/store/agents.py). Standard library
only.

An agent's GROUP is what it shares context with. In the home's one database it is the log's record of it, the latest
`group` event of its channel (galaxia/agents/store/groups.py) -- the one record of a group's members, which context is
built from; `started_in`, the group it was started in, is what its group is until it has such a record (a home with a
database per group: always).

`session()` is the agent as AgentAPI's `session` and `sessions` give it, and as the application's contributions are
asked with it: its columns under their names, its role and attachment as one `role` (an attachment as its JSON:
roles.py's `role`), its group as `gatherer` -- the wire's shape until step 20c's phase 5 types it.
"""

import enum
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional


AgentId = str      # an agent's id: the session id its harness keeps it under (ag's channel)


COORDINATOR = "coordinator"      # the role of a coordinator agent (StartSpec's `role`, AgentSummary's)

#: The harness an agent runs on whose harness is not known (nothing recorded it: an agent from before the harness was
#: recorded) or not named (a start that names none): Claude Code, the first ag ran -- applied in one place,
#: `harness_or_default`, wherever an agent's harness is read.
DEFAULT_HARNESS = "claude"


def harness_or_default(name: Optional[str]) -> str:
    """The harness `name` names, else the default one (DEFAULT_HARNESS)."""
    return name or DEFAULT_HARNESS


#: What ties a process to an agent the agent layer runs, in its environment: who the agent is (the id it was started
#: under) and where the platform that delivers its messages listens -- set in every agent's (`ag actors` and `agapps`
#: read them)
ACTOR_VAR, PLATFORM_VAR = "AG_ACTOR", "AG_PLATFORM"


class Driver(str, enum.Enum):
    TERMINAL = "terminal"        # the harness in a pty, its own screen
    HEADLESS = "headless"        # the harness's programmatic mode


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
    harness_id: Optional[str] = None   # the harness's own id for it, where that is not `id`
    started_in: str = ""           # the group it was started in (module doc)

    @property
    def coordinator(self) -> bool:
        return self.role == COORDINATOR

    @classmethod
    def from_session(cls, s: Dict[str, Any]) -> "Agent":
        """The agent AgentAPI's `session` gave as `s` (`session`'s inverse: the wire's, until step 20c's phase 5): its
        role taken apart (roles.py's `parse`), the fields it lacks their defaults."""
        from .roles import parse
        role, attached = parse(s.get("role"))
        group = str(s.get("gatherer") or "")
        return cls(id=s["session_id"], group=group, harness=s.get("harness") or "", cwd=s.get("cwd") or "",
                   permission_mode=s.get("permission_mode") or "auto", created_at=s.get("created_at") or "",
                   turns=s.get("turns") or 0, status=s.get("status") or "stopped", last_error=s.get("last_error"),
                   kept=s.get("kept") or 0, model=s.get("model"), started_as=s.get("started_as"),
                   ended=s.get("ended") or 0, role=role, attached=attached,
                   harness_id=s.get("harness_id"), started_in=group)

    def session(self) -> Dict[str, Any]:
        """The agent as AgentAPI's `session` gives it (module doc)."""
        return {"session_id": self.id, "gatherer": self.group, "harness": self.harness, "cwd": self.cwd,
                "permission_mode": self.permission_mode, "created_at": self.created_at, "turns": self.turns,
                "status": self.status, "last_error": self.last_error, "kept": self.kept, "model": self.model,
                "started_as": self.started_as, "ended": self.ended,
                "role": self.attached.role() if self.attached is not None else self.role,
                "harness_id": self.harness_id}
