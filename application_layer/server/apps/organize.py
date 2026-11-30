"""The system tier's `organize` calls (definition.SYSTEM; DESIGN.md, "The end", step 5): the home arranged as the
user arranges it in the platform's list -- actors started and saved, groups, folders and tasks, apps opened, named and
closed -- for Galaxia's own apps (the Sidebar, Groups, the Launcher) and the compositor. Where the platform also has a
route for it (api/home.py, api/sessions.py, api/apps.py: its local HTTP API, `ag` and the tests'), it is the one
implementation of both: the route hands its body here, as the call hands its arguments.

    agents.create, coordinator     POST /api/sessions (coordinator: the system call's alone): AgentAPI's start
    agents.save                    POST /api/saved: saved.py's `choose`
    groups.*                       `group_change` (no route: the page's list's, gone with it), /api/title, /api/hiding
    folders.*                      POST /api/folders (`folder_change`), /api/gatherer-folders (`groups_folder_change`)
    tasks.*                        POST /api/tasks (`task_change`)
    apps.open, start, close,       POST /api/apps/open, /start, /close, /rename (`open_app`, ...); sleep the call's
    rename, sleep                  alone (`sleep_app`)

What the routes share is the body they are given ({gatherer, do, ...}: each function's doc); a call's arguments are
made one (`_body`). A ValueError is the caller's mistake (the route answers 400; a call, invalid); an AppError the
host's, with its status. `ring`: every open page's list told to read the home again (the server's lists_changed)."""

import os
import time
from typing import Any, Callable, Dict, Optional

from galaxia.agents.api import COORDINATOR, StartSpec

from application_layer.server.app_backend import AppError


from .. import app_agents, app_policy, hiding, saved, task_links, tasks, titles

Ring = Callable[[], None]


def _folder(fid) -> str:
    """A folder in a group as AgentAPI names it, by the page's id of it."""
    return f"folder:{fid}"


def _in_group(fid) -> Optional[str]:
    """`_folder`, or None for none."""
    return None if fid is None else _folder(fid)


def _of_groups(fid) -> str:
    """A folder of groups as AgentAPI names it, by the page's id of it; None: the list's top."""
    return "all" if fid is None else f"groups:{fid}"


# ---------------------------------------------------------------- actors


def start(agents, body: dict) -> dict:
    """{gatherer, cwd?, permission_mode?, harness?, model?, alone?}: a new session (harness claude, the default, or
    codex) -> the session. `alone`: an actor on its own from its start, run under `gatherer` (groups.py's
    `start_alone`). By keyword: `start_alone` and `create` take their options in different orders."""
    spec = StartSpec(group=str(body.get("gatherer") or ""), cwd=str(body.get("cwd") or ""),
                     harness=str(body.get("harness") or ""), model=str(body.get("model") or "") or None,
                     permission_mode=str(body.get("permission_mode") or "auto"), alone=bool(body.get("alone")))
    return agents.session(agents.start(spec).agent)


def coordinator(agents, body: dict) -> dict:
    """{over | gatherer, cwd?, harness?}: the coordinator agent over the node `over` (coordinators.py: "all",
    "groups:<id>", "group:<name>", "folder:<id>"; `gatherer`, a group's name: that group), started (with no message
    yet) if it has none (coordination.py) -> the session."""
    spec = StartSpec(group="", cwd=str(body.get("cwd") or ""), harness=str(body.get("harness") or ""), role=COORDINATOR,
                     over=str(body.get("over") or body.get("gatherer") or ""))
    return agents.session(agents.start(spec).agent)


def save(ring: Ring, body: dict) -> dict:
    """{gatherer, channel, saved}: the actor saved for later, or no longer (saved.py) -> every one saved."""
    kept = saved.choose(str(body.get("gatherer") or ""), str(body.get("channel") or ""), bool(body.get("saved")))
    ring()                                       # every open page's list
    return kept


# ---------------------------------------------------------------- groups


def hide(ring: Ring, body: dict) -> dict:
    """{gatherer, choice}: keep "hidden" / "shown" / "" for it (hiding.py) -> every choice."""
    kept = hiding.choose(str(body.get("gatherer") or ""), str(body.get("choice") or ""))
    ring()
    return kept


def title(ring: Ring, body: dict) -> dict:
    """{gatherer, title}: the reader's name for the gatherer ("": none), shown in its place (titles.py) -> every title."""
    kept = titles.give(str(body.get("gatherer") or ""), str(body.get("title") or ""))
    ring()
    return kept


def group_change(agents, body: dict) -> dict:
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
        return agents.move_plan([str(c) for c in channels], to, source=g, folder=_in_group(folder))
    if do == "new":
        made = agents.make_group(str(body.get("name") or ""), as_title=True, under=_of_groups(folder))
        return {"made": made, "titles": titles.stored(), "gatherer_folders": agents.folders_of_groups()}
    if do == "merge_plan":
        return agents.merge_plan(g, to, to_folder=_in_group(into))
    if do == "merge":
        merged = agents.merge_groups(g, to, to_folder=_in_group(into))
        return {"merged": merged, "folders": agents.folders_in_groups(), "tasks": tasks.stored()}
    if do == "alone":
        alone = agents.split_group(g, [str(body.get("channel") or "")], None, here=bool(body.get("here")))
        return {"alone": alone, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                "places": agents.places()}
    if do == "place":
        placed = agents.place_group(g, to, to_folder=_in_group(into))
        return {"placed": placed, "places": agents.places(), "gatherer_folders": agents.folders_of_groups()}
    if do == "own":
        if folder is None:
            raise ValueError("which folder?")
        made = agents.split_group(g, [], None, folder=_folder(folder), here=True)
        return {"own": made, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                "titles": titles.stored(), "places": agents.places()}
    if do == "above":
        merged = agents.merge_groups(g, None)
        return {"merged": merged, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                "places": agents.places()}
    if do == "split":
        if folder is None:
            raise ValueError("which folder?")
        split = agents.split_group(g, [], None, folder=_folder(folder))
        return {"split": split, "folders": agents.folders_in_groups(), "tasks": tasks.stored(),
                "titles": titles.stored()}
    if do != "move":
        raise ValueError("do what? plan, move, split, alone, new, merge_plan, merge, place, own or above")
    moved = agents.move([str(c) for c in channels], to, source=g, folder=_in_group(folder), to_folder=_in_group(into))
    return {"moved": moved, "folders": agents.folders_in_groups(), "tasks": tasks.stored()}


# ---------------------------------------------------------------- folders


def folder_change(agents, body: dict) -> dict:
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
    return {"folders": agents.folders_in_groups(), **({"made": made} if made is not None else {}), **closing}


def groups_folder_change(agents, body: dict) -> dict:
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
    return {"gatherer_folders": agents.folders_of_groups(), **({"made": made} if made is not None else {})}


# ---------------------------------------------------------------- tasks


def task_change(ring: Ring, body: dict) -> dict:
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
        ring()
    else:
        raise ValueError("do what? One of add, out, rename")
    now = time.time()
    return {"tasks": tasks.stored(), "now": now, **got}


# ---------------------------------------------------------------- apps' instances


def _need(body: dict, *keys: str) -> list:
    missing = [k for k in keys if not isinstance(body.get(k), str) or not body.get(k)]
    if missing:
        raise AppError(f"{', '.join(missing)}: required")
    return [body[k] for k in keys]


def open_app(h, body: dict) -> dict:
    """{app, gatherer, folder?, args?, channel?, reuse?}: the app's instance for the gatherer (and folder, for an app
    with one per folder or checkout): the open one, or a new one -- `reuse`, for an app with any number, one open at that
    folder and in no task, if there is one. With `channel`, that agent attached to it when they come to be in one task
    -- the app, in no task, put in the agent's; the agent, in none, in the app's (task_links.py's `link`) -- unless
    adding the app to an actor doesn't put it in a task (app_policy.py: "folder", "no"): then only opened -> the
    instance. `gatherer` "" (or none): the home's own -- an app that comes with Galaxia alone (app_host.py's HOME), in
    no task."""
    (name,) = _need(body, "app")
    gatherer = str(body.get("gatherer") or "")
    folder = body.get("folder") or None
    i = _open_at(h, name, gatherer, folder) if body.get("reuse") and folder else None
    if i is None:
        i = h.open(name, gatherer, folder, body.get("args") or {})
    if body.get("channel") and app_policy.of(h.hosted(name).manifest) == "join":
        task_links.link(gatherer, i.id, body["channel"])   # in one task with it, attached; else (each in a
    return i.to_dict()                                     # task of its own already) only opened


def _open_at(h, name: str, gatherer: str, folder: str):
    """An instance of app `name` (one with any number) open in `gatherer` at `folder` and in no task; None: none."""
    if h.hosted(name).manifest.instances != "many":
        return None                                            # (its own rule finds the one open there, if any)
    where = os.path.realpath(folder)
    return next((i for i in h.instances_of(gatherer, name) if i.folder == where
                 and tasks.task_of(gatherer, tasks.app_item(i.id)) is None), None)


def start_app(agents, h, body: dict) -> dict:
    """{app, gatherer, cwd, harness?, model?}: a new instance of an app that starts an agent of its own ([agent] start),
    and a new actor there attached to it (app_agents.py) -> {instance, session}."""
    app, gatherer = _need(body, "app", "gatherer")
    got, inst = app_agents.start(agents, h, str(app), str(gatherer), str(body.get("cwd") or ""),
                                 str(body.get("harness") or ""), str(body.get("model") or "") or None)
    return {"instance": inst.to_dict(), "session": got}


def close_app(h, body: dict) -> None:
    """{gatherer, instance}: the instance closed -- its agents detached, its backend told -- and out of its task. `gatherer`
    "" (or none): the home's own (app_host.py's HOME), in no task."""
    (instance,) = _need(body, "instance")
    gatherer = str(body.get("gatherer") or "")
    h.close_instance(gatherer, instance)
    if gatherer:
        task_links.closed(gatherer, instance)


def rename_app(h, body: dict) -> dict:
    """{gatherer, instance, name}: the instance named by the user (app_host.py's `rename`; "" takes the name back) ->
    the instance."""
    gatherer, instance = _need(body, "gatherer", "instance")
    if not isinstance(body.get("name", ""), str):
        raise AppError("name: a string")
    return h.rename(gatherer, instance, body.get("name") or "").to_dict()


def sleep_app(h, body: dict) -> None:
    """{gatherer, instance}: the instance put to sleep, its task closed (app_host.py's `sleep_instance`): what runs for
    it let go of, the instance kept open, in its task."""
    gatherer, instance = _need(body, "gatherer", "instance")
    h.sleep_instance(gatherer, instance)


# ---------------------------------------------------------------- the calls


def _ring(c: Any) -> Ring:
    """Every open page's list told to read the home again (the server's lists_changed), as the route's ring."""
    hub = getattr(c.host, "hub", None)
    return (lambda: hub.ring(None, what="list")) if hub is not None else (lambda: None)


def _call(fn: Callable[[Any, dict], Any]) -> Callable[[Any, dict], Any]:
    """A call of the table: its argument's mistakes (ValueError, as a route answers 400) invalid."""
    def call(c: Any, a: dict) -> Any:
        try:
            return fn(c, a)
        except ValueError as exc:
            raise AppError(str(exc), 400) from None
    return call


def _set(a: dict, **renamed: str) -> Dict[str, Any]:
    """A route's body from a call's arguments: each given, under its route's name where it has another."""
    return {renamed.get(k, k): v for k, v in a.items() if v is not None}


def _folders(do: str, **renamed: str):
    """folders.<do>: a group's folders (`group` named: POST /api/folders), else the folders of groups (POST
    /api/gatherer-folders), the items it files being groups' names there."""
    def call(c: Any, a: dict) -> dict:
        body = {"do": do, **_set(a, **renamed)}
        if a.get("group"):
            body["gatherer"] = body.pop("group")
            if do == "file":
                body["channels"] = body.pop("items")
            return folder_change(c.agents, body)
        if do in ("close", "reopen"):
            raise ValueError(f"folders.{do}: a group's folder (name its group)")
        if do == "file":
            body["gatherers"] = body.pop("items")
        return groups_folder_change(c.agents, body)
    return _call(call)


def _group(do: str, **renamed: str):
    return _call(lambda c, a: group_change(c.agents, {"do": do, **_set(a, group="gatherer", **renamed)}))


def _task(do: str, **renamed: str):
    return _call(lambda c, a: task_change(_ring(c), {"do": do, **_set(a, group="gatherer", **renamed)}))


def _app(fn: Callable, with_agents: bool = False):
    def call(c: Any, a: dict) -> Any:
        body = _set(a, group="gatherer", id="instance")
        return fn(c.agents, c.host, body) if with_agents else fn(c.host, body)
    return _call(call)


CALLS = {
    "agents.create": _call(lambda c, a: start(c.agents, _set(a, group="gatherer"))),
    "agents.coordinator": _call(lambda c, a: coordinator(c.agents, a)),
    "agents.save": _call(lambda c, a: save(_ring(c), _set(a, group="gatherer"))),
    "groups.create": _call(lambda c, a: group_change(c.agents, {"do": "new", **a})),
    "groups.title": _call(lambda c, a: title(_ring(c), _set(a, group="gatherer"))),
    "groups.hide": _call(lambda c, a: hide(_ring(c), _set(a, group="gatherer"))),
    "groups.move_plan": _group("plan"),
    "groups.move": _group("move"),
    "groups.merge_plan": _group("merge_plan"),
    "groups.merge": _group("merge"),
    "groups.own": _group("own"),
    "groups.split": _group("split"),
    "groups.alone": _group("alone"),
    "groups.place": _group("place"),
    "folders.create": _folders("new"),
    "folders.rename": _folders("rename"),
    "folders.move": _folders("move"),
    "folders.delete": _folders("delete"),
    "folders.file": _folders("file"),
    "folders.close": _folders("close"),
    "folders.reopen": _folders("reopen"),
    "tasks.add": _task("add"),
    "tasks.out": _task("out"),
    "tasks.rename": _task("rename"),
    "apps.open": _app(lambda h, b: open_app(h, b)),
    "apps.start": _app(start_app, with_agents=True),
    "apps.close": _app(close_app),
    "apps.rename": _app(rename_app),
    "apps.sleep": _app(sleep_app),
}
