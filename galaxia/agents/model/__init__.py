"""The agent layer's model (DESIGN.md, "Step 19b"): the typed records its parts pass one another and AgentAPI takes and
answers -- no I/O, the standard library alone; every part of the agent layer imports it, and it imports none of them
(tests/test_layers.py).

    types          what AgentAPI's calls take and answer: an agent's state, its summary, an event, a page of them, ...;
                   the roles an agent has (COORDINATOR) and the variables its environment names it by
    errors         AgentAPI's errors (NotFound, Refused, Gone, Invalid)
    roles          an app's agent's attachment to its instance, as its session keeps it
    contributions  what the application gives each agent it starts (its provider's interface, EDIT)
    application    the application's side, as coordination asks it (the interface, and what a change of groups did)
"""
