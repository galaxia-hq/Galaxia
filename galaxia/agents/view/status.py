"""Each agent's state now (the view, DESIGN.md "Step 19b"): the reducer's (agents/state/), as the state follower keeps
it, and the feed of its changes; and what is an agent's own now that is not an event (AgentAPI's AgentNow).

    state(follower, agent)              its ActorState: working, asking (and what), idle, stopped; its queue, its
                                        background tasks, its context; NotFound for one the follower has not seen
    changes(follower, since)            the agents changed after a version, each with the version it changed at
    agent_now(registry, group, agent)   what is its own now beside its events, as the home lists it

`follower` is the state follower (agents/state/follow.py's Follower), caught up first.
"""

import sqlite3
from typing import List, Optional

from galaxia.agents.log import data
from galaxia.agents.model.errors import NotFound, Refused
from galaxia.agents.model.types import ActorState, AgentId, AgentNow, Change

from . import agents


def state(follower, agent: AgentId) -> ActorState:
    follower.catch_up()
    got = follower.state(agent)
    if got is None:
        raise NotFound(f"no agent {agent}")
    return got


def changes(follower, since: Optional[int] = None) -> List[Change]:
    follower.catch_up()
    return follower.changes(since)


def agent_now(registry, group: str, agent: AgentId) -> AgentNow:
    """data.py's `agent_now`, with the platform's sessions (none, where it runs none): NotFound where the home lists
    no such agent of the group; Refused where its database could not be read."""
    try:
        record = data.agent_now(group, agent, agents.sessions(registry))
    except sqlite3.Error as exc:
        raise Refused(f"{group}'s records were not read: {exc}") from exc
    if record is None:
        raise NotFound(f"no agent {agent} in {group}")
    return AgentNow.from_record(group, record)
