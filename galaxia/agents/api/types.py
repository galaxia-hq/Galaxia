"""AgentAPI's wire records that are JSON objects read as they are -- the data's dict records: GENERATED from
data/agent_api.json by `python -m galaxia.agents.api.generate`, not edited by hand (`--check`, and
tests/test_agent_api.py, fail when it is stale). Each a TypedDict: a dict at run time, as the call answers it, its keys
the record's fields in the order the answer gives them, those that may be left out NotRequired (never None, unless
their type is Optional); a field named by a word Python keeps (`from`, `async`, `in`) makes its record by
TypedDict's call. typing_extensions' TypedDict where it is installed (Pydantic's, which describes them for the platform's
schema on Python 3.11), else the standard library's."""

from typing import Any, Dict, List, Optional, Tuple, Union

try:
    from typing_extensions import NotRequired, TypedDict
except ImportError:                                  # (the agent layer alone: the standard library's)
    from typing import NotRequired, TypedDict

from galaxia.agents.model.types import AgentId, StatusCode


#: A JSON number as the answer gave it, whole or not (json.dumps writes each as it is: 0 is not 0.0)
Number = Union[int, float]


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


class StoppedNow(TypedDict):
    """How a turn stopped short (the view's status.py `with_state`): interrupted (Esc), on an error it gave up on --
    when, its words, its HTTP status -- or cut off at a time alone."""
    kind: str
    """interrupted, error"""
    at: Optional[Number]
    text: NotRequired[Optional[str]]
    status: NotRequired[Any]
    """the error's HTTP status, or its harness's word for it"""


class FailingNow(TypedDict):
    """Its model calls failing, retried (the reducer's `trouble`): since when, how often, the latest's error, whether it
    is retried."""
    at: Number
    first: Number
    attempts: int
    status: Any
    error: Optional[str]
    retrying: bool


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


class TurnStop(TypedDict):
    """How its harness's record says the turn stopped, where that ended it (the reducer's `stop`): how, when, its error
    and HTTP status."""
    how: str
    at: Optional[Number]
    error: Optional[str]
    status: Any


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


class SentShown(TypedDict):
    """A message sent from Chat, as the runtime keeps it until its harness has it: its send's id, words, when."""
    cid: Optional[str]
    text: str
    at: Number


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


class Reading(TypedDict):
    """What the agent layer reads of a record beside its payload, asked for with `events`' `cwd`: a file touch's (the
    view's calls.py `touch_reading`) -- whether the file is in ag's home (ag's own write), git's changes of the same
    kind to it in other calls ([when, in this session]), the work trees git made it is in ([root, when, by this call,
    the session's own]); {} for none."""
    ags: NotRequired[bool]
    changed: NotRequired[List[List[Any]]]
    trees: NotRequired[List[List[Any]]]


class Snapshot(TypedDict):
    """The agents' part of a page that stands alone (`snapshot`; the view's home.py `snapshot`): the home, every agent
    over time, and its last read's contents -- by kind, and item by item -- each by its group and id (or read's id)
    joined by a NUL."""
    home: HomeRead
    agents: Dict[str, Union[AgentDetail, Failed]]
    reads: Dict[str, Union[ReadByKind, Failed]]
    contexts: Dict[str, Union[ReadItems, Failed]]


#: Where a schema is made of them (Pydantic's: the platform's, which describes its routes' answers with them),
#: each field described by the docstring under it, and a key a record does not name kept (what is added to an
#: answer on its way: the platform's own)
PYDANTIC = {"use_attribute_docstrings": True, "extra": "allow"}
for _record in (Name, Recap, Holder, AskOption, AskQuestion, AnswerShown, AnswerNow, StoppedNow, FailingNow,
                TaskRunning, TakenBackNow, TurnStop, StateWords, Shown, SentShown, SessionRow, AgentRecord, AppRecord,
                GroupRecord, HookServer, PlanChoice, PlanChange, AskSays, StoppedSays, ReplyBlock, SaveKind,
                HarnessInfo, HomeRead, Failed, Item, ReadSizes, TypedText, AgentTask, BuildRun, TaskCheck, LlmRow,
                LlmTotal, LlmCall, Llm, UsageEntry, Usage, AgentDetail, ReadItems, KindSize, GroupSize, ReadByKind,
                HistoryItem, AgentHistory, ToolCall, PartSaid, Spawned, Part, EventInParts, TranscriptItem, Transcript,
                StoredEvent, GroupEvent, GroupEvents, FoundEvent, Found, GroupTask, BuildState, GroupTasks, PickedEvent,
                PickedAgent, Picked, GroupNamed, AppJoins, AppPlanned, LlmSettings, PoliciesSettings, PollersSettings,
                CliSettings, Config, ModelListed, Models, StartOptions, JobNow, SaveFile, Saving, Writer, AppShown,
                ActorShown, WatchShown, AppStarter, SentTo, ActorsAnswer, Reading, Snapshot):
    _record.__pydantic_config__ = PYDANTIC  # type: ignore[attr-defined]
for _record in (AskView, Moved, Regrouped, MovePlan, MergePlan):
    _record.__pydantic_config__ = {"extra": "allow"}  # type: ignore[attr-defined]
