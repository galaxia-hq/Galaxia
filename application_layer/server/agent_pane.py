"""What an agent's pane reads and does -- Chat, and its other views: Terminal, History, Messages, Transcript, Details --
where the page's route does more than make one AgentAPI call: each one function here, which the page's route (api/)
and the Chat app's call (apps/pane.py, behind the capability `chat`) both use, so the page and an app get the same
thing. Where a route is one AgentAPI call, the app's call makes that same call (apps/pane.py says which).

    detail_of(agents, group, channel)    what ag recorded of its calls (AgentAPI's `detail`), or {error}: the stream's
                                         `agent`, agents.view's `detail`
    signature(value)                     what a stream compares to send only a change: the value, less its `now`
    terminal_output(printed, terminal, wait)   what a terminal prints, from all that is kept, until its process ends:
                                         GET /api/terminal's events, agents.terminal's items

Each takes AgentAPI (`agents`) as the caller has it; none keeps anything. (The History view's layout of a group's
history, its export and what its model is given are Chat's backend's: apps/chat/backend/src/history/.)"""

import json
from typing import Any, Callable, Iterator, Optional, Tuple

from galaxia.agents.protocols.agent_api import Handlers as AgentAPI

WAIT = 1.0                       # the longest one look at a terminal's output waits for something


def detail_of(agents: AgentAPI, group: str, channel: str) -> dict:
    """What ag recorded of the agent's calls and reads (AgentAPI's `detail`: the Details view's), or {error}."""
    try:
        return agents.detail(channel, group=group)
    except Exception as exc:  # noqa: BLE001 - the pane shows it; its stream stays up
        return {"error": f"{type(exc).__name__}: {exc}"}


def signature(value: Any) -> str:
    """What a stream compares to send only a change: the value, less the time it was read at."""
    if isinstance(value, dict):
        value = {k: v for k, v in value.items() if k != "now"}
    return json.dumps(value, sort_keys=True, default=str)


#: One look at a terminal's output (AgentAPI's `output_after`): (bytes, where they end, whether they start over from all
#: that is kept, its exit code or None), or None when it has no terminal.
Printed = Callable[[str, int, float], Optional[Tuple[bytes, int, bool, Optional[int]]]]


def terminal_output(printed: Printed, terminal: str, wait: float = WAIT) -> Iterator[Optional[Tuple[str, dict]]]:
    """What `terminal` prints (`printed`, looked at `wait` seconds at most each time), from all that is kept -- a full
    screen then drawn all again (AgentAPI's `output_after`) -- as it comes: ("out", {data: its bytes, at: where they
    end, reset: they start over}); then ("exit", {code}) once its process ends, or ("none", {code: None}) when it had no
    terminal to begin with, and nothing more. None after each look that brought nothing: a keep-alive's moment."""
    at = -1                                      # nothing yet: all that is kept
    while True:
        got = printed(terminal, at, wait)
        if got is None:
            yield ("none" if at < 0 else "exit"), {"code": None}
            return
        out, end, reset, code = got
        if out or reset:
            yield "out", {"data": out, "at": end, "reset": reset}
            at = end
        elif code is None:
            yield None
        if code is not None:
            yield "exit", {"code": code}
            return

