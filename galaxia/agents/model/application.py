"""The application's side, as coordination asks it (DESIGN.md, "Two layers", rule 3: the agent layer reaches the
application only through what it is given). The application keeps its own records of agents and groups -- the user's
titles for groups, the agents saved for later, the tasks and what each holds, which apps run and their instances -- and
coordination reads them through this interface, never the application's modules. When groups change (agents moved,
groups merged or made), coordination makes its own change -- ag's records, its own tables -- and then tells the
application what happened (`groups_changed`): the application brings its own records along. An agent that never
started, forgotten, is told of the same way (`agent_discarded`): the application lets go of its own records of it.

The application hands one in when the agent layer is built (galaxia.agents.api.local's `build(..., application=...)`); the
agent layer keeps it in its parts, and coordination and groups use it. Standard library only.

    Application         the interface (a Protocol)
    NoApplication       the agent layer with no application: no titles, nothing saved, no tasks, no apps; no notices
    GroupMade, AgentsMoved, GroupMerged     what a change of groups did, told with `groups_changed`
    App, AppInstance, AppAgent              the apps, their instances and an app's new agent, as coordination reads them

A refusal the application answers -- no app started, say -- is AgentAPI's own error (errors.py's Refused): the
application turns its own refusals into it at its edge.

Over the agent layer's socket (galaxia/agents/api/callbacks.py), each call is the agent layer's call back to the
application, its values in JSON as types.py makes them: the dataclasses here are types.py's Base (`to_dict`,
`from_dict`), and each GroupChange names itself by its TAG, so that the other side knows which it is.
"""

from dataclasses import dataclass, field
from typing import Any, ClassVar, Dict, List, Mapping, Optional, Protocol, Tuple, Union

from .errors import Refused
from .types import Base


@dataclass(frozen=True)
class App(Base):
    """An app the application runs."""
    name: str                   # what an agent's role and `ag actors new --<name>` call it
    label: str                  # what the user calls it (its manifest's label)
    starts_agent: bool          # it starts an agent of its own: one `ag actors new --<name>` may ask for
    about: str = ""             # what it is, in its own words (its manifest's description): `ag actors apps`


@dataclass(frozen=True)
class AppInstance(Base):
    """One opened copy of an app, in a group."""
    id: str
    app: str                    # the app's name
    title: str                  # what the user named it, else its own title ("" none)
    directory: Optional[str]    # what it works on, where it has one
    shown: str                  # as an agent reads it: its app's label, its name and its id
    used_by: str                # who may use it, as agents are told ("the agents in its task")
    one_per_group: bool         # a group has one at most: it is the group's, and stays with it


@dataclass(frozen=True)
class AppAgent(Base):
    """A new instance of an app, and the agent it started to work with it."""
    agent: str                  # the agent's id: its session's
    instance: str               # the instance's id
    directory: Optional[str]    # what the instance works on


@dataclass(frozen=True)
class GroupMade(Base):
    """A new group, made after what the user called it (a folder made a group of its own, or one made on the list):
    `group` its name as ag took it, `title` what the user called it -- the same, where ag took that."""
    TAG: ClassVar[str] = "group_made"
    group: str
    title: str


@dataclass(frozen=True)
class AgentsMoved(Base):
    """Agents moved from the group `source` into `group`: by a move, a folder made a group of its own, an agent taken
    out of every group (`group` its group of one, "self:<channel>") or back. The rest of each one's task went with it,
    and the apps of its task or folder. Told once ag's records and the agent layer's own rows have them in `group`."""
    TAG: ClassVar[str] = "agents_moved"
    source: str
    group: str
    items: Tuple[str, ...]      # all that moved: agents by channel, app instances as "app:<id>" (none closed)
    agents: Tuple[str, ...]     # the agents among them
    apps: Tuple[str, ...]       # the app instances that went with them, `group`'s now (by id)
    #: instances not moved but closed, each for `group`'s own one of its app (a group has one at most): {closed: kept}
    #: -- the agents that moved and used the closed one work with the kept one from now on
    replaced: Mapping[str, str] = field(default_factory=dict)
    #: of each instance closed, the agents it started among those that moved: their roles name the kept one already
    own_agents: Mapping[str, Tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class GroupMerged(Base):
    """The group `source` merged into `group`: a folder of it now (`folder`), every agent of it `group`'s, its apps
    moved or closed for `group`'s own one (`replaced`, as AgentsMoved's), and `source` gone from the list."""
    TAG: ClassVar[str] = "group_merged"
    source: str
    group: str
    folder: int
    agents: Tuple[str, ...]
    apps: Tuple[str, ...]
    replaced: Mapping[str, str] = field(default_factory=dict)
    own_agents: Mapping[str, Tuple[str, ...]] = field(default_factory=dict)


GroupChange = Union[GroupMade, AgentsMoved, GroupMerged]


class Application(Protocol):
    """What coordination asks of the application (module doc). Every call answers at once; none is the agent layer's to
    retry."""

    # -- the user's records of groups and agents

    def group_titles(self) -> Dict[str, str]:
        """{group: the user's title for it}, of the groups given one."""

    def give_title(self, group: str, title: str) -> None:
        """The group called `title` by the user from now on, as an agent's `ag groups rename` asks ("" takes it back)."""

    def saved(self, group: str) -> Dict[str, str]:
        """{agent: when it was saved}, of the group's agents the user saved for later -- each by the channel it was
        saved as: its own, or the one it was started under."""

    def save(self, group: str, agent: str) -> None:
        """The agent saved for later, as the bookmark in the list saves one (kept from when it first was)."""

    def unsave(self, group: str, agent: str) -> None:
        """The agent no longer saved for later."""

    def tasks(self, group: str) -> Dict[str, Any]:
        """The group's tasks: {tasks: [{id, name}] (oldest first), tasked: {item: its task's id}} -- an item an agent's
        channel, or an app's instance as "app:<its id>"; a task is two items or more."""

    # -- the apps

    def runs_apps(self) -> bool:
        """Whether apps run here at all (a platform serving): without, no app can move or be started."""

    def apps(self) -> Dict[str, App]:
        """The apps the application runs, by name."""

    def app_instances(self, group: str) -> List[AppInstance]:
        """The group's open app instances, as they were opened."""

    def start_app_agent(self, app: str, group: str, cwd: str, harness: str, model: Optional[str],
                        name: Optional[str]) -> AppAgent:
        """A new instance of `app` (one that starts an agent of its own) on `cwd`, and its agent in `group`, on
        `harness` and `model`, named `name` (none: as the app names it), attached to it. Refused, nothing started, for
        what the app refuses."""

    # -- told

    def groups_changed(self, change: GroupChange) -> None:
        """A change of groups made (module doc): the application's own records of what it touched brought along -- a
        new group's title; of what moved, the attachments it leaves across groups let go, its apps' instances moved
        (or closed for the other group's own one, whose agents then use that), its saved marks, seen marks, avatars,
        tasks and task links moved; a group merged away, its title and the rest kept for it alone dropped. Refused for
        what the application could not do."""

    def agent_discarded(self, group: str, agent: str) -> None:
        """An agent of `group` that never started, forgotten (AgentAPI's `discard`, or a folder closed with it in it):
        the application's own records of it gone too -- its saved mark, seen mark, avatar, its place in a task -- as the
        agent layer's are by then."""


class NoApplication:
    """The agent layer with no application (tests, a tool run without the platform): no titles, nothing saved, no
    tasks, no apps; what it is told, dropped."""

    def group_titles(self) -> Dict[str, str]:
        return {}

    def give_title(self, group: str, title: str) -> None:
        pass

    def saved(self, group: str) -> Dict[str, str]:
        return {}

    def save(self, group: str, agent: str) -> None:
        pass

    def unsave(self, group: str, agent: str) -> None:
        pass

    def tasks(self, group: str) -> Dict[str, Any]:
        return {"tasks": [], "tasked": {}}

    def runs_apps(self) -> bool:
        return False

    def apps(self) -> Dict[str, App]:
        return {}

    def app_instances(self, group: str) -> List[AppInstance]:
        return []

    def start_app_agent(self, app: str, group: str, cwd: str, harness: str, model: Optional[str],
                        name: Optional[str]) -> AppAgent:
        raise Refused(f"no app runs here to start {app}")

    def groups_changed(self, change: GroupChange) -> None:
        pass

    def agent_discarded(self, group: str, agent: str) -> None:
        pass
