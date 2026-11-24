"""The application's side, as the agent layer's coordination asks it (agent_layer.api.application's Application): the
dashboard's own records of agents and groups -- the user's titles for groups (titles.py), the agents saved for later
(saved.py), the tasks (tasks.py) -- and its apps (the app host, app_agents.py's `start`, access.py's words for them).
The Server hands one to the agent layer as it builds it (`build(..., application=ApplicationSide())`); the app host is
the server's, read at each call (the gateway's, tool_gateway.HOST, as coordination read it: none, no apps run here).

Told a change of groups (`groups_changed`), it brings its own records along -- the agent layer has made its own by
then: ag's records, the agents' sessions and branches.

    GroupMade      the new group given the user's title, where ag named it otherwise
    AgentsMoved    of what moved: the attachments it leaves across groups let go (a moved agent of an app that stays,
                   an agent that stays of an app that moves), its apps' instances regrouped, those replaced by the
                   other group's own one of their app closed (and out of their tasks); then the dashboard's own rows
                   of what moved under the group's name, in one transaction (store.py's `move_actors` of this layer's
                   tables: saved marks, seen marks, avatars, tasks); then each agent that used a closed instance
                   attached to the one that replaces it, in its task (task_links.py's `link`)
    GroupMerged    the same of a group merged away -- every instance regrouped or closed -- its rows merged into the
                   other's (`merge_group`: saved, seen, avatars, tasks moved; its title and hiding dropped); and what
                   each app keeps for the group carried into the other's (the host's `folded`)

Told a group's folders closed (`folders_closed`), it closes the plain shells opened in them (shells.py).

It counts the changes of groups it is told of (`changes_told`), each as it begins to bring its records along: a home
read across which the count did not move read none of its records half moved (server.py's `read_home`), as the agent
layer reads its own part of the home with no change half made.

An app's refusal (app_kit's AppError) is the agent layer's own Refused here, at the application's edge.
"""

from typing import Any, Dict, Iterable, List, Optional

from agent_layer.api.application import (AgentsMoved, App, AppAgent, AppInstance, GroupChange, GroupMade,
                                         GroupMerged)
from agent_layer.api.errors import Refused
from application_layer.app_kit import AppError

from home_kit import store
from . import access, app_agents, saved, task_links, tasks, titles, tool_gateway
from .shells import Shells

#: The packages whose tables in dashboard.db are the application's: what it moves itself when told of a change of
#: groups (store.py's `within`). The agent layer moves its own.
APPLICATION = ("application_layer.dashboard", "application_layer.app_kit", "ag_apps")


def _host():
    """The server's app host (tool_gateway.HOST), or None: no apps run here."""
    return tool_gateway.HOST


class ApplicationSide:
    """The application's side (module doc). `shells`: the plain shells the dashboard opens (shells.py's Shells), closed
    with the folder they were opened in; None, none."""

    def __init__(self, shells: Optional[Shells] = None):
        self.shells = shells
        self.changes_told = 0                   # the changes of groups told of (module doc)

    # -- the user's records of groups and agents

    def group_titles(self) -> Dict[str, str]:
        return titles.stored() or {}

    def give_title(self, group: str, title: str) -> None:
        titles.give(group, title)

    def saved(self, group: str) -> Dict[str, str]:
        return saved.stored().get(group) or {}

    def save(self, group: str, agent: str) -> None:
        saved.choose(group, agent, True)

    def unsave(self, group: str, agent: str) -> None:
        saved.choose(group, agent, False)

    def tasks(self, group: str) -> Dict[str, Any]:
        return tasks.of(group)

    # -- the apps

    def runs_apps(self) -> bool:
        return _host() is not None

    def apps(self) -> Dict[str, App]:
        host = _host()
        if host is None:
            return {}
        return {name: App(name=name, label=h.manifest.label, starts_agent=bool(h.manifest.agent.offered),
                          about=h.manifest.description or "")
                for name, h in host.apps.items()}

    def app_instances(self, group: str) -> List[AppInstance]:
        host = _host()
        if host is None:
            return []
        return [_instance(i) for i in host.instances_of(group)]

    def start_app_agent(self, app: str, group: str, cwd: str, harness: str, model: Optional[str],
                        name: Optional[str]) -> AppAgent:
        """app_agents.py's `start`, by the host's AgentAPI: its refusal Refused."""
        host = _host()
        if host is None:
            raise Refused(f"no app runs here to start {app}")
        try:
            session, instance = app_agents.start(host.agent_api, host, app, group, cwd, harness, model, name)
        except AppError as exc:
            raise Refused(str(exc)) from None
        return AppAgent(agent=session["session_id"], instance=instance.id, directory=instance.folder)

    # -- told

    def groups_changed(self, change: GroupChange) -> None:
        self.changes_told += 1                  # before any record of the application's moves
        try:
            if isinstance(change, GroupMade):
                if change.title and change.title != change.group:
                    titles.give(change.group, change.title)
            elif isinstance(change, AgentsMoved):
                self._moved(change)
            elif isinstance(change, GroupMerged):
                self._merged(change)
        except AppError as exc:
            raise Refused(str(exc)) from None

    def folders_closed(self, group: str, folders: List[int]) -> None:
        if self.shells is not None:
            self.shells.folders_closed(group, folders)

    def _moved(self, change: AgentsMoved) -> None:
        host = _host()
        users: Dict[str, List[str]] = {}
        if host is not None:
            _let_go(host, change.source, change.agents, [*change.apps, *change.replaced])
            for instance in change.apps:
                host.regroup(change.source, instance, change.group)
            users = {i: _close(host, change.source, i, change.agents, change.own_agents.get(i, ()))
                     for i in change.replaced}
        if change.items:
            with store.transaction() as conn:
                store.move_actors(conn, change.source, change.group, list(change.items), within=APPLICATION)
        for closed, agents in users.items():
            _join(host, change.group, change.replaced[closed], agents)

    def _merged(self, change: GroupMerged) -> None:
        host = _host()
        users: Dict[str, List[str]] = {}
        if host is not None:
            for instance in change.apps:
                host.regroup(change.source, instance, change.group)
            users = {i: _close(host, change.source, i, change.agents, change.own_agents.get(i, ()))
                     for i in change.replaced}
        with store.transaction() as conn:
            store.merge_group(conn, change.source, change.group, within=APPLICATION)
        for closed, agents in users.items():
            _join(host, change.group, change.replaced[closed], agents)
        if host is None:
            return
        title = self.group_titles().get(change.source) or change.source    # (its title dropped with its rows)
        for instance in (*change.apps, *change.replaced):    # what each app keeps for the group: carried into `group`'s
            host.folded(change.source, host.instance(change.group, change.replaced.get(instance) or instance), title)


def _instance(instance) -> AppInstance:
    """An instance of the host's, as the agent layer reads it."""
    manifest = access._manifest(instance.app)
    return AppInstance(id=instance.id, app=instance.app, title=instance.name or instance.title or "",
                       directory=instance.folder, shown=access.shown(instance),
                       used_by=tool_gateway.WHO.get(manifest.access, manifest.access) if manifest is not None else "?",
                       one_per_group=manifest is not None and manifest.instances != "many")


def _let_go(host, group: str, moving: Iterable[str], moved_apps: Iterable[str]) -> None:
    """The attachments a move from `group` leaves across groups dropped, before the apps move: the agents `moving` from
    the instances that stay, the agents that stay from the instances `moved_apps` (closed ones among them)."""
    gone, going = set(moving), set(moved_apps)
    for instance in host.instances_of(group):
        stays = instance.id not in going
        for channel in host.agents_of(instance):
            if (channel in gone) == stays:
                host.detach(group, instance.id, channel, by="group")


def _close(host, group: str, instance_id: str, moving: Iterable[str], own: Iterable[str]) -> List[str]:
    """The instance closed, the group it goes to having its app's one, and out of its task -- before the moving agents'
    rows move -> the agents that will use the other one: those of `moving` that used it, and its own agents `own`."""
    instance = host.instance(group, instance_id)
    gone = set(moving)
    users = sorted({c for c in host.agents_of(instance) if c in gone} | set(own))
    host.close_instance(group, instance_id, by="group")
    task_links.closed(group, instance_id)
    return users


def _join(host, group: str, instance_id: str, agents: Iterable[str]) -> None:
    """The agents of an instance closed for `group`'s own one (`_close`) attached to it, in its task as an agent
    attached to an app is (task_links.py's `link`) -- their rows `group`'s by then."""
    for channel in agents:
        task_links.link(group, instance_id, channel)
        host.attach(group, instance_id, channel, by="group")
