"""The files a conversation names, and which of them changed on disk since a moment (DESIGN.md "Steps 16-21", 3.6:
the change notices -- the `files_changed` context source's, before it ag's file poller's, whose rules these are):

    names_in(text)                  the path-like names in a text, in order (kept, by the text: a long session's texts
                                    are asked about again and again)
    resolve(root, name)             `name` as an existing file under `root` (absolute, or relative to it), relative to
                                    `root`; None: none -- or one rules.json leaves out (under a hidden folder,
                                    `__pycache__`, `node_modules`), or a symbolic link
    mentioned(root, names, limit)   the existing files under `root` that `names` name, each once, in the order first named
    changed_files(root, paths, since, limit)
                                    (path, mtime) of those modified after `since`, oldest change first
    notice(subject, what, timestamp, source, cwd)
                                    an `environment_update` event, as a policy shows one: {type, id, payload, text,
                                    properties} -- its id the source, the subject and the moment, so the same change
                                    found twice is stored once

Files are named the way the agent refers to them: relative to the directory (`notes.txt`, `src/a.py`). That is the
notice's `subject`, what a policy matches against the conversation; its `what` says what happened in words: "File
notes.txt was changed on disk". Standard library only."""

import os
import re
import threading
from typing import Dict, Iterable, List, Optional, Tuple

from galaxia.utils.files import rules

ENVIRONMENT_UPDATE = "environment_update"
#: Its properties: which source found it (the poller's name before, kept so a change found by both is one event), and
#: the directory its subject is relative to.
POLLER, CWD = "poller", "cwd"
#: How far before `since` it looks (seconds): a file's mtime comes from the kernel's coarse clock, which can lag
#: `time.time()` by a jiffy, so a change made just after an ask can carry an mtime just before its mark.
LOOKBACK = 0.05
#: Path-like names in a text: with a slash, or a name with an extension.
PATH = re.compile(r"[~\w.\-/]*/[\w.\-/]+|[\w\-][\w.\-]*\.[A-Za-z0-9]{1,12}\b")
#: The most files watched for one conversation; names past it, in the order the conversation gives them, are not.
WATCHED = 5000
#: The most changes told in one answer: a mass change (a checkout, a build) costs a bounded number of events.
LIMIT = 500

_FOUND: Dict[str, Tuple[str, ...]] = {}
_FOUND_CHARS = [0]
_FOUND_LOCK = threading.Lock()
KEPT_CHARS = 64 << 20


def names_in(text: Optional[str]) -> List[str]:
    """The path-like names in `text`, in order."""
    text = text or ""
    got = _FOUND.get(text)
    if got is None:
        got = tuple(n for n in (m.rstrip(".") for m in PATH.findall(text)) if n)
        with _FOUND_LOCK:
            if _FOUND_CHARS[0] + len(text) > KEPT_CHARS:
                _FOUND.clear()
                _FOUND_CHARS[0] = 0
            if text not in _FOUND:
                _FOUND[text] = got
                _FOUND_CHARS[0] += len(text)
    return list(got)


def resolve(root: str, name: str) -> Optional[str]:
    path = os.path.normpath(os.path.join(root, os.path.expanduser(name)))
    rel = os.path.relpath(path, root)
    if rel.startswith(os.pardir) or rel == os.curdir:
        return None                                  # not under the directory
    if any(p.startswith(".") or p in rules.SKIP_NAMES for p in rel.split(os.sep)[:-1]):
        return None
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    return rel


def mentioned(root: str, names: Iterable[str], limit: int = WATCHED) -> List[str]:
    """The existing files under `root` that `names` name -- by an absolute path, or one relative to `root` -- as paths
    relative to `root`, each once, in the order first named; at most `limit`."""
    found, seen = [], set()
    if not root or not os.path.isdir(root):
        return found
    root = os.path.abspath(root)
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        rel = resolve(root, name)
        if rel is not None and rel not in found:
            found.append(rel)
            if len(found) >= limit:
                return found
    return found


def mentioned_files(root: str, texts: Iterable[str], limit: int = WATCHED) -> List[str]:
    """`mentioned`, of the names in `texts`."""
    return mentioned(root, (n for text in texts for n in names_in(text)), limit)


def changed_files(root: str, paths: Iterable[str], since: float, limit: int = LIMIT) -> List[Tuple[str, float]]:
    """`(path, mtime)` for each of `paths` (relative to `root`) modified after `since` (seconds since the epoch),
    oldest change first; at most `limit` of them. A file gone or unreadable is skipped."""
    found = []
    if not root or since is None:
        return found
    root = os.path.abspath(root)
    for rel in paths:
        try:
            mtime = os.stat(os.path.join(root, rel)).st_mtime
        except OSError:
            continue
        if mtime > since:
            found.append((rel, mtime))
    found.sort(key=lambda x: x[1])
    return found[:limit]


def notice(subject: str, what: str, timestamp, source: str = "", poller: str = "", cwd: str = "") -> dict:
    """An environment_update event (module doc): payload {"subject", "what", "timestamp", "source"}."""
    properties = {k: v for k, v in ((POLLER, poller), (CWD, cwd)) if v}
    return {"type": ENVIRONMENT_UPDATE, "id": f"environment_update:{source}:{subject}@{timestamp}",
            "payload": {"subject": subject, "what": what, "timestamp": timestamp, "source": source},
            "properties": properties, "text": f"{subject}: {what}" if what else subject}


def changes(root: str, names: Iterable[str], since: Optional[float], poller: str = "file_changes",
            limit: int = LIMIT, watched: int = WATCHED) -> List[dict]:
    """The notices of the files under `root` that `names` name, changed since `since` (none the first time: no earlier
    moment) -- as ag's file poller made them, the same events: its source `file_changes:<root>`, its id `poller`."""
    if since is None or not root:
        return []
    root = os.path.abspath(root)
    source = f"file_changes:{root}"
    return [notice(path, f"File {path} was changed on disk", round(mtime, 3), source=source, poller=poller, cwd=root)
            for path, mtime in changed_files(root, mentioned(root, names, watched), since - LOOKBACK, limit)]
