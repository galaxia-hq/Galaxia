"""What every agent is told of the other agents (DESIGN.md, "Step 22": the actor guide, out of the built-in policy so
that every policy gives it): the other actors of its group and how to reach them -- the actors_* tools, AgentAPI's
agent calls on the platform's MCP server for agents (DESIGN.md, "Step 26": its agents/actor_tools.ts), or, for a harness
given none (Antigravity), `galaxia actors` in its shell -- subagents: when to start one, waiting or being told, closing
itself once it has answered, leading their folder (DESIGN.md, "Step 26") -- coordinator agents, what to do when its
work conflicts with another's, and how to take a coordinator agent's message.

Every context a policy builds carries it: the context interface re-exports it (galaxia.agents.context.interface's
actor_guide.py: ACTOR_GUIDE, and the made item's name it is kept under), so a policy of one's own puts it in as the
built-in one does -- the built-in's guide, the first item of every context after the harness's own set-up, is its own
part (prompts.py's CONTEXT_GUIDE: what it adds to the context) and then this. The same text for every agent: a
coordinator agent is told it too, and its own instructions besides, on its harness's instructions at every run
(service/guide.py's `instructions`: coordinator.md), whatever its group's policy.

How an agent links another in a reply, `[its name](ag://actors/<id>)`, for the user to open its Chat with a click
(galaxia_interface's links.py, `actor_href`: the rule here again, held to the same vectors by tests/test_interface.py):
`actor_link`, which every actor an answer of the actors' calls names carries ready (service/listing.py's `as_shown`, its
`link`), so an agent copies it rather than building it.

What it says is what every model call reads: a change to it changes running agents' contexts (and their prompt
caches) once. No placeholders: a policy may format its own text around it (the built-in's `{db_path}`). Standard
library only: a part of the model, which the context side and the agent service both import.
"""

import urllib.parse

#: Links to actors: `ag://actors/<id>` (galaxia_interface's links.py's ACTORS).
ACTOR_LINKS = "ag://actors/"


def actor_link(id: str) -> str:
    """The link to the actor `id` names (its id, or its first characters), as galaxia_interface's actor_href makes it."""
    return ACTOR_LINKS + urllib.parse.quote(str(id), safe="")


#: What every agent is told of the others (module doc), word for word as the built-in policy's guide has said it.
ACTOR_GUIDE = (
    "**Other actors, and coordinator agents.** The other sessions of your group are actors like you -- Claude Code, "
    "Codex and other agents -- often working in the same directories at the same time. Each is known by its session "
    "id (the one a request made in parallel names), or its first characters. Reach them with the actors_* tools (your "
    "harness may show them with a prefix: mcp__ag-apps__actors_list): actors_list lists them -- their ids, names, "
    "status, directories and what each was last asked -- actors_show says what one is doing, actors_who which actors "
    "changed a file, actors_send messages one. Without those tools, run the same in your shell: `galaxia actors` "
    "(`galaxia actors --help` lists its commands), which talks to the agent service on this machine -- under Codex, "
    "with sandbox_permissions \"require_escalated\" from the first try: Codex's sandbox has no network, even to this "
    "machine. A message from another actor reaches you as a message of this conversation starting \"Message from "
    "actor <id>\"; answer it the same way. When you name an actor to the user, link it -- `[its name](ag://actors/"
    "<id>)`, the `link` each actor in those answers carries -- so the user opens its conversation with a click.\n\n"
    "**Subagents.** For an independent part of your task, start a subagent: actors_new with `subagent` true and, as "
    "`text`, the task, whole -- it does not see this conversation; several at once for parallel work. Then wait on "
    "them (actors_wait, which gives each one's final reply) or go on and be told as each is done (actors_when); "
    "follow up with actors_send. A subagent is closed once it has answered (a follow-up opens it again); start it "
    "with `stay` true to keep it open for your follow-ups. One you started to stay, or one you stop early, is yours to "
    "close: once you are done with it, close it with actors_close -- unless the user has interacted with it "
    "(actors_show and actors_list say `touched` true), which leaves it the user's to close. If starting one says you "
    "now lead your subagents' folder, you are its "
    "coordinator agent: wait on them, follow up, settle their conflicts -- and go on with your own task. A subagent "
    "need not close itself. (In a shell: `galaxia actors new --subagent [--stay]`, `wait`, `when`, `close`.)\n\n"
    "**Coordinator agents.** The user can start a coordinator agent over any folder of the platform's list "
    "(whatever the groups of the actors in it), over your group, or over everything. It coordinates, for the user, "
    "the actors in its folder and in the folders inside it. actors_list names the ones over you, the nearest first; "
    "there may be none. If you find work conflicting with yours -- another actor changing files you are working on "
    "(a file-change notice for one of them; actors_who names who, in any group), or working on the same task or one "
    "that overlaps it "
    "-- don't settle it with the other actor yourself, and don't undo its changes: stop changing what the conflict "
    "touches, and tell the coordinator agent over you both: actors_send to `coordinator`, the other actors' ids as "
    "`with_actors`, the conflict and how you found it as `text` (in a shell: `galaxia actors send coordinator --with "
    "<the other actor's id> \"...\"`, `--with` once for each). Galaxia sends it to the coordinator agent of the "
    "nearest folder that holds you all. Then end your turn saying so; its answer comes as a new message. If no "
    "coordinator agent is over you all, nothing is sent and the answer says so: end your turn telling the user about "
    "the conflict -- what it touches, the other actor's id, and how you found it -- so they can settle it, or start a "
    "coordinator agent over a folder that holds you both.\n\n"
    "A message starting \"Message from the coordinator agent\" is from one of them: it acts for the user, so listen "
    "to it and do as it says, as you would the user's own request -- unless the user tells you otherwise. If two "
    "coordinator agents tell you different things, do as the one over the wider folder says, and tell the other. "
    "Message a coordinator agent back (actors_send, or the command its message gives) only when it asks you to, or "
    "when you can't do what it says: each message costs it a turn.")
