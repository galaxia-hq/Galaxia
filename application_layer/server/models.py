"""What the routes the page reads return, as Pydantic models: the home (/api/home, and the stream's `home`), one actor
(/api/agent), its transcript, history, files and context, Chat's view of it (the stream's `chat`), the History view's
outline and records, the apps (/api/apps, the Apps page's catalog) and the settings. They describe the JSON for
FastAPI's schema (each route's `response_model`), which generates the page's types (frontend/compositor/src/core/model/schema.gen.ts:
`pnpm gen:types`), and are checked against real answers in the tests (test_platform_app.py: each validates, and gives
back exactly what it was given); the routes do not serialize through them -- they send the JSON json.dumps writes, as
the page has always read it.

A field is written as what it always is: `x: str`, always there; `x: Optional[str]`, always there, perhaps null;
`x: Maybe[str]`, sometimes left out, never null; `x: Maybe[Optional[str]]`, sometimes left out, perhaps null. A route
that can answer {error} instead (its gatherer has no database yet, or nothing stored) says so: `Union[Agent, Failed]`.
A field not named here is kept (`extra="allow"`): the models say what the page reads, not all there is.

What the agent layer answers is not written here: its records are AgentAPI's, generated from its data
(galaxia/agents/protocols/agent_api.py, TypedDicts: NotRequired a field sometimes left out), named here as the routes have named
them (`Agent`, `Session`, `Context`, `History`, `Event`); `Actor` is the agent layer's record with what the platform adds
(its avatar, the node a coordinator agent is over)."""

from typing import Annotated, Any, Dict, List, Literal, Optional, Tuple, TypeVar, Union

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

# What the agent layer answers, its records as AgentAPI describes them (galaxia/agents/protocols/agent_api.json),
# GENERATED (galaxia/agents/protocols/agent_api.py): not copied here -- the home's agents and their sessions, a
# harness's description, an agent over time, its reads, transcript and history, an event in parts (DESIGN.md, "Step
# 20c", phase 5)
from galaxia.agents.protocols import agent_api
from galaxia.agents.protocols.agent_api import (Sender, AgentDetail, AgentHistory, AgentRecord, AskView, EventInParts,
                                                FailingNow, HarnessInfo, HookServer, Item, NotRequired, ReadItems,
                                                SessionRow, Transcript)

#: How a schema is made of AgentAPI's records (their TypedDicts: Pydantic's, which describes the routes' answers with
#: them): each field described by the docstring under it -- a record made by TypedDict's call (a field named `from`)
#: by its own doc -- and a key a record does not name kept (what is added to an answer on its way: the platform's own)
PYDANTIC = {"use_attribute_docstrings": True, "extra": "allow"}


def _described(made: Any) -> None:
    """AgentAPI's TypedDicts (agent_api.py's records of JSON as it comes) given Pydantic's config (PYDANTIC)."""
    import inspect
    for _name, record in vars(made).items():
        if not (isinstance(record, type) and hasattr(record, "__required_keys__")):
            continue
        try:
            inspect.getsource(record)
            record.__pydantic_config__ = PYDANTIC  # type: ignore[attr-defined]
        except (OSError, TypeError):            # made by TypedDict's call: no source to read docstrings of
            record.__pydantic_config__ = {"extra": "allow"}  # type: ignore[attr-defined]


_described(agent_api)

T = TypeVar("T")

#: A field that may be left out: never null where it is there, unless its type says so (`Maybe[Optional[X]]`).
Maybe = Annotated[T, Field(default=None)]
#: A number, whole or not: seconds since the epoch, sizes summed from either (json.dumps writes each as it is).
Number = Annotated[Union[int, float], WithJsonSchema({"type": "number"})]
#: Lines added and removed: [added, removed].
Lines = Tuple[int, int]
#: A line of a file: [its number, its text].
NumberedLine = Tuple[int, str]


def _described(schema: Dict[str, Any], _model: Any) -> None:
    """The schema as the page's types are made from it: no `additionalProperties` (absent, JSON Schema's meaning is the
    same: a field not named may be there), no property's title (its name) nor its default (nothing is filled in)."""
    schema.pop("additionalProperties", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
        prop.pop("default", None)


class Model(BaseModel):
    """What every model here is: fields not named kept, and each field's docstring its description in the schema."""
    model_config = ConfigDict(extra="allow", json_schema_extra=_described, use_attribute_docstrings=True,
                              populate_by_name=True)


class Failed(Model):
    """A route's answer when it has none to give: its gatherer has no database yet, nothing is stored, or the read
    failed (the stream's `agent` and `chat`)."""

    error: str


# ---------------------------------------------------------------------------------------------------- the home


class Stopped(Model):
    """How a turn stopped short (the agent layer's `stopped`): interrupted (Esc), on an error it gave up on, its
    process closed under it, or another reason its harness gives."""

    kind: str
    at: Maybe[Optional[Number]]
    text: Maybe[Optional[str]]
    status: Maybe[Optional[Union[int, str]]]
    reason: Maybe[Optional[str]]


class TakenBack(Model):
    """The message its harness put back in its box, stopped (Esc) before any of its answer came (the agent layer's
    `taken_back`): its words, when, and when ag read the call before."""

    text: str
    at: Number
    since: Optional[Number]
    cid: Maybe[Optional[str]]
    """the send it was, from Chat (Chat's view's)"""


class Notice(Model):
    """A notification an app sent, not settled since (app_notices.py)."""

    id: str
    key: Optional[str]
    title: Optional[str]
    text: Optional[str]
    show: Optional[List[str]]
    """where it pops up: some of "ag", "system"; none, only listed"""
    where: Any
    """where in the app it is about, handed to its panel when opened"""
    at: Optional[Number]


class AppNotices(Model):
    """An app instance's open notifications (the platform's `open_notices`): `last`, when the newest came."""

    app: Optional[str]
    notices: List[Notice]
    last: Optional[Number]


class Session(SessionRow):
    """A session the platform started (the agent layer's `session`), as the home's rows give it: with, a coordinator
    agent's, the part of the list it is over (folders/kept.py's `overs`; folders/home.py), the platform's."""
    over: NotRequired[Optional[str]]


Session.__pydantic_config__ = PYDANTIC  # type: ignore[attr-defined]


class Actor(AgentRecord):
    """An actor, as the list shows it: the agent layer's record of it (AgentAPI's AgentRecord: its events and calls, its
    session if the platform has one, its status), with its avatar (avatars.py's `attach`), and, a coordinator agent's,
    the node of the list it is over (folders/home.py); an app's own agent given its role as the page reads it
    (own_agents.py)."""
    session: NotRequired[Session]
    avatar: Optional[str]
    avatar_hue: Optional[str]
    avatar_motion: Optional[str]
    """how its picture moves (its SVG's own word for it)"""
    avatar_hello: Optional[str]
    """what it says before its first message"""
    over: NotRequired[str]
    """a coordinator agent's node of the list (folders/tree.py): "all", "groups:<id>", "folder:<id>"; none, its group's"""


Actor.__pydantic_config__ = PYDANTIC  # type: ignore[attr-defined]

#: The agent layer's answers, by the names the routes give them (AgentAPI's records)
Agent = AgentDetail              # one actor over time (/api/agent, and the stream's `agent`)
Context = ReadItems              # the context a call sent (/api/context)
History = AgentHistory           # an actor's own events from a row (/api/history)
Event = EventInParts             # one event in parts (/api/event)
Ask = AskView                    # what an agent waits on the user for (the home's, and Chat's view's: views.ts's)
Failing = FailingNow             # its model calls failing, retried


class Gatherer(Model):
    """A gatherer, or group, and its actors, newest created first."""

    name: str
    policy: Optional[str]
    agents: List[Actor]
    last: Optional[Number]
    created: Optional[Number]
    """when it was made: its first event, else its config's time"""
    apps: Maybe[Dict[str, AppNotices]]
    """its apps' open notifications, by instance"""
    alone: Maybe[bool]
    """an actor on its own: a group of one (groups.py's `alone`)"""
    changed: Maybe[Number]
    """when what it holds last changed"""
    error: Maybe[str]
    """its database could not be read"""


class Folder(Model):
    """A folder of a gatherer's (folders/in_groups.py), or of the gatherers' (folders/of_groups.py)."""

    id: int
    parent: Optional[int]
    name: str
    closed: Maybe[Optional[str]]
    """closed (folders/in_groups.py's `close`): when, as an ISO time"""


class Folders(Model):
    """A tree of folders: the folders, and where each item is filed (an actor by its channel, an app by its item, a
    gatherer by its name)."""

    folders: List[Folder]
    filed: Dict[str, int]


class Place(Model):
    """Where a group is placed in another group (folders/in_groups.py's `places`): that group, and its folder there (None: its
    top)."""

    in_: str = Field(alias="in")
    folder: Optional[int]


class Task(Model):
    id: int
    name: Optional[str]


class Tasks(Model):
    """A gatherer's tasks (tasks.py), oldest first, and the task each item is in."""

    tasks: List[Task]
    tasked: Dict[str, int]


# ----------------------------------------------------------------------------------- the apps (and the Apps page)

OnTask = Literal["join", "folder", "no"]
"""What "+" on an actor or a task does with an app (app_policy.py)."""


class AppData(Model):
    """Where an app keeps its data, how much, and whether it is there."""

    path: str
    bytes: int
    there: bool


class AppSetting(Model):
    """One of an app's own settings, as its manifest declares it ([[settings]], protocol 1.2), with its value now."""

    name: str
    label: str
    type: Literal["string", "path", "boolean", "choice"]
    default: Any
    description: str
    choices: List[str]
    value: Any


class CatalogApp(Model):
    """An app as the Apps page lists it, or as an agent's request names it: installed (`InstalledApp`), one of Galaxia's
    index (`IndexApp`), staged (`Staged`)."""

    name: str
    label: str
    description: Maybe[str]
    origin: Maybe[str]
    """where it is: "home" (installed), "path" (GALAXIA_APPS_PATH), "index" (Galaxia's, to install), "staged\""""
    kind: Maybe[str]
    source: Maybe[str]
    version: Maybe[str]
    mark: Maybe[bool]
    commit: Maybe[str]
    installed_at: Maybe[Any]
    access: Maybe[str]
    """who may use its instances: "task" (the agents in its task) or "group" (every agent of the group)"""
    with_agent: Maybe[bool]
    """it can be opened with an agent of its own (its manifest's [agent] offered)"""
    opens_with_agent: Maybe[bool]
    """opened, it starts with an agent of its own: the reader's choice (app_settings.py)"""
    instances: Maybe[str]
    on_task: Maybe[OnTask]
    """what "+" on an actor or a task does with it, as chosen; its manifest's own; and those it can take"""
    on_task_own: Maybe[OnTask]
    on_task_can: Maybe[List[OnTask]]
    tools: Maybe[List[str]]
    tokens: Maybe[int]
    """what its tools' descriptions cost an agent"""
    can: Maybe[List[str]]
    adds: Maybe[List[str]]
    """(1.4) what it adds to the shared screen, in the user's words: its commands and where, its badges, its status"""
    own_process: Maybe[bool]
    panel: Maybe[bool]
    schedules: Maybe[List[str]]
    open: Maybe[Dict[str, int]]
    """its windows open: {gatherer: how many}"""
    data: Maybe[AppData]
    failed: Maybe[Optional[str]]
    needs: Maybe[str]
    settings: Maybe[List[AppSetting]]
    """its own settings (installed: each with its value), the Apps page's to set"""
    default: Maybe[bool]
    """one of the index's a home installs on its first run (the installer's first_run.py)"""
    state: Maybe[str]
    """of the index's: "" (to install), or -- the first run's, or its retry's -- "waiting", "installing", "failed\""""
    error: Maybe[str]
    """why it failed to install: no network, no access to its repository, ..."""


class DescribedApp(CatalogApp):
    """An app as its manifest describes it (app_catalog.py's `described`): its words, what agents get of it, what it may
    do, where it came from."""

    description: str
    origin: str
    kind: str
    source: str
    version: str
    mark: bool
    commit: str
    installed_at: Any
    access: str
    with_agent: bool
    opens_with_agent: bool
    instances: str
    on_task: OnTask
    on_task_own: OnTask
    on_task_can: List[OnTask]
    tools: List[str]
    tokens: int
    can: List[str]
    adds: List[str]
    own_process: bool
    panel: bool
    schedules: List[str]


class InstalledApp(DescribedApp):
    """An app installed: with its windows open, its data, and why its backend failed (None: it didn't)."""

    open: Dict[str, int]
    data: AppData
    failed: Optional[str]


class IndexApp(CatalogApp):
    """An app of Galaxia's index, to install from git: being installed by the home's first run, or failed there (why);
    its data, kept from before, if it has any."""

    description: str
    origin: str
    kind: str
    source: str
    needs: str
    default: bool
    state: str
    error: str
    data: AppData


class Broken(Model):
    """An app whose manifest can't be read."""

    folder: str
    name: str
    error: str
    origin: str


class Found(Model):
    """The apps the server found added, gone or changed as it read their folders again."""

    added: List[str]
    gone: List[str]
    changed: List[str]


class Catalog(Model):
    """The Apps page (/api/apps/catalog): every app installed, those it can install, and those it can't read."""

    installed: List[InstalledApp]
    available: List[IndexApp]
    found: Found
    broken: List[Broken]


class Changes(Model):
    """What an update changes that the user should see."""

    version: List[str]
    tools_added: List[str]
    tools_gone: List[str]
    can_added: List[str]
    own_process: bool


class Staged(DescribedApp):
    """An app copied aside and checked (/api/apps/stage), to be installed or discarded: and the one installed of its
    name, with what installing it would change."""

    id: str
    installed: Maybe[DescribedApp]
    changes: Maybe[Changes]


class AppRequest(Model):
    """An agent's asking to install, update or uninstall an app (app_requests.py), waiting for the user."""

    id: str
    actor: str
    gatherer: Optional[str]
    op: Literal["install", "update", "uninstall"]
    args: Dict[str, Any]
    about: CatalogApp
    state: str
    said: str
    at: Number


class AgentOffer(Model):
    """An app's `[agent]`: whether it can be opened with an agent of its own, and the name that agent is given."""

    offered: bool
    name: str


class ToolListed(Model):
    """A tool an app gives agents, and what handles its calls (its backend, or its panel)."""

    name: str
    description: str
    input_schema: Dict[str, Any]
    handled_by: str


class Handles(Model):
    """An intent an app handles, for these types."""

    intent: str
    types: List[str]


class LinkForm(Model):
    """The paths of `ag://<app>/...` links an app's panel opens (galaxia_interface's links.py); `paths`, a file's path
    an agent writes with no app named opens in it."""

    form: str
    about: str
    paths: Maybe[bool]


class Capabilities(Model):
    """What an app may do beyond its own panel and tools (its manifest's `[capabilities]`)."""

    native_view: bool
    reads: List[str]
    files: bool
    commands: bool
    message_agents: bool
    transcript: bool
    edit_guard: bool
    docs: bool
    actors: bool
    notify: bool
    message_actors: bool
    context: Maybe[bool]
    """(1.2) what it says put in its agents' context (events.insert of context_stream, environment_update)"""
    chat: Maybe[bool]
    """the system tier's: an agent's pane -- any agent of the home, as the user: a first party app's alone"""
    home: Maybe[bool]
    """the system tier's too, as each below: the whole home read and followed"""
    organize: Maybe[bool]
    """the home arranged: groups, folders, tasks, actors started, apps opened and closed"""
    layout: Maybe[bool]
    """what the page shows, seen and changed"""
    config: Maybe[bool]
    """ag's settings (config.toml) and the page's look"""
    manage_apps: Maybe[bool]
    """the apps installed: the app manager"""
    notifications: Maybe[bool]
    """the platform's notifications, said and settled"""
    contributions: Maybe[bool]
    """the system tier's: other apps' contributions drawn at its places, a command picked there run (1.4)"""


Slot = Literal["panel", "side", "overlay", "corner", "new_tab", "agent"]


class CommandListed(Model):
    """(1.4) One of an app's [[commands]]."""

    name: str
    title: str
    icon: str
    palette: bool


class MenuListed(Model):
    """(1.4) One of an app's [[menus]]: its command offered at a contribution point, where `when` holds."""

    command: str
    on: str
    when: str


class BadgeListed(Model):
    """(1.4) One of an app's [[badges]]."""

    name: str
    title: str
    icon: str


class StatusListed(Model):
    """(1.4) One of an app's [[status]] items."""

    name: str
    title: str
    icon: str
    command: str


class AppListed(Model):
    """An app found, as the host lists it (/api/apps): its manifest (galaxia_interface's `to_dict`), its panel's origin
    and folder, whether the reader opens it with an agent of its own, why its backend failed (None: it didn't), and what
    "+" on an actor or a task does with it as chosen."""

    name: str
    label: str
    version: str
    description: str
    instances: str
    access: str
    on_task: OnTask
    instructions: str
    agent: AgentOffer
    mark: bool
    panel: Optional[str]
    compact: Maybe[bool]              # (1.3) its panel has a small form of its own, minimized (its manifest's [panel])
    popups: Maybe[List[str]]          # (1.3) the popups its panel opens (ui.popup)
    slot: Maybe[Slot]                 # (1.4) where its panel draws: "panel", or a first party app's place of the screen
    commands: Maybe[List[CommandListed]]   # (1.4) what it adds to the shared screen (its manifest's)
    menus: Maybe[List[MenuListed]]
    badges: Maybe[List[BadgeListed]]
    status: Maybe[List[StatusListed]]
    tools: List[ToolListed]
    handles: List[Handles]
    links: List[LinkForm]
    capabilities: Capabilities
    folded: Maybe[str]                # what a merge of groups does with its instance's (its manifest's `folded`)
    origin: str
    folder: Optional[str]
    opens_with_agent: bool
    first_party: Maybe[bool]
    """whether it comes with Galaxia: may make the system tier's calls its manifest asks for; the page keeps it out of
    its menus of apps and its list's rows (Settings: opened by the page's own controls)"""
    failed: Optional[str]


class Instance(Model):
    """An app's open instance (app_backend.py's `Instance`): `name`, the user's ("": not named), shown over its `title`."""

    id: str
    app: str
    gatherer: str
    folder: Optional[str]
    title: str
    data: Dict[str, Any]
    name: str


class OpenInstance(Instance):
    """An open instance as the home lists it (`instances`): the instance, and the agents attached to it."""

    attached: List[str]


class BrokenFolder(Model):
    folder: str
    error: str


class Apps(Model):
    """The apps found (those of a slot of the screen's own among them, each its `slot`: Chat's "agent"), those whose
    manifest can't be read, and -- for a gatherer -- its open instances, the agents attached to each, and its tasks, with
    when they were read (`now`)."""

    apps: List[AppListed]
    broken: List[BrokenFolder]
    instances: List[Instance]
    attached: Dict[str, List[str]]
    tasks: Maybe[Tasks]
    now: Maybe[Number]


class Home(Model):
    """The home (/api/home, and the stream's `home`): every gatherer and its actors, what the reader keeps of them, what
    each harness is; and what a new session starts from here (`Server.read_home`). A snapshot's home (`galaxia
    --out`: data.snapshot) is data.home()'s alone: none of read_home's fields (`app_groups` on)."""

    home: str
    merged: bool
    """the home's one database (ag home merge)"""
    now: Number
    running_seconds: Number
    gatherers: List[Gatherer]
    hook_servers: List[HookServer]
    hiding: Dict[str, str]
    """{gatherer: "hidden" | "shown"}"""
    titles: Dict[str, str]
    """the reader's names for gatherers"""
    saved: Dict[str, Dict[str, str]]
    """{gatherer: {channel: when saved}}"""
    folders: Dict[str, Folders]
    gatherer_folders: Folders
    places: Dict[str, Place]
    tasks: Dict[str, Tasks]
    seen: Optional[Dict[str, Dict[str, Number]]]
    """{gatherer: {channel: last}}; None, never kept"""
    harness_info: Dict[str, HarnessInfo]
    harness_default: str
    """the harness taken for an actor recorded before ag recorded its harness"""
    app_groups: Dict[str, str]
    """the group each open app is in, by its instance's id"""
    instances: Maybe[Dict[str, OpenInstance]]
    """every open app instance, by its id, with the agents attached to it (what home.watch follows)"""
    cwd: str
    permission_modes: List[str]
    terminals: bool
    harnesses: List[str]
    """the harnesses a new session can run on here"""
    home_dir: str
    app_requests: List[AppRequest]
    apps_version: Maybe[int]
    """one more each time the apps installed change (app_host.py's `version`): the page reads them again"""


# ---------------------------------------------------------------------------------------------- one actor over time


# ------------------------------------------------------------------------------------------------ files and Chat

class Reply(Model):
    """A message of the agent's in a turn (files.py's `replies`): what it said, a run of its thinking, or a note of its
    harness's (a subagent's report handed back, another session's message)."""

    kind: str
    text: Maybe[str]
    texts: Maybe[List[str]]
    """thinking's runs; none readable when encrypted"""
    name: Maybe[Optional[str]]
    """a report's task, or the session a message came from"""
    after: int
    """how many of the turn's calls came before it"""


class Doing(Model):
    """What the agent does now: a call, or thinking."""

    kind: str
    id: Maybe[Optional[str]]
    text: Maybe[str]


class Call(Model):
    """A call of a turn (files.py's): its line, the call as its harness's view reads it, and how it went."""

    text: str
    call: Any
    running: bool
    error: bool
    output: str
    exit: Maybe[Optional[Union[int, str]]]
    took: Maybe[Optional[str]]


class CallRun(Call):
    """A turn's latest call, while nothing readable followed it (files.py's `last`)."""

    id: Optional[str]


class UserMessage(Model):
    """A message of the user's written while a turn ran (`more`), with its send's id, sent from Chat (Chat's view's);
    one another agent sent, or a watch's news, who it is from (`sender`)."""

    text: str
    row_id: Optional[int]
    at: Optional[Number]
    kind: str
    cid: Maybe[Optional[str]]
    sender: Maybe[Sender]


class SentMessage(Model):
    """A message the actor sent another (files.py's `sent`: `galaxia actors send`, or a new actor started with it)."""

    text: str
    kind: Optional[str]
    to: Optional[str]
    to_name: Optional[str]
    at: Optional[Number]


class WorkEnded(Model):
    id: Optional[str]
    """its call's id"""
    kind: str
    ok: bool
    at: Number


class Work(Model):
    """What an actor's turn is doing, from its calls (Chat's backend's work.ts `summary`): the kind of its newest call
    running, of its newest call, its subagents running, its newest call ended, the calls that failed in a row."""

    doing: Optional[str]
    last: Optional[str]
    helpers: int
    ended: Optional[WorkEnded]
    failed: int


class Turn(Model):
    """A turn (files.py's): the user's message, what the agent said and did, how it ended."""

    n: int
    row_id: Optional[int]
    at: Optional[Number]
    end: Optional[Number]
    """its last event's time"""
    text: str
    replies: List[Reply]
    now: Optional[Doing]
    more: List[UserMessage]
    last: Optional[CallRun]
    """its latest call, while nothing readable followed it"""
    stopped: Optional[Stopped]
    calls: int
    """its calls, as many as its commands list"""
    kind: str
    """what the user's message is, as its harness's wrapper says (harness_kit's `words`)"""
    work: Work
    """what the avatar acts out"""
    sent: Maybe[List[SentMessage]]
    output: Maybe[Optional[str]]
    """a `!` command's output"""
    cid: Maybe[Optional[str]]
    """Chat's view's: the send it is (sent from Chat), and when its message was sent"""
    began: Maybe[Optional[Number]]
    sender: Maybe[Sender]
    """its message another agent's, or a watch's news: who it is from"""


class Block(Model):
    """What a call did to a file (files.py's blocks), by `t`: the lines it read (`lines`, from `start`: None, not
    known), matches it found (`hits`: `rows`), a change (`diff`: `old` replaced by `new` at `at` -- None, not found --
    with the known lines `above` and `below`; `write`, `append`: its `lines`), what a command printed (`output`), an
    image its result holds (`image`: `row_id`, `id`), a note (`text`); `cut`, how many more lines there were."""

    t: str
    lines: Maybe[List[str]]
    start: Maybe[Optional[int]]
    cut: Maybe[int]
    rows: Maybe[List[NumberedLine]]
    at: Maybe[Optional[int]]
    old: Maybe[List[str]]
    new: Maybe[List[str]]
    above: Maybe[List[NumberedLine]]
    below: Maybe[List[NumberedLine]]
    created: Maybe[bool]
    row_id: Maybe[int]
    id: Maybe[str]
    text: Maybe[str]


class Source(Model):
    """A call that touched a file (files.py's sources): what it did to it, by kind; how (`via`); the lines its changes
    added and removed. What git did as it ran is one apart (`git`). Where ag's hook server checked it on disk,
    `checked` (None: nothing to match), and `unnamed`, the file changed as it ran but the call doesn't name it."""

    via: str
    kind: str
    kinds: List[str]
    error: bool
    call: Any
    blocks: List[Block]
    at: Optional[Number]
    changed: Optional[Lines]
    git: Maybe[bool]
    checked: Maybe[Optional[bool]]
    unnamed: Maybe[bool]


class TurnFile(Model):
    """A file a turn touched (files.py's `files`): what each call did to it, by kind; the lines added and removed."""

    path: str
    kinds: List[str]
    created: bool
    changed: Optional[Lines]
    git: List[str]
    """what git changed of it as the turn's commands ran: its kinds"""
    sources: List[Source]
    temporary: bool


class Command(Call):
    """A call of a turn, as its commands list it (files.py's `commands`): with the files it touched, and what it did to
    each (git's, as it ran, apart); a skill the user loaded with its /name, a call of its own (`loaded`)."""

    files: List[str]
    loaded: Maybe[bool]
    did: Maybe[Dict[str, List[str]]]
    git: Maybe[Dict[str, List[str]]]
    changed: Maybe[Optional[Lines]]


class Files(Model):
    """An actor's turns, and the one shown (`turn`, its index; the latest, unless one is picked) with its files and
    commands (/api/files)."""

    turns: List[Turn]
    """the latest of its turns (files.py's WINDOW): the first `turns_from`, of `turns_count`"""
    turns_from: int = 0
    turns_count: int = 0
    turn: Optional[int]
    files: List[TurnFile]
    commands: List[Command]
    home: str


class Opening(Model):
    """A turn sent and not stored yet (Chat's view's `opening`: its backend's, apps/chat/backend): its message, the send it is, when it was sent, whether
    the session has it (`seen`), not had for long (`unseen`), and stopped before its harness recorded anything."""

    text: str
    cid: Optional[str]
    began: Number
    seen: bool
    unseen: bool
    stopped: Maybe[Optional[Stopped]]
    sender: Maybe[Sender]


class Current(Model):
    """The latest turn's state (Chat's view's `current`): a turn opening, at work, asking the user, done, stopped short
    (`stopped`: how), or no turn yet; the turn it is ("opening": the opening); what it does, and its calls failing."""

    state: Literal["opening", "working", "asking", "done", "stopped", "idle"]
    turn: Optional[Union[int, Literal["opening"]]]
    doing: Optional[Doing]
    failing: Optional[Failing]
    asking: Optional[Ask]
    stopped: Optional[Stopped]


class Waits(Model):
    """What waits for the agent's next step (Chat's view's `waiting`): held by its harness for its turn's end
    ("queued"), sent from Chat while it worked ("chat"), or in the platform's own queue for it ("platform")."""

    text: str
    cid: Optional[str]
    how: Literal["queued", "chat", "platform"]
    sender: Maybe[Sender]


class ChatView(Model):
    """What Chat shows of an actor's conversation, as Chat's backend makes it of the agent's events (apps/chat/backend:
    view/chat.ts; GET /api/chat)."""

    turns: List[Turn]
    """of its turns, those asked for -- the latest (files.py's WINDOW), unless others are: the first `turns_from`, of
    `turns_count`"""
    turns_from: int = 0
    turns_count: int = 0
    opening: Optional[Opening]
    current: Current
    waiting: List[Waits]
    taken_back: Optional[TakenBack]
    """the message Esc took back, before any of its answer came"""
    version: List[Any]


class StreamActor(Model):
    """Another actor the page shows (the stream's `actor`): its agent."""

    gatherer: str
    channel: str
    agent: Maybe[Union[Agent, Failed]]


class HomeChange(Model):
    """A record of the home changed (application_layer/server/sync/patch.py), named by its kind and id -- the keys on the way to it
    from the home: an agent's, its group's name and its channel -- with `set` and `unset` (some of its own fields, new
    or changed, and gone), `put` (the record whole) or `delete`."""

    kind: str
    id: List[Union[str, int]]
    set: Maybe[Dict[str, Any]]
    """its own fields, new or changed; a field that holds records, their keys in order"""
    unset: Maybe[List[str]]
    put: Maybe[Any]
    delete: Maybe[bool]


class HomePatch(Model):
    """The stream's `home-patch`: the changes that make the home of version `base` -- the stream's `home`, which has
    its `v`, or its last `home-patch` -- the home of version `v`."""

    v: int
    base: int
    changes: List[HomeChange]


class Stream(Model):
    """The page's stream (/api/stream: server-sent events), each event's data by its name: `home`; with an actor, its
    `agent`; the page's other actors, each an `actor`."""

    home: Maybe[Home]
    home_patch: Maybe[HomePatch] = Field(default=None, alias="home-patch")
    """the home's changes since the `home` or `home-patch` before"""
    agent: Maybe[Union[Agent, Failed]]
    actor: Maybe[StreamActor]


# --------------------------------------------------------------------------------------------- the History view


# -------------------------------------------------------------------------------------------------- the settings

