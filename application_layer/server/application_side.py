"""The application's side, as the agent layer's coordination asks it (galaxia.agents.api.application's Application): the
platform's own records of agents and groups -- the user's titles for groups (titles.py), the agents saved for later
(saved.py), the tasks (tasks.py) -- and its apps (the app host, app_agents.py's `start`, access.py's words for them).
The Server hands one to the agent layer as it builds it (`build(..., application=ApplicationSide())`); the app host is
the server's, read at each call (the gateway's, tool_gateway.HOST, as coordination read it: none, no apps run here).

Told a change of groups (`groups_changed`), it brings its own records along -- the agent layer has made its own by
then: ag's records, the agents' sessions.

    GroupMade      the new group given the user's title, where ag named it otherwise
    AgentsMoved    of what moved: the attachments it leaves across groups let go (a moved agent of an app that stays,
                   an agent that stays of an app that moves), its apps' instances regrouped, those replaced by the
                   other group's own one of their app closed (and out of their tasks); then the application's own
                   rows of what moved under the group's name, in one transaction (store.py's `move_actors`: saved
                   marks, seen marks, avatars, tasks); then each agent that used a closed instance attached to the one
                   that replaces it, in its task (task_links.py's `link`)
    GroupMerged    the same of a group merged away -- every instance regrouped or closed -- its rows merged into the
                   other's (`merge_group`: saved, seen, avatars, tasks moved; its title and hiding dropped); and what
                   each app keeps for the group carried into the other's (the host's `folded`)

Told an agent was discarded (`agent_discarded`: one that never started, forgotten), it lets go of its own rows of it --
its saved mark, seen mark, avatar, its place in a task (store.py's `discard_actor`) -- as the agent layer did of its own.

It counts the changes of groups it is told of (`changes_told`), each as it begins to bring its records along: a home
read across which the count did not move read none of its records half moved (server.py's `read_home`), as the agent
layer reads its own part of the home with no change half made.

An app's refusal (app_backend.py's AppError) is the agent layer's own Refused here, at the application's edge.
"""

from typing import Any, Dict, Iterable, List, Optional

from galaxia.agents.api import AgentsMoved, App, AppAgent, AppInstance, GroupChange, GroupMade, GroupMerged, Refused
from application_layer.server.app_backend import AppError

from . import access, app_agents, own_agents, saved, store, task_links, tasks, titles, tool_gateway


def _host():
    """The server's app host (tool_gateway.HOST), or None: no apps run here."""
    return tool_gateway.HOST


class ApplicationSide:
    """The application's side (module doc)."""

    def __init__(self):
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
                for name, h in host.offered().items()}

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

    def agent_discarded(self, group: str, agent: str) -> None:
        with store.transaction() as conn:
            store.discard_actor(conn, group, agent)
        own_agents.forget(agent)

    def _moved(self, change: AgentsMoved) -> None:
        host = _host()
        users: Dict[str, List[str]] = {}
        if host is not None:
            _let_go(host, change.source, change.agents, [*change.apps, *change.replaced])
            for instance in change.apps:
                host.regroup(change.source, instance, change.group)
            users = {i: _close(host, change.source, i, change.agents) for i in change.replaced}
        if change.items:
            with store.transaction() as conn:
                store.move_actors(conn, change.source, change.group, list(change.items))
        for closed, agents in users.items():
            _join(host, change.group, change.replaced[closed], agents, closed)

    def _merged(self, change: GroupMerged) -> None:
        host = _host()
        users: Dict[str, List[str]] = {}
        if host is not None:
            for instance in change.apps:
                host.regroup(change.source, instance, change.group)
            users = {i: _close(host, change.source, i, change.agents) for i in change.replaced}
        with store.transaction() as conn:
            store.merge_group(conn, change.source, change.group)
        for closed, agents in users.items():
            _join(host, change.group, change.replaced[closed], agents, closed)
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
                       one_per_group=manifest is not None and manifest.instances != "many",
                       own_agents=tuple(own_agents.of_instance(instance.id)))


def _let_go(host, group: str, moving: Iterable[str], moved_apps: Iterable[str]) -> None:
    """The attachments a move from `group` leaves across groups dropped, before the apps move: the agents `moving` from
    the instances that stay, the agents that stay from the instances `moved_apps` (closed ones among them)."""
    gone, going = set(moving), set(moved_apps)
    for instance in host.instances_of(group):
        stays = instance.id not in going
        for channel in host.agents_of(instance):
            if (channel in gone) == stays:
                host.detach(group, instance.id, channel, by="group")


def _close(host, group: str, instance_id: str, moving: Iterable[str]) -> List[str]:
    """The instance closed, the group it goes to having its app's one, and out of its task -- before the moving agents'
    rows move -> the agents that will use the other one: those of `moving` that used it, and its own agents
    (own_agents.py's) among them."""
    instance = host.instance(group, instance_id)
    gone = set(moving)
    users = sorted({c for c in host.agents_of(instance) if c in gone} |
                   {c for c in own_agents.of_instance(instance_id) if c in gone})
    host.close_instance(group, instance_id, by="group")
    task_links.closed(group, instance_id)
    return users


def _join(host, group: str, instance_id: str, agents: Iterable[str], closed: str) -> None:
    """The agents of an instance closed for `group`'s own one (`_close`) attached to it, in its task as an agent
    attached to an app is (task_links.py's `link`) -- their rows `group`'s by then; the closed one's own agents its own
    from now on (own_agents.py's: as the host would open the closed one again for them at its next start)."""
    kept = host.instance(group, instance_id)
    agents = list(agents)
    for channel in agents:
        if (own_agents.of(channel) or ("", ""))[1] == closed:
            own_agents.put(channel, kept.app, kept.id)
    for channel in agents:
        task_links.link(group, instance_id, channel)
        host.attach(group, instance_id, channel, by="group")
