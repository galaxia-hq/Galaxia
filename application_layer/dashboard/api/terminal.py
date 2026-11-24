"""The terminals the dashboard runs: a session's (its harness's own UI) or a shell's -- opened, typed into, resized, and
what it prints streamed to the page. An agent's through AgentAPI (agent_layer/api/local/terminal.py, DESIGN.md's stage
2); a plain shell's, which is no agent, the application's own (shells.py), by its id (`shells.SHELL_ID`)."""

import base64
import time

from fastapi import APIRouter
from starlette.responses import Response

from .. import server, shells
from .common import KEEPALIVE_EVENT, Agents, Body, Errors, Events, Parts, answer, blocking, event

router = APIRouter(route_class=Errors)
WAIT = 1.0                                       # the longest a terminal stream's thread waits for its output


@router.get("/api/terminal")
def terminal(srv: Parts, agents: Agents, session_id: str = "") -> Response:
    """Server-sent events, until the page goes: what the session's (or the shell's: S its id) terminal prints.

    `out` {data (base64), at (where it ends), reset (all that is kept: start over -- a full screen then drawn all
    again, sessions.py's `redraw`)}, then `exit` {code} when its process ends; `none` when it has no terminal."""

    printed = srv.shells.output if shells.SHELL_ID.fullmatch(session_id) else agents.output_after

    async def events():
        at, said = -1, time.monotonic()          # nothing yet: all that is kept
        while True:                              # waits of a second: once the page goes, none is left for long
            got = await blocking(printed, session_id, at, WAIT)   # an agent's starting over: its screen redrawn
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
def typed(srv: Parts, agents: Agents, body: Body) -> Response:
    """{session_id, data}: what was typed in it -> {}."""
    terminal_id, data = str(body.get("session_id") or ""), str(body.get("data") or "")
    if shells.SHELL_ID.fullmatch(terminal_id):
        srv.shells.type(terminal_id, data)
    else:
        agents.type(terminal_id, data.encode("utf-8", "surrogatepass"))
    return answer({})


@router.post("/api/terminal/resize")
def resize(srv: Parts, agents: Agents, body: Body) -> Response:
    """{session_id, cols, rows}: its new size -> {}."""
    terminal_id = str(body.get("session_id") or "")
    if shells.SHELL_ID.fullmatch(terminal_id):
        srv.shells.resize(terminal_id, int(body.get("cols") or 0), int(body.get("rows") or 0))
    else:
        agents.resize(terminal_id, int(body.get("cols") or 0), int(body.get("rows") or 0))
    return answer({})


@router.post("/api/shells")
def shell(srv: Parts, body: Body) -> Response:
    """{gatherer, cwd, cols?, rows?, folder?}: a shell opened in `cwd`, listed under the gatherer -- in its folder
    `folder` (folders.py's id), if given (sessions.py's `shell`) -> the shell, its id the session_id its terminal is
    reached by."""
    folder = body.get("folder")
    return answer(srv.shells.open(
        str(body.get("gatherer") or ""), str(body.get("cwd") or ""), cols=int(body.get("cols") or 120),
        rows=int(body.get("rows") or 32),
        folder=int(folder) if isinstance(folder, (int, str)) and str(folder).isdigit() else None))


@router.post("/api/shells/close")
def close_shell(srv: Parts, body: Body) -> Response:
    """{id}: the shell's terminal closed, as a window is -> {}."""
    srv.shells.close(str(body.get("id") or ""))
    return answer({})
