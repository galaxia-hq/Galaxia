"""What an agent's pane reads and does -- Chat, and its other views: Terminal, History, Messages, Transcript, Details --
where the page's route does more than make one AgentAPI call: each one function here, which the page's route (api/)
and the Chat app's call (apps/pane.py, behind the capability `chat`) both use, so the page and an app get the same
thing. Where a route is one AgentAPI call, the app's call makes that same call (apps/pane.py says which).

    chat_of(agents, group, channel)      what Chat shows of the agent (AgentAPI's `chat_view`), or {error}: the
                                         page's stream's `chat`, the app's agents.view's
    detail_of(agents, group, channel)    what ag recorded of its calls (AgentAPI's `detail`), or {error}: the stream's
                                         `agent`, agents.view's `detail`
    signature(value)                     what a stream compares to send only a change: the value, less its `now`
    terminal_output(printed, terminal, wait)   what a terminal prints, from all that is kept, until its process ends:
                                         GET /api/terminal's events, agents.terminal's items
    start_job(agents, group, rows, instruction, request, purpose)   the group's model run over picked history, in the
                                         background: the job, as it is given (the History view's extracts, and
                                         history.complete)
    export(agents, group, rows, fmt)     picked history as a file to save (POST /api/history/export, history.export)

Each takes AgentAPI (`agents`) as the caller has it; none keeps anything."""

import json
from datetime import datetime
from typing import Any, Callable, Iterator, Optional, Sequence, Tuple

from agent_layer.api import AgentAPI

WAIT = 1.0                       # the longest one look at a terminal's output waits for something


def chat_of(agents: AgentAPI, group: str, channel: str) -> dict:
    """What Chat shows of the agent (agent_layer/log/chat_view.py's view: its `version` the same, the view the same), or
    {error} -- read again at the next change."""
    try:
        return agents.chat_view(channel, group=group)
    except Exception as exc:  # noqa: BLE001 - the pane shows it; its stream stays up
        return {"error": f"{type(exc).__name__}: {exc}"}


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


#: One look at a terminal's output (AgentAPI's `output_after`, or a plain shell's `output`): (bytes, where they end,
#: whether they start over from all that is kept, its exit code or None), or None when it has no terminal.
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


def start_job(agents: AgentAPI, group: str, rows: Sequence[Any], instruction: str, request: str = "",
              purpose: str = "complete") -> dict:
    """The group's model asked, in the background, for what `instruction` (its system message) says of the events
    `rows` (each a row, or a [first, last] run of them), `request` before them (AgentAPI's `complete`): the job as it
    is given -- {id, rows, messages, turns, channels, dirs, tokens, prompt_tokens, running, ...} (AgentAPI's `job`) --
    its answer in it once it is over. Refused when the transcript is too long for one call."""
    return agents.job(agents.complete(group, rows, instruction, request=request, purpose=purpose))


def export(agents: AgentAPI, group: str, rows: Sequence[Any], fmt: str = "md") -> dict:
    """The events `rows` as a file to save: {name, text} -- the transcript the model would be given, whole ("md"), or
    each event as stored, its payload parsed ("json")."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if fmt == "json":
        events = agents.stored_events(group, rows)
        return {"name": f"history-{group}-{stamp}.json",
                "text": json.dumps({"gatherer": group, "events": events}, ensure_ascii=False, indent=1)}
    if fmt != "md":
        raise ValueError("a format of md or json")
    return {"name": f"history-{group}-{stamp}.md", "text": agents.history_text(group, rows)}
