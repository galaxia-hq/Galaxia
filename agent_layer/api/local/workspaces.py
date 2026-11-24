"""Workspaces: projects, set_projects, branches, set_approval, decide -- and the branches as the Editor shows them,
opened, settle, pending, waiting (DESIGN.md, "AgentAPI") -- done with today's code (agent_layer/runtime/branches.py,
moved there as it was in stage 3); and `_start_branched`, `start`'s for an agent on a branch of its own.

A BranchError (a project that cannot be set, a branch that cannot be made or settled) is Refused, as a session's error
is (today.py), and so is a DocumentError (a place held settled already, or its lines changed since). NotFound: the
dashboard keeps no branches (its parts have no Branches) -- but for what is asked of them as files open and are listed:
nothing opened is told, and nothing waits."""

import contextlib
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from agent_layer.runtime import branches as today_branches

from ..documents import DocumentError

from ..errors import Invalid, NotFound, Refused
from ..types import AgentId, Started, StartSpec, Version
from .parts import AgentParts
from .today import today_errors


@contextlib.contextmanager
def _errors():
    """today_errors(), and a BranchError or a DocumentError made Refused too."""
    with today_errors():
        try:
            yield
        except (today_branches.BranchError, DocumentError) as exc:
            raise Refused(str(exc)) from exc


class WorkspacesCalls:
    parts: AgentParts
    _version: Callable[[], Version]

    def _branches(self):
        """Today's Branches (agent_layer.runtime.branches.Branches); NotFound when the dashboard keeps none."""
        if self.parts.branches is None:
            raise NotFound("no agents on branches of their own here")
        return self.parts.branches

    # -- AgentAPI ----------------------------------------------------------------------------------------------------

    def projects(self, group: str, *, dirs: Sequence[str] = ()) -> Dict[str, Any]:
        return {"projects": today_branches.projects(group), "suggestions": today_branches.suggestions(group, list(dirs))}

    def set_projects(self, group: str, *, add: Sequence[str] = (), remove: Sequence[str] = ()) -> Version:
        with _errors():
            for path in remove:
                today_branches.remove_project(group, path)
            for where in add:
                today_branches.add_project(group, where)
        return self._version()

    def branches(self, *, group: Optional[str] = None, root: Optional[str] = None) -> List[Dict[str, Any]]:
        found = self._branches().under(root or "")
        return [branch for branch in found if group is None or branch["gatherer"] == group]

    def set_approval(self, agent: AgentId, approve: bool) -> Version:
        with _errors():
            branch = self._branches().set_approve(agent, approve)
        self.parts.hub.ring(branch["gatherer"], what="list")
        return self._version()

    def decide(self, agent: AgentId, path: str, take: bool) -> Version:
        with _errors():
            self._branches().decide(agent, path, "theirs" if take else "mine")
        return self._version()

    def opened(self, path: str) -> None:
        if self.parts.branches is not None:
            self.parts.branches.opened(path)

    def settle(self, agent: AgentId, path: str, held_id: str, take: str, *, text: Optional[str] = None,
               theirs: Optional[str] = None, mine: Optional[str] = None) -> Version:
        with _errors():
            self._branches().settle(agent, path, held_id, take, text, theirs, mine)
        return self._version()

    def pending(self, path: str, *, folder: bool = False) -> int:
        if self.parts.branches is None:
            return 0
        return self.parts.branches.pending(path, folder)

    def waiting(self, path: str, *, folder: bool = False) -> List[Tuple[str, AgentId]]:
        if self.parts.branches is None:
            return []
        return sorted(self.parts.branches.waiting(path, folder))

    # -- `start`'s, for an agent on a branch of its own ---------------------------------------------------------------

    def _start_branched(self, spec: StartSpec) -> Started:
        """A new agent of `spec.group` on a new branch of one of the group's projects (`spec.branch.project`), from
        what the project has committed: in a git worktree of its own beside the project, where it runs (in place of
        `spec.cwd`), each change it makes there waiting for the person to take it with `spec.branch.approve`. Its
        harness, model and permission mode as the spec says; the rest of the spec (its name, its first message) is
        `start`'s."""
        if spec.branch is None:
            raise Invalid("no branch to start the agent on")
        with _errors():
            session = self._branches().create(spec.group, spec.branch.project, spec.harness, spec.branch.approve,
                                              spec.model, spec.permission_mode)
        self.parts.hub.ring(session["gatherer"], what="list")
        return Started(agent=session["session_id"], v=self._version())

    # -- transitional (DESIGN.md, "Transitional calls"): what the routes answer today -----------------------------------

    def session_on_branch(self, agent: AgentId) -> Dict[str, Any]:
        """The session row of an agent on a branch of its own (sessions.py's), with its `branch` -- {branch, project,
        worktree (where it runs), approve, start, started_on} -- as POST /api/branches answers it."""
        session = self.parts.sessions._row(agent)
        branch = next((b for b in self._branches().rows() if b["session_id"] == agent), None)
        if session is None or branch is None:
            raise NotFound(f"{agent} isn't an actor with its own branch")
        return {**session, "branch": {"branch": branch["branch"], "project": branch["project"], "worktree": session["cwd"],
                                      "approve": bool(branch["approve"]), "start": branch["start"],
                                      "started_on": branch["started_on"]}}

    def branch_row(self, agent: AgentId) -> Dict[str, Any]:
        """The agent's branch as dashboard.db keeps it, with its actor's `channel` now and `approve` true or false -- as
        POST /api/branches/approve answers it."""
        branch = next((b for b in self._branches().rows() if agent in (b["session_id"], b["channel"])), None)
        if branch is None:
            raise NotFound(f"{agent} isn't an actor with its own branch")
        return {**branch, "approve": bool(branch["approve"])}

    def listed_branch(self, agent: AgentId) -> Dict[str, Any]:
        """The agent's branch as the home lists it (Branches.listed: its files held by their path in the project) -- as
        POST /api/branches/decide answers it."""
        branch = next((b for b in self._branches().listed() if agent in (b["session_id"], b["channel"])), None)
        if branch is None:
            raise NotFound(f"{agent} isn't an actor with its own branch")
        return branch
