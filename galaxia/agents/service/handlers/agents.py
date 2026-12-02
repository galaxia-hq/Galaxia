"""Agents: start, send, stop, answer, close, reopen, discard, rename; agents, state, detail, harnesses, models
(DESIGN.md, "AgentAPI"): execution's agents (the parts' `execution` and `runtime`), organization's groups and names
(`organization`), knowledge's reads of them (`knowledge`), and the coordinator agents (service/actors.py).

Transitional calls (DESIGN.md's table), what today's routes and modules read until the stage that removes them:

    sessions(), session(agent)         today's rows of the sessions started from the platform (stage 5)
    home_records(group, agents)        today's records of some agents of a group, as the home lists them (stage 4)
    put_away(agent, unused_since)      the platform's process for an agent left unused ended, kept to resume (stage 5)
    actors_op(actor, op, body)         what an agent's `galaxia actors <op>` asks, done by coordination's actors.py, its reads by the view's actors.py -- but
                                       what the list's folders are, the application's (`folders`, `folder`, `move`,
                                       `save`, `unsave`, `alone`), which asks `reach` and `find` for its answers
"""

import contextlib
from typing import Any, Callable, Dict, List, Optional, Sequence

from galaxia.agents import harnesses
from galaxia.agents.organization.errors import CoordinationError
from galaxia.agents.service import listing as view_actors

from galaxia.agents.model.errors import Refused
from galaxia.agents.protocols.agent_api import AgentId, Harness, Renamed, Sent, StartSpec, Started, Version
from galaxia.agents.model.agent import COORDINATOR, GroupId
from galaxia.agents.model.ask import PLAN, Asked, Choice
from galaxia.agents.model.agent import HarnessName
from galaxia.agents.model.plain import is_list
from galaxia.agents.service.handlers.parts import AgentParts
from galaxia.agents.service.handlers.today import today_errors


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
    _given: Callable[[], Any]                               # LocalAgentAPI's

    def _dialog(self, agent: AgentId) -> Optional[Asked]:
        """What the agent's terminal -- the platform's -- shows asking the user now, where a message typed into it
        would answer the dialog (its harness's `messages_answer_asks`: codex's): a question its turn waits on (a
        message's keys would pick its options), or the plan it asks whether to take (Enter would take it). None:
        nothing, or a harness whose dialogs a message waits for."""
        row = next((x for x in self.parts.execution.list() if x.agent.id == agent), None)
        rules = harnesses.get(row.agent.harness) if row is not None else None
        now = row.now if row is not None else None
        if row is None or now is None or rules is None or not rules.messages_answer_asks or not now.terminal:
            return None
        said = self.parts.knowledge.asking_of(row.agent.group, agent, row.agent.cwd, self.parts.follower)
        ask = Asked.of(said, row.agent.harness) if said is not None else None
        if ask is None or ask.goes_on or (now.since or 0) > (ask.at or 0) or (now.typed and now.typed >= (ask.at or 0)):
            return None                              # answered as it works; or not shown there, or touched since
        return ask

    # -- commands ------------------------------------------------------------------------------------------------------

    def start(self, spec: StartSpec) -> Started:
        """A new session in the platform's table (execution's `create`), on the harness `spec` names (StartSpec's
        default where its maker named none); its agent starts with its first message. In a group of its own (`alone`), run under `group`
        (groups.py's `start_alone`). A coordinator agent (role COORDINATOR): a new one in `group`, or on its own run
        under it (`alone`), with no message yet, its harness the first that runs here where `spec` names none
        (coordination's actors.py `start`) -- covering no one until its scope is set (`set_scope`). Of `spec`, today's code
        does not take the message, the name, the driver or the contributions: the platform sends the first message
        itself, and gives every agent its tools (stage 5)."""
        started = self.parts.execution
        harness = HarnessName(spec.harness)
        with _refused():
            if spec.role == COORDINATOR:
                if self.parts.coordination is None:
                    raise Refused("this platform runs no coordinator agents")
                made = self.parts.coordination.start(spec.group, spec.cwd or None, harness, spec.model,
                                                     alone=spec.alone)
            elif spec.alone:
                made = self.parts.organization.start_alone(started, spec.group, spec.cwd, harness, spec.permission_mode,
                                                           spec.model)
            else:
                made = started.create(spec.group, spec.cwd, spec.permission_mode, harness=harness, model=spec.model,
                                      role=spec.role)
        return Started(agent=made.id, v=self._version())

    def send(self, agent: AgentId, text: str, *, sender: Optional[str] = None, cid: Optional[str] = None,
             group: Optional[GroupId] = None, cols: int = 120, rows: int = 32,
             fullscreen: Optional[bool] = False) -> Sent:
        """The message typed into its terminal, or one opened for it (`cols` x `rows`, `fullscreen`; None: its
        harness's own way, harness_kit's `fullscreen`), or given to its agent (sessions.py's `send`); one of `group` not
        started here taken into the platform's table first (`adopt`). While the terminal the platform runs for it asks
        whether to take its plan (the Server's `dialog`: codex's), the message is what to change instead ("No, stay in
        Plan mode", then the message). Refused while it waits on a question there, and while its terminal's message box
        cannot take it (its `box` in the details).
        Today's code tells no agent who a message is from but coordination's own (`galaxia actors send`): a message with
        a `sender` -- an app's, to an agent of its own (app_agents.py) -- is typed as the person's would be. It is never
        what to change of a plan: refused while the terminal asks anything, as its message box cannot take it then."""
        started = self.parts.execution
        with _refused():
            if group and agent:                          # one not started here: in the table, to be messaged
                agent = started.adopt(group, agent).id
            if fullscreen is None:                       # as its harness runs best
                known = self.parts.runtime.row(agent)
                rules = harnesses.get(known.harness if known is not None else None)
                fullscreen = rules is None or bool(rules.fullscreen)
            held = (self.parts.dialog or self._dialog)(agent) if sender is None else None
            if held is not None and held.kind == PLAN:              # what to change, its plan dialog's own way
                started.answer(agent, held, Choice({"plan": "change", "text": " ".join(text.split())}))
                return Sent(v=self._version(), queued=False)
            if held is not None:
                rules = harnesses.get(held.harness)
                raise Refused(f"{rules.label if rules else 'It'} is asking a question in the terminal. Answer it there "
                              "or press Esc to stop the turn.")
            got = started.send(agent, text, cols, rows, fullscreen, cid)
        return Sent(v=self._version(), queued=bool(got.now is not None and got.now.queued))

    def stop(self, agent: AgentId) -> Version:
        """Its turn cut off, its idle agent ended, or its terminal closed (sessions.py's `stop`)."""
        with _refused():
            self.parts.execution.stop(agent)
        return self._version()

    def answer(self, agent: AgentId, ask_id: str, choice: Dict[str, Any]) -> Version:
        """What it asks whose id is `ask_id` answered with `choice` (answers.py; a menu's, {"pick": its option}): a
        dialog only its terminal's screen shows (status.py's `shown_ask`: a menu as it starts, a permission no hook
        reported), else what its group's records say it asks (`asking_of`: a question, a plan, a permission).
        Refused once that is no longer open. Typed into the platform's terminal for it, with its dialog's keys
        (sessions.py's `answer`)."""
        row = self.parts.knowledge.session(self.parts.sessions, agent)
        said = None
        if ask_id:
            shown = self.parts.knowledge.shown_ask(row.now.shown if row.now is not None else None, row.agent.harness)
            said = shown if shown and shown["id"] == ask_id else \
                self.parts.knowledge.asking_of(row.agent.group, agent, row.agent.cwd, self.parts.follower)
        ask = Asked.of(said, row.agent.harness) if said else None   # (typed here, at AgentAPI's edge: the wire's its id
        #                                                              and a choice)
        if ask is None or ask.names != ask_id:
            raise Refused("that question is no longer open")
        with _refused():
            self.parts.execution.answer(agent, ask, Choice.of(choice))
        return self._version()

    def discard(self, agent: AgentId) -> Version:
        """One that never started -- no process of it running, no conversation of it in its group (the view's
        `has_conversation`: an app's notes to an agent it started, which no model call has carried, are none) --
        forgotten: listed nowhere, nothing of it kept (sessions.py's `discard`). Every open page's list is told."""
        row = self.parts.knowledge.session(self.parts.sessions, agent).agent
        if self.parts.knowledge.has_conversation(row.group, agent):       # a history to keep
            raise Refused("it already has a conversation. Close it instead.")
        with _refused():
            self.parts.execution.discard(agent)
        self.parts.hub.ring(None, what="list")
        return self._version()

    def rename(self, agent: AgentId, name: str, *, group: Optional[GroupId] = None, harness: Optional[str] = None,
               cwd: Optional[str] = None) -> Renamed:
        """The reader's name for it ("": none): a `name` event in `group`, put in by ag (naming.py), given to its
        harness's own store too (`store`: what was done there, `error`: why not), and -- where the platform runs its
        terminal -- typed there as the harness's own command once its turn is over (sessions.py's `rename`; `terminal`:
        held for it). Its pages told."""
        given = self.parts.organization.clean_name(name)
        named = HarnessName(harness) if harness else None      # (the wire's: the harness the page says it runs)
        with _refused():
            self.parts.organization.record_name(group or "", agent, given)
        store = error = None
        try:
            store = self.parts.runtime.tell_name(named, self.parts.execution.own(agent), given, cwd)
        except harnesses.RenameError as exc:
            error = str(exc)
        rules = harnesses.get(named)
        command = rules.rename_command(given) if rules is not None else None
        terminal = bool(command) and self.parts.execution.rename(agent, command)
        self.parts.hub.ring(group, agent)                 # every open page's home: one types it, once it may
        return Renamed(v=self._version(), name=given, store=store, error=error, terminal=terminal)

    # -- queries -------------------------------------------------------------------------------------------------------

    def harnesses(self) -> List[Harness]:
        """Those a new agent can run on here (execution's `available`), as each harness's class knows it: its label,
        whether it runs in a terminal and headless; the harnesses' DEFAULT first, the one `start` takes for none."""
        out: List[Harness] = []
        for name in sorted(self.parts.runtime.available(), key=lambda n: n != harnesses.DEFAULT):
            h = harnesses.get(HarnessName(name))
            if h is not None:
                out.append(Harness(name=name, label=h.label or name, default=name == harnesses.DEFAULT,
                                   terminal=h.runs_in_terminal, headless=bool(h.headless)))
        return out

    def models(self, harness: str) -> Dict[str, Any]:
        """As the harness lists them (execution's `models`): `harness` the wire's, named."""
        return self.parts.runtime.models(HarnessName(harness))

    # -- transitional (module doc) -------------------------------------------------------------------------------------

    def sessions(self) -> List[Dict[str, Any]]:
        """Every session started from the platform, newest first (the view's agents.sessions), as the wire has it."""
        knowledge = self.parts.knowledge
        session_of = knowledge.session_of                # (looked up once, not for each agent)
        return [session_of(s) for s in knowledge.sessions(self.parts.sessions)]

    def session(self, agent: AgentId) -> Dict[str, Any]:
        """The agent's session, as `sessions` lists it (the view's agents.session)."""
        return self.parts.knowledge.session_of(self.parts.knowledge.session(self.parts.sessions, agent))

    def home_records(self, group: GroupId, agents: Sequence[AgentId]) -> List[Dict[str, Any]]:
        """Those agents of the group as the home lists them (the view's agents.home_records)."""
        return self.parts.knowledge.home_records(self.parts.sessions, group, agents, self._given())

    def put_away(self, agent: AgentId, unused_since: float) -> bool:
        """The platform's own process for the agent ended as the platform's own end ends it, kept -- shown Idle, and
        resumed by its next message or terminal -- if nothing was done with it since `unused_since` (sessions.py's
        `put_away`): whether it was."""
        return self.parts.execution.put_away(agent, unused_since)

    def actors_op(self, actor: str, op: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """What the agent `actor`'s `galaxia actors <op>` asked, `body` its options: coordination's answer (its reads the view's)."""
        coordination = self.parts.coordination
        if coordination is None:
            raise Refused("this platform runs no coordination")
        text: Callable[[str], str] = lambda k: str(body.get(k) or "")              # noqa: E731
        given: Callable[[str], Optional[str]] = lambda k: text(k) or None         # noqa: E731
        with _refused():
            if op == "list":
                return view_actors.listed(coordination, actor, bool(body.get("all")))
            if op == "show":
                return view_actors.show(coordination, actor, text("ref"))
            if op == "who":
                return view_actors.who(coordination, actor, text("path"))
            if op == "send":
                conflict = body.get("with")
                return coordination.send(actor, text("ref"), text("text"),
                                 [str(w) for w in conflict] if is_list(conflict) else [])
            if op == "coordinators":
                return view_actors.coordinators_of(coordination, actor)
            if op == "new":                                      # an app's agent: `app` (or the older {<app>: true})
                if body.get("branch") or body.get("approve"):    # an older ag's --branch, --approve
                    raise Refused("an actor on a branch of its own: agent branches were removed. Start it without "
                                  "--branch and --approve: it works in its folder")
                asked = {**{n: True for n in coordination.starters() if body.get(n) is True},
                         **({text("app"): True} if given("app") else {})}
                return coordination.new(actor, text("text"), given("cwd"), given("harness"), given("model"),
                                        given("like"),
                                given("name"), group=given("group"), **asked)
            if op == "apps":
                return coordination.apps_offering()
            if op == "when":
                return coordination.when(actor, text("ref"), text("note"))
            if op == "watches":
                return coordination.watches(actor)
            if op == "unwatch":
                return coordination.unwatch(actor, body.get("watch"))
            if op == "reach":                                    # the application's, for its own answers
                return view_actors.reach_of(coordination, actor)
            if op == "find":
                return view_actors.find(coordination, actor, text("ref"), bool(body.get("ownable")))
            raise CoordinationError(f"no `galaxia actors {op}`: one of list, coordinators, show, who, send, "
                                                 "new, when, watches, unwatch, save, unsave, folders, folder, move, "
                                                 "alone")
