"""Feeds: `state` and `changes` from the agent layer's `state` (DESIGN.md, "AgentAPI"; galaxia/agents/state/follow.py's
Follower): an agent's state, and the agents changed after a version, each with the version it changed at.

While the platform serves, the follower started with it (lifecycle.py's `start_watching`) answers, kept up by the
hub's rings -- the one the home's statuses are read from; otherwise one made for this API reads the log up to now at
each call (no snapshot kept: what runs with no platform, its calls of the log alone). `new_events` and `output` are
still to come.
"""

from typing import List, Optional

from galaxia.agents.model.types import ActorState, Change
from galaxia.agents.state.follow import Follower
from galaxia.agents.view import status

from .parts import AgentParts


class FeedsCalls:
    parts: AgentParts
    state_follower: Optional[Follower] = None       # the follower started with the platform (lifecycle.py)

    def state(self, agent: str) -> ActorState:
        return status.state(self._follower(), agent)

    def changes(self, since: Optional[int] = None) -> List[Change]:
        return status.changes(self._follower(), since)

    def _follower(self) -> Follower:
        """The follower: the platform's, else this API's own (the view catches it up)."""
        follower = self.state_follower
        if follower is None:
            follower = self.__dict__.setdefault("_own_follower", Follower(keep=False))
        return follower
