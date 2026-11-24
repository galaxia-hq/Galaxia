"""Runtime: starting, messaging, stopping and answering agents (DESIGN.md, "The agent layer").

The dashboard's modules, moved here as they were (stage 3):

    sessions     the agents started from the dashboard, each run through ag, and their table in dashboard.db: what
                 is known of a session (the runtime's names, as its callers import them)
    registry     `Sessions`: the sessions started from the dashboard, a runner each, each command handed to its runner
    runner       a runner per agent: its process (in a driver), what is held for it, and its commands, run in order on
                 a thread of its own under a lock of its own
    launch       how an agent is launched: its command line through ag, its environment, its contributions
    drivers      what holds an agent's process: its terminal (a pseudo-terminal), or its agent run headless
    errors       what the runtime refuses: SessionError, NotAtBox
    branches     agents on branches of their own: a git worktree each, what they change merged into its project
    merges       the groups merged into another, kept in dashboard.db
    answers      the keys that answer what a harness asks in its terminal
    actions      the dashboard's own actions on an agent, kept in its group as events
    migrating    a group's old tables copied into records, once
    config       ag's settings, its config.toml: read, written, and its model set by `ag model` (from the dashboard's
                 settings.py, stage 3's untangling)

Each agent's runner has its own lock and its own thread (stage 5): one agent's slow step -- a terminal waiting for its
message box, a process starting -- holds up only its own commands; the registry's lock guards its table of runners
alone.
"""
