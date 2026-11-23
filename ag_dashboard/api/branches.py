"""The gatherer's projects, and its actors' own branches of them (branches.py): each in a worktree of its own, its
changes held for the reader to take in or leave out. Reached through AgentAPI's workspaces calls; a route answers 404
when the dashboard keeps no branches (NotFound)."""

import json
from typing import List, Optional

import harness_kit
from agent_layer.api import Branch, NotFound, StartSpec
from fastapi import APIRouter, Depends
from starlette.responses import Response

from ..models import Projects
from .common import Agents, Body, Errors, answer, local_only, not_found

router = APIRouter(route_class=Errors)


def strings(raw) -> List[str]:
    """A list of strings, as JSON (a query's) or as is (a body's); what is not one is left out."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    return [x for x in raw if isinstance(x, str)][:64] if isinstance(raw, list) else []


@router.get("/api/projects", dependencies=[Depends(local_only)], response_model=Projects)
def projects(agents: Agents, gatherer: str, dirs: Optional[str] = None) -> Response:
    """{projects, suggestions}: the gatherer's projects, the repositories its actors' branches are made from, and those
    the directories D (?dirs=[D, ...]) are in (branches.py)."""
    return answer(agents.projects(gatherer, dirs=strings(dirs)))


@router.get("/api/branches", dependencies=[Depends(local_only)])
def under(agents: Agents, root: str = "") -> Response:
    """The actors' branches of the projects R is in or holds, each with its changes held for the reader (branches.py's
    `under`)."""
    try:
        return answer(agents.branches(root=root))
    except NotFound:
        return not_found()


@router.post("/api/projects", response_model=Projects)
def set_project(agents: Agents, body: Body) -> Response:
    """{gatherer, add | remove, dirs?}: a project set for the gatherer (a folder in a repository, or a GitHub
    repository: cloned), or no longer -> as GET /api/projects."""
    gatherer = str(body.get("gatherer") or "")
    if body.get("remove"):
        agents.set_projects(gatherer, remove=[str(body["remove"])])
    else:                                       # an add: one of nothing refused, as before
        agents.set_projects(gatherer, add=[str(body.get("add") or "")])
    return answer(agents.projects(gatherer, dirs=strings(body.get("dirs"))))


@router.post("/api/branches")
def new_branch(agents: Agents, body: Body) -> Response:
    """{gatherer, project, harness?, approve?, model?}: a new session on a new branch of the project, in a worktree of
    its own (branches.py's `create`) -> the session."""
    project = str(body.get("project") or "")
    spec = StartSpec(group=str(body.get("gatherer") or ""), cwd=project,
                     harness=str(body.get("harness") or harness_kit.DEFAULT), model=str(body.get("model") or "") or None,
                     branch=Branch(project, approve=bool(body.get("approve"))))
    try:
        started = agents._start_branched(spec)          # what `start` does with a branch, until it is here
        return answer(agents.session_on_branch(started.agent))
    except NotFound:
        return not_found()


@router.post("/api/branches/approve")
def approve(agents: Agents, body: Body) -> Response:
    """{session_id, approve}: whether every change of its branch's is asked about -> the session."""
    agent = str(body.get("session_id") or "")
    try:
        agents.set_approval(agent, bool(body.get("approve")))
        return answer(agents.branch_row(agent))
    except NotFound:
        return not_found()


@router.post("/api/branches/decide")
def decide(agents: Agents, body: Body) -> Response:
    """{session_id, path, take}: each change of its branch's to the file held for the reader, taken in ("theirs") or
    left out ("mine") -> the branch."""
    take = str(body.get("take") or "")
    if take not in ("mine", "theirs"):
        raise ValueError(f"take {take!r}: mine or theirs")
    agent = str(body.get("session_id") or "")
    try:
        agents.decide(agent, str(body.get("path") or ""), take == "theirs")
        return answer(agents.listed_branch(agent))
    except NotFound:
        return not_found()
