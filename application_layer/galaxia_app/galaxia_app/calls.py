"""The `galaxia` object's calls, typed: GENERATED from definition.py by `python -m galaxia_app.generate` -- not edited
by hand (`--check`, and tests/test_galaxia_definition.py, fail when it is stale). Each part a class, each call a method:

    Galaxia<Part>     the unbound object's part (`galaxia.<part>`): the app's own calls, and the handlers it registers
                      (parts.py's Galaxia<Part>Own); an instance's call asked of it raises Invalid
    Here<Part>        the bound object's part (`galaxia.at(instance).<part>`, `here`): each call of the instance's
    GalaxiaParts      the unbound object's parts, as app.py's Galaxia has them
    HereParts         the bound object's, as app.py's Here has them

A call blocks until it is answered; one answered by a stream returns a Stream. Its failure raises Refused (or Busy),
NotFound, Gone, Invalid, or a GalaxiaError of another kind."""

from typing import Any, Dict, List, Optional

from . import parts
from .protocol import Stream


class GalaxiaAgents(parts.GalaxiaAgentsOwn):
    _part = "agents"


class GalaxiaData(parts.Part):
    _part = "data"

    def folder(self) -> str:
        """its own folder: <home>/apps/<name>/data"""
        return self._call("data.folder", {})

    def home(self) -> str:
        """the home the dashboard runs on: its folder (a home copied elsewhere is another). 1.2"""
        return self._call("data.home", {})


class GalaxiaDocs(parts.Part):
    _part = "docs"


class GalaxiaEdits(parts.GalaxiaEditsOwn):
    _part = "edits"


class GalaxiaEvents(parts.GalaxiaEventsOwn):
    _part = "events"


class GalaxiaHistory(parts.Part):
    _part = "history"


class GalaxiaInstances(parts.GalaxiaInstancesOwn):
    _part = "instances"

    def list(self) -> List[Any]:
        """the app's open instances, in every group"""
        return self._call("instances.list", {})


class GalaxiaNative(parts.GalaxiaNativeOwn):
    _part = "native"


class GalaxiaNotices(parts.Part):
    _part = "notices"


class GalaxiaPanels(parts.GalaxiaPanelsOwn):
    _part = "panels"


class GalaxiaRequests(parts.GalaxiaRequestsOwn):
    _part = "requests"


class GalaxiaSchedules(parts.GalaxiaSchedulesOwn):
    _part = "schedules"


class GalaxiaSettings(parts.GalaxiaSettingsOwn):
    _part = "settings"

    def get(self) -> Dict[str, Any]:
        """{name: value} of each of its manifest's [[settings]]: the user's, else its default. 1.2"""
        return self._call("settings.get", {})


class GalaxiaTools(parts.GalaxiaToolsOwn):
    _part = "tools"


class HereAgents(parts.HereAgentsOwn):
    _part = "agents"

    def attached(self) -> List[Any]:
        """the channels of the agents attached to the instance"""
        return self._call("agents.attached", {})

    def list(self, all: Optional[bool] = None) -> List[Any]:
        """the agents, as the dashboard lists them: {channel, name, avatar, folder, status} -- and (1.2) hue (its
        avatar's), said (the first line of its latest message from the user), last (when it last did something),
        harness, role ("coordinator" for a group's coordinator agent); all: the group's"""
        return self._call("agents.list", {"all": all})

    def harnesses(self) -> List[Any]:
        """the harnesses an agent can be started on here (agents.start's `harness`), the default first: [{name,
        label}]. 1.2"""
        return self._call("agents.harnesses", {})

    def attach(self, channel: str) -> None:
        """an agent attached to the instance"""
        return self._call("agents.attach", {"channel": channel})

    def detach(self, channel: str) -> None:
        """agents.detach"""
        return self._call("agents.detach", {"channel": channel})

    def state(self, channel: str) -> Dict[str, Any]:
        """{status, turn_over, asking, failing, stopped, name}: what it is doing; (1.3, capability chat) any agent of
        the home"""
        return self._call("agents.state", {"channel": channel})

    def states(self, all: Optional[bool] = None) -> Stream:
        """each agent's state as it changes: items {channel, state}"""
        return self._call("agents.states", {"all": all})

    def send(
        self,
        channel: str,
        text: str,
        cid: Optional[str] = None,
        cols: Optional[int] = None,
        rows: Optional[int] = None,
        fullscreen: Optional[bool] = None,
        group: Optional[str] = None,
    ) -> Dict[str, Any]:
        """a message to it, as the user, as Chat sends one -> {channel}; an agent not attached: capability
        message_actors -- "gatherer" its group's coordinator agent, started if it has none (1.2). (1.3, capability
        chat) the user's own message, as Chat's pane sends it, to any agent of the home -> {channel, queued,
        terminal}: `cid` the send's id, which agents.view's turns tell the message it became by; a terminal it
        opens cols x rows, `fullscreen`; `group` an agent's not started here (capability `message_agents`)"""
        return self._call("agents.send", {
            "channel": channel,
            "text": text,
            "cid": cid,
            "cols": cols,
            "rows": rows,
            "fullscreen": fullscreen,
            "group": group,
        })

    def answer(self, channel: str, call: str, choice: Dict[str, Any]) -> None:
        """what it asks answered, as the user; (1.3, capability chat) any agent of the home (capability
        `message_agents`)"""
        return self._call("agents.answer", {"channel": channel, "call": call, "choice": choice})

    def interrupt(self, channel: str) -> None:
        """its turn stopped, as Chat's Esc stops it: Esc typed into the terminal the dashboard runs for it, only
        while it works or asks (refused while it starts or is idle: Esc would answer its harness's menu, or
        rewind); (1.3, capability chat) any agent of the home (capability `message_agents`)"""
        return self._call("agents.interrupt", {"channel": channel})

    def transcript(
        self,
        channel: str,
        after: Optional[int] = None,
        before: Optional[int] = None,
        group: Optional[str] = None,
    ) -> Dict[str, Any]:
        """what it said and did after a row (before?: before one, 1.3): {items: [{row_id, type, parts}]}; (1.3,
        capability chat) any agent of the home, `group` its group (capability `transcript`)"""
        return self._call("agents.transcript", {"channel": channel, "after": after, "before": before, "group": group})

    def start(
        self,
        text: str,
        name: Optional[str] = None,
        harness: Optional[str] = None,
        model: Optional[str] = None,
        folder: Optional[str] = None,
        attach: Optional[bool] = None,
    ) -> str:
        """a new agent of the group, its first message `text` as the user -> its channel; attached unless
        attach=False (capability message_actors) (capability `message_agents`)"""
        return self._call("agents.start", {
            "text": text,
            "name": name,
            "harness": harness,
            "model": model,
            "folder": folder,
            "attach": attach,
        })

    def view(self, channel: str, group: Optional[str] = None, detail: Optional[bool] = None) -> Stream:
        """what Chat shows of the agent, as the page's stream carries it: items {chat} -- its turns, the one opening,
        its current state, what waits, what Esc took back, and `version`: the same version, the same view -- at
        once and as it changes; and, `detail`, {detail} (agents.detail's) at once and as the agent changes. 1.3
        (capability `chat`)"""
        return self._call("agents.view", {"channel": channel, "group": group, "detail": detail})

    def detail(self, channel: str, group: Optional[str] = None) -> Dict[str, Any]:
        """what ag recorded of the agent: its calls and reads, what is pending, its tasks and builds (the Details
        view's). 1.3 (capability `chat`)"""
        return self._call("agents.detail", {"channel": channel, "group": group})

    def upload(self, data: bytes, type: Optional[str] = None, name: Optional[str] = None) -> Dict[str, Any]:
        """a file pasted into a message (an image), kept in the home for its agent to read -> {path}, which the
        message names ([Image: <path>], as Chat writes it); its media type `type`, else guessed from `name`. 1.3
        (capability `chat`)"""
        return self._call("agents.upload", {"data": data, "type": type, "name": name})

    def terminal(
        self,
        channel: str,
        cols: int,
        rows: int,
        open: Optional[bool] = None,
        fullscreen: Optional[bool] = None,
        group: Optional[str] = None,
    ) -> Stream:
        """the agent's terminal, cols x rows -- `open`: opened, started if it has none (`fullscreen`: the screen its
        settings choose); else the one open now, resized -- and what it prints, from all that is kept: items {data
        (bytes), at (where they end), reset (they start over: a full screen drawn again)}, then {exit: its code}
        once its process ends ({exit: null, none: true}: it had none). 1.3 (capability `chat`)"""
        return self._call("agents.terminal", {
            "channel": channel,
            "cols": cols,
            "rows": rows,
            "open": open,
            "fullscreen": fullscreen,
            "group": group,
        })

    def type(self, channel: str, data: bytes) -> None:
        """what was typed in the agent's terminal, as typed (UTF-8). 1.3 (capability `chat`)"""
        return self._call("agents.type", {"channel": channel, "data": data})

    def resize(self, channel: str, cols: int, rows: int) -> None:
        """the agent's terminal's new size. 1.3 (capability `chat`)"""
        return self._call("agents.resize", {"channel": channel, "cols": cols, "rows": rows})

    def files(
        self,
        channel: str,
        group: Optional[str] = None,
        turn: Optional[int] = None,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the agent's turns and the files and commands of each -- `turn`'s, paths relative to `cwd`. 1.3 (capability
        `chat`)"""
        return self._call("agents.files", {"channel": channel, "group": group, "turn": turn, "cwd": cwd})

    def file_changes(
        self,
        channel: str,
        path: str,
        since: float,
        group: Optional[str] = None,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the agent's changes to the file since then (epoch seconds): {path, changes, home}. 1.3 (capability `chat`)"""
        return self._call("agents.file_changes", {
            "channel": channel,
            "path": path,
            "since": since,
            "group": group,
            "cwd": cwd,
        })

    def image(self, row: int, call: str, group: Optional[str] = None) -> Dict[str, Any]:
        """the image a call's result holds, as stored in event `row`: {type, data (bytes)}. 1.3 (capability `chat`)"""
        return self._call("agents.image", {"row": row, "call": call, "group": group})

    def history(
        self,
        channel: str,
        first: int,
        last: Optional[int] = None,
        group: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the agent's own events from row `first` (to `last`), each clipped -- to its newest, what its model
        answered that no call has stored yet (the Messages view's). 1.3 (capability `chat`)"""
        return self._call("agents.history", {"channel": channel, "first": first, "last": last, "group": group})

    def context(self, read: int, group: Optional[str] = None) -> Dict[str, Any]:
        """the context one model call (`read`) was given: each item, in order (Details). 1.3 (capability `chat`)"""
        return self._call("agents.context", {"read": read, "group": group})

    def rename(
        self,
        channel: str,
        name: str,
        group: Optional[str] = None,
        harness: Optional[str] = None,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the user's name for the agent ("": none), given to its harness too -> {name, store, error, terminal}. 1.3
        (capability `chat`)"""
        return self._call("agents.rename", {
            "channel": channel,
            "name": name,
            "group": group,
            "harness": harness,
            "cwd": cwd,
        })

    def close(self, channel: str) -> None:
        """the agent closed, as the list's × closes it: its process ended (its turn cut off). 1.3 (capability `chat`)"""
        return self._call("agents.close", {"channel": channel})

    def reopen(
        self,
        channel: str,
        cols: Optional[int] = None,
        rows: Optional[int] = None,
        fullscreen: Optional[bool] = None,
        group: Optional[str] = None,
    ) -> None:
        """a closed agent started again with no message: its terminal opened, cols x rows (the Terminal view's Open
        again). 1.3 (capability `chat`)"""
        return self._call("agents.reopen", {
            "channel": channel,
            "cols": cols,
            "rows": rows,
            "fullscreen": fullscreen,
            "group": group,
        })

    def discard(self, channel: str) -> None:
        """an agent that never started -- no process, no conversation -- forgotten. 1.3 (capability `chat`)"""
        return self._call("agents.discard", {"channel": channel})


class HereData(parts.Part):
    _part = "data"

    def folder(self) -> str:
        """its own folder: <home>/apps/<name>/data"""
        return self._call("data.folder", {})

    def home(self) -> str:
        """the home the dashboard runs on: its folder (a home copied elsewhere is another). 1.2"""
        return self._call("data.home", {})


class HereDocs(parts.Part):
    _part = "docs"

    def listing(self, dir: str, root: str, since: Optional[float] = None) -> Dict[str, Any]:
        """docs.listing (capability `docs`)"""
        return self._call("docs.listing", {"dir": dir, "root": root, "since": since})

    def about(self, path: str, root: str) -> Dict[str, Any]:
        """docs.about (capability `docs`)"""
        return self._call("docs.about", {"path": path, "root": root})

    def create(self, path: str, root: str, folder: Optional[bool] = None) -> Dict[str, Any]:
        """docs.create (capability `docs`)"""
        return self._call("docs.create", {"path": path, "root": root, "folder": folder})

    def files(self, dir: str, root: str) -> Dict[str, Any]:
        """docs.files (capability `docs`)"""
        return self._call("docs.files", {"dir": dir, "root": root})

    def open(self, path: str, root: str, client: int, hold: Optional[str] = None) -> Stream:
        """the open file's stream: init, update, aware, left, state, failed (Yjs updates as bytes) (capability
        `docs`)"""
        return self._call("docs.open", {"path": path, "root": root, "client": client, "hold": hold})

    def edit(self, path: str, root: str, update: bytes) -> Dict[str, Any]:
        """docs.edit (capability `docs`)"""
        return self._call("docs.edit", {"path": path, "root": root, "update": update})

    def aware(self, path: str, root: str, update: bytes) -> None:
        """docs.aware (capability `docs`)"""
        return self._call("docs.aware", {"path": path, "root": root, "update": update})

    def hold(self, path: str, root: str, how: str) -> Dict[str, Any]:
        """docs.hold (capability `docs`)"""
        return self._call("docs.hold", {"path": path, "root": root, "how": how})

    def state(self, path: str, root: str) -> Dict[str, Any]:
        """docs.state (capability `docs`)"""
        return self._call("docs.state", {"path": path, "root": root})

    def view(self, path: str, root: str, channel: Optional[str] = None) -> str:
        """docs.view (capability `docs`)"""
        return self._call("docs.view", {"path": path, "root": root, "channel": channel})

    def put(self, path: str, root: str, seen: str, wanted: str, by: Dict[str, Any], how: str) -> Dict[str, Any]:
        """docs.put (capability `docs`)"""
        return self._call("docs.put", {
            "path": path,
            "root": root,
            "seen": seen,
            "wanted": wanted,
            "by": by,
            "how": how,
        })

    def save(self, path: str, root: str) -> Dict[str, Any]:
        """docs.save (capability `docs`)"""
        return self._call("docs.save", {"path": path, "root": root})

    def settle(
        self,
        path: str,
        root: str,
        conflict: str,
        take: str,
        text: Optional[str] = None,
        theirs: Optional[str] = None,
        mine: Optional[str] = None,
    ) -> Dict[str, Any]:
        """docs.settle (capability `docs`)"""
        return self._call("docs.settle", {
            "path": path,
            "root": root,
            "conflict": conflict,
            "take": take,
            "text": text,
            "theirs": theirs,
            "mine": mine,
        })

    def clear_zone(self, path: str, root: str) -> Dict[str, Any]:
        """docs.clear_zone (capability `docs`)"""
        return self._call("docs.clear_zone", {"path": path, "root": root})

    def branches(self, root: str) -> List[Any]:
        """docs.branches (capability `docs`)"""
        return self._call("docs.branches", {"root": root})

    def approve(self, session: str, on: bool) -> None:
        """docs.approve (capability `docs`)"""
        return self._call("docs.approve", {"session": session, "on": on})

    def decide(self, session: str, path: str, take: str) -> None:
        """docs.decide (capability `docs`)"""
        return self._call("docs.decide", {"session": session, "path": path, "take": take})

    def changes(self, channel: str, path: str, since: float, cwd: Optional[str] = None) -> Dict[str, Any]:
        """docs.changes (capability `docs`)"""
        return self._call("docs.changes", {"channel": channel, "path": path, "since": since, "cwd": cwd})

    def writers(self, dirs: List[Any], since: float) -> Dict[str, Any]:
        """docs.writers (capability `docs`)"""
        return self._call("docs.writers", {"dirs": dirs, "since": since})


class HereEvents(parts.HereEventsOwn):
    _part = "events"

    def read(
        self,
        types: List[Any],
        after: Optional[int] = None,
        channel: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """its own types, the context types, and those its capability `reads` names; oldest first"""
        return self._call("events.read", {"types": types, "after": after, "channel": channel, "limit": limit})

    def subscribe(self, types: List[Any], after: Optional[int] = None, channel: Optional[str] = None) -> Stream:
        """each as it is stored; channel (1.2): those in that agent's channel alone"""
        return self._call("events.subscribe", {"types": types, "after": after, "channel": channel})

    def insert(self, events: List[Any], channel: Optional[str] = None) -> None:
        """its own types, or context_stream / environment_update for an agent to see (channel: that agent) -- the
        context types need capability `context` (1.2)"""
        return self._call("events.insert", {"events": events, "channel": channel})


class HereHistory(parts.Part):
    _part = "history"

    def outline(
        self,
        group: Optional[str] = None,
        channel: Optional[str] = None,
        after: Optional[int] = None,
    ) -> Dict[str, Any]:
        """the group's events after a row (the agent's alone, with `channel`), light, with ag's tasks of them and
        each agent's latest build. 1.3 (capability `chat`)"""
        return self._call("history.outline", {"group": group, "channel": channel, "after": after})

    def event(self, row: int, group: Optional[str] = None) -> Dict[str, Any]:
        """one event, as the transcript shows it, in parts. 1.3 (capability `chat`)"""
        return self._call("history.event", {"row": row, "group": group})

    def search(self, q: str, group: Optional[str] = None, channel: Optional[str] = None) -> Dict[str, Any]:
        """the events whose words hold `q` (the agent's alone, with `channel`): {hits: [{row_id, snippet}], more}.
        1.3 (capability `chat`)"""
        return self._call("history.search", {"q": q, "group": group, "channel": channel})

    def build(self, channel: str, group: Optional[str] = None) -> Dict[str, Any]:
        """ag asked to build the agent's history now: what its group's policy says came of it. 1.3 (capability
        `chat`)"""
        return self._call("history.build", {"channel": channel, "group": group})

    def export(self, rows: List[Any], format: Optional[str] = None, group: Optional[str] = None) -> Dict[str, Any]:
        """picked events (each a row, or a [first, last] run) as a file to save: {name, text} -- one Markdown
        transcript ("md") or the events as stored ("json"). 1.3 (capability `chat`)"""
        return self._call("history.export", {"rows": rows, "format": format, "group": group})

    def complete(
        self,
        rows: List[Any],
        instruction: str,
        request: Optional[str] = None,
        purpose: Optional[str] = None,
        group: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the group's model run, in the background, over picked events, `instruction` its system message and
        `request` before the events, logged as `purpose`: the job as it is given -- {id, rows, messages, turns,
        channels, dirs, tokens, prompt_tokens, running}; refused when the history is too long for one call. 1.3
        (capability `chat`)"""
        return self._call("history.complete", {
            "rows": rows,
            "instruction": instruction,
            "request": request,
            "purpose": purpose,
            "group": group,
        })

    def job(self, job: str, wait: Optional[float] = None) -> Dict[str, Any]:
        """a history.complete job as it is once it is over, or `wait` seconds (60 at most) have passed: as it was
        given, and running, model, output, error, finished. 1.3 (capability `chat`)"""
        return self._call("history.job", {"job": job, "wait": wait})

    def stop(self, job: str) -> None:
        """a history.complete job stopped. 1.3 (capability `chat`)"""
        return self._call("history.stop", {"job": job})

    def save(
        self,
        kind: str,
        made: Dict[str, Any],
        target: str,
        directory: Optional[str] = None,
        harness: Optional[str] = None,
        version: Optional[str] = None,
    ) -> Dict[str, Any]:
        """what the model made -- `kind` agents (an AGENTS.md), memory or skill; `made` {output, memories, name} --
        saved where `harness` reads it: `target` dir (the sessions of `directory`) or user (every one). Without
        `version` the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's,
        written -> {saved, where}, refused if a file changed since. 1.3 (capability `chat`)"""
        return self._call("history.save", {
            "kind": kind,
            "made": made,
            "target": target,
            "directory": directory,
            "harness": harness,
            "version": version,
        })


class HereInstances(parts.Part):
    _part = "instances"

    def list(self) -> List[Any]:
        """the app's open instances, in every group"""
        return self._call("instances.list", {})

    def close(self) -> None:
        """the instance ended by its own app (a shell that exited): closed as the user closes one -- its agents
        detached, its `close` handler told, out of its task. 1.3"""
        return self._call("instances.close", {})


class HereNotices(parts.Part):
    _part = "notices"

    def send(
        self,
        title: str,
        text: Optional[str] = None,
        key: Optional[str] = None,
        show: Optional[List[Any]] = None,
        where: Optional[Dict[str, Any]] = None,
    ) -> str:
        """-> its id (capability `notify`)"""
        return self._call("notices.send", {"title": title, "text": text, "key": key, "show": show, "where": where})

    def clear(self, which: str) -> None:
        """by id, or every one of a key (capability `notify`)"""
        return self._call("notices.clear", {"which": which})


class HerePanels(parts.Part):
    _part = "panels"

    def tell(self, message: Dict[str, Any]) -> None:
        """to every open panel of the instance (its ui.on_message)"""
        return self._call("panels.tell", {"message": message})

    def count(self) -> int:
        """how many panels of the instance are open"""
        return self._call("panels.count", {})


class HereSettings(parts.Part):
    _part = "settings"

    def get(self) -> Dict[str, Any]:
        """{name: value} of each of its manifest's [[settings]]: the user's, else its default. 1.2"""
        return self._call("settings.get", {})


class HereTools(parts.Part):
    _part = "tools"

    def call(self, tool: str, args: Dict[str, Any]) -> Dict[str, Any]:
        """tools.call"""
        return self._call("tools.call", {"tool": tool, "args": args})


class GalaxiaParts:
    """The unbound object's parts, made for its session (and instance)."""

    agents: GalaxiaAgents
    data: GalaxiaData
    docs: GalaxiaDocs
    edits: GalaxiaEdits
    events: GalaxiaEvents
    history: GalaxiaHistory
    instances: GalaxiaInstances
    native: GalaxiaNative
    notices: GalaxiaNotices
    panels: GalaxiaPanels
    requests: GalaxiaRequests
    schedules: GalaxiaSchedules
    settings: GalaxiaSettings
    tools: GalaxiaTools

    def _make_parts(self, session: Any, instance: Any = None) -> None:
        self.agents = GalaxiaAgents(session, instance)
        self.data = GalaxiaData(session, instance)
        self.docs = GalaxiaDocs(session, instance)
        self.edits = GalaxiaEdits(session, instance)
        self.events = GalaxiaEvents(session, instance)
        self.history = GalaxiaHistory(session, instance)
        self.instances = GalaxiaInstances(session, instance)
        self.native = GalaxiaNative(session, instance)
        self.notices = GalaxiaNotices(session, instance)
        self.panels = GalaxiaPanels(session, instance)
        self.requests = GalaxiaRequests(session, instance)
        self.schedules = GalaxiaSchedules(session, instance)
        self.settings = GalaxiaSettings(session, instance)
        self.tools = GalaxiaTools(session, instance)


class HereParts:
    """The bound object's parts, made for its session (and instance)."""

    agents: HereAgents
    data: HereData
    docs: HereDocs
    events: HereEvents
    history: HereHistory
    instances: HereInstances
    notices: HereNotices
    panels: HerePanels
    settings: HereSettings
    tools: HereTools

    def _make_parts(self, session: Any, instance: Any = None) -> None:
        self.agents = HereAgents(session, instance)
        self.data = HereData(session, instance)
        self.docs = HereDocs(session, instance)
        self.events = HereEvents(session, instance)
        self.history = HereHistory(session, instance)
        self.instances = HereInstances(session, instance)
        self.notices = HereNotices(session, instance)
        self.panels = HerePanels(session, instance)
        self.settings = HereSettings(session, instance)
        self.tools = HereTools(session, instance)


#: The calls of the unbound object: the app's own, not one instance's.
UNBOUND = ("instances.list", "data.folder", "data.home", "settings.get")
