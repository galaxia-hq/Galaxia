"""Galaxia's system tier, typed: GENERATED from the interface's definition (its system tier) by
`python -m galaxia_app.generate` -- not edited by hand (`--check`, and tests/test_galaxia_definition.py, fail when it is stale).
What only Galaxia's own apps -- first party: shipped with it, in its repository's apps/ -- may call: versioned with
Galaxia itself, no promise kept to any other app, free to change in any commit. Any other app is refused each call,
whatever its manifest asks.

    pane = system.at(here)          # here: galaxia.at(instance); the calls of that instance
    pane.agents.view(channel)       # a call as the public ones are made: its parameters in order, a Stream for a stream

A system call named as a public one (agents.send) is the system tier's when such an app makes it: its own parameters,
its reach. `galaxia.has(name)` says whether this dashboard serves one to the app."""

from typing import Any, Dict, List, Optional

from galaxia_interface.protocol import Stream

from . import parts


class SystemAgents(parts.Part):
    _part = "agents"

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
        """the user's own message to any agent of the home, as Chat sends it -> {channel, queued, terminal}: `cid`
        the send's id, which agents.view's turns tell the message it became by; a terminal it opens cols x rows,
        `fullscreen`; `group`, an agent's not started here. Refused while its message box can't take it (busy)
        (capability `chat`)"""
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
        """what any agent of the home asks answered, as the user (capability `chat`)"""
        return self._call("agents.answer", {"channel": channel, "call": call, "choice": choice})

    def interrupt(self, channel: str) -> None:
        """any agent's turn stopped as Chat's Esc stops it: Esc typed into the terminal the dashboard runs for it,
        only while it works or asks, or a message opens its turn -- refused while it starts or is idle, where Esc
        would answer its harness's menu, or rewind (capability `chat`)"""
        return self._call("agents.interrupt", {"channel": channel})

    def state(self, channel: str) -> Dict[str, Any]:
        """{status, turn_over, asking, failing, stopped, name} of any agent of the home (capability `chat`)"""
        return self._call("agents.state", {"channel": channel})

    def transcript(
        self,
        channel: str,
        after: Optional[int] = None,
        before: Optional[int] = None,
        group: Optional[str] = None,
    ) -> Dict[str, Any]:
        """what any agent of the home said and did after a row, or before one: {items: [{row_id, type, parts}]}
        (capability `chat`)"""
        return self._call("agents.transcript", {"channel": channel, "after": after, "before": before, "group": group})

    def view(
        self,
        channel: str,
        group: Optional[str] = None,
        detail: Optional[bool] = None,
        chat: Optional[bool] = None,
        actor: Optional[bool] = None,
    ) -> Stream:
        """what Chat shows of the agent, as the page's stream carries it: items {chat} -- its turns, the one opening,
        its current state, what waits, what Esc took back, and `version`: the same version, the same view -- at
        once and as it changes; and, `detail`, {detail} (agents.detail's) at once and as the agent changes; `chat`
        false: no {chat} (the Details view's: {detail} alone); and, `actor`, {actor} -- the agent as the home
        lists it (its session, its state, what it asks, what Esc took back; null: none) -- and {harnesses} ({info,
        default}: the harnesses' facts, as the home has them) at once and as the home changes (capability `chat`)"""
        return self._call("agents.view", {
            "channel": channel,
            "group": group,
            "detail": detail,
            "chat": chat,
            "actor": actor,
        })

    def detail(self, channel: str, group: Optional[str] = None) -> Dict[str, Any]:
        """what ag recorded of the agent: its calls and reads, what is pending, its tasks and builds (the Details
        view's) (capability `chat`)"""
        return self._call("agents.detail", {"channel": channel, "group": group})

    def upload(self, data: bytes, type: Optional[str] = None, name: Optional[str] = None) -> Dict[str, Any]:
        """a file pasted into a message (an image), kept in the home for its agent to read -> {path}, which the
        message names ([Image: <path>], as Chat writes it); its media type `type`, else guessed from `name`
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
        settings choose); else the one open now, resized (0 x 0: left as it is) -- and what it prints, from all
        that is kept: items {data (bytes), at (where they end), reset (they start over: a full screen drawn
        again)}, then {exit: its code} once its process ends ({exit: null, none: true}: it had none) (capability
        `chat`)"""
        return self._call("agents.terminal", {
            "channel": channel,
            "cols": cols,
            "rows": rows,
            "open": open,
            "fullscreen": fullscreen,
            "group": group,
        })

    def type(self, channel: str, data: bytes) -> None:
        """what was typed in the agent's terminal, as typed (UTF-8) (capability `chat`)"""
        return self._call("agents.type", {"channel": channel, "data": data})

    def resize(self, channel: str, cols: int, rows: int) -> None:
        """the agent's terminal's new size (capability `chat`)"""
        return self._call("agents.resize", {"channel": channel, "cols": cols, "rows": rows})

    def files(
        self,
        channel: str,
        group: Optional[str] = None,
        turn: Optional[int] = None,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the agent's turns and the files and commands of each -- `turn`'s, paths relative to `cwd` (capability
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
        """the agent's changes to the file since then (epoch seconds): {path, changes, home} (capability `chat`)"""
        return self._call("agents.file_changes", {
            "channel": channel,
            "path": path,
            "since": since,
            "group": group,
            "cwd": cwd,
        })

    def image(self, row: int, call: str, group: Optional[str] = None) -> Dict[str, Any]:
        """the image a call's result holds, as stored in event `row`: {type, data (bytes)} (capability `chat`)"""
        return self._call("agents.image", {"row": row, "call": call, "group": group})

    def history(
        self,
        channel: str,
        first: int,
        last: Optional[int] = None,
        group: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the agent's own events from row `first` (to `last`), each clipped -- to its newest, what its model
        answered that no call has stored yet (the Messages view's) (capability `chat`)"""
        return self._call("agents.history", {"channel": channel, "first": first, "last": last, "group": group})

    def context(self, read: int, group: Optional[str] = None) -> Dict[str, Any]:
        """the context one model call (`read`) was given: each item, in order (Details) (capability `chat`)"""
        return self._call("agents.context", {"read": read, "group": group})

    def rename(
        self,
        channel: str,
        name: str,
        group: Optional[str] = None,
        harness: Optional[str] = None,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        """the user's name for the agent ("": none), given to its harness too -> {name, store, error, terminal}
        (capability `chat`)"""
        return self._call("agents.rename", {
            "channel": channel,
            "name": name,
            "group": group,
            "harness": harness,
            "cwd": cwd,
        })

    def close(self, channel: str) -> None:
        """the agent closed, as the list's × closes it: its process ended (its turn cut off) (capability `chat`)"""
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
        again) (capability `chat`)"""
        return self._call("agents.reopen", {
            "channel": channel,
            "cols": cols,
            "rows": rows,
            "fullscreen": fullscreen,
            "group": group,
        })

    def discard(self, channel: str) -> None:
        """an agent that never started -- no process, no conversation -- forgotten (capability `chat`)"""
        return self._call("agents.discard", {"channel": channel})


class SystemCommands(parts.Part):
    _part = "commands"

    def run(self, app: str, command: str, target: Dict[str, Any]) -> Any:
        """a command the user picked, run: app `app`'s `command` handler given `target` ({point, ...}: what it was
        picked on, of the shape that point gives) -> what it answers. Refused unless the app offers that command
        there: in the palette, by a [[menus]] entry at that point, or on its [[status]] item (capability
        `contributions`)"""
        return self._call("commands.run", {"app": app, "command": command, "target": target})


class SystemContributions(parts.Part):
    _part = "contributions"

    def watch(self) -> Stream:
        """what the apps found add to the shared screen (README.md, "Contributions"), now, then again each time it
        changes: {commands: [{app, label, name, title, icon, palette}], menus: [{app, command, on, when}], badges:
        [{app, label, badge, title, icon, group, channel, value, tip}], status: [{app, label, item, title, icon,
        command, text, tip}]} -- for whoever draws a contribution point to draw what is offered there (capability
        `contributions`)"""
        return self._call("contributions.watch", {})


class SystemHistory(parts.Part):
    _part = "history"

    def outline(
        self,
        group: Optional[str] = None,
        channel: Optional[str] = None,
        after: Optional[int] = None,
    ) -> Dict[str, Any]:
        """the group's events after a row (the agent's alone, with `channel`), light, with ag's tasks of them and
        each agent's latest build (capability `chat`)"""
        return self._call("history.outline", {"group": group, "channel": channel, "after": after})

    def event(self, row: int, group: Optional[str] = None) -> Dict[str, Any]:
        """one event, as the transcript shows it, in parts (capability `chat`)"""
        return self._call("history.event", {"row": row, "group": group})

    def search(self, q: str, group: Optional[str] = None, channel: Optional[str] = None) -> Dict[str, Any]:
        """the events whose words hold `q` (the agent's alone, with `channel`): {hits: [{row_id, snippet}], more}
        (capability `chat`)"""
        return self._call("history.search", {"q": q, "group": group, "channel": channel})

    def build(self, channel: str, group: Optional[str] = None) -> Dict[str, Any]:
        """ag asked to build the agent's history now: what its group's policy says came of it (capability `chat`)"""
        return self._call("history.build", {"channel": channel, "group": group})

    def export(self, rows: List[Any], format: Optional[str] = None, group: Optional[str] = None) -> Dict[str, Any]:
        """picked events (each a row, or a [first, last] run) as a file to save: {name, text} -- one Markdown
        transcript ("md") or the events as stored ("json") (capability `chat`)"""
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
        channels, dirs, tokens, prompt_tokens, running}; refused when the history is too long for one call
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
        given, and running, model, output, error, finished (capability `chat`)"""
        return self._call("history.job", {"job": job, "wait": wait})

    def stop(self, job: str) -> None:
        """a history.complete job stopped (capability `chat`)"""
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
        written -> {saved, where}, refused if a file changed since (capability `chat`)"""
        return self._call("history.save", {
            "kind": kind,
            "made": made,
            "target": target,
            "directory": directory,
            "harness": harness,
            "version": version,
        })


class System:
    """The system tier's calls of one instance (`at`), part by part."""

    agents: SystemAgents
    commands: SystemCommands
    contributions: SystemContributions
    history: SystemHistory

    def __init__(self, session: Any, instance: Any) -> None:
        self.agents = SystemAgents(session, instance)
        self.commands = SystemCommands(session, instance)
        self.contributions = SystemContributions(session, instance)
        self.history = SystemHistory(session, instance)


def at(here: Any) -> System:
    """The system tier's calls of `here`'s instance (here: galaxia.at(instance))."""
    return System(here._session, here.instance)
