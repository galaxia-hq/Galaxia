"""A file's changes by an actor, as Chat's backend makes them (chat_turns.py: the agent layer knows no turn). (Chat's
view of an actor's turns, a turn's files and an image a call's result holds were routes here too, until step 15.0:
the system tier's agents.* calls answer them -- DESIGN.md, "Step 15", choice 6.)"""

from fastapi import APIRouter
from starlette.responses import Response

from .. import chat_turns
from .common import Decimal, Errors, Parts, answer

router = APIRouter(route_class=Errors)


def _answer(got: dict) -> Response:
    """Chat's backend's answer as the page reads it; one it could not make (no backend, or it failed): 502."""
    return answer(got, 502 if set(got) == {"error"} else 200)


@router.get("/api/files/changes")
def changes(srv: Parts, gatherer: str, channel: str, path: str, since: Decimal, cwd: str = "") -> Response:
    """Chat's backend's changes of the actor's to the file P since S (seconds; chat/<C>/changes)."""
    return _answer(chat_turns.changes(srv.app_host, gatherer, channel, path, since, cwd))

