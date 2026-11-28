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
    Event          one event of ag's log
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
class Event(Base):
    row: int
    type: str
    at: Optional[float]
    agent: Optional[AgentId]
    text: Optional[str]
    payload: Any = None
    properties: Dict[str, Any] = field(default_factory=dict)   # kept beside it by ag: its channel, an app's own, ...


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


def _typed(kind, value):
    """`value`, as JSON gave it, made `kind` again."""
    if value is None:
        return None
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
        return {k: _typed(args[1], v) for k, v in value.items()} if len(args) == 2 else dict(value)
    if kind is bytes:
        return base64.b64decode(value)
    if isinstance(kind, type) and issubclass(kind, enum.Enum):
        return kind(value)
    if isinstance(kind, type) and dataclasses.is_dataclass(kind):
        hints = typing.get_type_hints(kind)
        names = {f.name for f in dataclasses.fields(kind)}
        return kind(**{k: _typed(hints[k], v) for k, v in value.items() if k in names})
    return value


plain = _plain          # a value as JSON takes it, by what it is
typed = _typed          # a value JSON gave, made the type it is declared as again
