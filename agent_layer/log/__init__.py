"""The log: every read of ag's tables, and the one way to write to its log (DESIGN.md, "The agent layer").

The platform's modules, moved here as they were (stage 3):

    data         the home's groups and agents, read from ag's databases and logs, each agent's status with them
    events       an agent's events, a page at a time from a cursor: what Chat's backend makes its view of (step 11b)
    readings     what the agent layer reads of a call beside its parts: its line, what it does to files, git's part
    history      a group's events to look through, search and pick from, and those picked as one transcript
    files        an image a call's result holds, and who changed which files lately
    git_found    what git did to files, found once in ag's records and kept in agent.db
    work         the kind of call an agent at work is making
    writer       every event the agent layer puts in a group's log -- AgentAPI's `insert`, an actor's name, what the
                 platform did, its facts and records -- with ag's own code in this process (what `ag home insert`
                 did)

What of them is the application's (the home's assembly, the views) leaves in stage 3's untangling.
"""
