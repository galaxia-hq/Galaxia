"""State: what each agent is doing now (DESIGN.md, "The agent layer"; "Step 19b"; "Step 20b": the reducer alone).

    step     the reducer: step(state, event) -> state, over an agent's events of ag's log and the clock's ticks; and an
             agent's state as a read finds it (`as_read`), with its runtime's row and what is seen outside the log
    follow   the reducer run over the home: each database's new events after the last row read, a snapshot of every
             agent's state and of that row kept, the changes by version; the states a read of the home takes
    tail     the log's events in row order after a row, as `step` takes them: what `follow` reads

It imports only the model and the store (tests/test_layers.py; the harness classes and core's log queries still, listed
there). What an agent's records say beside the reducer is the store's (store/agent_records.py), and the hub every change
of the home is rung on the view's (view/feed.py): both were here until step 20b. The reducer ran in shadow mode beside
the platform's, then replaced its status logic (stage 4): the home's statuses and Chat's are the reducer's. The home's
statuses read whole against a replay: the view's replay.py.
"""
