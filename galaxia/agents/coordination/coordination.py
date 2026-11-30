"""Actors talking to one another, and the COORDINATOR AGENTS that coordinate them for the user -- through the
platform, which runs them. Every actor of a group is told (the guide, ag's policy) that the others exist and how to
reach them: `ag actors` (ag/cli/actors.py), run in its shell, asks this platform (api/sessions.py's /api/actors/<op>):

    list      the actors of its group, those not closed (`all`: every one): each one's id, name, status, harness,
              directory, what it was last asked and its recap -- and the coordinator agents over it, the nearest first;
              a coordinator agent's: those its scope covers
    coordinators   the coordinator agents over the asker, the nearest first -- and, a coordinator agent's, those under it
    show      one actor: that, what it said last, and the files its latest turn changed (files.py's `files`)
    who       the actors that changed a file lately, the latest first (files.py's `writers`): those the asker reaches
              in full, any other by its id and group alone -- so an actor in a conflict across groups can name it
    send      a message to an actor, typed into its terminal as a message of its conversation, as Chat sends one
              (sessions.py's `send`: its terminal opened for it, if it has none open), in an envelope saying who it is
              from and how to answer (`envelope`) -- `coordinator` names the coordinator agent of the smallest scope
              over the asker and the actors given `with` (scopes.py), none started for it
    new       a new actor in the asker's group -- a coordinator agent's over groups: in `group`, one of them -- started
              with a message: in a directory, on a harness and model, as given, else as the actor it is `like` has them,
              else as the asker's -- or an app's actor (`--<name>`, an app that starts an agent of its own: the
              application's side's `start_app_agent`): a new one of the app on the directory, its actor attached to it
              and named as asked -- a DocWriter's (`docwriter`), writing with the user there, its edits proposals the
              user accepts or rejects in DocWriter; a Browser's (`browser`), a Chrome tab in the platform the actor and
              the user use together
    when      the asker told, by an update in its conversation, once an actor's turn is over (WATCHES)
    watches   what the asker asked to be told and has not been yet; `unwatch`, one of them dropped
    alone     an actor taken out of every group (groups.py's `alone`)

and, for the application, which answers the rest of `ag actors` itself -- the list's folders (`folders`, `folder`,
`move`, `save`): what the asker can name (`reach`), and the agent a name names for it (`find`).

The asker is the actor whose command it is, by the id the command found (its harness's own session variable, else
sessions.py's ACTOR_VAR, set in every session the platform starts): a session started here, by its id or the one it
was started under, else any channel of the home's gatherers. Its gatherer is that channel's.

A COORDINATOR AGENT has a SCOPE (scopes.py, the model's Scope): whom it coordinates, as the application set it
(AgentAPI's `set_scope`) -- every group, some groups, some agents -- with the application's name for it, its label.
There is none until the user starts one; one with no scope set covers no one. It is a session like any other -- one in
a group (the application starts one over a group, or over part of one, there) is of that group, so its context holds
what the user asked the group's actors; one on its own (`self:<channel>`, started so over several groups) READS the
groups its scope covers -- kept in the platform's table with the role COORDINATOR, and run with `instructions` added
to its harness's own on every run: the file gatherer_agent.md beside this module, or the home's own copy of it
(<home>/agent_layer/gatherer_agent.md), read anew for each run, its scope filled in -- a change to it is what the
agent is told next.

What it can name is what its scope covers (`_reach`) -- one in a group, the actors of its group its scope covers; one
on its own, the actors of the groups its scope covers whole: it messages, shows and watches actors there alone -- and
the coordinator agents whose scopes its own includes or that include it. An actor names the actors of its group, and
the coordinator agents whose scopes cover it.

Its channel is PRIVATE: no other actor's context shows what is said in it. The policy reads that from a `role` record
in it ({role: "coordinator", private: true, reads}; ag's proactive_context_manager, `unseen`), which the
platform puts there, and again whenever the groups it reads change (`_mark_roles`): the agent sees the
requests of the actors it is shown, they see none of its.
The messages it and the actors send one another are not shown to the others either (the policy's
`unshared_openings`, which these envelopes open with).

Each message is kept in its sender's channel as an `actor_message` event (actions.py's `record`) -- {to, to_name, text,
kind: "send" or "new"} -- which Chat shows in the sender's turn; the message itself is the receiver's, in its
conversation, where Chat knows it by its envelope (the page's `envelope`, ENVELOPE here).

WATCHES, kept by the store (galaxia/agents/store/watches.py, typed as the model's Watch), one per watch:

    id            its number, by which it is dropped
    gatherer      the gatherer of both actors
    watcher       the channel to tell
    target        the channel watched
    note          what the watcher asked to be reminded of when told ("" none)
    created       when it was asked (epoch seconds)
    seen_running  1 once the target was seen at work since
    fired         when the watcher was told (epoch seconds); 0 not yet
    outcome       what telling it did: "told", or why it could not be told; "due <status>: why" (fired still 0) while
                  the watcher's message box could not take it

`Watches` looks at them every WATCH_CHECK seconds: a target is done once it no longer works -- idle, closed, or
stopped on an error; not while it waits on the user, nor while work it left running in the background (which wakes it
again) goes on -- after it was seen at work, or WATCH_GRACE seconds after the watch was asked, never seen at work (idle
already, and nothing woke it). The watcher is then sent
what it asked to be told, with what the target was asked and said last. A watcher whose message box cannot take it
then -- a dialog or a question open in its terminal, something typed there and not sent (sessions.py's NotAtBox) -- is
told at each later look until it can be, of the end it missed, whatever its target does meanwhile.

THE APPLICATION'S SIDE (galaxia.agents.api.application), handed to Coordination (`application`): what it reads of the
records the application keeps -- which actors are saved, the groups' titles, the apps and their instances -- and asks
of it -- an app's actor started; the changes of groups it makes tell it what moved (groups.py's `Groups`). None given:
the agent layer alone (NoApplication), nothing saved and no apps.
"""

import json
import os
import re
import sqlite3
import threading
import time
import uuid
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Tuple

from galaxia.agents import harnesses
from galaxia.agents.model import roles
from galaxia.agents.model.application import Application, NoApplication
from galaxia.agents.model.errors import AgentAPIError
from galaxia.agents.coordination import groups, naming
from galaxia.agents.coordination.scopes import Scopes, alone as _alone, unset
from galaxia.agents.log import data
from galaxia.agents.view import events, files, calls as readings
from galaxia.agents.runtime import actions, sessions
from galaxia.agents.model.records import Watch
from galaxia.agents.model.types import Scope
from galaxia.agents.store import home, own, scopes as kept_scopes, watches, db as store

COORDINATOR = sessions.COORDINATOR
ALIASES = ("gatherer", "gatherer-agent", "coordinator")   # what `send`, `show` and `when` take for a coordinator agent
NAME = data.COORDINATOR_NAME
ASKED_CHARS = 300               # the most of what an actor was asked, in a list
SAID_CHARS = 1500               # the most of what it said last, in `show` and a watch's message
MESSAGE_CHARS = 20000           # the longest message sent
NOTE_CHARS = 2000               # the longest note a watch keeps
WHO_SECONDS = 24 * 3600         # how far back `who` looks
WATCH_CHECK = 3.0               # how often the watches are looked at
WATCH_GRACE = 20.0              # a target never seen at work: over, this long after the watch was asked
STOP_WAIT = 10.0                # seconds `close` waits for a look at the watches under way to end
#: An actor at work: its turn not over -- waiting on the user, or on work it left running in the background, which
#: wakes it again when done (Claude Code's background commands, agents and monitors).
BUSY = (data.RUNNING, data.ASKING, data.BACKGROUND)
DUE = "due "                     # a watch's outcome while its watcher's box could not take it: "due <status>: why"
ACTOR_MESSAGE = "actor_message"
ROLE = "role"                                       # the record that makes the gatherer agent's channel private
ALONE = "self:"                                     # an actor on its own's group of one (groups.py): no coordinator
INSTRUCTIONS_FILE = "gatherer_agent.md"             # what the coordinator agent is told (`instructions`), beside this module
INSTRUCTIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), INSTRUCTIONS_FILE)

# The envelope a message goes in, its first line saying who it is from and how to answer, then a blank line, then the
# message: from a coordinator agent (the node it is over, `everything` or its label as JSON, and its id to answer to),
# or from another actor (its id, and its name as JSON). ENVELOPE reads it back (as the page's `envelope` does, the same
# pattern) -- also with its lines made one, as data.py's `last_user_message` has a message, and as those from before
# coordinator agents had nodes said it ("the gatherer agent", "the coordinator agent", answered to `coordinator`). A
# watch's news (`update`) is no one's message: its first line says which watch and what became of the actor watched,
# then what it was asked and said last, and the watcher's note (UPDATE reads it back).
FROM_COORDINATOR = 'Message from the coordinator agent{over} (answer it with: ag actors send {id} "..."):'
FROM_ACTOR = 'Message from actor {id}{name} (answer it with: ag actors send {id} "..."):'
ENVELOPE = re.compile(r'^Message from (the (?:gatherer|coordinator) agent(?: over (everything|"(?:[^"\\]|\\.)*"))?|'
                      r'actor ([\w-]+)(?:, ("(?:[^"\\]|\\.)*"))?)'
                      r'(?: \(answer it with: (?:ag actors send ([\w-]+) )?[^\n]*?\))?:\s+([\s\S]*)$')
UPDATE_HEAD = "Update (you asked with `ag actors when`, watch {n}): actor {id}{name} is done: {how}."
UPDATE = re.compile(r'^Update \(you asked with `ag actors when`, watch (\d+)\): actor ([\w-]+)(?: \(("(?:[^"\\]|\\.)*")\))?'
                    r' is done: ([^\n]*?)\.(?:\s+([\s\S]*))?$')

class CoordinationError(sessions.SessionError):
    """What an actor asked that cannot be done: its command prints the text."""


def envelope(sender: dict, text: str) -> str:
    """`text` as the receiver gets it, from `sender`: {"kind": "coordinator", "id": its id, "over": the label of its scope
    (its scope's label; "everything" for all)}, or {"kind": "actor", "id": its id, "name": its name or None}."""
    if sender["kind"] == "coordinator":
        over = sender.get("over")
        head = FROM_COORDINATOR.format(over="" if not over else " over everything" if over == "everything"
                                       else f" over {json.dumps(over)}", id=sender.get("id") or "coordinator")
    else:
        head = FROM_ACTOR.format(id=sender["id"], name=f", {json.dumps(sender['name'])}" if sender.get("name") else "")
    return f"{head}\n\n{text.strip()}"


def update(n: int, target: str, name: Optional[str], how: str, text: str) -> str:
    """A watch's news, watch `n`'s: the actor `target` (its `name`) is done (`how`), then `text`."""
    head = UPDATE_HEAD.format(n=n, id=target, name=f" ({json.dumps(name)})" if name else "", how=how)
    return f"{head}\n\n{text.strip()}" if text.strip() else head


def opened(text: str) -> Optional[dict]:
    """A message's envelope read back: {"from": "actor", "id", "name", "text"}, or {"from": "coordinator", "id" (its, to
    answer to: None in one from before), "name": None, "over" (its node's label; None in one from before), "text"} --
    or a watch's news, {"from": "update", "id" (the actor watched), "name", "how", "watch", "text"}; None for a message
    in neither."""
    m = UPDATE.match(text or "")
    if m is not None:
        try:
            name = json.loads(m.group(3)) if m.group(3) else None
        except ValueError:
            name = None
        return {"from": "update", "id": m.group(2), "name": name, "how": m.group(4), "watch": int(m.group(1)),
                "text": m.group(5) or ""}
    m = ENVELOPE.match(text or "")
    if m is None:
        return None
    if m.group(1).startswith("the "):                  # a coordinator agent's: its old names too
        over = m.group(2)
        try:
            over = json.loads(over) if over and over != "everything" else over
        except ValueError:
            over = None
        reply = m.group(5)
        return {"from": "coordinator", "id": None if not reply or reply.lower() in ALIASES else reply, "name": None,
                "over": over, "text": m.group(6)}
    try:
        name = json.loads(m.group(4)) if m.group(4) else None
    except ValueError:
        name = None
    return {"from": "actor", "id": m.group(3), "name": name, "text": m.group(6)}


def _kind(scope: Scope, group: str) -> str:
    """What a coordinator agent's scope is over, for its words alone (`instructions`, its name): "all"; "groups", one
    on its own (it was started so over several groups); "group", one whose scope covers its group whole; else "part"
    (part of its group: the actors the application listed)."""
    if scope.all:
        return "all"
    if _alone(group):
        return "groups"
    return "group" if group in scope.groups else "part"


def _described(scope: Scope, group: str, reads: List[str]) -> str:
    """A scope at more length, for a coordinator agent's instructions: 'the scope Figures, in the group paper'."""
    kind, label = _kind(scope, group), scope.label
    if scope.empty():
        return "a scope that holds no one now"
    if kind == "all":
        return "everything: every group of the user's"
    if kind == "groups":
        return f"the scope {label}" + (f", which holds the groups {_and(reads)}" if reads else "")
    if kind == "group":
        return f"the group {label or group}"
    own = label[len(group) + 1:] if label.startswith(group + "/") else label
    return f"the scope {own}, in the group {group}"


def crew_name(scope: Scope, group: str, titles: Dict[str, str]) -> str:
    """A coordinator agent's name, after its scope: "Figures coordinator" (its label's last name), "Paper coordinator"
    (over its group whole: the group's title, `titles`'s), "Everything coordinator"."""
    kind = _kind(scope, group)
    if kind == "all":
        base = "Everything"
    elif kind == "group":
        base = str(titles.get(group) or group)
    else:
        base = scope.label.split("/")[-1]
    return f"{base or 'Folder'} coordinator"


def names(rows: Iterable[dict], titles: Dict[str, str]) -> Dict[str, str]:
    """{session id: its name (`crew_name`)} of the coordinator agents among `rows` (sessions.py's), one over a group
    named after its title of `titles` ({group: the user's title for it})."""
    crews = [r for r in rows if r.get("role") == COORDINATOR]
    if not crews:
        return {}
    sc = Scopes(crews, kept_scopes.every(), lambda agent: None)
    return {r["session_id"]: crew_name(sc.of(r["session_id"]), str(r.get("gatherer") or ""), titles) for r in crews}


def instructions(gatherer: str, channel: Optional[str] = None) -> str:
    """What the coordinator agent of the session `channel` in `gatherer` is told, on every run, besides its harness's
    own instructions: the INSTRUCTIONS file -- the home's own (<home>/agent_layer/gatherer_agent.md: the store's
    own.py), else the platform's -- read anew for each run, so a change to it is what the next run is told. In it, its
    scope: `{over}` (its label, as its messages name it), `{over_long}`, `{reads}` (whose requests it is shown),
    `{across}` (", across the groups in it" over several groups), `{paths}` (how a folder's path starts there, as the
    application names them), `{id}` (its own, `channel`), and `{gatherer}` (the group it runs in)."""
    scope = (kept_scopes.get(channel) if channel else None) or unset(gatherer)
    kind = _kind(scope, gatherer)
    label = scope.label or gatherer
    shown = _home_groups() if scope.all else sorted(dict.fromkeys(scope.groups)) if kind == "groups" else [gatherer]
    paths = {"all": "with the group's name (`paper/Figures`)",
             "groups": "with the group's name (`paper/Figures`)",
             "group": "from the group's top (`Figures/Plots`)",
             "part": "from your scope down (`Plots`, a folder in it)"}[kind]
    fill = {"{over}": "everything" if label == "everything" else json.dumps(label),
            "{over_long}": _described(scope, gatherer, shown),
            "{reads}": ("the group " if len(shown) == 1 else "the groups ") + _and(shown) if shown else "no group",
            "{across}": ", across the groups in it" if kind in ("all", "groups") else "",
            "{paths}": paths, "{id}": channel or "", "{gatherer}": gatherer}
    for path in (own.instructions_file(), INSTRUCTIONS):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        for k, v in fill.items():
            text = text.replace(k, v)
        return text
    raise CoordinationError(f"no instructions for the coordinator agent: {INSTRUCTIONS} is missing")


def _home_groups() -> List[str]:
    """The home's groups, by name (but those on their own): what a scope over everything covers, now."""
    return sorted(g for g in data.gatherer_names() if not _alone(g))


def _and(names: Iterable[str]) -> str:
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


class Coordination:
    """What actors ask the platform (module doc), and the watches: `started`, the platform's sessions, which run the
    actors; `ring(gatherer)`, told when a gatherer's actors changed; `application`, the application's side (module
    doc). A new actor may be an app's (`starters`: the apps that start one). Thread-safe: the server's handlers share one, and its watches are looked at
    on a thread of its own, until `close`."""

    def __init__(self, started: "sessions.Sessions", ring: Optional[Callable[[Optional[str]], None]] = None,
                 watch: bool = True, application: Optional[Application] = None):
        self.started, self.ring = started, ring
        self.application: Application = application if application is not None else NoApplication()
        self.groups = groups.Groups(self.application)            # the changes of groups, the application told of them
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.marked: Dict[str, dict] = {}        # each coordinator agent's role record, as last put in (`_mark_roles`)
        self.thread: Optional[threading.Thread] = None
        if watch:
            self.thread = threading.Thread(target=self._run, name="ag-watches", daemon=True)
            self.thread.start()

    # ---- what the application keeps (module doc)

    def _saved(self, gatherer: str) -> dict:
        """{channel: when saved} of `gatherer`'s actors: the application's."""
        return self.application.saved(gatherer)

    def _label(self, app: str) -> str:
        got = self.application.apps().get(app)
        return got.label if got is not None else app

    def _app_of(self, s: dict) -> Optional[str]:
        """The app whose actor the session is (its role, roles.py's `role_of`: DocWriter's), of the apps the
        application runs; else None."""
        got = roles.role_of(s)
        return got[0] if got and got[0] in self.application.apps() else None

    def starters(self) -> Dict[str, Any]:
        """The apps the application runs that start an agent of their own, by name (its side's `apps`): what `ag actors
        new --<name>` may ask for."""
        return {n: a for n, a in self.application.apps().items() if a.starts_agent}

    def apps_offering(self) -> dict:
        """`ag actors apps`: the apps whose own agent `ag actors new --<name>` starts -- each its name, label and what
        it is (none installed: none)."""
        return {"apps": [{"name": n, "label": a.label, "about": a.about} for n, a in sorted(self.starters().items())]}

    # ---- the scopes

    def scopes(self, rows: Optional[List[dict]] = None) -> Scopes:
        """Every coordinator agent's scope, as the store keeps them, and an agent's group as the log has it now (the
        home's one database's records), else as its session's row does."""
        rows = self.started.list() if rows is None else rows
        now_in, by_row = data.groups_now(), {r["session_id"]: r["gatherer"] for r in rows}
        started = {r["started_as"]: r["session_id"] for r in rows if r.get("started_as")}

        def group_of(agent: str) -> Optional[str]:
            agent = started.get(agent, agent)
            return now_in.get(agent) or by_row.get(agent)
        return Scopes(rows, kept_scopes.every(), group_of)

    def set_scope(self, coordinator: str, scope: Scope) -> bool:
        """The coordinator agent's scope from now on, whole (a repeat changes nothing) -> whether it changed; its role
        record put in again if what it should say changed (`_mark_roles`). CoordinationError: no such coordinator
        agent."""
        row = next((r for r in self.started.list() if r["session_id"] == coordinator), None)
        if row is None or row.get("role") != COORDINATOR:
            raise CoordinationError(f"no coordinator agent {coordinator}")
        changed = kept_scopes.put(coordinator, scope)
        if changed:
            self._mark_roles([row])
        return changed

    def start(self, group: str, cwd: Optional[str] = None, harness: Optional[str] = None,
              model: Optional[str] = None, alone: bool = False) -> dict:
        """A new coordinator agent, with no message yet: in `cwd` (else the user's home), on `harness` (else the first
        harness that can run here, in harness_kit's order) and `model` -- a session of the group `group`, or (`alone`)
        one on its own run under `group`, its `group` record and its role record put in before its first call, as an
        actor started on its own (groups.py's `start_alone`). Its scope is the application's to set (`set_scope`):
        none, it covers no one. As the platform's table has it."""
        group = str(group or "").strip()
        if group.startswith(ALONE):
            raise CoordinationError("an actor on its own has no coordinator agent")
        if alone and not home.merged():
            raise CoordinationError("a coordinator agent over several groups needs the home's one database: run "
                                    "`ag home merge` first")
        can = sessions.available() or list(sessions.HARNESSES)
        fits = [h for h in sessions.HARNESSES if h in can]
        harness = harness if harness in fits else fits[0] if fits else \
            harness if harness in sessions.HARNESSES else harnesses.DEFAULT
        cwd = cwd if cwd and os.path.isdir(cwd) else os.path.expanduser("~")
        if not alone:
            row = self.started.create(group, cwd, "auto", harness, model, role=COORDINATOR).session()
        else:
            row = self._alone(group, cwd, harness, model)
        if self.ring is not None:
            self.ring(row["gatherer"])
        threading.Thread(target=self._mark_roles, name="ag-private", daemon=True).start()   # before its first call
        return row

    def _alone(self, under: str, cwd: str, harness: str, model: Optional[str]) -> dict:
        """A new coordinator agent on its own, run under the group `under`: its `group` and `role` records put in
        before its first call."""
        if not under:
            raise CoordinationError("no group in this home to run a coordinator agent under")
        row = self.started.create(under, cwd, "auto", harness, model, role=COORDINATOR, alone=True).session()
        ch = row["session_id"]
        role = self._role_payload(row)
        events = [{"type": groups.GROUP, "id": f"{groups.GROUP}:{ch}:{uuid.uuid4().hex[:12]}", "properties": {"channel": ch},
                   "payload": {"group": ALONE + ch, "under": under, "name": ""}},
                  {"type": ROLE, "id": f"{ROLE}:{ch}:{uuid.uuid4().hex[:12]}", "properties": {"channel": ch}, "payload": role}]
        try:
            actions.insert(under, events)
        except (RuntimeError, OSError, ValueError) as exc:
            self.started.discard(ch)
            raise CoordinationError(f"ag did not take it: {exc}; nothing was started") from None
        with self.lock:
            self.marked[ch] = role
        return row

    # ---- who asks, and whom

    def _asker(self, actor: str) -> Tuple[str, dict, List[dict]]:
        """(its gatherer, the asker as an agent, the gatherer's agents) for the actor whose id is `actor`."""
        actor = (actor or "").strip()
        if not actor:
            raise CoordinationError("which actor asks? Run `ag actors` from an actor's shell: its harness says which "
                                    f"session it is (or set {sessions.ACTOR_VAR})")
        rows = self.started.list()
        row = next((r for r in rows if actor in (r["session_id"], r.get("started_as"))), None)
        if row is None:                          # its id's start (`ag actors --as`), where it names one session alone
            some = [r for r in rows if r["session_id"].startswith(actor) or (r.get("started_as") or "").startswith(actor)]
            row = some[0] if len(some) == 1 else None
        channel = row["session_id"] if row else actor
        for g in [row["gatherer"]] if row else data.gatherer_names():
            try:
                agents = data.gatherer_actors(g, rows)
            except sqlite3.Error:
                continue
            mine = [a for a in agents if a["channel"] == channel] or [a for a in agents if a["channel"].startswith(channel)]
            if len(mine) == 1:
                return g, mine[0], agents
        raise CoordinationError(f"no actor {actor} in this platform's home ({sessions.home.GALAXIA})")

    @staticmethod
    def _is_coordinator(a: dict) -> bool:
        return (a.get("session") or {}).get("role") == COORDINATOR

    def _find(self, gatherer: str, ref: str, agents: List[dict]) -> Optional[dict]:
        """The agent `ref` names among `agents`: an alias of a coordinator agent (the first among them; None for none),
        an id or its start, the id it was started under, or a name."""
        ref = (ref or "").strip()
        if not ref:
            raise CoordinationError("which actor? Give its id (`ag actors` lists them), or `coordinator` for the "
                                    "coordinator agent over you")
        if ref.lower() in ALIASES:
            return next((a for a in agents if self._is_coordinator(a)), None)

        def ids(a: dict) -> List[str]:
            return [x for x in (a["channel"], (a.get("session") or {}).get("started_as")) if x]
        exact = [a for a in agents if ref in ids(a)]
        if exact:
            return exact[0]
        starts = [a for a in agents if any(x.startswith(ref) for x in ids(a))]
        if len(starts) == 1:
            return starts[0]
        if len(starts) > 1:
            raise CoordinationError(f"{ref} starts {len(starts)} actors' ids: give more of it")
        named = [a for a in agents if _name(a) and _name(a).lower() == ref.lower()]
        if len(named) == 1:
            return named[0]
        raise CoordinationError(f"no actor {ref} " + ("in your scope" if any(self._is_coordinator(a) and a.get("you")
                                                                              for a in agents) else "in the group")
                                + (f" ({len(named)} have that name)" if named else ""))

    def _reach(self, actor: str) -> "Reach":
        """Who asks (`_asker`), and what it reaches (module doc): its group's actors, and the coordinator agents whose
        scopes cover it; a coordinator agent's, the actors its scope covers -- of its group, or, on its own, of the
        groups it covers whole -- and the coordinator agents whose scopes its own includes, or that include it. Each
        agent with its `group`, and a coordinator agent's with its scope's label (`over`)."""
        g, me, agents = self._asker(actor)
        rows = self.started.list()
        sc = self.scopes(rows)
        for a in agents:
            a.setdefault("group", g)
        s = me.get("session") or {}
        if s.get("role") == COORDINATOR:
            mine = sc.of(me["channel"])
            reach: List[dict] = []
            if _alone(g):                        # on its own: the agents of the groups its scope covers whole
                for x in sc.groups_read(me["channel"], data.gatherer_names()):
                    try:
                        reach += [{**a, "group": x} for a in data.gatherer_actors(x, rows)]
                    except sqlite3.Error:
                        continue
            else:                                # in a group: those of its group its scope covers
                reach = [a for a in agents if sc.covers(mine, a["channel"], g, (a.get("session") or {}).get("started_as"))]
            under, over = sc.under(me["channel"]), sc.above(me["channel"])
            reach = [a for a in reach if not self._is_coordinator(a) or a["channel"] in set(under)]
        else:
            over = sc.over(me["channel"], g, s.get("started_as"))
            reach = [a for a in agents if not self._is_coordinator(a)]
            under = []
        mine_ids = {a["channel"] for a in reach}
        by_id = {r["session_id"]: r for r in rows}
        extra = [self._agent_of(by_id[c], rows, agents) for c in over + under if c not in mine_ids and c in by_id]
        reach = [a for a in reach if a["channel"] != me["channel"]] + [a for a in extra if a is not None]
        for a in reach + [me]:
            if self._is_coordinator(a):
                a["over"] = sc.of(a["channel"]).label
        me["you"] = True
        found = {a["channel"]: a for a in reach}
        return Reach(g, me, [me] + reach, me["channel"] if s.get("role") == COORDINATOR else None, sc, rows,
                     [found[c] for c in over if c in found], [found[c] for c in under if c in found])

    def _agent_of(self, row: dict, rows: List[dict], among: Optional[List[dict]] = None) -> Optional[dict]:
        """The session `row` as an agent, with its group: one of `among`, else read from its group."""
        found = next((a for a in among or [] if a["channel"] == row["session_id"]), None)
        if found is not None:
            return found
        try:
            got = next((a for a in data.gatherer_actors(row["gatherer"], rows) if a["channel"] == row["session_id"]), None)
        except sqlite3.Error:
            got = None
        got = got or {"channel": row["session_id"], "session": row, "harness": row["harness"], "cwd": row["cwd"],
                      "status": data.IDLE, "role": row.get("role")}
        return {**got, "group": row["gatherer"]}

    def _target(self, sc: "Reach", ref: str) -> dict:
        """The agent `ref` names in the reach: a coordinator agent's alias, the nearest over the asker."""
        if (ref or "").strip().lower() in ALIASES:
            if not sc.over:
                raise CoordinationError(_none_over(sc, []))
            return sc.over[0]
        return self._find(sc.g, ref, sc.agents)

    def _sender(self, sc: "Reach") -> dict:
        if self._is_coordinator(sc.me):
            return {"kind": "coordinator", "id": sc.me["channel"], "over": sc.scopes.of(sc.me["channel"]).label}
        return {"kind": "actor", "id": sc.me["channel"], "name": _name(sc.me)}

    def _view(self, a: dict, me: Optional[dict] = None, saved: Optional[dict] = None) -> dict:
        """An actor as `ag actors` shows it -- by its whole id: a codex thread's opens with the time it was made, so
        codex actors started within a minute share their first characters (a command takes any start of an id that
        names one actor). With `saved` -- its gatherer's (_saved) -- whether it is saved, and its folder: none here (the
        list's folders are the application's, which fills it in)."""
        s = a.get("session") or {}
        app = self._app_of(s)
        mark = {} if saved is None else {"saved": _kept_as(a, saved) is not None, "folder": None}
        return {**mark, "id": a["channel"], "channel": a["channel"], "name": _name(a) or (NAME if self._is_coordinator(a) else None),
                "status": a.get("status"), "harness": a.get("harness") or s.get("harness"), "cwd": a.get("cwd") or s.get("cwd"),
                "asked": _clip(_unwrapped(a.get("last_user_message")), ASKED_CHARS),
                "recap": _clip((a.get("recap") or {}).get("text"), ASKED_CHARS),
                "last": a.get("last"), "you": bool(me) and a["channel"] == me["channel"],
                "gatherer_agent": self._is_coordinator(a),
                **({app: True, "app": {"name": app, "label": self._label(app)}} if app else {}),
                **({"over": a["over"]} if self._is_coordinator(a) and a.get("over") is not None else {}),
                **({"group": a["group"]} if a.get("group") else {})}

    # ---- what an actor asks

    def list(self, actor: str, every: bool = False) -> dict:
        sc = self._reach(actor)
        me, over = sc.me, [a["channel"] for a in sc.over]
        shown = [a for a in sc.agents if every or a.get("status") != data.CLOSED or a["channel"] == me["channel"]
                 or self._is_coordinator(a)]
        shown.sort(key=lambda a: (a["channel"] not in over, over.index(a["channel"]) if a["channel"] in over else 0,
                                  -(a.get("last") or 0)))
        saved = {g: self._saved(g) for g in {a.get("group") or sc.g for a in shown}}
        return {"gatherer": sc.g, "you": me["channel"], "node": sc.label,
                "actors": [self._view(a, me, saved[a.get("group") or sc.g]) for a in shown],
                "over": [self._view(a, me) for a in sc.over], "closed": len(sc.agents) - len(shown)}

    def coordinators_of(self, actor: str) -> dict:
        """The coordinator agents over the asker, the nearest first, and -- a coordinator agent's -- those under it."""
        sc = self._reach(actor)
        return {"you": sc.me["channel"], "node": sc.label,
                "over": [self._view(a, sc.me) for a in sc.over], "under": [self._view(a, sc.me) for a in sc.inside]}

    def show(self, actor: str, ref: str) -> dict:
        sc = self._reach(actor)
        a = self._target(sc, ref)
        g = a.get("group") or sc.g
        got = _latest(g, a["channel"], a.get("cwd"))
        return {**self._view(a, sc.me, self._saved(g)), "said": _clip(got.get("said"), SAID_CHARS),
                "asked": _clip(_unwrapped(got.get("asked")), SAID_CHARS) or self._view(a, sc.me)["asked"],
                "turns": got.get("turns", 0), "now": got.get("now"), "changed": got.get("changed") or []}

    def who(self, actor: str, path: str) -> dict:
        """The actors that changed the file lately: those the asker reaches, in full; any other, by its id and its group
        alone (`other`), nothing of its work -- so an actor in a conflict across groups can name it."""
        sc = self._reach(actor)
        path = (path or "").strip()
        if not path:
            raise CoordinationError("which file?")
        full = os.path.normpath(os.path.join(sc.me.get("cwd") or os.getcwd(), os.path.expanduser(path)))
        found = files.writers([os.path.dirname(full)], time.time() - WHO_SECONDS).get(os.path.basename(full), [])
        by = {a["channel"]: a for a in sc.agents}
        out = []
        for w in found:
            if w["channel"] in by:
                out.append({**self._view(by[w["channel"]], sc.me), "how": w["how"], "at": w["at"]})
            elif not str(w.get("gatherer") or "").startswith(ALONE):
                out.append({"id": w["channel"], "channel": w["channel"], "group": w.get("gatherer"), "other": True,
                            "how": w["how"], "at": w["at"]})
        return {"path": full, "actors": out}

    def send(self, actor: str, ref: str, text: str, with_: Iterable[str] = ()) -> dict:
        """A message to the actor `ref` names -- `coordinator`: the coordinator agent of the smallest scope over the
        asker and the actors `with_` names, of any group (scopes.py's `smallest`); CoordinationError, nothing sent, for
        none (`_none_over`)."""
        sc = self._reach(actor)
        text = _message(text)
        with_ = [str(w).strip() for w in with_ if str(w or "").strip()]
        if (ref or "").strip().lower() in ALIASES:
            to = self._nearest(sc, with_)
        elif with_:
            raise CoordinationError("--with goes with `coordinator`: the actors in the conflict, for the coordinator agent "
                                    "over you all")
        else:
            to = self._find(sc.g, ref, sc.agents)
        if to["channel"] == sc.me["channel"]:
            raise CoordinationError("that is you")
        got = self._deliver(to.get("group") or sc.g, to, envelope(self._sender(sc), text))
        self._keep(sc.g, sc.me["channel"], "send", to, text)
        return {"sent": True, "to": self._view(to, sc.me), "session": {k: got.get(k) for k in ("status", "terminal")}}

    def _nearest(self, sc: "Reach", with_: List[str]) -> dict:
        """The coordinator agent of the smallest scope over the asker and the actors `with_` names (module doc): one
        whose scope covers each of them -- a coordinator agent asking, includes its own scope -- the asker not."""
        named, others = [], []
        for ref in with_:
            ch, g, started_as = self._locate(sc, ref)
            if ch == sc.me["channel"]:
                raise CoordinationError("--with names you: give the other actor's id")
            named.append(ch)
            others.append((ch, g, started_as))
        me = sc.me["channel"]
        mine = sc.scopes.of(me) if sc.coordinator else None
        s = sc.me.get("session") or {}

        def holds(c: str) -> bool:
            scope = sc.scopes.of(c)
            if mine is not None:
                if not sc.scopes.includes(scope, mine):
                    return False
            elif not sc.scopes.covers(scope, me, sc.g, s.get("started_as")):
                return False
            return all(g is not None and sc.scopes.covers(scope, ch, g, started_as) for ch, g, started_as in others)
        c = sc.scopes.smallest(x for x in sc.scopes.crews if x != me and holds(x))
        if c is None:
            raise CoordinationError(_none_over(sc, named, alone=any(g is None for _, g, _ in others)
                                               or (mine is None and _alone(sc.g))))
        found = next((a for a in sc.over if a["channel"] == c), None)
        if found is None:
            found = self._agent_of(sc.scopes.rows[c], sc.rows)
            found["over"] = sc.scopes.of(c).label
        return found

    def _locate(self, sc: "Reach", ref: str) -> Tuple[str, Optional[str], Optional[str]]:
        """(its channel, its group, the id it was started under) of the actor `ref` names, in any group of the home:
        one the asker reaches, else by its id or its start (data.py's `groups_now`, the sessions started here)."""
        try:
            a = self._find(sc.g, ref, sc.agents)
        except CoordinationError:
            a = None
        if a is not None and not self._is_coordinator(a):
            return a["channel"], a.get("group") or sc.g, (a.get("session") or {}).get("started_as")
        where = dict(data.groups_now())
        started = {r["session_id"]: r for r in sc.rows}
        for r in sc.rows:
            where.setdefault(r["session_id"], r["gatherer"])
        as_of = {r["started_as"]: r["session_id"] for r in sc.rows if r.get("started_as")}
        ch = as_of.get(ref) or (ref if ref in where else None)
        if ch is None:
            some = sorted({c for c in where if c.startswith(ref)} | {as_of[k] for k in as_of if k.startswith(ref)})
            if len(some) > 1:
                raise CoordinationError(f"{ref} starts {len(some)} actors' ids: give more of it")
            ch = some[0] if some else None
        if ch is None:
            raise CoordinationError(f"no actor {ref} in this home: give the other actor's id, as a file-change notice "
                                    "or `ag actors who <file>` names it")
        group = where.get(ch)
        return ch, None if str(group or "").startswith(ALONE) else group, (started.get(ch) or {}).get("started_as")

    def new(self, actor: str, text: str, cwd: Optional[str] = None, harness: Optional[str] = None,
            model: Optional[str] = None, like: Optional[str] = None, name: Optional[str] = None,
            group: Optional[str] = None, **app: bool) -> dict:
        """A new actor (module doc), in the asker's group -- a coordinator agent's on its own: `group`, one its scope
        covers whole (CoordinationError for none). `app`, {<name>: True}: the actor of a new one of that app (an app that
        starts an agent of its own: `starters`), as `ag actors new --<name>` asks. Where in the list it goes is the
        application's (it files it, as asked)."""
        starters = self.starters()                        # the apps that start an agent of their own
        sc = self._reach(actor)
        me = sc.me
        text = _message(text)
        asked = [n for n in sorted(app) if app[n]]          # the apps asked for, found here or not
        found = starters
        if len(asked) > 1:
            raise CoordinationError("an actor is one app's at most: " + " or ".join(f"--{n} alone" for n in asked))
        if asked and asked[0] not in found:               # an app this platform's host has none of (or no host)
            raise CoordinationError(f"no app named {asked[0]} here starts an agent of its own: `ag actors apps` lists "
                                    f"those that do")
        chosen = [found[n] for n in asked]
        g = self._group_for(sc, group)
        base = self._find(sc.g, like, sc.agents) if like else None
        base = base or me
        bs = base.get("session") or {}
        harness = harness or base.get("harness") or bs.get("harness") or harnesses.DEFAULT
        if harness not in sessions.HARNESSES:
            raise CoordinationError(f"harness {harness!r}: one of {', '.join(sessions.HARNESSES)}")
        cwd = os.path.abspath(os.path.expanduser(cwd)) if cwd else base.get("cwd") or bs.get("cwd") or me.get("cwd")
        same = harness == (base.get("harness") or bs.get("harness"))
        model = model or (bs.get("model") if same else None)
        name = naming.clean(name)
        made = None
        mode = bs.get("permission_mode") or "auto"
        if chosen:
            row, made = self._new_with_app(chosen[0].name, g, cwd or "", harness, model, name)
        else:
            row = self.started.create(g, cwd or "", mode, harness, model).session()
            if name:
                threading.Thread(target=_name_it, args=(g, row["session_id"], name), daemon=True).start()
        to = {"channel": row["session_id"], "session": row, "harness": harness, "cwd": row["cwd"], "status": data.IDLE,
              "name": {"text": name} if name else None, "group": g}
        self._deliver(g, to, envelope(self._sender(sc), text))
        self._keep(sc.g, me["channel"], "new", to, text)
        if self.ring is not None:
            self.ring(g)
        view = self._view(to, me)
        return {"started": True, "actor": view, **({chosen[0].name: made, "app": {"name": chosen[0].name,
                                                                                 "label": chosen[0].label, **made}}
                                                  if made else {})}

    def _group_for(self, sc: "Reach", group: Optional[str]) -> str:
        """The group a new actor the asker starts goes in: its own -- or, a coordinator agent's on its own, `group`, one
        its scope covers whole. CoordinationError otherwise."""
        group = str(group or "").strip() or None
        if sc.coordinator is None or not _alone(sc.g):
            if group and group != sc.g:
                raise CoordinationError(f"{group} is not your group: name a folder of {sc.g}")
            return sc.g
        reads = sc.scopes.groups_read(sc.me["channel"], data.gatherer_names())
        if group not in reads:
            raise CoordinationError("which group? Above groups a folder's path starts with its group's name: one of "
                                    + (", ".join(reads) or "none"))
        return group

    def _new_with_app(self, app: str, gatherer: str, cwd: str, harness: str, model: Optional[str],
                      name: Optional[str]) -> Tuple[dict, dict]:
        """A new instance of the app on `cwd` and its actor (the application's side's `start_app_agent`), named
        `name`, else as the app names it: (its actor's session, as the platform's table has it; {key, root})."""
        try:
            got = self.application.start_app_agent(app, gatherer, cwd, harness, model, name)
        except AgentAPIError as exc:
            known = self.application.apps()
            label = known[app].label if app in known else app
            raise CoordinationError(f"no {label} started: {exc}") from None
        row = next(r for r in self.started.list() if r["session_id"] == got.agent)
        return row, {"key": got.instance, "root": got.directory}

    def when(self, actor: str, ref: str, note: str = "") -> dict:
        sc = self._reach(actor)
        to = self._target(sc, ref)
        if to["channel"] == sc.me["channel"]:
            raise CoordinationError("that is you: your turn is over when you end it")
        note = (note or "").strip()[:NOTE_CHARS]
        n = watches.add(to.get("group") or sc.g, sc.me["channel"], to["channel"], note,
                        seen_running=to.get("status") in BUSY)
        return {"watch": n, "target": self._view(to, sc.me), "note": note}

    def watches(self, actor: str) -> dict:
        sc = self._reach(actor)
        by = {a["channel"]: a for a in sc.agents}
        return {"watches": [{"watch": w.id, "note": w.note, "created": w.created,
                             "target": self._view(by[w.target], sc.me) if w.target in by else {"id": w.target}}
                            for w in watches.waiting(sc.me["channel"])]}

    def unwatch(self, actor: str, n) -> dict:
        _, me, _ = self._asker(actor)
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise CoordinationError("which watch? Its number, as `ag actors watches` lists it") from None
        if not watches.drop(n, me["channel"]):
            raise CoordinationError(f"you have no watch {n} waiting")
        return {"dropped": n}

    def _ownable(self, sc: "Reach", ref: str) -> dict:
        a = self._target(sc, ref)
        if self._is_coordinator(a):
            raise CoordinationError("a coordinator agent is not saved or put in a folder: it stays over its scope")
        return a

    # ---- for the application's own answers to `ag actors` (the list's folders: module doc)

    def reach(self, actor: str) -> dict:
        """What the asker can name, for the application: {gatherer, you, coordinator, label, agents: [each as `ag
        actors` shows it, with `started_as`, `group`, `coordinator` and `status`], over: [ids, the nearest first]}."""
        sc = self._reach(actor)
        return {"gatherer": sc.g, "you": sc.me["channel"], "coordinator": sc.coordinator is not None, "label": sc.label,
                "agents": [self._plainly(a, sc) for a in sc.agents], "over": [a["channel"] for a in sc.over]}

    def find(self, actor: str, ref: str, ownable: bool = False) -> dict:
        """The agent `ref` names for the asker (`_target`: `coordinator` the nearest over it), as `reach` lists one;
        `ownable`: never a coordinator agent, as saving and filing refuse one. CoordinationError for none."""
        sc = self._reach(actor)
        a = self._ownable(sc, ref) if ownable else self._target(sc, ref)
        return self._plainly(a, sc)

    def _plainly(self, a: dict, sc: "Reach") -> dict:
        s = a.get("session") or {}
        return {**self._view(a, sc.me), "started_as": s.get("started_as"), "group": a.get("group") or sc.g,
                "coordinator": self._is_coordinator(a), "status": a.get("status"), "last": a.get("last")}

    def _rang(self, gatherer: str) -> None:
        """The pages told: what the list shows besides its actors' data changed (live.py's "list")."""
        if self.ring is not None:
            self.ring(gatherer, what="list")

    # ---- delivering, and keeping what was sent

    def _deliver(self, gatherer: str, to: dict, body: str) -> dict:
        """`body` typed into the actor `to`'s terminal, as Chat sends a message (sessions.py's `send`): its session
        taken into the platform's table first, if it was not started here (`adopt`). Refused (NotAtBox), nothing typed,
        while its message box cannot take it -- a dialog or a question open in its terminal, or something typed there
        and not sent: said to the sender as what it can do about it."""
        s = to.get("session")
        sid = s["session_id"] if s else self.started.adopt(gatherer, to["channel"]).id
        harness = (s or {}).get("harness") or to.get("harness")
        try:
            rules = harnesses.get(harness)          # its screen, as the page opens a terminal
            return self.started.send(sid, body, fullscreen=bool(rules is None or rules.fullscreen))
        except sessions.NotAtBox as exc:
            who = ("the coordinator agent" + (f" over {to['over']}" if to.get("over") else "")) if self._is_coordinator(to) \
                else f"actor {to['channel'][:8]}"
            raise sessions.NotAtBox(f"not delivered: {who}'s terminal shows a dialog or a question, or holds something "
                                    f"typed there and not sent (the user may be at it). Nothing was typed; try again "
                                    f"in a while.", exc.box) from None

    def _keep(self, gatherer: str, sender: str, kind: str, to: dict, text: str) -> None:
        actions.record(gatherer, sender, [{"type": ACTOR_MESSAGE, "id": f"{ACTOR_MESSAGE}:{uuid.uuid4().hex}",
                                           "payload": {"at": time.time(), "kind": kind, "to": to["channel"],
                                                       "to_name": _name(to) or (NAME if self._is_coordinator(to) else None),
                                                       "text": text}}])

    # ---- the watches

    def check(self, now: Optional[float] = None) -> List[int]:
        """The watches whose watcher was told now: their numbers."""
        now = time.time() if now is None else now
        waiting = watches.waiting()
        if not waiting:
            return []
        started = self.started.list()
        now_as = {r["started_as"]: r["session_id"] for r in started if r.get("started_as")}   # a codex session: its thread's
        by_gatherer: Dict[str, Dict[str, dict]] = {}
        for g in {w.group for w in waiting}:
            channels = {now_as.get(w.target, w.target) for w in waiting if w.group == g}
            try:
                by_gatherer[g] = {a["channel"]: a for a in data.actors(g, channels, started)}
            except sqlite3.Error:                # not read: left as it is, till the next look
                continue
        told = []
        now_in = data.groups_now()           # the home's one database: where each actor is now (a move between groups)
        watching = {r["session_id"]: r for r in started if r.get("role") == COORDINATOR}
        sc = self.scopes(started) if any(w.watcher in watching for w in waiting) else None
        for w in waiting:
            target = now_as.get(w.target, w.target)
            if w.watcher in watching:             # a coordinator agent's: while its scope covers the actor
                if self._left(w, watching[w.watcher], sc, now_in.get(target), now):
                    told.append(w.id)
                    continue
            elif self._regrouped(w, now_in.get(target), now_in.get(w.watcher), now):
                told.append(w.id)
                continue
            if w.group not in by_gatherer:
                continue
            a = by_gatherer[w.group].get(now_as.get(w.target, w.target))
            due = _due(w)                    # over before, its watcher's box busy then: told now, as it was then
            busy = a is not None and a.get("status") in BUSY
            if busy and not w.seen_running and not due:
                self._mark(w.id, seen_running=True)
            if not due and (busy or (not w.seen_running and now - w.created < WATCH_GRACE)):
                continue
            status = due or (a or {}).get("status") or data.CLOSED
            self._mark(w.id, fired=now, outcome="telling")       # once: a slow message is not sent twice
            try:
                self._tell(w, a, status)
                self._mark(w.id, outcome="told")
            except sessions.NotAtBox as exc:     # nothing typed: a dialog, a draft in its box -- told at a later look
                self._mark(w.id, fired=0, outcome=f"{DUE}{status}: {exc}"[:300])
                continue
            except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
                self._mark(w.id, outcome=f"not told: {exc}"[:300])
            told.append(w.id)
        return told

    def _regrouped(self, w: Watch, target_in: Optional[str], watcher_in: Optional[str], now: float) -> bool:
        """A watch whose target or watcher changed group since it was made (groups.py): both in one group again, the
        watch goes with them (looked at in it next time); apart, it ends -- the watcher told only that, nothing of the
        target's work, which is no longer its group's. -> whether the watcher was told."""
        g = w.group
        target_in, watcher_in = target_in or g, watcher_in or g
        if target_in == g and watcher_in == g:
            return False
        if target_in == watcher_in:
            self._mark(w.id, group=target_in)
            return False
        how = "it left your group, so this watch has ended" if watcher_in == g else \
            "you left its group, so this watch has ended"
        self._mark(w.id, fired=now, outcome="moved")
        try:
            self._deliver(watcher_in, self._watcher(w, watcher_in), update(w.id, w.target, None, how, ""))
        except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
            self._mark(w.id, outcome=f"moved, not told: {exc}"[:300])
        return True

    def _left(self, w: Watch, row: dict, sc: Scopes, target_in: Optional[str], now: float) -> bool:
        """A coordinator agent's watch: the actor still in its scope, the watch goes on (looked at in the actor's group,
        should it have moved); left it, the watch ends -- the coordinator agent told only that. -> whether it was
        told."""
        g = target_in or w.group
        started_as = next((r.get("started_as") for r in self.started.list() if r["session_id"] == w.target), None)
        if sc.covers(sc.of(row["session_id"]), w.target, g, started_as):
            if g != w.group:
                self._mark(w.id, group=g)
            return False
        self._mark(w.id, fired=now, outcome="moved")
        try:
            self._deliver(row["gatherer"], self._watcher(w, row["gatherer"]),
                          update(w.id, w.target, None, "it left your scope, so this watch has ended", ""))
        except Exception as exc:  # noqa: BLE001 - one watcher's trouble is not the others'
            self._mark(w.id, outcome=f"moved, not told: {exc}"[:300])
        return True

    def _watcher(self, w: Watch, g: str) -> dict:
        """The watch's watcher, as an actor of `g`, else as the platform's table has it."""
        rows = self.started.list()
        watcher = next((x for x in data.gatherer_actors(g, rows) if x["channel"] == w.watcher), None)
        if watcher is None:
            row = next((r for r in rows if w.watcher in (r["session_id"], r.get("started_as"))), None)
            if row is None:
                raise CoordinationError(f"no actor {w.watcher} to tell")
            watcher = {"channel": row["session_id"], "session": row, "harness": row["harness"]}
        return watcher

    def _tell(self, w: Watch, a: Optional[dict], status: Optional[str] = None) -> None:
        g = w.group
        status = status or (a or {}).get("status") or data.CLOSED
        how = {data.IDLE: "its turn is over", data.CLOSED: "it is closed", data.ERROR: "its turn stopped on an error"}.get(status, status)
        name = (_name(a) or (NAME if self._is_coordinator(a) else None)) if a else None
        target = (a or {}).get("channel") or w.target
        lines = []
        try:
            got = _latest(g, target, (a or {}).get("cwd"))
        except Exception:  # noqa: BLE001 - told all the same, without it
            got = {}
        if got.get("asked"):
            lines.append(f"It was asked: {_clip(_unwrapped(got['asked']), SAID_CHARS)}")
        if got.get("said"):
            lines.append(f"It said last: {_clip(got['said'], SAID_CHARS)}")
        if w.note:
            lines.append(f"Your note: {w.note}")
        self._deliver(g, self._watcher(w, g), update(w.id, target, name, how, "\n\n".join(lines)))

    def _mark(self, n: int, **values) -> None:
        watches.mark(n, **values)

    def _role_payload(self, row: dict, sc: Optional[Scopes] = None) -> dict:
        """The role record a coordinator agent's channel should hold now: private; on its own (over several groups), the
        groups its scope covers whole, which it reads, and their names where the user gave them others."""
        payload: Dict[str, Any] = {"role": COORDINATOR, "private": True}
        if _alone(row.get("gatherer")):
            sc = sc or self.scopes()
            reads = sc.groups_read(row["session_id"], data.gatherer_names())
            payload["reads"] = reads
            titles = self.application.group_titles()
            names = {g: titles[g] for g in reads if titles.get(g) and titles[g] != g}
            if names:
                payload["names"] = names
        return payload

    def _mark_roles(self, rows: Optional[List[dict]] = None) -> None:
        """Each coordinator agent's channel marked private and, on its own, with the groups it reads: a `role` record in
        it, put in by ag (actions.py's `record`) once its gatherer has a database -- the channel the session's id,
        whatever its harness (`ag --channel`) -- and again whenever what it should say changed (its scope set again, a
        group renamed or titled), never twice the same: what the channel holds is read once a platform's run, then kept
        (`marked`). `rows`: those coordinator agents alone (their scopes just set); else every one."""
        every = self.started.list()
        rows = [r for r in (every if rows is None else rows) if r.get("role") == COORDINATOR]
        if not rows:
            return
        sc = self.scopes(every)
        for r in rows:
            ch, group = r["session_id"], r["gatherer"]
            if not os.path.exists(sessions.home.db_path(groups.runs_under(group))):
                continue
            want = self._role_payload(r, sc)
            with self.lock:
                had = self.marked.get(ch)
            if had is None:
                had = _role_in(group, ch)
            if had == want:
                with self.lock:
                    self.marked[ch] = want
                continue
            actions.record(group, ch, [{"type": ROLE, "id": f"{ROLE}:{ch}:{uuid.uuid4().hex[:12]}", "payload": want}],
                           wait=True)
            with self.lock:
                self.marked[ch] = want

    def _run(self) -> None:
        while not self.stop.wait(WATCH_CHECK):
            for step in (self._mark_roles, self.check):
                try:
                    step()
                except Exception:  # noqa: BLE001 - never stop looking
                    pass

    def close(self) -> None:
        """No more looks at the watches: one under way -- its messages, its records -- ended first (STOP_WAIT at most)."""
        self.stop.set()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(STOP_WAIT)


class Reach(NamedTuple):
    """Who asks, and what it reaches (Coordination's `_reach`)."""
    g: str                          # the asker's group (a coordinator agent's over several groups: its own, `self:<id>`)
    me: dict                        # the asker, as an agent
    agents: List[dict]              # what it can name: it first, then the others (module doc), each with its `group`
    coordinator: Optional[str]      # the asker's id, a coordinator agent's; None for an actor
    scopes: Scopes                  # every coordinator agent's scope
    rows: List[dict]                # the platform's sessions
    over: List[dict]                # the coordinator agents over it, the nearest first
    inside: List[dict]              # a coordinator agent's: those under it

    @property
    def label(self) -> Optional[str]:
        """A coordinator agent's scope's label; None for an actor."""
        return self.scopes.of(self.coordinator).label if self.coordinator else None


def _said(label: str) -> str:
    return label if label == "everything" else json.dumps(label)


def _none_over(sc: Reach, named: List[str], alone: bool = False) -> str:
    """Why no coordinator agent got a message (Coordination's `send`), and what to do then."""
    tell = "Tell the user about it here." if sc.coordinator else (
        "Stop changing what the conflict touches, and end your turn telling the user about it -- what it touches, the "
        "other actor's id, and how you found it: they can settle it, or start a coordinator agent over a folder that "
        "holds you both.")
    you = f"your scope {_said(sc.label or '')}" if sc.coordinator else "you"
    if not named:
        return f"No coordinator agent is over {you}: nothing was sent. " + (tell if sc.coordinator else (
            "If your work conflicts with another actor's, give its id (`--with <id>`) all the same, then: " + tell[0].lower() + tell[1:]))
    who = ("actor " + named[0]) if len(named) == 1 else "actors " + _and(named)
    where = "one of you works on its own" if alone else "no coordinator agent's scope holds you all"
    return f"No coordinator agent is over {you} and {who}: {where}. Nothing was sent. {tell}"


def _role_in(group: str, channel: str) -> Optional[dict]:
    """The latest `role` record's payload in the channel, as ag keeps it; None for none (or not read)."""
    conn = store.gatherer(groups.runs_under(group))
    if conn is None:
        return None
    try:
        row = conn.execute(f"SELECT e.payload_json FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
                           f"WHERE t.name = ? AND ifnull(e.{data.CHANNEL}, '') = ? ORDER BY e.row_id DESC LIMIT 1",
                           (ROLE, channel)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    got = data._json(row[0]) if row else None
    return got if isinstance(got, dict) else None


def _kept_as(a: dict, keys: dict) -> Optional[str]:
    """The channel the actor `a` is kept as, of {channel: ...} (saved, or filed): its own, else the one it was started
    under (a codex session's from before `ag --channel`, renamed to its thread since), as the page's `savedAs` finds it;
    None: not kept there."""
    started = (a.get("session") or {}).get("started_as")
    return a["channel"] if a["channel"] in keys else started if started and started in keys else None


def _latest(gatherer: str, channel: str, cwd: Optional[str]) -> dict:
    """Of the actor's latest turn, read from its events (events.py: the agent layer knows no turn -- its latest message
    that opens one, and what came after it): {turns (how many of its messages opened one), asked (that message's
    words), said (the last it said since), now (what it is doing: {kind: "call", id, text} for its latest call with no
    result yet, {kind: "thinking"}; None: neither), changed (the files its calls since changed, as ag's hook found them
    or, a call it did not check, as the call says: not in a temporary folder)}; {turns: 0} before its first."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return {"turns": 0}
    try:
        opens = events.openings(conn, channel)
        if not opens:
            return {"turns": 0}
        got = events.page(conn, channel, after=opens[-1] - 1, skip=LATEST_SKIP, limit=events.MOST, preview=None,
                          cwd=cwd or "")
    finally:
        conn.close()
    asked = said = now = None
    changed: Dict[str, None] = {}
    touched, written = set(), []
    for e in got["events"]:
        if e["type"] == "file_touched":
            t = e["payload"] if isinstance(e["payload"], dict) else {}
            touched.add(t.get("call"))
            if t.get("how") in ("created", "modified", "deleted") and isinstance(t.get("path"), str) \
                    and not (e.get("reading") or {}).get("ags"):
                changed.setdefault(t["path"])
            continue
        if asked is None and e["row"] == opens[-1]:
            asked = e["properties"].get("words")
        for p in e["parts"]:
            kind = p.get("kind")
            if kind == "call":
                now = {"kind": "call", "id": p.get("id"), "text": (p.get("files") or {}).get("label") or p.get("label")}
                written.append((p.get("id"), (p.get("files") or {}).get("writes") or []))
            elif kind == "result" and (now or {}).get("id") == p.get("id"):
                now = None
            elif kind == "text" and p.get("role") == "assistant" and (p.get("text") or "").strip():
                said, now = p["text"], None
            elif kind == "thinking":
                now = {"kind": "thinking"}
    for cid, paths in written:                       # a call ag's hook did not check: the files it says it writes
        if cid not in touched:
            for path in paths:
                changed.setdefault(path)
    return {"turns": len(opens), "asked": asked, "now": now, "said": said,
            "changed": [p for p in changed if not readings.temporary(p)]}


#: What `_latest` reads none of: the model calls, the tasks' activity, an answer's pieces as they came.
LATEST_SKIP = ("model_call", "task_activity", "reply_part", "reply_end")


def _unwrapped(text: Optional[str]) -> Optional[str]:
    """A message as a list says it: one in an envelope, by whom it is from, then its words."""
    got = opened(text or "")
    if got is None:
        return text
    if got["from"] == "update":
        return f"(update) actor {got['id']} is done: {got['how']}"
    who = ("the coordinator agent" + (f" over {got['over']}" if got.get("over") else "")) \
        if got["from"] == "coordinator" else f"actor {got['id']}"
    return f"(from {who}) {got['text']}"


def _due(w: Watch) -> Optional[str]:
    """The status a watch's target was over with, when its watcher could not be told then (DUE); else None."""
    outcome = w.outcome or ""
    return outcome[len(DUE):].split(":", 1)[0] or None if outcome.startswith(DUE) else None


def _name(a: Optional[dict]) -> Optional[str]:
    n = (a or {}).get("name")
    return (n.get("text") if isinstance(n, dict) else n) or None


def _clip(text: Optional[str], chars: int) -> Optional[str]:
    if not text:
        return None
    text = str(text).strip()
    return text if len(text) <= chars else text[:chars].rstrip() + "…"


def _message(text: Optional[str]) -> str:
    text = (text or "").strip()
    if not text:
        raise CoordinationError("an empty message")
    if len(text) > MESSAGE_CHARS:
        raise CoordinationError(f"a message of {len(text)} characters: at most {MESSAGE_CHARS}")
    return text


def _name_it(gatherer: str, channel: str, name: str) -> None:
    try:
        naming.record(gatherer, channel, name)
    except naming.NamingError:
        pass
