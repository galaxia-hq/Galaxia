"""THE AGENTS' VIEW (DESIGN.md, "Step 19b": the view): the one place information about agents leaves the agent layer.
AgentAPI's reads are its functions, called as they are (agents/api/local/), and so are `galaxia actors list | show |
who`'s; the platform -- and through it every app -- learns about agents here alone. It only reads: it changes nothing.
General facts only: turns and bubbles, the History view's layout, avatars and folders are the apps' and the platform's.

    agents     who exists -- every agent the agent layer started, its session; the groups; what an agent can run on
    status     each agent's state now (the reducer's), the feed of its changes, what is its own beside its events
    events     an agent's events: a page from a cursor, bodies cut to previews and fetched whole, apps' records, the
               rows picked as stored (group.py's); its model calls (the read log): each read's size and contents
    group      a group's events across its agents: light, after a row; those whose words hold a query; the rows
               picked, whole -- as stored, or in parts
    tasks      what ag's context made of a group's history: each agent's tasks, its latest build
    parts      one event read into plain parts through its harness's rules
    calls      each tool call's one-line label, its kind of work, the files it touched (work.py: what one at work does)
    files      across agents: who changed which files lately; an image a call's result holds
    terminal   an agent's terminal output after a byte, waiting for more
    home       the home's agents at once, with their status and groups: one snapshot (home_index.py: kept up to date
               per database, from where it last read; records.py: an agent's record typed as the read fills it --
               the store's home_reads.py AgentRead, its session, its status -- and made the wire's once, at the end)
    reads      an agent's model calls (the read log): each read's size and contents, its usage, its own events as items
    actors     `galaxia actors list | coordinators | show | who`: what an agent asks of the others that only reads
    feed       knowing when the home changed, the moment it does: the hub every change is rung on, which the platform's
               streams wait on, and what rings it (the log service's feed, ag's notifications, a check of the files)
    replay     `python -m galaxia.agents.view.replay`: the home's statuses now, and the reducer's snapshot against a
               replay from the start, read-only

Each function takes the parts of the agent layer it reads (the runtime's registry of agents, the state follower) as
arguments: the view keeps none of its own.
"""
