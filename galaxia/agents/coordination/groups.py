"""Moving actors from one group to another. A group is what a gatherer is (the Notes design "Groups: design"): in the
home's one database (home.py's `merged`) a gatherer's actors are the channels whose latest `group` record names it
(the store's groups.py `members_in`), so an actor changes group by a new record -- with a database per group, an actor's group is
its file, and none moves (GroupError). Where an actor is in the application's list -- its folders -- is the
application's, which files what moved once it has moved (application_layer/server/folders/).

    plan(group, to, channels)            what a move would do, for the page to ask first: the actors that change
                                            group -- those named, and the others of each one's task, which moves whole --
                                            and how many actors each of the two groups has before and after
    move(group, to, channels)            it done, in one call to ag: a `group` record in each actor's channel
                                            ({group, was, name, was_name}: its id names the channel and the move, as a
                                            read returns an id once, whatever its channel); then the agent layer's own
                                            rows of the actors moved to the group's name, in one transaction -- each
                                            one's session -- and the application told (`groups_changed`: AgentsMoved),
                                            which moves its own: the saved mark, what was seen of it, its avatar, its task

An app in a task that moves goes with it, as its actors keep using it (`apps`): one with many instances (Browser,
DocWriter, Editor) -- the application moves it (its host's `regroup`). An app's own agent (one it started: roles.py's
`role_of`, its role naming the instance) and that instance go together, as a task does (`_own`): Paper news's agent
and its Paper news. A group's only one of its app (Notes, Slack, Paper news: one per group) is its group's, and stays
-- a move that would take one is refused (GroupError) -- unless its own agent goes with it: then it goes too, into a
group that has none of that app; into one that has, it is closed, and its agents work with that group's instead
(`_folds`: its role names that one from then on, as the host would open the old one again for it at its next start).
An attachment a move would leave across groups -- a moved actor to an app that stays, an actor that stays to an app
that moves -- is the application's to drop, told of the move, as attaching across groups is refused.

    split(group, channels, title)        actors made a group of their own, named after `title` (`ag new`, as "+ New
                                            group" makes one), the rest of their tasks with them
    alone(group, channel)                an actor taken out of every group: on its own, a group of one
                                            (`self:<channel>`) -- it shares with no one, no one with it, and no
                                            coordinator agent's scope covers it whole -- with the apps of its task (none
                                            of its actors but it), and its app's own window if it is an app's agent;
                                            `move` brings it back
    start_alone(started, group, cwd, harness)   a new actor on its own from its start (the list's "+" beside
                                            "+ New group"): its session made (sessions.py's `create`, `alone`) and its
                                            `group` record in before its first call, so it never shares
    make(title)                             a new group named after what the user called it
    merge(group, to)                     every actor of a group moved into another, its rows and the application's
                                            following, the group gone from the list
    runs_under(group)                       the group ag runs a write of `group`'s under: an actor on its own's, the
                                            group it left (`launch_group`) -- ag keeps a config for the home's groups,
                                            and would make one for a name it does not know

Each change is whole to a reader of the home (`settled`): the list never shows one half made -- an actor in both
groups, as ag's record has it moved and its session's row has it not yet.

A watch of the coordinator agent's on a moved actor goes as watches.py's `check` says. A coordinator agent moves
as any agent does: its scope is the application's to set again (AgentAPI's `set_scope`).

THE APPLICATION'S SIDE (galaxia.agents.api.application) is what a change reads of the application -- the user's titles
for groups, the tasks, the apps' instances -- and whom it tells what it did (`groups_changed`: GroupMade, AgentsMoved,
GroupMerged), the application then bringing its own records along. The changes that need it -- `plan`, `move`,
`split`, `make`, `merge_plan`, `merge`, `alone` -- are a `Groups`'s, made with the application's side handed in
(`Groups(application)`); the rest -- `start_alone`, `runs_under`, `settled` -- this module's own."""
# pyright: standard
# (strict but here: an app's attachment as a role says it -- its agents' roles given and read (_give_roles,
# _own_agents, _app_agents) -- held as it is until the user decides where attachments live: DESIGN.md, "Step 20c", phase 4)

import functools
import json
import os
import re
import secrets
from typing import Any, Dict, Iterable, List, Optional, Set

from galaxia.agents.model import roles
from galaxia.agents.model.ports import AgentsMoved, Application, AppInstance, GroupMade, GroupMerged
from galaxia.agents.model.agent import Agent, Attachment
from galaxia.agents.store import groups as store_groups
from galaxia.agents.runtime import actions, sessions
from galaxia.agents.store import merged as merges
from galaxia.agents.store import agents, db as store
from galaxia.core import home
from galaxia.agents.model import event_types
from galaxia.agents.model.group import ALONE  # noqa: F401 - an agent on its own's group of one

GROUP = event_types.GROUP
FOLDER_CHARS = 60               # the longest name a group made after a title takes (the list's folders' rule)
#: The packages whose tables in agent.db a change of groups moves itself (store.py's `within`): the agent layer's.
#: The application's -- saved, seen, avatars, tasks, titles, hiding -- it moves itself, told (`groups_changed`).
AGENT_LAYER = ("galaxia.agents",)


def _whole(change):
    """`change` made with nothing reading the home meanwhile (`_CHANGING`): one that makes another (`own`'s `split`, its
    `move`) holds it throughout."""
    @functools.wraps(change)
    def made(*args, **kwargs):
        with store_groups.CHANGING:
            return change(*args, **kwargs)
    return made


class GroupError(ValueError):
    """A move the groups cannot take: the page shows its text."""


def _app_agents(group: str) -> Dict[str, List[str]]:
    """The agents of `gatherer` an app started, by the instance their role names: {instance id: [channel]}."""
    out: Dict[str, List[str]] = {}
    for s in (listed.agent.session() for listed in sessions.stored()):   # (an attachment as a role says it: held)
        got = roles.role_of(s)
        if got is not None and s.get("gatherer") == group:
            out.setdefault(got[1], []).append(s["session_id"])
    return out


def _members(group: str) -> Set[str]:
    conn = store.group_db(group)
    if conn is None:
        return set()
    try:
        return store_groups.members_in(conn, group) or set()
    finally:
        conn.close()


def _sizes(*groups: str) -> Dict[str, int]:
    conn = store.group_db(groups[0])
    if conn is None:
        return {g: 0 for g in groups}
    try:
        return {g: len(store_groups.members_in(conn, g) or ()) for g in groups}
    finally:
        conn.close()


def _check(group: str, to: str) -> None:
    if not home.merged():
        raise GroupError("run `ag home merge` first to move between groups")
    if to == group:
        raise GroupError(f"already in {to}")
    if to not in store_groups.group_names():
        raise GroupError(f"no group {to!r}")


def _rows(group: str, to: str, moving: List[str]) -> None:
    """The agent layer's own rows of the moved actors moved to `to`'s name, in one transaction, as each of its tables
    says (store.py's `move_actors` within AGENT_LAYER: an actor's session). The application's rows -- saved, seen,
    avatars, the task each moves with, where each is in its list -- its own to move, told (`groups_changed`)."""
    if not moving:
        return
    with store.transaction() as conn:
        store.move_actors(conn, group, to, moving, within=AGENT_LAYER)


def _own_agents(group: str, closing: Dict[str, AppInstance], moving: Iterable[str]) -> Dict[str, tuple]:
    """Of each instance `closing` names (closed for the other group's own one of its app: `_folds`), the agents it
    started (`_app_agents`) among `moving`: {instance id: (channel, ...)}."""
    gone, agents = set(moving), _app_agents(group)
    return {i: tuple(c for c in agents.get(i, ()) if c in gone) for i in closing}


def _give_roles(kept: Dict[str, AppInstance], own: Dict[str, tuple]) -> None:
    """Each app's own agent `own` names, whose instance was closed for the other group's (`_folds`), given a role naming
    `kept`'s one from now on, as the host would make the one it named again for it at its next start (app_host.py's
    `adopt`) -- once its row is the group's."""
    agents.attach([(c, Attachment(kept[i].app, kept[i].id)) for i, channels in own.items() for c in channels])


def _group_name(title: str) -> str:
    """A new group's name, from `title`: what ag takes of it (letters, digits, '.', '_', '-'), one no group has."""
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("._-")[:60] or "group"
    taken = {n.lower() for n in store_groups.group_names(every=True)}    # a merged one's too: its directory is kept
    name, n = base, 1
    while name.lower() in taken:
        n += 1
        name = f"{base}_{n}"
    return name


def _rows_all(group: str, to: str) -> None:
    """Every row the agent layer keeps of the group `gatherer` made `to`'s, in one transaction (`merge`): each of its
    tables' rows as it says (store.py's `merge_group` within AGENT_LAYER: an actor's moved); and it kept as merged. The
    application's rows are its own, told (`groups_changed`)."""
    with store.transaction("merged_groups") as conn:
        store.merge_group(conn, group, to, within=AGENT_LAYER)
        merges.add(conn, group, to)


APP = "app:"                    # an app's instance among the items a change takes (the list's item)


def _payload(raw) -> Dict[str, Any]:
    try:
        got = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def _settings_from(group: str, made: str) -> None:
    """The new group `made` given `group`'s settings (its gatherer.toml: policy, pollers, options), as `own` makes one
    in it. Left with ag's defaults when that file can't be read or written."""
    try:
        with open(os.path.join(home.group_dir(group), "gatherer.toml"), encoding="utf-8") as fh:
            text = fh.read()
        with open(os.path.join(home.group_dir(made), "gatherer.toml"), "w", encoding="utf-8") as fh:
            fh.write(text.replace(f"The gatherer {group}:", f"The gatherer {made}:", 1))
    except OSError:
        pass


def start_alone(started: Any, group: str, cwd: str, harness: str, permission_mode: str = "auto",
                model: Optional[str] = None) -> Agent:
    """A new actor on its own from its start: a session of `harness` in `cwd` (`started`'s `create`), listed as its group
    of one and run under `gatherer`, a group of the home's -- ag runs every session in one (`launch_group`) -- with its
    `group` record, {group: self:<channel>, under: group, name: ""}, put in before its first call as the
    conversation's first record -- ag writes one of its own only when it has none (ag_harness's `grouped`), and none
    with an insert that brings one -- so even its first call is built with its own context alone. No `was`: it came from no group, so it is never told it left one (the policy's
    `group_changes`). Any harness: one that picks its session's id at its first call (codex's thread, agy's
    conversation) is kept under the session's id all the same (`ag --channel`), so its channel takes the record before
    then. -> the session. GroupError: not on the home's one database, no such group, or ag did not take the record (the
    session forgotten)."""
    if not home.merged():
        raise GroupError("run `ag home merge` first to have an actor on its own")
    if store_groups.is_alone(group) or group not in store_groups.group_names():
        raise GroupError(f"no group {group!r} to run it under")
    made = started.create(group, cwd, permission_mode, harness, model, alone=True)
    channel = made.id
    event = {"type": GROUP, "id": f"{GROUP}:{channel}:{secrets.token_hex(6)}", "properties": {"channel": channel},
             "payload": {"group": ALONE + channel, "under": group, "name": ""}}
    try:
        actions.insert(group, [event])
    except (RuntimeError, OSError, ValueError) as exc:
        started.discard(channel)
        raise GroupError(f"ag couldn't record it ({exc}). Nothing was started.") from None
    return made


class Groups:
    """The changes of groups that read the application's records or carry them along (module doc), with the
    application's side handed in (galaxia.agents.api.application): what they read of it -- the groups' titles, the tasks,
    the apps' instances -- and whom they tell what they did (`groups_changed`)."""

    def __init__(self, application: Application):
        self.application = application

    def _title(self, group: str) -> str:
        """The user's title for the group, else its name."""
        return self.application.group_titles().get(group) or group

    def actors(self, group: str, channels: Iterable[str] = ()) -> List[str]:
        """The items a move takes: the actors named -- apps among them, as APP + its id -- and every other item of a
        task one of them is in (a task moves whole), each app among them one that can move (`apps`)."""
        out = {str(c) for c in channels}
        mine = self.application.tasks(group)
        agents = _app_agents(group)
        while True:                                       # each one's task, and an app's own agent with its instance
            joined = {mine["tasked"][c] for c in out if c in mine["tasked"]}
            grown = out | {c for c, t in mine["tasked"].items() if t in joined} | self._own(group, out, agents)
            if grown == out:
                break
            out = grown
        self.apps(group, out)
        return sorted(out)

    def _own(self, group: str, items: set, agents: Dict[str, List[str]]) -> Set[str]:
        """What an app's own agent and its instance bring along (module doc): of each agent among `items`, its instance,
        open in `gatherer` (with no apps run here to say, it all the same: `apps` refuses it then) -- of each instance
        among them, its agents."""
        here = {i.id for i in self.application.app_instances(group)} if self.application.runs_apps() else None
        out = set()
        for inst, channels in agents.items():
            if APP + inst in items:
                out |= set(channels)
            elif any(c in items for c in channels) and (here is None or inst in here):
                out.add(APP + inst)
        return out

    def apps(self, group: str, items: Iterable[str]) -> List[AppInstance]:
        """The app instances among `items` (APP + its id) -> [AppInstance]. GroupError: one not found, or one that can't
        move -- a group's only one of its app (one per group, folder, checkout or repository), which is its group's,
        unless its own agent is among `items` too."""
        items = [str(c) for c in items]
        ids = [c[len(APP):] for c in items if c.startswith(APP)]
        if not ids:
            return []
        if not self.application.runs_apps():
            raise GroupError("apps can only be moved by the platform that runs them")
        open_here = {i.id: i for i in self.application.app_instances(group)}
        out, agents = [], _app_agents(group)
        for i in ids:
            inst = open_here.get(i)
            if inst is None:
                raise GroupError(f"{group} has no app {i}")
            if inst.one_per_group and not set(agents.get(i, ())) & set(items):
                raise GroupError(f"{inst.title or inst.app} is the group's only one and stays with the group. "
                                 "Take it out of the task or folder first.")
            out.append(inst)
        return out

    def _folds(self, to: str, moved: List[AppInstance]) -> Dict[str, AppInstance]:
        """Of the instances `moved` (`apps`), those a group has one of at most (its app not "many") that `to` has one of
        already: {moved id: `to`'s one} -- it closed, and its agents that move work with `to`'s one (module doc). `to`'s
        instances read only for such a one."""
        out: Dict[str, AppInstance] = {}
        there: Optional[List[AppInstance]] = None
        for inst in moved:
            if not inst.one_per_group:
                continue
            if there is None:
                there = self.application.app_instances(to)
            same = [i for i in there if i.app == inst.app]
            if same:
                out[inst.id] = same[0]
        return out

    def plan(self, group: str, to: str, channels: Iterable[str] = ()) -> Dict[str, Any]:
        """{actors, from, to, before: {group: actors}, after: {group: actors}, apps} -- what `move` would do, nothing
        done."""
        _check(group, to)
        items = self.actors(group, channels)
        moving = [c for c in items if not c.startswith(APP)]
        before = _sizes(group, to)
        moved = self.apps(group, items)
        folds = self._folds(to, moved)
        return {"actors": moving, "from": group, "to": to, "before": before,
                "after": {group: before[group] - len(moving), to: before[to] + len(moving)},
                "apps": [{"id": i.id, "app": i.app, "title": i.title,
                          **({"joins": {"id": folds[i.id].id, "title": folds[i.id].title}}
                             if i.id in folds else {})} for i in moved]}

    @_whole
    def move(self, group: str, to: str, channels: Iterable[str] = ()) -> Dict[str, Any]:
        """The move done (module doc): {actors, apps, joined, from, to} -- `apps` the instances moved, `joined` those
        closed for `to`'s own one of their app, {id: its id} (`_folds`). GroupError: no such group, or a record ag did
        not take -- nothing of the platform's then changed. Once ag has it, the agent layer's own rows moved (`_rows`),
        the application told (AgentsMoved): it moves its own, and lets go of what the move leaves across groups."""
        _check(group, to)
        items = self.actors(group, channels)
        moving = [c for c in items if not c.startswith(APP)]
        moved = self.apps(group, items)
        folds = self._folds(to, moved)
        moved_apps = [i.id for i in moved if i.id not in folds]
        items = [c for c in items                     # the closed ones: none
                 if not (c.startswith(APP) and c[len(APP):] in folds)]
        said = {"group": to, "was": group, "name": self._title(to), "was_name": self._title(group)}
        events = [{"type": GROUP, "id": f"{GROUP}:{c}:{secrets.token_hex(6)}", "properties": {"channel": c},
                   "payload": dict(said)} for c in moving]
        own = _own_agents(group, folds, moving)        # read while they are still `gatherer`'s: before ag's records
        try:
            if events:
                actions.insert(to, events)                # ag first: what the policy reads
        except (RuntimeError, OSError, ValueError) as exc:
            raise GroupError(f"ag couldn't make the move ({exc}). Nothing changed.") from None
        got = _members(to)
        missed = [c for c in moving if c not in got]
        if missed:
            raise GroupError(f"ag didn't move {', '.join(missed)}. Nothing else changed.")
        _rows(group, to, items)
        _give_roles(folds, own)
        self.application.groups_changed(AgentsMoved(
            source=group, group=to, items=tuple(items), agents=tuple(moving), apps=tuple(moved_apps),
            replaced={i: there.id for i, there in folds.items()}, own_agents=own))
        return {"actors": moving, "apps": moved_apps, "joined": {i: there.id for i, there in folds.items()},
                "from": group, "to": to}

    @_whole
    def split(self, group: str, channels: Iterable[str], title: str, settings: bool = False) -> Dict[str, Any]:
        """The actors `channels` of `gatherer` made a group of their own (module doc): a new group named after `title` --
        its exact name its title, where ag takes another (the application told: GroupMade) -- the rest of their tasks
        with them; `settings`: given `gatherer`'s settings. -> {group, actors, apps, joined, from}. GroupError: a group's
        only one of an app among them, no name, or the move not taken."""
        if not home.merged():
            raise GroupError("run `ag home merge` first to make a group from a folder")
        title = " ".join(str(title or "").split())
        if not title:
            raise GroupError("a group needs a name")
        channels = list(channels)
        self.actors(group, channels)                   # an app that stays: refused before anything is made
        name = _group_name(title)
        try:
            sessions.new_group(name)
        except sessions.SessionError as exc:
            raise GroupError(str(exc)) from None
        self.application.groups_changed(GroupMade(group=name, title=title))   # its title, before the move names it
        if settings:
            _settings_from(group, name)
        moved = self.move(group, name, channels) if channels else {"actors": [], "apps": [], "joined": {}}
        return {"group": name, "actors": moved["actors"], "apps": moved["apps"], "joined": moved["joined"],
                "from": group}

    @_whole
    def make(self, title: str) -> Dict[str, Any]:
        """A new group made after what the user called it (the list's folder button): named after `title`, as `split`
        names one (`ag new`, its exact name its title where ag takes another). -> {group, title}. GroupError: no name,
        one with "/", or ag did not make it."""
        title = " ".join(str(title or "").split())[:FOLDER_CHARS].strip()
        if not title:
            raise GroupError("a folder needs a name")
        if "/" in title:
            raise GroupError(f'"{title}": folder names can\'t contain "/"')
        name = _group_name(title)
        try:
            sessions.new_group(name)
        except sessions.SessionError as exc:
            raise GroupError(str(exc)) from None
        self.application.groups_changed(GroupMade(group=name, title=title))   # its title, where ag took another name
        return {"group": name, "title": title}

    def _merging(self, group: str, to: str) -> tuple:
        """What `merge` of `gatherer` into `to` takes -> (its actors, by channel, its app instances). GroupError: not a
        merge (`merge`)."""
        _check(group, to)
        if store_groups.is_alone(group) or store_groups.is_alone(to):
            raise GroupError("an actor on its own can only join a group by moving into it")
        channels = _members(group) | {r.agent.id for r in sessions.stored() if r.agent.group == group}
        return sorted(channels), self.application.app_instances(group)

    def merge_plan(self, group: str, to: str) -> Dict[str, Any]:
        """What `merge` would do, nothing done, for the page to ask first: {from, to, actors: how many move, before:
        {group: actors}, apps: [{id, app, title, joins?: `to`'s one it is closed for}]}."""
        channels, insts = self._merging(group, to)
        folds = self._folds(to, insts)
        return {"from": group, "to": to, "actors": len(channels), "before": _sizes(group, to),
                "apps": [{"id": i.id, "app": i.app, "title": i.title,
                          **({"joins": {"id": folds[i.id].id, "title": folds[i.id].title}}
                             if i.id in folds else {})} for i in insts]}

    @_whole
    def merge(self, group: str, to: str) -> Dict[str, Any]:
        """The group `gatherer` dropped into the group `to`, everything of it going:

          - its actors, closed ones too, each a `group` record naming `to`, all in one call to ag;
          - the agent layer's own rows of it, `to`'s (`_rows_all`): its sessions;
          - it kept as merged (merges.py): gone from the list, ag's directory for it kept;
          - the application told (GroupMerged), which brings its own along: its apps -- one with many instances moved
            (the host's `regroup`); a group's only one of its app moved too, or, `to` having one already, closed, its
            agents working with `to`'s from then on (`_folds`) -- and what each app keeps for the group carried into
            `to`'s (the host's `folded`: its Notes' pages, under a page named after it); its rows of it -- what was
            saved, seen, tasked -- `to`'s; its title and hiding dropped.

        -> {group: `to`, actors, apps, joined, from}. GroupError: not on the home's one database, no such group, the
        same group, an actor on its own on either side, or a record ag did not take -- nothing of the platform's then
        changed."""
        channels, insts = self._merging(group, to)
        folds = self._folds(to, insts)
        said = {"group": to, "was": group, "name": self._title(to), "was_name": self._title(group)}
        events = [{"type": GROUP, "id": f"{GROUP}:{c}:{secrets.token_hex(6)}", "properties": {"channel": c},
                   "payload": dict(said)} for c in channels]
        own = _own_agents(group, folds, channels)      # read while they are still `gatherer`'s: before ag's records
        try:
            if events:
                actions.insert(to, events)                # ag first: what the policy reads
        except (RuntimeError, OSError, ValueError) as exc:
            raise GroupError(f"ag couldn't make the merge ({exc}). Nothing changed.") from None
        missed = [c for c in channels if c not in _members(to)]
        if missed:
            raise GroupError(f"ag didn't move {', '.join(missed)}. Nothing else changed.")
        moved = [i.id for i in insts if i.id not in folds]
        _rows_all(group, to)
        _give_roles(folds, own)
        self.application.groups_changed(GroupMerged(
            source=group, group=to, agents=tuple(channels), apps=tuple(moved),
            replaced={i: there.id for i, there in folds.items()}, own_agents=own))
        return {"group": to, "actors": channels, "apps": moved,
                "joined": {i: there.id for i, there in folds.items()}, "from": group}

    @_whole
    def alone(self, group: str, channel: str) -> Dict[str, Any]:
        """The actor `channel` of `gatherer` taken out of every group (module doc), in one call to ag: its `group`
        record, {group: self:<channel>, was, name: "", was_name}; then the apps that go with it -- its task's, and its
        app's own window (`actors`) -- moved there (the host's `regroup`), and the agent layer's own rows of them under
        that name -- the application told (AgentsMoved), which moves its own. -> {group, actors, apps, from}.
        GroupError: not on the home's one database, no such actor, the coordinator agent (it stays with its group), one
        working in a task with other actors (a task moves whole: out of it first), or an app of its task that can't
        move (`apps`)."""
        if not home.merged():
            raise GroupError("run `ag home merge` first to have an actor on its own")
        channel = str(channel or "").strip()
        if store_groups.is_alone(group):
            raise GroupError("it is on its own already")
        if channel not in _members(group):
            raise GroupError(f"{group} has no actor {channel}")
        if any(r.agent.id == channel and r.agent.said_role == sessions.COORDINATOR for r in sessions.stored()):
            raise GroupError("the coordinator agent stays with its group")
        items = self.actors(group, [channel])
        if [c for c in items if not c.startswith(APP)] != [channel]:
            raise GroupError("it's in a task with others. Take it out of the task first.")
        moved = [i.id for i in self.apps(group, items)]
        to = ALONE + channel
        event = {"type": GROUP, "id": f"{GROUP}:{channel}:{secrets.token_hex(6)}", "properties": {"channel": channel},
                 "payload": {"group": to, "was": group, "name": "", "was_name": self._title(group)}}
        try:                                              # ag runs it under a group of the home's: the one it leaves
            actions.insert(group, [event])
        except (RuntimeError, OSError, ValueError) as exc:
            raise GroupError(f"ag couldn't make the change ({exc}). Nothing changed.") from None
        if channel not in _members(to):
            raise GroupError(f"ag didn't take it out of {group}. Nothing else changed.")
        _rows(group, to, items)
        self.application.groups_changed(AgentsMoved(     # the apps it used that stay: their group's, not its own
            source=group, group=to, items=tuple(items), agents=(channel,), apps=tuple(moved)))
        return {"group": to, "actors": [channel], "apps": moved, "from": group}
