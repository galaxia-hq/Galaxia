"""The History panel's routes: a gatherer's events (outline, one event, search), picked ones exported, ag asked to
build an actor's history. (What the Gatherer's model makes of them -- a summary, memories, a skill -- its records, are
Chat's backend's: apps/chat/backend.)"""

from typing import Optional, Union

from fastapi import APIRouter
from starlette.responses import Response

from .. import agent_pane
from ..models import Event, Failed, Outline, Search
from .common import Agents, Body, Errors, Whole, answer

router = APIRouter(route_class=Errors)


@router.get("/api/outline", response_model=Union[Outline, Failed])
def outline(agents: Agents, gatherer: str, channel: Optional[str] = None, after: Whole = 0) -> Response:
    """history.outline(G, C, A): the events after row A (the channel's only, with one), light, and the tasks."""
    return answer(agents.outline(gatherer, agent=channel, after=after))


@router.get("/api/event", response_model=Union[Event, Failed])
def event(agents: Agents, gatherer: str, row_id: Whole) -> Response:
    """history.event(G, R): one event, as the transcript shows it."""
    return answer(agents.event_parts(row_id, group=gatherer))


@router.get("/api/search", response_model=Union[Search, Failed])
def search(agents: Agents, gatherer: str, channel: Optional[str] = None, q: str = "") -> Response:
    """history.search(G, C, Q): the events whose words hold Q (the channel's only, with one)."""
    return answer(agents.search(gatherer, q, agent=channel))


@router.post("/api/history/export")
def export(agents: Agents, body: Body) -> Response:
    """{gatherer, rows, format}: those events as a file -> {name, text} (agent_pane.py's `export`)."""
    return answer(agent_pane.export(agents, str(body.get("gatherer") or ""), body.get("rows"),
                                       str(body.get("format") or "md")))


@router.post("/api/history/build")
def build(agents: Agents, body: Body) -> Response:
    """{gatherer, channel}: ag asked to build the actor's history (history.build)."""
    return answer(agents.build(str(body.get("channel") or ""), group=str(body.get("gatherer") or "")))
