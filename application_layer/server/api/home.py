"""The home -- every gatherer and its actors, as the list shows them -- and what the reader keeps of it: gatherers made,
hidden, named; actors saved, named, seen, and kept in folders. What arranges the home is apps/organize.py's, which the
system tier's `organize` calls are answered by too: each route here hands it its body."""

from fastapi import APIRouter
from starlette.responses import Response

from .. import seen
from ..apps import organize
from ..models import Home
from .common import Agents, Body, Errors, Parts, answer

router = APIRouter(route_class=Errors)


@router.get("/api/home", response_model=Home)
def the_home(srv: Parts) -> Response:
    """data.home(), each actor with its avatar (avatars.py's `assign`): read now, a page's first (its stream's after it,
    shared)."""
    return answer(srv.home_view())


@router.post("/api/gatherers")
def new_gatherer(agents: Agents, body: Body) -> Response:
    """{name}: a new gatherer (`ag new`), no session yet -> {name}."""
    return answer({"name": agents.make_group(str(body.get("name") or ""))["group"]})


@router.post("/api/hiding")
def hide(srv: Parts, body: Body) -> Response:
    """{gatherer, choice}: keep "hidden" / "shown" / "" for it (hiding.py) -> every choice (apps/organize.py)."""
    return answer(organize.hide(srv.lists_changed, body))


@router.post("/api/title")
def title(srv: Parts, body: Body) -> Response:
    """{gatherer, title}: the reader's name for the gatherer ("": none), shown in its place (titles.py) -> every title
    (apps/organize.py)."""
    return answer(organize.title(srv.lists_changed, body))


@router.post("/api/saved")
def save(srv: Parts, body: Body) -> Response:
    """{gatherer, channel, saved}: the actor saved for later, or no longer (saved.py) -> every one saved
    (apps/organize.py)."""
    return answer(organize.save(srv.lists_changed, body))


@router.post("/api/folders")
def folder(agents: Agents, body: Body) -> Response:
    """{gatherer, do, ...}: the gatherer's folders changed (folders.py) -> {folders: every gatherer's, made?}: new,
    rename, move, delete, file, close, reopen (apps/organize.py's `folder_change` says each)."""
    return answer(organize.folder_change(agents, body))


@router.post("/api/groups")
def group(agents: Agents, body: Body) -> Response:
    """{gatherer, to, do, channels?, folder?, into?}: actors, or a folder with every actor in it, moved from one group
    to another (groups.py), and groups made, merged, split, placed (apps/organize.py's `group_change` says each)."""
    return answer(organize.group_change(agents, body))


@router.post("/api/groups/manage")
def manage_groups(agents: Agents, body: Body) -> Response:
    """`ag groups` (ag/cli/groups.py): the home's groups read, or changed by name, each change said first -- and only
    said, `dry_run` (group_admin.py) -> {said: [lines], done, ...}."""
    return answer(agents.groups_op(body))


@router.post("/api/tasks")
def task(srv: Parts, body: Body) -> Response:
    """{gatherer, do, ...}: the gatherer's tasks changed (tasks.py) -> {tasks: every gatherer's, now, task?, attached?}:
    add, out, rename (apps/organize.py's `task_change` says each)."""
    return answer(organize.task_change(srv.lists_changed, body))


@router.post("/api/gatherer-folders")
def gatherer_folder(agents: Agents, body: Body) -> Response:
    """{do, ...}: the folders gatherers are kept in changed (gatherer_folders.py) -> {gatherer_folders: all, made?}: new,
    rename, move, delete, file (apps/organize.py's `groups_folder_change` says each)."""
    return answer(organize.groups_folder_change(agents, body))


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
