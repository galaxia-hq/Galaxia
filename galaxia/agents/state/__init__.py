"""State: what each agent is doing now (DESIGN.md, "The agent layer"; "Step 19b").

    live     knowing when the home changed, the moment it does: the hub every change is rung on
    step     the reducer: step(state, event) -> state, over an agent's events of ag's log and the clock's ticks; and an
             agent's state as a read finds it (`as_read`), with its runtime's row and what is seen outside the log
    follow   the reducer run over the home: each database's new events after the last row read, a snapshot of every
             agent's state and of that row kept, the changes by version; the states a read of the home takes
    tail     the log's events in row order after a row, as `step` takes them: what `follow` reads
    records  what an agent's records say beside the reducer: the harness's own record of its session (Record), what
             the user wrote to it as it worked, what Esc took back, the answers given, the model's replies no call has
             stored yet, its harness -- each read of its newest rows, kept and read on from the newest row seen

`live` moved here from the platform as it was (stage 3); the reducer ran in shadow mode beside the platform's, then
replaced its status logic (stage 4): the home's statuses and Chat's are the reducer's. The home's statuses read whole
against a replay: the view's replay.py.
"""
