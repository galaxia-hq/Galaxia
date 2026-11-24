"""The host's files shared live as apps are given them (application_layer.app_kit.docs's Docs): livedocs.py's documents, and of the
agents -- their branches merged into them, an agent's changes to a file and who changed which -- what AgentAPI answers
(its workspaces' `branches`, `set_approval`, `decide`; `file_changes`, `writers`), for an app whose manifest asks
`docs`, run in the dashboard's own process (app_host.py's Bound.docs). Each refusal of theirs an AppError, as app_kit
says; the same calls the page made of the dashboard's routes before the Editor became an app."""

import queue
from typing import Dict, List, Optional

from agent_layer.api import AgentAPI, AgentAPIError, NotFound
from application_layer.app_kit import AppError, Docs, Joined

from . import livedocs


def _app_error(exc: Exception) -> AppError:
    return AppError(str(exc), 400)


NO_BRANCHES = "this dashboard keeps no actors' branches"


class HostDocs(Docs):
    """The dashboard's (module doc): over its LiveDocs and AgentAPI (None: the server reaches no agents)."""

    def __init__(self, docs: "livedocs.LiveDocs", agents: Optional[AgentAPI] = None):
        self._docs, self._agents = docs, agents

    def _call(self, f, *args):
        try:
            return f(*args)
        except AppError:
            raise
        except (ValueError, OSError, AgentAPIError) as exc:     # livedocs.DocError is a ValueError
            raise _app_error(exc) from None

    @property
    def available(self) -> bool:
        return livedocs.AVAILABLE

    # -- the folders

    def listing(self, directory: str, root: str, since: Optional[float] = None) -> dict:
        return self._call(self._docs.listing, directory, root, since)

    def about(self, path: str, root: str) -> dict:
        return self._call(livedocs.about, path, root)

    def create(self, path: str, root: str, folder: bool = False) -> dict:
        return self._call(livedocs.create, path, root, folder)

    def files(self, directory: str, root: str) -> dict:
        return self._call(livedocs.file_list, directory, root)

    def resolve(self, path: str, root: str) -> str:
        return self._call(livedocs.resolve, path, root)

    # -- a file open

    def open(self, path: str, root: str, conn: str, client: int, hold: str = "merge") -> Joined:
        room, joined = self._call(self._docs.join, path, root, conn, client, hold)
        q = joined.queue

        def take(wait: float):
            try:
                item = q.get(timeout=wait)
            except queue.Empty:
                return []
            if item is None:
                return None
            out = [item]
            while True:                             # what else came meanwhile, sent with it
                try:
                    more = q.get_nowait()
                except queue.Empty:
                    return out
                if more is None:
                    q.put(None)                     # the end, after these
                    return out
                out.append(more)

        def close() -> None:
            try:
                room.leave(joined)
            finally:
                q.put(None)
        return Joined(take, close)

    def edit(self, path: str, root: str, conn: str, update: bytes) -> dict:
        return self._call(self._docs.edit, path, root, conn, update)

    def aware(self, path: str, root: str, conn: str, update: bytes) -> None:
        self._call(self._docs.aware, path, root, conn, update)

    def save(self, path: str, root: str) -> dict:
        return self._call(self._docs.save, path, root)

    def settle(self, path: str, root: str, conflict: str, take: str, text: Optional[str] = None,
               theirs: Optional[str] = None, mine: Optional[str] = None) -> dict:
        return self._call(self._docs.settle, path, root, conflict, take, text, theirs, mine)

    def clear_zone(self, path: str, root: str) -> dict:
        return self._call(self._docs.clear_zone, path, root)

    def hold(self, path: str, root: str, conn: str, how: str) -> dict:
        return self._call(self._docs.hold, path, root, conn, how)

    def state(self, path: str, root: str) -> dict:
        return self._call(self._docs.state, path, root)

    def view(self, path: str, root: str, channel: Optional[str] = None) -> str:
        return self._call(self._docs.view, path, root, channel)

    def put(self, path: str, root: str, seen: str, wanted: str, by: dict, how: str) -> dict:
        return self._call(self._docs.put, path, root, seen, wanted, by, how)

    # -- the actors

    def _branched(self, f):
        """`f()`, a call of the agents' branches (AgentAPI's workspaces), each refusal an AppError: none kept here
        (NotFound), a 404."""
        if self._agents is None:
            raise AppError(NO_BRANCHES, 404)

        def kept():
            try:
                return f()
            except NotFound:
                raise AppError(NO_BRANCHES, 404) from None
        return self._call(kept)

    def branches(self, root: str) -> List[dict]:
        if self._agents is None:
            return []
        try:
            return self._branched(lambda: self._agents.branches(root=root))
        except AppError as exc:
            if exc.status == 404:                    # none kept here: none listed
                return []
            raise

    def approve(self, session: str, on: bool) -> None:
        """Whether each change of the agent's branch waits for the reader (its group's list told: the agent layer's)."""
        self._branched(lambda: self._agents.set_approval(session, bool(on)))

    def decide(self, session: str, path: str, take: str) -> None:
        if take not in ("mine", "theirs"):
            raise AppError(f"take {take!r}: mine or theirs", 400)
        self._branched(lambda: self._agents.decide(session, path, take == "theirs"))

    def changes(self, gatherer: str, channel: str, path: str, since: float, cwd: str = "") -> dict:
        if self._agents is None:
            raise AppError("this dashboard reaches no agents", 404)
        return self._call(lambda: self._agents.file_changes(channel, path, since, group=gatherer, cwd=cwd))

    def writers(self, directories: List[str], since: float) -> Dict[str, List[dict]]:
        if self._agents is None:
            raise AppError("this dashboard reaches no agents", 404)
        return self._call(lambda: self._agents.writers(directories, since))

