"""One actor: its state and calls (agent), what a read held (read, context), its history and transcript."""

from typing import Optional, Union

from fastapi import APIRouter, Query
from starlette.responses import Response

from ..models import Agent, Context, Failed, History, Transcript
from .common import Agents, Errors, Whole, answer

router = APIRouter(route_class=Errors)


@router.get("/api/agent", response_model=Union[Agent, Failed])
def agent(agents: Agents, gatherer: str, channel: str) -> Response:
    """data.agent(G, C): the actor's state, its calls and reads."""
    return answer(agents.detail(channel, group=gatherer))


@router.get("/api/read")
def read(agents: Agents, gatherer: str, read_id: Whole) -> Response:
    """data.read(G, N): what the read N held."""
    return answer(agents.read_by_kind(read_id, group=gatherer))


@router.get("/api/context", response_model=Union[Context, Failed])
def context(agents: Agents, gatherer: str, read_id: Whole) -> Response:
    """data.context(G, N): the context the read N gave."""
    return answer(agents.read(read_id, group=gatherer))


@router.get("/api/history", response_model=Union[History, Failed])
def history(agents: Agents, gatherer: str, channel: str, from_: Whole = Query(alias="from"),
            to: Optional[Whole] = None) -> Response:
    """data.history(G, C, A, B): the actor's history from A (to B)."""
    return answer(agents.agent_history(channel, from_, to, group=gatherer))


@router.get("/api/transcript", response_model=Union[Transcript, Failed])
def transcript(agents: Agents, gatherer: str, channel: str, after: Optional[Whole] = None,
               before: Optional[Whole] = None) -> Response:
    """data.transcript(G, C, A, B): the actor's transcript, after A or before B."""
    return answer(agents.transcript(channel, group=gatherer, after=after, before=before))
