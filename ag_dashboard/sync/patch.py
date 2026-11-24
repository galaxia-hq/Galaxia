"""Patches between two versions of the home: the records that changed (records.py), each once.

    diff(old, new)        the changes that make `old` `new`
    apply(home, changes)  `home` with them made: `new` exactly, its lists in their order -- and a record's fields in
                          theirs, but where their order alone changed (JSON's objects have none)
    quiet(changes)        whether they change nothing but the time the home was read at (`now`)

A change names its record by its kind and id, and is one of

    {"kind", "id", "set": {field: value}, "unset": [field]}    some of its own fields, each new or changed (`set`),
                                                               or gone (`unset`): either may be left out
    {"kind", "id", "put": value}                               the record whole, all it holds in it: one new, one
                                                               whose own fields `set` would leave in another order (a
                                                               field new among the others), or one that is no record
                                                               of parts (records.py)
    {"kind", "id", "delete": true}                             gone, all it holds with it

A field that holds records is set to their keys (records.py: the record's own fields), so the records it holds and their
order are its own: one new is put, one gone deleted, one changed has its own change. `apply` keeps what no change
reached as it was -- the same objects -- and changes neither `home` nor `changes`.

Both homes are as JSON has them (their keys strings, their lists lists): what the page has.
"""

from typing import List

from .records import HOME, PATHS, Kind, is_key, keyed, parts


class PatchError(ValueError):
    """Changes that don't fit the home they are applied to: made from another, or not made by `diff`."""


def diff(old: dict, new: dict) -> List[dict]:
    """The changes that make the home `old` `new` (module doc): none, for the same."""
    changes: List[dict] = []
    _compare(HOME, [], old, new, changes)
    return changes


def _compare(kind: Kind, rid: list, old, new, out: List[dict]) -> None:
    if old == new:
        return
    was, now = parts(kind, old), parts(kind, new)
    if was is None or now is None or not _same_order(was[0], now[0]):
        out.append({"kind": kind.name, "id": rid, "put": new})
        return
    (old_own, old_held), (new_own, new_held) = was, now
    change = {"kind": kind.name, "id": rid}
    changed = {f: v for f, v in new_own.items() if f not in old_own or old_own[f] != v}
    gone = [f for f in old_own if f not in new_own]
    if changed:
        change["set"] = changed
    if gone:
        change["unset"] = gone
    if changed or gone:
        out.append(change)
    for field, inner in kind.holds.items():
        olds, news = old_held.get(field, {}), new_held.get(field, {})
        for key, value in news.items():
            if key in olds:
                _compare(inner, rid + [key], olds[key], value, out)
            else:
                out.append({"kind": inner.name, "id": rid + [key], "put": value})
        for key in olds:
            if key not in news:
                out.append({"kind": inner.name, "id": rid + [key], "delete": True})


def _same_order(old_own: dict, new_own: dict) -> bool:
    """Whether `apply` gives the record's fields in their new order: those it keeps in the order they had, those new
    after them."""
    return [f for f in old_own if f in new_own] + [f for f in new_own if f not in old_own] == list(new_own)


def quiet(changes: List[dict]) -> bool:
    """Whether the changes change nothing but `now`, the time the home was read at: no change for a page to be sent."""
    return all(c.get("kind") == "home" and set(c) == {"kind", "id", "set"} and set(c["set"]) <= {"now"}
               for c in changes)


class _Node:
    """A record the changes reach: its own change, if it has one, and the records under it they reach, by field and
    key."""

    __slots__ = ("change", "under")

    def __init__(self):
        self.change = None
        self.under = {}

    def deleted(self) -> bool:
        return self.change is not None and self.change.get("delete") is True

    def put(self) -> bool:
        return self.change is not None and "put" in self.change


def _placed(changes: List[dict]) -> _Node:
    """The changes, each at its record's place under the home's."""
    if not isinstance(changes, list):
        raise PatchError("changes are a list")
    top = _Node()
    for change in changes:
        if not isinstance(change, dict):
            raise PatchError(f"a change is an object: {change!r}")
        kind, rid = change.get("kind"), change.get("id")
        path = PATHS.get(kind) if isinstance(kind, str) else None
        if path is None:
            raise PatchError(f"no kind {change.get('kind')!r}")
        if not isinstance(rid, list) or len(rid) != len(path) or not all(is_key(k) for k in rid):
            raise PatchError(f"{change['kind']}: no id {rid!r}")
        node = top
        for (field, _kind), key in zip(path, rid):
            node = node.under.setdefault(field, {}).setdefault(key, _Node())
        if node.change is not None:
            raise PatchError(f"{change['kind']} {rid!r} changed twice")
        what = [w for w in ("set", "unset", "put", "delete") if w in change]
        if not what or ("put" in what or "delete" in what) and len(what) > 1:
            raise PatchError(f"{change['kind']} {rid!r}: set and unset, put, or delete")
        if "delete" in what and change["delete"] is not True or "set" in what and not isinstance(change["set"], dict) \
                or "unset" in what and not isinstance(change["unset"], list):
            raise PatchError(f"{change['kind']} {rid!r}: not a change")
        node.change = change
    return top


def apply(home: dict, changes: List[dict]):
    """`home` with `changes` made (module doc): a PatchError for changes that don't fit it."""
    top = _placed(changes)
    if top.deleted():
        raise PatchError("the home deleted")
    return _rebuilt(HOME, home, top)


def _rebuilt(kind: Kind, value, node: _Node):
    """The record `value` with the changes at `node` and under it made."""
    if node.put():
        if node.under:
            raise PatchError(f"{kind.name}: put whole, and changed under")
        return node.change["put"]
    if node.change is None and not node.under:
        return value
    if not isinstance(value, dict):
        raise PatchError(f"{kind.name}: no record of parts to change")
    setting = node.change.get("set", {}) if node.change else {}
    unsetting = node.change.get("unset", []) if node.change else []
    out = {f: v for f, v in value.items() if f not in unsetting}
    out.update(setting)                          # a field there keeps its place; one new comes last
    for field, inner in kind.holds.items():
        under = node.under.get(field, {})
        if field not in setting and not under:
            continue
        if field in unsetting or field in setting and setting[field] is None:     # gone, or none: what it held too
            if field in setting and field in unsetting or any(not sub.deleted() for sub in under.values()):
                raise PatchError(f"{kind.name}'s {field}: gone, and changed")
            continue
        held = value.get(field)
        olds = {} if held is None else keyed(inner, held)
        if olds is None:
            raise PatchError(f"{kind.name}'s {field}: not records")
        if field in setting:
            keys = setting[field]
            if not isinstance(keys, list) or not all(is_key(k) for k in keys) or len(set(keys)) != len(keys):
                raise PatchError(f"{kind.name}'s {field}: not keys {keys!r}")
        else:
            if held is None:
                if any(not sub.deleted() for sub in under.values()):
                    raise PatchError(f"{kind.name}'s {field}: none to change")
                continue
            keys = [k for k in olds if not (k in under and under[k].deleted())]
        listed = set(keys)
        for key, sub in under.items():
            if (key in listed) == sub.deleted():
                raise PatchError(f"{inner.name} {key!r}: " + ("deleted, and kept" if sub.deleted() else "not kept"))
        items = []
        for key in keys:
            sub = under.get(key)
            if key in olds:
                items.append((key, olds[key] if sub is None else _rebuilt(inner, olds[key], sub)))
            elif sub is not None and sub.put():
                items.append((key, _rebuilt(inner, None, sub)))
            else:
                raise PatchError(f"{inner.name} {key!r}: none such")
        out[field] = dict(items) if inner.key is None else [item for _, item in items]
    return out
