"""Feeds: `state` and `changes` from the agent layer's `state` (DESIGN.md, "AgentAPI"; agent_layer/state/follow.py's
Follower): an agent's state, and the agents changed after a version, each with the version it changed at.

While the dashboard serves, the follower started with it (lifecycle.py's `start_watching`) answers, kept up by the
hub's rings; otherwise one made for this API reads the log up to now at each call (no snapshot kept: what runs with no
dashboard, its calls of the log alone). In stage 4 the follower runs in shadow mode: these answer what it says, and
nothing the page shows comes of it yet. `new_events` and `output` are still to come.
"""

from typing import List, Optional

from agent_layer.state.follow import Follower

from ..errors import NotFound
from ..types import ActorState, Change
from .parts import AgentParts


class FeedsCalls:
    parts: AgentParts
    state_follower: Optional[Follower] = None       # the follower started with the dashboard (lifecycle.py)
    state_shadow = None                             # its comparison with today's status (agent_layer/state/shadow.py)

    def state(self, agent: str) -> ActorState:
        got = self._followed().state(agent)
        if got is None:
            raise NotFound(f"no agent {agent}")
        return got

    def changes(self, since: Optional[int] = None) -> List[Change]:
        return self._followed().changes(since)

    def _followed(self) -> Follower:
        """The follower, caught up: the dashboard's, else this API's own."""
        follower = self.state_follower
        if follower is None:
            follower = self.__dict__.setdefault("_own_follower", Follower(keep=False))
        follower.catch_up()
        return follower
