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

A scope in words, for its coordinator agent: its name (`coordinator_name`; `names` of every coordinator agent among the
sessions: "Figures coordinator", over a group its title, "Everything coordinator"), and what it is told on every run
(`instructions`: the file coordinator.md beside this module -- or the home's own copy of it, the store's own.py --
read anew for each run, its scope filled in), which the runtime is given where the agent layer is wired.
"""

import json
import os
from typing import Callable, Dict, Iterable, List, Optional, Sequence

from galaxia.agents.coordination.errors import CoordinationError
from galaxia.agents.model.types import COORDINATOR, Scope
from galaxia.agents.store import groups as store_groups, own, scopes as kept_scopes

ALONE = "self:"                 # an agent on its own: its group of one (groups.py's)
EMPTY = Scope()


def alone(group: Optional[str]) -> bool:
    return str(group or "").startswith(ALONE)


def unset(group: Optional[str]) -> Scope:
    """The scope of a coordinator agent in `group` whose scope was never set (module doc)."""
    return EMPTY if alone(group) or not group else Scope(groups=[str(group)], label=str(group))


class Scopes:
    def __init__(self, rows: Sequence[dict], kept: Dict[str, Scope], group_of: Callable[[str], Optional[str]]):
        coordinators = sorted((r for r in rows if r.get("role") == COORDINATOR),
                              key=lambda r: r.get("created_at") or "")
        self.coordinators = [r["session_id"] for r in coordinators]
        self.rows = {r["session_id"]: r for r in coordinators}
        self.age = {sid: n for n, sid in enumerate(self.coordinators)}          # the older first
        self.kept = {sid: kept[sid] if sid in kept else unset(self.rows[sid].get("gatherer"))
                     for sid in self.coordinators}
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
        return self.nearest_first(c for c in self.coordinators if c != agent and self.covers(self.of(c), agent, group,
                                                                                             started_as))

    def above(self, coordinator: str) -> List[str]:
        """The coordinator agents whose scopes include the coordinator agent's (not it), nearest first."""
        mine = self.of(coordinator)
        return self.nearest_first(c for c in self.coordinators if c != coordinator and self.includes(self.of(c), mine))

    def under(self, coordinator: str) -> List[str]:
        """The coordinator agents whose scopes the coordinator agent's includes (not it)."""
        mine = self.of(coordinator)
        return [c for c in self.coordinators if c != coordinator and self.includes(mine, self.of(c))]

    def groups_read(self, coordinator: str, home_groups: Sequence[str]) -> List[str]:
        """The groups a coordinator agent's scope covers whole: every group of the home's (`home_groups`) for `all`."""
        mine = self.of(coordinator)
        return sorted(g for g in home_groups if not alone(g)) if mine.all else sorted(dict.fromkeys(mine.groups))


COORDINATOR_NAME = "Coordinator agent"   # a coordinator agent's name while it has no scope (`names`)


INSTRUCTIONS_FILE = "coordinator.md"     # what the coordinator agent is told (`instructions`), beside this module
INSTRUCTIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), INSTRUCTIONS_FILE)


def _kind(scope: Scope, group: str) -> str:
    """What a coordinator agent's scope is over, for its words alone (`instructions`, its name): "all"; "groups", one
    on its own (it was started so over several groups); "group", one whose scope covers its group whole; else "part"
    (part of its group: the actors the application listed)."""
    if scope.all:
        return "all"
    if alone(group):
        return "groups"
    return "group" if group in scope.groups else "part"


def _described(scope: Scope, group: str, reads: List[str]) -> str:
    """A scope at more length, for a coordinator agent's instructions: 'the scope Figures, in the group paper'."""
    kind, label = _kind(scope, group), scope.label
    if scope.empty():
        return "a scope that holds no one now"
    if kind == "all":
        return "everything: every group of the user's"
    if kind == "groups":
        return f"the scope {label}" + (f", which holds the groups {_and(reads)}" if reads else "")
    if kind == "group":
        return f"the group {label or group}"
    own = label[len(group) + 1:] if label.startswith(group + "/") else label
    return f"the scope {own}, in the group {group}"


def coordinator_name(scope: Scope, group: str, titles: Dict[str, str]) -> str:
    """A coordinator agent's name, after its scope: "Figures coordinator" (its label's last name), "Paper coordinator"
    (over its group whole: the group's title, `titles`'s), "Everything coordinator"."""
    kind = _kind(scope, group)
    if kind == "all":
        base = "Everything"
    elif kind == "group":
        base = str(titles.get(group) or group)
    else:
        base = scope.label.split("/")[-1]
    return f"{base or 'Folder'} coordinator"


def names(rows: Iterable[dict], titles: Dict[str, str]) -> Dict[str, str]:
    """{session id: its name (`coordinator_name`)} of the coordinator agents among `rows` (sessions.py's), one over a
    group named after its title of `titles` ({group: the user's title for it})."""
    coordinators = [r for r in rows if r.get("role") == COORDINATOR]
    if not coordinators:
        return {}
    sc = Scopes(coordinators, kept_scopes.every(), lambda agent: None)
    return {r["session_id"]: coordinator_name(sc.of(r["session_id"]), str(r.get("gatherer") or ""),
                                              titles) for r in coordinators}


def instructions(group: str, channel: Optional[str] = None) -> str:
    """What the coordinator agent of the session `channel` in `gatherer` is told, on every run, besides its harness's
    own instructions: the INSTRUCTIONS file -- the home's own (<home>/agent_layer/gatherer_agent.md: the store's
    own.py), else the platform's -- read anew for each run, so a change to it is what the next run is told. In it, its
    scope: `{over}` (its label, as its messages name it), `{over_long}`, `{reads}` (whose requests it is shown),
    `{across}` (", across the groups in it" over several groups), `{paths}` (how a folder's path starts there, as the
    application names them), `{id}` (its own, `channel`), and `{gatherer}` (the group it runs in)."""
    scope = (kept_scopes.get(channel) if channel else None) or unset(group)
    kind = _kind(scope, group)
    label = scope.label or group
    shown = _home_groups() if scope.all else sorted(dict.fromkeys(scope.groups)) if kind == "groups" else [group]
    paths = {"all": "with the group's name (`paper/Figures`)",
             "groups": "with the group's name (`paper/Figures`)",
             "group": "from the group's top (`Figures/Plots`)",
             "part": "from your scope down (`Plots`, a folder in it)"}[kind]
    fill = {"{over}": "everything" if label == "everything" else json.dumps(label),
            "{over_long}": _described(scope, group, shown),
            "{reads}": ("the group " if len(shown) == 1 else "the groups ") + _and(shown) if shown else "no group",
            "{across}": ", across the groups in it" if kind in ("all", "groups") else "",
            "{paths}": paths, "{id}": channel or "", "{gatherer}": group}
    for path in (own.instructions_file(), INSTRUCTIONS):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        for k, v in fill.items():
            text = text.replace(k, v)
        return text
    raise CoordinationError(f"no instructions for the coordinator agent: {INSTRUCTIONS} is missing")


def _home_groups() -> List[str]:
    """The home's groups, by name (but those on their own): what a scope over everything covers, now."""
    return sorted(g for g in store_groups.group_names() if not alone(g))


def _and(names: Iterable[str]) -> str:
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""
