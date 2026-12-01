"""AgentAPI's calls, typed: GENERATED from data/agent_api.json by `python -m galaxia.agents.api.generate` -- not edited by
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

from typing import Any, Dict, Iterator, List, Optional, Protocol, Sequence, Tuple, Union

from galaxia.agents.model.ports import App, AppAgent, AppInstance, GroupChange
from galaxia.agents.model.types import (ActorState, AgentId, AgentNow, AgentSummary, AppEvent, Change, Contributions,
                                        Covering, Event, EventPage, Harness, ModelSet, Renamed, Ring, Scope, Sent,
                                        StartSpec, Started, ToolServer, Version)

from .definition import Call, Param
from .types import (ActorShown, ActorsAnswer, AgentDetail, AgentHistory, AgentRecord, Config, EventInParts, Failed,
                    Found, GroupEvents, GroupNamed, GroupTasks, HomeRead, JobNow, Json, MergePlan, Models, MovePlan,
                    Moved, Picked, PolicyAnswer, ReadByKind, ReadItems, Regrouped, Saving, SessionRow, Snapshot,
                    StartOptions, StoredEvent, Transcript, Writer)

PROTOCOL_VERSION = 6


class AgentAPI(Protocol):
    """The one interface the application layer uses to reach agents (DESIGN.md, "AgentAPI"): every command answers the
    Version its effect appears at in `changes` (start, send, rename and set_model in a type of their own, with it);
    errors are errors.py's. A call marked as not served yet is the design's, still to come (DESIGN.md's plan)."""

    # -- Agents

    def start(self, spec: StartSpec) -> Started:
        """A new agent, started as `spec` says (a coordinator: role "coordinator", in `group` or on its own run under
        it; whom it coordinates its scope, `set_scope`)."""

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
        (the view's home.py `actors`) -- the status the Sidebar shows -- and the runtime's queue and terminal. NotFound:
        the home lists no such agent of the group."""

    def detail(self, agent: AgentId, *, group: str) -> Union[AgentDetail, Failed]:
        """Its model calls and the context each was given. `group`: as the history calls' -- the group the caller names
        the agent under, whose log holds it."""

    def harnesses(self) -> List[Harness]:
        """The harnesses an agent can run on here, and what is known of each: the default first."""

    def models(self, harness: str) -> Models:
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

    def make_group(self, name: str, *, as_title: bool = False) -> GroupNamed:
        """A new group -> {group: its name, title}. `as_title`: `name` is what the reader calls it, the group named
        after it as ag takes a name."""

    def rename_group(self, name: str, to: str) -> Version:
        """The group called `to` from now on. (Not served yet.)"""

    def merge_groups(self, source: str, into: str) -> Regrouped:
        """Every agent of the group `source` moved into `into`, its log joined to the other's, everything of it going
        too -> what moved."""

    def split_group(self, group: str, agents: Sequence[AgentId], into: Optional[str], *, settings: bool = False
                    ) -> Regrouped:
        """The agents of `group` made a group of their own, named after `into` (as `make_group`'s `as_title`), the rest
        of their tasks with them -- `settings`: given `group`'s settings -- or, `into` None, one agent on its own ->
        what moved."""

    def move(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None) -> Moved:
        """The agents of the group `source` moved to `group`, each with the rest of its task -> what moved."""

    def set_scope(self, coordinator: AgentId, scope: Scope) -> Version:
        """Whom the coordinator agent coordinates from now on: `scope`, whole (a repeat changes nothing). NotFound for
        no coordinator agent of that id."""

    def scopes(self) -> Dict[str, Scope]:
        """Every coordinator agent's scope (an empty one where none is set)."""

    def covering(self, agent: AgentId) -> List[Covering]:
        """The coordinator agents whose scopes cover the agent, the nearest first (the smallest; of two equal, the older
        coordinator agent's) -- a coordinator agent's, those whose scopes include its own."""

    # -- History

    def events(self, agent: AgentId, *, group: str, after: int = 0, before: Optional[int] = None,
               types: Optional[Sequence[str]] = None, skip: Optional[Sequence[str]] = None, turns: Optional[int] = None,
               limit: int = 2000, preview: Optional[int] = 4000, stored: bool = False,
               reads_after: Optional[int] = None, cwd: Optional[str] = None, calls: Optional[Sequence[str]] = None
               ) -> EventPage:
        """A page of the agent's events (`EventPage`; galaxia/agents/view/events.py): after row `after` (its cursor) and
        before row `before` (None: to the newest), of `types` alone (None: any) and none of `skip`, `limit` at most --
        or from the `turns`-th newest message that opens a turn (a long session's first read: its latest turns' rows),
        where that is later. Each event as it was stored, a conversation's as its harness's rules read it (`parts`; its
        text and payload too with `stored`), every body longer than `preview` characters cut to it (None: none), but the
        user's and the model's words and its thinking. With them the agent's events withdrawn now, and its model calls
        after read `reads_after` (-1: from the one before the page's first row; None: none). Read in the session's
        directory `cwd`, each call's reading of files too (`files` in its parts, a file touch's `reading`). `calls`: the
        file touches of these calls alone, wherever they were stored. `group`: as the history calls'."""

    def event_body(self, agent: AgentId, row: int, path: Sequence[Any], *, group: str) -> Json:
        """One body of the agent's event of row `row`, whole: the value at `path` in it (a Cut's), as `events` has it
        with nothing cut. NotFound: no such event of the agent, or nothing there."""

    def event(self, row: int) -> Event:
        """One event of ag's log, by its row. NotFound: none. (Not served yet.)"""

    def transcript(self, agent: AgentId, *, group: str, after: Optional[int] = None, before: Optional[int] = None
                   ) -> Union[Transcript, Failed]:
        """data.transcript: its conversation, after row `after` or before row `before`."""

    def read(self, read_id: int, *, group: str) -> Union[ReadItems, Failed]:
        """What one model call was given: each item, in order."""

    def group_events(self, group: str, *, agent: Optional[AgentId] = None, after: int = 0, limit: int = 5000,
                     preview: int = 300) -> Union[GroupEvents, Failed]:
        """A group's events after row `after` (the agent's alone, with one), light, oldest first, `limit` at most (the
        view's group.events): {events: [{row_id, channel, type, tokens, at, text}], more (there are others after)}, each
        one's `text` the first `preview` characters of its words, its spaces made one -- a user message's as ag cleaned
        it, its harness's wrapper taken off; a tool call's line. {error}: no database, or nothing stored yet."""

    def tasks(self, group: str, *, agent: Optional[AgentId] = None) -> Union[GroupTasks, Failed]:
        """What ag's context made of a group's history (the agent's alone, with one; the view's tasks.tasks): {tasks:
        [{channel, index, name, description, first_row, last_row, tokens}], builds: {agent: {since, build_id, status,
        reason, started, finished, error}}} -- each agent's tasks, and its latest build of its own with how many user
        messages it has after the last row that went through."""

    def find(self, group: str, query: str, *, agent: Optional[AgentId] = None, around: int = 90, limit: int = 2000
             ) -> Union[Found, Failed]:
        """The group's events (the agent's alone, with one) whose words hold the query, any case, oldest first, `limit`
        at most (the view's group.find): {hits: [{row_id, text, before, after}], more (there are others)}, `text` the
        words around the first match, `around` characters either side (its stored JSON's, where only that holds it),
        `before` and `after` whether its words go on past it. {error}: no database."""

    def picked_events(self, group: str, rows: Sequence[Any]) -> Union[Picked, Failed]:
        """The events of picked rows (each a row, or a [first, last] run of them) that are the group's agents', whole,
        oldest first, each in parts as `event_parts` reads one (the view's group.picked): {rows (the rows picked, as
        runs), events: [{row_id, channel, type, tokens, at, parts}], agents: {agent: {cwd (its newest model call's),
        user_messages (the rows of all its user messages)}}}. Refused: none picked, more than one request may pick, none
        of the group's."""

    def image(self, row: int, call_id: str, *, group: str) -> Tuple[str, bytes]:
        """The image a call's result holds: its media type and its bytes. NotFound: none."""

    def build(self, agent: AgentId, *, group: str) -> PolicyAnswer:
        """The agent's group's policy asked to build its history now: what the policy says came of it (ag's {started},
        {running}, {few}, {failed}; {} for a policy that does not build). The build is in the log."""

    def complete(self, group: str, prompt: str, instruction: str, *, purpose: str = "complete",
                 agent: Optional[AgentId] = None) -> str:
        """The group's model asked, in the background, for what the instruction (its system message) says of `prompt`,
        logged as `purpose` and put to `agent` too where one is named: a job's id, its result in `changes`."""

    def save_for_harness(self, kind: str, made: Dict[str, Any], target: str, *, directory: str = "",
                         harness: Optional[str] = None, version: str = "") -> Saving:
        """What the group's model made of picked history -- an AGENTS.md ("agents"), memories ("memory"), a skill
        ("skill"): `made` {output, memories, name} -- saved where `harness` reads it, its paths and formats the
        harness's: `target` "dir" (the sessions of `directory`) or "user" (every one of this user's). Without `version`,
        the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's `version`,
        written -> {saved: [paths], where}. Refused: what can't be saved there, or a file changed since the plan."""

    # -- Apps' events

    def app_events(self, group: str, types: Sequence[str], *, after: int = 0, agent: Optional[AgentId] = None,
                   agents: Optional[Sequence[AgentId]] = None, properties: Optional[Dict[str, str]] = None,
                   limit: Optional[int] = None) -> List[AppEvent]:
        """The group's events of `types` after row `after`, oldest first, `limit` at most: in `agent`'s channel, in one
        of `agents`', and with `properties` beside them (an app's instance's: {app, instance}), as many as are given."""

    # -- Settings, identity

    def config(self) -> Config:
        """ag's settings (its config.toml): the model its policies call, its policies, its pollers."""

    def set_model(self, model: str, *, api_base: Optional[str] = None, key_env: Optional[str] = None) -> ModelSet:
        """The model ag's policies call, run on `api_base` with the key in the environment variable `key_env` (None: as
        they are; "": none): what ag says it now runs on."""

    def set_defaults(self, version: str, *, policy: Optional[str] = None, pollers: Optional[Sequence[str]] = None,
                     gatherer: Optional[str] = None) -> Config:
        """What a new group gets -- its policy, its pollers -- and the group ag files a harness it starts into when none
        is named, each given set in ag's settings as they were read (`version`, as `config` answers it): ag's settings
        now. Invalid: one ag does not take. Refused: no settings yet, or they changed since they were read."""

    def save_config(self, text: str, version: str) -> Config:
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
        """A new agent, started as `spec` says (a coordinator: role "coordinator", in `group` or on its own run under
        it; whom it coordinates its scope, `set_scope`)."""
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
        (the view's home.py `actors`) -- the status the Sidebar shows -- and the runtime's queue and terminal. NotFound:
        the home lists no such agent of the group."""
        return self._call("agent_now", {"agent": agent, "group": group})

    def detail(self, agent: AgentId, *, group: str) -> Union[AgentDetail, Failed]:
        """Its model calls and the context each was given. `group`: as the history calls' -- the group the caller names
        the agent under, whose log holds it."""
        return self._call("detail", {"agent": agent, "group": group})

    def harnesses(self) -> List[Harness]:
        """The harnesses an agent can run on here, and what is known of each: the default first."""
        return self._call("harnesses", {})

    def models(self, harness: str) -> Models:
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

    def make_group(self, name: str, *, as_title: bool = False) -> GroupNamed:
        """A new group -> {group: its name, title}. `as_title`: `name` is what the reader calls it, the group named
        after it as ag takes a name."""
        return self._call("make_group", {"name": name, "as_title": as_title})

    def merge_groups(self, source: str, into: str) -> Regrouped:
        """Every agent of the group `source` moved into `into`, its log joined to the other's, everything of it going
        too -> what moved."""
        return self._call("merge_groups", {"source": source, "into": into})

    def split_group(self, group: str, agents: Sequence[AgentId], into: Optional[str], *, settings: bool = False
                    ) -> Regrouped:
        """The agents of `group` made a group of their own, named after `into` (as `make_group`'s `as_title`), the rest
        of their tasks with them -- `settings`: given `group`'s settings -- or, `into` None, one agent on its own ->
        what moved."""
        return self._call("split_group", {"group": group, "agents": agents, "into": into, "settings": settings})

    def move(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None) -> Moved:
        """The agents of the group `source` moved to `group`, each with the rest of its task -> what moved."""
        return self._call("move", {"agents": agents, "group": group, "source": source})

    def set_scope(self, coordinator: AgentId, scope: Scope) -> Version:
        """Whom the coordinator agent coordinates from now on: `scope`, whole (a repeat changes nothing). NotFound for
        no coordinator agent of that id."""
        return self._call("set_scope", {"coordinator": coordinator, "scope": scope})

    def scopes(self) -> Dict[str, Scope]:
        """Every coordinator agent's scope (an empty one where none is set)."""
        return self._call("scopes", {})

    def covering(self, agent: AgentId) -> List[Covering]:
        """The coordinator agents whose scopes cover the agent, the nearest first (the smallest; of two equal, the older
        coordinator agent's) -- a coordinator agent's, those whose scopes include its own."""
        return self._call("covering", {"agent": agent})

    def events(self, agent: AgentId, *, group: str, after: int = 0, before: Optional[int] = None,
               types: Optional[Sequence[str]] = None, skip: Optional[Sequence[str]] = None, turns: Optional[int] = None,
               limit: int = 2000, preview: Optional[int] = 4000, stored: bool = False,
               reads_after: Optional[int] = None, cwd: Optional[str] = None, calls: Optional[Sequence[str]] = None
               ) -> EventPage:
        """A page of the agent's events (`EventPage`; galaxia/agents/view/events.py): after row `after` (its cursor) and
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

    def event_body(self, agent: AgentId, row: int, path: Sequence[Any], *, group: str) -> Json:
        """One body of the agent's event of row `row`, whole: the value at `path` in it (a Cut's), as `events` has it
        with nothing cut. NotFound: no such event of the agent, or nothing there."""
        return self._call("event_body", {"agent": agent, "row": row, "path": path, "group": group})

    def transcript(self, agent: AgentId, *, group: str, after: Optional[int] = None, before: Optional[int] = None
                   ) -> Union[Transcript, Failed]:
        """data.transcript: its conversation, after row `after` or before row `before`."""
        return self._call("transcript", {"agent": agent, "group": group, "after": after, "before": before})

    def read(self, read_id: int, *, group: str) -> Union[ReadItems, Failed]:
        """What one model call was given: each item, in order."""
        return self._call("read", {"read_id": read_id, "group": group})

    def group_events(self, group: str, *, agent: Optional[AgentId] = None, after: int = 0, limit: int = 5000,
                     preview: int = 300) -> Union[GroupEvents, Failed]:
        """A group's events after row `after` (the agent's alone, with one), light, oldest first, `limit` at most (the
        view's group.events): {events: [{row_id, channel, type, tokens, at, text}], more (there are others after)}, each
        one's `text` the first `preview` characters of its words, its spaces made one -- a user message's as ag cleaned
        it, its harness's wrapper taken off; a tool call's line. {error}: no database, or nothing stored yet."""
        return self._call("group_events", {"group": group, "agent": agent, "after": after, "limit": limit,
                                           "preview": preview})

    def tasks(self, group: str, *, agent: Optional[AgentId] = None) -> Union[GroupTasks, Failed]:
        """What ag's context made of a group's history (the agent's alone, with one; the view's tasks.tasks): {tasks:
        [{channel, index, name, description, first_row, last_row, tokens}], builds: {agent: {since, build_id, status,
        reason, started, finished, error}}} -- each agent's tasks, and its latest build of its own with how many user
        messages it has after the last row that went through."""
        return self._call("tasks", {"group": group, "agent": agent})

    def find(self, group: str, query: str, *, agent: Optional[AgentId] = None, around: int = 90, limit: int = 2000
             ) -> Union[Found, Failed]:
        """The group's events (the agent's alone, with one) whose words hold the query, any case, oldest first, `limit`
        at most (the view's group.find): {hits: [{row_id, text, before, after}], more (there are others)}, `text` the
        words around the first match, `around` characters either side (its stored JSON's, where only that holds it),
        `before` and `after` whether its words go on past it. {error}: no database."""
        return self._call("find", {"group": group, "query": query, "agent": agent, "around": around, "limit": limit})

    def picked_events(self, group: str, rows: Sequence[Any]) -> Union[Picked, Failed]:
        """The events of picked rows (each a row, or a [first, last] run of them) that are the group's agents', whole,
        oldest first, each in parts as `event_parts` reads one (the view's group.picked): {rows (the rows picked, as
        runs), events: [{row_id, channel, type, tokens, at, parts}], agents: {agent: {cwd (its newest model call's),
        user_messages (the rows of all its user messages)}}}. Refused: none picked, more than one request may pick, none
        of the group's."""
        return self._call("picked_events", {"group": group, "rows": rows})

    def image(self, row: int, call_id: str, *, group: str) -> Tuple[str, bytes]:
        """The image a call's result holds: its media type and its bytes. NotFound: none."""
        return self._call("image", {"row": row, "call_id": call_id, "group": group})

    def build(self, agent: AgentId, *, group: str) -> PolicyAnswer:
        """The agent's group's policy asked to build its history now: what the policy says came of it (ag's {started},
        {running}, {few}, {failed}; {} for a policy that does not build). The build is in the log."""
        return self._call("build", {"agent": agent, "group": group})

    def complete(self, group: str, prompt: str, instruction: str, *, purpose: str = "complete",
                 agent: Optional[AgentId] = None) -> str:
        """The group's model asked, in the background, for what the instruction (its system message) says of `prompt`,
        logged as `purpose` and put to `agent` too where one is named: a job's id, its result in `changes`."""
        return self._call("complete", {"group": group, "prompt": prompt, "instruction": instruction, "purpose": purpose,
                                       "agent": agent})

    def save_for_harness(self, kind: str, made: Dict[str, Any], target: str, *, directory: str = "",
                         harness: Optional[str] = None, version: str = "") -> Saving:
        """What the group's model made of picked history -- an AGENTS.md ("agents"), memories ("memory"), a skill
        ("skill"): `made` {output, memories, name} -- saved where `harness` reads it, its paths and formats the
        harness's: `target` "dir" (the sessions of `directory`) or "user" (every one of this user's). Without `version`,
        the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's `version`,
        written -> {saved: [paths], where}. Refused: what can't be saved there, or a file changed since the plan."""
        return self._call("save_for_harness", {"kind": kind, "made": made, "target": target, "directory": directory,
                                               "harness": harness, "version": version})

    def app_events(self, group: str, types: Sequence[str], *, after: int = 0, agent: Optional[AgentId] = None,
                   agents: Optional[Sequence[AgentId]] = None, properties: Optional[Dict[str, str]] = None,
                   limit: Optional[int] = None) -> List[AppEvent]:
        """The group's events of `types` after row `after`, oldest first, `limit` at most: in `agent`'s channel, in one
        of `agents`', and with `properties` beside them (an app's instance's: {app, instance}), as many as are given."""
        return self._call("app_events", {"group": group, "types": types, "after": after, "agent": agent,
                                         "agents": agents, "properties": properties, "limit": limit})

    def config(self) -> Config:
        """ag's settings (its config.toml): the model its policies call, its policies, its pollers."""
        return self._call("config", {})

    def set_model(self, model: str, *, api_base: Optional[str] = None, key_env: Optional[str] = None) -> ModelSet:
        """The model ag's policies call, run on `api_base` with the key in the environment variable `key_env` (None: as
        they are; "": none): what ag says it now runs on."""
        return self._call("set_model", {"model": model, "api_base": api_base, "key_env": key_env})

    def set_defaults(self, version: str, *, policy: Optional[str] = None, pollers: Optional[Sequence[str]] = None,
                     gatherer: Optional[str] = None) -> Config:
        """What a new group gets -- its policy, its pollers -- and the group ag files a harness it starts into when none
        is named, each given set in ag's settings as they were read (`version`, as `config` answers it): ag's settings
        now. Invalid: one ag does not take. Refused: no settings yet, or they changed since they were read."""
        return self._call("set_defaults", {"version": version, "policy": policy, "pollers": pollers,
                                           "gatherer": gatherer})

    def save_config(self, text: str, version: str) -> Config:
        """ag's settings, its config.toml, replaced by `text`, as the reader edited the one they read (`version`): as
        `config` answers them. Invalid: it does not parse. Refused: it changed since it was read."""
        return self._call("save_config", {"text": text, "version": version})

    def changes(self, since: Optional[Version] = None) -> List[Change]:
        """The agents whose state changed after version `since`, each as it is now, oldest change first (one discarded
        as a deletion); `since` None: every agent listed, a snapshot. A list for now; a feed, every change then each as
        it comes, once the application follows it (DESIGN.md's plan)."""
        return self._call("changes", {"since": since})

    def actors_op(self, actor: str, op: str, body: Dict[str, Any]) -> Union[ActorShown, ActorsAnswer]:
        """What the agent `actor`'s `ag actors <op>` asked, `body` its options: coordination's answer (its reads the
        view's: actors.py)."""
        return self._call("actors_op", {"actor": actor, "op": op, "body": body})

    def home_records(self, group: str, agents: Sequence[AgentId]) -> List[AgentRecord]:
        """The records of those agents of the group, each with its session, as the home lists them (the view's home.py
        `actors`): read for them alone."""
        return self._call("home_records", {"group": group, "agents": agents})

    def put_away(self, agent: AgentId, unused_since: float) -> bool:
        """The platform's own process for the agent ended as the platform's own end ends it, kept -- shown Idle, and
        resumed by its next message or terminal -- if nothing was done with it since `unused_since` (sessions.py's
        `put_away`): whether it was."""
        return self._call("put_away", {"agent": agent, "unused_since": unused_since})

    def session(self, agent: AgentId) -> SessionRow:
        """The agent's session, as `sessions` lists it."""
        return self._call("session", {"agent": agent})

    def sessions(self) -> List[SessionRow]:
        """Every session started from the platform, newest first, as its table has it (sessions.py's `list`)."""
        return self._call("sessions", {})

    def output_after(self, terminal: str, since: int, wait: float = 0.0
                     ) -> Optional[Tuple[bytes, int, bool, Optional[int]]]:
        """What the terminal printed after byte `since`, waiting up to `wait` seconds for something (sessions.py's
        `output`): (those bytes, where they end, whether they start further back than asked -- all that is kept --, its
        exit code or None). None: it has no terminal. A reading that starts over has a full screen drawn all again by
        its process (sessions.py's `redraw`), as what is kept may not hold all of it."""
        return self._call("output_after", {"terminal": terminal, "since": since, "wait": wait})

    def merge_plan(self, source: str, into: str) -> MergePlan:
        """What `merge_groups` would do, nothing done, for the page to ask first (groups.py's `merge_plan`): {from, to,
        actors, before, apps}."""
        return self._call("merge_plan", {"source": source, "into": into})

    def move_plan(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None) -> MovePlan:
        """What `move` would do, nothing done, for the page to ask first (groups.py's `plan`): {actors, from, to,
        before, after, apps}."""
        return self._call("move_plan", {"agents": agents, "group": group, "source": source})

    def agent_history(self, agent: str, first_row: int, last_row: Optional[int] = None, *, group: str
                      ) -> Union[AgentHistory, Failed]:
        """data.history: the agent's own events from row `first_row` (to `last_row`), each clipped; to its newest, what
        its model answered that no call has stored yet."""
        return self._call("agent_history", {"agent": agent, "first_row": first_row, "last_row": last_row, "group": group
                                            })

    def event_parts(self, row: int, *, group: str) -> Union[EventInParts, Failed]:
        """One event as the transcript shows it, in parts (the view's parts.event_parts)."""
        return self._call("event_parts", {"row": row, "group": group})

    def job(self, job_id: str, *, wait: float = 0) -> JobNow:
        """A `complete` job as it is once it is over, or `wait` seconds have passed (0: now): {id, group, purpose,
        agent, prompt_tokens, running, model, output, error, finished}. NotFound: no such job, or one over long ago."""
        return self._call("job", {"job_id": job_id, "wait": wait})

    def read_by_kind(self, read_id: int, *, group: str) -> Union[ReadByKind, Failed]:
        """data.read: what the read put in the context, by kind -- each group's and each name's tokens and items."""
        return self._call("read_by_kind", {"read_id": read_id, "group": group})

    def stop_job(self, job_id: str) -> None:
        """A `complete` job's process stopped, if it runs: its answer says so ("stopped")."""
        return self._call("stop_job", {"job_id": job_id})

    def stored_events(self, group: str, rows: Sequence[Any]) -> List[StoredEvent]:
        """The events `rows` as stored, each payload parsed (the view's group.stored)."""
        return self._call("stored_events", {"group": group, "rows": rows})

    def group_names(self) -> List[str]:
        """The home's groups, by name (the store's groups.py `group_names`): each with a log or a config of its own, but
        those merged into another."""
        return self._call("group_names", {})

    def has_calls(self, agent: AgentId, *, group: str) -> bool:
        """Whether the agent has made a model call (sessions.py's `_has_calls`): its harness has saved it then."""
        return self._call("has_calls", {"agent": agent, "group": group})

    def runs_under(self, group: str) -> str:
        """The group ag runs a write of `group`'s under (groups.py's `runs_under`): `group` -- or, an agent on its own's
        (`self:<id>`), the group it left: ag keeps a log for the home's groups alone."""
        return self._call("runs_under", {"group": group})

    def set_role(self, agent: AgentId, role: Optional[str]) -> Version:
        """The role of an agent the platform started (sessions.py's `set_role`): the agent layer's own (coordinator), or
        none -- an app's own agent's is the platform's to record since step 20c's phase 5 (refused); gone at AgentAPI's
        next protocol."""
        return self._call("set_role", {"agent": agent, "role": role})

    def writers(self, directories: Sequence[str], since: float) -> Dict[str, List[Writer]]:
        """The agents that changed a file under any of the directories since `since` (seconds), by the file's path from
        its directory: [{gatherer, channel, at, how}], each agent's latest change, the latest first (files.py's
        `writers`)."""
        return self._call("writers", {"directories": directories, "since": since})

    def home_agents(self, app_record_types: Sequence[str] = ()) -> HomeRead:
        """Every group and its agents (the view's home.py `home`), as the agent layer reads them, with no change of
        groups half made (the store's groups.py `settled`: one being made waited for, up to SETTLE_SECONDS): what the
        application folds its own records into, which a change of groups brings along once it has told the application.
        With each group read, the records of `app_record_types` the app host kept of its instances, oldest first
        (`app_records`). Then a name held for an agent's terminal is typed there, once its turn is over
        (`_renames_due`). Refused: the platform's database stayed locked (sqlite's OperationalError), the home not read
        now."""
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

    def snapshot(self, app_record_types: Sequence[str] = ()) -> Optional[Snapshot]:
        """The agents' part of a page with no server (the view's home.py `snapshot`): `home_agents`, every agent over
        time, its last read's contents. The application folds in its own (application_layer/server/views/home.py)."""
        return self._call("snapshot", {"app_record_types": app_record_types})

    def start_options(self) -> StartOptions:
        """What a new agent can start with: permission modes, terminals, harnesses"""
        return self._call("start_options", {})

    def start_watching(self) -> None:
        """Nothing: ag followed (its notifications, the fallback check, older tables made new, the first read). The
        daemon does it as it starts, and answers the call with nothing"""
        return self._call("start_watching", {})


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
    ), Union[AgentDetail, Failed]),
    "harnesses": Call("harnesses", (), List[Harness]),
    "models": Call("models", (
        Param("harness", str),
    ), Models),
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
    ), GroupNamed),
    "merge_groups": Call("merge_groups", (
        Param("source", str),
        Param("into", str),
    ), Regrouped),
    "split_group": Call("split_group", (
        Param("group", str),
        Param("agents", Sequence[AgentId]),
        Param("into", Optional[str]),
        Param("settings", bool, False, keyword=True),
    ), Regrouped),
    "move": Call("move", (
        Param("agents", Sequence[AgentId]),
        Param("group", str),
        Param("source", Optional[str], None, keyword=True),
    ), Moved),
    "set_scope": Call("set_scope", (
        Param("coordinator", AgentId),
        Param("scope", Scope),
    ), Version),
    "scopes": Call("scopes", (), Dict[str, Scope]),
    "covering": Call("covering", (
        Param("agent", AgentId),
    ), List[Covering]),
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
    ), Json),
    "transcript": Call("transcript", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
        Param("after", Optional[int], None, keyword=True),
        Param("before", Optional[int], None, keyword=True),
    ), Union[Transcript, Failed]),
    "read": Call("read", (
        Param("read_id", int),
        Param("group", str, keyword=True),
    ), Union[ReadItems, Failed]),
    "group_events": Call("group_events", (
        Param("group", str),
        Param("agent", Optional[AgentId], None, keyword=True),
        Param("after", int, 0, keyword=True),
        Param("limit", int, 5000, keyword=True),
        Param("preview", int, 300, keyword=True),
    ), Union[GroupEvents, Failed]),
    "tasks": Call("tasks", (
        Param("group", str),
        Param("agent", Optional[AgentId], None, keyword=True),
    ), Union[GroupTasks, Failed]),
    "find": Call("find", (
        Param("group", str),
        Param("query", str),
        Param("agent", Optional[AgentId], None, keyword=True),
        Param("around", int, 90, keyword=True),
        Param("limit", int, 2000, keyword=True),
    ), Union[Found, Failed]),
    "picked_events": Call("picked_events", (
        Param("group", str),
        Param("rows", Sequence[Any]),
    ), Union[Picked, Failed]),
    "image": Call("image", (
        Param("row", int),
        Param("call_id", str),
        Param("group", str, keyword=True),
    ), Tuple[str, bytes]),
    "build": Call("build", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
    ), PolicyAnswer),
    "complete": Call("complete", (
        Param("group", str),
        Param("prompt", str),
        Param("instruction", str),
        Param("purpose", str, "complete", keyword=True),
        Param("agent", Optional[AgentId], None, keyword=True),
    ), str),
    "save_for_harness": Call("save_for_harness", (
        Param("kind", str),
        Param("made", Dict[str, Any]),
        Param("target", str),
        Param("directory", str, "", keyword=True),
        Param("harness", Optional[str], None, keyword=True),
        Param("version", str, "", keyword=True),
    ), Saving),
    "app_events": Call("app_events", (
        Param("group", str),
        Param("types", Sequence[str]),
        Param("after", int, 0, keyword=True),
        Param("agent", Optional[AgentId], None, keyword=True),
        Param("agents", Optional[Sequence[AgentId]], None, keyword=True),
        Param("properties", Optional[Dict[str, str]], None, keyword=True),
        Param("limit", Optional[int], None, keyword=True),
    ), List[AppEvent]),
    "config": Call("config", (), Config),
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
    ), Config),
    "save_config": Call("save_config", (
        Param("text", str),
        Param("version", str),
    ), Config),
    "changes": Call("changes", (
        Param("since", Optional[Version], None),
    ), List[Change]),
    "actors_op": Call("actors_op", (
        Param("actor", str),
        Param("op", str),
        Param("body", Dict[str, Any]),
    ), Union[ActorShown, ActorsAnswer]),
    "home_records": Call("home_records", (
        Param("group", str),
        Param("agents", Sequence[AgentId]),
    ), List[AgentRecord]),
    "put_away": Call("put_away", (
        Param("agent", AgentId),
        Param("unused_since", float),
    ), bool),
    "session": Call("session", (
        Param("agent", AgentId),
    ), SessionRow),
    "sessions": Call("sessions", (), List[SessionRow]),
    "output_after": Call("output_after", (
        Param("terminal", str),
        Param("since", int),
        Param("wait", float, 0.0),
    ), Optional[Tuple[bytes, int, bool, Optional[int]]]),
    "merge_plan": Call("merge_plan", (
        Param("source", str),
        Param("into", str),
    ), MergePlan),
    "move_plan": Call("move_plan", (
        Param("agents", Sequence[AgentId]),
        Param("group", str),
        Param("source", Optional[str], None, keyword=True),
    ), MovePlan),
    "agent_history": Call("agent_history", (
        Param("agent", str),
        Param("first_row", int),
        Param("last_row", Optional[int], None),
        Param("group", str, keyword=True),
    ), Union[AgentHistory, Failed]),
    "event_parts": Call("event_parts", (
        Param("row", int),
        Param("group", str, keyword=True),
    ), Union[EventInParts, Failed]),
    "job": Call("job", (
        Param("job_id", str),
        Param("wait", float, 0, keyword=True),
    ), JobNow),
    "read_by_kind": Call("read_by_kind", (
        Param("read_id", int),
        Param("group", str, keyword=True),
    ), Union[ReadByKind, Failed]),
    "stop_job": Call("stop_job", (
        Param("job_id", str),
    ), None),
    "stored_events": Call("stored_events", (
        Param("group", str),
        Param("rows", Sequence[Any]),
    ), List[StoredEvent]),
    "group_names": Call("group_names", (), List[str]),
    "has_calls": Call("has_calls", (
        Param("agent", AgentId),
        Param("group", str, keyword=True),
    ), bool),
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
    ), Dict[str, List[Writer]]),
    "home_agents": Call("home_agents", (
        Param("app_record_types", Sequence[str], ()),
    ), HomeRead),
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
    ), Optional[Snapshot]),
    "start_options": Call("start_options", (), StartOptions),
    "start_watching": Call("start_watching", (), None),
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
