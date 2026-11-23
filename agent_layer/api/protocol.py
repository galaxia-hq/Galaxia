"""AgentAPI: the one interface the application layer uses to reach agents (DESIGN.md, "AgentAPI").

In-process first (local.py); once the agent layer runs as its own process, the same calls go as JSON lines over
~/.ag/agent.sock, each value turned into JSON by types.py. A query answering `Dict[str, Any]` answers what today's code
does, and gets a type of its own in types.py as its implementation moves into the agent layer (DESIGN.md, stage 3).

Every command answers the Version its effect appears at in `changes` (`start`, `send` and `rename` in a type of their
own, with it). Errors are errors.py's.

While today's code does the calls (local/), it knows an agent by its session in the dashboard's table and by its group:
where the caller knows more of an agent than that table has, it says so -- `group`, `harness`, `cwd` -- until `state`
knows every agent (stage 4), and those keywords go.
"""

from typing import Any, Dict, Iterator, List, Optional, Protocol, Sequence, Tuple

from .types import (ActorState, AgentId, AgentSummary, Change, Contributions, Event, Node, Renamed, Sent, StartSpec,
                    Started, Turn, Version)

PROTOCOL_VERSION = 1       # what the two sides check when they connect: a change to a call or a type moves it on


class AgentAPI(Protocol):

    # -- agents ------------------------------------------------------------------------------------------------------

    def start(self, spec: StartSpec) -> Started:
        """A new agent, started as `spec` says (a coordinator: role "coordinator", `over` its node of the tree)."""

    def send(self, agent: AgentId, text: str, *, sender: Optional[str] = None, cid: Optional[str] = None,
             group: Optional[str] = None, cols: int = 120, rows: int = 32,
             fullscreen: Optional[bool] = False) -> Sent:
        """A message to the agent: now if its turn is over, else queued for when it is. `sender`: another agent's id or
        an app's name, which the agent is told. `cid`: the message's id, as the caller knows it. `group`: the group of
        an agent not started here, taken in to be messaged. A terminal the message opens: `cols` x `rows`,
        `fullscreen` as `open_terminal` takes it (None: as its harness runs best)."""

    def stop(self, agent: AgentId) -> Version:
        """Its turn stopped (Esc); an idle agent's process ended."""

    def answer(self, agent: AgentId, ask_id: str, choice: Dict[str, Any]) -> Version:
        """What it asks (its `asking`, the one whose id is `ask_id`) answered with `choice`: a question's answers, a
        plan taken or not, a permission given or not, a menu's option picked."""

    def close(self, agent: AgentId) -> Version: ...

    def reopen(self, agent: AgentId) -> Version: ...

    def discard(self, agent: AgentId) -> Version:
        """An agent that never started, forgotten."""

    def rename(self, agent: AgentId, name: str, *, group: Optional[str] = None, harness: Optional[str] = None,
               cwd: Optional[str] = None) -> Renamed:
        """Its name, here and inside its harness: what came of it there."""

    def agents(self, *, group: Optional[str] = None, closed: bool = False, page: Optional[int] = None) -> List[AgentSummary]:
        ...

    def state(self, agent: AgentId) -> ActorState: ...

    def detail(self, agent: AgentId, *, group: str) -> Dict[str, Any]:
        """Its model calls and the context each was given. `group`: as the history calls' (below)."""

    def harnesses(self) -> List[Dict[str, Any]]:
        """The harnesses an agent can run on here, and what is known of each."""

    def models(self, harness: str) -> Dict[str, Any]:
        """The models a new agent of the harness can run on: {models: [{slug, name, description}], default}."""

    # -- an agent's terminal -----------------------------------------------------------------------------------------

    def open_terminal(self, agent: AgentId, cols: int, rows: int, *, fullscreen: bool = False) -> str:
        """The agent's own terminal, started if it has none: its id, for `type`, `resize` and `output`."""

    def type(self, terminal: str, data: bytes) -> None: ...

    def resize(self, terminal: str, cols: int, rows: int) -> None: ...

    # -- organization: everything > folders of groups > groups > folders > agents ---------------------------------------

    def tree(self) -> Node: ...

    def make_group(self, name: str) -> Version: ...

    def rename_group(self, name: str, to: str) -> Version: ...

    def merge_groups(self, source: str, into: str) -> Version: ...

    def split_group(self, group: str, agents: Sequence[AgentId], into: str) -> Version: ...

    def move(self, agents: Sequence[AgentId], group: str) -> Version: ...

    def make_folder(self, parent: str, name: str) -> Version:
        """A folder under the node `parent`: a group's, or a folder of groups."""

    def rename_folder(self, folder: str, name: str) -> Version: ...

    def move_folder(self, folder: str, parent: str) -> Version: ...

    def close_folder(self, folder: str) -> Version:
        """The folder closed, and every agent in it."""

    def file(self, agents: Sequence[AgentId], folder: Optional[str]) -> Version:
        """The agents put in the folder; None: at their group's top."""

    # -- history: reads of ag's log --------------------------------------------------------------------------------------
    # `group`: the group the caller names the agent, the row or the read under -- whose log holds it, while a group may
    # keep a log of its own (a home from before ag's one database).

    def events(self, *, group: Optional[str] = None, agent: Optional[AgentId] = None, after: Optional[int] = None,
               before: Optional[int] = None, limit: int = 200) -> List[Event]: ...

    def event(self, row: int) -> Event: ...

    def turns(self, agent: AgentId, *, after: Optional[int] = None) -> List[Turn]: ...

    def transcript(self, agent: AgentId, *, group: str, after: Optional[int] = None,
                   before: Optional[int] = None) -> Dict[str, Any]:
        ...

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
        """The agent's group's policy asked to build its history now: what the policy says came of it (ag's
        {started}, {running}, {few}, {failed}; {} for a policy that does not build). The build is in the log."""

    def complete(self, group: str, rows: Sequence[Any], instruction: str, *, request: str = "",
                 purpose: str = "complete") -> str:
        """The group's model run over those events (each a row, or a [first, last] run of them) with the instruction
        (its system message), `request` before the events in its prompt, logged as `purpose`: a job's id, its result in
        `changes`. Refused: no rows picked of the group's, or too many for one call."""

    # -- workspaces ------------------------------------------------------------------------------------------------------

    def projects(self, group: str, *, dirs: Sequence[str] = ()) -> Dict[str, Any]:
        """{projects, suggestions}: the group's projects, the git repositories its agents' branches are made from; and
        the repositories the directories `dirs` are in that are not among them yet."""

    def set_projects(self, group: str, *, add: Sequence[str] = (), remove: Sequence[str] = ()) -> Version:
        """Projects set for the group (a folder in a git repository, or a GitHub repository: cloned), or no longer."""

    def branches(self, *, group: Optional[str] = None, root: Optional[str] = None) -> List[Dict[str, Any]]:
        """The agents' branches -- the group's agents' only; only those of the projects the folder `root` is in, or
        holds -- each with its changes held for the person, by the file's whole path."""

    def set_approval(self, agent: AgentId, approve: bool) -> Version:
        """Whether each change of the agent's branch waits for the person to take it."""

    def decide(self, agent: AgentId, path: str, take: bool) -> Version:
        """The changes of the agent's branch to the file `path` waiting for the person: taken into the checkout, or
        dropped."""

    # -- apps' events ------------------------------------------------------------------------------------------------------

    def insert(self, group: str, events: Sequence[Dict[str, Any]], *, agent: Optional[AgentId] = None,
               properties: Optional[Dict[str, Any]] = None, types: Sequence[Dict[str, Any]] = ()) -> Version:
        """Events put in the group's log: the one way anything writes to it. Each in `agent`'s channel, with
        `properties` beside it (an app's: {app, instance}); `types`, the event types it declares, declared first --
        each {name, properties: [{name, required, identifies}]}. NotFound: the group has no log yet (its first agent's
        first call makes it)."""

    def app_events(self, group: str, types: Sequence[str], *, after: int = 0, agent: Optional[AgentId] = None,
                   agents: Optional[Sequence[AgentId]] = None, properties: Optional[Dict[str, str]] = None,
                   limit: Optional[int] = None) -> List[Event]:
        """The group's events of `types` after row `after`, oldest first, `limit` at most: in `agent`'s channel, in one
        of `agents`', and with `properties` beside them (an app's instance's: {app, instance}), as many as are given."""

    # -- settings, identity, contributions -----------------------------------------------------------------------------------

    def config(self) -> Dict[str, Any]:
        """ag's settings (its config.toml): the model its policies call, its policies, its pollers."""

    def set_model(self, model: str, *, api_base: Optional[str] = None, key_env: Optional[str] = None) -> Version: ...

    def whoami(self, token: str) -> AgentId:
        """The agent a token was given to (NotFound: none)."""

    def contribute(self, contributions: Contributions) -> None:
        """What every agent started from now on is given."""

    # -- feeds -----------------------------------------------------------------------------------------------------------------

    def changes(self, since: Optional[Version]) -> Iterator[Change]:
        """Every change after `since`, then each as it comes; from a snapshot when `since` is None or too old."""

    def new_events(self, *, after: int, group: Optional[str] = None) -> Iterator[Event]: ...

    def output(self, terminal: str) -> Iterator[bytes]:
        """What the terminal prints, from what it shows now."""
