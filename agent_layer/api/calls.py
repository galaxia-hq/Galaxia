"""AgentAPI's calls, typed: GENERATED from data/agent_api.json by `python -m agent_layer.api.generate` -- not edited by
hand (`--check`, and tests/test_agent_api.py, fail when it is stale). What the data says, as Python takes it
(definition.py):

    PROTOCOL_VERSION   what the two sides check as they connect (wire.py's hello): a change to a call or a type moves it
    AgentAPI           the interface (a Protocol): AgentAPI's calls, those still to be served among them
    Calls              every call served -- AgentAPI's and the transitional ones (DESIGN.md) -- a method each that hands
                       its name and its arguments, by name, to `_call`: the loopback's and the socket client's
    CALLS              {name: Call}: each call served, its parameters and its answer as Python takes them: what a call's
                       arguments and answer are made their types again by (types.py's `typed`), each side of the wire
    CALLBACKS          {service: {call: Call}}: what the daemon calls of the services the application registers
                       (callbacks.py), AWAY each one's rule while no application is connected, TOLD the events the
                       application tells of a service
    DAEMON             {call: Call}: the daemon's own calls, which the application asks besides AgentAPI's
"""

from typing import Any, Dict, Iterator, List, Optional, Protocol, Sequence, Tuple

from .application import App, AppAgent, AppInstance, GroupChange
from .definition import Call, Param
from .types import (ActorState, AgentId, AgentNow, AgentSummary, Change, Contributions, Event, EventPage, EventTypeSpec,
                    Harness, ModelSet, Node, Renamed, Ring, Sent, StartSpec, Started, ToolServer, Turn, Version)

PROTOCOL_VERSION = 2


class AgentAPI(Protocol):
    """The one interface the application layer uses to reach agents (DESIGN.md, "AgentAPI"): every command answers the
    Version its effect appears at in `changes` (start, send, rename and set_model in a type of their own, with it);
    errors are errors.py's. A call marked as not served yet is the design's, still to come (DESIGN.md's plan)."""

    # -- Agents

    def start(self, spec: StartSpec) -> Started:
        """A new agent, started as `spec` says (a coordinator: role "coordinator", `over` its node of the tree)."""

    def send(self, agent: AgentId, text: str, *, sender: Optional[str] = None, cid: Optional[str] = None,
             group: Optional[str] = None, cols: int = 120, rows: int = 32, fullscreen: Optional[bool] = False) -> Sent:
        """A message to the agent: now if its turn is over, else queued for when it is. `sender`: another agent's id or
        an app's name, which the agent is told. `cid`: the message's id, as the caller knows it. `group`: the group of
        an agent not started here, taken in to be messaged. A terminal the message opens: `cols` x `rows`, `fullscreen`
        as `open_terminal` takes it (None: as its harness runs best)."""

    def stop(self, agent: AgentId) -> Version:
        """Its turn stopped (Esc); an idle agent's process ended."""

    def answer(self, agent: AgentId, ask_id: str, choice: Dict[str, Any]) -> Version:
        """What it asks (its `asking`, the one whose id is `ask_id`) answered with `choice`: a question's answers, a
        plan taken or not, a permission given or not, a menu's option picked."""

    def close(self, agent: AgentId) -> Version:
        """Closed: its process ended, and none wanted until it is opened again (`reopen`); kept in the list's Closed.
        (Not served yet.)"""

    def reopen(self, agent: AgentId) -> Version:
        """A closed agent open again: its process started anew on its conversation. (Not served yet.)"""

    def discard(self, agent: AgentId) -> Version:
        """An agent that never started, forgotten."""

    def rename(self, agent: AgentId, name: str, *, group: Optional[str] = None, harness: Optional[str] = None,
               cwd: Optional[str] = None) -> Renamed:
        """Its name, here and inside its harness: what came of it there."""

    def agents(self, *, group: Optional[str] = None, closed: bool = False, page: Optional[int] = None
               ) -> List[AgentSummary]:
        """The agents, as a list shows them: `group`'s (None: every group's), the closed ones with `closed`, a page of
        them at a time (`page`). (Not served yet.)"""

    def state(self, agent: AgentId) -> ActorState:
        """What the agent is doing now (`state`'s reducer over ag's log), at the version it was at. NotFound: no such
        agent."""

    def agent_now(self, agent: AgentId, *, group: str) -> AgentNow:
        """What is the agent's now and not an event (`AgentNow`): its record as the home lists it, read for it alone
        (data.py's `actors`) -- the status the Sidebar shows -- and the runtime's queue and terminal. NotFound: the home
        lists no such agent of the group."""

    def detail(self, agent: AgentId, *, group: str) -> Dict[str, Any]:
        """Its model calls and the context each was given. `group`: as the history calls' -- the group the caller names
        the agent under, whose log holds it."""

    def harnesses(self) -> List[Harness]:
        """The harnesses an agent can run on here, and what is known of each: the default first."""

    def models(self, harness: str) -> Dict[str, Any]:
        """The models a new agent of the harness can run on: {models: [{slug, name, description}], default}."""

    # -- An agent's terminal

    def open_terminal(self, agent: AgentId, cols: int, rows: int, *, fullscreen: bool = False,
                      group: Optional[str] = None) -> str:
        """The agent's own terminal, started if it has none: its id, for `type`, `resize` and `output`. `group`: as
        `send`'s, the group of an agent not started here, taken in to be opened."""

    def type(self, terminal: str, data: bytes) -> None:
        """What was typed, as typed (sessions.py's `type`: a key that stops a turn held while the platform's own keys go
        in). `data` is UTF-8, the page's keys as it sends them."""

    def resize(self, terminal: str, cols: int, rows: int) -> None:
        """Its process told its new size (sessions.py's `resize`)."""

    def output(self, terminal: str) -> Iterator[bytes]:
        """What the terminal prints, from what it shows now. (Not served yet.)"""

    # -- Organization

    def tree(self) -> Node:
        """The organization tree: everything, its folders of groups, their groups, each group's folders and agents, and
        the coordinator over each node that has one. (Not served yet.)"""

    def make_group(self, name: str, *, as_title: bool = False, under: Optional[str] = None) -> Dict[str, Any]:
        """A new group -> {group: its name, title}. `as_title`: `name` is what the reader calls it, the group named
        after it as ag takes a name, in the folder of groups `under` (None: the list's top)."""

    def rename_group(self, name: str, to: str) -> Version:
        """The group called `to` from now on. (Not served yet.)"""

    def merge_groups(self, source: str, into: Optional[str], *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """`source` made a folder of `into`, in its folder `to_folder` (None: its top), everything of it going too ->
        what moved. `into` None: the group whose folder `source` is placed in, there."""

    def split_group(self, group: str, agents: Sequence[AgentId], into: Optional[str], *, folder: Optional[str] = None,
                    here: bool = False) -> Dict[str, Any]:
        """A group of its own made of the group's folder `folder`, or of one of its agents (on its own) -> what moved.
        `here`: placed where it was, in the group's folder. `into` None: named after what it is made of."""

    def move(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None, folder: Optional[str] = None,
             to_folder: Optional[str] = None) -> Dict[str, Any]:
        """The agents of the group `source` -- and every agent in its folder `folder`, the folder going too -- moved to
        `group`, in its folder `to_folder` (None: its top), each with the rest of its task -> what moved."""

    def make_folder(self, parent: str, name: str, *, group: Optional[str] = None) -> int:
        """A folder under the node `parent`: a group's, or a folder of groups -> its id."""

    def rename_folder(self, folder: str, name: str, *, group: Optional[str] = None) -> Version:
        """The folder ("folder:<id>" of `group`, or "groups:<id>") named `name`, what is in it still in it."""

    def move_folder(self, folder: str, parent: str, *, group: Optional[str] = None) -> Version:
        """The folder, and all in it, put under the node `parent`: a folder in a group ("folder:<id>" of `group`) at the
        group's top ("group:<name>") or in another of its folders; a folder of groups ("groups:<id>") at the list's top
        ("all") or in another."""

    def close_folder(self, folder: str, *, group: Optional[str] = None) -> List[Dict[str, Any]]:
        """The folder closed, and every agent in it -> the agents in it left open, each {channel, why}."""

    def file(self, agents: Sequence[AgentId], folder: Optional[str], *, group: Optional[str] = None,
             groups: Sequence[str] = ()) -> Version:
        """The agents put in the folder; None: at their group's top. `groups`: groups, put in a folder of groups ("all":
        the list's top)."""

    # -- History

    def events(self, agent: AgentId, *, group: str, after: int = 0, before: Optional[int] = None,
               types: Optional[Sequence[str]] = None, skip: Optional[Sequence[str]] = None, turns: Optional[int] = None,
               limit: int = 2000, preview: Optional[int] = 4000, stored: bool = False,
               reads_after: Optional[int] = None, cwd: Optional[str] = None, calls: Optional[Sequence[str]] = None
               ) -> EventPage:
        """A page of the agent's events (`EventPage`; agent_layer/log/events.py): after row `after` (its cursor) and
        before row `before` (None: to the newest), of `types` alone (None: any) and none of `skip`, `limit` at most --
        or from the `turns`-th newest message that opens a turn (a long session's first read: its latest turns' rows),
        where that is later. Each event as it was stored, a conversation's as its harness's rules read it (`parts`; its
        text and payload too with `stored`), every body longer than `preview` characters cut to it (None: none), but the
        user's and the model's words and its thinking. With them the agent's events withdrawn now, and its model calls
        after read `reads_after` (-1: from the one before the page's first row; None: none). Read in the session's
        directory `cwd`, each call's reading of files too (`files` in its parts, a file touch's `reading`). `calls`: the
        file touches of these calls alone, wherever they were stored. `group`: as the history calls'."""

    def event_body(self, agent: AgentId, row: int, path: Sequence[Any], *, group: str) -> Any:
        """One body of the agent's event of row `row`, whole: the value at `path` in it (a Cut's), as `events` has it
        with nothing cut. NotFound: no such event of the agent, or nothing there."""

    def event(self, row: int) -> Event:
        """One event of ag's log, by its row. NotFound: none. (Not served yet.)"""

    def turns(self, agent: AgentId, *, after: Optional[int] = None) -> List[Turn]:
        """The agent's turns, oldest first, those after turn `after`. (Not served yet.)"""

    def transcript(self, agent: AgentId, *, group: str, after: Optional[int] = None, before: Optional[int] = None
                   ) -> Dict[str, Any]:
        """data.transcript: its conversation, after row `after` or before row `before`."""

    def read(self, read_id: int, *, group: str) -> Dict[str, Any]:
        """What one model call was given: each item, in order."""

    def search(self, group: str, query: str, *, agent: Optional[AgentId] = None) -> Dict[str, Any]:
        """The events whose words hold the query: {hits: [{row_id, snippet}], more (there are others)}."""

    def files(self, agent: AgentId, *, group: str, turn: Optional[int] = None, cwd: str = "") -> Dict[str, Any]:
        """The files the agent's calls touched, by turn; relative paths taken from `cwd`."""

    def file_changes(self, agent: AgentId, path: str, since: float, *, group: str, cwd: str = "") -> Dict[str, Any]:
        """Its calls that changed the file since then: {path, changes, home}."""

    def image(self, row: int, call_id: str, *, group: str) -> Tuple[str, bytes]:
        """The image a call's result holds: its media type and its bytes. NotFound: none."""

    def build(self, agent: AgentId, *, group: str) -> Dict[str, Any]:
        """The agent's group's policy asked to build its history now: what the policy says came of it (ag's {started},
        {running}, {few}, {failed}; {} for a policy that does not build). The build is in the log."""

    def complete(self, group: str, rows: Sequence[Any], instruction: str, *, request: str = "",
                 purpose: str = "complete") -> str:
        """The group's model run over those events (each a row, or a [first, last] run of them) with the instruction
        (its system message), `request` before the events in its prompt, logged as `purpose`: a job's id, its result in
        `changes`. Refused: no rows picked of the group's, or too many for one call."""

    def save_for_harness(self, kind: str, made: Dict[str, Any], target: str, *, directory: str = "",
                         harness: Optional[str] = None, version: str = "") -> Dict[str, Any]:
        """What the group's model made of picked history -- an AGENTS.md ("agents"), memories ("memory"), a skill
        ("skill"): `made` {output, memories, name} -- saved where `harness` reads it, its paths and formats the
        harness's: `target` "dir" (the sessions of `directory`) or "user" (every one of this user's). Without `version`,
        the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's `version`,
        written -> {saved: [paths], where}. Refused: what can't be saved there, or a file changed since the plan."""

    # -- Apps' events

    def insert(self, group: str, events: Sequence[Dict[str, Any]], *, agent: Optional[AgentId] = None,
               properties: Optional[Dict[str, Any]] = None, types: Sequence[EventTypeSpec] = ()) -> Version:
        """Events put in the group's log: the one way anything writes to it. Each in `agent`'s channel, with
        `properties` beside it (an app's: {app, instance}); `types`, the event types it declares, declared first, as
        plain data (EventTypeSpec: a name and its PropertySpecs), of which the agent layer makes ag's own. NotFound: the
        group has no log yet (its first agent's first call makes it)."""

    def app_events(self, group: str, types: Sequence[str], *, after: int = 0, agent: Optional[AgentId] = None,
                   agents: Optional[Sequence[AgentId]] = None, properties: Optional[Dict[str, str]] = None,
                   limit: Optional[int] = None) -> List[Event]:
        """The group's events of `types` after row `after`, oldest first, `limit` at most: in `agent`'s channel, in one
        of `agents`', and with `properties` beside them (an app's instance's: {app, instance}), as many as are given."""

    # -- Settings, identity

    def config(self) -> Dict[str, Any]:
        """ag's settings (its config.toml): the model its policies call, its policies, its pollers."""

    def set_model(self, model: str, *, api_base: Optional[str] = None, key_env: Optional[str] = None) -> ModelSet:
        """The model ag's policies call, run on `api_base` with the key in the environment variable `key_env` (None: as
        they are; "": none): what ag says it now runs on."""

    def set_defaults(self, version: str, *, policy: Optional[str] = None, pollers: Optional[Sequence[str]] = None,
                     gatherer: Optional[str] = None) -> Dict[str, Any]:
        """What a new group gets -- its policy, its pollers -- and the group ag files a harness it starts into when none
        is named, each given set in ag's settings as they were read (`version`, as `config` answers it): ag's settings
        now. Invalid: one ag does not take. Refused: no settings yet, or they changed since they were read."""

    def save_config(self, text: str, version: str) -> Dict[str, Any]:
        """ag's settings, its config.toml, replaced by `text`, as the reader edited the one they read (`version`): as
        `config` answers them. Invalid: it does not parse. Refused: it changed since it was read."""

    def whoami(self, token: str) -> AgentId:
        """The agent a token was given to (NotFound: none). (Not served yet.)"""

    def contribute(self, contributions: Contributions) -> None:
        """What every agent started from now on is given. (Not served yet.)"""

    # -- Feeds

    def changes(self, since: Optional[Version] = None) -> List[Change]:
        """The agents whose state changed after version `since`, each as it is now, oldest change first (one discarded
        as a deletion); `since` None: every agent listed, a snapshot. A list for now; a feed, every change then each as
        it comes, once the application follows it (DESIGN.md's plan)."""

    def new_events(self, *, after: int, group: Optional[str] = None) -> Iterator[Event]:
        """Each event of ag's log after row `after` (of `group`, None: every group's), then each as it is written: a
        feed. (Not served yet.)"""


class Calls:
    """Every call served, a method each: its name and its arguments, by name, handed to `_call`, which answers it (the
    loopback's, the socket client's)."""

    def _call(self, name: str, args: Dict[str, Any]) -> Any:
        raise NotImplementedError

    def start(self, spec: StartSpec) -> Started:
        """A new agent, started as `spec` says (a coordinator: role "coordinator", `over` its node of the tree)."""
        return self._call("start", {"spec": spec})

    def send(self, agent: AgentId, text: str, *, sender: Optional[str] = None, cid: Optional[str] = None,
             group: Optional[str] = None, cols: int = 120, rows: int = 32, fullscreen: Optional[bool] = False) -> Sent:
        """A message to the agent: now if its turn is over, else queued for when it is. `sender`: another agent's id or
        an app's name, which the agent is told. `cid`: the message's id, as the caller knows it. `group`: the group of
        an agent not started here, taken in to be messaged. A terminal the message opens: `cols` x `rows`, `fullscreen`
        as `open_terminal` takes it (None: as its harness runs best)."""
        return self._call("send", {"agent": agent, "text": text, "sender": sender, "cid": cid, "group": group,
                                   "cols": cols, "rows": rows, "fullscreen": fullscreen})

    def stop(self, agent: AgentId) -> Version:
        """Its turn stopped (Esc); an idle agent's process ended."""
        return self._call("stop", {"agent": agent})

    def answer(self, agent: AgentId, ask_id: str, choice: Dict[str, Any]) -> Version:
        """What it asks (its `asking`, the one whose id is `ask_id`) answered with `choice`: a question's answers, a
        plan taken or not, a permission given or not, a menu's option picked."""
        return self._call("answer", {"agent": agent, "ask_id": ask_id, "choice": choice})

    def discard(self, agent: AgentId) -> Version:
        """An agent that never started, forgotten."""
        return self._call("discard", {"agent": agent})

    def rename(self, agent: AgentId, name: str, *, group: Optional[str] = None, harness: Optional[str] = None,
               cwd: Optional[str] = None) -> Renamed:
        """Its name, here and inside its harness: what came of it there."""
        return self._call("rename", {"agent": agent, "name": name, "group": group, "harness": harness, "cwd": cwd})

    def state(self, agent: AgentId) -> ActorState:
        """What the agent is doing now (`state`'s reducer over ag's log), at the version it was at. NotFound: no such
        agent."""
        return self._call("state", {"agent": agent})

    def agent_now(self, agent: AgentId, *, group: str) -> AgentNow:
        """What is the agent's now and not an event (`AgentNow`): its record as the home lists it, read for it alone
        (data.py's `actors`) -- the status the Sidebar shows -- and the runtime's queue and terminal. NotFound: the home
        lists no such agent of the group."""
        return self._call("agent_now", {"agent": agent, "group": group})

    def detail(self, agent: AgentId, *, group: str) -> Dict[str, Any]:
        """Its model calls and the context each was given. `group`: as the history calls' -- the group the caller names
        the agent under, whose log holds it."""
        return self._call("detail", {"agent": agent, "group": group})

    def harnesses(self) -> List[Harness]:
        """The harnesses an agent can run on here, and what is known of each: the default first."""
        return self._call("harnesses", {})

    def models(self, harness: str) -> Dict[str, Any]:
        """The models a new agent of the harness can run on: {models: [{slug, name, description}], default}."""
        return self._call("models", {"harness": harness})

    def open_terminal(self, agent: AgentId, cols: int, rows: int, *, fullscreen: bool = False,
                      group: Optional[str] = None) -> str:
        """The agent's own terminal, started if it has none: its id, for `type`, `resize` and `output`. `group`: as
        `send`'s, the group of an agent not started here, taken in to be opened."""
        return self._call("open_terminal", {"agent": agent, "cols": cols, "rows": rows, "fullscreen": fullscreen,
                                            "group": group})

    def type(self, terminal: str, data: bytes) -> None:
        """What was typed, as typed (sessions.py's `type`: a key that stops a turn held while the platform's own keys go
        in). `data` is UTF-8, the page's keys as it sends them."""
        return self._call("type", {"terminal": terminal, "data": data})

    def resize(self, terminal: str, cols: int, rows: int) -> None:
        """Its process told its new size (sessions.py's `resize`)."""
        return self._call("resize", {"terminal": terminal, "cols": cols, "rows": rows})

    def make_group(self, name: str, *, as_title: bool = False, under: Optional[str] = None) -> Dict[str, Any]:
        """A new group -> {group: its name, title}. `as_title`: `name` is what the reader calls it, the group named
        after it as ag takes a name, in the folder of groups `under` (None: the list's top)."""
        return self._call("make_group", {"name": name, "as_title": as_title, "under": under})

    def merge_groups(self, source: str, into: Optional[str], *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """`source` made a folder of `into`, in its folder `to_folder` (None: its top), everything of it going too ->
        what moved. `into` None: the group whose folder `source` is placed in, there."""
        return self._call("merge_groups", {"source": source, "into": into, "to_folder": to_folder})

    def split_group(self, group: str, agents: Sequence[AgentId], into: Optional[str], *, folder: Optional[str] = None,
                    here: bool = False) -> Dict[str, Any]:
        """A group of its own made of the group's folder `folder`, or of one of its agents (on its own) -> what moved.
        `here`: placed where it was, in the group's folder. `into` None: named after what it is made of."""
        return self._call("split_group", {"group": group, "agents": agents, "into": into, "folder": folder, "here": here
                                          })

    def move(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None, folder: Optional[str] = None,
             to_folder: Optional[str] = None) -> Dict[str, Any]:
        """The agents of the group `source` -- and every agent in its folder `folder`, the folder going too -- moved to
        `group`, in its folder `to_folder` (None: its top), each with the rest of its task -> what moved."""
        return self._call("move", {"agents": agents, "group": group, "source": source, "folder": folder,
                                   "to_folder": to_folder})

    def make_folder(self, parent: str, name: str, *, group: Optional[str] = None) -> int:
        """A folder under the node `parent`: a group's, or a folder of groups -> its id."""
        return self._call("make_folder", {"parent": parent, "name": name, "group": group})

    def rename_folder(self, folder: str, name: str, *, group: Optional[str] = None) -> Version:
        """The folder ("folder:<id>" of `group`, or "groups:<id>") named `name`, what is in it still in it."""
        return self._call("rename_folder", {"folder": folder, "name": name, "group": group})

    def move_folder(self, folder: str, parent: str, *, group: Optional[str] = None) -> Version:
        """The folder, and all in it, put under the node `parent`: a folder in a group ("folder:<id>" of `group`) at the
        group's top ("group:<name>") or in another of its folders; a folder of groups ("groups:<id>") at the list's top
        ("all") or in another."""
        return self._call("move_folder", {"folder": folder, "parent": parent, "group": group})

    def close_folder(self, folder: str, *, group: Optional[str] = None) -> List[Dict[str, Any]]:
        """The folder closed, and every agent in it -> the agents in it left open, each {channel, why}."""
        return self._call("close_folder", {"folder": folder, "group": group})

    def file(self, agents: Sequence[AgentId], folder: Optional[str], *, group: Optional[str] = None,
             groups: Sequence[str] = ()) -> Version:
        """The agents put in the folder; None: at their group's top. `groups`: groups, put in a folder of groups ("all":
        the list's top)."""
        return self._call("file", {"agents": agents, "folder": folder, "group": group, "groups": groups})

    def events(self, agent: AgentId, *, group: str, after: int = 0, before: Optional[int] = None,
               types: Optional[Sequence[str]] = None, skip: Optional[Sequence[str]] = None, turns: Optional[int] = None,
               limit: int = 2000, preview: Optional[int] = 4000, stored: bool = False,
               reads_after: Optional[int] = None, cwd: Optional[str] = None, calls: Optional[Sequence[str]] = None
               ) -> EventPage:
        """A page of the agent's events (`EventPage`; agent_layer/log/events.py): after row `after` (its cursor) and
        before row `before` (None: to the newest), of `types` alone (None: any) and none of `skip`, `limit` at most --
        or from the `turns`-th newest message that opens a turn (a long session's first read: its latest turns' rows),
        where that is later. Each event as it was stored, a conversation's as its harness's rules read it (`parts`; its
        text and payload too with `stored`), every body longer than `preview` characters cut to it (None: none), but the
        user's and the model's words and its thinking. With them the agent's events withdrawn now, and its model calls
        after read `reads_after` (-1: from the one before the page's first row; None: none). Read in the session's
        directory `cwd`, each call's reading of files too (`files` in its parts, a file touch's `reading`). `calls`: the
        file touches of these calls alone, wherever they were stored. `group`: as the history calls'."""
        return self._call("events", {"agent": agent, "group": group, "after": after, "before": before, "types": types,
                                     "skip": skip, "turns": turns, "limit": limit, "preview": preview, "stored": stored,
                                     "reads_after": reads_after, "cwd": cwd, "calls": calls})

    def event_body(self, agent: AgentId, row: int, path: Sequence[Any], *, group: str) -> Any:
        """One body of the agent's event of row `row`, whole: the value at `path` in it (a Cut's), as `events` has it
        with nothing cut. NotFound: no such event of the agent, or nothing there."""
        return self._call("event_body", {"agent": agent, "row": row, "path": path, "group": group})

    def transcript(self, agent: AgentId, *, group: str, after: Optional[int] = None, before: Optional[int] = None
                   ) -> Dict[str, Any]:
        """data.transcript: its conversation, after row `after` or before row `before`."""
        return self._call("transcript", {"agent": agent, "group": group, "after": after, "before": before})

    def read(self, read_id: int, *, group: str) -> Dict[str, Any]:
        """What one model call was given: each item, in order."""
        return self._call("read", {"read_id": read_id, "group": group})

    def search(self, group: str, query: str, *, agent: Optional[AgentId] = None) -> Dict[str, Any]:
        """The events whose words hold the query: {hits: [{row_id, snippet}], more (there are others)}."""
        return self._call("search", {"group": group, "query": query, "agent": agent})

    def files(self, agent: AgentId, *, group: str, turn: Optional[int] = None, cwd: str = "") -> Dict[str, Any]:
        """The files the agent's calls touched, by turn; relative paths taken from `cwd`."""
        return self._call("files", {"agent": agent, "group": group, "turn": turn, "cwd": cwd})

    def file_changes(self, agent: AgentId, path: str, since: float, *, group: str, cwd: str = "") -> Dict[str, Any]:
        """Its calls that changed the file since then: {path, changes, home}."""
        return self._call("file_changes", {"agent": agent, "path": path, "since": since, "group": group, "cwd": cwd})

    def image(self, row: int, call_id: str, *, group: str) -> Tuple[str, bytes]:
        """The image a call's result holds: its media type and its bytes. NotFound: none."""
        return self._call("image", {"row": row, "call_id": call_id, "group": group})

    def build(self, agent: AgentId, *, group: str) -> Dict[str, Any]:
        """The agent's group's policy asked to build its history now: what the policy says came of it (ag's {started},
        {running}, {few}, {failed}; {} for a policy that does not build). The build is in the log."""
        return self._call("build", {"agent": agent, "group": group})

    def complete(self, group: str, rows: Sequence[Any], instruction: str, *, request: str = "",
                 purpose: str = "complete") -> str:
        """The group's model run over those events (each a row, or a [first, last] run of them) with the instruction
        (its system message), `request` before the events in its prompt, logged as `purpose`: a job's id, its result in
        `changes`. Refused: no rows picked of the group's, or too many for one call."""
        return self._call("complete", {"group": group, "rows": rows, "instruction": instruction, "request": request,
                                       "purpose": purpose})

    def save_for_harness(self, kind: str, made: Dict[str, Any], target: str, *, directory: str = "",
                         harness: Optional[str] = None, version: str = "") -> Dict[str, Any]:
        """What the group's model made of picked history -- an AGENTS.md ("agents"), memories ("memory"), a skill
        ("skill"): `made` {output, memories, name} -- saved where `harness` reads it, its paths and formats the
        harness's: `target` "dir" (the sessions of `directory`) or "user" (every one of this user's). Without `version`,
        the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's `version`,
        written -> {saved: [paths], where}. Refused: what can't be saved there, or a file changed since the plan."""
        return self._call("save_for_harness", {"kind": kind, "made": made, "target": target, "directory": directory,
                                               "harness": harness, "version": version})

    def insert(self, group: str, events: Sequence[Dict[str, Any]], *, agent: Optional[AgentId] = None,
               properties: Optional[Dict[str, Any]] = None, types: Sequence[EventTypeSpec] = ()) -> Version:
        """Events put in the group's log: the one way anything writes to it. Each in `agent`'s channel, with
        `properties` beside it (an app's: {app, instance}); `types`, the event types it declares, declared first, as
        plain data (EventTypeSpec: a name and its PropertySpecs), of which the agent layer makes ag's own. NotFound: the
        group has no log yet (its first agent's first call makes it)."""
        return self._call("insert", {"group": group, "events": events, "agent": agent, "properties": properties,
                                     "types": types})

    def app_events(self, group: str, types: Sequence[str], *, after: int = 0, agent: Optional[AgentId] = None,
                   agents: Optional[Sequence[AgentId]] = None, properties: Optional[Dict[str, str]] = None,
                   limit: Optional[int] = None) -> List[Event]:
        """The group's events of `types` after row `after`, oldest first, `limit` at most: in `agent`'s channel, in one
        of `agents`', and with `properties` beside them (an app's instance's: {app, instance}), as many as are given."""
        return self._call("app_events", {"group": group, "types": types, "after": after, "agent": agent,
                                         "agents": agents, "properties": properties, "limit": limit})

    def config(self) -> Dict[str, Any]:
        """ag's settings (its config.toml): the model its policies call, its policies, its pollers."""
        return self._call("config", {})

    def set_model(self, model: str, *, api_base: Optional[str] = None, key_env: Optional[str] = None) -> ModelSet:
        """The model ag's policies call, run on `api_base` with the key in the environment variable `key_env` (None: as
        they are; "": none): what ag says it now runs on."""
        return self._call("set_model", {"model": model, "api_base": api_base, "key_env": key_env})

    def set_defaults(self, version: str, *, policy: Optional[str] = None, pollers: Optional[Sequence[str]] = None,
                     gatherer: Optional[str] = None) -> Dict[str, Any]:
        """What a new group gets -- its policy, its pollers -- and the group ag files a harness it starts into when none
        is named, each given set in ag's settings as they were read (`version`, as `config` answers it): ag's settings
        now. Invalid: one ag does not take. Refused: no settings yet, or they changed since they were read."""
        return self._call("set_defaults", {"version": version, "policy": policy, "pollers": pollers,
                                           "gatherer": gatherer})

    def save_config(self, text: str, version: str) -> Dict[str, Any]:
        """ag's settings, its config.toml, replaced by `text`, as the reader edited the one they read (`version`): as
        `config` answers them. Invalid: it does not parse. Refused: it changed since it was read."""
        return self._call("save_config", {"text": text, "version": version})

    def changes(self, since: Optional[Version] = None) -> List[Change]:
        """The agents whose state changed after version `since`, each as it is now, oldest change first (one discarded
        as a deletion); `since` None: every agent listed, a snapshot. A list for now; a feed, every change then each as
        it comes, once the application follows it (DESIGN.md's plan)."""
        return self._call("changes", {"since": since})

    def actors_op(self, actor: str, op: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """What the agent `actor`'s `ag actors <op>` asked, `body` its options: coordination.py's answer."""
        return self._call("actors_op", {"actor": actor, "op": op, "body": body})

    def home_records(self, group: str, agents: Sequence[AgentId]) -> List[Dict[str, Any]]:
        """The records of those agents of the group, each with its session, as the home lists them (data.py's `actors`):
        read for them alone."""
        return self._call("home_records", {"group": group, "agents": agents})

    def put_away(self, agent: AgentId, unused_since: float) -> bool:
        """The platform's own process for the agent ended as the platform's own end ends it, kept -- shown Idle, and
        resumed by its next message or terminal -- if nothing was done with it since `unused_since` (sessions.py's
        `put_away`): whether it was."""
        return self._call("put_away", {"agent": agent, "unused_since": unused_since})

    def session(self, agent: AgentId) -> Dict[str, Any]:
        """The agent's session, as `sessions` lists it."""
        return self._call("session", {"agent": agent})

    def sessions(self) -> List[Dict[str, Any]]:
        """Every session started from the platform, newest first, as its table has it (sessions.py's `list`)."""
        return self._call("sessions", {})

    def output_after(self, terminal: str, since: int, wait: float = 0.0
                     ) -> Optional[Tuple[bytes, int, bool, Optional[int]]]:
        """What the terminal printed after byte `since`, waiting up to `wait` seconds for something (sessions.py's
        `output`): (those bytes, where they end, whether they start further back than asked -- all that is kept --, its
        exit code or None). None: it has no terminal. A reading that starts over has a full screen drawn all again by
        its process (sessions.py's `redraw`), as what is kept may not hold all of it."""
        return self._call("output_after", {"terminal": terminal, "since": since, "wait": wait})

    def delete_folder(self, folder: str, *, group: Optional[str] = None) -> Version:
        """The folder ("folder:<id>" of `group`, or "groups:<id>") gone, what was in it moved up into the one it was in
        (folders.py's `delete`, gatherer_folders.py's)."""
        return self._call("delete_folder", {"folder": folder, "group": group})

    def folders_in_groups(self) -> Dict[str, Dict[str, Any]]:
        """Every group's folders and what is filed in them, as the home has them (folders.py's `stored`): {group:
        {folders: [{id, parent, name, closed}], filed: {channel: folder id}}}."""
        return self._call("folders_in_groups", {})

    def folders_of_groups(self) -> Dict[str, Any]:
        """The folders groups are kept in, and the groups in each (gatherer_folders.py's `stored`): {folders: [{id,
        parent, name}], filed: {group: folder id}}."""
        return self._call("folders_of_groups", {})

    def groups_op(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """What `ag groups` asked, `body` its `op` and options: group_admin.py's answer, {said: [lines], done, ...}; the
        list rung once something was done."""
        return self._call("groups_op", {"body": body})

    def merge_plan(self, source: str, into: str, *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """What `merge_groups` would do, nothing done, for the page to ask first (groups.py's `merge_plan`): {from, to,
        into, folder: the name it would have, actors, before, apps}."""
        return self._call("merge_plan", {"source": source, "into": into, "to_folder": to_folder})

    def move_plan(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None,
                  folder: Optional[str] = None) -> Dict[str, Any]:
        """What `move` would do, nothing done, for the page to ask first (groups.py's `plan`): {actors, from, to,
        folder, before, after, apps}."""
        return self._call("move_plan", {"agents": agents, "group": group, "source": source, "folder": folder})

    def place_group(self, group: str, to: Optional[str], *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """groups.py's `place`: the group put in group `to`'s folder `to_folder` (None: its top), keeping its own group;
        `to` "" or None: back at the list's top -> {group, in, folder}."""
        return self._call("place_group", {"group": group, "to": to, "to_folder": to_folder})

    def places(self) -> Dict[str, Dict[str, Any]]:
        """Each group placed in another group's folder (groups.py's `places`): {group: {in, folder}}."""
        return self._call("places", {})

    def reopen_folder(self, folder: str, *, group: Optional[str] = None) -> Version:
        """A closed folder in a group open again, and the folders in it, its agents as they are (folders.py's `reopen`).
        """
        return self._call("reopen_folder", {"folder": folder, "group": group})

    def agent_history(self, agent: str, first_row: int, last_row: Optional[int] = None, *, group: str
                      ) -> Dict[str, Any]:
        """data.history: the agent's own events from row `first_row` (to `last_row`), each clipped; to its newest, what
        its model answered that no call has stored yet."""
        return self._call("agent_history", {"agent": agent, "first_row": first_row, "last_row": last_row, "group": group
                                            })

    def event_parts(self, row: int, *, group: str) -> Dict[str, Any]:
        """history.event: one event as the transcript shows it, in parts."""
        return self._call("event_parts", {"row": row, "group": group})

    def history_text(self, group: str, rows: Sequence[Any]) -> str:
        """history.render, whole: the events `rows` as one Markdown transcript, by agent, task and turn."""
        return self._call("history_text", {"group": group, "rows": rows})

    def job(self, job_id: str, *, wait: float = 0) -> Dict[str, Any]:
        """A `complete` job as it is once it is over, or `wait` seconds have passed (0: now): {id, rows, messages,
        turns, channels, dirs, tokens, prompt_tokens, running, model, output, error, finished}. NotFound: no such job,
        or one over long ago."""
        return self._call("job", {"job_id": job_id, "wait": wait})

    def outline(self, group: str, *, agent: Optional[str] = None, after: int = 0) -> Dict[str, Any]:
        """history.outline: the group's events after row `after` (the agent's only, with one), light; ag's tasks of
        them, and each agent's latest build."""
        return self._call("outline", {"group": group, "agent": agent, "after": after})

    def read_by_kind(self, read_id: int, *, group: str) -> Dict[str, Any]:
        """data.read: what the read put in the context, by kind -- each group's and each name's tokens and items."""
        return self._call("read_by_kind", {"read_id": read_id, "group": group})

    def stop_job(self, job_id: str) -> None:
        """A `complete` job's process stopped, if it runs: its answer says so ("stopped")."""
        return self._call("stop_job", {"job_id": job_id})

    def stored_events(self, group: str, rows: Sequence[Any]) -> List[Dict[str, Any]]:
        """history.stored: the events `rows` as stored, each payload parsed."""
        return self._call("stored_events", {"group": group, "rows": rows})

    def group_names(self) -> List[str]:
        """The home's groups, by name (data.py's `gatherer_names`): each with a log or a config of its own, but those
        merged into another."""
        return self._call("group_names", {})

    def has_calls(self, agent: AgentId, *, group: str) -> bool:
        """Whether the agent has made a model call (sessions.py's `_has_calls`): its harness has saved it then."""
        return self._call("has_calls", {"agent": agent, "group": group})

    def has_log(self, group: str) -> bool:
        """Whether `group` has its log yet -- ag's database of it, its own or the home's one (home.py's `db_path`): a
        new group has none until its first agent's first event, and the apps' host holds its records till then."""
        return self._call("has_log", {"group": group})

    def merged(self) -> bool:
        """Whether every group's log is the home's one database, once `ag home merge` made it (home.py's `merged`): what
        an app tells a group's agents with no channel then names the group, or the home's every agent would get it."""
        return self._call("merged", {})

    def runs_under(self, group: str) -> str:
        """The group ag runs a write of `group`'s under (groups.py's `runs_under`): `group` -- or, an agent on its own's
        (`self:<id>`), the group it left: ag keeps a log for the home's groups alone."""
        return self._call("runs_under", {"group": group})

    def set_role(self, agent: AgentId, role: Optional[str]) -> Version:
        """The role of an agent the platform started (sessions.py's `set_role`): an app's own agent's, the app and
        instance it is of, once another app took the instance over."""
        return self._call("set_role", {"agent": agent, "role": role})

    def writers(self, directories: Sequence[str], since: float) -> Dict[str, List[Dict[str, Any]]]:
        """The agents that changed a file under any of the directories since `since` (seconds), by the file's path from
        its directory: [{gatherer, channel, at, how}], each agent's latest change, the latest first (files.py's
        `writers`)."""
        return self._call("writers", {"directories": directories, "since": since})

    def chat_view(self, agent: str, *, group: str, turns_from: Optional[int] = None, turns_to: Optional[int] = None
                  ) -> Dict[str, Any]:
        """What Chat shows of an agent (`chat_view.of`): of its turns, those from `turns_from` to `turns_to` (None: the
        latest files.WINDOW, to the end), its `turns_from` and `turns_count` saying which"""
        return self._call("chat_view", {"agent": agent, "group": group, "turns_from": turns_from, "turns_to": turns_to})

    def home_agents(self, app_record_types: Sequence[str] = ()) -> Dict[str, Any]:
        """Every group and its agents (data.py's `home`), as the agent layer reads them, with no change of groups half
        made (groups.py's `settled`: one being made waited for, up to SETTLE_SECONDS): what the application folds its
        own records into, which a change of groups brings along once it has told the application. With each group read,
        the records of `app_record_types` the app host kept of its instances, oldest first (`app_records`). Then a name
        held for an agent's terminal is typed there, once its turn is over (`_renames_due`). Refused: the platform's
        database stayed locked (sqlite's OperationalError), the home not read now."""
        return self._call("home_agents", {"app_record_types": app_record_types})

    def listening(self) -> str:
        """How the home's changes are known, as the platform says when it starts"""
        return self._call("listening", {})

    def rings(self, since: Optional[Version] = None) -> Iterator[Ring]:
        """The agent layer's hub's changes after version `since` (None: from now on), each as it comes, until it shuts
        down (rings.py's `RingsHub.rings`). Over parts with no hub of rings -- the log's calls alone -- none ever."""
        return self._call("rings", {"since": since})

    def serve_at(self, url: str) -> None:
        """Nothing: where agents' `ag actors` reach the platform (the daemon: the newest application's)"""
        return self._call("serve_at", {"url": url})

    def shutdown(self) -> None:
        """Nothing: the agent side stopped (listener, fallback, coordination, sessions). Over the socket the client's
        own: its connection ended, the daemon left running"""
        return self._call("shutdown", {})

    def snapshot(self, app_record_types: Sequence[str] = ()) -> Optional[Dict[str, Any]]:
        """The agents' part of a page with no server (data.py's `snapshot`): `home_agents`, every agent over time, its
        last read's contents. The application folds in its own (application_layer/server/views/home.py)."""
        return self._call("snapshot", {"app_record_types": app_record_types})

    def start_options(self) -> Dict[str, Any]:
        """What a new agent can start with: permission modes, terminals, harnesses"""
        return self._call("start_options", {})

    def start_watching(self) -> None:
        """Nothing: ag followed (its notifications, the fallback check, older tables made new, the first read). The
        daemon does it as it starts, and answers the call with nothing"""
        return self._call("start_watching", {})

    def tree_text(self, actor: str, where: str) -> str:
        """`platform_ls`: the platform as an agent walks it"""
        return self._call("tree_text", {"actor": actor, "where": where})


CALLS: Dict[str, Call] = {
    "start": Call("start", (
        Param("spec", StartSpec),
    ), Started),
    "send": Call("send", (
        Param("agent", AgentId),
        Param("text", str),
        Param("sender", Optional[str], None, keyword=True),
        Param("cid", Optional[str], None, keyword=True),
        Param("group", Optional[str], None, keyword=True),
        Param("cols", int, 120, keyword=True),
        Param("rows", int, 32, keyword=True),
        Param("fullscreen", Optional[bool], False, keyword=True),
    ), Sent),
    "stop": Call("stop", (
        Param("agent", AgentId),
    ), Version),
    "answer": Call("answer", (
        Param("agent", AgentId),
        Param("ask_id", str),
        Param("choice", Dict[str, Any]),
    ), Version),
    "discard": Call("discard", (
        Param("agent", AgentId),
    ), Version),
    "rename": Call("rename", (
        Param("agent", AgentId),
        Param("name", str),
        Param("group", Optional[str], None, keyword=True),
        Param("harness", Optional[str], None, keyword=True),
        Param("cwd", Optional[str], None, keyword=True),
    ), Renamed),
    "state": Call("state", (
        Param("agent", AgentId),
    ), ActorState),
    "agent_now": Call("agent_now", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
    ), AgentNow),
    "detail": Call("detail", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
    ), Dict[str, Any]),
    "harnesses": Call("harnesses", (), List[Harness]),
    "models": Call("models", (
        Param("harness", str),
    ), Dict[str, Any]),
    "open_terminal": Call("open_terminal", (
        Param("agent", AgentId),
        Param("cols", int),
        Param("rows", int),
        Param("fullscreen", bool, False, keyword=True),
        Param("group", Optional[str], None, keyword=True),
    ), str),
    "type": Call("type", (
        Param("terminal", str),
        Param("data", bytes),
    ), None),
    "resize": Call("resize", (
        Param("terminal", str),
        Param("cols", int),
        Param("rows", int),
    ), None),
    "make_group": Call("make_group", (
        Param("name", str),
        Param("as_title", bool, False, keyword=True),
        Param("under", Optional[str], None, keyword=True),
    ), Dict[str, Any]),
    "merge_groups": Call("merge_groups", (
        Param("source", str),
        Param("into", Optional[str]),
        Param("to_folder", Optional[str], None, keyword=True),
    ), Dict[str, Any]),
    "split_group": Call("split_group", (
        Param("group", str),
        Param("agents", Sequence[AgentId]),
        Param("into", Optional[str]),
        Param("folder", Optional[str], None, keyword=True),
        Param("here", bool, False, keyword=True),
    ), Dict[str, Any]),
    "move": Call("move", (
        Param("agents", Sequence[AgentId]),
        Param("group", str),
        Param("source", Optional[str], None, keyword=True),
        Param("folder", Optional[str], None, keyword=True),
        Param("to_folder", Optional[str], None, keyword=True),
    ), Dict[str, Any]),
    "make_folder": Call("make_folder", (
        Param("parent", str),
        Param("name", str),
        Param("group", Optional[str], None, keyword=True),
    ), int),
    "rename_folder": Call("rename_folder", (
        Param("folder", str),
        Param("name", str),
        Param("group", Optional[str], None, keyword=True),
    ), Version),
    "move_folder": Call("move_folder", (
        Param("folder", str),
        Param("parent", str),
        Param("group", Optional[str], None, keyword=True),
    ), Version),
    "close_folder": Call("close_folder", (
        Param("folder", str),
        Param("group", Optional[str], None, keyword=True),
    ), List[Dict[str, Any]]),
    "file": Call("file", (
        Param("agents", Sequence[AgentId]),
        Param("folder", Optional[str]),
        Param("group", Optional[str], None, keyword=True),
        Param("groups", Sequence[str], (), keyword=True),
    ), Version),
    "events": Call("events", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
        Param("after", int, 0, keyword=True),
        Param("before", Optional[int], None, keyword=True),
        Param("types", Optional[Sequence[str]], None, keyword=True),
        Param("skip", Optional[Sequence[str]], None, keyword=True),
        Param("turns", Optional[int], None, keyword=True),
        Param("limit", int, 2000, keyword=True),
        Param("preview", Optional[int], 4000, keyword=True),
        Param("stored", bool, False, keyword=True),
        Param("reads_after", Optional[int], None, keyword=True),
        Param("cwd", Optional[str], None, keyword=True),
        Param("calls", Optional[Sequence[str]], None, keyword=True),
    ), EventPage),
    "event_body": Call("event_body", (
        Param("agent", AgentId),
        Param("row", int),
        Param("path", Sequence[Any]),
        Param("group", str, keyword=True),
    ), Any),
    "transcript": Call("transcript", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
        Param("after", Optional[int], None, keyword=True),
        Param("before", Optional[int], None, keyword=True),
    ), Dict[str, Any]),
    "read": Call("read", (
        Param("read_id", int),
        Param("group", str, keyword=True),
    ), Dict[str, Any]),
    "search": Call("search", (
        Param("group", str),
        Param("query", str),
        Param("agent", Optional[AgentId], None, keyword=True),
    ), Dict[str, Any]),
    "files": Call("files", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
        Param("turn", Optional[int], None, keyword=True),
        Param("cwd", str, "", keyword=True),
    ), Dict[str, Any]),
    "file_changes": Call("file_changes", (
        Param("agent", AgentId),
        Param("path", str),
        Param("since", float),
        Param("group", str, keyword=True),
        Param("cwd", str, "", keyword=True),
    ), Dict[str, Any]),
    "image": Call("image", (
        Param("row", int),
        Param("call_id", str),
        Param("group", str, keyword=True),
    ), Tuple[str, bytes]),
    "build": Call("build", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
    ), Dict[str, Any]),
    "complete": Call("complete", (
        Param("group", str),
        Param("rows", Sequence[Any]),
        Param("instruction", str),
        Param("request", str, "", keyword=True),
        Param("purpose", str, "complete", keyword=True),
    ), str),
    "save_for_harness": Call("save_for_harness", (
        Param("kind", str),
        Param("made", Dict[str, Any]),
        Param("target", str),
        Param("directory", str, "", keyword=True),
        Param("harness", Optional[str], None, keyword=True),
        Param("version", str, "", keyword=True),
    ), Dict[str, Any]),
    "insert": Call("insert", (
        Param("group", str),
        Param("events", Sequence[Dict[str, Any]]),
        Param("agent", Optional[AgentId], None, keyword=True),
        Param("properties", Optional[Dict[str, Any]], None, keyword=True),
        Param("types", Sequence[EventTypeSpec], (), keyword=True),
    ), Version),
    "app_events": Call("app_events", (
        Param("group", str),
        Param("types", Sequence[str]),
        Param("after", int, 0, keyword=True),
        Param("agent", Optional[AgentId], None, keyword=True),
        Param("agents", Optional[Sequence[AgentId]], None, keyword=True),
        Param("properties", Optional[Dict[str, str]], None, keyword=True),
        Param("limit", Optional[int], None, keyword=True),
    ), List[Event]),
    "config": Call("config", (), Dict[str, Any]),
    "set_model": Call("set_model", (
        Param("model", str),
        Param("api_base", Optional[str], None, keyword=True),
        Param("key_env", Optional[str], None, keyword=True),
    ), ModelSet),
    "set_defaults": Call("set_defaults", (
        Param("version", str),
        Param("policy", Optional[str], None, keyword=True),
        Param("pollers", Optional[Sequence[str]], None, keyword=True),
        Param("gatherer", Optional[str], None, keyword=True),
    ), Dict[str, Any]),
    "save_config": Call("save_config", (
        Param("text", str),
        Param("version", str),
    ), Dict[str, Any]),
    "changes": Call("changes", (
        Param("since", Optional[Version], None),
    ), List[Change]),
    "actors_op": Call("actors_op", (
        Param("actor", str),
        Param("op", str),
        Param("body", Dict[str, Any]),
    ), Dict[str, Any]),
    "home_records": Call("home_records", (
        Param("group", str),
        Param("agents", Sequence[AgentId]),
    ), List[Dict[str, Any]]),
    "put_away": Call("put_away", (
        Param("agent", AgentId),
        Param("unused_since", float),
    ), bool),
    "session": Call("session", (
        Param("agent", AgentId),
    ), Dict[str, Any]),
    "sessions": Call("sessions", (), List[Dict[str, Any]]),
    "output_after": Call("output_after", (
        Param("terminal", str),
        Param("since", int),
        Param("wait", float, 0.0),
    ), Optional[Tuple[bytes, int, bool, Optional[int]]]),
    "delete_folder": Call("delete_folder", (
        Param("folder", str),
        Param("group", Optional[str], None, keyword=True),
    ), Version),
    "folders_in_groups": Call("folders_in_groups", (), Dict[str, Dict[str, Any]]),
    "folders_of_groups": Call("folders_of_groups", (), Dict[str, Any]),
    "groups_op": Call("groups_op", (
        Param("body", Dict[str, Any]),
    ), Dict[str, Any]),
    "merge_plan": Call("merge_plan", (
        Param("source", str),
        Param("into", str),
        Param("to_folder", Optional[str], None, keyword=True),
    ), Dict[str, Any]),
    "move_plan": Call("move_plan", (
        Param("agents", Sequence[AgentId]),
        Param("group", str),
        Param("source", Optional[str], None, keyword=True),
        Param("folder", Optional[str], None, keyword=True),
    ), Dict[str, Any]),
    "place_group": Call("place_group", (
        Param("group", str),
        Param("to", Optional[str]),
        Param("to_folder", Optional[str], None, keyword=True),
    ), Dict[str, Any]),
    "places": Call("places", (), Dict[str, Dict[str, Any]]),
    "reopen_folder": Call("reopen_folder", (
        Param("folder", str),
        Param("group", Optional[str], None, keyword=True),
    ), Version),
    "agent_history": Call("agent_history", (
        Param("agent", str),
        Param("first_row", int),
        Param("last_row", Optional[int], None),
        Param("group", str, keyword=True),
    ), Dict[str, Any]),
    "event_parts": Call("event_parts", (
        Param("row", int),
        Param("group", str, keyword=True),
    ), Dict[str, Any]),
    "history_text": Call("history_text", (
        Param("group", str),
        Param("rows", Sequence[Any]),
    ), str),
    "job": Call("job", (
        Param("job_id", str),
        Param("wait", float, 0, keyword=True),
    ), Dict[str, Any]),
    "outline": Call("outline", (
        Param("group", str),
        Param("agent", Optional[str], None, keyword=True),
        Param("after", int, 0, keyword=True),
    ), Dict[str, Any]),
    "read_by_kind": Call("read_by_kind", (
        Param("read_id", int),
        Param("group", str, keyword=True),
    ), Dict[str, Any]),
    "stop_job": Call("stop_job", (
        Param("job_id", str),
    ), None),
    "stored_events": Call("stored_events", (
        Param("group", str),
        Param("rows", Sequence[Any]),
    ), List[Dict[str, Any]]),
    "group_names": Call("group_names", (), List[str]),
    "has_calls": Call("has_calls", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
    ), bool),
    "has_log": Call("has_log", (
        Param("group", str),
    ), bool),
    "merged": Call("merged", (), bool),
    "runs_under": Call("runs_under", (
        Param("group", str),
    ), str),
    "set_role": Call("set_role", (
        Param("agent", AgentId),
        Param("role", Optional[str]),
    ), Version),
    "writers": Call("writers", (
        Param("directories", Sequence[str]),
        Param("since", float),
    ), Dict[str, List[Dict[str, Any]]]),
    "chat_view": Call("chat_view", (
        Param("agent", str),
        Param("group", str, keyword=True),
        Param("turns_from", Optional[int], None, keyword=True),
        Param("turns_to", Optional[int], None, keyword=True),
    ), Dict[str, Any]),
    "home_agents": Call("home_agents", (
        Param("app_record_types", Sequence[str], ()),
    ), Dict[str, Any]),
    "listening": Call("listening", (), str),
    "rings": Call("rings", (
        Param("since", Optional[Version], None),
    ), Ring, feed=True),
    "serve_at": Call("serve_at", (
        Param("url", str),
    ), None),
    "shutdown": Call("shutdown", (), None),
    "snapshot": Call("snapshot", (
        Param("app_record_types", Sequence[str], ()),
    ), Optional[Dict[str, Any]]),
    "start_options": Call("start_options", (), Dict[str, Any]),
    "start_watching": Call("start_watching", (), None),
    "tree_text": Call("tree_text", (
        Param("actor", str),
        Param("where", str),
    ), str),
}

CALLBACKS: Dict[str, Dict[str, Call]] = {
    "contributions": {
        "launch": Call("launch", (
            Param("session", Dict[str, Any]),
        ), Contributions),
        "listed": Call("listed", (
            Param("session", Dict[str, Any]),
            Param("server", ToolServer),
        ), Optional[float]),
    },
    "application": {
        "group_titles": Call("group_titles", (), Dict[str, str]),
        "give_title": Call("give_title", (
            Param("group", str),
            Param("title", str),
        ), None),
        "saved": Call("saved", (
            Param("group", str),
        ), Dict[str, str]),
        "save": Call("save", (
            Param("group", str),
            Param("agent", str),
        ), None),
        "unsave": Call("unsave", (
            Param("group", str),
            Param("agent", str),
        ), None),
        "tasks": Call("tasks", (
            Param("group", str),
        ), Dict[str, Any]),
        "runs_apps": Call("runs_apps", (), bool),
        "apps": Call("apps", (), Dict[str, App]),
        "app_instances": Call("app_instances", (
            Param("group", str),
        ), List[AppInstance]),
        "start_app_agent": Call("start_app_agent", (
            Param("app", str),
            Param("group", str),
            Param("cwd", str),
            Param("harness", str),
            Param("model", Optional[str]),
            Param("name", Optional[str]),
        ), AppAgent),
        "groups_changed": Call("groups_changed", (
            Param("change", GroupChange),
        ), None),
        "agent_discarded": Call("agent_discarded", (
            Param("group", str),
            Param("agent", str),
        ), None),
    },
}

AWAY: Dict[str, Dict[str, str]] = {
    "contributions": {"launch": "nothing", "listed": "daemon"},
    "application": {"group_titles": "last", "give_title": "queue", "saved": "last", "save": "queue", "unsave": "queue",
                    "tasks": "last", "runs_apps": "last", "apps": "last", "app_instances": "last",
                    "start_app_agent": "refuse", "groups_changed": "queue", "agent_discarded": "queue"},
}

TOLD: Dict[str, Dict[str, Call]] = {
    "contributions": {
        "listed": Call("listed", (
            Param("url", str),
            Param("at", float),
        ), None),
    },
    "application": {},
}

DAEMON: Dict[str, Call] = {
    "leave": Call("leave", (), int),
    "version": Call("version", (), Version),
}
