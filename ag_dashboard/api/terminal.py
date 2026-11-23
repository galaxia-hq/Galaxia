"""The terminals the dashboard runs: a session's (its harness's own UI) or a shell's -- opened, typed into, resized, and
what it prints streamed to the page -- each through AgentAPI (agent_layer/api/local/terminal.py, DESIGN.md's stage 2):
a shell, which is no agent, by its transitional calls until it is the Terminal app's (stage 5)."""

import base64
import time

from fastapi import APIRouter
from starlette.responses import Response

from .. import server
from .common import KEEPALIVE_EVENT, Agents, Body, Errors, Events, answer, blocking, event

router = APIRouter(route_class=Errors)
WAIT = 1.0                                       # the longest a terminal stream's thread waits for its output


@router.get("/api/terminal")
def terminal(agents: Agents, session_id: str = "") -> Response:
    """Server-sent events, until the page goes: what the session's (or the shell's: S its id) terminal prints.

    `out` {data (base64), at (where it ends), reset (all that is kept: start over -- a full screen then drawn all
    again, sessions.py's `redraw`)}, then `exit` {code} when its process ends; `none` when it has no terminal."""

    async def events():
        at, said = -1, time.monotonic()          # nothing yet: all that is kept
        while True:                              # waits of a second: once the page goes, none is left for long
            got = await blocking(agents.output_after, session_id, at, WAIT)   # a start over: its screen redrawn
            if got is None:
                yield event("none" if at < 0 else "exit", {"code": None})
                return
            out, end, reset, code = got
            if out or reset:
                yield event("out", {"data": base64.b64encode(out).decode("ascii"), "at": end, "reset": reset})
                at, said = end, time.monotonic()
            if code is not None:
                yield event("exit", {"code": code})
                return
            if not out and not reset and time.monotonic() - said >= server.KEEPALIVE:
                yield KEEPALIVE_EVENT
                said = time.monotonic()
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
    return answer(agents.session(opened))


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


@router.post("/api/shells")
def shell(agents: Agents, body: Body) -> Response:
    """{gatherer, cwd, cols?, rows?, folder?}: a shell opened in `cwd`, listed under the gatherer -- in its folder
    `folder` (folders.py's id), if given (sessions.py's `shell`) -> the shell, its id the session_id its terminal is
    reached by."""
    folder = body.get("folder")
    return answer(agents.start_shell(
        str(body.get("gatherer") or ""), str(body.get("cwd") or ""), cols=int(body.get("cols") or 120),
        rows=int(body.get("rows") or 32),
        folder=int(folder) if isinstance(folder, (int, str)) and str(folder).isdigit() else None))


@router.post("/api/shells/close")
def close_shell(agents: Agents, body: Body) -> Response:
    """{id}: the shell's terminal closed, as a window is -> {}."""
    agents.close_shell(str(body.get("id") or ""))
    return answer({})
