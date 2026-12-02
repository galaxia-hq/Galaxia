"""The terminals the platform runs: a session's (its harness's own UI) -- opened, typed into, resized, and what it prints
streamed to the page -- through AgentAPI (galaxia/agents/service/handlers/terminal.py, DESIGN.md's stage 2). A plain
shell is the Terminal app's (github.com/szeighami/galaxia-terminal), no agent's."""

import base64
import time

from fastapi import APIRouter
from starlette.responses import Response

from .. import agent_pane, own_agents, server
from .common import KEEPALIVE_EVENT, Agents, Body, Errors, Events, answer, blocking, event

router = APIRouter(route_class=Errors)
WAIT = agent_pane.WAIT                           # the longest a terminal stream's thread waits for its output
OVER = object()                                  # its output over (after its end, said)


@router.get("/api/terminal")
def terminal(agents: Agents, session_id: str = "") -> Response:
    """Server-sent events, until the page goes: what the session's terminal prints.

    `out` {data (base64), at (where it ends), reset (all that is kept: start over -- a full screen then drawn all
    again, sessions.py's `redraw`)}, then `exit` {code} when its process ends; `none` when it has no terminal."""

    output = agent_pane.terminal_output(agents.output_after, session_id, WAIT)   # (the Chat app's agents.terminal's too)

    async def events():
        said = time.monotonic()
        while True:                              # waits of a second: once the page goes, none is left for long
            got = await blocking(next, output, OVER)   # an agent's starting over: its screen redrawn
            if got is OVER:
                return
            if got is None:
                if time.monotonic() - said >= server.KEEPALIVE:
                    yield KEEPALIVE_EVENT
                    said = time.monotonic()
                continue
            name, value = got
            if name == "out":
                yield event("out", {"data": base64.b64encode(value["data"]).decode("ascii"), "at": value["at"],
                                    "reset": value["reset"]})
                said = time.monotonic()
                continue
            yield event(name, value)             # exit, or none: its end
            return
    return Events(events())


@router.post("/api/terminal")
def open_terminal(agents: Agents, body: Body) -> Response:
    """{session_id | gatherer, channel, cols, rows, fullscreen?}: the session opened in a terminal, Claude Code's own
    UI (sessions.py's `terminal`), in its classic screen unless `fullscreen` -> the session."""
    agent, group = str(body.get("session_id") or ""), None
    if not agent and body.get("gatherer") and body.get("channel"):     # a session not started here
        agent, group = str(body["channel"]), str(body["gatherer"])
    opened = agents.open_terminal(agent, int(body.get("cols") or 120), int(body.get("rows") or 32),
                                  fullscreen=bool(body.get("fullscreen")), group=group)
    return answer(own_agents.said(agents.session(opened)))


@router.post("/api/terminal/input")
def typed(agents: Agents, body: Body) -> Response:
    """{session_id, data}: what was typed in it -> {}."""
    agents.type(str(body.get("session_id") or ""), str(body.get("data") or "").encode("utf-8", "surrogatepass"))
    return answer({})


@router.post("/api/terminal/resize")
def resize(agents: Agents, body: Body) -> Response:
    """{session_id, cols, rows}: its new size -> {}."""
    agents.resize(str(body.get("session_id") or ""), int(body.get("cols") or 0), int(body.get("rows") or 0))
    return answer({})

