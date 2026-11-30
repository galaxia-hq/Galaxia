"""The Sidebar's organize calls of the list's folders and groups (the system tier's groups.*, folders.*: apps/organize.py),
and the routes that hand their bodies here (api/home.py's /api/folders, /api/gatherer-folders): answered by the
platform, in the shapes they always had. Each change is made whole (`changing`), the coordinator agents' scopes set
after it (coordinators.py's `follow`), and every open page's list rung (`ring`).

    group_change(agents, body, ring)          {gatherer, to, do, ...}: groups.py's changes (module doc there)
    folder_change(agents, body, ring)         {gatherer, do, ...}: a group's folders (in_groups.py)
    groups_folder_change(agents, body, ring)  {do, ...}: the folders of groups (of_groups.py)

A ValueError is the caller's mistake; a FolderError the list's refusal (`refused`), as AgentAPI's Refused is the
agent layer's."""

from typing import Callable, Optional

from .. import saved, tasks, titles
from . import changing, coordinators, groups, in_groups, kept, of_groups
from .errors import PartlyDone

Ring = Callable[[], None]


def _id(value):
    """A folder's id as the page gives it: a number where it is one (else left as given: refused as no folder)."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return str(value)


def _optional(value):
    return None if value in (None, "") else _id(value)


class _Made:
    """A change of the folders made whole (folders/__init__.py's `changing`), the coordinator agents' scopes set as
    the tree has them after it (coordinators.py's `follow`), still inside it -- then, once it is over, every open page's
    list rung. Also after one the list could not finish (PartlyDone); never after a refusal, which changed nothing."""

    def __init__(self, agents, ring: Ring, follow: bool = True):
        self.agents, self.ring, self.follow = agents, ring, follow
        self.whole = changing()

    def __enter__(self):
        self.whole.__enter__()
        return self

    def __exit__(self, kind, exc, tb):
        made = kind is None or issubclass(kind, PartlyDone)
        try:
            if made and self.follow:
                coordinators.follow(self.agents)
        finally:
            self.whole.__exit__(None, None, None)
            if made:
                self.ring()
        return False


def _scoped_inside(group: str) -> bool:
    """Whether a change of `group`'s own folders can change a scope: a coordinator agent is over one of them (a
    folder's scope its actors, its label its path). Over the group, a folder of groups or everything, a scope is groups
    whole, whatever their folders hold -- the scopes left as they are, and the call as quick as it was."""
    overs = set(kept.overs().values())
    return any(f"folder:{f['id']}" in overs for f in in_groups.of(group)["folders"])


def group_change(agents, body: dict, ring: Ring) -> dict:
    """{gatherer, to, do, channels?, folder?, into?}: actors, or a folder with every actor in it, moved from one group
    to another (groups.py), in the home's one database -> plan: what it would do, for the page to ask first; move: it
    done -> {moved, folders, tasks}. split {gatherer, folder}: the folder made a group of its own -> {split, ...}.
    alone {gatherer, channel}: the actor taken out of every group, on its own -> {alone, ...}. new {name, folder?}: a
    folder made outside every group, made a group (in that folder of groups) -> {made, titles, gatherer_folders}.
    merge_plan / merge {gatherer, to, into?}: the group `gatherer` made a folder of `to` (in its folder `into`) -> what
    it would do; {merged, ...}. place {gatherer, to, into?}: the group (an actor on its own's too) put in `to`'s folder
    `into`, keeping its own group (`to` "": at the list's top) -> {placed, places, gatherer_folders}. own {gatherer,
    folder}: the folder given a group of its own where it is -> {own, ...}. above {gatherer}: a group placed in another's
    folder merged into that group -> {merged, ...}. alone's `here`: the actor stays in its folder, on its own there."""
    g, to, do = str(body.get("gatherer") or ""), str(body.get("to") or ""), str(body.get("do") or "")
    channels = body.get("channels") or []
    if not isinstance(channels, list):
        raise ValueError("which actors? `channels`, a list")
    folder, into = body.get("folder"), body.get("into")
    folder, into = (None if folder in (None, "") else int(folder)), (None if into in (None, "") else int(into))
    names = titles.stored()
    if do == "plan":
        return groups.plan(agents, g, to, [str(c) for c in channels], folder)
    if do == "merge_plan":
        return groups.merge_plan(agents, g, to, into, names)
    if do not in ("new", "merge", "alone", "place", "own", "above", "split", "move"):
        raise ValueError("do what? plan, move, split, alone, new, merge_plan, merge, place, own or above")
    if do in ("own", "split") and folder is None:
        raise ValueError("which folder?")
    with _Made(agents, ring):
        if do == "new":
            made = groups.make(agents, str(body.get("name") or ""), folder)
            return {"made": made, "titles": titles.stored(), "gatherer_folders": of_groups.stored()}
        if do == "merge":
            merged = groups.merge(agents, g, to, into, names)
            return {"merged": merged, "folders": in_groups.stored(), "tasks": tasks.stored()}
        if do == "alone":
            alone = groups.alone(agents, g, str(body.get("channel") or ""), bool(body.get("here")))
            return {"alone": alone, "folders": in_groups.stored(), "tasks": tasks.stored(),
                    "places": groups.places(agents)}
        if do == "place":
            placed = groups.place(agents, g, to, into)
            return {"placed": placed, "places": groups.places(agents), "gatherer_folders": of_groups.stored()}
        if do == "own":
            made = groups.own(agents, g, folder)
            return {"own": made, "folders": in_groups.stored(), "tasks": tasks.stored(),
                    "titles": titles.stored(), "places": groups.places(agents)}
        if do == "above":
            merged = groups.above(agents, g, names)
            return {"merged": merged, "folders": in_groups.stored(), "tasks": tasks.stored(),
                    "places": groups.places(agents)}
        if do == "split":
            split = groups.split(agents, g, folder)
            return {"split": split, "folders": in_groups.stored(), "tasks": tasks.stored(),
                    "titles": titles.stored()}
        moved = groups.move(agents, g, to, [str(c) for c in channels], folder, into)
        return {"moved": moved, "folders": in_groups.stored(), "tasks": tasks.stored()}


def folder_change(agents, body: dict, ring: Ring) -> dict:
    """{gatherer, do, ...}: the gatherer's folders changed (in_groups.py) -> {folders: every gatherer's, made?}.

    new {name, parent?} (made: its id), rename {id, to}, move {id, parent?} (a folder put in another; none: at the
    top), delete {id} (what was in it moved up), file {channels, folder?} (actors put in a folder; none: at the top),
    close {id} (every actor in it closed, its bookmark off, its terminals ended, then it marked closed, with the
    folders in it: `left`, the actors in it left open, and `saved`, every one saved after), reopen {id}."""
    g, do = str(body.get("gatherer") or ""), str(body.get("do") or "")
    parent = _optional(body.get("parent"))
    if do not in ("new", "rename", "move", "delete", "close", "reopen", "file"):
        raise ValueError("do what? One of new, rename, move, delete, file, close, reopen")
    if do == "file" and not isinstance(body.get("channels"), list):
        raise ValueError("which actors? `channels`, a list")
    made, closing = None, {}
    placing = any(str(c).startswith(kept.PLACED) for c in body.get("channels") or [])   # (a group moved: groups')
    with _Made(agents, ring, follow=placing or _scoped_inside(g)):
        if do == "new":
            made = in_groups.make(g, str(body.get("name") or ""), parent)
        elif do == "rename":
            in_groups.rename(g, _id(body.get("id")), str(body.get("to") or ""))
        elif do == "move":
            in_groups.move(g, _id(body.get("id")), parent)
        elif do == "delete":
            in_groups.delete(g, _id(body.get("id")))
        elif do == "close":                      # its actors as they are now: the home read afresh
            left = in_groups.close(g, _id(body.get("id")), agents, agents.home_agents(), saved, kept.overs())
            closing = {"left": left, "saved": saved.stored()}
        elif do == "reopen":
            in_groups.reopen(g, _id(body.get("id")))
        else:
            target = _optional(body.get("folder"))
            in_groups.file(g, [str(c) for c in body["channels"]], target)
    return {"folders": in_groups.stored(), **({"made": made} if made is not None else {}), **closing}


def groups_folder_change(agents, body: dict, ring: Ring) -> dict:
    """{do, ...}: the folders gatherers are kept in changed (of_groups.py) -> {gatherer_folders: all, made?}.

    new {name, parent?} (made: its id), rename {id, to}, move {id, parent?} (a folder put in another; none: at the
    top), delete {id} (what was in it moved up), file {gatherers, folder?} (gatherers put in a folder; none: at the top),
    each out of another group's folder it was placed in."""
    do, parent = str(body.get("do") or ""), _optional(body.get("parent"))
    if do not in ("new", "rename", "move", "delete", "file"):
        raise ValueError("do what? One of new, rename, move, delete, file")
    names = body.get("gatherers")
    if do == "file" and not isinstance(names, list):
        raise ValueError("which gatherers? `gatherers`, a list")
    made: Optional[int] = None
    with _Made(agents, ring):
        if do == "new":
            made = of_groups.make(str(body.get("name") or ""), parent)
        elif do == "rename":
            of_groups.rename(_id(body.get("id")), str(body.get("to") or ""))
        elif do == "move":
            of_groups.move(_id(body.get("id")), parent)
        elif do == "delete":
            of_groups.delete(_id(body.get("id")))
        else:
            of_groups.file([str(n) for n in names], _optional(body.get("folder")))
            for name in names:                   # out of a group's folder too: at the list's top level,
                if str(name) in groups.places(agents):   # or in that folder
                    groups.place(agents, str(name), None)
    return {"gatherer_folders": of_groups.stored(), **({"made": made} if made is not None else {})}
