"""The agents started from the page: started, sent messages, stopped, discarded; a question its terminal asks
answered; the coordinator agent; what actors' `ag actors` ask -- each through AgentAPI (agent_layer/api/local/agents.py,
DESIGN.md's stage 2), answered as the page reads it: a session's row as the dashboard's table has it (`session`)."""

from agent_layer.api import COORDINATOR, StartSpec
from fastapi import APIRouter
from starlette.responses import Response

from home_kit import home
from .common import Agents, Body, Errors, answer

router = APIRouter(route_class=Errors)


@router.get("/api/sessions")
def listed(agents: Agents) -> Response:
    """The sessions started from the page (sessions.py)."""
    return answer(agents.sessions())


@router.get("/api/models")
def models(agents: Agents, harness: str = "") -> Response:
    """?harness=H: the models a new session of H can run on (sessions.py's `models`)."""
    return answer(agents.models(harness))


@router.post("/api/sessions")
def start(agents: Agents, body: Body) -> Response:
    """{gatherer, cwd?, permission_mode?, harness?, model?, alone?}: a new session (harness claude, the default, or
    codex) -> the session. `alone`: an actor on its own from its start, run under `gatherer` (groups.py's
    `start_alone`). By keyword: `start_alone` and `create` take their options in different orders."""
    spec = StartSpec(group=str(body.get("gatherer") or ""), cwd=str(body.get("cwd") or ""),
                     harness=str(body.get("harness") or ""), model=str(body.get("model") or "") or None,
                     permission_mode=str(body.get("permission_mode") or "auto"), alone=bool(body.get("alone")))
    return answer(agents.session(agents.start(spec).agent))


@router.post("/api/send")
def send_message(agents: Agents, body: Body) -> Response:
    """{session_id, text, cols?, rows?, fullscreen?, cid?} or {gatherer, channel, text, ...}: a message to the session ->
    the session. `cid`: the send's id, as the page knows it (Chat's view, chat_view.py, tells the message it became by it).

    Typed into its terminal, or one opened for it (that size, that screen), or to its agent (sessions.py's `send`);
    a Claude Code or codex session not started here (gatherer, channel) taken into the table first (sessions.py's
    `adopt`). While the codex in the dashboard's terminal asks whether to implement its plan, what to change instead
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
    return answer(agents.session(agent))


@router.post("/api/upload")
def upload(body: Body) -> Response:
    """{type, data (base64)}: a file pasted into a message, kept in the home for its agent to read (home.py's
    `save_upload`) -> where."""
    return answer(home.save_upload(str(body.get("type") or ""), str(body.get("data") or "")))


@router.post("/api/stop")
def stop(agents: Agents, body: Body) -> Response:
    """{session_id}: its agent, idle, ended -- or its terminal closed -> the session."""
    agent = str(body.get("session_id") or "")
    agents.stop(agent)
    return answer(agents.session(agent))


@router.post("/api/discard")
def discard(agents: Agents, body: Body) -> Response:
    """{session_id}: one that never started -- no process of it running, no conversation of it in its gatherer
    (data.py's `has_conversation`: an app's notes to an agent it started, which no model call has carried, are none) --
    forgotten: listed nowhere, nothing of it kept (sessions.py's `discard`) -> {}."""
    agents.discard(str(body.get("session_id") or ""))
    return answer({})


@router.post("/api/answer")
def answer_ask(agents: Agents, body: Body) -> Response:
    """{session_id, id, choice}: what it asks (data.py's `asking`: a question, a plan, a permission -- the one whose id
    is `id`; `call`, as the page named it before -- or a dialog only its terminal's screen shows, `shown_ask`'s: a menu
    as it starts, a permission no hook reported), answered with `choice` (answers.py; a dialog's, {"pick": its option})
    -> the answer. The one path for every kind: the dashboard's terminal for the session answered with its dialog's
    keys (sessions.py's `answer`)."""
    agent, choice = str(body.get("session_id") or ""), body.get("choice")
    agents.answer(agent, str(body.get("id") or body.get("call") or ""), choice if isinstance(choice, dict) else {})
    return answer(agents.session(agent)["answer"])        # the answer, as its session then has it


@router.post("/api/coordinator")
def coordinator(agents: Agents, body: Body) -> Response:
    """{over | gatherer, cwd?, harness?}: the coordinator agent over the node `over` (coordinators.py: "all",
    "groups:<id>", "group:<name>", "folder:<id>"; `gatherer`, a group's name: that group), started (with no message
    yet) if it has none (coordination.py) -> the session."""
    spec = StartSpec(group="", cwd=str(body.get("cwd") or ""), harness=str(body.get("harness") or ""), role=COORDINATOR,
                     over=str(body.get("over") or body.get("gatherer") or ""))
    return answer(agents.session(agents.start(spec).agent))


@router.post("/api/actors/{op:path}")
def actors(agents: Agents, op: str, body: Body) -> Response:
    """{actor, ...}: what an actor's `ag actors <op>` asks (coordination.py; `actor`, its id) -> what it answers; an
    error's text for the command to print (400).

    list {all?}, coordinators, show {ref}, who {path}, send {ref, text, with?} (with: the actors of a conflict, for
    `coordinator`), new {text, cwd?, harness?, model?, like?, name?, folder?, group?,
    app? (the name of an app that starts an agent of its own; {<app>: true} too), branch?, approve?}, apps (the apps that
    do), when {ref, note?}, watches, unwatch {watch},
    save {ref, folder?, unfiled?}, unsave {ref}, folders, folder {do: new | rename | move | split | delete, name, to?,
    group?}, move {refs, folder, group?} (folders: by path, "top" or none for the gatherer's top; group: another one,
    groups.py), alone {ref}."""
    return answer(agents.actors_op(str(body.get("actor") or ""), op, body))
