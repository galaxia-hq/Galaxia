"""The log: every read of ag's tables, and the one way to write to its log (DESIGN.md, "The agent layer").

The dashboard's modules, moved here as they were (stage 3):

    data         the home's groups and agents, read from ag's databases and logs, each agent's status with them
    chat_view    what Chat shows of an agent's conversation, made from one read of its group
    history      a group's events to look through, search and pick from, and those picked as one transcript
    files        the files each turn of an agent touched, and what it did to them
    git_found    what git did to files, found once in ag's records and kept in dashboard.db
    work         what an agent at work is doing: the kind of call it is making, and how its calls ended
    writer       every event the agent layer puts in a group's log -- AgentAPI's `insert`, an actor's name, what the
                 dashboard did, its facts and records -- with ag's own code in this process (what `ag home insert`
                 did)

What of them is the application's (the home's assembly, the views) leaves in stage 3's untangling.
"""
