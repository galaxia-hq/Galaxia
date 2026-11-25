"""AgentAPI: the one interface the application layer uses to reach agents (DESIGN.md, "AgentAPI").

In-process first (local.py); once the agent layer runs as its own process, the same calls go as JSON lines over
~/.ag/agent.sock, each value turned into JSON by types.py. A query answering `Dict[str, Any]` answers what today's code
does, and gets a type of its own in types.py as its implementation moves into the agent layer (DESIGN.md, stage 3).

Every command answers the Version its effect appears at in `changes` (`start`, `send`, `rename` and `set_model` in a
type of their own, with it). Errors are errors.py's.

While today's code does the calls (local/), it knows an agent by its session in the dashboard's table and by its group:
where the caller knows more of an agent than that table has, it says so -- `group`, `harness`, `cwd` -- until `state`
knows every agent (stage 4), and those keywords go.
"""

from typing import Any, Dict, Iterator, List, Optional, Protocol, Sequence, Tuple

from .types import (ActorState, AgentId, AgentSummary, Change, Contributions, Event, ModelSet, Node, Renamed, Sent,
                    StartSpec, Started, Turn, Version)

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

    def open_terminal(self, agent: AgentId, cols: int, rows: int, *, fullscreen: bool = False,
                      group: Optional[str] = None) -> str:
        """The agent's own terminal, started if it has none: its id, for `type`, `resize` and `output`. `group`: as
        `send`'s, the group of an agent not started here, taken in to be opened."""

    def type(self, terminal: str, data: bytes) -> None: ...

    def resize(self, terminal: str, cols: int, rows: int) -> None: ...

    # -- organization: everything > folders of groups > groups > folders > agents ---------------------------------------
    # A node by its id (types.py's Node): "all", "groups:<id>", "group:<name>", "folder:<id>". `group`: the group a
    # folder in a group ("folder:<id>") is in, which today's code finds it by. A change whose answer the page reads
    # answers today's (what was made, what moved), until the page reads `changes` (stage 6).

    def tree(self) -> Node: ...

    def make_group(self, name: str, *, as_title: bool = False, under: Optional[str] = None) -> Dict[str, Any]:
        """A new group -> {group: its name, title}. `as_title`: `name` is what the reader calls it, the group named after
        it as ag takes a name, in the folder of groups `under` (None: the list's top)."""

    def rename_group(self, name: str, to: str) -> Version: ...

    def merge_groups(self, source: str, into: Optional[str], *, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """`source` made a folder of `into`, in its folder `to_folder` (None: its top), everything of it going too ->
        what moved. `into` None: the group whose folder `source` is placed in, there."""

    def split_group(self, group: str, agents: Sequence[AgentId], into: Optional[str], *,
                    folder: Optional[str] = None, here: bool = False) -> Dict[str, Any]:
        """A group of its own made of the group's folder `folder`, or of one of its agents (on its own) -> what moved.
        `here`: placed where it was, in the group's folder. `into` None: named after what it is made of."""

    def move(self, agents: Sequence[AgentId], group: str, *, source: Optional[str] = None,
             folder: Optional[str] = None, to_folder: Optional[str] = None) -> Dict[str, Any]:
        """The agents of the group `source` -- and every agent in its folder `folder`, the folder going too -- moved to
        `group`, in its folder `to_folder` (None: its top), each with the rest of its task -> what moved."""

    def make_folder(self, parent: str, name: str, *, group: Optional[str] = None) -> int:
        """A folder under the node `parent`: a group's, or a folder of groups -> its id."""

    def rename_folder(self, folder: str, name: str, *, group: Optional[str] = None) -> Version: ...

    def move_folder(self, folder: str, parent: str, *, group: Optional[str] = None) -> Version: ...

    def close_folder(self, folder: str, *, group: Optional[str] = None) -> List[Dict[str, Any]]:
        """The folder closed, and every agent in it -> the agents in it left open, each {channel, why}."""

    def file(self, agents: Sequence[AgentId], folder: Optional[str], *, group: Optional[str] = None,
             groups: Sequence[str] = ()) -> Version:
        """The agents put in the folder; None: at their group's top. `groups`: groups, put in a folder of groups ("all":
        the list's top)."""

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

    def save_for_harness(self, kind: str, made: Dict[str, Any], target: str, *, directory: str = "",
                         harness: Optional[str] = None, version: str = "") -> Dict[str, Any]:
        """What the group's model made of picked history -- an AGENTS.md ("agents"), memories ("memory"), a skill
        ("skill"): `made` {output, memories, name} -- saved where `harness` reads it, its paths and formats the
        harness's: `target` "dir" (the sessions of `directory`) or "user" (every one of this user's). Without `version`,
        the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's `version`,
        written -> {saved: [paths], where}. Refused: what can't be saved there, or a file changed since the plan."""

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

    # The agents' branches as the application's Editor shows them: merged into its files open there, by the documents
    # it hands the agent layer at build (agent_layer/api/documents.py). A file's `path` is its real path.

    def opened(self, path: str) -> None:
        """The file `path` opened in the Editor: the branches' changes to it shown in it at once. Over the socket, an
        event the application sends: nothing is answered."""

    def settle(self, agent: AgentId, path: str, held_id: str, take: str, *, text: Optional[str] = None,
               theirs: Optional[str] = None, mine: Optional[str] = None) -> Version:
        """A place the agent's branch holds in the open file `path` (its id `held_id`), settled by the person: "mine"
        (the file's lines kept), "theirs" (the branch's in their place), "both" (the branch's after them), "edited"
        (`text` in their place; `theirs` and `mine`, the lines the person began from, still those there). The branch's
        base moves on there; the agent is told of its change left out, kept beside the person's, or edited. Refused:
        settled already, or the lines changed since the person began."""

    def pending(self, path: str, *, folder: bool = False) -> int:
        """How many places of the branches' changes wait for the person in the file `path` -- or, a folder, in the
        files under it."""

    def waiting(self, path: str, *, folder: bool = False) -> List[Tuple[str, AgentId]]:
        """The agents, (group, agent), whose branches' changes wait for the person in the file `path` -- or, a folder,
        in the files under it."""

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

    def set_model(self, model: str, *, api_base: Optional[str] = None, key_env: Optional[str] = None) -> ModelSet:
        """The model ag's policies call, run on `api_base` with the key in the environment variable `key_env` (None:
        as they are; "": none): what ag says it now runs on."""

    def set_defaults(self, version: str, *, policy: Optional[str] = None, pollers: Optional[List[str]] = None,
                     gatherer: Optional[str] = None) -> Dict[str, Any]:
        """What a new group gets -- its policy, its pollers -- and the group ag files a harness it starts into when
        none is named, each given set in ag's settings as they were read (`version`, as `config` answers it): ag's
        settings now. Invalid: one ag does not take. Refused: no settings yet, or they changed since they were read."""

    def save_config(self, text: str, version: str) -> Dict[str, Any]:
        """ag's settings, its config.toml, replaced by `text`, as the reader edited the one they read (`version`):
        as `config` answers them. Invalid: it does not parse. Refused: it changed since it was read."""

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
