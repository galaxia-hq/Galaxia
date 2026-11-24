"""The home sent to the page as patches (DESIGN.md, stage 6): whole once, then only the records that changed.

    records.py   the home as records, each known by its kind and id: a group by its name, an agent by its group and
                 channel, the home's lists by their items' ids
    patch.py     `diff(old, new)`, the changes between two homes, and `apply(home, changes)`, which makes the one from
                 the other exactly (the page's copy: frontend/src/core/api/home-patch.ts)
"""

from .patch import PatchError, apply, diff, quiet
from .records import HOME, Kind

__all__ = ["HOME", "Kind", "PatchError", "apply", "diff", "quiet"]
