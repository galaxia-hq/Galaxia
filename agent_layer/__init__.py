"""The agent layer: running coding agents on top of ag (DESIGN.md, "The agent layer").

    api           AgentAPI: the one interface the application layer uses, its types and errors
    runtime       starting, messaging, stopping and answering agents; their terminals; their worktrees
    state         what each agent is doing now: one reducer over ag's event log, and a feed of its changes
    coordination  the organization tree (groups, folders, coordinators), messages between agents, watches
    log           every read of ag's tables, and the one way to write to its log

The layer imports ag and nothing of the application layer (ag_dashboard, app_kit, ag_apps); tests/test_layers.py
checks it. Only `api` is imported from outside.
"""
