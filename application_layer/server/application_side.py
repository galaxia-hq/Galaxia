"""The application's side, as the agent layer's coordination asks it (galaxia/agents/model/ports.py's Application): the
platform's own records of agents and groups -- the user's titles for groups (titles.py), the agents saved for later
(saved.py), the tasks (tasks.py) -- and its apps (the app host, app_agents.py's `start`, access.py's words for them).
The Server hands one to the agent layer as it builds it (`build(..., application=ApplicationSide())`); the app host is
the server's, read at each call (the gateway's, tool_gateway.HOST, as coordination read it: none, no apps run here).

Told a change of groups (`groups_changed`), it brings its own records along -- the agent layer has made its own by
then: ag's records, the agents' sessions.

    GroupMade      the new group given the user's title, where ag named it otherwise
    AgentsMoved    of what moved: the attachments it leaves across groups let go (a moved agent of an app that stays,
                   an agent that stays of an app that moves), the instances replaced by the other group's own one of
                   their app closed (and out of their tasks); then the application's own rows of what moved under the
                   group's name, in one transaction (store.py's `move_actors`: saved marks, seen marks, avatars,
                   tasks); then its apps' instances regrouped (`_regroup`); then each agent that used a closed instance
                   attached to the one that replaces it, in its task (task_links.py's `link`)
    GroupMerged    the same of a group merged away -- every instance closed or regrouped -- its rows merged into the
                   other's (`merge_group`: saved, seen, avatars, tasks moved; its title and hiding dropped) before its
                   instances are regrouped; and what each app keeps for the group carried into the other's (the host's
                   `folded`)

The rows go before the instances: an instance regrouped is the other group's to whoever reads that group's apps next
-- its first read among them, which, once, makes each instance there and the agents attached to it one task
(task_links.py's `on_load`): its rows already there, it finds the instance and its agents in their task, and makes none
of its own of them (made before, the rows moved after would have been there twice). An agent moving with the instance of
its task, and keeping it, is told nothing of it (access.py's `moved`).

Told an agent was discarded (`agent_discarded`: one that never started, forgotten), it lets go of its own rows of it --
its saved mark, seen mark, avatar, its place in a task (store.py's `discard_actor`) -- as the agent layer did of its own.

What `galaxia actors` shows of the platform's own (DESIGN.md, "As built (22.4b)": the command asks the agent service,
which asks it here): each agent's folder in the list (`marks`: {agent: {"folder": its path}}), an app's own agent's app
(`app_agents`: own_agents.py's, of the apps the host runs), and where a new actor an agent starts goes (`place`, then
`placed`: folders/actors.py's `place_new` and `file_new`, which ask the agent layer whom the asker reaches -- `agents`,
the server's AgentAPI, and `ring`, its pages told, handed in once it has them). The agent layer knows none of it but as
the application's own (DESIGN.md, "Folders out").
"""

from typing import Any, Dict, Iterable, List, Optional

from galaxia.agents.protocols.agent_api import AgentsMoved, App, AppAgent, AppInstance, GroupChange, GroupMade, GroupMerged
from galaxia.agents.model.errors import Refused
from application_layer.server.app_backend import AppError

from . import access, app_agents, own_agents, saved, store, task_links, tasks, titles, tool_gateway
from .folders import in_groups


def _host():
    """The server's app host (tool_gateway.HOST), or None: no apps run here."""
    return tool_gateway.HOST


class ApplicationSide:
    """The application's side (module doc)."""

    def __init__(self):
        self.changes_told = 0                   # the changes of groups told of (module doc)
        self.agents: Any = None                 # the server's AgentAPI, and its pages told of a change of the list
        self.ring: Any = None                   # (module doc): handed in by the server once it has them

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

    # -- the list's folders, and an app's own agents, as `galaxia actors` shows them

    def marks(self, group: str) -> Dict[str, Dict[str, Any]]:
        tree = in_groups.of(group)
        return {c: {"folder": in_groups.path(tree, fid)} for c, fid in tree["filed"].items()}

    def place(self, asker: str, place: Optional[str], group: Optional[str]) -> Optional[Dict[str, Any]]:
        """folders/actors.py's `place_new` -> {group, then: the folder's id, or None}: its refusal (FolderError)
        Refused, in its words."""
        if self.agents is None:
            return None
        from .folders import actors as folder_actors
        from .folders.errors import FolderError
        try:
            got = folder_actors.place_new(self.agents, asker, place, group)
        except FolderError as exc:
            raise Refused(str(exc)) from None
        return {"group": got["group"], "then": got["folder"]}

    def placed(self, asker: str, agent: str, group: str, then: Any) -> Optional[Dict[str, Any]]:
        """folders/actors.py's `file_new`, in the folder `then` -> {saved, folder}."""
        if self.agents is None or not isinstance(then, int):
            return None
        from .folders import actors as folder_actors
        from .folders.errors import FolderError
        try:
            return folder_actors.file_new(self.agents, asker, group, then, agent, self.ring or (lambda: None))
        except FolderError as exc:
            raise Refused(str(exc)) from None

    def app_agents(self) -> Dict[str, Dict[str, Any]]:
        host = _host()
        if host is None:
            return {}
        out: Dict[str, Dict[str, str]] = {}
        for agent, (app, _) in own_agents.every().items():
            hosted = host.apps.get(app)
            if hosted is not None:
                out[agent] = {"name": app, "label": hosted.manifest.label}
        return out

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
            users = {i: _close(host, change.source, i, change.agents) for i in change.replaced}
        if change.items:
            with store.transaction() as conn:
                store.move_actors(conn, change.source, change.group, list(change.items))
        if host is not None:
            _regroup(host, change.source, change.group, change.apps, change.agents)
        for closed, agents in users.items():
            _join(host, change.group, change.replaced[closed], agents, closed)

    def _merged(self, change: GroupMerged) -> None:
        host = _host()
        users: Dict[str, List[str]] = {}
        if host is not None:
            users = {i: _close(host, change.source, i, change.agents) for i in change.replaced}
        with store.transaction() as conn:
            store.merge_group(conn, change.source, change.group)
        if host is not None:
            _regroup(host, change.source, change.group, change.apps, change.agents)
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


def _regroup(host, group: str, to: str, instances: Iterable[str], agents: Iterable[str]) -> None:
    """The instances moved from `group` to `to` (the host's `regroup`) -- their rows, and their tasks', `to`'s already
    (module doc) -- what the agents moving with them were told they may use carried along first (access.py's `moved`),
    so each is told only what changed for it. One closed meanwhile (the reader's ×, its app's own close) has nothing to
    move: out of its task, `to`'s now (task_links.py's `closed`), the rest moved all the same."""
    access.moved(group, to, agents)
    for instance in instances:
        try:
            host.regroup(group, instance, to)
        except AppError:
            with host.lock:
                gone = instance not in host.instances
            if not gone:
                raise
            task_links.closed(to, instance)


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
