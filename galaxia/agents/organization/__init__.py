"""Coordination: agents reaching one another (DESIGN.md, "Step 19b": coordination) -- the actions of `galaxia actors`, run in
an agent's shell, and the groups. What only reads -- `galaxia actors list | coordinators | show | who` -- is the view's
(galaxia/agents/view/actors.py), on the same Reacher.

    reach       who an agent reaches: the asker found, its group's agents, the coordinator agents over and under it
    actors      the actions: `send` (to an agent, or the coordinator agent over the asker and others), `new` (an agent
                started with a message: like another, or an app's), the coordinator agents started and their scopes
                set, every message delivered in an envelope and kept in its sender's channel; the watches' commands
    watches     `when`, `watches`, `unwatch`, and the telling once a watched agent is done
    messages    the envelope a message goes in, and a watch's news, written and read back
    scopes      whom each coordinator agent coordinates (its scope), who is over whom, and what it is told and named
    groups      agents moved from one group to another, groups made and merged, an agent on its own
    naming      the user's name for an agent, kept in its group and given to its harness

What it reads of agents -- the home's records of a group's agents, an agent's latest turn -- it is given (reach.py's
`records`, the view's Records), where the agent layer is wired; it imports nothing of the view. What a coordinator agent
is told: coordinator.md, beside scopes.py (or the home's own copy of it).
"""
