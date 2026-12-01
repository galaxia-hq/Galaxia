"""AgentAPI's wire types -- every type of the data: GENERATED from data/agent_api.json by `python -m
galaxia.agents.api.generate`, not edited by hand (`--check`, and tests/test_agent_api.py, fail when it is stale). What
crosses AgentAPI, its values as JSON takes them (model/plain.py's `plain` and `typed`); the agent layer's own types --
its domain, galaxia/agents/model/ -- are mapped to and from these by the view and api/local alone (DESIGN.md, "Step
20c": tests/test_layers.py).

    aliases       a name for another type (AgentId, Version; Json, a JSON value of any kind)
    enums         a str Enum each, its values the data's
    records       a dataclass each (Base: `to_dict`, `from_dict`), its fields in the data's order, a default where the
                  data gives one -- frozen where the data says, its lists then tuples; one that is a member of a union
                  names itself by its TAG
    dict records  a TypedDict each: a dict at run time, as the call answers it, its keys the record's fields in the
                  order the answer gives them, those that may be left out NotRequired (never None, unless their type is
                  Optional); a field named by a word Python keeps (`from`, `async`, `in`) makes its record by
                  TypedDict's call. typing_extensions' TypedDict where it is installed (Pydantic's, which describes
                  them for the platform's schema on Python 3.11), else the standard library's
    unions        one of several records, told apart by its tag
"""

import enum
from dataclasses import dataclass, field
from typing import Any, ClassVar, Dict, List, Optional, Tuple, Union

try:
    from typing_extensions import NotRequired, TypedDict
except ImportError:                                  # (the agent layer alone: the standard library's)
    from typing import NotRequired, TypedDict

from galaxia.agents.model.plain import Base, new_dict, new_list


#: A JSON number as the answer gave it, whole or not (json.dumps writes each as it is: 0 is not 0.0)
Number = Union[int, float]


#: an agent's id: the session id its harness keeps it under (ag's channel)
AgentId = str


#: a point in the `changes` feed; every command answers the one its effect appears at
Version = int


#: a JSON value of any kind, as it was stored or given: an event's payload, a tool call's input, a body cut from an
#: event
Json = Any


#: what the group's policy says came of what it was asked (a build of an agent's history): a JSON object of the policy's
#: own, as it gives it
PolicyAnswer = Dict[str, Any]


#: what a call did to files, as the view's calls.py reads it, asked for with `events`' `cwd` (Chat's backend's
#: files-read.ts reads it): its one-line label; a script's calls' own (`inner`); a shell command's reads and changes
#: (`shell`: where it ran, what it changed and read); an edit's; and, of a result, what was found
CallFiles = Dict[str, Any]


class StatusCode(str, enum.Enum):
    """What an agent is doing. Only what the agent layer knows: whether the person has seen a finished turn (Finished)
    or kept the agent for later (Saved) is the application layer's to add."""
    STARTING = "starting"
    """its process is starting, or its first message is on its way"""
    RUNNING = "running"
    """in a turn"""
    BACKGROUND = "background"
    """its turn is over, but tasks it started still run"""
    ASKING = "asking"
    """waiting on the person: a question, a plan, a permission, a menu"""
    IDLE = "idle"
    """its turn is over"""
    STOPPED = "stopped"
    """its turn was cut off: Esc, or its process ended in the middle of it"""
    FAILED = "failed"
    """it could not start, or its process is gone"""
    ERROR = "error"
    """its model calls fail"""
    CLOSED = "closed"
    """closed: no process, and none wanted"""


class AskKind(str, enum.Enum):
    """What an agent asks the person."""
    QUESTION = "question"
    PLAN = "plan"
    PERMISSION = "permission"
    MENU = "menu"
    """a menu its terminal shows as it starts"""


class Driver(str, enum.Enum):
    """What holds an agent's process."""
    TERMINAL = "terminal"
    """the harness in a pty, its own screen"""
    HEADLESS = "headless"
    """the harness's programmatic mode"""


@dataclass
class Option(Base):
    """One of the options an Ask offers: its id, which an answer names, and its words."""
    id: str
    label: str


@dataclass
class Ask(Base):
    """What an agent is waiting on the person for: a question, a plan, a permission, a menu."""
    id: str
    kind: AskKind
    text: str
    options: List[Option] = field(default_factory=new_list)


@dataclass
class Failing(Base):
    """Why an agent's model calls fail now, and when it tries again."""
    error: str
    retry_at: Optional[float] = None


@dataclass
class BackgroundTask(Base):
    """A task an agent started that runs in the background."""
    id: str
    text: str


@dataclass
class ContextSize(Base):
    """How much of its model's context an agent's conversation takes: its tokens, of the model's limit."""
    tokens: int = 0
    limit: Optional[int] = None


@dataclass
class ActorState(Base):
    """What one agent is doing now, and the version it was at."""
    agent: AgentId
    v: Version
    status: StatusCode
    asking: Optional[Ask] = None
    failing: Optional[Failing] = None
    stopped: Optional[str] = None
    queued: List[str] = field(default_factory=new_list)
    """messages waiting for its turn to end"""
    background: List[BackgroundTask] = field(default_factory=new_list)
    context: ContextSize = field(default_factory=ContextSize)
    recap: Optional[str] = None


@dataclass
class AgentSummary(Base):
    """An agent as a list shows it."""
    agent: AgentId
    group: str
    name: Optional[str]
    harness: Optional[str]
    model: Optional[str]
    cwd: Optional[str]
    role: Optional[str]
    created: Optional[float]
    status: StatusCode
    last_activity: Optional[float] = None
    recap: Optional[str] = None


class Shown(TypedDict):
    """A dialog an agent's terminal shows that no hook reported (its driver's, as seen): its title, question, lines,
    options, the one its cursor is on, whether it is a menu shown as it starts, since when, and the options its harness
    ends after to update itself."""
    title: NotRequired[Optional[str]]
    question: NotRequired[Optional[str]]
    lines: NotRequired[List[str]]
    options: NotRequired[List[str]]
    cursor: NotRequired[Optional[int]]
    menu: NotRequired[bool]
    since: NotRequired[Optional[Number]]
    restarts: NotRequired[List[int]]


@dataclass
class AgentTerminal(Base):
    """What the terminal the platform runs for an agent shows (`AgentNow`'s): whether it has one open, the dialog its
    screen shows that no hook reported (its driver's, as seen: title, question, lines, options, cursor, menu, since),
    what its message box shows since a key that stops a turn was typed (harness_kit's Box: "empty", "holds"; None: not
    known, or no such key the last typed), and when that key, and any key, were last typed there."""
    open: bool = False
    shown: Optional[Shown] = None
    box: Optional[str] = None
    stopped_at: Optional[float] = None
    typed: Optional[float] = None


class StoppedNow(TypedDict):
    """How a turn stopped short (the view's status.py `with_state`): interrupted (Esc), on an error it gave up on --
    when, its words, its HTTP status -- or cut off at a time alone."""
    kind: str
    """interrupted, error"""
    at: Optional[Number]
    text: NotRequired[Optional[str]]
    status: NotRequired[Any]
    """the error's HTTP status, or its harness's word for it"""


class TurnStop(TypedDict):
    """How its harness's record says the turn stopped, where that ended it (the reducer's `stop`): how, when, its error
    and HTTP status."""
    how: str
    at: Optional[Number]
    error: Optional[str]
    status: Any


class FailingNow(TypedDict):
    """Its model calls failing, retried (the reducer's `trouble`): since when, how often, the latest's error, whether it
    is retried."""
    at: Number
    first: Number
    attempts: int
    status: Any
    error: Optional[str]
    retrying: bool


class AskOption(TypedDict):
    """An option of a question, as its harness recorded it."""
    label: Optional[str]
    description: Optional[str]


class AskQuestion(TypedDict):
    """A question of an ask: its title, words, whether several options may be picked, the options."""
    id: Any
    header: Optional[str]
    question: Optional[str]
    multiSelect: bool
    options: List[AskOption]


AskView = TypedDict("AskView", {"id": Optional[str], "kind": str, "harness": Optional[str], "async": bool,
                                "at": Optional[Number], "call": Optional[str],
                                "questions": NotRequired[List[AskQuestion]], "plan": NotRequired[Optional[str]],
                                "tool": NotRequired[str], "said": NotRequired[str],
                                "input": NotRequired[Dict[str, Any]], "view": NotRequired[Dict[str, Any]],
                                "agent": NotRequired[Any], "title": NotRequired[str], "lines": NotRequired[List[str]],
                                "options": NotRequired[List[str]], "cursor": NotRequired[Optional[int]],
                                "menu": NotRequired[bool], "restarts": NotRequired[List[int]]})
AskView.__doc__ = (
    "What an agent waits on the user for, for the page (the view's status.py `ask_view`, `shown_ask`): a question or "
    "questions, a plan to approve, a permission before a tool runs (the call as its harness shows it), or a dialog only"
    " its terminal's screen shows (a menu as it starts, or a permission no hook reported), with its options as the "
    "screen lists them. Its fields: `id`: what an answer names it by: a permission's own key, else the call's; `kind`: "
    "question, plan, permission, dialog; `harness`: whose dialog answers it; `async`: asked as it goes on working: its "
    "turn does not wait on the answer; `at`: when it asked; `questions`: a question's; `plan`: a plan's; `tool`: a "
    "permission's call: its tool, what it is for, its input and how its harness shows the call; `agent`: the subagent "
    "asking; None: the session; `title`: a dialog's: its title, lines and options, the one its cursor is on; a menu "
    "shown as it starts; the options its harness ends after to update itself."
)


class TaskRunning(TypedDict):
    """A task its harness runs in the background (the reducer's), with its last sign of life."""
    id: str
    kind: Optional[str]
    label: Optional[str]
    started: Optional[Number]
    output: Optional[str]
    event: Optional[int]
    event_at: Optional[Number]
    written: Optional[Number]
    active: Optional[Number]


class TakenBackNow(TypedDict):
    """The message its harness put back in its box, stopped (Esc) before any of its answer came: its words, when, and
    when ag read the call before."""
    text: str
    at: Number
    since: Optional[Number]


class SentShown(TypedDict):
    """A message sent from Chat, as the runtime keeps it until its harness has it: its send's id, words, when."""
    cid: Optional[str]
    text: str
    at: Number


@dataclass
class AgentNow(Base):
    """What is the agent's now and not an event, as the home lists it (`agent_now`: the view's home.py `now_of` of the
    home's record): its status in the page's words and its state's own code, how its turn stopped or was cut off, what
    it waits on the person for, its tasks that run, what Esc took back -- the reducer's, read with the runtime's row and
    what is seen of its process and terminal (step.py's `as_read`), the one the Sidebar shows -- and the runtime's: its
    queue for the agent's terminal, the sends from Chat as each came, when its process ended, and what its terminal
    shows."""
    agent: AgentId
    group: str
    status: str
    """the page's word: running, background, asking, idle, error, closed (model/status.py's WORDS)"""
    code: StatusCode
    """the state's own"""
    turn_over: bool = True
    running: bool = False
    """at work, or a build running for it"""
    stopped: Optional[StoppedNow] = None
    """how its turn stopped short: {kind (interrupted, error), at, text, status}"""
    cut_off: Optional[str] = None
    """how its turn was cut off: "esc", "closed" (the state's `stopped`)"""
    cut: Optional[float] = None
    """when its newest call was hung up on (Esc), as its turn ran"""
    stop: Optional[TurnStop] = None
    """how its harness's record says the turn stopped, where that ended it: {how, at, error, status}"""
    failing: Optional[FailingNow] = None
    asking: Optional[AskView] = None
    background: List[TaskRunning] = field(default_factory=new_list)
    taken_back: Optional[TakenBackNow] = None
    """the message Esc took back into its harness's box: {text, at, since}"""
    queued: List[str] = field(default_factory=new_list)
    """the runtime's queue for its terminal"""
    sent: List[SentShown] = field(default_factory=new_list)
    """the messages sent from Chat, as the runtime had each: {cid, text, at}"""
    ended: float = 0.0
    """when the runtime's process for it last ended (0: never)"""
    terminal: AgentTerminal = field(default_factory=AgentTerminal)
    harness: Optional[str] = None
    """the harness it runs on, as its calls named it (None: none named)"""
    esc_takes_back: bool = False
    """its harness puts a message Esc stopped before any of its answer back in its box (harness_kit's esc_takes_back)"""
    queue_ends_with_process: bool = False
    """the messages its harness holds for its turn's end go with its process (harness_kit's queue_ends_with_process)"""


@dataclass
class Harness(Base):
    """A harness an agent can run on here (`harnesses`): one the home can start -- ag's config.toml has an entry for it
    whose command is on the PATH."""
    name: str
    """what StartSpec's `harness` names it"""
    label: str
    """what the user calls it"""
    default: bool = False
    """the one an agent starts on when its StartSpec names none ("")"""
    terminal: bool = True
    """it runs in a terminal here, its own screen"""
    headless: bool = False
    """it has a headless mode (Driver.HEADLESS)"""


@dataclass
class ToolServer(Base):
    """A tool server the application gives the agents it starts: an MCP server, or, for a harness that takes none, what
    its agent is told instead."""
    name: str
    url: str
    """an MCP server; the agent layer adds the agent's token to its calls"""
    instead: str = ""
    """what an agent whose harness takes no MCP server is told instead: how to reach the same tools another way (its
    shell's commands)"""


@dataclass
class Hook(Base):
    """What an agent's harness runs at a point of its own (`when`): a url asked, or a command run, with what the harness
    says of it -- an edit's guard (contributions.py's EDIT), which may refuse the edit."""
    when: str
    """e.g. "pre_tool_use"; "edit" (contributions.py's EDIT)"""
    url: str = ""
    """called with what the harness says of it (an edit's: contributions.py)"""
    command: str = ""
    """or run, what the harness says of it on its stdin (an edit's guard, which may refuse the edit)"""


@dataclass
class PollerSpec(Base):
    """A poller the application gives ag for a group: its name, the class ag loads, its arguments."""
    name: str
    module: str
    """"package.module:Class", loaded as ag loads its plugins"""
    args: Dict[str, Json] = field(default_factory=new_dict)


@dataclass
class Contributions(Base):
    """What the application layer gives the agents it starts: its tools, its hooks, what their instructions say of it,
    and its pollers for ag."""
    tools: List[ToolServer] = field(default_factory=new_list)
    hooks: List[Hook] = field(default_factory=new_list)
    instructions: str = ""
    pollers: List[PollerSpec] = field(default_factory=new_list)


@dataclass
class StartSpec(Base):
    """How to start an agent: its group, folder and harness, its model and name, how it runs, its first message, its
    role (a coordinator, whose scope is then set: `set_scope`), and what it is given."""
    group: str
    cwd: str
    harness: str
    """"": the default one (Harness's `default`)"""
    model: Optional[str] = None
    name: Optional[str] = None
    permission_mode: str = "auto"
    driver: Driver = Driver.TERMINAL
    message: Optional[str] = None
    role: Optional[str] = None
    """COORDINATOR (its scope then the application's to set: `set_scope`), or none -- an app's own agent is the
    platform's to record, no role here"""
    alone: bool = False
    """in a group of its own from its start, run under `group`"""
    contributions: Optional[Contributions] = None


@dataclass
class Started(Base):
    """What `start` answers: the new agent, and the version it appears at."""
    agent: AgentId
    v: Version


@dataclass
class Sent(Base):
    """What `send` answers: the version the message appears at, and whether it waits for the agent's turn to end."""
    v: Version
    queued: bool
    """waiting for the agent's turn to end"""


@dataclass
class Renamed(Base):
    """What `rename` answers: the name as kept, and what came of it in the harness's own store and terminal."""
    v: Version
    name: str
    """the name as it is kept: one line, its spaces single"""
    store: Optional[str] = None
    """what was done in the harness's own store, in a few words"""
    error: Optional[str] = None
    """why it was not given there"""
    terminal: bool = False
    """held for its terminal, typed there once its turn is over"""


@dataclass
class ModelSet(Base):
    """What `set_model` answers: the version, and what ag says the model now runs on."""
    v: Version
    said: str = ""
    """what ag says the model now runs on, in its words"""


@dataclass
class Change(Base):
    """One change in the `changes` feed: a record of a kind (an agent, a group, a job) set or deleted, at a version."""
    v: Version
    kind: str
    """"agent", "group", "job\""""
    id: str
    set: Dict[str, Any] = field(default_factory=new_dict)
    deleted: bool = False


class ToolCall(TypedDict):
    """A call a script makes (codex's code mode), as its harness's rules read it."""
    name: Optional[str]
    input: Json
    action: Any
    view: Dict[str, Any]


class PartSaid(TypedDict):
    """What its harness's rules read of a note: its kind, and the detail of it."""
    kind: str
    detail: Dict[str, Any]


class Spawned(TypedDict):
    """The agent a result says a call spawned: its id, name, and whether it runs on after."""
    id: str
    name: str
    later: bool


class Part(TypedDict):
    """A part of an event, as its harness's rules read it, whatever harness wrote it (the view's parts.py `parts`), by
    `kind`: "text" (`role`: user, assistant, system), "thinking" ("" when encrypted), "call" (`id`, `name`, `input`;
    what it does and how it is shown, as its harness's rules read it: `action`, `view`; a script's `calls`), "result"
    (its call's `id`, `error`, `text`; its harness's lines about the run taken off, `shown`, and what they said: `exit`,
    `took`), "note" (`name`, `text`; what its harness's rules read of it: `said`) -- and what the agent layer's reading
    of it says beside, where asked (`events`): a call's `label` and `doing`, a result's `spawned`, a skill's call that
    loaded it."""
    kind: str
    role: NotRequired[str]
    text: NotRequired[str]
    id: NotRequired[Optional[str]]
    name: NotRequired[Optional[str]]
    input: NotRequired[Json]
    action: NotRequired[Any]
    view: NotRequired[Dict[str, Any]]
    calls: NotRequired[List[ToolCall]]
    error: NotRequired[bool]
    shown: NotRequired[Any]
    exit: NotRequired[Any]
    took: NotRequired[Any]
    said: NotRequired[PartSaid]
    label: NotRequired[str]
    doing: NotRequired[str]
    spawned: NotRequired[Spawned]
    loaded_by: NotRequired[str]
    files: NotRequired[CallFiles]


@dataclass
class Cut(Base):
    """Where `events` cut a body of an event to its preview: its path in the event (keys and indexes: ["parts", 3,
    "text"]), its whole size (a string's characters, a list's items) and how much of it was kept. `event_body` answers
    it whole."""
    path: List[Json]
    size: int
    kept: int


class Reading(TypedDict):
    """What the agent layer reads of a record beside its payload, asked for with `events`' `cwd`: a file touch's (the
    view's calls.py `touch_reading`) -- whether the file is in ag's home (ag's own write), git's changes of the same
    kind to it in other calls ([when, in this session]), the work trees git made it is in ([root, when, by this call,
    the session's own]); {} for none."""
    ags: NotRequired[bool]
    changed: NotRequired[List[List[Any]]]
    trees: NotRequired[List[List[Any]]]


@dataclass
class Event(Base):
    """One event of ag's log: its row, type, time, the agent whose channel it is in, its text and payload, and the
    properties ag keeps beside it -- and, as `events` answers it, a conversation's event as its harness's rules read it
    (`parts`) and where its bodies were cut (`cut`)."""
    row: int
    type: str
    at: Optional[float]
    agent: Optional[AgentId]
    text: Optional[str]
    payload: Json = None
    properties: Dict[str, Json] = field(default_factory=new_dict)
    """kept beside it by ag: its channel, an app's own, ..."""
    parts: List[Part] = field(default_factory=new_list)
    """a conversation's event as its harness's rules read it (the view's parts.py `parts`): each {kind: text, thinking,
    call, result or note, ...}; none for a record, or where not read (`app_events`)"""
    cut: List[Cut] = field(default_factory=new_list)
    """where `events` cut its bodies to a preview: fetched whole by `event_body`"""
    reading: Reading = field(default_factory=new_dict)
    """what the agent layer reads of a record beside its payload, asked for with `events`' `cwd`: a file touch's {ags,
    changed, trees} (readings.py's touch_reading); {} for none"""


@dataclass
class Withdrawn(Base):
    """An event of the agent's ag withdrew: stored for a model call hung up on (Esc) and not sent again -- in no context
    since. `read`: the call's read (None: not known); `at`: when."""
    row: int
    read: Optional[int] = None
    at: Optional[float] = None


@dataclass
class Read(Base):
    """One model call of the agent's, as ag's read log has it: its id, when ag read its context, and the row of the
    event it answered (the newest it carried)."""
    id: int
    at: Optional[float]
    row: Optional[int] = None


@dataclass
class EventPage(Base):
    """A page of an agent's events (`events`): those from row `first` on, oldest first; `next` the cursor -- every event
    of the agent from `first` to it is in this page -- and `more` whether more came before the page's end (past its
    limit: read on from `next`); `newest` the database's newest row when it was read, which bounds it; `remade` a
    database with fewer rows than the cursor (made again: read it from its start). With them what changes in place,
    whole: the agent's events withdrawn now; and its model calls after the read cursor asked (`reads_next` the cursor
    on, `reads_more` more past the limit)."""
    events: List[Event]
    first: int
    next: int
    more: bool = False
    newest: int = 0
    remade: bool = False
    withdrawn: List[Withdrawn] = field(default_factory=new_list)
    reads: List[Read] = field(default_factory=new_list)
    reads_next: int = 0
    reads_more: bool = False


@dataclass
class Ring(Base):
    """A change rung on the agent layer's hub (the `rings` feed): of `group` (None: of any), for `agent` (None: of any
    of its agents), `what` it was -- "list" (what the list shows besides its agents' records), "file" (a group's files),
    what ag wrote ("events", "counts", ...), or "" (the agent layer's own) -- at version `v`."""
    v: Version
    group: Optional[str] = None
    agent: Optional[AgentId] = None
    what: str = ""


@dataclass
class Scope(Base):
    """Whom a coordinator agent coordinates: every agent of the home's groups (`all`), the agents of some groups
    (`groups`), some agents (`agents`, by id) -- `label` the application's name for it, which agents are told."""
    all: bool = False
    groups: List[str] = field(default_factory=new_list)
    agents: List[AgentId] = field(default_factory=new_list)
    label: str = ""


@dataclass
class Covering(Base):
    """A coordinator agent whose scope covers an agent (`covering`): its id and its scope."""
    coordinator: AgentId
    scope: Scope


@dataclass(frozen=True)
class App(Base):
    """An app the application runs."""
    name: str
    """what an agent's role and `ag actors new --<name>` call it"""
    label: str
    """what the user calls it (its manifest's label)"""
    starts_agent: bool
    """it starts an agent of its own: one `ag actors new --<name>` may ask for"""
    about: str = ""
    """what it is, in its own words (its manifest's description): `ag actors apps`"""


@dataclass(frozen=True)
class AppInstance(Base):
    """One opened copy of an app, in a group."""
    id: str
    app: str
    """the app's name"""
    title: str
    """what the user named it, else its own title ("" none)"""
    directory: Optional[str]
    """what it works on, where it has one"""
    shown: str
    """as an agent reads it: its app's label, its name and its id"""
    used_by: str
    """who may use it, as agents are told ("the agents in its task")"""
    one_per_group: bool
    """a group has one at most: it is the group's, and stays with it"""
    own_agents: Tuple[AgentId, ...] = ()
    """the agents the app started for it (its own: the platform's app host's record), which go with it when it moves
    between groups, and it with them"""


@dataclass(frozen=True)
class AppAgent(Base):
    """A new instance of an app, and the agent it started to work with it."""
    agent: str
    """the agent's id: its session's"""
    instance: str
    """the instance's id"""
    directory: Optional[str]
    """what the instance works on"""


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
    items: Tuple[str, ...]
    """all that moved: agents by channel, app instances as "app:<id>" (none closed)"""
    agents: Tuple[str, ...]
    """the agents among them"""
    apps: Tuple[str, ...]
    """the app instances that went with them, `group`'s now (by id)"""
    replaced: Dict[str, str] = field(default_factory=new_dict)
    """instances not moved but closed, each for `group`'s own one of its app (a group has one at most): {closed: kept}
    -- the agents that moved and used the closed one work with the kept one from now on"""
    own_agents: Dict[str, Tuple[str, ...]] = field(default_factory=new_dict)
    """no longer filled since step 20c's phase 5: the platform's app host keeps an instance's own agents and points
    those of one closed at the kept one itself; gone at AgentAPI's next protocol"""


@dataclass(frozen=True)
class GroupMerged(Base):
    """The group `source` merged into `group`: every agent of it `group`'s, its apps moved or closed for `group`'s own
    one (`replaced`, as AgentsMoved's), and `source` gone from the list."""
    TAG: ClassVar[str] = "group_merged"
    source: str
    group: str
    agents: Tuple[str, ...]
    apps: Tuple[str, ...]
    replaced: Dict[str, str] = field(default_factory=new_dict)
    own_agents: Dict[str, Tuple[str, ...]] = field(default_factory=new_dict)
    """no longer filled since step 20c's phase 5: the platform's app host keeps an instance's own agents and points
    those of one closed at the kept one itself; gone at AgentAPI's next protocol"""


class Name(TypedDict):
    """An agent's name (the view's agents.py `names_of`): the reader's (`by` "user"), else its harness's own, or the
    platform's."""
    text: str
    by: Optional[str]


class Recap(TypedDict):
    """What its harness said it did while the user was away (its recap), cut to a line."""
    text: str
    at: Optional[Number]


class Holder(TypedDict):
    """The process that has its session open (ag's launcher, its calls)."""
    pid: int
    by: Optional[str]
    platform: NotRequired[bool]
    """the platform's own terminal, or a process under it"""


class AnswerShown(TypedDict):
    """The last answer typed from the page to what an agent asked, as the runtime says it (the model's Answered's
    `said`): the call answered, the answer in a few words, what its harness's result for the call will hold, when; and
    once a permission's dialog was seen closed, when."""
    call: Optional[str]
    summary: Optional[str]
    expect: List[Any]
    at: Optional[Number]
    closed: NotRequired[Number]


class AnswerNow(TypedDict):
    """The last answer typed from the page to what an agent asked, with what its harness made of it: its result for the
    call (clipped; None: none yet) and whether that holds what was picked (None: not known yet)."""
    call: Optional[str]
    summary: Optional[str]
    expect: List[Any]
    at: Optional[Number]
    closed: NotRequired[Number]
    result: Optional[str]
    recorded: Optional[bool]


class StateWords(TypedDict):
    """The state's own words of what an agent's status came of (the view's status.py `with_state`): its StatusCode, how
    its turn was cut off, when its newest call was hung up on, how its record says its turn stopped, and two facts of
    its harness."""
    code: StatusCode
    cut_off: Optional[str]
    """"esc", "closed\""""
    cut: Optional[Number]
    stop: Optional[TurnStop]
    takes_back: bool
    """its harness puts a message Esc stopped before any answer back in its box"""
    queue_ends: bool
    """the messages its harness holds for its turn's end go with its process"""


class SessionRow(TypedDict):
    """An agent started from the platform, as AgentAPI's `session` and `sessions` give it (the view's agents.py
    `session_of`): its row under the table's names -- its role as AgentAPI says it, an app's attachment as its JSON --
    and, where a runtime runs, what it holds of it now."""
    session_id: AgentId
    gatherer: str
    """its group now"""
    harness: str
    cwd: str
    permission_mode: str
    created_at: str
    """ISO, UTC"""
    turns: int
    status: str
    """what the runtime last did with it: starting, running, idle, terminal, stopped, failed"""
    last_error: Optional[str]
    kept: Number
    """when it was closed and kept to open again (0: not)"""
    model: Optional[str]
    started_as: Optional[str]
    ended: Number
    """when its process last ended (0: it runs, or never ran)"""
    role: Optional[str]
    """the agent layer's own role of it: "coordinator", or none (an app's own agent is the platform's to record: its app
    host's)"""
    harness_id: Optional[str]
    queued: NotRequired[List[str]]
    """the runtime's: its messages waiting for its turn's end"""
    terminal: NotRequired[bool]
    """a terminal runs it"""
    answer: NotRequired[Optional[AnswerShown]]
    typed: NotRequired[Optional[Number]]
    """when anything was last typed into its terminal"""
    stopped_at: NotRequired[Optional[Number]]
    """when a key that stops a turn was typed there"""
    shown: NotRequired[Optional[Shown]]
    box: NotRequired[Optional[str]]
    """what its message box shows since that key: empty, holds"""
    fullscreen: NotRequired[bool]
    pid: NotRequired[Optional[int]]
    since: NotRequired[Optional[Number]]
    """when its process started"""
    sent: NotRequired[List[SentShown]]


class AgentRecord(TypedDict):
    """An agent as the home lists it (the view's home.py: agents.py's `agents_of`, or the home's index, with the
    sessions started here and every agent's status): its events and model calls and their sizes, its process, its name,
    harness and last message; its session, if the platform started it; its status and what it came of. One started here
    with no event yet is listed all the same, without what only its events say (`pid`, `alive`, `said_at`)."""
    channel: AgentId
    events: int
    """its events of the conversation"""
    created: Optional[Number]
    """its first event"""
    last_event: Optional[Number]
    reads: int
    """its model calls"""
    last_read: Optional[Number]
    cwd: Optional[str]
    tasks: int
    est_tokens: Optional[int]
    real_tokens: Optional[int]
    limit_tokens: Optional[int]
    sent_tokens: Optional[int]
    pid: NotRequired[Optional[int]]
    """the process of its newest call that named one, or that holds it open"""
    alive: NotRequired[Optional[bool]]
    since: NotRequired[Optional[Number]]
    """when that process began having it"""
    holder: NotRequired[Holder]
    harness: Optional[str]
    last_user_message: Optional[str]
    recap: Optional[Recap]
    name: Optional[Name]
    last: Optional[Number]
    """its latest activity"""
    building: bool
    said_at: NotRequired[Optional[Number]]
    """when its newest message was stored"""
    session: NotRequired[SessionRow]
    role: NotRequired[str]
    """its session's role, where it has one: a coordinator agent's"""
    answer: NotRequired[AnswerNow]
    status: str
    """the page's word: running, background, asking, idle, error, closed"""
    state: StateWords
    turn_over: bool
    stopped: Optional[StoppedNow]
    failing: Optional[FailingNow]
    asking: Optional[AskView]
    background: List[TaskRunning]
    running: bool
    """at work, or a build running for it"""
    taken_back: Optional[TakenBackNow]
    chattable: bool
    """the page may message it"""


class AppRecord(TypedDict):
    """A record the app host kept of one of a group's app instances (the view's agents.py `app_records`): its type, app,
    instance and payload."""
    type: str
    app: Optional[str]
    instance: Optional[str]
    payload: Json


class GroupRecord(TypedDict):
    """A group and its agents, as the home lists it: newest created first; when it was made (its first event, else its
    config's time), last active, last changed; the records its app instances' host kept, where asked for."""
    name: str
    policy: Optional[str]
    error: NotRequired[str]
    """its database could not be read"""
    agents: List[AgentRecord]
    app_records: NotRequired[List[AppRecord]]
    last: Optional[Number]
    alone: NotRequired[bool]
    """an agent on its own: a group of one"""
    changed: NotRequired[Number]
    """when what it holds last changed"""
    created: Optional[Number]


class HookServer(TypedDict):
    """A hook server ag started that still runs."""
    port: Optional[int]
    pid: Optional[int]
    upstream: Optional[str]


class PlanChoice(TypedDict):
    """A way to take a plan its harness proposed."""
    id: str
    label: str
    title: Optional[str]
    primary: bool


class PlanChange(TypedDict):
    """How a reader asks for a change to the plan."""
    label: str
    title: Optional[str]


class AskSays(TypedDict):
    """How a reader answers what a harness asks: its words, the ways to take a plan."""
    plan_verb: str
    plan_choices: List[PlanChoice]
    plan_change: PlanChange
    own_answer: str


class StoppedSays(TypedDict):
    """A harness's words for a turn stopped short: the mark before them, an interruption, an error (with its HTTP
    status, `{status}`, when known), and other reasons, by their names."""
    lead: str
    interrupted: str
    error: str
    error_status: NotRequired[str]
    reasons: NotRequired[Dict[str, str]]


class ReplyBlock(TypedDict):
    """A block its model writes in a reply that its terminal draws apart (a proposed plan, say)."""
    open: str
    close: str
    title: str


class SaveKind(TypedDict):
    """What History can save where a harness reads it, of one kind: where, and whether the user may save it (true), else
    why not."""
    where: str
    user: Any
    """true, or why the user saves it elsewhere"""


class HarnessInfo(TypedDict):
    """What the page shows of a harness (its plugin's info): its label and mark, what it can do, how it words a stop or
    a question, where it keeps memory, what History saves for it."""
    label: str
    mark: Optional[str]
    """an SVG"""
    runs: bool
    """a session can be started on it from here"""
    fullscreen: bool
    stopped: StoppedSays
    ask_says: AskSays
    asks_shown_again: bool
    """a terminal opened again asks again what it asked before"""
    reply_block: Optional[ReplyBlock]
    mcp: bool
    """a run of it can be given an MCP server's tools"""
    memory_folder: Optional[str]
    saves: Dict[str, SaveKind]


class HomeRead(TypedDict):
    """Every group and its agents, at once (the view's home.py `home`): the hook servers ag started, what each harness
    is, the harness taken for an agent that names none."""
    home: str
    merged: bool
    """the home's one database"""
    now: Number
    running_seconds: Number
    gatherers: List[GroupRecord]
    hook_servers: List[HookServer]
    harness_info: Dict[str, HarnessInfo]
    harness_default: str


class Failed(TypedDict):
    """A read's answer where it has none to give: the group has no database yet, or nothing is stored."""
    error: str


class Item(TypedDict):
    """An item of a context (the view's reads.py `context`), or one the next call will carry: an event, ag's made item,
    a preamble's part -- its kind's group, its size and text (`clipped`: how much more there is)."""
    position: Optional[int]
    group: str
    name: str
    tokens: int
    row_id: Optional[int]
    made_id: Optional[int]
    at: Optional[Number]
    clipped: int
    text: str


class ReadSizes(TypedDict):
    """A model call ag answered (a read) and its sizes."""
    read_id: int
    at: Optional[Number]
    row_id: Optional[int]
    basis: Any
    recorded_tokens: Optional[int]
    est_tokens: Optional[int]
    real_tokens: Optional[int]
    limit_tokens: Optional[int]
    sent_tokens: Optional[int]
    preamble_tokens: Optional[int]
    tasks: int
    """the tasks begun by then"""
    rebuild: bool


class TypedText(TypedDict):
    """What the user wrote to the session as it worked, or sent between turns (the store's agent_records.py `typed`)."""
    text: str
    at: Optional[Number]
    sent: Optional[Number]
    joins: bool
    chat: NotRequired[bool]


class AgentTask(TypedDict):
    """A task ag made of the agent's history."""
    index: int
    name: str
    description: Optional[str]
    first_row: int
    last_row: int
    tokens: Optional[int]
    started: Optional[Number]
    ended: Optional[Number]


class BuildRun(TypedDict):
    """A build of the agent's history (an analysis): why it started, how long it took, how it ended."""
    build_id: int
    status: str
    started: Optional[Number]
    finished: Optional[Number]
    through_row: Optional[int]
    error: Optional[str]
    reason: Optional[str]


class TaskCheck(TypedDict):
    """A check of whether a message began a new task."""
    row_id: Optional[int]
    asked: Optional[Number]
    decided: Optional[Number]
    new_task: Optional[bool]
    why: Optional[str]


class LlmRow(TypedDict):
    """ag's own model calls for the agent, for one purpose."""
    purpose: str
    calls: int
    tokens_in: int
    tokens_out: int
    seconds: Number
    errors: int
    cost: Number
    unpriced: int
    models: List[str]


class LlmTotal(TypedDict):
    """ag's own model calls for the agent, all told."""
    calls: int
    tokens_in: int
    tokens_out: int
    errors: int
    cost: Number
    unpriced: int


class LlmCall(TypedDict):
    """One of ag's own model calls for the agent."""
    purpose: Optional[str]
    started: Optional[Number]
    seconds: Optional[Number]
    tokens_in: int
    tokens_out: int


class Llm(TypedDict):
    """ag's own model calls for the agent, by what they were for."""
    by_purpose: List[LlmRow]
    total: LlmTotal
    calls: List[LlmCall]


class UsageEntry(TypedDict):
    """One kind of what all calls sent, added up."""
    group: str
    name: str
    items: int
    tokens: int


class Usage(TypedDict):
    """Every item every call of the agent sent, added up by kind (the view's reads.py `_usage`)."""
    tokens: int
    entries: List[UsageEntry]
    not_counted: int
    calls: int
    real_tokens: int
    real_calls: int


class AgentDetail(TypedDict):
    """One agent over time (`detail`; the view's reads.py `agent`): its calls and their sizes, what is pending, what the
    user typed, its tasks, builds and checks, ag's own model calls for it, what all its calls sent."""
    gatherer: str
    channel: AgentId
    harness: Optional[str]
    reads: List[ReadSizes]
    pending: List[Item]
    typed: List[TypedText]
    after_read: List[Item]
    """what the channel has since its latest call: the next call will carry it"""
    tasks: List[AgentTask]
    builds: List[BuildRun]
    checks: List[TaskCheck]
    rebuilds: int
    llm: Llm
    usage: Usage
    llm_attributed_by_time: int


class ReadItems(TypedDict):
    """The context a call sent (`read`; the view's reads.py `context`), in order; what the harness sent besides its
    messages (`preamble`)."""
    read_id: int
    cut: Any
    at: Optional[Number]
    basis: Any
    real_tokens: Optional[int]
    tokens: int
    preamble: List[Item]
    not_counted: Optional[int]
    items: List[Item]


class KindSize(TypedDict):
    """The items of one kind a read put in its context, and their size."""
    name: str
    tokens: int
    items: int


class GroupSize(TypedDict):
    """The items of one group of kinds a read put in its context, by kind."""
    group: str
    tokens: int
    items: int
    by_name: List[KindSize]


class ReadByKind(TypedDict):
    """What a read put in its context, by kind (`read_by_kind`; the view's reads.py `read`)."""
    read_id: int
    cut: Any
    at: Optional[Number]
    real_tokens: Optional[int]
    groups: List[GroupSize]


class HistoryItem(TypedDict):
    """An event of an agent's own history (the view's reads.py `history`): its type (`name`), size, time and text
    (`clipped`: how much more there is); after its newest, what is pending, as a context lists it."""
    row_id: Optional[int]
    name: str
    tokens: int
    at: Optional[Number]
    clipped: int
    text: str
    position: NotRequired[Optional[int]]
    group: NotRequired[str]
    made_id: NotRequired[Optional[int]]


class AgentHistory(TypedDict):
    """An agent's own events from a row (`agent_history`); `more` counts the rest."""
    first_row: int
    last_row: Optional[int]
    items: List[HistoryItem]
    more: int


class EventInParts(TypedDict):
    """One event in parts, as the transcript shows it (`event_parts`; the view's parts.py `event_parts`)."""
    row_id: int
    type: str
    parts: List[Part]


class TranscriptItem(TypedDict):
    """An event of the transcript: stored (its row), or pending (none)."""
    row_id: Optional[int]
    type: str
    at: Optional[Number]
    parts: List[Part]


class Transcript(TypedDict):
    """An agent's transcript (`transcript`): its events, oldest first; whether it has earlier ones, and whether these
    reach its newest."""
    items: List[TranscriptItem]
    earlier: bool
    newest: bool


class StoredEvent(TypedDict):
    """An event as stored (`stored_events`): its row, agent, type, time as stored (ISO text), size, text and payload,
    parsed."""
    row_id: int
    channel: Optional[str]
    type: str
    at: Optional[str]
    tokens: Optional[int]
    text: Optional[str]
    payload: Json


class GroupEvent(TypedDict):
    """An event of a group, light (the view's group.py `events`): its row, agent, type, size, time and a preview of its
    words."""
    row_id: int
    channel: Optional[str]
    type: str
    tokens: int
    at: Optional[Number]
    text: str


class GroupEvents(TypedDict):
    """A group's events after a row (`group_events`), and whether more came past the limit."""
    events: List[GroupEvent]
    more: bool


class FoundEvent(TypedDict):
    """An event whose words hold a query (the view's group.py `find`): its row, its words around the first match, and
    whether they go on before and after."""
    row_id: int
    text: str
    before: bool
    after: bool


class Found(TypedDict):
    """The events whose words hold a query (`find`), and whether there were more."""
    hits: List[FoundEvent]
    more: bool


class GroupTask(TypedDict):
    """A task ag made of an agent's history (the view's tasks.py), from its first row."""
    channel: str
    index: int
    name: str
    description: Optional[str]
    first_row: int
    last_row: int
    tokens: Optional[int]


class BuildState(TypedDict):
    """How an agent's latest build of its own history stands, and the user messages since."""
    since: int
    build_id: NotRequired[Optional[int]]
    status: NotRequired[Optional[str]]
    started: NotRequired[Optional[Number]]
    finished: NotRequired[Optional[Number]]
    error: NotRequired[Optional[str]]
    reason: NotRequired[Optional[str]]


class GroupTasks(TypedDict):
    """Each agent's tasks (`tasks`), oldest first, and its latest build."""
    tasks: List[GroupTask]
    builds: Dict[str, BuildState]


class PickedEvent(TypedDict):
    """An event picked whole (the view's group.py `picked`), in parts."""
    row_id: int
    channel: Optional[str]
    type: str
    tokens: int
    at: Optional[Number]
    parts: List[Part]


class PickedAgent(TypedDict):
    """An agent of the events picked: its working directory, and the rows of all its user messages."""
    cwd: Optional[str]
    user_messages: List[int]


class Picked(TypedDict):
    """The events a request picks, whole, in parts (`picked_events`), with their agents."""
    rows: List[Tuple[int, int]]
    events: List[PickedEvent]
    agents: Dict[str, PickedAgent]


class GroupNamed(TypedDict):
    """A group made (`make_group`): its name, and its title -- what the reader called it."""
    group: str
    title: str


Moved = TypedDict("Moved", {"actors": List[AgentId], "apps": List[str], "joined": Dict[str, str], "from": str, "to": str
                            })
Moved.__doc__ = (
    "A move of agents between groups done (`move`): the agents moved, the app instances that went with them, those "
    "closed for the other group's own one of their app ({id: its id}), from where, to where."
)


Regrouped = TypedDict("Regrouped", {"group": str, "actors": List[AgentId], "apps": List[str],
                                    "joined": NotRequired[Dict[str, str]], "from": str})
Regrouped.__doc__ = (
    "A group's agents gone into another (`merge_groups`), some made a group of their own, or one on its own "
    "(`split_group`): the group they are in now, the agents, the app instances that went with them, those closed for "
    "the group's own one of their app (not for one on its own), and the group they left."
)


class AppJoins(TypedDict):
    """The other group's own instance of an app, which one moving is closed for."""
    id: str
    title: str


class AppPlanned(TypedDict):
    """An app instance a move or merge would take along: its id, app and title; and the other group's own one it would
    be closed for."""
    id: str
    app: str
    title: str
    joins: NotRequired[AppJoins]


MovePlan = TypedDict("MovePlan", {"actors": List[AgentId], "from": str, "to": str, "before": Dict[str, int],
                                  "after": Dict[str, int], "apps": List[AppPlanned]})
MovePlan.__doc__ = (
    "What `move` would do, nothing done (`move_plan`): the agents, from where, to where, each group's agents before and"
    " after, the app instances it takes."
)


MergePlan = TypedDict("MergePlan", {"from": str, "to": str, "actors": int, "before": Dict[str, int],
                                    "apps": List[AppPlanned]})
MergePlan.__doc__ = (
    "What `merge_groups` would do, nothing done (`merge_plan`): from where, to where, how many agents move, each "
    "group's agents before, the app instances it takes."
)


class LlmSettings(TypedDict):
    """The model ag's policies call, as config.toml says it."""
    model: str
    api_base: str
    key_env: str


class PoliciesSettings(TypedDict):
    """The policies there are, and the one a new group gets."""
    default: str
    available: List[str]


class PollersSettings(TypedDict):
    """The pollers there are, and those a new group gets."""
    default: List[str]
    available: List[str]


class CliSettings(TypedDict):
    """ag's [cli]: the group it runs in, and each harness's entry (its plain values)."""
    gatherer: str
    harnesses: Dict[str, Dict[str, Any]]


class Config(TypedDict):
    """config.toml as the page shows it (`config`, and what `set_defaults` and `save_config` leave): its path, text and
    `version`, and what it says -- `error`, why it does not parse; `exists` false before ag first ran here; the model
    variables set in the agent layer's environment."""
    path: str
    exists: bool
    text: str
    version: str
    error: str
    env: Dict[str, str]
    llm: LlmSettings
    policies: PoliciesSettings
    pollers: PollersSettings
    cli: CliSettings


class ModelListed(TypedDict):
    """A model a harness lists: its id, name and words."""
    slug: str
    name: str
    description: str


class Models(TypedDict):
    """A harness's models, as it lists them (`models`), and the one it takes by default."""
    models: List[ModelListed]
    default: Optional[str]


class StartOptions(TypedDict):
    """What a new agent can start with here (`start_options`): the permission modes, whether it can run in a terminal,
    the harnesses it can run on."""
    permission_modes: List[str]
    terminals: bool
    harnesses: List[str]


class JobNow(TypedDict):
    """A `complete` job (`job`; the model's Job): what it was given, and once it is over, its answer."""
    id: str
    group: str
    purpose: str
    agent: Optional[str]
    prompt_tokens: int
    running: bool
    model: str
    output: str
    error: str
    """why there is none ("stopped": its process stopped)"""
    finished: Optional[Number]


class SaveFile(TypedDict):
    """A file a save writes: its path, what is done (create, append, replace), the text it gets."""
    path: str
    action: str
    text: str


class Saving(TypedDict):
    """What `save_for_harness` does, or would: planned (no `version`) -- its files, where, what may keep it from being
    read, the harness's folder, its harness and the plan's version -- or, written, the files saved and where."""
    files: NotRequired[List[SaveFile]]
    saved: NotRequired[List[str]]
    where: str
    note: NotRequired[str]
    home: NotRequired[Optional[str]]
    harness: NotRequired[str]
    version: NotRequired[str]


class Writer(TypedDict):
    """An agent that changed a file lately (`writers`; galaxia/utils/files/who.py's): its group, id, when, how (created,
    modified, deleted) -- its latest change of the file."""
    gatherer: str
    channel: AgentId
    at: Number
    how: str


class AppShown(TypedDict):
    """The app an agent is the own agent of, as `ag actors` names it."""
    name: str
    label: str


class ActorShown(TypedDict):
    """An agent as `ag actors` shows it (coordination's reach.py `shown`): its id, name, status, harness, directory,
    what it was asked, its recap, when last active, whether it is the asker, a coordinator agent; where its group's
    saved ones are read, whether it is saved and its folder (the platform's to fill); an app's own agent's app (and, its
    older form, `<app>: true`); the group it is in; and as some answers add: a change of a file's (`who`), what it said
    and was asked in its latest turn (`show`), its row's id and group (`reach`, `find`). (And any other key, a boolean:
    its older form.)"""
    saved: NotRequired[bool]
    folder: NotRequired[Any]
    id: AgentId
    channel: AgentId
    name: NotRequired[Optional[str]]
    status: NotRequired[str]
    harness: NotRequired[Optional[str]]
    cwd: NotRequired[Optional[str]]
    asked: NotRequired[Optional[str]]
    recap: NotRequired[Optional[str]]
    last: NotRequired[Optional[Number]]
    you: NotRequired[bool]
    gatherer_agent: NotRequired[bool]
    app: NotRequired[AppShown]
    over: NotRequired[Any]
    group: NotRequired[Optional[str]]
    other: NotRequired[bool]
    how: NotRequired[str]
    at: NotRequired[Number]
    said: NotRequired[Optional[str]]
    turns: NotRequired[Any]
    now: NotRequired[Any]
    changed: NotRequired[List[Any]]
    started_as: NotRequired[Optional[str]]
    coordinator: NotRequired[bool]


class WatchShown(TypedDict):
    """A watch an agent keeps (`ag actors watches`): its number, note, when made, whom it watches."""
    watch: int
    note: Optional[str]
    created: Optional[Number]
    target: ActorShown


class AppStarter(TypedDict):
    """An app that starts an agent of its own (`ag actors apps`)."""
    name: str
    label: str
    about: Optional[str]


class SentTo(TypedDict):
    """How a message sent was taken: the agent's runtime status, and whether a terminal runs it."""
    status: str
    terminal: bool


class ActorsAnswer(TypedDict):
    """What `ag actors <op>` answers (`actors_op`), its fields by op: list -- gatherer, you, node, actors, over, closed;
    coordinators -- you, node, over, under; show and find -- the agent shown; who -- path, actors; send -- sent, to,
    session; new -- started, actor, an app's agent's app (and its older form, `<app>:` what the app made); apps -- apps;
    when -- watch, target, note; watches -- watches; unwatch -- dropped; reach -- gatherer, you, coordinator, label,
    agents, over (their ids). (And any other key, a object: its older form.)"""
    gatherer: NotRequired[str]
    you: NotRequired[Any]
    node: NotRequired[Optional[str]]
    actors: NotRequired[List[ActorShown]]
    over: NotRequired[List[Any]]
    closed: NotRequired[int]
    under: NotRequired[List[ActorShown]]
    path: NotRequired[str]
    sent: NotRequired[bool]
    to: NotRequired[ActorShown]
    session: NotRequired[SentTo]
    started: NotRequired[bool]
    actor: NotRequired[ActorShown]
    app: NotRequired[Dict[str, Any]]
    apps: NotRequired[List[AppStarter]]
    watch: NotRequired[int]
    target: NotRequired[ActorShown]
    note: NotRequired[Optional[str]]
    watches: NotRequired[List[WatchShown]]
    dropped: NotRequired[Any]
    coordinator: NotRequired[bool]
    label: NotRequired[Optional[str]]
    agents: NotRequired[List[ActorShown]]


class Snapshot(TypedDict):
    """The agents' part of a page that stands alone (`snapshot`; the view's home.py `snapshot`): the home, every agent
    over time, and its last read's contents -- by kind, and item by item -- each by its group and id (or read's id)
    joined by a NUL."""
    home: HomeRead
    agents: Dict[str, Union[AgentDetail, Failed]]
    reads: Dict[str, Union[ReadByKind, Failed]]
    contexts: Dict[str, Union[ReadItems, Failed]]


@dataclass
class AppEvent(Base):
    """An event of the app host's records, or an app's own (`app_events`): Event's fields, its time as the log stored it
    (ISO text) -- what the app host hands its apps -- and nothing read of it (no parts, cuts nor reading)."""
    row: int
    type: str
    at: Optional[str]
    """when it was stored, as the log keeps it: ISO text"""
    agent: Optional[AgentId]
    text: Optional[str]
    payload: Json = None
    properties: Dict[str, Json] = field(default_factory=new_dict)
    """kept beside it by ag: its channel, an app's own, ..."""
    parts: List[Part] = field(default_factory=new_list)
    """a conversation's event as its harness's rules read it (the view's parts.py `parts`): each {kind: text, thinking,
    call, result or note, ...}; none for a record, or where not read (`app_events`)"""
    cut: List[Cut] = field(default_factory=new_list)
    """where `events` cut its bodies to a preview: fetched whole by `event_body`"""
    reading: Reading = field(default_factory=new_dict)
    """what the agent layer reads of a record beside its payload, asked for with `events`' `cwd`: a file touch's {ags,
    changed, trees} (readings.py's touch_reading); {} for none"""


#: what a change of groups did, told with the application's `groups_changed`: one of these, each naming itself by its
#: tag
GroupChange = Union[GroupMade, AgentsMoved, GroupMerged]


#: Where a schema is made of the dict records (Pydantic's: the platform's, which describes its routes'
#: answers with them), each field described by the docstring under it, and a key a record does not name kept
#: (what is added to an answer on its way: the platform's own)
PYDANTIC = {"use_attribute_docstrings": True, "extra": "allow"}
for _record in (Shown, StoppedNow, TurnStop, FailingNow, AskOption, AskQuestion, TaskRunning, TakenBackNow, SentShown,
                ToolCall, PartSaid, Spawned, Part, Reading, Name, Recap, Holder, AnswerShown, AnswerNow, StateWords,
                SessionRow, AgentRecord, AppRecord, GroupRecord, HookServer, PlanChoice, PlanChange, AskSays,
                StoppedSays, ReplyBlock, SaveKind, HarnessInfo, HomeRead, Failed, Item, ReadSizes, TypedText, AgentTask,
                BuildRun, TaskCheck, LlmRow, LlmTotal, LlmCall, Llm, UsageEntry, Usage, AgentDetail, ReadItems,
                KindSize, GroupSize, ReadByKind, HistoryItem, AgentHistory, EventInParts, TranscriptItem, Transcript,
                StoredEvent, GroupEvent, GroupEvents, FoundEvent, Found, GroupTask, BuildState, GroupTasks, PickedEvent,
                PickedAgent, Picked, GroupNamed, AppJoins, AppPlanned, LlmSettings, PoliciesSettings, PollersSettings,
                CliSettings, Config, ModelListed, Models, StartOptions, JobNow, SaveFile, Saving, Writer, AppShown,
                ActorShown, WatchShown, AppStarter, SentTo, ActorsAnswer, Snapshot):
    _record.__pydantic_config__ = PYDANTIC  # type: ignore[attr-defined]
for _record in (AskView, Moved, Regrouped, MovePlan, MergePlan):
    _record.__pydantic_config__ = {"extra": "allow"}  # type: ignore[attr-defined]
