"""What AgentAPI's calls take and answer (DESIGN.md, "AgentAPI"): plain dataclasses that turn into JSON and back, so
the same values go over the agent layer's socket once it runs as its own process.

    StatusCode     what an agent is doing, as the agent layer knows it
    Ask            what an agent is waiting on the person for: a question, a plan, a permission, a menu
    Turn           one turn of an agent's conversation
    ActorState     what one agent is doing now, and the version it was at
    AgentSummary   an agent as a list shows it
    Harness        a harness an agent can run on here
    StartSpec      how to start an agent, with its Contributions
    Change         one change in the `changes` feed
    Event          one event of ag's log; Cut, where `events` cut one of its bodies
    EventPage      a page of an agent's events, from a cursor; Withdrawn, Read: what ag keeps beside them
    AgentNow       what is the agent's now and not an event, as the home lists it; AgentTerminal, what its terminal
                   shows
    EventTypeSpec  an event type `insert` declares to ag before its events, with its PropertySpecs
    Node           one node of the organization tree
    Started, Sent, Renamed, ModelSet   what `start`, `send`, `rename` and `set_model` answer; every other command
                                       answers the version (an int)
    Ring           one change the agent layer rang, in the `rings` feed: what group or agent changed, at which version

Every call's arguments and answer go as JSON by the types they are declared with (`plain`, and back, `typed`):
dataclasses as objects, enums as their values, tuples as lists, bytes as base64 text (a terminal's output, an image).
A dataclass that is one of several a value may be (a Union of them: the application's GroupChange) names itself with
its class's TAG, as the object's "tag", which `typed` picks the class by.

Standard library only: the application layer imports these, and so does whatever talks to the socket.
"""

import base64
import collections.abc
import dataclasses
import enum
import functools
import typing
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

AgentId = str      # an agent's id: the session id its harness keeps it under (ag's channel)
Version = int      # a point in the `changes` feed; every command answers the one its effect appears at

COORDINATOR = "coordinator"      # the role of a coordinator agent (StartSpec's `role`, AgentSummary's)


class StatusCode(str, enum.Enum):
    """What an agent is doing. Only what the agent layer knows: whether the person has seen a finished turn (Finished)
    or kept the agent for later (Saved) is the application layer's to add."""
    STARTING = "starting"        # its process is starting, or its first message is on its way
    RUNNING = "running"          # in a turn
    BACKGROUND = "background"    # its turn is over, but tasks it started still run
    ASKING = "asking"            # waiting on the person: a question, a plan, a permission, a menu
    IDLE = "idle"                # its turn is over
    STOPPED = "stopped"          # its turn was cut off: Esc, or its process ended in the middle of it
    FAILED = "failed"            # it could not start, or its process is gone
    ERROR = "error"              # its model calls fail
    CLOSED = "closed"            # closed: no process, and none wanted


class AskKind(str, enum.Enum):
    QUESTION = "question"
    PLAN = "plan"
    PERMISSION = "permission"
    MENU = "menu"                # a menu its terminal shows as it starts


class NodeKind(str, enum.Enum):
    """The organization tree: everything, then folders of groups, then groups, then folders in a group, then agents."""
    ALL = "all"
    GROUPS = "groups"            # a folder of groups
    GROUP = "group"
    FOLDER = "folder"            # a folder in a group
    AGENT = "agent"


class Driver(str, enum.Enum):
    TERMINAL = "terminal"        # the harness in a pty, its own screen
    HEADLESS = "headless"        # the harness's programmatic mode


class Base:
    """Turned into JSON-ready values (`to_dict`) and back (`from_dict`), nested dataclasses and enums included."""

    def to_dict(self) -> Dict[str, Any]:
        return _plain(self)

    @classmethod
    def from_dict(cls, value: Dict[str, Any]):
        return _typed(cls, value)


@dataclass
class Option(Base):
    id: str
    label: str


@dataclass
class Ask(Base):
    id: str
    kind: AskKind
    text: str
    options: List[Option] = field(default_factory=list)


@dataclass
class Turn(Base):
    n: int
    began: float
    ended: Optional[float] = None
    message: str = ""                          # the words that began it
    rows: Tuple[int, int] = (0, 0)             # its first and last rows in ag's log
    calls: int = 0                             # its model calls
    stopped: Optional[str] = None              # how it was cut off: "esc", "closed", ...


@dataclass
class Failing(Base):
    error: str
    retry_at: Optional[float] = None


@dataclass
class Task(Base):
    id: str
    text: str


@dataclass
class ContextSize(Base):
    tokens: int = 0
    limit: Optional[int] = None


@dataclass
class ActorState(Base):
    agent: AgentId
    v: Version
    status: StatusCode
    turn: Optional[Turn] = None
    asking: Optional[Ask] = None
    failing: Optional[Failing] = None
    stopped: Optional[str] = None
    queued: List[str] = field(default_factory=list)          # messages waiting for its turn to end
    background: List[Task] = field(default_factory=list)
    context: ContextSize = field(default_factory=ContextSize)
    recap: Optional[str] = None


@dataclass
class AgentSummary(Base):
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


@dataclass
class AgentTerminal(Base):
    """What the terminal the platform runs for an agent shows (AgentNow's): whether it has one open, the dialog its
    screen shows that no hook reported (its driver's, as seen: title, question, lines, options, cursor, menu, since),
    what its message box shows since a key that stops a turn was typed (harness_kit's Box: "empty", "holds"; None: not
    known, or no such key the last typed), and when that key, and any key, were last typed there."""
    open: bool = False
    shown: Optional[Dict[str, Any]] = None
    box: Optional[str] = None
    stopped_at: Optional[float] = None
    typed: Optional[float] = None


#: The state's own code of a status in the page's words, for a record from before records carried it (AgentNow's).
_CODES = {"running": "running", "background": "background", "asking": "asking", "idle": "idle", "error": "error",
          "closed": "closed"}


@dataclass
class AgentNow(Base):
    """What is the agent's now and not an event, as the home lists it (`agent_now`; `from_record` of the home's record):
    its status in the page's words and its state's own code, how its turn stopped or was cut off, what it waits on the
    person for, its tasks that run, what Esc took back -- the reducer's, read with the runtime's row and what is seen of
    its process and terminal (step.py's `as_read`), the one the Sidebar shows -- and the runtime's: its queue for the
    agent's terminal, the sends from Chat as each came, when its process ended, and what its terminal shows."""
    agent: AgentId
    group: str
    status: str                                # the page's word: running, background, asking, idle, error, closed
    code: StatusCode                           # the state's own
    turn_over: bool = True
    running: bool = False                      # at work, or a build running for it
    stopped: Optional[Dict[str, Any]] = None   # how its turn stopped short: {kind (interrupted, error), at, text,
    #                                            status}
    cut_off: Optional[str] = None              # how its turn was cut off: "esc", "closed" (the state's `stopped`)
    cut: Optional[float] = None                # when its newest call was hung up on (Esc), as its turn ran
    stop: Optional[Dict[str, Any]] = None      # how its harness's record says the turn stopped, where that ended it
    failing: Optional[Dict[str, Any]] = None
    asking: Optional[Dict[str, Any]] = None
    background: List[Dict[str, Any]] = field(default_factory=list)
    taken_back: Optional[Dict[str, Any]] = None   # the message Esc took back into its harness's box: {text, at, since}
    queued: List[str] = field(default_factory=list)          # the runtime's queue for its terminal
    sent: List[Dict[str, Any]] = field(default_factory=list)  # the messages sent from Chat, as the runtime had each
    ended: float = 0.0                         # when the runtime's process for it last ended (0: never)
    terminal: AgentTerminal = field(default_factory=AgentTerminal)
    harness: Optional[str] = None              # the harness it runs on, as its calls named it (None: none named)
    esc_takes_back: bool = False               # its harness puts a message Esc stopped before any answer back in its box
    queue_ends_with_process: bool = False      # the messages its harness holds for its turn's end go with its process

    @classmethod
    def from_record(cls, group: str, record: Dict[str, Any]) -> "AgentNow":
        """The agent's record as the home lists it (data.py's: its `status` and the rest, its `state` -- the state's
        own words -- and its `session`, the runtime's row) as an AgentNow: what the agent layer answers of it and what
        the application makes of the home it reads, the same."""
        state, s = record.get("state") or {}, record.get("session") or {}
        status = str(record.get("status") or "idle")
        return cls(agent=str(record["channel"]), group=group, status=status,
                   code=StatusCode(state.get("code") or _CODES.get(status, "idle")),
                   turn_over=bool(record.get("turn_over", True)), running=bool(record.get("running")),
                   stopped=record.get("stopped"), cut_off=state.get("cut_off"), cut=state.get("cut"),
                   stop=state.get("stop"), failing=record.get("failing"), asking=record.get("asking"),
                   background=list(record.get("background") or []), taken_back=record.get("taken_back"),
                   queued=[str(q) for q in s.get("queued") or []], sent=list(s.get("sent") or []),
                   ended=float(s.get("ended") or 0.0),
                   terminal=AgentTerminal(open=bool(s.get("terminal")), shown=s.get("shown"), box=s.get("box"),
                                          stopped_at=s.get("stopped_at"), typed=s.get("typed")),
                   harness=record.get("harness") or None, esc_takes_back=bool(state.get("takes_back")),
                   queue_ends_with_process=bool(state.get("queue_ends")))


@dataclass
class Harness(Base):
    """A harness an agent can run on here (`harnesses`): one the home can start -- ag's config.toml has an entry for it
    whose command is on the PATH."""
    name: str                                  # what StartSpec's `harness` names it
    label: str                                 # what the user calls it
    default: bool = False                      # the one an agent starts on when its StartSpec names none ("")
    terminal: bool = True                      # it runs in a terminal here, its own screen
    headless: bool = False                     # it has a headless mode (Driver.HEADLESS)


@dataclass
class ToolServer(Base):
    name: str
    url: str                                   # an MCP server; the agent layer adds the agent's token to its calls
    instead: str = ""                          # what an agent whose harness takes no MCP server is told instead: how
                                               # to reach the same tools another way (its shell's commands)


@dataclass
class Hook(Base):
    when: str                                  # e.g. "pre_tool_use"; "edit" (contributions.py's EDIT)
    url: str = ""                              # called with what the harness says of it (an edit's: contributions.py)
    command: str = ""                          # or run, what the harness says of it on its stdin (an edit's guard,
                                               # which may refuse the edit)


@dataclass
class PollerSpec(Base):
    name: str
    module: str                                # "package.module:Class", loaded as ag loads its plugins
    args: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Contributions(Base):
    """What the application layer gives the agents it starts: its tools, its hooks, what their instructions say of it,
    and its pollers for ag."""
    tools: List[ToolServer] = field(default_factory=list)
    hooks: List[Hook] = field(default_factory=list)
    instructions: str = ""
    pollers: List[PollerSpec] = field(default_factory=list)


@dataclass
class StartSpec(Base):
    group: str
    cwd: str
    harness: str                               # "": the default one (Harness's `default`)
    model: Optional[str] = None
    name: Optional[str] = None
    permission_mode: str = "auto"
    driver: Driver = Driver.TERMINAL
    message: Optional[str] = None
    role: Optional[str] = None                 # COORDINATOR
    over: Optional[str] = None                 # a coordinator's node of the tree
    alone: bool = False                        # in a group of its own from its start, run under `group`
    contributions: Optional[Contributions] = None


@dataclass
class Started(Base):
    agent: AgentId
    v: Version


@dataclass
class Sent(Base):
    v: Version
    queued: bool                               # waiting for the agent's turn to end


@dataclass
class Renamed(Base):
    v: Version
    name: str                                  # the name as it is kept: one line, its spaces single
    store: Optional[str] = None                # what was done in the harness's own store, in a few words
    error: Optional[str] = None                # why it was not given there
    terminal: bool = False                     # held for its terminal, typed there once its turn is over


@dataclass
class ModelSet(Base):
    v: Version
    said: str = ""                             # what ag says the model now runs on, in its words


@dataclass
class Change(Base):
    v: Version
    kind: str                                  # "agent", "group", "folder", "job"
    id: str
    set: Dict[str, Any] = field(default_factory=dict)
    deleted: bool = False


@dataclass
class Cut(Base):
    """Where `events` cut a body of an event to its preview: its path in the event (keys and indexes: ["parts", 3,
    "text"]), its whole size (a string's characters, a list's items) and how much of it was kept. `event_body` answers
    it whole."""
    path: List[Any]
    size: int
    kept: int


@dataclass
class Event(Base):
    row: int
    type: str
    at: Optional[float]
    agent: Optional[AgentId]
    text: Optional[str]
    payload: Any = None
    properties: Dict[str, Any] = field(default_factory=dict)   # kept beside it by ag: its channel, an app's own, ...
    parts: List[Dict[str, Any]] = field(default_factory=list)  # a conversation's event as its harness's rules read it
    cut: List[Cut] = field(default_factory=list)               # where `events` cut its bodies to a preview
    reading: Dict[str, Any] = field(default_factory=dict)      # a record's, read with `events`' cwd: a file touch's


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
    """A page of an agent's events (`events`; agent_layer/log/events.py): from row `first` on, oldest first; `next` the
    cursor -- every event of the agent from `first` to it is in this page -- and `more` whether more came before the
    page's end (past its limit: read on from `next`); `newest` the database's newest row as it was read, which bounds
    it; `remade` a database with fewer rows than the cursor (made again: read it from its start). With them what
    changes in place, whole: the agent's events withdrawn now; and its model calls after the read cursor asked
    (`reads_next` the cursor on, `reads_more` more past the limit)."""
    events: List[Event]
    first: int
    next: int
    more: bool = False
    newest: int = 0
    remade: bool = False
    withdrawn: List[Withdrawn] = field(default_factory=list)
    reads: List[Read] = field(default_factory=list)
    reads_next: int = 0
    reads_more: bool = False


@dataclass
class PropertySpec(Base):
    """A property an event type's events may carry, as ag's Property says one: its name (letters, digits and _, not
    starting with a digit); whether every event of the type carries it (`required`); whether it is part of what makes
    an event the same event, with its id (`identifies`)."""
    name: str
    required: bool = False
    identifies: bool = False


@dataclass
class EventTypeSpec(Base):
    """An event type as `insert` declares it to ag before its events (an app's own, its manifest's [[events]]; the
    apps' host's records): its name and its properties. The agent layer makes ag's EventType of it."""
    name: str
    properties: List[PropertySpec] = field(default_factory=list)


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
class Node(Base):
    id: str                                    # "all", "groups:<id>", "group:<name>", "folder:<id>", "agent:<id>"
    kind: NodeKind
    name: str
    children: List["Node"] = field(default_factory=list)
    coordinator: Optional[AgentId] = None


#: The values JSON holds as they are, by their exact type: most of what a large answer holds (the home's read).
PLAIN_TYPES = frozenset((str, int, float, bool, type(None)))


def _plain(value):
    kind = type(value)                                     # the commonest first, by their exact type: the same answer
    if kind in PLAIN_TYPES:
        return value
    if kind is dict:
        return {k: _plain(v) for k, v in value.items()}
    if kind is list:
        return [_plain(v) for v in value]
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(value).decode("ascii")
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        made = {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
        tag = getattr(type(value), "TAG", None)            # one of a Union's (module doc)
        return {"tag": tag, **made} if tag else made
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, collections.abc.Mapping):
        return {k: _plain(v) for k, v in value.items()}
    return value


@functools.lru_cache(maxsize=None)
def _record(kind) -> Tuple[Dict[str, Any], frozenset]:
    """A dataclass's fields' types and names, worked out once: a call's answer may hold thousands of its records."""
    return typing.get_type_hints(kind), frozenset(f.name for f in dataclasses.fields(kind))


def _typed(kind, value):
    """`value`, as JSON gave it, made `kind` again."""
    if value is None or kind is Any:
        return value
    origin, args = typing.get_origin(kind), typing.get_args(kind)
    if origin is typing.Union:                                  # Optional[X]; one of several, by its tag
        inner = [a for a in args if a is not type(None)]
        if len(inner) == 1:
            return _typed(inner[0], value)
        tagged = {getattr(a, "TAG", None): a for a in inner if dataclasses.is_dataclass(a)}
        if isinstance(value, dict) and value.get("tag") in tagged:
            return _typed(tagged[value["tag"]], value)
        return value
    if origin in (list, List, collections.abc.Sequence):
        return [_typed(args[0], v) for v in value] if args else list(value)
    if origin in (tuple, Tuple):
        if len(args) == 2 and args[1] is Ellipsis:              # Tuple[X, ...]: any number of X
            return tuple(_typed(args[0], v) for v in value)
        return tuple(_typed(a, v) for a, v in zip(args, value)) if args else tuple(value)
    if origin in (dict, Dict, collections.abc.Mapping):
        if len(args) != 2 or args[1] is Any:
            return dict(value)
        return {k: _typed(args[1], v) for k, v in value.items()}
    if kind is bytes:
        return base64.b64decode(value)
    if isinstance(kind, type) and issubclass(kind, enum.Enum):
        return kind(value)
    if isinstance(kind, type) and dataclasses.is_dataclass(kind):
        hints, names = _record(kind)
        return kind(**{k: _typed(hints[k], v) for k, v in value.items() if k in names})
    return value


plain = _plain          # a value as JSON takes it, by what it is
typed = _typed          # a value JSON gave, made the type it is declared as again
