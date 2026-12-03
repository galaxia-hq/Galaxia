"""Execution: the part of the agent layer that runs agents (DESIGN.md, "Step 22: the agent layer by its parts").

    model_calls/   the path every model call takes: the relay and what starts it, the hook base that records a call,
                   a turn's context read, the adaptor contract, provider counting (step 22.5a)

The runtime (galaxia/agents/execution/runtime/) and the harnesses (galaxia/agents/execution/harnesses/) are execution's too, and move under
it in step 22.5's last batch. Execution imports of the agent layer only the model, the contracts (protocols/), the
shared modules and itself: context management (galaxia/agents/context/) is asked over its interface alone, and imports
nothing of execution.
"""
