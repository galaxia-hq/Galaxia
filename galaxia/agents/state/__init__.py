"""State: what each agent is doing now (DESIGN.md, "The agent layer").

    live     knowing when the home changed, the moment it does: the hub every change is rung on
    step     the reducer: step(state, event) -> state, over an agent's events of ag's log and the clock's ticks; and an
             agent's state as a read finds it (`as_read`), with its runtime's row and what is seen outside the log
    follow   the reducer run over the home: each database's new events after the last row read, a snapshot of every
             agent's state and of that row kept, the changes by version; the states a read of the home takes
    replay   `python -m galaxia.agents.state.replay`: the home's statuses now, and the reducer's snapshot against a replay
             from the start, read-only

`live` moved here from the platform as it was (stage 3); the reducer ran in shadow mode beside data.py, then replaced
its status logic (stage 4): the home's statuses and Chat's are the reducer's.
"""
