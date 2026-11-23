"""The home -- every gatherer and its actors, as the list shows them -- and what the reader keeps of it: gatherers made,
hidden, named; actors saved, named, seen, and kept in folders."""

import time
from typing import Optional

from fastapi import APIRouter
from starlette.responses import Response

from .. import hiding, saved, seen, task_links, tasks, titles
from ..models import Home
from .common import Agents, Body, Errors, Parts, answer

router = APIRouter(route_class=Errors)


def _folder(fid) -> str:
    """A folder in a group as AgentAPI names it, by the page's id of it."""
    return f"folder:{fid}"


def _in_group(fid) -> Optional[str]:
    """`_folder`, or None for none."""
    return None if fid is None else _folder(fid)


def _of_groups(fid) -> str:
    """A folder of groups as AgentAPI names it, by the page's id of it; None: the list's top."""
    return "all" if fid is None else f"groups:{fid}"


@router.get("/api/home", response_model=Home)
def the_home(srv: Parts) -> Response:
    """data.home(), each actor with its avatar (avatars.py's `assign`), and the shells open (sessions.py's `shells`):
    read now, a page's first (its stream's after it, shared)."""
    return answer(srv.home_view())


@router.post("/api/gatherers")
def new_gatherer(agents: Agents, body: Body) -> Response:
    """{name}: a new gatherer (`ag new`), no session yet -> {name}."""
    return answer({"name": agents.make_group(str(body.get("name") or ""))["group"]})


@router.post("/api/hiding")
def hide(srv: Parts, body: Body) -> Response:
    """{gatherer, choice}: keep "hidden" / "shown" / "" for it (hiding.py) -> every choice."""
    kept = hiding.choose(str(body.get("gatherer") or ""), str(body.get("choice") or ""))
    srv.lists_changed()                          # every open page's list
    return answer(kept)


@router.post("/api/title")
def title(srv: Parts, body: Body) -> Response:
    """{gatherer, title}: the reader's name for the gatherer ("": none), shown in its place (titles.py) -> every title."""
    kept = titles.give(str(body.get("gatherer") or ""), str(body.get("title") or ""))
    srv.lists_changed()
    return answer(kept)


@router.post("/api/saved")
def save(srv: Parts, body: Body) -> Response:
    """{gatherer, channel, saved}: the actor saved for later, or no longer (saved.py) -> every one saved."""
    kept = saved.choose(str(body.get("gatherer") or ""), str(body.get("channel") or ""), bool(body.get("saved")))
    srv.lists_changed()
    return answer(kept)


@router.post("/api/folders")
def folder(agents: Agents, body: Body) -> Response:
    """{gatherer, do, ...}: the gatherer's folders changed (folders.py) -> {folders: every gatherer's, made?}.

    new {name, parent?} (made: its id), rename {id, to}, move {id, parent?} (a folder put in another; none: at the
    top), delete {id} (what was in it moved up), file {channels, folder?} (actors put in a folder; none: at the top),
    close {id} (every actor in it closed, its bookmark off, its terminals ended, then it marked closed, with the
    folders in it: `left`, the actors in it left open, and `saved`, every one saved after), reopen {id}."""
    g, do = str(body.get("gatherer") or ""), str(body.get("do") or "")
    parent = body.get("parent")
    parent = None if parent in (None, "") else parent
    where = _in_group(parent) or f"group:{g}"
    made, closing = None, {}
    if do == "new":
        made = agents.make_folder(where, str(body.get("name") or ""), group=g)
    elif do == "rename":
        agents.rename_folder(_folder(body.get("id")), str(body.get("to") or ""), group=g)
    elif do == "move":
        agents.move_folder(_folder(body.get("id")), where, group=g)
    elif do == "delete":
        agents.delete_folder(_folder(body.get("id")), group=g)
    elif do == "close":                          # its actors as they are now: the home read afresh
        closing = {"left": agents.close_folder(_folder(body.get("id")), group=g), "saved": saved.stored()}
    elif do == "reopen":
        agents.reopen_folder(_folder(body.get("id")), group=g)
    elif do == "file":
        channels = body.get("channels")
        if not isinstance(channels, list):
            raise ValueError("which actors? `channels`, a list")
        target = body.get("folder")
        agents.file([str(c) for c in channels], None if target in (None, "") else _folder(target), group=g)
    else:
        raise ValueError("do what? One of new, rename, move, delete, file, close, reopen")
    return answer({"folders": agents.folders_in_groups(), **({"made": made} if made is not None else {}), **closing})


@router.post("/api/groups")
def group(agents: Agents, body: Body) -> Response:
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
    if do == "plan":
        return answer(agents.move_plan([str(c) for c in channels], to, source=g, folder=_in_group(folder)))
    if do == "new":
        made = agents.make_group(str(body.get("name") or ""), as_title=True, under=_of_groups(folder))
        return answer({"made": made, "titles": titles.stored(), "gatherer_folders": agents.folders_of_groups()})
    if do == "merge_plan":
        return answer(agents.merge_plan(g, to, to_folder=_in_group(into)))
    if do == "merge":
        merged = agents.merge_groups(g, to, to_folder=_in_group(into))
        return answer({"merged": merged, "folders": agents.folders_in_groups(), "tasks": tasks.stored()})
    if do == "alone":
        alone = agents.split_group(g, [str(body.get("channel") or "")], None, here=bool(body.get("here")))
        return answer({"alone": alone, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                       "places": agents.places()})
    if do == "place":
        placed = agents.place_group(g, to, to_folder=_in_group(into))
        return answer({"placed": placed, "places": agents.places(), "gatherer_folders": agents.folders_of_groups()})
    if do == "own":
        if folder is None:
            raise ValueError("which folder?")
        made = agents.split_group(g, [], None, folder=_folder(folder), here=True)
        return answer({"own": made, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                       "titles": titles.stored(), "places": agents.places()})
    if do == "above":
        merged = agents.merge_groups(g, None)
        return answer({"merged": merged, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                       "places": agents.places()})
    if do == "split":
        if folder is None:
            raise ValueError("which folder?")
        split = agents.split_group(g, [], None, folder=_folder(folder))
        return answer({"split": split, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                       "titles": titles.stored()})
    if do != "move":
        raise ValueError("do what? plan, move, split, alone, new, merge_plan, merge, place, own or above")
    moved = agents.move([str(c) for c in channels], to, source=g, folder=_in_group(folder), to_folder=_in_group(into))
    return answer({"moved": moved, "folders": agents.folders_in_groups(), "tasks": tasks.stored()})


@router.post("/api/groups/manage")
def manage_groups(agents: Agents, body: Body) -> Response:
    """`ag groups` (ag/cli/groups.py): the home's groups read, or changed by name, each change said first -- and only
    said, `dry_run` (group_admin.py) -> {said: [lines], done, ...}."""
    return answer(agents.groups_op(body))


@router.post("/api/tasks")
def task(srv: Parts, body: Body) -> Response:
    """{gatherer, do, ...}: the gatherer's tasks changed (tasks.py) -> {tasks: every gatherer's, now, task?, attached?}. An
    item is an actor, by its channel, or an app's instance, "app:<its id>"; attachment follows (task_links.py): every
    agent of a task attached to every app of it, one leaving detached from them.

    add {to, items, name?} (the items put in the task the item `to` is in -- in none, one made of them all, called
    `name`, none: named by what is in it -- each agent among them attached to the task's apps before its agent starts, so
    it is given their tools as it starts: `attached`, {channel: [instance ids]}), out {items} (taken out of their
    tasks), rename {id, to} ("": named by what is in it again). `channels` is `items`, as it was called before apps were items.
    An app among `items` is put in the task only if that is what adding it to an actor or a task does (app_policy.py)."""
    g, do = str(body.get("gatherer") or ""), str(body.get("do") or "")
    items = body.get("items", body.get("channels"))
    if do in ("add", "out") and not isinstance(items, list):
        raise ValueError("which actors or apps? `items`, a list")
    got = {}
    if do == "add":
        new = [str(c) for c in items]
        if any(task_links.coordinator(c) for c in [str(body.get("to") or ""), *new]):
            raise ValueError("the coordinator agent can't be in a task")
        if task_links.untaskable(g, [str(body.get("to") or ""), *new]):
            raise ValueError("an app every agent of the group can use isn't put in a task")
        out = task_links.kept_out(g, new)                      # an app added to an actor or a task: only one that
        if out:                                                # joins it (app_policy.py)
            raise ValueError(f"{', '.join(out)} isn't added to a task: the Apps page says what adding it does")
        tid, attached = task_links.change(g, lambda: tasks.add(g, str(body.get("to") or ""), new, body.get("name")))
        got = {"task": tid, "attached": attached}
    elif do == "out":
        task_links.change(g, lambda: tasks.take_out(g, [str(c) for c in items]))
    elif do == "rename":
        tasks.rename(g, body.get("id"), str(body.get("to") or ""))
        srv.lists_changed()
    else:
        raise ValueError("do what? One of add, out, rename")
    now = time.time()
    return answer({"tasks": tasks.stored(), "now": now, **got})


@router.post("/api/gatherer-folders")
def gatherer_folder(agents: Agents, body: Body) -> Response:
    """{do, ...}: the folders gatherers are kept in changed (gatherer_folders.py) -> {gatherer_folders: all, made?}.

    new {name, parent?} (made: its id), rename {id, to}, move {id, parent?} (a folder put in another; none: at the
    top), delete {id} (what was in it moved up), file {gatherers, folder?} (gatherers put in a folder; none: at the top)."""
    do, parent = str(body.get("do") or ""), body.get("parent")
    parent = None if parent in (None, "") else parent
    made = None
    if do == "new":
        made = agents.make_folder(_of_groups(parent), str(body.get("name") or ""))
    elif do == "rename":
        agents.rename_folder(f"groups:{body.get('id')}", str(body.get("to") or ""))
    elif do == "move":
        agents.move_folder(f"groups:{body.get('id')}", _of_groups(parent))
    elif do == "delete":
        agents.delete_folder(f"groups:{body.get('id')}")
    elif do == "file":
        names = body.get("gatherers")
        if not isinstance(names, list):
            raise ValueError("which gatherers? `gatherers`, a list")
        target = body.get("folder")
        agents.file([], _of_groups(None if target in (None, "") else target), groups=[str(g) for g in names])
    else:
        raise ValueError("do what? One of new, rename, move, delete, file")
    return answer({"gatherer_folders": agents.folders_of_groups(), **({"made": made} if made is not None else {})})


@router.post("/api/name")
def name(agents: Agents, body: Body) -> Response:
    """{gatherer, channel, name, harness?, cwd?}: the reader's name for the actor ("": none) -> {name, store, error,
    terminal}.

    A `name` event in its gatherer, put in by ag (naming.py), given to its harness's own store too (`store`: what was
    done there, `error`: why not), and -- where the dashboard runs its terminal -- typed there as the harness's own
    command once its turn is over (sessions.py's `rename`; `terminal`: held for it)."""
    renamed = agents.rename(str(body.get("channel") or ""), str(body.get("name") or ""),
                            group=str(body.get("gatherer") or ""), harness=str(body.get("harness") or "") or None,
                            cwd=str(body.get("cwd") or "") or None)
    return answer({"name": renamed.name, "store": renamed.store, "error": renamed.error, "terminal": renamed.terminal})


@router.post("/api/seen")
def look(body: Body) -> Response:
    """{seen: [[gatherer, channel, last], ...]}: those actors looked at, each with its `last` (seen.py) -> every one
    seen. Not rung: a home costs every stream a read of every gatherer; the page that looked has it, the others with
    their next home (KEEPALIVE at most)."""
    return answer(seen.look(body.get("seen")))
