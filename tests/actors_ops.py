"""`galaxia actors <op>` as the tests ask it in one process: the list's folders' ops the platform's
(application_layer/server/folders/actors.py's `answer`), the rest the agent layer's -- each its own call of AgentAPI's,
made as the platform for the asker, as galaxia/cli/actors.py makes it of the agent service (the platform passed a
`galaxia` of before's on so until step 22.5b; the tests keep that translation of a body, their own).

    ask(agents, actor, op, body, ring)   the answer, or FolderError / AgentAPIError as each refuses
"""

from typing import Any

from application_layer.server.folders import actors as folder_actors

AGENT_LAYER = ("list", "coordinators", "show", "who", "send", "new", "apps", "when", "watches", "unwatch")


def ask(agents: Any, actor: str, op: str, body: dict, ring: Any = lambda: None) -> Any:
    if op not in AGENT_LAYER:
        return folder_actors.answer(agents, actor, op, body, ring)
    text = lambda k: str(body.get(k) or "")              # noqa: E731
    given = lambda k: text(k) or None                     # noqa: E731
    if op == "list":
        return agents.actors_list(all=bool(body.get("all")), actor=actor)
    if op == "coordinators":
        return agents.actors_coordinators(actor=actor)
    if op == "show":
        return agents.actors_show(text("ref"), actor=actor)
    if op == "who":
        return agents.actors_who(text("path"), actor=actor)
    if op == "send":
        conflict = body.get("with")
        return agents.actors_send(text("ref"), text("text"), with_actors=[str(w) for w in conflict]
                                  if isinstance(conflict, list) else [], actor=actor)
    if op == "new":
        return agents.actors_new(text("text"), cwd=given("cwd"), harness=given("harness"), model=given("model"),
                                 like=given("like"), name=given("name"), place=given("folder"),
                                 group=given("group"), app=given("app"), actor=actor)
    if op == "apps":
        return agents.actors_apps(actor=actor)
    if op == "when":
        return agents.actors_when(text("ref"), note=text("note"), actor=actor)
    if op == "watches":
        return agents.actors_watches(actor=actor)
    return agents.actors_unwatch(body.get("watch"), actor=actor)
