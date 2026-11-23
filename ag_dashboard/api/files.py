"""An actor's files: each turn's (what it changed, read, made), a file's changes, an image a call's result holds."""

from typing import Optional, Union

from agent_layer.api import NotFound
from fastapi import APIRouter
from starlette.responses import Response

from ..models import Failed, Files
from .common import Agents, Decimal, Errors, Whole, answer, send

router = APIRouter(route_class=Errors)


@router.get("/api/files", response_model=Union[Files, Failed])
def files(agents: Agents, gatherer: str, channel: str, turn: Optional[Whole] = None, cwd: str = "") -> Response:
    """files.files(G, C, N, D): the actor's turns and the files of each (the turn N's, in the directory D)."""
    return answer(agents.files(channel, group=gatherer, turn=turn, cwd=cwd))


@router.get("/api/files/changes")
def changes(agents: Agents, gatherer: str, channel: str, path: str, since: Decimal, cwd: str = "") -> Response:
    """files.changes(G, C, P, S, D): the actor's changes to the file P since S (seconds)."""
    return answer(agents.file_changes(channel, path, since, group=gatherer, cwd=cwd))


@router.get("/api/image")
def image(agents: Agents, gatherer: str, row_id: Whole, id: str) -> Response:  # noqa: A002 - the query's name
    """files.image(G, R, I): the image the call I's result holds, as stored in event R."""
    try:
        media_type, body = agents.image(row_id, id, group=gatherer)
    except NotFound:
        return send(404, b"no image", "text/plain")
    return send(200, body, media_type)
