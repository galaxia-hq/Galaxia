"""The list's tree, and the part of it each COORDINATOR AGENT is over (the design "Coordinator agents over folders"):
the platform's own (DESIGN.md, "Folders out"). The agent layer knows none of it: it is given each coordinator agent's
SCOPE (`scope`), made of the part it is over, and orders those by inclusion alone.

The list is one tree: everything (ALL) -> the folders of groups (of_groups.py) -> the groups -> the folders in a group
(in_groups.py) -> the actors. A group placed in another group's folder (groups.py's `place`) is in the tree there,
under that folder: a coordinator agent over the folder, or above it, is over its actors too -- it reaches them by
messages, and reads only its own group's work, as before. A coordinator agent is over one NODE of it, and so over
every actor under that node:

    "all"              everything: every group of the home
    "groups:<id>"      a folder of groups (of_groups.py's id), and the groups in it, at any depth
    "group:<name>"     a group, the coordinator agent every group could have before
    "folder:<id>"      a folder in a group (in_groups.py's id: one of the whole home), and the folders in it

A coordinator agent's node is the platform's record of it (kept.py's `overs`); none, its group's. There is none until
the user starts one (coordinators.py's `start`), and a node has one at most. An actor on its own (a group of one,
`self:<channel>`) is under no node: no coordinator agent is over it.

A node's SCOPE (`scope`): everything -- `all`; a folder of groups -- the groups under it (`reads`); a group -- it, and
the groups placed in its folders; a folder in a group -- the actors filed in it and in the folders in it, and the
groups placed there. Each lists, besides, the coordinator agents over the nodes under it that none of its groups holds,
and its own coordinator agent where none of them holds it: so a scope includes the scopes of the nodes under it, and
two nodes' never come out equal -- the smaller the nearer, as the tree's deeper is. Its label is the node's (`label`).

A coordinator agent over a group, or a folder in one, is a member of that group, private as before (the agent layer's
role record): it is shown the group's work. One above groups -- over a folder of groups, or everything -- is in a group
of its own, `self:<channel>`, like an actor on its own, and reads the groups its scope covers: the policy shows it
their work, and none of them its."""

from typing import Dict, Iterable, List, Optional, Sequence

from galaxia.agents.protocols.agent_api import Scope

from . import in_groups, of_groups

ALL = "all"
GROUPS = "groups:"
GROUP = "group:"
FOLDER = "folder:"
ALONE = "self:"


def group_node(name: str) -> str:
    return GROUP + name


def kind(node: Optional[str]) -> Optional[str]:
    """"all", "groups", "group" or "folder"; None for no node."""
    node = str(node or "")
    if node == ALL:
        return ALL
    for prefix in (GROUPS, GROUP, FOLDER):
        if node.startswith(prefix) and len(node) > len(prefix):
            return prefix[:-1]
    return None


def above_groups(node: Optional[str]) -> bool:
    """Whether a coordinator agent over `node` is over several groups: everything, or a folder of groups."""
    return kind(node) in (ALL, "groups")


def node_of(row: dict, overs: Dict[str, str]) -> str:
    """The node of a coordinator agent's session (a row of AgentAPI's `sessions`): the platform's record of it
    (`overs`, kept.py's), else its group's."""
    return str(overs.get(row.get("session_id") or "") or "") or group_node(str(row.get("gatherer") or ""))


def parse(text: str) -> str:
    """A node as the page or the API names it, checked: a ValueError for none."""
    text = str(text or "").strip()
    if kind(text) is None:
        raise ValueError(f"which folder? {text!r} names none")
    if kind(text) in ("groups", "folder"):
        try:
            int(text.split(":", 1)[1])
        except ValueError:
            raise ValueError(f"which folder? {text!r} names none") from None
    return text


class Tree:
    """The list's tree, read once (the groups, their folders, the folders of groups): what a question about places asks
    of it. `groups`: the home's groups (AgentAPI's `group_names`). `titles`: the user's titles for groups, {group:
    title} (titles.py), where a name is asked for (`title`); none, each group by its name."""

    def __init__(self, groups: Sequence[str], titles: Optional[Dict[str, str]] = None):
        self.groups = [g for g in groups if not str(g).startswith(ALONE)]
        self.gf = of_groups.stored()
        self.trees: Dict[str, dict] = {}
        self.titles = dict(titles or {})
        self.places = in_groups.places()                # groups inside another group's folder
        self._folder_group: Optional[Dict[int, str]] = None

    def folders_of(self, group: str) -> dict:
        if group not in self.trees:
            self.trees[group] = in_groups.of(group)
        return self.trees[group]

    def group_of_folder(self, fid: int) -> Optional[str]:
        """The group the folder `fid` is in; None: none has it."""
        if self._folder_group is None:
            stored = in_groups.stored()
            self.trees.update({g: t for g, t in stored.items() if g not in self.trees})
            self._folder_group = {f["id"]: g for g, t in stored.items() for f in t.get("folders") or []}
        return self._folder_group.get(int(fid))

    # ---- paths

    def _gf_chain(self, fid: Optional[int]) -> List[str]:
        by = {f["id"]: f for f in self.gf.get("folders") or []}
        out, seen = [], set()
        while fid in by and fid not in seen:
            seen.add(fid)
            out.append(f"{GROUPS}{fid}")
            fid = by[fid]["parent"]
        return list(reversed(out))

    def _folder_chain(self, group: str, fid: Optional[int]) -> List[str]:
        by = {f["id"]: f for f in self.folders_of(group).get("folders") or []}
        out, seen = [], set()
        while fid in by and fid not in seen:
            seen.add(fid)
            out.append(f"{FOLDER}{fid}")
            fid = by[fid]["parent"]
        return list(reversed(out))

    def group_path(self, group: str, _seen: frozenset = frozenset()) -> Optional[List[str]]:
        """The path to the group `group`: everything, its folders of groups, it -- or, placed in another group's folder,
        the path to that folder, then it; None for no group of the home's."""
        if group not in self.groups:
            return None
        p = self.places.get(group)
        if p and p["in"] in self.groups and p["in"] != group and p["in"] not in _seen:   # (never inside itself)
            outer = self.group_path(p["in"], _seen | {group})
            if outer is not None:
                return outer + self._folder_chain(p["in"], p["folder"]) + [group_node(group)]
        return [ALL, *self._gf_chain((self.gf.get("filed") or {}).get(group)), group_node(group)]

    def path(self, node: Optional[str]) -> Optional[List[str]]:
        """The path from everything down to `node`, itself last; None for a node that is not there (a folder deleted)."""
        k = kind(node)
        if k == ALL:
            return [ALL]
        if k == "groups":
            fid = int(str(node).split(":", 1)[1])
            if not any(f["id"] == fid for f in self.gf.get("folders") or []):
                return None
            return [ALL, *self._gf_chain(fid)]
        if k == "group":
            return self.group_path(str(node)[len(GROUP):])
        if k == "folder":
            fid = int(str(node).split(":", 1)[1])
            g = self.group_of_folder(fid)
            top = self.group_path(g) if g else None
            return None if top is None else top + self._folder_chain(g, fid)
        return None

    def place(self, group: str, channel: str, started_as: Optional[str] = None) -> List[str]:
        """The actor `channel` of `group`'s place: the path to the folder it is filed in (by its own id, or the one it was
        started under), else to its group; [] for one under no node (on its own, or of no group of the home's)."""
        top = self.group_path(group)
        if top is None:
            return []
        filed = self.folders_of(group).get("filed") or {}
        fid = filed.get(channel, filed.get(started_as) if started_as else None)
        return top + self._folder_chain(group, fid) if fid is not None else top

    def group_of(self, node: str) -> Optional[str]:
        """The group a node over a group or a folder in one is in; None above groups, or for no such node."""
        k = kind(node)
        if k == "group":
            return str(node)[len(GROUP):] if str(node)[len(GROUP):] in self.groups else None
        if k == "folder":
            return self.group_of_folder(int(str(node).split(":", 1)[1]))
        return None

    def folder_id(self, node: str) -> Optional[int]:
        return int(str(node).split(":", 1)[1]) if kind(node) == "folder" else None

    def under(self, node: str, place: Sequence[str]) -> bool:
        """Whether a place (`place`'s) is under `node`, at any depth, the node itself counted."""
        return bool(place) and node in place

    def inside(self, node: str) -> List[str]:
        """The groups under `node` -- placed in a folder under it, or in a group placed there -- but its own group."""
        own = self.group_of(node)
        return sorted(g for g in self.groups if g != own and node in (self.group_path(g) or [])[:-1])

    def reads(self, node: str) -> List[str]:
        """The groups under a node above groups (everything, a folder of groups): what its coordinator agent reads."""
        if not above_groups(node):
            return []
        return sorted(g for g in self.groups if node in (self.group_path(g) or []))

    # ---- scopes

    def scope(self, node: str, crews: Dict[str, str], member: Dict[str, str], mine: Optional[str] = None) -> Scope:
        """The scope of the coordinator agent `mine` over `node` (module doc): `crews`, {agent: its node} of every
        coordinator agent; `member`, {agent: its group}. A node no longer there (its folder deleted): none -- over no one."""
        path = self.path(node)
        if path is None:
            return Scope()
        label = self.label(node)
        k = kind(node)
        if k == ALL:
            return Scope(all=True, label=label)
        if k == "groups":
            groups = self.reads(node)
        elif k == "group":
            groups = [str(node)[len(GROUP):], *self.inside(node)]
        else:
            groups = self.inside(node)
        held = set(groups)
        agents: List[str] = []
        if k == "folder":
            g = self.group_of(node) or ""
            tree, fid = self.folders_of(g), self.folder_id(node)
            ids = {fid}
            while True:
                more = {f["id"] for f in tree.get("folders") or [] if f.get("parent") in ids} - ids
                if not more:
                    break
                ids |= more
            agents += sorted(c for c, f in (tree.get("filed") or {}).items() if f in ids)
        for c, n in sorted(crews.items()):           # the coordinator agents over the nodes under it, and its own
            if (c == mine or (n != node and node in (self.path(n) or []))) and member.get(c) not in held:
                agents.append(c)
        return Scope(groups=groups, agents=list(dict.fromkeys(agents)), label=label)

    # ---- names

    def title(self, group: str) -> str:
        return str(self.titles.get(group) or group)

    def label(self, node: Optional[str]) -> str:
        """A node as the agents and the page name it: "everything"; a folder of groups' path (`Research`); a group's
        name; a folder's, after its group's (`paper/Figures`); "" for a node that is not there."""
        k = kind(node)
        if k == ALL:
            return "everything"
        if k == "groups":
            by = {f["id"]: f for f in self.gf.get("folders") or []}
            names = [by[int(n.split(":", 1)[1])]["name"] for n in (self.path(node) or [])[1:]
                     if int(n.split(":", 1)[1]) in by]
            return "/".join(names)
        if k == "group":
            return str(node)[len(GROUP):]
        if k == "folder":
            g = self.group_of(str(node))
            p = in_groups.path(self.folders_of(g), self.folder_id(str(node))) if g else None
            return f"{g}/{p}" if g and p else ""
        return ""


def _and(names: Iterable[str]) -> str:
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def common(places: Iterable[Sequence[str]]) -> List[str]:
    """The path to the deepest node every place is under (their least common ancestor); [] when one is under none."""
    places = [list(p) for p in places]
    if not places or any(not p for p in places):
        return []
    out = []
    for nodes in zip(*places):
        if any(n != nodes[0] for n in nodes):
            break
        out.append(nodes[0])
    return out
