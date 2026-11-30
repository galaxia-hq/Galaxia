"""The History panel's routes: one event, ag asked to build an actor's history. (How the History view lays a group's
history out -- its outline, a search's hits, picked events exported -- and what the Gatherer's model makes of them, its
records, are Chat's backend's: apps/chat/backend/src/history/.)"""

from typing import Union

from fastapi import APIRouter
from starlette.responses import Response

from ..models import Event, Failed
from .common import Agents, Body, Errors, Whole, answer

router = APIRouter(route_class=Errors)


@router.get("/api/event", response_model=Union[Event, Failed])
def event(agents: Agents, gatherer: str, row_id: Whole) -> Response:
    """agents.event_parts(G, R): one event, as the transcript shows it."""
    return answer(agents.event_parts(row_id, group=gatherer))


@router.post("/api/history/build")
def build(agents: Agents, body: Body) -> Response:
    """{gatherer, channel}: ag asked to build the actor's history (history.build)."""
    return answer(agents.build(str(body.get("channel") or ""), group=str(body.get("gatherer") or "")))
