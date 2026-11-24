"""State: what each agent is doing now (DESIGN.md, "The agent layer").

    live     knowing when the home changed, the moment it does: the hub every change is rung on
    step     the reducer: step(state, event) -> state, over an agent's events of ag's log and the clock's ticks
    follow   the reducer run over the home: each database's new events after the last row read, a snapshot of every
             agent's state and of that row kept, the changes by version
    shadow   the reducer's status set beside today's (data.py's) on each read of the home, each disagreement logged
    replay   `python -m agent_layer.state.replay`: the reducer over a home from its start, read-only, against data.py

`live` moved here from the dashboard as it was (stage 3); the reducer runs in shadow mode beside data.py (stage 4).
"""
