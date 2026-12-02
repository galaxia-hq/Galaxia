"""The agents started from the page: started, sent messages, stopped, discarded; a question its terminal asks
answered; what actors' `galaxia actors` ask -- each through AgentAPI (galaxia/agents/service/handlers/agents.py,
DESIGN.md's stage 2), answered as the page reads it: a session's row as the platform's table has it (`session`). A
coordinator agent is started by the system tier's agents.coordinator alone (apps/organize.py's `coordinator`)."""

from fastapi import APIRouter
from starlette.responses import Response

from ..apps import organize
from .. import own_agents
from ..folders import actors as folder_actors
from .common import Agents, Body, Errors, Parts, answer

router = APIRouter(route_class=Errors)


@router.get("/api/sessions")
def listed(agents: Agents) -> Response:
    """The sessions started from the page (sessions.py)."""
    return answer([own_agents.said(s) for s in agents.sessions()])


@router.get("/api/models")
def models(agents: Agents, harness: str = "") -> Response:
    """?harness=H: the models a new session of H can run on (sessions.py's `models`)."""
    return answer(agents.models(harness))


@router.post("/api/sessions")
def start(agents: Agents, body: Body) -> Response:
    """{gatherer, cwd?, permission_mode?, harness?, model?, alone?}: a new session -> the session (apps/organize.py's
    `start`, which agents.create is answered by too)."""
    return answer(organize.start(agents, body))


@router.post("/api/send")
def send_message(agents: Agents, body: Body) -> Response:
    """{session_id, text, cols?, rows?, fullscreen?, cid?} or {gatherer, channel, text, ...}: a message to the session ->
    the session. `cid`: the send's id, as the page knows it (Chat's view, chat_view.py, tells the message it became by it).

    Typed into its terminal, or one opened for it (that size, that screen), or to its agent (sessions.py's `send`);
    a Claude Code or codex session not started here (gatherer, channel) taken into the table first (sessions.py's
    `adopt`). While the codex in the platform's terminal asks whether to implement its plan, what to change instead
    ("No, stay in Plan mode", then the message); refused while it waits on a question there (`dialog`), and while its
    terminal's message box is not there, empty, to take it -- a dialog, a menu, a question, a permission asked, or
    something typed there and not sent: the error then has `box` (sessions.py's NotAtBox). The message goes as typed:
    an app tells its agent what it needs to by events of its own (what the user did and picked in it)."""
    agent, group = str(body.get("session_id") or ""), None
    if not agent and body.get("gatherer") and body.get("channel"):     # a session not started here
        agent, group = str(body["channel"]), str(body["gatherer"])
    agents.send(agent, str(body.get("text") or ""), cid=str(body.get("cid") or "") or None, group=group,
                cols=int(body.get("cols") or 120), rows=int(body.get("rows") or 32),
                fullscreen=bool(body.get("fullscreen")))
    return answer(own_agents.said(agents.session(agent)))


@router.post("/api/stop")
def stop(agents: Agents, body: Body) -> Response:
    """{session_id}: its agent, idle, ended -- or its terminal closed -> the session."""
    agent = str(body.get("session_id") or "")
    agents.stop(agent)
    return answer(own_agents.said(agents.session(agent)))


@router.post("/api/discard")
def discard(agents: Agents, body: Body) -> Response:
    """{session_id}: one that never started -- no process of it running, no conversation of it in its gatherer
    (agents.py's `has_conversation`: an app's notes to an agent it started, which no model call has carried, are none) --
    forgotten: listed nowhere, nothing of it kept (sessions.py's `discard`) -> {}."""
    agents.discard(str(body.get("session_id") or ""))
    return answer({})


@router.post("/api/answer")
def answer_ask(agents: Agents, body: Body) -> Response:
    """{session_id, id, choice}: what it asks (the agent layer's `asking_of`: a question, a plan, a permission -- the one whose id
    is `id`; `call`, as the page named it before -- or a dialog only its terminal's screen shows, `shown_ask`'s: a menu
    as it starts, a permission no hook reported), answered with `choice` (answers.py; a dialog's, {"pick": its option})
    -> the answer. The one path for every kind: the platform's terminal for the session answered with its dialog's
    keys (sessions.py's `answer`)."""
    agent, choice = str(body.get("session_id") or ""), body.get("choice")
    agents.answer(agent, str(body.get("id") or body.get("call") or ""), choice if isinstance(choice, dict) else {})
    return answer(agents.session(agent)["answer"])        # the answer, as its session then has it


@router.post("/api/actors/{op:path}")
def actors(srv: Parts, agents: Agents, op: str, body: Body) -> Response:
    """{actor, ...}: what an actor's `galaxia actors <op>` asks of the list's folders (`actor`, its id) -> what it
    answers; an error's text for the command to print (400).

    save {ref, folder?, unfiled?}, unsave {ref}, folders, folder {do: new | rename | move | split | delete, name, to?,
    group?}, move {refs, folder, group?} (folders: by path, "top" or none for the gatherer's top; group: another one,
    groups.py), alone {ref} -- the platform's own (folders/actors.py). And, for one release, the agent layer's as a
    `galaxia` of before asked them here -- list {all?}, coordinators, show {ref}, who {path}, send {ref, text, with?},
    new {text, cwd?, harness?, model?, like?, name?, folder?, group?, app?}, apps, when {ref, note?}, watches, unwatch
    {watch} -- passed on to it, each its own call made as the platform for `actor`: the command asks the agent service
    itself now (DESIGN.md, "As built (22.4b)")."""
    return answer(folder_actors.answer(agents, str(body.get("actor") or ""), op, body, srv.lists_changed))
