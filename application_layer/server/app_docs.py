"""The host's files shared live, as an app whose manifest asks `docs` is given them (Host.docs(); DESIGN.md, "The
host's shared files"): each file open is one document (a CRDT's, Yjs's) that every page editing it holds a copy of,
the file on disk one more of its editors -- what an actor or anything else writes to it merged in as it lands, three
ways, around what the pages typed and did not save; the lines the pages edited since the file was opened (its conflict
zone) asked about, not merged into. An actor's change can be put into an open file through an app, and what an actor
changed of a file lately can be read. One copy of each, whichever app shows it: two apps (or two pages) with a file
open edit the same document.

Only an app run in the host's own process is given it (an app in its own process: AppError), and only one whose
manifest asks it (`[capabilities] docs = true`). Paths are absolute, each under the `root` it is asked with (the
folder a panel shows): one outside it is refused. Every method raises AppError for what it refuses: the file is not
text, is too large, has changed meanwhile, ...

    the folders     listing(dir, root), about(path, root), create(path, root, folder), files(dir, root),
                    resolve(path, root)
    a file open     open(path, root, conn, client, hold) -> Joined; edit, aware, save, settle, clear_zone, hold, state
    an actor's      view(path, root, channel) -> text; put(path, root, seen, wanted, by, how): an actor's change put
    change          into the file -- "live", at once (written to the file too), what meets the lines the pages are
                    editing held for them; or "propose", each change held for them to accept or reject (accepted,
                    written to the file) -- `view` then the text with that actor's proposals in. A file no page has
                    open is opened for them, and stays open while what was put in waits for a page to settle it
    actors          changes(gatherer, channel, path, since, cwd); writers(dirs, since)

What a stream of an open file sends (Joined.take), each (name, value):

    init     {epoch, update (the document, a Yjs update, base64), sv (its state vector), aware (the other pages'
             cursors, y-protocols awareness updates, base64)}: first, and again once the stream is taken up again
    update   {update, disk}: another page's edit, or (disk) the file's own change on disk, merged in
    aware    {update}: another page's cursor
    left     {client}: a page gone
    state    the file's state, after each edit, any page's and the disk's: {dirty, missing, error, changed, saved,
             pages, now, hold, asking, conflicts: [{id, from, to (UTF-16), base, theirs, at, since, zone, asked, agent}],
             zone: [[from, to]...], marks: [{from, to, gatherer, channel}]} -- a conflict's `agent`: an actor's change
             put in and held (`put`, and `why` -- "approve", a proposal; "zone", lines the pages are editing); `asked`:
             the file's change, asked about as a page holds it "ask"; `marks`, the lines actors put in live
    failed   {error}: it could not be opened

The server's (HostDocs): livedocs.py's documents, and of the agents -- an agent's changes to a file and who changed
which -- what Chat's backend makes (an actor's changes: chat_turns.py) and AgentAPI answers (`writers`), for an app
whose manifest asks `docs`, run in the server's own process (app_host.py's Bound.docs). Each refusal of theirs an AppError; the same calls the page made of the
platform's routes before the Editor became an app.
"""

import queue
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from galaxia.agents.protocols.agent_api import Handlers as AgentAPI
from galaxia.agents.model.errors import AgentAPIError

from . import chat_turns, livedocs
from .app_backend import AppError


@dataclass
class Joined:
    """A page's hold on an open file: `take(wait)` the events for it, within `wait` seconds ([] none yet, None: the
    end -- another stream of the same page took its place), as Response.stream takes them; `close()` once it is over,
    the page gone (its cursor removed from the others')."""
    take: Callable[[float], Optional[List[Tuple[str, Any]]]]
    close: Callable[[], None]


class Docs(ABC):
    """The host's files shared live (module doc)."""

    @property
    @abstractmethod
    def available(self) -> bool:
        """Whether files can be opened for editing here at all (the host has what it needs: pycrdt)."""

    # -- the folders

    @abstractmethod
    def listing(self, directory: str, root: str, since: Optional[float] = None) -> dict:
        """The folder's entries: {dir, entries: [{name, dir, size, mtime, pages (open in how many), dirty, conflicts,
        proposed (actors' proposals waiting in it, open by a page or not: a folder's, in the files in it), pending (0:
        agent branches were removed), writers: [{gatherer, channel, at, how}], waiting (the actors whose changes to it
        wait for the reader: a proposal, a conflict): [{gatherer, channel}]}], more}, ... `since`: the writers since
        then (seconds; none: the last half hour)."""

    @abstractmethod
    def about(self, path: str, root: str) -> dict:
        """What the file is: {path, real (links followed), name, kind (text, image, pdf, audio, video, other), type
        (its media type), size, mtime, text (whether it opens to edit)}."""

    @abstractmethod
    def create(self, path: str, root: str, folder: bool = False) -> dict:
        """A new empty file -- or folder -- the folders above it made too: {path, dir}; refused where anything is."""

    @abstractmethod
    def files(self, directory: str, root: str) -> dict:
        """The files under the folder, as paths from it (git's list in a git project): {dir, files, more, git}."""

    @abstractmethod
    def resolve(self, path: str, root: str) -> str:
        """The path with its links followed, refused unless it is under `root`."""

    # -- a file open

    @abstractmethod
    def open(self, path: str, root: str, conn: str, client: int, hold: str = "zone") -> Joined:
        """The file opened by a page (`conn`: its id, `client`: its document's Yjs client id): its events (module
        doc). The same page opening it again takes the place of its stream before. `hold`: how it takes the file's
        changes on disk -- "zone" (merged in, but for the lines the pages are editing: the conflict zone), "ask" (each one
        asked about) or "never" (each merged in, the zone too)."""

    @abstractmethod
    def hold(self, path: str, root: str, conn: str, how: str) -> dict:
        """How the page takes the file's changes on disk from now ("zone", "ask" or "never", as `open`'s) -> its
        state: the file's taken as the strictest of its pages' holds."""

    @abstractmethod
    def state(self, path: str, root: str) -> dict:
        """The open file's state, as its streams send it (module doc)."""

    @abstractmethod
    def view(self, path: str, root: str, channel: Optional[str] = None) -> str:
        """The file's text, as the pages have it -- with the proposals of the actor `channel` in, each in place of its
        lines. A file no page has open is opened for it (and closed again as one its last page left)."""

    @abstractmethod
    def put(self, path: str, root: str, seen: str, wanted: str, by: Dict[str, Any], how: str) -> dict:
        """An actor's change to the file: `wanted`, the whole text as it wants it, made of `seen` (its `view`: with
        its own proposals in, for "propose") -- merged onto what changed meanwhile, refused where that meets it. `by`:
        who it is ({channel, gatherer, ...}, kept on what is held: a conflict's `agent`). `how`: "live" or "propose"
        (module doc) -> {landed (changes put in), held, proposed (conflict ids), state}. A file no page has open is
        opened for it, and stays open while what it holds waits for a page to settle it."""

    @abstractmethod
    def edit(self, path: str, root: str, conn: str, update: bytes) -> dict:
        """A page's edit (a Yjs update) applied, and sent on to the other pages -> the file's state."""

    @abstractmethod
    def aware(self, path: str, root: str, conn: str, update: bytes) -> None:
        """A page's cursor (a y-protocols awareness update), sent on to the others."""

    @abstractmethod
    def save(self, path: str, root: str) -> dict:
        """The document written to the file (its own change on disk taken in first) -> its state."""

    @abstractmethod
    def settle(self, path: str, root: str, conflict: str, take: str, text: Optional[str] = None,
               theirs: Optional[str] = None, mine: Optional[str] = None) -> dict:
        """A conflict settled: take "mine" (the document's lines kept), "theirs" (the file's, or the actor's, put in
        their place), "both", or "edited" (`text`, made of `theirs` against `mine`, refused if either changed since)
        -> the file's state."""

    @abstractmethod
    def clear_zone(self, path: str, root: str) -> dict:
        """The conflict zone cleared: its lines the file's to change, as any other -> the file's state."""

    # -- the actors

    @abstractmethod
    def changes(self, gatherer: str, channel: str, path: str, since: float, cwd: str = "") -> dict:
        """What the actor changed of the file since `since`: {changes: [{at, via, asked, kinds, changed, error,
        blocks}]} -- each block as the platform's Chat shows a file's: {t: "diff", old, new, ...} -- or {error}."""

    @abstractmethod
    def writers(self, directories: List[str], since: float) -> Dict[str, List[dict]]:
        """Who changed each entry of the folders since `since`, as ag's hooks found each tool call did on disk: by
        entry name, [{gatherer, channel, at, how}], the latest first."""


def _app_error(exc: Exception) -> AppError:
    return AppError(str(exc), 400)


class HostDocs(Docs):
    """The platform's (module doc): over its LiveDocs and AgentAPI (None: the server reaches no agents) -- an actor's
    changes to a file Chat's backend's, asked through the app host (`host`; None: none to ask)."""

    def __init__(self, docs: "livedocs.LiveDocs", agents: Optional[AgentAPI] = None, host: Any = None):
        self._docs, self._agents, self._host = docs, agents, host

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

    def open(self, path: str, root: str, conn: str, client: int, hold: str = "zone") -> Joined:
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

    def changes(self, gatherer: str, channel: str, path: str, since: float, cwd: str = "") -> dict:
        if self._host is None:
            raise AppError("this platform hosts no Chat to ask an actor's changes of", 404)
        got = chat_turns.changes(self._host, gatherer, channel, path, since, cwd)      # (a turn's: Chat's backend's)
        if set(got) == {"error"}:
            raise AppError(str(got["error"]), 502)
        return got

    def writers(self, directories: List[str], since: float) -> Dict[str, List[dict]]:
        if self._agents is None:
            raise AppError("this platform reaches no agents", 404)
        return self._call(lambda: self._agents.writers(directories, since))

