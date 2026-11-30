"""Moving actors from one group to another. A group is what a gatherer is (the Notes design "Groups: design"): in the
home's one database (home.py's `merged`) a gatherer's actors are the channels whose latest `group` record names it
(data.py's `members`), so an actor changes group by a new record -- with a database per gatherer, an actor's group is
its file, and none moves (GroupError). Where an actor is in the application's list -- its folders -- is the
application's, which files what moved once it has moved (application_layer/server/folders/).

    plan(gatherer, to, channels)            what a move would do, for the page to ask first: the actors that change
                                            group -- those named, and the others of each one's task, which moves whole --
                                            and how many actors each of the two groups has before and after
    move(gatherer, to, channels)            it done, in one call to ag: a `group` record in each actor's channel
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

    split(gatherer, channels, title)        actors made a group of their own, named after `title` (`ag new`, as "+ New
                                            group" makes one), the rest of their tasks with them
    alone(gatherer, channel)                an actor taken out of every group: on its own, a group of one
                                            (`self:<channel>`) -- it shares with no one, no one with it, and no
                                            coordinator agent's scope covers it whole -- with the apps of its task (none
                                            of its actors but it), and its app's own window if it is an app's agent;
                                            `move` brings it back
    start_alone(started, gatherer, cwd, harness)   a new actor on its own from its start (the list's "+" beside
                                            "+ New group"): its session made (sessions.py's `create`, `alone`) and its
                                            `group` record in before its first call, so it never shares
    make(title)                             a new group named after what the user called it
    merge(gatherer, to)                     every actor of a group moved into another, its rows and the application's
                                            following, the group gone from the list
    runs_under(group)                       the group ag runs a write of `group`'s under: an actor on its own's, the
                                            group it left (`launch_group`) -- ag keeps a config for the home's groups,
                                            and would make one for a name it does not know

Each change is whole to a reader of the home (`settled`): the list never shows one half made -- an actor in both
groups, as ag's record has it moved and its session's row has it not yet.

A watch of the coordinator agent's on a moved actor goes as coordination.py's `check` says. A coordinator agent moves
as any agent does: its scope is the application's to set again (AgentAPI's `set_scope`).

THE APPLICATION'S SIDE (galaxia.agents.api.application) is what a change reads of the application -- the user's titles
for groups, the tasks, the apps' instances -- and whom it tells what it did (`groups_changed`: GroupMade, AgentsMoved,
GroupMerged), the application then bringing its own records along. The changes that need it -- `plan`, `move`,
`split`, `make`, `merge_plan`, `merge`, `alone` -- are a `Groups`'s, made with the application's side handed in
(`Groups(application)`); the rest -- `start_alone`, `runs_under`, `settled` -- this module's own."""

import contextlib
import functools
import json
import os
import re
import secrets
import sqlite3
import threading
from typing import Any, Dict, Iterable, List, Optional

from galaxia.agents.model import roles
from galaxia.agents.model.application import AgentsMoved, Application, AppInstance, GroupMade, GroupMerged
from galaxia.agents.model.records import Attachment
from galaxia.agents.log import data
from galaxia.agents.runtime import actions, sessions
from galaxia.agents.store import merged as merges
from galaxia.agents.store import agents, home, db as store

GROUP = "group"
ALONE = "self:"                 # an actor on its own: the group of one `self:<its channel>` (the policy's ALONE too)
FOLDER_CHARS = 60               # the longest name a group made after a title takes (the list's folders' rule)
#: Held while a change of groups is made (`_whole`): ag's records, the apps moved, the platform's own rows -- half a second,
#: as an app's host moves it. A home read waits for it (`settled`: AgentAPI's `home_agents`), so none lists a change half
#: made: an actor in its new group by ag's record, and in its old one too by its session's row (data.py's
#: `_with_started`), still to move.
_CHANGING = threading.RLock()
SETTLE_SECONDS = 10.0           # the most a home read waits for a change: one stuck, read all the same
#: The packages whose tables in agent.db a change of groups moves itself (store.py's `within`): the agent layer's.
#: The application's -- saved, seen, avatars, tasks, titles, hiding -- it moves itself, told (`groups_changed`).
AGENT_LAYER = ("galaxia.agents",)


def _whole(change):
    """`change` made with nothing reading the home meanwhile (`_CHANGING`): one that makes another (`own`'s `split`, its
    `move`) holds it throughout."""
    @functools.wraps(change)
    def made(*args, **kwargs):
        with _CHANGING:
            return change(*args, **kwargs)
    return made


@contextlib.contextmanager
def settled(seconds: Optional[float] = None):
    """No change of groups made while in it: one being made waited for first, up to `seconds` (SETTLE_SECONDS) -- then
    read all the same, as the list showing it half made beats one not answering."""
    got = _CHANGING.acquire(timeout=SETTLE_SECONDS if seconds is None else seconds)
    try:
        yield
    finally:
        if got:
            _CHANGING.release()


class GroupError(ValueError):
    """A move the groups cannot take: the page shows its text."""


def _app_agents(gatherer: str) -> Dict[str, List[str]]:
    """The agents of `gatherer` an app started, by the instance their role names: {instance id: [channel]}."""
    out: Dict[str, List[str]] = {}
    for s in sessions.stored():
        got = roles.role_of(s)
        if got is not None and s.get("gatherer") == gatherer:
            out.setdefault(got[1], []).append(s["session_id"])
    return out


def _members(group: str) -> set:
    conn = store.gatherer(group)
    if conn is None:
        return set()
    try:
        return data.members(conn, group) or set()
    finally:
        conn.close()


def _sizes(*groups: str) -> Dict[str, int]:
    conn = store.gatherer(groups[0])
    if conn is None:
        return {g: 0 for g in groups}
    try:
        return {g: len(data.members(conn, g) or ()) for g in groups}
    finally:
        conn.close()


def _check(gatherer: str, to: str) -> None:
    if not home.merged():
        raise GroupError("run `ag home merge` first to move between groups")
    if to == gatherer:
        raise GroupError(f"already in {to}")
    if to not in data.gatherer_names():
        raise GroupError(f"no group {to!r}")


def _rows(gatherer: str, to: str, moving: List[str]) -> None:
    """The agent layer's own rows of the moved actors moved to `to`'s name, in one transaction, as each of its tables
    says (store.py's `move_actors` within AGENT_LAYER: an actor's session). The application's rows -- saved, seen,
    avatars, the task each moves with, where each is in its list -- its own to move, told (`groups_changed`)."""
    if not moving:
        return
    with store.transaction() as conn:
        store.move_actors(conn, gatherer, to, moving, within=AGENT_LAYER)


def _own_agents(gatherer: str, closing: Dict[str, AppInstance], moving: Iterable[str]) -> Dict[str, tuple]:
    """Of each instance `closing` names (closed for the other group's own one of its app: `_folds`), the agents it
    started (`_app_agents`) among `moving`: {instance id: (channel, ...)}."""
    gone, agents = set(moving), _app_agents(gatherer)
    return {i: tuple(c for c in agents.get(i, ()) if c in gone) for i in closing}


def _give_roles(kept: Dict[str, AppInstance], own: Dict[str, tuple]) -> None:
    """Each app's own agent `own` names, whose instance was closed for the other group's (`_folds`), given a role naming
    `kept`'s one from now on, as the host would make the one it named again for it at its next start (app_host.py's
    `adopt`) -- once its row is the group's."""
    agents.attach([(c, Attachment(kept[i].app, kept[i].id)) for i, channels in own.items() for c in channels])


def _group_name(title: str) -> str:
    """A new group's name, from `title`: what ag takes of it (letters, digits, '.', '_', '-'), one no group has."""
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("._-")[:60] or "group"
    taken = {n.lower() for n in data.gatherer_names(every=True)}    # a merged one's too: its directory is kept
    name, n = base, 1
    while name.lower() in taken:
        n += 1
        name = f"{base}_{n}"
    return name


def _rows_all(gatherer: str, to: str) -> None:
    """Every row the agent layer keeps of the group `gatherer` made `to`'s, in one transaction (`merge`): each of its
    tables' rows as it says (store.py's `merge_group` within AGENT_LAYER: an actor's moved); and it kept as merged. The
    application's rows are its own, told (`groups_changed`)."""
    with store.transaction("merged_groups") as conn:
        store.merge_group(conn, gatherer, to, within=AGENT_LAYER)
        merges.add(conn, gatherer, to)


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
        with open(os.path.join(home.gatherer_dir(group), "gatherer.toml"), encoding="utf-8") as fh:
            text = fh.read()
        with open(os.path.join(home.gatherer_dir(made), "gatherer.toml"), "w", encoding="utf-8") as fh:
            fh.write(text.replace(f"The gatherer {group}:", f"The gatherer {made}:", 1))
    except OSError:
        pass


def is_alone(group: str) -> bool:
    """Whether `group` is an actor's on its own (`alone`): a group of one, no group of the home's."""
    return str(group or "").startswith(ALONE)


def start_alone(started, gatherer: str, cwd: str, harness: str, permission_mode: str = "auto",
                model: Optional[str] = None) -> dict:
    """A new actor on its own from its start: a session of `harness` in `cwd` (`started`'s `create`), listed as its group
    of one and run under `gatherer`, a group of the home's -- ag runs every session in one (`launch_group`) -- with its
    `group` record, {group: self:<channel>, under: gatherer, name: ""}, put in before its first call as the
    conversation's first record -- ag writes one of its own only when it has none (ag_harness's `grouped`), and none
    with an insert that brings one -- so even its first call is built with its own context alone. No `was`: it came from no group, so it is never told it left one (the policy's
    `group_changes`). Any harness: one that picks its session's id at its first call (codex's thread, agy's
    conversation) is kept under the session's id all the same (`ag --channel`), so its channel takes the record before
    then. -> the session. GroupError: not on the home's one database, no such group, or ag did not take the record (the
    session forgotten)."""
    if not home.merged():
        raise GroupError("run `ag home merge` first to have an actor on its own")
    if is_alone(gatherer) or gatherer not in data.gatherer_names():
        raise GroupError(f"no group {gatherer!r} to run it under")
    s = started.create(gatherer, cwd, permission_mode, harness, model, alone=True).session()
    channel = s["session_id"]
    event = {"type": GROUP, "id": f"{GROUP}:{channel}:{secrets.token_hex(6)}", "properties": {"channel": channel},
             "payload": {"group": ALONE + channel, "under": gatherer, "name": ""}}
    try:
        actions.insert(gatherer, [event])
    except (RuntimeError, OSError, ValueError) as exc:
        started.discard(channel)
        raise GroupError(f"ag couldn't record it ({exc}). Nothing was started.") from None
    return s


def runs_under(group: str) -> str:
    """The group ag runs a write of `group`'s under (the log's writer, module doc): `group` -- or, for an actor on its
    own, the group it left (`launch_group`)."""
    return launch_group(group[len(ALONE):], group) if is_alone(group) else group


def launch_group(channel: str, group: str) -> str:
    """The group a session's process starts under (`ag --gatherer`, sessions.py): its own -- or, for an actor on its
    own, the group it left, as its latest `group` record says (`was`; one started on its own: the one it was started
    under, `under`): ag runs a session in a group of the home, and what the actor shares is its record's, no one's.
    Else the home's first group."""
    if not is_alone(group):
        return group
    path = home.home_db()
    if os.path.exists(path):
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=8)
        try:
            row = conn.execute("SELECT e.payload_json FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
                               "WHERE t.name = ? AND ifnull(e.p_channel, '') = ? ORDER BY e.row_id DESC LIMIT 1",
                               (GROUP, channel)).fetchone()
        except sqlite3.Error:
            row = None
        finally:
            conn.close()
        p = _payload(row[0]) if row else {}
        was = p.get("was") or p.get("under")
        if was and not is_alone(str(was)):
            gone = merges.stored()
            seen = set()
            while was in gone and was not in seen:     # merged into another since: that one
                seen.add(was)
                was = gone[was]
            return str(was)
    names = data.gatherer_names()
    return names[0] if names else group


class Groups:
    """The changes of groups that read the application's records or carry them along (module doc), with the
    application's side handed in (galaxia.agents.api.application): what they read of it -- the groups' titles, the tasks,
    the apps' instances -- and whom they tell what they did (`groups_changed`)."""

    def __init__(self, application: Application):
        self.application = application

    def _title(self, gatherer: str) -> str:
        """The user's title for the group, else its name."""
        return self.application.group_titles().get(gatherer) or gatherer

    def actors(self, gatherer: str, channels: Iterable[str] = ()) -> List[str]:
        """The items a move takes: the actors named -- apps among them, as APP + its id -- and every other item of a
        task one of them is in (a task moves whole), each app among them one that can move (`apps`)."""
        out = {str(c) for c in channels}
        mine = self.application.tasks(gatherer)
        agents = _app_agents(gatherer)
        while True:                                       # each one's task, and an app's own agent with its instance
            joined = {mine["tasked"][c] for c in out if c in mine["tasked"]}
            grown = out | {c for c, t in mine["tasked"].items() if t in joined} | self._own(gatherer, out, agents)
            if grown == out:
                break
            out = grown
        self.apps(gatherer, out)
        return sorted(out)

    def _own(self, gatherer: str, items: set, agents: Dict[str, List[str]]) -> set:
        """What an app's own agent and its instance bring along (module doc): of each agent among `items`, its instance,
        open in `gatherer` (with no apps run here to say, it all the same: `apps` refuses it then) -- of each instance
        among them, its agents."""
        here = {i.id for i in self.application.app_instances(gatherer)} if self.application.runs_apps() else None
        out = set()
        for inst, channels in agents.items():
            if APP + inst in items:
                out |= set(channels)
            elif any(c in items for c in channels) and (here is None or inst in here):
                out.add(APP + inst)
        return out

    def apps(self, gatherer: str, items: Iterable[str]) -> List[AppInstance]:
        """The app instances among `items` (APP + its id) -> [AppInstance]. GroupError: one not found, or one that can't
        move -- a group's only one of its app (one per group, folder, checkout or repository), which is its group's,
        unless its own agent is among `items` too."""
        items = [str(c) for c in items]
        ids = [c[len(APP):] for c in items if c.startswith(APP)]
        if not ids:
            return []
        if not self.application.runs_apps():
            raise GroupError("apps can only be moved by the platform that runs them")
        open_here = {i.id: i for i in self.application.app_instances(gatherer)}
        out, agents = [], _app_agents(gatherer)
        for i in ids:
            inst = open_here.get(i)
            if inst is None:
                raise GroupError(f"{gatherer} has no app {i}")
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

    def plan(self, gatherer: str, to: str, channels: Iterable[str] = ()) -> dict:
        """{actors, from, to, before: {group: actors}, after: {group: actors}, apps} -- what `move` would do, nothing
        done."""
        _check(gatherer, to)
        items = self.actors(gatherer, channels)
        moving = [c for c in items if not c.startswith(APP)]
        before = _sizes(gatherer, to)
        moved = self.apps(gatherer, items)
        folds = self._folds(to, moved)
        return {"actors": moving, "from": gatherer, "to": to, "before": before,
                "after": {gatherer: before[gatherer] - len(moving), to: before[to] + len(moving)},
                "apps": [{"id": i.id, "app": i.app, "title": i.title,
                          **({"joins": {"id": folds[i.id].id, "title": folds[i.id].title}}
                             if i.id in folds else {})} for i in moved]}

    @_whole
    def move(self, gatherer: str, to: str, channels: Iterable[str] = ()) -> dict:
        """The move done (module doc): {actors, apps, joined, from, to} -- `apps` the instances moved, `joined` those
        closed for `to`'s own one of their app, {id: its id} (`_folds`). GroupError: no such group, or a record ag did
        not take -- nothing of the platform's then changed. Once ag has it, the agent layer's own rows moved (`_rows`),
        the application told (AgentsMoved): it moves its own, and lets go of what the move leaves across groups."""
        _check(gatherer, to)
        items = self.actors(gatherer, channels)
        moving = [c for c in items if not c.startswith(APP)]
        moved = self.apps(gatherer, items)
        folds = self._folds(to, moved)
        moved_apps = [i.id for i in moved if i.id not in folds]
        items = [c for c in items                     # the closed ones: none
                 if not (c.startswith(APP) and c[len(APP):] in folds)]
        said = {"group": to, "was": gatherer, "name": self._title(to), "was_name": self._title(gatherer)}
        events = [{"type": GROUP, "id": f"{GROUP}:{c}:{secrets.token_hex(6)}", "properties": {"channel": c},
                   "payload": dict(said)} for c in moving]
        own = _own_agents(gatherer, folds, moving)        # read while they are still `gatherer`'s: before ag's records
        try:
            if events:
                actions.insert(to, events)                # ag first: what the policy reads
        except (RuntimeError, OSError, ValueError) as exc:
            raise GroupError(f"ag couldn't make the move ({exc}). Nothing changed.") from None
        got = _members(to)
        missed = [c for c in moving if c not in got]
        if missed:
            raise GroupError(f"ag didn't move {', '.join(missed)}. Nothing else changed.")
        _rows(gatherer, to, items)
        _give_roles(folds, own)
        self.application.groups_changed(AgentsMoved(
            source=gatherer, group=to, items=tuple(items), agents=tuple(moving), apps=tuple(moved_apps),
            replaced={i: there.id for i, there in folds.items()}, own_agents=own))
        return {"actors": moving, "apps": moved_apps, "joined": {i: there.id for i, there in folds.items()},
                "from": gatherer, "to": to}

    @_whole
    def split(self, gatherer: str, channels: Iterable[str], title: str, settings: bool = False) -> dict:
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
        self.actors(gatherer, channels)                   # an app that stays: refused before anything is made
        name = _group_name(title)
        try:
            sessions.new_gatherer(name)
        except sessions.SessionError as exc:
            raise GroupError(str(exc)) from None
        self.application.groups_changed(GroupMade(group=name, title=title))   # its title, before the move names it
        if settings:
            _settings_from(gatherer, name)
        moved = self.move(gatherer, name, channels) if channels else {"actors": [], "apps": [], "joined": {}}
        return {"group": name, "actors": moved["actors"], "apps": moved["apps"], "joined": moved["joined"],
                "from": gatherer}

    @_whole
    def make(self, title: str) -> dict:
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
            sessions.new_gatherer(name)
        except sessions.SessionError as exc:
            raise GroupError(str(exc)) from None
        self.application.groups_changed(GroupMade(group=name, title=title))   # its title, where ag took another name
        return {"group": name, "title": title}

    def _merging(self, gatherer: str, to: str) -> tuple:
        """What `merge` of `gatherer` into `to` takes -> (its actors, by channel, its app instances). GroupError: not a
        merge (`merge`)."""
        _check(gatherer, to)
        if is_alone(gatherer) or is_alone(to):
            raise GroupError("an actor on its own can only join a group by moving into it")
        channels = _members(gatherer) | {r["session_id"] for r in sessions.stored() if r.get("gatherer") == gatherer}
        return sorted(channels), self.application.app_instances(gatherer)

    def merge_plan(self, gatherer: str, to: str) -> dict:
        """What `merge` would do, nothing done, for the page to ask first: {from, to, actors: how many move, before:
        {group: actors}, apps: [{id, app, title, joins?: `to`'s one it is closed for}]}."""
        channels, insts = self._merging(gatherer, to)
        folds = self._folds(to, insts)
        return {"from": gatherer, "to": to, "actors": len(channels), "before": _sizes(gatherer, to),
                "apps": [{"id": i.id, "app": i.app, "title": i.title,
                          **({"joins": {"id": folds[i.id].id, "title": folds[i.id].title}}
                             if i.id in folds else {})} for i in insts]}

    @_whole
    def merge(self, gatherer: str, to: str) -> dict:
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
        channels, insts = self._merging(gatherer, to)
        folds = self._folds(to, insts)
        said = {"group": to, "was": gatherer, "name": self._title(to), "was_name": self._title(gatherer)}
        events = [{"type": GROUP, "id": f"{GROUP}:{c}:{secrets.token_hex(6)}", "properties": {"channel": c},
                   "payload": dict(said)} for c in channels]
        own = _own_agents(gatherer, folds, channels)      # read while they are still `gatherer`'s: before ag's records
        try:
            if events:
                actions.insert(to, events)                # ag first: what the policy reads
        except (RuntimeError, OSError, ValueError) as exc:
            raise GroupError(f"ag couldn't make the merge ({exc}). Nothing changed.") from None
        missed = [c for c in channels if c not in _members(to)]
        if missed:
            raise GroupError(f"ag didn't move {', '.join(missed)}. Nothing else changed.")
        moved = [i.id for i in insts if i.id not in folds]
        _rows_all(gatherer, to)
        _give_roles(folds, own)
        self.application.groups_changed(GroupMerged(
            source=gatherer, group=to, agents=tuple(channels), apps=tuple(moved),
            replaced={i: there.id for i, there in folds.items()}, own_agents=own))
        return {"group": to, "actors": channels, "apps": moved,
                "joined": {i: there.id for i, there in folds.items()}, "from": gatherer}

    @_whole
    def alone(self, gatherer: str, channel: str) -> dict:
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
        if is_alone(gatherer):
            raise GroupError("it is on its own already")
        if channel not in _members(gatherer):
            raise GroupError(f"{gatherer} has no actor {channel}")
        if any(r.get("session_id") == channel and r.get("role") == sessions.COORDINATOR for r in sessions.stored()):
            raise GroupError("the coordinator agent stays with its group")
        items = self.actors(gatherer, [channel])
        if [c for c in items if not c.startswith(APP)] != [channel]:
            raise GroupError("it's in a task with others. Take it out of the task first.")
        moved = [i.id for i in self.apps(gatherer, items)]
        to = ALONE + channel
        event = {"type": GROUP, "id": f"{GROUP}:{channel}:{secrets.token_hex(6)}", "properties": {"channel": channel},
                 "payload": {"group": to, "was": gatherer, "name": "", "was_name": self._title(gatherer)}}
        try:                                              # ag runs it under a group of the home's: the one it leaves
            actions.insert(gatherer, [event])
        except (RuntimeError, OSError, ValueError) as exc:
            raise GroupError(f"ag couldn't make the change ({exc}). Nothing changed.") from None
        if channel not in _members(to):
            raise GroupError(f"ag didn't take it out of {gatherer}. Nothing else changed.")
        _rows(gatherer, to, items)
        self.application.groups_changed(AgentsMoved(     # the apps it used that stay: their group's, not its own
            source=gatherer, group=to, items=tuple(items), agents=(channel,), apps=tuple(moved)))
        return {"group": to, "actors": [channel], "apps": moved, "from": gatherer}
