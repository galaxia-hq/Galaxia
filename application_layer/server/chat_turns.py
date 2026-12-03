"""An agent's turns as only Chat's backend makes them (DESIGN.md "Step 11b: the plan", phase 3): the agent layer knows
no turn, only events, and Chat's backend (apps/chat/backend, with @galaxia/turns' keep.ts) makes of them its view and
a turn's files and commands -- so what the platform answers of a turn besides Chat's panel, it asks Chat's backend,
through the app host, bound to no instance (as Chat's panels are):

    view(host, group, channel, start=None, stop=None)   Chat's view of its conversation (of its turns `start` to
                                                        `stop`; None: the latest WINDOW) -- GET /api/chat
    files(host, group, channel, turn=None, cwd="")      a turn's files and commands (None: the latest): {turns (the
                                                        latest WINDOW), turn, files, commands, home, turns_from,
                                                        turns_count} -- GET /api/files (the Monitor's cards, monitor.py's
                                                        until step 15, are the Monitor's backend's: @galaxia/turns)
    changes(host, group, channel, path, since, cwd="")  its calls that changed a file since `since`: {path, changes,
                                                        home} -- docs.changes (app_docs.py: the file editors' "what
                                                        this actor changed")

Each {"error": ...} where Chat's backend can't be asked (not installed, failed to start) or refuses."""

import json
from typing import Any, Dict, Optional

#: The app whose backend makes the turns.
CHAT = "chat"


def ask(host: Any, path: str, query: Dict[str, Any]) -> dict:
    """GET Chat's backend's `path` with `query` (None values left out): its JSON answer, or {"error": why}."""
    if host is None:
        return {"error": f"{CHAT}: this platform hosts no apps"}
    try:
        r = host.request(CHAT, None, "GET", path, {k: str(v) for k, v in query.items() if v is not None}, b"")
    except Exception as exc:  # noqa: BLE001 - an app's failure (AppError, a backend gone) is said, not raised
        return {"error": f"{CHAT}: {exc}"}
    try:
        got = json.loads(r.body.decode("utf-8") or "null")
    except ValueError:
        got = None
    if r.status >= 400:
        why = got.get("message") or got.get("error") if isinstance(got, dict) else r.body.decode("utf-8", "replace")
        return {"error": f"{CHAT}: {why or r.status}"}
    return got if isinstance(got, dict) else {"error": f"{CHAT}: not an answer"}


def _quoted(channel: str) -> str:
    from urllib.parse import quote
    return quote(channel, safe="")


def _path(channel: str, what: str) -> str:
    return f"chat/{_quoted(channel)}/{what}"


def view(host: Any, group: str, channel: str, start: Optional[int] = None, stop: Optional[int] = None) -> dict:
    return ask(host, f"chat/{_quoted(channel)}", {"group": group, "from": start, "to": stop})


def files(host: Any, group: str, channel: str, turn: Optional[int] = None, cwd: str = "") -> dict:
    return ask(host, _path(channel, "files"), {"group": group, "turn": turn, "cwd": cwd or ""})


def changes(host: Any, group: str, channel: str, path: str, since: float, cwd: str = "") -> dict:
    return ask(host, _path(channel, "changes"), {"group": group, "path": path, "since": since, "cwd": cwd or ""})
