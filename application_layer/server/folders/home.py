"""The folders' part of the home the page reads (DESIGN.md, "Folders out": one join, in the one path the page and the
apps both read -- views/home.py's `assembled`): the agent layer's home with the list's folders folded in, as the home
had them when the agent layer kept them --

    folders            every group's folders and what is filed in them (in_groups.py's `stored`)
    gatherer_folders   the folders of groups (of_groups.py's `stored`)
    places             each group placed in another's folder (in_groups.py's `places`)
    over               on each coordinator agent, and on its session, the node it is over (kept.py's `overs`; none:
                       its group's) -- every session's own `over`, None but a coordinator agent's
    changed            a group's: the later of the agent layer's and of when its folders, or what is filed in them, last
                       changed (kept.py's `changed`)
"""

from typing import Any, Dict

from . import in_groups, kept, of_groups


def join(home: Dict[str, Any]) -> Dict[str, Any]:
    """The agent layer's home (AgentAPI's `home_agents`) with the list's folders folded in (module doc): a new dict, the
    agent layer's own left as it was."""
    with kept.one_read():
        return _joined(home)


def _joined(home: Dict[str, Any]) -> Dict[str, Any]:
    overs, changed = kept.overs(), kept.changed()
    groups = []
    for g in home.get("gatherers") or []:
        agents, joined = [], False
        for a in g.get("agents") or []:
            s = a.get("session")
            if s is not None:
                a, joined = {**a, "session": {**s, "over": overs.get(s.get("session_id") or "")}}, True
            if a.get("role") and overs.get(a.get("channel") or ""):
                a, joined = {**a, "over": overs[a["channel"]]}, True
            agents.append(a)
        if joined:
            g = {**g, "agents": agents}
        if g.get("name") in changed:
            g = {**g, "changed": max(g.get("changed") or 0.0, changed[g["name"]])}
        groups.append(g)                             # (a group with nothing of the list's: as it was)
    return {**home, "gatherers": groups, "folders": in_groups.stored(), "gatherer_folders": of_groups.stored(),
            "places": in_groups.places()}
