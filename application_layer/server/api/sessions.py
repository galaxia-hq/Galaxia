"""The agents started from the page: started, discarded; what actors' `galaxia actors` ask -- each through AgentAPI (galaxia/agents/service/handlers/agents.py,
DESIGN.md's stage 2), answered as the page reads it: a session's row as the platform's table has it (`session`). A
coordinator agent is started by the system tier's agents.coordinator alone (apps/organize.py's `coordinator`). An agent
sent a message, stopped, its question answered, the sessions and models listed: the system tier's agents.* calls
alone since step 15.0 (DESIGN.md, "Step 15", choice 6)."""

from fastapi import APIRouter
from starlette.responses import Response

from ..apps import organize
from ..folders import actors as folder_actors
from .common import Agents, Body, Errors, Parts, answer

router = APIRouter(route_class=Errors)


@router.post("/api/sessions")
def start(agents: Agents, body: Body) -> Response:
    """{gatherer, cwd?, permission_mode?, harness?, model?, alone?}: a new session -> the session (apps/organize.py's
    `start`, which agents.create is answered by too)."""
    return answer(organize.start(agents, body))


@router.post("/api/discard")
def discard(agents: Agents, body: Body) -> Response:
    """{session_id}: one that never started -- no process of it running, no conversation of it in its gatherer
    (agents.py's `has_conversation`: an app's notes to an agent it started, which no model call has carried, are none) --
    forgotten: listed nowhere, nothing of it kept (sessions.py's `discard`) -> {}."""
    agents.discard(str(body.get("session_id") or ""))
    return answer({})


@router.post("/api/actors/{op:path}")
def actors(srv: Parts, agents: Agents, op: str, body: Body) -> Response:
    """{actor, ...}: what an actor's `galaxia actors <op>` asks of the list's folders (`actor`, its id) -> what it
    answers; an error's text for the command to print (400).

    save {ref, folder?, unfiled?}, unsave {ref}, folders, folder {do: new | rename | move | split | delete, name, to?,
    group?}, move {refs, folder, group?} (folders: by path, "top" or none for the gatherer's top; group: another one,
    groups.py), alone {ref} -- the platform's own (folders/actors.py). The rest of `galaxia actors` is the agent
    layer's, which the command asks of the agent service itself (DESIGN.md, "As built (22.4b)")."""
    return answer(folder_actors.answer(agents, str(body.get("actor") or ""), op, body, srv.lists_changed))
