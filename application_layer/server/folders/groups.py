"""Changes of groups as the list makes them, its folders going with them (DESIGN.md, "Folders out"): the agents move
through AgentAPI (`move`, `merge_groups`, `split_group`: who shares context with whom, the agent layer's), and the
platform files them where the list has them after, in its folders (kept.py: the records of the home's one database).

    plan(agents, gatherer, to, channels, folder)   what a move would do, for the page to ask first: AgentAPI's
                                            `move_plan` of the actors named and every one in the folder and the folders
                                            in it -- the coordinator agents over those folders too
    move(agents, gatherer, to, channels, folder, into)   it done: AgentAPI's `move`; then each actor moved filed in
                                            `to`'s folder `into` (none: its top), or in the one it was in, inside the
                                            folder moved -- and the folder and each folder in it `to`'s now, the groups
                                            placed in them with them (`_carried`)
    split(agents, gatherer, folder)         a folder dragged outside every group: made a group of its own, named after
                                            it (AgentAPI's `split_group`), what was in it at its top, the folder gone
    own(agents, gatherer, folder)           the folder given a group of its own where it is: `split`, with its group's
                                            settings, then the new group placed where the folder was
    make(agents, title, under)              a folder made outside every group, made a group (AgentAPI's `make_group`),
                                            in the folder of groups `under`
    merge_plan / merge(agents, gatherer, to, into)   the group made a folder of `to`, named after it, in `to`'s folder
                                            `into`: AgentAPI's `merge_groups`, then the new folder made, the group's
                                            folders under it, its actors in them as they were (the rest in it), the
                                            coordinator agent over the group over the new folder
    above(agents, gatherer)                 a group placed in another's folder back in that group: `merge`d there
    alone(agents, gatherer, channel, here)  an actor taken out of every group (AgentAPI's `split_group` of one), its
                                            group of one placed in its folder (`here`), else at the list's top
    place(agents, gatherer, to, into)       a group -- an actor on its own's too -- put in group `to`'s folder `into`,
                                            keeping its own group (`to` "": back at the list's top): its `filed` record
    places(agents)                          where each group placed in another is, of those listed

Each is made whole (folders/__init__.py's `changing`), and the coordinator agents' scopes set after it
(coordinators.py's `follow`). A refusal of the list's (no such folder, a name taken) is a FolderError, raised before
anything changes; one of the agent layer's is AgentAPI's Refused, raised as it gives it."""

from typing import Dict, Iterable, List, Optional

from galaxia.agents.api import COORDINATOR

from . import in_groups, kept, of_groups
from .errors import FolderError, PartlyDone

APP, PLACED = kept.APP, kept.PLACED
ALONE = "self:"


def is_alone(group: str) -> bool:
    return str(group or "").startswith(ALONE)


def _under(tree: dict, fid: int) -> List[int]:
    """The folder and every folder in it, by id."""
    out, todo = [], [int(fid)]
    while todo:
        f = todo.pop()
        out.append(f)
        todo += [x["id"] for x in tree["folders"] if x.get("parent") == f]
    return out


def _crews(agents, gatherer: str, fids: Iterable[int], rows: Optional[List[dict]] = None) -> List[str]:
    """The coordinator agents of `gatherer` over the folders `fids` (kept.py's `overs`), by their sessions' ids."""
    want = {f"folder:{int(f)}" for f in fids}
    overs = kept.overs()
    rows = agents.sessions() if rows is None else rows
    return sorted(r["session_id"] for r in rows
                  if r.get("role") == COORDINATOR and r.get("gatherer") == gatherer and overs.get(r["session_id"]) in want)


def _alone_names() -> List[str]:
    """The groups of one of the actors on their own, by the records."""
    return sorted({g for g, _ in kept.records().placed.values() if is_alone(g)})


def _check(agents, gatherer: str, to: str) -> None:
    if not kept.merged():
        raise FolderError("run `ag home merge` first to move between groups")
    if to == gatherer:
        raise FolderError(f"already in {to}")
    if to not in agents.group_names():
        raise FolderError(f"no group {to!r}")


def _items(agents, gatherer: str, channels: Iterable[str], folder: Optional[int]) -> List[str]:
    """What a move names: the actors given, and -- `folder` -- every actor and app filed in it or a folder in it, and
    the coordinator agents over those folders. FolderError for no such folder."""
    out = {str(c) for c in channels}
    if folder is not None:
        tree = in_groups.of(gatherer)
        if not any(f["id"] == int(folder) for f in tree["folders"]):
            raise FolderError(f"{gatherer} has no folder {folder}")
        inside = set(_under(tree, int(folder)))
        out |= {c for c, f in tree["filed"].items() if f in inside} | set(_crews(agents, gatherer, inside))
    return sorted(out)


def _placed(group: str, to: str, folder: Optional[int]) -> dict:
    """The `filed` record of the group `group` placed in group `to`'s folder `folder` ("": at the list's top)."""
    return kept.filed_event(to or "", PLACED + group, folder if to else None)


def _carried(gatherer: str, to: str, where: Dict[Optional[int], Optional[int]]) -> List[dict]:
    """The records of the groups placed in `gatherer`'s folders `where` names (None: its top), placed in `to`'s folder
    `where` maps each to, as the folders they are in move there."""
    return [_placed(g, to, where[p["folder"]]) for g, p in in_groups.places().items()
            if p["in"] == gatherer and p["folder"] in where and g != to]


def _inside(group: str, outer: str) -> bool:
    """Whether `group` is `outer`, or placed in it, or in a group placed in it, ..."""
    placed, seen = in_groups.places(), set()
    while group and group not in seen:
        if group == outer:
            return True
        seen.add(group)
        group = (placed.get(group) or {}).get("in") or ""
    return False


def places(agents) -> Dict[str, dict]:
    """{group: {in, folder}}: each group placed in another group's folder (in_groups.py's `places`), of those listed."""
    there = set(agents.group_names()) | set(_alone_names())
    return {g: p for g, p in in_groups.places().items() if g in there and p["in"] in there}


def place(agents, gatherer: str, to: Optional[str], into: Optional[int] = None) -> dict:
    """The group `gatherer` -- an actor on its own's too -- put in group `to`'s folder `into` (None: its top), keeping
    its own group: a group inside that folder, as the list shows it, its actors sharing with each other, no one around
    them. `to` "" or None: back at the list's top. Nothing anyone shares changes: only its `filed` record. A group
    placed so leaves the folder of groups it was in (of_groups.py). -> {group, in, folder}. FolderError: not on the
    home's one database, no such group or folder, `to` an actor on its own, or `to` inside it."""
    if not kept.merged():
        raise FolderError("run `ag home merge` first to put a group inside another group's folder")
    names = agents.group_names()
    if gatherer not in set(names) | set(_alone_names()):
        raise FolderError(f"no group {gatherer!r}")
    to = str(to or "")
    if to:
        if is_alone(to) or to not in names:
            raise FolderError(f"no group {to!r} to put it in")
        if _inside(to, gatherer):
            raise FolderError("a group can't go inside itself or a group inside it")
        if into is not None and not any(f["id"] == int(into) for f in in_groups.of(to)["folders"]):
            raise FolderError(f"{to} has no folder {into}")
    try:
        kept.put(agents.runs_under(gatherer), [_placed(gatherer, to, into)])
    except FolderError as exc:
        raise FolderError(str(exc).replace("couldn't save the change", "couldn't make the change")) from None
    if to and not is_alone(gatherer) and gatherer in of_groups.stored()["filed"]:
        of_groups.file([gatherer], None)
    return {"group": gatherer, "in": to or None, "folder": into if to else None}


def plan(agents, gatherer: str, to: str, channels: Iterable[str] = (), folder: Optional[int] = None) -> dict:
    """{actors, from, to, folder, before: {group: actors}, after: {group: actors}, apps} -- what `move` would do,
    nothing done."""
    _check(agents, gatherer, to)
    got = agents.move_plan(_items(agents, gatherer, channels, folder), to, source=gatherer)
    return {"actors": got["actors"], "from": got["from"], "to": got["to"], "folder": folder,
            **{k: v for k, v in got.items() if k not in ("actors", "from", "to")}}


def move(agents, gatherer: str, to: str, channels: Iterable[str] = (), folder: Optional[int] = None,
         into: Optional[int] = None, dissolve: bool = False) -> dict:
    """The move done (module doc): {actors, apps, joined, from, to}. FolderError: no such group or folder, or a folder
    of that name in the place it would go -- nothing then changed. `dissolve`: the folder itself gone, what was in it at
    `into` instead (`split`'s)."""
    _check(agents, gatherer, to)
    items = _items(agents, gatherer, channels, folder)
    target = in_groups.of(to)
    if into is not None and not any(f["id"] == int(into) for f in target["folders"]):
        raise FolderError(f"{to} has no folder {into}")
    if folder is not None and not dissolve:
        name = next(f["name"] for f in in_groups.of(gatherer)["folders"] if f["id"] == int(folder))
        if any(f.get("parent") == into and f["name"].lower() == name.lower() for f in target["folders"]):
            raise FolderError(f'{to} already has a folder named "{name}" there')
    tree = in_groups.of(gatherer)                     # where each was: before the agent layer's records move it
    moved = agents.move(items, to, source=gatherer)
    _files(agents, gatherer, to, moved, tree, folder, into, dissolve)
    return moved


def _files(agents, gatherer: str, to: str, moved: dict, tree: dict, folder: Optional[int], into: Optional[int],
           dissolve: bool) -> None:
    """What `move` moved filed where the list has it (module doc), in one write: each actor at `into`, or where it was
    inside the folder moved (`tree`: `gatherer`'s before the move); the folder and those in it `to`'s; the groups placed
    in them carried along."""
    under = _under(tree, int(folder)) if folder is not None and any(f["id"] == int(folder) for f in tree["folders"]) \
        else []
    gone = int(folder) if dissolve and folder is not None else None
    crews = set(_crews(agents, to, under)) if under else set()
    actors = [c for c in moved.get("actors") or []]
    apps = [APP + i for i in moved.get("apps") or []]
    there = {c: None if c in crews                    # in a folder moved: still in it; a coordinator agent in none
             else tree["filed"][c] if tree["filed"].get(c) in under and tree["filed"][c] != gone
             else into for c in actors + apps}
    events = [kept.group_event(to, c, there[c]) for c in actors if there[c] is not None]
    events += [kept.filed_event(to, c, there[c]) for c in apps]                       # an app's place
    events += _carried(gatherer, to, {f: (into if f == gone else f) for f in under})
    if is_alone(gatherer):                            # back in a group: its group of one placed nowhere
        events.append(_placed(gatherer, "", None))
    records = kept.records().folders
    for fid in under:                                 # the folder at `into`, those in it where they were
        f = records.get(fid)
        if f is None:
            continue
        if fid == gone:
            events.append(kept.folder_event(fid, None))
            continue
        parent = into if fid == int(folder) or f["parent"] == gone else f["parent"]
        events.append(kept.folder_event(fid, (to, parent, f["name"], f["at"], f["closed"])))
    try:
        kept.put(to, events)
    except FolderError as exc:
        raise PartlyDone(f"{exc}: the actors moved, but not into their folders") from None
    if gone is not None:                              # its folder made a group: the coordinator agent over it,
        kept.set_over(_crews(agents, to, [gone]), None)    # the group's


def split(agents, gatherer: str, folder: int, settings: bool = False) -> dict:
    """The folder `folder` of `gatherer` made a group of its own (module doc): a new group named after it -- its exact
    name its title, where ag takes another -- and what was in it, actors and folders, at the new group's top; the folder
    itself gone. `settings`: the new group given `gatherer`'s. -> {group, actors, apps, from}. FolderError: no such
    folder; Refused: a group's only one of an app in it, or the move not taken."""
    if not kept.merged():
        raise FolderError("run `ag home merge` first to make a group from a folder")
    f = next((x for x in in_groups.of(gatherer)["folders"] if x["id"] == int(folder)), None)
    if f is None:
        raise FolderError(f"{gatherer} has no folder {folder}")
    items = _items(agents, gatherer, (), folder)
    tree = in_groups.of(gatherer)
    made = agents.split_group(gatherer, items, f["name"], settings=settings)
    _files(agents, gatherer, made["group"], made, tree, folder, None, True)
    return {"group": made["group"], "actors": made["actors"], "apps": made["apps"], "from": gatherer}


def make(agents, title: str, under: Optional[int] = None) -> dict:
    """A folder made outside every group -- at the list's top, or in a folder of groups `under` (of_groups.py) -- made
    a group of its own (the list's folder button): named after `title` (AgentAPI's `make_group`, `as_title`), and put
    in `under`. -> {group, title}. FolderError: no name, one with "/", no such folder of groups."""
    title = in_groups.folder_name(title)
    if under is not None and not any(f["id"] == int(under) for f in of_groups.stored()["folders"]):
        raise FolderError(f"no folder of groups {under}")
    made = agents.make_group(title, as_title=True)
    if under is not None:
        of_groups.file([made["group"]], int(under))
    return made


def _merging(agents, gatherer: str, to: str, into: Optional[int], titles: Dict[str, str]) -> str:
    """The name of the folder `merge` of `gatherer` into `to`, at `to`'s folder `into`, makes: the group's title, one
    no folder beside it has. FolderError: not a merge (`merge`)."""
    _check(agents, gatherer, to)
    if is_alone(gatherer) or is_alone(to):
        raise FolderError("an actor on its own can only join a group by moving into it")
    target = in_groups.of(to)
    if into is not None and not any(f["id"] == int(into) for f in target["folders"]):
        raise FolderError(f"{to} has no folder {into}")
    base = in_groups.folder_name((titles.get(gatherer) or gatherer).replace("/", "-"))
    beside = {f["name"].lower() for f in target["folders"] if f.get("parent") == into}
    name, n = base, 1
    while name.lower() in beside:
        n += 1
        name = f"{base} {n}"
    return name


def merge_plan(agents, gatherer: str, to: str, into: Optional[int], titles: Dict[str, str]) -> dict:
    """What `merge` would do, nothing done, for the page to ask first: {from, to, into, folder: the name it would
    have, actors: how many move, before: {group: actors}, apps: [{id, app, title, joins?}]}."""
    name = _merging(agents, gatherer, to, into, titles)
    got = agents.merge_plan(gatherer, to)
    return {"from": got["from"], "to": got["to"], "into": into, "folder": name,
            **{k: v for k, v in got.items() if k not in ("from", "to")}}


def merge(agents, gatherer: str, to: str, into: Optional[int], titles: Dict[str, str]) -> dict:
    """The group `gatherer` dropped into the group `to`: made a folder of it, named after it, in `to`'s folder `into`
    (None: its top) -- as a folder dropped outside every group is made a group (`split`). Its agents and everything of
    theirs move through AgentAPI (`merge_groups`); then, in one write, the new folder, the group's folders under it,
    each actor where it was in them (else in the new folder; a coordinator agent in none), its apps the same, the groups
    placed in it where they were, and it placed nowhere; the coordinator agent over the group itself over the new folder;
    its place among the folders of groups dropped. -> {group: `to`, folder: the new folder's id, name, actors, apps,
    joined, from}. FolderError: not on the home's one database, no such group or folder, the same group, an actor on its
    own on either side -- nothing then changed."""
    name = _merging(agents, gatherer, to, into, titles)
    tree = in_groups.of(gatherer)
    rows = agents.sessions()
    overs = kept.overs()
    crews = {r["session_id"] for r in rows if r.get("role") == COORDINATOR and r.get("gatherer") == gatherer}
    over_group = sorted(c for c in crews if not overs.get(c))
    placed_before = gatherer in in_groups.places()
    merged = agents.merge_groups(gatherer, to)
    records = kept.records()
    fid = max([records.top, *records.folders]) + 1
    mine = {f["id"] for f in tree["folders"]}

    def where(item: str) -> Optional[int]:            # in a folder of the group: still in it; else in the new one
        if item in crews:
            return None                               # (a coordinator agent is in none: it is over one, or the group)
        f = tree["filed"].get(item)
        return f if f in mine else fid

    events = [kept.folder_event(fid, (to, into, name, in_groups._now(), None))]
    events += [kept.group_event(to, c, where(c)) for c in merged["actors"] if where(c) is not None]
    for f in tree["folders"]:                         # its folders: under the new one, those in them where they were
        k = records.folders.get(f["id"])
        if k is None:
            continue
        events.append(kept.folder_event(f["id"], (to, fid if k["parent"] is None else k["parent"], k["name"],
                                                  k["at"], k["closed"])))
    events += [kept.filed_event(to, APP + i, where(APP + i)) for i in merged["apps"]]
    events += _carried(gatherer, to, {None: fid, **{f: f for f in mine}})   # groups placed in it: where they were
    if placed_before:                                 # it, placed in a group's folder: a folder there now, nowhere else
        events.append(_placed(gatherer, "", None))
    try:
        kept.put(to, events)
    except FolderError as exc:
        raise PartlyDone(f"{exc}: the group merged, but its folder was not made") from None
    kept.set_over(over_group, f"folder:{fid}")
    kept.merged_away(gatherer)
    return {"group": merged["group"], "folder": fid, "name": name, "actors": merged["actors"], "apps": merged["apps"],
            "joined": merged["joined"], "from": gatherer}


def own(agents, gatherer: str, folder: int) -> dict:
    """The folder `folder` of `gatherer` given a group of its own, where it is (the list's folder menu, `galaxia groups
    folder ... own`): `split` -- a new group named after it, its actors and folders in it, the rest of their tasks
    with them, `gatherer`'s settings -- then that group placed where the folder was (`place`). -> split's, with {in,
    folder}: where it is. FolderError: as `split`'s."""
    f = next((x for x in in_groups.of(gatherer)["folders"] if x["id"] == int(folder)), None) if kept.merged() else None
    parent = f["parent"] if f else None
    made = split(agents, gatherer, folder, settings=True)
    place(agents, made["group"], gatherer, parent)
    return {**made, "in": gatherer, "folder": parent}


def above(agents, gatherer: str, titles: Dict[str, str]) -> dict:
    """The group `gatherer`, placed in a folder of another group, made part of that group again (its folder's menu,
    `galaxia groups folder ... parent`): merged into it (`merge`), a folder of it where it was. -> merge's. FolderError:
    placed nowhere, an actor on its own (it joins by a move), or as `merge`'s."""
    p = places(agents).get(gatherer)
    if is_alone(gatherer):
        raise FolderError("move an actor on its own into its folder's group instead")
    if p is None:
        raise FolderError(f"{titles.get(gatherer) or gatherer} isn't in another group's folder, so there is no group "
                          "above it")
    return merge(agents, gatherer, p["in"], p["folder"], titles)


def alone(agents, gatherer: str, channel: str, here: bool = False) -> dict:
    """The actor `channel` of `gatherer` taken out of every group (AgentAPI's `split_group` of one), and, in one write
    after, the apps that went with it at its group of one's top, and that group placed -- `here`: in its folder of
    `gatherer`, on its own there -- else at the list's top. -> {group, actors, apps, from, in, folder}."""
    channel = str(channel or "").strip()
    spot = in_groups.of(gatherer)["filed"].get(channel) if here else None
    made = agents.split_group(gatherer, [channel], None)
    to = made["group"]
    try:
        kept.put(gatherer, [*(kept.filed_event(to, APP + i, None) for i in made["apps"]),
                            _placed(to, gatherer if here else "", spot)])
    except FolderError as exc:
        raise PartlyDone(f"{exc}: it is on its own, but not placed in its folder") from None
    return {**made, "in": gatherer if here else None, "folder": spot}
