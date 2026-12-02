"""An actor's turns -- Chat's view of its conversation, a turn's files and commands (what it changed, read, made), a
file's changes -- as Chat's backend makes them (chat_turns.py: the agent layer knows no turn), and an image a call's
result holds (AgentAPI's)."""

from typing import Optional, Union

from galaxia.agents.model.errors import NotFound
from fastapi import APIRouter
from starlette.responses import Response

from .. import chat_turns
from ..models import ChatView, Failed, Files
from .common import Agents, Decimal, Errors, Parts, Whole, answer, send

router = APIRouter(route_class=Errors)


def _answer(got: dict) -> Response:
    """Chat's backend's answer as the page reads it; one it could not make (no backend, or it failed): 502."""
    return answer(got, 502 if set(got) == {"error"} else 200)


@router.get("/api/chat", response_model=Union[ChatView, Failed])
def chat(srv: Parts, gatherer: str, channel: str, start: Optional[Whole] = None, stop: Optional[Whole] = None) -> Response:
    """Chat's backend's view of the actor C of group G (chat/<C>): of its turns `start` to `stop` (none: the latest)."""
    return _answer(chat_turns.view(srv.app_host, gatherer, channel, start, stop))


@router.get("/api/files", response_model=Union[Files, Failed])
def files(srv: Parts, gatherer: str, channel: str, turn: Optional[Whole] = None, cwd: str = "") -> Response:
    """Chat's backend's files of the actor's turn N (chat/<C>/files; none: the latest), its paths read from D."""
    return _answer(chat_turns.files(srv.app_host, gatherer, channel, turn, cwd))


@router.get("/api/files/changes")
def changes(srv: Parts, gatherer: str, channel: str, path: str, since: Decimal, cwd: str = "") -> Response:
    """Chat's backend's changes of the actor's to the file P since S (seconds; chat/<C>/changes)."""
    return _answer(chat_turns.changes(srv.app_host, gatherer, channel, path, since, cwd))


@router.get("/api/image")
def image(agents: Agents, gatherer: str, row_id: Whole, id: str) -> Response:  # noqa: A002 - the query's name
    """files.image(G, R, I): the image the call I's result holds, as stored in event R."""
    try:
        media_type, body = agents.image(row_id, id, group=gatherer)
    except NotFound:
        return send(404, b"no image", "text/plain")
    return send(200, body, media_type)
