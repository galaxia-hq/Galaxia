"""The live documents an agent's branch is merged into (DESIGN.md, "Two layers", rule 3: the agent layer reaches the
application only through what it is given): the files open in the application's Editor, each a document every page
editing it shares. The agent layer's branches (agent_layer/runtime/branches.py) merge what an agent changes on its
branch into its project's files -- into the document, where the file is open -- and hold there what the reader is to
settle. The application implements these (ag_dashboard/livedocs.py) and hands its documents in when it builds the
agent side (`build(live_updates, docs, ...)`).

    Documents        the files open: `document(path)`, a file's document, if it is open; `attach(branches)`, the
                     branches merged into them, which the documents tell and ask (MergedBranches)
    Document         one file open: its text, its conflict zone, its text replaced and saved, a branch's places
                     held in it (Held) and its lines marked, and one of those places settled by the reader
    MergedBranches   what the documents ask of the agents' branches (the agent layer's Branches implements it)
    DocumentError    why a file cannot be read, listed, opened or saved (a ValueError: the page is told it)
    Changing         the file changed while it was read: read it again later

What both sides take a file of text to be, and how both merge its lines, three ways (each module merges with these:
the disk into a document, a branch into its project):

    MAX_BYTES, TEMP        the largest file merged or opened; what a file being written is named first, beside it
    read(path)             the file's text and its signature (`signature`)
    syncs, both, hunks     where two changes of the same lines agree, and both changes at once where they do not meet
    guarded, theirs_guarded   whether lines, or a change to them, are among ranges of lines held (the conflict zone)

Standard library only.
"""

import difflib
import os
import stat
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Set, Tuple

MAX_BYTES = 2_000_000       # the largest file opened, or merged
TEMP = ".ag-edit"           # what a file being saved is written as first, beside it: not listed


class DocumentError(ValueError):
    """What the page is told: why a file cannot be listed, opened or saved."""


class Changing(Exception):
    """The file changed while it was read: read it again later."""


# -------------------------------------------------------------------------------------------- a file of text


def signature(st: os.stat_result) -> tuple:
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def read(path: str) -> Tuple[str, tuple]:
    """The file's text and its signature, read between two looks at it that agree."""
    try:
        before = os.stat(path)
    except FileNotFoundError:
        raise DocumentError(f"{path} does not exist") from None
    if not stat.S_ISREG(before.st_mode):
        raise DocumentError(f"{path} is not a file")
    if before.st_size > MAX_BYTES:
        raise DocumentError(f"{path} is too large to edit here ({before.st_size:,} bytes, limit {MAX_BYTES:,})")
    with open(path, "rb") as fh:
        raw = fh.read(MAX_BYTES + 1)
    after = os.stat(path)
    if signature(before) != signature(after):
        raise Changing()
    if len(raw) > MAX_BYTES:
        raise DocumentError(f"{path} is too large to edit here")
    if b"\0" in raw[:8192]:
        raise DocumentError(f"{path} is not a text file")
    try:
        return raw.decode("utf-8"), signature(after)
    except UnicodeDecodeError:
        raise DocumentError(f"{path} is not UTF-8 text") from None


# -------------------------------------------------------------------------------------------- merging lines


def hunks(base: List[str], new: List[str]) -> List[tuple]:
    """What `new` changed of `base`'s lines: (start, end, its lines there) of each change."""
    return [(i1, i2, new[j1:j2]) for t, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, base, new, autojunk=False).get_opcodes() if t != "equal"]


def both(base: List[str], mine: List[str], theirs: List[str]) -> Optional[List[str]]:
    """`base`'s lines with `mine`'s changes and `theirs`', if they change different lines of it (side by side is
    different); None if one changes a line the other does, or both put lines in at the same place."""
    ours, others = hunks(base, mine), hunks(base, theirs)
    for a1, a2, _ in ours:
        for b1, b2, _ in others:
            if a1 < b2 and b1 < a2 or a1 == a2 == b1 == b2 or (a1 == a2 and b1 < a1 < b2) or (b1 == b2 and a1 < b1 < a2):
                return None
    out, at = [], 0
    for i1, i2, new in sorted(ours + others, key=lambda h: (h[0], h[1])):
        out += base[at:i1] + new
        at = i2
    return out + base[at:]


def guarded(a1: int, a2: int, guard) -> bool:
    """Whether `mine`'s lines a1..a2 are in `guard`'s ranges (start, end) -- an empty range, a place between lines:
    whether it is inside one, not at its edge."""
    return any(a1 < g2 and g1 < a2 if a1 < a2 else g1 < a1 < g2 for g1, g2 in guard)


def theirs_guarded(was: List[str], ours: List[str], others: List[str], at: int, guard) -> bool:
    """Whether a change of `others`' to `was`'s lines is in `guard` -- `mine`'s lines, `ours` from line `at` of it: each
    of `was`'s lines where `ours` has it, after what `ours` changed before it."""
    mine = hunks(was, ours)
    for i1, i2, _ in hunks(was, others):
        shift = sum(len(new) - (h2 - h1) for h1, h2, new in mine if h2 <= i1)
        if guarded(at + i1 + shift, at + i2 + shift, guard):
            return True
    return False


def syncs(o: List[str], a: List[str], b: List[str]) -> List[Tuple[int, int, int, int]]:
    """Where `a` and `b`, each a change of `o`'s lines, both have `o`'s lines as they were: (start, end) of `o`'s,
    and where they start in `a` and in `b` -- in order, the last (the end of all three) empty. What lies between two
    is a place one or both changed."""
    ma = difflib.SequenceMatcher(None, o, a, autojunk=False).get_matching_blocks()
    mb = difflib.SequenceMatcher(None, o, b, autojunk=False).get_matching_blocks()
    out, i, j = [], 0, 0
    while i < len(ma) and j < len(mb):
        (oa, aa, na), (ob, bb, nb) = ma[i], mb[j]
        lo, hi = max(oa, ob), min(oa + na, ob + nb)
        if lo < hi:
            out.append((lo, hi, aa + lo - oa, bb + lo - ob))
        if oa + na < ob + nb:
            i += 1
        else:
            j += 1
    return out + [(len(o), len(o), len(a), len(b))]


# -------------------------------------------------------------------------------------------- the interface


@dataclass
class Held:
    """A place of a branch's change held in a document for the reader to settle: the document's lines from `start` to
    `end` (UTF-8 bytes of its text) kept, the base's there (`base`) and the branch's (`theirs`) beside them; `zone`,
    held as lines the pages are editing (the conflict zone); `agent`, whose and why -- the branches' own, kept with it
    and shown with it: {gatherer, channel, branch, session_id, path, approve, key, why}."""
    id: str
    start: int
    end: int
    base: str
    theirs: str
    zone: bool = False
    agent: Dict[str, Any] = field(default_factory=dict)


class Document(Protocol):
    """A file open in the Editor, as a branch's lines are merged into it. Its `lock` is held while they are."""

    lock: threading.RLock

    def content(self) -> str:
        """Its text now."""

    def unsaved(self) -> bool:
        """Whether its text has changes not written to the file."""

    def zone_lines(self, text: str) -> List[Tuple[int, int]]:
        """Its conflict zone (what the pages edited since it was opened) as ranges (start, end) of `text`'s lines."""

    def replace(self, text: str) -> None:
        """Its text made `text` -- only what differs changed, so what the pages typed around it stays -- and sent to
        every page."""

    def save(self) -> Dict[str, Any]:
        """Its text written to the file: its state. DocumentError: not now (the file changed in lines edited here)."""

    def show_branch(self, session: str, path: str, held: List[Held], marks: List[Tuple[int, int]],
                    by: Tuple[str, str]) -> None:
        """The places a branch holds in it (`held`: of the agent's session `session`, for its file `path` in the
        project), in place of those it held before -- one held before (by its id) keeping when it was first held, and,
        its lines the same, when it was shown -- and the branch's lines in it marked (`marks`: (start, end), UTF-8
        bytes) in the hue of the agent `by` (gatherer, channel), in place of its marks before. Sent to every page."""

    def settle_branch(self, held_id: str, take: str, text: Optional[str] = None, theirs: Optional[str] = None,
                      mine: Optional[str] = None) -> Tuple[Held, str]:
        """The place held whose id is `held_id` settled as the reader says -- "mine" (its lines kept), "theirs" (the
        branch's in their place), "both" (the branch's after them), "edited" (`text` in their place; `theirs` and
        `mine`, the lines the reader began from, still those there) -- and no longer held: (the place, the document's
        lines it had there, or `text`). DocumentError: settled already, or the lines changed since the reader began."""

    def restate(self) -> Dict[str, Any]:
        """Its state, sent to every page again, and answered."""


class MergedBranches(Protocol):
    """The agents' branches merged into the documents (the agent layer's Branches): told when a file opens, asked to
    settle a place of theirs held, and how many of their places wait in a file."""

    def opened(self, path: str) -> None:
        """The file `path` (a real path) opened: its branches' changes shown in it at once."""

    def settle(self, document: Document, held: Held, take: str, text: Optional[str] = None,
               theirs: Optional[str] = None, mine: Optional[str] = None) -> Dict[str, Any]:
        """A place a branch holds in `document`, settled by the reader (as Document's `settle_branch` takes it): the
        document's state."""

    def pending(self, path: str, folder: bool = False) -> int:
        """How many places of the branches' changes wait for the reader in the file `path` (a real path) -- or, a
        folder, in the files under it."""

    def waiting(self, path: str, folder: bool = False) -> Set[Tuple[str, str]]:
        """The agents (gatherer, channel) whose places wait in the file `path` -- or, a folder, in the files under
        it."""


class Documents(Protocol):
    """The files open in the Editor."""

    def document(self, path: str) -> Optional[Document]:
        """The file `path` (a real path), if it is open; None: it is not."""

    def attach(self, branches: MergedBranches) -> None:
        """The agents' branches merged into these documents, which they tell and ask from now on."""
