"""The agent layer's store (DESIGN.md, "Step 19b"): its own records, each table with ONE owner, typed in and out (the
model's records) -- nothing else of the agent layer reads or writes them -- and where the home's files are.

    agents   the agents this layer started (table `sessions`): the model's Agent
    watches  what agents asked to be told of others (`galaxia actors when`): the model's Watch
    scopes   whom each coordinator agent coordinates, as the application set it: the model's Scope
    groups   a group's members: the log's `group` records, the one record of them (read, never kept beside them);
             the home's groups by name; a change of groups made whole
    placement  where each agent and app instance is now, read from the log's records once per change of them
    home_reads the home's agents as a group's log says them (the view's home read's SQL): each agent's events, model
             calls, sizes, process, name, recap and last message (AgentRead), each channel's name, the app host's
             records, whether an agent has a conversation
    log      the log as the agent layer reads it: its records' types, the channel's column, the SQL conditions on a
             row, a row's time and payload
    agent_records  what an agent's records say beside the reducer: the harness's own record of its session (Record),
             what the user wrote to it as it worked, what Esc took back, the answers given, the model's replies no call
             has stored yet, its harness -- each read of its newest rows, kept and read on from the newest row seen
    git_found  what git did to files, found once in ag's records and kept here (a cache; step 20 moves it with the
             files' readings to apps/file_activity/)
    merged   the groups merged into another, gone from the list (`merged_groups`)
    db       the agent layer's database, <galaxia home>/agent_layer/agent.db: each table declared by the module that
             keeps it (OWNERS, loaded by their names), what a move, a merge or a discard does to its rows
    home     where Galaxia's home is (GALAXIA_HOME, default ~/.galaxia) and ag's in it (<galaxia home>/ag), and how ag
             lays its own out
    own      the agent layer's own folder of Galaxia's home, <galaxia home>/agent_layer/

The application never imports it (it imports nothing of galaxia but core: tests/test_layers.py), nor names the agent
layer's folder or its database -- but for the list's folders kept in it where they were, until step 21's home move
(application_layer/server/folders/kept.py, the one exception).
"""
