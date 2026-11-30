"""Whom each coordinator agent coordinates: its SCOPE (the model's Scope), as the application set it (AgentAPI's
`set_scope`; kept by the store's scopes.py) -- and, from the scopes alone, who is over whom (DESIGN.md, "Groups and
scopes"). The agent layer knows nothing of what a scope stands for: the application makes them of its list's folders.

An agent is COVERED by a scope if `all` is set and it is in one of the home's groups (an agent on its own, its group
of one `self:<channel>`, is in none), or its group is one of `groups`, or it is one of `agents` (by its id, or the id
it was started under). A scope INCLUDES another (`includes`) when everything the other covers, now and later, it
covers too: `all`; else the other's groups among its own, and each of the other's agents covered by it. A scope that
covers nothing (`empty`) includes none, and none includes it: its coordinator agent is over no one.

A coordinator agent in a group whose scope was never set (`unset`) covers that group, as the group's coordinator agent
did before scopes; one on its own, no one.

Scopes are ordered by inclusion, not by a tree (`nearest_first`): of the scopes over an agent, the smallest first --
"the coordinator agents over you, the nearest first" -- and of two equal ones, the older coordinator agent's first.
`send coordinator --with X` goes to the smallest that covers the asker and every X (`smallest`).

    Scopes(rows, kept, group_of)   every coordinator agent's scope, read once for a question: `rows` the sessions
                                   (sessions.py's), `kept` {agent: Scope} (the store's), `group_of(agent)` an agent's
                                   group now
      .of(agent)                   its scope (none set: `unset`'s)
      .covers(scope, agent, group, started_as)
      .includes(outer, inner)
      .over(agent, group, started_as)   the coordinator agents whose scopes cover the agent, nearest first
      .above(coordinator)          those whose scopes include the coordinator agent's own, nearest first
      .under(coordinator)          those whose scopes its own includes
      .smallest(candidates)        the nearest of some coordinator agents (`nearest_first`'s first)
"""

from typing import Callable, Dict, Iterable, List, Optional, Sequence

from galaxia.agents.model.types import COORDINATOR, Scope

ALONE = "self:"                 # an agent on its own: its group of one (groups.py's)
EMPTY = Scope()


def alone(group: Optional[str]) -> bool:
    return str(group or "").startswith(ALONE)


def unset(group: Optional[str]) -> Scope:
    """The scope of a coordinator agent in `group` whose scope was never set (module doc)."""
    return EMPTY if alone(group) or not group else Scope(groups=[str(group)], label=str(group))


class Scopes:
    def __init__(self, rows: Sequence[dict], kept: Dict[str, Scope], group_of: Callable[[str], Optional[str]]):
        crews = sorted((r for r in rows if r.get("role") == COORDINATOR), key=lambda r: r.get("created_at") or "")
        self.crews = [r["session_id"] for r in crews]
        self.rows = {r["session_id"]: r for r in crews}
        self.age = {sid: n for n, sid in enumerate(self.crews)}          # the older first
        self.kept = {sid: kept[sid] if sid in kept else unset(self.rows[sid].get("gatherer")) for sid in self.crews}
        self._group_of = group_of
        self._groups: Dict[str, Optional[str]] = {}

    def of(self, agent: str) -> Scope:
        return self.kept.get(agent) or EMPTY

    def group_of(self, agent: str) -> Optional[str]:
        if agent not in self._groups:
            self._groups[agent] = self._group_of(agent)
        return self._groups[agent]

    # ---- covering

    def covers(self, scope: Scope, agent: str, group: Optional[str], started_as: Optional[str] = None) -> bool:
        if scope.all and group and not alone(group):
            return True
        if group and group in scope.groups:
            return True
        return agent in scope.agents or bool(started_as and started_as in scope.agents)

    def includes(self, outer: Scope, inner: Scope) -> bool:
        if inner.empty() or outer.empty():
            return False
        if outer.all:
            return True
        if inner.all or not set(inner.groups) <= set(outer.groups):
            return False
        mine = set(outer.agents)
        return all(a in mine or (self.group_of(a) or "") in outer.groups for a in inner.agents)

    # ---- order

    def nearest_first(self, ids: Iterable[str]) -> List[str]:
        """`ids` (coordinator agents), the smallest scope first, of two equal ones the older (module doc)."""
        ids = list(dict.fromkeys(ids))

        def nearer(d: str, c: str) -> bool:                # d's scope nearer than c's
            inside, outside = self.includes(self.of(c), self.of(d)), self.includes(self.of(d), self.of(c))
            return (inside and not outside) or (inside and outside and self.age[d] < self.age[c])
        rank = {c: sum(1 for d in ids if d != c and nearer(d, c)) for c in ids}
        return sorted(ids, key=lambda c: (rank[c], self.age.get(c, 0)))

    def smallest(self, ids: Iterable[str]) -> Optional[str]:
        got = self.nearest_first(ids)
        return got[0] if got else None

    def over(self, agent: str, group: Optional[str], started_as: Optional[str] = None) -> List[str]:
        """The coordinator agents whose scopes cover the agent (not it), nearest first."""
        return self.nearest_first(c for c in self.crews if c != agent and self.covers(self.of(c), agent, group, started_as))

    def above(self, coordinator: str) -> List[str]:
        """The coordinator agents whose scopes include the coordinator agent's (not it), nearest first."""
        mine = self.of(coordinator)
        return self.nearest_first(c for c in self.crews if c != coordinator and self.includes(self.of(c), mine))

    def under(self, coordinator: str) -> List[str]:
        """The coordinator agents whose scopes the coordinator agent's includes (not it)."""
        mine = self.of(coordinator)
        return [c for c in self.crews if c != coordinator and self.includes(mine, self.of(c))]

    def groups_read(self, coordinator: str, home_groups: Sequence[str]) -> List[str]:
        """The groups a coordinator agent's scope covers whole: every group of the home's (`home_groups`) for `all`."""
        mine = self.of(coordinator)
        return sorted(g for g in home_groups if not alone(g)) if mine.all else sorted(dict.fromkeys(mine.groups))
