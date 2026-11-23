"""Coordination: the organization tree, the coordinators over a node of it, messages between agents and watches
(DESIGN.md, "The agent layer").

The dashboard's modules, moved here as they were (stage 3):

    coordination        agents talking to one another, the coordinator agents, watches; what `ag actors` asks
    coordinators        where the coordinator agents are, and which one is over whom
    groups              agents and folders moved from one group to another, groups merged
    group_admin         what `ag groups` asks: the home's groups read, and changed by name
    placement           where each thing of the home is now, read from ag's records once per change of them
    folders             the folders a group's agents are kept in
    gatherer_folders    the folders groups are kept in
    naming              the user's name for an agent, kept in its group and given to its harness

What a coordinator agent is told: gatherer_agent.md, beside coordination.py (or the home's own copy of it).
"""
