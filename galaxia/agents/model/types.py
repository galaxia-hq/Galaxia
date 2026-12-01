"""What AgentAPI's calls take and answer (DESIGN.md, "AgentAPI"): plain dataclasses that turn into JSON and back, so
the same values go over the agent layer's socket once it runs as its own process -- the WIRE types (DESIGN.md, "Step
20c": the model's domain types are its other modules; these are named here too, as AgentAPI's: agent.py's AgentId,
COORDINATOR, Driver; state.py's StatusCode, Ask, Failing, BackgroundTask, ContextSize; scope.py's
Scope, Covering; plain.py's Base, plain, typed).

    ActorState     what one agent is doing now, and the version it was at
    AgentSummary   an agent as a list shows it
    Harness        a harness an agent can run on here
    StartSpec      how to start an agent, with its Contributions
    Change         one change in the `changes` feed
    Event          one event of ag's log; Cut, where `events` cut one of its bodies; AppEvent, one of the app host's or
                   an app's (`app_events`), its time as stored
    EventPage      a page of an agent's events, from a cursor; Withdrawn, Read: what ag keeps beside them
    AgentNow       what is the agent's now and not an event, as the home lists it; AgentTerminal, what its terminal
                   shows
    Started, Sent, Renamed, ModelSet   what `start`, `send`, `rename` and `set_model` answer; every other command
                                       answers the version (an int)
    Ring           one change the agent layer rang, in the `rings` feed: what group or agent changed, at which version

Every call's arguments and answer go as JSON by the types they are declared with (`plain`, and back, `typed`):
dataclasses as objects, enums as their values, tuples as lists, bytes as base64 text (a terminal's output, an image).
A dataclass that is one of several a value may be (a Union of them: the application's GroupChange) names itself with
its class's TAG, as the object's "tag", which `typed` picks the class by.

Standard library only: the application layer imports these, and so does whatever talks to the socket.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .agent import AgentId, Driver
from .agent import ACTOR_VAR as ACTOR_VAR, COORDINATOR as COORDINATOR  # AgentAPI's, named here
from .agent import PLATFORM_VAR as PLATFORM_VAR
from .plain import Base, new_dict, new_list
from .plain import PLAIN_TYPES as PLAIN_TYPES, plain as plain, typed as typed
from .scope import Covering as Covering, Scope as Scope
from .state import Ask, BackgroundTask, ContextSize, Failing, StatusCode
from .state import AskKind as AskKind, Option as Option

Version = int      # a point in the `changes` feed; every command answers the one its effect appears at

@dataclass
class ActorState(Base):
    agent: AgentId
    v: Version
    status: StatusCode
    asking: Optional[Ask] = None
    failing: Optional[Failing] = None
    stopped: Optional[str] = None
    queued: List[str] = field(default_factory=new_list)          # messages waiting for its turn to end
    background: List[BackgroundTask] = field(default_factory=new_list)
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
    background: List[Dict[str, Any]] = field(default_factory=new_list)
    taken_back: Optional[Dict[str, Any]] = None   # the message Esc took back into its harness's box: {text, at, since}
    queued: List[str] = field(default_factory=new_list)          # the runtime's queue for its terminal
    sent: List[Dict[str, Any]] = field(default_factory=new_list)  # the messages sent from Chat, as the runtime had each
    ended: float = 0.0                         # when the runtime's process for it last ended (0: never)
    terminal: AgentTerminal = field(default_factory=AgentTerminal)
    harness: Optional[str] = None              # the harness it runs on, as its calls named it (None: none named)
    esc_takes_back: bool = False               # its harness puts a message Esc stopped before any answer back in its box
    queue_ends_with_process: bool = False      # the messages its harness holds for its turn's end go with its process

    @classmethod
    def from_record(cls, group: str, record: Dict[str, Any]) -> "AgentNow":
        """The agent's record as the home lists it (view/home.py's: its `status` and the rest, its `state` -- the state's
        own words -- and its `session`, the runtime's row) as an AgentNow: what the agent layer answers of it and what
        the application makes of the home it reads, the same. (The wire's: the platform makes one of a home's record
        too, until step 20c's phase 5 types the home.)"""
        state: Dict[str, Any] = record.get("state") or {}
        s: Dict[str, Any] = record.get("session") or {}
        queued: List[Any] = s.get("queued") or []
        status = str(record.get("status") or "idle")
        return cls(agent=str(record["channel"]), group=group, status=status,
                   code=StatusCode(state.get("code") or _CODES.get(status, "idle")),
                   turn_over=bool(record.get("turn_over", True)), running=bool(record.get("running")),
                   stopped=record.get("stopped"), cut_off=state.get("cut_off"), cut=state.get("cut"),
                   stop=state.get("stop"), failing=record.get("failing"), asking=record.get("asking"),
                   background=list(record.get("background") or []), taken_back=record.get("taken_back"),
                   queued=[str(q) for q in queued], sent=list(s.get("sent") or []),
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
    args: Dict[str, Any] = field(default_factory=new_dict)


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
    group: str
    cwd: str
    harness: str                               # "": the default one (Harness's `default`)
    model: Optional[str] = None
    name: Optional[str] = None
    permission_mode: str = "auto"
    driver: Driver = Driver.TERMINAL
    message: Optional[str] = None
    role: Optional[str] = None                 # COORDINATOR (its scope then the application's to set: `set_scope`);
    #                                            an app's own agent is no role: the platform's to record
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
    kind: str                                  # "agent", "group", "job"
    id: str
    set: Dict[str, Any] = field(default_factory=new_dict)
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
    properties: Dict[str, Any] = field(default_factory=new_dict)   # kept beside it by ag: its channel, an app's own, ...
    parts: List[Dict[str, Any]] = field(default_factory=new_list)  # a conversation's event as its harness's rules read it
    cut: List[Cut] = field(default_factory=new_list)               # where `events` cut its bodies to a preview
    reading: Dict[str, Any] = field(default_factory=new_dict)      # a record's, read with `events`' cwd: a file touch's


@dataclass
class AppEvent(Base):
    """An event of the app host's records, or an app's own (`app_events`): Event's fields, its time as the log stored
    it (ISO text, `inserted_at`) -- what the app host hands its apps -- and nothing read of it (no parts, cuts nor
    reading)."""
    row: int
    type: str
    at: Optional[str]
    agent: Optional[AgentId]
    text: Optional[str]
    payload: Any = None
    properties: Dict[str, Any] = field(default_factory=new_dict)
    parts: List[Dict[str, Any]] = field(default_factory=new_list)
    cut: List[Cut] = field(default_factory=new_list)
    reading: Dict[str, Any] = field(default_factory=new_dict)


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
    """A page of an agent's events (`events`; galaxia/agents/view/events.py): from row `first` on, oldest first; `next` the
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

