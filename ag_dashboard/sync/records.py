"""The home as records, each known by what it is: what a patch of the home names (patch.py).

A record is a part of the home reached from it through fields that hold records: a list, each item keyed by a field
of its own, or a map, each value keyed by its key there. Its *kind* says which field (`HOME`); its *id* is the keys on
the way to it, so ["demo"] is the group demo and ["demo", "5f0c..."] its agent 5f0c.... The home itself is the one
record of kind "home", id [].

    home         the home's own fields: `now`, `hiding`, `titles`, `gatherer_folders`, ...
      group      a group (`gatherers`), by its name
        agent    an agent of the group (`agents`), by its channel
        app      an app instance's open notifications (`apps`), by the instance
          notice one of them (`notices`), by its id
      folders    a group's folders and what is filed in them (`folders`), by the group
        folder   one of them (`folders`), by its id
      tasks      a group's tasks and what is in each (`tasks`), by the group
        task     one of them (`tasks`), by its id
      saved      a group's actors saved (`saved`), by the group: {channel: when}
      seen       when the reader last looked at a group's actors (`seen`), by the group: {channel: last}
      harness    what the page shows of a harness (`harness_info`), by its name
      app_group  the group an open app is in (`app_groups`), by the instance: the group's name
      shell      a shell open (`shells`), by its id
      branch     an agent's branch (`branches`), by its worktree
      app_request an agent's asking to install an app (`app_requests`), by its id

A record's *own* fields are its fields, those that hold records given as the records' keys, in order: a group's own
`agents` is its agents' channels. A field that holds records may hold None instead (`seen` before any look was kept).

What can't be keyed so -- a list with an item that is not a dict, has no key or one another item has too, a key that is
neither a string nor a whole number -- is no record of parts: the record holding it changes only whole (patch.py).
"""

from typing import Dict, List, Optional, Tuple


class Kind:
    """Records of one kind: their name, how each is keyed where they are held -- `key`, the field of each item of a
    list; None, a map's keys -- and the fields of each that hold records again (`holds`)."""

    def __init__(self, name: str, key: Optional[str] = None, holds: Optional[Dict[str, "Kind"]] = None):
        self.name = name
        self.key = key
        self.holds = holds or {}


HOME = Kind("home", holds={
    "gatherers": Kind("group", "name", {
        "agents": Kind("agent", "channel"),
        "apps": Kind("app", None, {"notices": Kind("notice", "id")}),
    }),
    "folders": Kind("folders", None, {"folders": Kind("folder", "id")}),
    "tasks": Kind("tasks", None, {"tasks": Kind("task", "id")}),
    "saved": Kind("saved"),
    "seen": Kind("seen"),
    "harness_info": Kind("harness"),
    "app_groups": Kind("app_group"),
    "shells": Kind("shell", "id"),
    "branches": Kind("branch", "worktree"),
    "app_requests": Kind("app_request", "id"),
})


def _paths(kind: Kind, path: Tuple, found: dict) -> dict:
    if kind.name in found:
        raise ValueError(f"two kinds named {kind.name!r}: a change names its kind")
    found[kind.name] = path
    for field, inner in kind.holds.items():
        _paths(inner, path + ((field, inner),), found)
    return found


#: Each kind's way from the home: (field, kind) at each step, as many as its records' ids have keys.
PATHS: Dict[str, Tuple[Tuple[str, Kind], ...]] = _paths(HOME, (), {})


def table() -> List[dict]:
    """The kinds as the page's copy of them is checked against (frontend/src/core/api/home-patch.ts): each kind's
    name, key, and the field of its parent kind it is held in."""
    out = []

    def walk(kind: Kind, parent: Optional[str], field: Optional[str]) -> None:
        out.append({"kind": kind.name, "key": kind.key, "parent": parent, "field": field})
        for name, inner in kind.holds.items():
            walk(inner, kind.name, name)
    walk(HOME, None, None)
    return out


def is_key(key) -> bool:
    """Whether a value can key a record: a string or a whole number (JSON's, so no True or False)."""
    return isinstance(key, (str, int)) and not isinstance(key, bool)


def keyed(kind: Kind, held) -> Optional[dict]:
    """The records a field holds, {key: record} in their order; None when what it holds can't be keyed (module doc)."""
    if kind.key is None:
        return held if isinstance(held, dict) else None
    if not isinstance(held, list):
        return None
    out = {}
    for item in held:
        if not isinstance(item, dict) or kind.key not in item:
            return None
        key = item[kind.key]
        if not is_key(key) or key in out:
            return None
        out[key] = item
    return out


def parts(kind: Kind, value) -> Optional[Tuple[dict, Dict[str, dict]]]:
    """A record's own fields (module doc) and the records each of its fields holds, {field: {key: record}}; None for
    a value that is no record of parts: not a dict, or holding what can't be keyed."""
    if not isinstance(value, dict):
        return None
    own, held = {}, {}
    for field, got in value.items():
        inner = kind.holds.get(field)
        if inner is None or got is None:
            own[field] = got
            continue
        records = keyed(inner, got)
        if records is None:
            return None
        own[field] = list(records)
        held[field] = records
    return own, held
