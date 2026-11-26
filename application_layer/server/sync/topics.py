"""The home as a stream that follows some of its fields alone sends it (home.watch's `topics`): the home with those
fields, and the changes to them -- made from the changes every stream shares (versions.py: each read's diff, made once),
not from a diff of their own.

    home_of(home, topics)        the home's fields `topics` alone, and `now`
    changes_of(changes, topics)  of the changes, those to the records under those fields, and of the home's own fields
                                 those -- what makes one such home the next

Each record of the home is held under one of its fields (records.py: a group under `gatherers`, an agent under its
group, so under `gatherers` too), so a change belongs to the field its record's path starts at; the home's own record
is every field's, its `set` and `unset` cut to those followed (a `put` of it whole, to those). The time it was read at,
`now`, is always followed: a change of it alone is quiet (patch.py's `quiet`), as for any stream."""

from typing import Collection, List, Optional

from .records import HOME, PATHS


def topic(kind: str) -> Optional[str]:
    """The home's field a record of `kind` is held under; None for the home's own record (or no such kind)."""
    path = PATHS.get(kind)
    return path[0][0] if path else None


def home_of(home: dict, topics: Collection[str]) -> dict:
    """The home's fields `topics` alone, and `now`, in its order."""
    keep = set(topics) | {"now"}
    return {f: v for f, v in home.items() if f in keep}


def changes_of(changes: List[dict], topics: Collection[str]) -> List[dict]:
    """The changes that make one home of the fields `topics` (`home_of`) the next: those to the records held under
    them, and the home's own change cut to them."""
    keep = set(topics) | {"now"}
    out = []
    for c in changes:
        if c.get("kind") != HOME.name:
            if topic(c.get("kind")) in keep:
                out.append(c)
            continue
        if "put" in c:
            out.append({**c, "put": home_of(c["put"], topics) if isinstance(c["put"], dict) else c["put"]})
            continue
        cut = {"kind": c["kind"], "id": c["id"]}
        given = {f: v for f, v in (c.get("set") or {}).items() if f in keep}
        gone = [f for f in c.get("unset") or () if f in keep]
        if given:
            cut["set"] = given
        if gone:
            cut["unset"] = gone
        if given or gone:
            out.append(cut)
    return out
