"""Runtime: starting, messaging, stopping and answering agents (DESIGN.md, "The agent layer").

The dashboard's modules, moved here as they were (stage 3):

    sessions     the agents started from the dashboard, each run through ag, and their table in dashboard.db: what
                 is known of a session (the runtime's names, as its callers import them)
    registry     `Sessions`: the sessions started from the dashboard and their processes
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

A runner per agent replaces sessions.py's one lock in stage 5.
"""
