"""The agent layer's model (DESIGN.md, "Step 19b", "Step 20c": the domain): the typed records its parts pass one another
and AgentAPI takes and answers -- no I/O, the standard library alone; every part of the agent layer imports it, and it
imports none of them (tests/test_layers.py). A module per concept:

    agent          an agent (Agent, its Role -- COORDINATOR -- and Attachment, AgentId, Driver, the variables its
                   environment names it by) and the default harness (DEFAULT_HARNESS, `harness_or_default`)
    group          a group, and an agent's group of one (ALONE, `alone`, `of_one`)
    scope          a coordinator's scope (Scope, Covering)
    watch          what an agent asked to be told of another (Watch)
    event          a log row as read (Event), and one to insert (NewEvent)
    ask            what an agent asks that an answer from the page answers (Asked), and the answer (Choice)
    job            a model job: the group's context model asked of a prompt in the background (Job)
    records        what an agent's records say beside the reducer, as the store reads them (Reply, HungUp, TakenBack,
                   NewestRead, Typed)
    event_types    every event type and property the agent layer writes or reads
    state          an agent's state: StatusCode, Ask, Failing, BackgroundTask, ContextSize, and the reducer's AgentState
                   with its Memory
    status         the home's words for a status (the page's)
    ports          the platform's interfaces: its side (Application, App, AppInstance, the changes of groups) and the
                   launch contributions' provider (ContributionsProvider, EDIT)
    errors         AgentAPI's errors (NotFound, Refused, Gone, Invalid)
    roles          a role and an attachment as AgentAPI says them in one `role`
    plain          values as JSON takes them, and back (Base, plain, typed)
    types          AgentAPI's wire types: what its calls take and answer (the domain's among them, named there)
"""
