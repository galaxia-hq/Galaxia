"""The home sent to the page as patches (DESIGN.md, stage 6): whole once, then only the records that changed.

    records.py   the home as records, each known by its kind and id: a group by its name, an agent by its group and
                 channel, the home's lists by their items' ids
    patch.py     `diff(old, new)`, the changes between two homes, and `apply(home, changes)`, which makes the one from
                 the other exactly (the front end's copy: frontend/packages/protocol/src/home-patch.ts)
    versions.py  `Version`, a read of the home as the streams send it, its changes from each read before made once
    topics.py    the home of some of its fields alone, and the changes to them, for a stream that follows those
                 (home.watch's `topics`): cut from the changes every stream shares

The stream (api/stream.py) sends a page `home` -- the whole home, with `v`, its read's version -- then `home-patch`
{v, base, changes} for each read that changes it: the changes from the read it sent last (`base`). A page that has
another reopens the stream, which sends it the whole home again.
"""

from .patch import PatchError, apply, diff, quiet
from .records import HOME, Kind
from .topics import changes_of, home_of
from .versions import Version

__all__ = ["HOME", "Kind", "PatchError", "Version", "apply", "changes_of", "diff", "home_of", "quiet"]
