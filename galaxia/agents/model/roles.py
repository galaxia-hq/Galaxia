"""An agent's role as AgentAPI says it: one of the agent layer's own (a coordinator), or an app's agent's attachment,
{"app": name, "key": instance id}, as JSON -- the application starts an agent for an app's instance with that role. The
agent layer keeps the two apart (records.py: Agent's `role` and `attached`); `parse` takes one said so apart, and
Agent.session() says them as one again. Standard library only."""
# pyright: standard
# (strict but here: an attachment as a role says it, a dict, is held as it is until the user decides where an agent's
# attachment lives -- the agent layer, or the platform's app host: DESIGN.md, "Step 20c", phase 4)

import json
from typing import Optional, Tuple

from .agent import Attachment
from .agent import COORDINATOR

ROLES = (COORDINATOR,)          # the agent layer's own roles


def role(app: str, key: str) -> str:
    return json.dumps({"app": app, "key": key})


def role_of(s: dict) -> Optional[Tuple[str, str]]:
    """(app, instance id) of an app's actor: its role {"app": name, "key": id}, or {"<name>": key} (an app's actor
    from before it was an app, kept so: the host adopts it, app_host.py's `adopt`); None for any other session."""
    try:
        got = json.loads(s.get("role") or "null")
    except (TypeError, ValueError):
        return None
    if not isinstance(got, dict):
        return None
    if isinstance(got.get("app"), str) and isinstance(got.get("key"), str):
        return got["app"], got["key"]
    if len(got) == 1:
        (name, key), = got.items()
        if isinstance(key, str):
            return name, key
    return None



def parse(said: Optional[str]) -> Tuple[Optional[str], Optional[Attachment]]:
    """A role as AgentAPI says it (StartSpec's `role`, `set_role`'s) -> (the agent layer's own role, the app's
    attachment): ("coordinator", None), (None, Attachment), (None, None) for none. ValueError for any other."""
    if not said:
        return None, None
    if said in ROLES:
        return said, None
    got = role_of({"role": said})
    if got is None:
        raise ValueError(f"role {said!r}: one of {', '.join(ROLES)}, or an app's actor's ({{\"app\": ..., \"key\": ...}})")
    return None, Attachment(*got)
