"""Organization: everything > folders of groups > groups > folders in a group > agents (DESIGN.md, "AgentAPI"), done
with today's code until stage 3 moves it into the agent layer: groups made, moved, merged and split (ag_dashboard's
groups.py, and sessions.py's `new_gatherer`), the folders in a group (folders.py) and the folders of groups
(gatherer_folders.py).

A node of the tree is named by its id (types.py's Node): "all", "groups:<id>", "group:<name>", "folder:<id>". A folder
in a group is found by its group as well, today: the caller says which (`group`). Each change rings every open page's
list once it is made. A command whose answer the page reads answers today's: `make_group` the group made,
`make_folder` the new folder's id, `close_folder` the agents left open, a change of groups what it moved. Today's
refusals -- a FolderError, a GroupError, a SessionError: ValueErrors -- are Refused, their text the reason. A change
of groups reads the application's records and tells it what it did through the application's side the parts hold
(application.py: groups.py's `Groups`).

Transitional calls (DESIGN.md's table), what today's routes answer until the stage that removes them:

    folders_in_groups(), folders_of_groups(), places()   the tree as the home has it, in today's shapes (stage 6)
    move_plan(...), merge_plan(...)       what a move or a merge would do, for the page to ask first (stage 6)
    place_group(group, to, ...)           a group put in another group's folder, keeping its own (stage 3)
    delete_folder(folder), reopen_folder(folder)    what AgentAPI has no call for yet (stage 3)
    groups_op(body)                       what `ag groups` asks, done by group_admin.py (stage 7)
"""

import contextlib
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from galaxia.agents.coordination import folders, gatherer_folders, group_admin, groups as today_groups
from galaxia.agents.log import data
from galaxia.agents.runtime import sessions

from galaxia.agents.model.errors import Invalid, Refused
from galaxia.agents.model.types import AgentId, NodeKind, Version
from .parts import AgentParts
from .today import today_errors

ALL, OF_GROUPS, GROUP, FOLDER = NodeKind.ALL.value, NodeKind.GROUPS.value, NodeKind.GROUP.value, NodeKind.FOLDER.value


@contextlib.contextmanager
def _refused():
    """today_errors, and today's other refusals (a ValueError: a folder's, a group's): Refused, the reason its text."""
    try:
        with today_errors():
            yield
    except ValueError as exc:
        raise Refused(str(exc)) from exc


def _node(node: str) -> Tuple[str, Any]:
    """A node by its id -> (its kind, what names it there): ("all", None), ("groups", 3), ("group", "g"), ("folder", 7).
    A folder's number left as given where it is none: today's code refuses it, saying so."""
    kind, _, ref = str(node).partition(":")
    if kind == ALL and not ref:
        return ALL, None
    if kind == GROUP:
        return GROUP, ref
    if kind in (OF_GROUPS, FOLDER):
        try:
            return kind, int(ref)
        except ValueError:
            return kind, ref
    raise Invalid(f"no node {node!r}: all, groups:<id>, group:<name> or folder:<id>")


def _folder_number(node: Optional[str]) -> Any:
    """The number of a folder in a group, by its node ("folder:<id>"); None for none."""
    if node is None:
        return None
    kind, ref = _node(node)
    if kind != FOLDER:
        raise Invalid(f"{node!r} is not a folder in a group: folder:<id>")
    return ref


def _owner(group: Optional[str], parent: Tuple[Any, Any]) -> str:
    """The group a folder in a group is in: `group`, or the group the node `parent` is ("group:<name>")."""
    kind, ref = parent
    if kind == GROUP:
        if group is not None and group != ref:
            raise Invalid(f"a folder of {group} stays in {group}: `move` takes what is in it to {ref}")
        return ref
    return group or ""


def _ring(parts: AgentParts) -> None:
    """Every open page's list read again: what it shows of the tree changed."""
    parts.hub.ring(None, what="list")


class OrganizationCalls:
    parts: AgentParts
    _version: Callable[[], Version]                         # LocalAgentAPI's

    def _groups(self) -> today_groups.Groups:
        """The changes of groups, with the application's side the parts hold."""
        return today_groups.Groups(self.parts.application)

    # -- groups --------------------------------------------------------------------------------------------------------

    def make_group(self, name: str, *, as_title: bool = False, under: Optional[str] = None) -> Dict[str, Any]:
        """A new group, made by `ag new` -> {group: its name, title}: named `name`, its title that name (sessions.py's
        `new_gatherer`), Refused for a name ag does not take, or one a group has. `as_title`: `name` is what the reader
        calls it -- the group named after it as ag takes a name, one no group has, `name` kept as its title where that
        differs -- put in the folder of groups `under` (None: at the list's top), and the list rung (groups.py's
        `make`)."""
        if not as_title:
            if under is not None:
                raise Invalid("a group goes in a folder of groups as it is made only when named after a title")
            with _refused():
                made = sessions.new_gatherer(name)
            return {"group": made["name"], "title": made["name"]}
        kind, ref = (ALL, None) if under is None else _node(under)
        if kind not in (ALL, OF_GROUPS):
            raise Invalid(f"{under!r} is not a folder of groups: groups:<id>")
        with _refused():
            made = self._groups().make(name, ref)
        _ring(self.parts)
        return made

    def move(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None,
             folder: Optional[str] = None, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """groups.py's `move`: the agents of `source`, and every agent in its folder `folder` (the folder going with
        them, and the folders in it), moved to `group`, in its folder `to_folder` (None: its top) -- the rest of each
        one's task, and the apps that go with them, too -> {actors, apps, joined, from, to}."""
        if source is None:
            raise Invalid("whose agents? `source`: the group they are in")
        with _refused():
            moved = self._groups().move(source, group, list(agents), _folder_number(folder), _folder_number(to_folder))
        _ring(self.parts)
        return moved

    def merge_groups(self, source: str, into: Optional[str], *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """groups.py's `merge`: the group `source` made a folder of `into`, named after it, in its folder `to_folder`
        (None: its top), everything of it going too -> {group, folder, name, actors, apps, joined, from}. `into` None:
        the group whose folder `source` is placed in, there (`above`)."""
        with _refused():
            if into is None:
                if to_folder is not None:
                    raise Invalid("a group goes back where it is placed: no `to_folder`")
                merged = self._groups().above(source)
            else:
                merged = self._groups().merge(source, into, _folder_number(to_folder))
        _ring(self.parts)
        return merged

    def split_group(self, group: str, agents: Sequence[AgentId], into: Optional[str], *,
                    folder: Optional[str] = None, here: bool = False) -> Dict[str, Any]:
        """A group of its own made of the group's folder `folder` -- named after it, what was in it at its top
        (groups.py's `split`) -- or of one of its agents, on its own (`alone`) -> {group, actors, apps, from, ...}.
        `here`: where it was -- the new group placed in the group's folder the folder was in, with the group's settings
        (`own`); the agent in its folder, on its own there. `into` None: today's code names the new group itself."""
        if into is not None:
            raise Invalid("the new group is named after what it is made of: `into` None")
        with _refused():
            if folder is not None:
                if agents:
                    raise Invalid("a folder, or one agent: not both")
                number = _folder_number(folder)
                made = self._groups().own(group, number) if here else self._groups().split(group, number)
            elif len(agents) == 1:
                made = self._groups().alone(group, agents[0], here)
            else:
                raise Invalid("which folder, or which agent? One agent at a time goes on its own")
        _ring(self.parts)
        return made

    # -- folders: in a group, or of groups ------------------------------------------------------------------------------

    def make_folder(self, parent: str, name: str, *, group: Optional[str] = None) -> int:
        """A new folder, empty, under the node `parent` -> its id: in a group, at its top ("group:<name>") or in its
        folder ("folder:<id>", of `group`) (folders.py's `make`); a folder of groups, at the list's top ("all") or in
        another ("groups:<id>") (gatherer_folders.py's)."""
        kind, ref = where = _node(parent)
        with _refused():
            if kind in (ALL, OF_GROUPS):
                made = gatherer_folders.make(name, ref)
            else:
                made = folders.make(_owner(group, where), name, ref if kind == FOLDER else None)
        _ring(self.parts)
        return made

    def rename_folder(self, folder: str, name: str, *, group: Optional[str] = None) -> Version:
        """The folder ("folder:<id>" of `group`, or "groups:<id>") named `name`, what is in it still in it."""
        kind, ref = _node(folder)
        with _refused():
            if kind == OF_GROUPS:
                gatherer_folders.rename(ref, name)
            elif kind == FOLDER:
                folders.rename(group or "", ref, name)
            else:
                raise Invalid(f"{folder!r} is not a folder: folder:<id> or groups:<id>")
        _ring(self.parts)
        return self._version()

    def move_folder(self, folder: str, parent: str, *, group: Optional[str] = None) -> Version:
        """The folder, and all in it, put under the node `parent`: a folder in a group ("folder:<id>" of `group`) at the
        group's top ("group:<name>") or in another of its folders; a folder of groups ("groups:<id>") at the list's top
        ("all") or in another."""
        kind, ref = _node(folder)
        to_kind, to_ref = where = _node(parent)
        with _refused():
            if kind == OF_GROUPS and to_kind in (ALL, OF_GROUPS):
                gatherer_folders.move(ref, to_ref)
            elif kind == FOLDER and to_kind in (GROUP, FOLDER):
                folders.move(_owner(group, where), ref, to_ref if to_kind == FOLDER else None)
            else:
                raise Invalid(f"{folder!r} does not go under {parent!r}")
        _ring(self.parts)
        return self._version()

    def close_folder(self, folder: str, *, group: Optional[str] = None) -> List[Dict[str, Any]]:
        """folders.py's `close`: the folder in a group closed -- every agent in it, at any depth, as the home has them
        now, closed (one that never started discarded), its bookmark off (the application's), every terminal opened
        in it ended -- then it, and every folder in it, marked closed -> the agents in it left open, each {channel,
        why}."""
        number = _folder_number(folder)
        started = self.parts.sessions
        with _refused():
            with today_groups.settled():                    # the home as a page reads it: no change of groups half made
                home = data.home(started.list(), self.parts.known)
            left = folders.close(group or "", number, started, home, self.parts.application)
        _ring(self.parts)
        return left

    def file(self, agents: Sequence[AgentId], folder: Optional[str], *, group: Optional[str] = None,
             groups: Sequence[str] = ()) -> Version:
        """The agents of `group` -- an app's instance too, "app:<its id>" -- put in its folder ("folder:<id>"; None or
        "group:<name>": at its top) (folders.py's `file`). Or the `groups` put in a folder of groups ("groups:<id>";
        "all": at the list's top), each out of another group's folder it was placed in (gatherer_folders.py's)."""
        kind, ref = where = (None, None) if folder is None else _node(folder)
        with _refused():
            if kind in (ALL, OF_GROUPS):
                if agents:
                    raise Invalid("a folder of groups holds groups: `groups`, not agents")
                gatherer_folders.file(list(groups), ref)
                for name in groups:                         # out of a group's folder too: at the list's top level,
                    if str(name) in today_groups.places():  # or in that folder
                        today_groups.place(str(name), None)
            else:
                if groups:
                    raise Invalid("groups go in a folder of groups: groups:<id>, or all")
                folders.file(_owner(group, where), list(agents), ref if kind == FOLDER else None)
        _ring(self.parts)
        return self._version()

    # -- transitional (module doc) --------------------------------------------------------------------------------------

    def folders_in_groups(self) -> Dict[str, dict]:
        """Every group's folders and what is filed in them, as the home has them (folders.py's `stored`): {group:
        {folders: [{id, parent, name, closed}], filed: {channel: folder id}}}."""
        return folders.stored()

    def folders_of_groups(self) -> Dict[str, Any]:
        """The folders groups are kept in, and the groups in each (gatherer_folders.py's `stored`): {folders: [{id,
        parent, name}], filed: {group: folder id}}."""
        return gatherer_folders.stored()

    def places(self) -> Dict[str, dict]:
        """Each group placed in another group's folder (groups.py's `places`): {group: {in, folder}}."""
        return today_groups.places()

    def move_plan(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None,
                  folder: Optional[str] = None) -> Dict[str, Any]:
        """What `move` would do, nothing done, for the page to ask first (groups.py's `plan`): {actors, from, to, folder,
        before, after, apps}."""
        if source is None:
            raise Invalid("whose agents? `source`: the group they are in")
        with _refused():
            return self._groups().plan(source, group, list(agents), _folder_number(folder))

    def merge_plan(self, source: str, into: str, *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """What `merge_groups` would do, nothing done, for the page to ask first (groups.py's `merge_plan`): {from, to,
        into, folder: the name it would have, actors, before, apps}."""
        with _refused():
            return self._groups().merge_plan(source, into, _folder_number(to_folder))

    def place_group(self, group: str, to: Optional[str], *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """groups.py's `place`: the group put in group `to`'s folder `to_folder` (None: its top), keeping its own group;
        `to` "" or None: back at the list's top -> {group, in, folder}."""
        with _refused():
            placed = today_groups.place(group, to, _folder_number(to_folder))
        _ring(self.parts)
        return placed

    def delete_folder(self, folder: str, *, group: Optional[str] = None) -> Version:
        """The folder ("folder:<id>" of `group`, or "groups:<id>") gone, what was in it moved up into the one it was in
        (folders.py's `delete`, gatherer_folders.py's)."""
        kind, ref = _node(folder)
        with _refused():
            if kind == OF_GROUPS:
                gatherer_folders.delete(ref)
            elif kind == FOLDER:
                folders.delete(group or "", ref)
            else:
                raise Invalid(f"{folder!r} is not a folder: folder:<id> or groups:<id>")
        _ring(self.parts)
        return self._version()

    def reopen_folder(self, folder: str, *, group: Optional[str] = None) -> Version:
        """A closed folder in a group open again, and the folders in it, its agents as they are (folders.py's
        `reopen`)."""
        number = _folder_number(folder)
        with _refused():
            folders.reopen(group or "", number)
        _ring(self.parts)
        return self._version()

    def groups_op(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """What `ag groups` asked, `body` its `op` and options: group_admin.py's answer, {said: [lines], done, ...}; the
        list rung once something was done."""
        with _refused():
            got = group_admin.manage(body, self.parts.application)
        if got.get("done"):
            _ring(self.parts)
        return got
