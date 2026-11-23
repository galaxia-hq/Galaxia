"""An agent's role, as it is kept with its session: one of the agent layer's own (a coordinator), or an app's agent's,
{"app": name, "key": instance id} -- the application starts an agent for an app's instance with that role, and the
agent layer keeps it as it keeps any role. Standard library only."""

import json
from typing import Optional, Tuple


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

