"""Agents: start, send, stop, answer, close, reopen, discard, rename; agents, state, detail, harnesses, models
(DESIGN.md, "AgentAPI"), done with today's code until stage 3 moves it into the agent layer: the platform's sessions
(sessions.py), its groups (groups.py), names (naming.py) and coordinator agents (coordination.py).

Transitional calls (DESIGN.md's table), what today's routes and modules read until the stage that removes them:

    sessions(), session(agent)         today's rows of the sessions started from the platform (stage 5)
    home_records(group, agents)        today's records of some agents of a group, as the home lists them (stage 4)
    put_away(agent, unused_since)      the platform's process for an agent left unused ended, kept to resume (stage 5)
    actors_op(actor, op, body)         what an agent's `ag actors <op>` asks, done by coordination.py (stage 7)
"""

import contextlib
import sqlite3
from typing import Any, Callable, Dict, List, Optional, Sequence

from galaxia.agents import harnesses
from galaxia.agents.coordination import coordination, groups, naming
from galaxia.agents.log import data
from galaxia.agents.runtime import sessions

from galaxia.agents.model.errors import NotFound, Refused
from galaxia.agents.model.types import COORDINATOR, AgentId, Harness, Renamed, Sent, StartSpec, Started, Version
from .parts import AgentParts
from .today import today_errors


@contextlib.contextmanager
def _refused():
    """today_errors, and today's other refusals with a reason to show (a ValueError: a group's, a name's, an answer's
    that does not fit the question): Refused, the reason its text."""
    try:
        with today_errors():
            yield
    except ValueError as exc:
        raise Refused(str(exc)) from exc


class AgentsCalls:
    parts: AgentParts
    _version: Callable[[], Version]                         # LocalAgentAPI's

    def _dialog(self, agent: AgentId) -> Optional[dict]:
        """What the agent's terminal -- the platform's -- shows asking the user now, where a message typed into it
        would answer the dialog (its harness's `messages_answer_asks`: codex's): a question its turn waits on (a
        message's keys would pick its options), or the plan it asks whether to take (Enter would take it). None:
        nothing, or a harness whose dialogs a message waits for."""
        row = next((x for x in self.parts.sessions.list() if x["session_id"] == agent), None)
        rules = harnesses.get(row.get("harness")) if row is not None else None
        if row is None or rules is None or not rules.messages_answer_asks or not row.get("terminal"):
            return None
        ask = data.asking_of(row["gatherer"], agent, row.get("cwd"))
        if ask is None or ask.get("async") or (row.get("since") or 0) > (ask.get("at") or 0) \
                or (row.get("typed") and row["typed"] >= (ask.get("at") or 0)):
            return None                              # answered as it works; or not shown there, or touched since
        return ask

    # -- commands ------------------------------------------------------------------------------------------------------

    def start(self, spec: StartSpec) -> Started:
        """A new session in the platform's table (sessions.py's `create`), its harness harness_kit's default where
        `spec` names none; its agent starts with its first message. In a group of its own (`alone`), run under `group`
        (groups.py's `start_alone`). A coordinator agent
        (role COORDINATOR): the one over the node `over`, started if it has none (coordination.py's
        `page_coordinator`). Of `spec`, today's code does not take the message, the name, the driver or the
        contributions: the platform sends the first message itself, and gives every agent its tools (stage 5)."""
        started = self.parts.sessions
        harness = spec.harness or harnesses.DEFAULT
        with _refused():
            if spec.role == COORDINATOR:
                if self.parts.crew is None:
                    raise Refused("this platform runs no coordinator agents")
                row = self.parts.crew.page_coordinator(spec.over or "", spec.cwd or None, spec.harness or None)
            elif spec.alone:
                row = groups.start_alone(started, spec.group, spec.cwd, harness, spec.permission_mode, spec.model)
            else:
                row = started.create(spec.group, spec.cwd, spec.permission_mode, harness, spec.model, role=spec.role,
                                     over=spec.over).session()
        return Started(agent=row["session_id"], v=self._version())

    def send(self, agent: AgentId, text: str, *, sender: Optional[str] = None, cid: Optional[str] = None,
             group: Optional[str] = None, cols: int = 120, rows: int = 32,
             fullscreen: Optional[bool] = False) -> Sent:
        """The message typed into its terminal, or one opened for it (`cols` x `rows`, `fullscreen`; None: its
        harness's own way, harness_kit's `fullscreen`), or given to its agent (sessions.py's `send`); one of `group` not
        started here taken into the platform's table first (`adopt`). While the terminal the platform runs for it asks
        whether to take its plan (the Server's `dialog`: codex's), the message is what to change instead ("No, stay in
        Plan mode", then the message). Refused while it waits on a question there, and while its terminal's message box
        cannot take it (its `box` in the details).
        Today's code tells no agent who a message is from but coordination.py's own (`ag actors send`): a message with
        a `sender` -- an app's, to an agent of its own (app_agents.py) -- is typed as the person's would be. It is never
        what to change of a plan: refused while the terminal asks anything, as its message box cannot take it then."""
        started = self.parts.sessions
        with _refused():
            if group and agent:                          # one not started here: in the table, to be messaged
                agent = started.adopt(group, agent).id
            if fullscreen is None:                       # as its harness runs best
                known = started._row(agent)
                rules = harnesses.get(known.harness if known is not None else None)
                fullscreen = rules is None or bool(rules.fullscreen)
            held = (self.parts.dialog or self._dialog)(agent) if sender is None else None
            if held is not None and held.get("kind") == "plan":     # what to change, its plan dialog's own way
                started.answer(agent, held, {"plan": "change", "text": " ".join(text.split())})
                return Sent(v=self._version(), queued=False)
            if held is not None:
                rules = harnesses.get(held.get("harness"))
                raise Refused(f"{rules.label if rules else 'It'} is asking a question in the terminal. Answer it there "
                              "or press Esc to stop the turn.")
            row = started.send(agent, text, cols, rows, fullscreen, cid)
        return Sent(v=self._version(), queued=bool(row.get("queued")))

    def stop(self, agent: AgentId) -> Version:
        """Its turn cut off, its idle agent ended, or its terminal closed (sessions.py's `stop`)."""
        with _refused():
            self.parts.sessions.stop(agent)
        return self._version()

    def answer(self, agent: AgentId, ask_id: str, choice: Dict[str, Any]) -> Version:
        """What it asks whose id is `ask_id` answered with `choice` (answers.py; a menu's, {"pick": its option}): a
        dialog only its terminal's screen shows (data.py's `shown_ask`: a menu as it starts, a permission no hook
        reported), else what its gatherer's records say it asks (`asking_of`: a question, a plan, a permission).
        Refused once that is no longer open. Typed into the platform's terminal for it, with its dialog's keys
        (sessions.py's `answer`)."""
        row = self.session(agent)
        ask = None
        if ask_id:
            shown = data.shown_ask(row.get("shown"), row.get("harness"))
            ask = shown if shown and shown["id"] == ask_id else data.asking_of(row["gatherer"], agent, row.get("cwd"))
        if not ask or (ask.get("id") or ask.get("call")) != ask_id:
            raise Refused("that question is no longer open")
        with _refused():
            self.parts.sessions.answer(agent, ask, choice if isinstance(choice, dict) else {})
        return self._version()

    def discard(self, agent: AgentId) -> Version:
        """One that never started -- no process of it running, no conversation of it in its gatherer (data.py's
        `has_conversation`: an app's notes to an agent it started, which no model call has carried, are none) --
        forgotten: listed nowhere, nothing of it kept (sessions.py's `discard`). Every open page's list is told."""
        row = self.session(agent)
        if data.has_conversation(row["gatherer"], agent):       # a history to keep
            raise Refused("it already has a conversation. Close it instead.")
        with _refused():
            self.parts.sessions.discard(agent)
        self.parts.hub.ring(None, what="list")
        return self._version()

    def rename(self, agent: AgentId, name: str, *, group: Optional[str] = None, harness: Optional[str] = None,
               cwd: Optional[str] = None) -> Renamed:
        """The reader's name for it ("": none): a `name` event in `group`, put in by ag (naming.py), given to its
        harness's own store too (`store`: what was done there, `error`: why not), and -- where the platform runs its
        terminal -- typed there as the harness's own command once its turn is over (sessions.py's `rename`; `terminal`:
        held for it). Its pages told."""
        given = naming.clean(name)
        with _refused():
            naming.record(group or "", agent, given)
        store = error = None
        try:
            store = naming.in_store(harness, self.parts.sessions.own(agent), given, cwd)
        except harnesses.RenameError as exc:
            error = str(exc)
        rules = harnesses.get(harness)
        command = rules.rename_command(given) if rules is not None else None
        terminal = bool(command) and self.parts.sessions.rename(agent, command)
        self.parts.hub.ring(group, agent)                 # every open page's home: one types it, once it may
        return Renamed(v=self._version(), name=given, store=store, error=error, terminal=terminal)

    # -- queries -------------------------------------------------------------------------------------------------------

    def harnesses(self) -> List[Harness]:
        """Those a new session can run on here (sessions.py's `available`), as harness_kit knows each: its label,
        whether it runs in a terminal and headless; harness_kit's DEFAULT first, the one `start` takes for none."""
        out = []
        for name in sorted(sessions.available(), key=lambda n: n != harnesses.DEFAULT):
            h = harnesses.get(name)
            if h is not None:
                out.append(Harness(name=name, label=h.label or name, default=name == harnesses.DEFAULT,
                                   terminal=h.runs_in_terminal, headless=bool(h.headless)))
        return out

    def models(self, harness: str) -> Dict[str, Any]:
        """As the harness lists them (sessions.py's `models`)."""
        return sessions.models(harness)

    # -- transitional (module doc) -------------------------------------------------------------------------------------

    def sessions(self) -> List[Dict[str, Any]]:
        """Every session started from the platform, newest first, as its table has it (sessions.py's `list`)."""
        return self.parts.sessions.list()

    def session(self, agent: AgentId) -> Dict[str, Any]:
        """The agent's session, as `sessions` lists it."""
        row = next((x for x in self.parts.sessions.list() if x["session_id"] == agent), None)
        if row is None:
            raise NotFound(f"no session {agent} started from the platform")
        return row

    def home_records(self, group: str, agents: Sequence[AgentId]) -> List[Dict[str, Any]]:
        """The records of those agents of the group, each with its session, as the home lists them (data.py's
        `actors`): read for them alone."""
        try:
            return data.actors(group, set(agents), self.parts.sessions.list())
        except sqlite3.Error as exc:
            raise Refused(f"{group}'s records were not read: {exc}") from exc

    def put_away(self, agent: AgentId, unused_since: float) -> bool:
        """The platform's own process for the agent ended as the platform's own end ends it, kept -- shown Idle, and
        resumed by its next message or terminal -- if nothing was done with it since `unused_since` (sessions.py's
        `put_away`): whether it was."""
        return self.parts.sessions.put_away(agent, unused_since)

    def actors_op(self, actor: str, op: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """What the agent `actor`'s `ag actors <op>` asked, `body` its options: coordination.py's answer."""
        crew = self.parts.crew
        if crew is None:
            raise Refused("this platform runs no coordination")
        text = lambda k: str(body.get(k) or "")              # noqa: E731
        given = lambda k: text(k) or None                     # noqa: E731
        with _refused():
            if op == "list":
                return crew.list(actor, bool(body.get("all")))
            if op == "show":
                return crew.show(actor, text("ref"))
            if op == "who":
                return crew.who(actor, text("path"))
            if op == "send":
                conflict = body.get("with")
                return crew.send(actor, text("ref"), text("text"),
                                 [str(w) for w in conflict] if isinstance(conflict, list) else [])
            if op == "coordinators":
                return crew.coordinators_of(actor)
            if op == "new":                                      # an app's agent: `app` (or the older {<app>: true})
                if body.get("branch") or body.get("approve"):    # an older ag's --branch, --approve
                    raise Refused("an actor on a branch of its own: agent branches were removed. Start it without "
                                  "--branch and --approve: it works in its folder")
                asked = {**{n: True for n in crew.starters() if body.get(n) is True},
                         **({text("app"): True} if given("app") else {})}
                return crew.new(actor, text("text"), given("cwd"), given("harness"), given("model"), given("like"),
                                given("name"), folder=given("folder"), group=given("group"), **asked)
            if op == "apps":
                return crew.apps_offering()
            if op == "when":
                return crew.when(actor, text("ref"), text("note"))
            if op == "watches":
                return crew.watches(actor)
            if op == "unwatch":
                return crew.unwatch(actor, body.get("watch"))
            if op == "save":
                return crew.save(actor, text("ref"), given("folder"), bool(body.get("unfiled")))
            if op == "unsave":
                return crew.unsave(actor, text("ref"))
            if op == "folders":
                return crew.folders(actor)
            if op == "folder":
                return crew.folder(actor, text("do"), text("name"), text("to"), given("group"))
            if op == "move":
                refs = body.get("refs")
                return crew.move(actor, [str(r) for r in refs] if isinstance(refs, list) else [], text("folder"),
                                 given("group"))
            if op == "alone":
                return crew.alone(actor, text("ref"))
            raise coordination.CoordinationError(f"no `ag actors {op}`: one of list, coordinators, show, who, send, "
                                                 "new, when, watches, unwatch, save, unsave, folders, folder, move, "
                                                 "alone")
