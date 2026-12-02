"""What an app in its own process asks of the platform: each call of galaxia_interface's definition (`CALLS`), served
by what the platform already does, after the one capability check (capabilities.py):

    agents.attached, events.*, panels.*, notices.*,     the app host (app_host.py), as its Bound gives an app in its
    instances.list, data.folder, tools.call             process: insert, read, subscribe, tell, notify, ...
    agents.send                                         to an attached agent, the host's send_agent; to any other
                                                        actor (or by an app asking message_actors alone),
                                                        app_agents.py's Messenger (as Chat sends) -- "gatherer" the
                                                        group's coordinator agent, started if it has none
    agents.start                                        the host's start_agent (attached); attach=False, an actor of the
                                                        group started and sent its first message, as the page's
                                                        message_actors does
    data.home                                           the home's folder (the agent layer's: galaxia_home.py)
    instances.close                                     the host's close_instance, as POST /api/apps/close (1.3)
    badges.set, status.set                              (1.4) the host's contributions (contributions.py): a badge
                                                        on an agent attached -- or, the app asking `actors`, any of
                                                        its group's -- a status item's text
    the system tier's contributions.watch, commands.run what the apps found contribute, as it changes; a command the
                                                        user picked run by its app's backend (`command`), once its
                                                        target is of its point's shape and its app offers it there
    settings.get                                        the app's settings, as the user set them (app_settings.py)
    agents.attach, agents.detach                        as the panel's routes do (api/apps.py): through its task
                                                        (task_links.py) where the host is the server's
    agents.state, states, answer, interrupt,            AgentAPI, as the page's hooks reach it through the routes: its
    transcript, harnesses                               `state`, `answer`, Esc typed (`type`) as Chat types it, only
                                                        while it works, `transcript`, `start_options`
    agents.list                                         the agents as the page lists them, avatars and hues among
                                                        what it says of each (home.py's `page_home`: the host's
                                                        home_view, the read the page's streams share), as are the
                                                        names agents.state and states give
    the system tier's: an agent's pane's (`chat`)       pane.py: what answers the page's own pane routes, of any agent
                                                        of the home; agents.send of an app asking it, the user's own
    the shell's apps' (`home`, ...)                     a module each, what answers the page's routes of the list,
                                                        the monitor, Settings, ...: home.py (the home read and
                                                        followed), organize.py (the home arranged), layout.py (the
                                                        page's frame host's), notifications.py (a notice settled);
                                                        those whose `where` is "panel" are the page's (compositor)
    config.* (`config`), apps.catalog ...               config.py: ag's settings (AgentAPI's); manage_apps.py: the app
    apps.decide (`manage_apps`)                         manager (app_catalog.py, app_settings.py, app_requests.py), as
                                                        the Settings app calls them
    docs.*                                              the shared files (app_docs.py's HostDocs): each connection an
                                                        editor of a file of its own (`seat`), as each page is -- a
                                                        panel's socket one, the backend's connection one per instance
                                                        -- so a panel and its backend, or two panels, edit a live file
                                                        side by side

    serve(host, app, call, args, incoming, side, seat) -> the answer (a protocol Streamed for a stream); AppError refused
    app:    the app's name -- or who calls, a capabilities.Principal: the compositor's (compositor.py), the page's own
            connection's (api/page_socket.py), bound to no instance unless the call names one
    seat:   the connection's own name, as the shared files know an editor (a page's conn): a panel's socket's
            (api/panel_socket.py); none given, the backend's connection's (`backend_seat`)

Every refusal is an AppError with its status (errors in `kind_of`'s words over the protocol)."""

import base64
import binascii
import os
import queue
import sqlite3
import time
from typing import Any, Callable, Collection, Dict, List, Optional, Tuple, Union

from galaxia.agents.model.errors import AgentAPIError
from galaxia.agents.protocols.agent_api import StartSpec
from galaxia_interface import definition
from galaxia_interface.contributions import target_of
from galaxia_interface.errors import GalaxiaError
from galaxia_interface.protocol import Incoming, Streamed

from application_layer.server.app_backend import AppError, Caller, Instance

from .. import app_settings, galaxia_home
from ..folders import coordinators
from . import capabilities, config, home, layout, manage_apps, notifications, organize, pane

ESC = b"\x1b"
GROUP_AGENT = "gatherer"         # agents.send's name for the group's coordinator agent (1.2)
STATES_EVERY = 1.0              # seconds between looks at the agents' states, for agents.states
NAMES_EVERY = 15.0              # and at their names (and, all=True, who they are): the whole home read
KINDS = {400: "invalid", 401: "refused", 403: "refused", 404: "not_found", 409: "refused", 410: "gone", 413: "invalid",
         502: "gone", 503: "gone"}


def kind_of(status: Any) -> str:
    """An AppError's kind as the protocol says it: its own (`kind`: "busy"), else its status's (KINDS); or a status's."""
    if isinstance(status, AppError):
        if getattr(status, "kind", ""):
            return status.kind
        status = status.status
    return KINDS.get(int(status or 0), "error")


def instance_named(host: Any, d: Any) -> Instance:
    """The instance a call of the compositor's names ({id, gatherer}): any app's, as the host has it."""
    if not isinstance(d, dict) or not isinstance(d.get("id"), str):
        raise AppError("which instance: {id, gatherer}", 400)
    with host.lock:
        got = host.instances.get(d["id"])
    if got is None:
        raise AppError(f"{d['id']}: no such instance open", 404)
    return got


def instance_of(host: Any, app: str, d: Any) -> Instance:
    """The instance an app names ({id, gatherer}): one of its own, as the host has it -- found by its id wherever its
    group is now (it may have moved), else read from the group it names."""
    if not isinstance(d, dict) or not isinstance(d.get("id"), str):
        raise AppError("which instance: {id, gatherer}", 400)
    with host.lock:
        got = host.instances.get(d["id"])
    if got is None:
        got = host.instance(str(d.get("gatherer") or ""), d["id"], app)
    if got.app != app:
        raise AppError(f"{got.id}: not an instance of {app}", 403)
    return got


def backend_seat(app: str, incoming: Optional[Incoming]) -> str:
    """The backend's connection as an editor of the shared files: its own, a process restarted another; each instance
    then a seat of it (`_Ctx.seat`)."""
    conn = getattr(incoming, "conn", None)
    return f"app:{app}:{getattr(conn, 'serial', 0)}"


def serve(host: Any, app: Union[str, capabilities.Principal], call: str, args: Dict[str, Any],
          incoming: Optional[Incoming] = None, side: str = definition.BACKEND, seat: Optional[str] = None,
          panel: Optional[str] = None) -> Any:
    """`call` made by app `app` (or a Principal: the compositor) with `args` (its instance among them: `{id,
    gatherer}`), checked and served; `seat`, the connection it came on as the shared files know an editor (module
    doc); `panel`, the panel's connection's id, of a call a panel made (a tool it calls: its caller's `panel`)."""
    if call not in CALLS:
        known = call in definition.CALLS or call in definition.SYSTEM
        raise AppError(f"{call}: no such call" + (" here" if known else ""), 404)
    who = capabilities.principal(host, app)
    bound = args.get("instance")
    if not who.instanced:                                   # the compositor's: none unless the call names one
        inst = instance_named(host, bound) if bound else None
    else:                                                   # an app's own call, or a first party app's of the system
        free = call in definition.UNBOUND or (who.first_party and call in definition.SYSTEM)   # tier (each naming its
        inst = None if free and not bound else instance_of(host, who.name, bound)  # agent's group): none; else 400
    capabilities.check(host, who, inst, call, args, side)
    given = {k: v for k, v in args.items() if k != "instance"}
    try:
        return CALLS[call](_Ctx(host, who, inst, incoming, seat, panel), given)
    except AgentAPIError as exc:
        raise AppError(str(exc), {"not_found": 404, "refused": 403, "gone": 410, "invalid": 400}.get(exc.kind, 502)) \
            from None


class _Ctx:
    def __init__(self, host: Any, who: "capabilities.Principal", inst: Optional[Instance],
                 incoming: Optional[Incoming], seat: Optional[str] = None, panel: Optional[str] = None):
        self.host, self.who, self.inst, self.incoming, self.given_seat = host, who, inst, incoming, seat
        self.app, self.manifest, self.panel = who.name, who.manifest, panel

    @property
    def first_party(self) -> bool:
        return self.who.first_party

    @property
    def agents(self):
        return self.host.agent_api

    @property
    def seat(self) -> str:
        """The connection as an editor of the shared files, as a page is one (module doc): a panel's socket's own; the
        backend's connection's, one per instance."""
        if self.given_seat:
            return self.given_seat
        return f"{backend_seat(self.app, self.incoming)}:{self.inst.id}"

    def cancelled(self) -> bool:
        return self.incoming is not None and self.incoming.cancelled.is_set()


# ---------------------------------------------------------------- agents


def _value(x: Any) -> Any:
    return getattr(x, "value", x)


def _page_home(c: _Ctx) -> dict:
    """The home as the page lists it, each actor with its avatar and hue (home.py's `page_home`: the host's home_view,
    the read every stream a change woke shares, read again only once another change rang -- never the agent layer's
    `home_agents`, which has no avatars: they are the application's); not read now (the platform's database locked):
    an empty one."""
    try:
        return home.page_home(c, woken=True)
    except (AgentAPIError, sqlite3.OperationalError):
        return {}


def _summaries(c: _Ctx, group_name: Optional[str] = None) -> Dict[str, dict]:
    """The instance's group's agents (or `group_name`'s) as the home lists them (`_page_home`), by channel."""
    named = group_name or (c.inst.gatherer if c.inst is not None else None)
    group = next((g for g in _page_home(c).get("gatherers") or [] if g.get("name") == named), None)
    return {a["channel"]: a for a in (group or {}).get("agents") or [] if a.get("channel")}


def _listed(c: _Ctx, channel: str) -> Optional[dict]:
    """The agent as the home lists it (`_page_home`), in whichever group it is (a call of the compositor's: bound to
    no instance)."""
    return next((a for g in _page_home(c).get("gatherers") or [] for a in g.get("agents") or []
                 if a.get("channel") == channel), None)


def _name(a: Optional[dict]) -> Optional[str]:
    name = (a or {}).get("name")
    return name.get("text") if isinstance(name, dict) else name


def _said(channel: str, a: Optional[dict], inst: Instance) -> dict:
    a = a or {}
    said = str(a.get("last_user_message") or "").strip().split("\n", 1)[0][:200]
    return {"channel": channel, "name": _name(a), "avatar": a.get("avatar"), "folder": a.get("cwd") or inst.folder,
            "status": _value(a.get("status")), "hue": a.get("avatar_hue"), "said": said or None,
            "last": a.get("last") or None, "harness": a.get("harness"), "role": a.get("role")}


def _list(c: _Ctx, a: dict) -> list:
    mine = c.host.agents_of(c.inst)
    by = _summaries(c)
    out = [_said(ch, by.get(ch), c.inst) for ch in mine]
    if a.get("all"):
        out += [_said(ch, s, c.inst) for ch, s in sorted(by.items()) if ch not in mine]
    return out


def _state(c: _Ctx, channel: str, summary: Any = None) -> dict:
    """What an agent is doing, as agents.state answers it (galaxia_interface's {status, turn_over, asking, failing,
    stopped, name}): `state_of` AgentAPI's `state`, and its name as the home lists it."""
    s = state_of(c.agents.state(channel))
    if summary is None:                                     # (with no instance: wherever the home lists it)
        summary = _summaries(c).get(channel) if c.inst is not None else _listed(c, channel)
    return {**s, "name": _name(summary)}


def state_of(now: Any) -> dict:
    """agents.state's answer but its name, of AgentAPI's AgentNow of an agent's state alone (its `state`): its state's
    own code, its turn over unless it starts or runs, what it asks and its calls failing as `_asking` and `_failing` say
    them, how its turn was cut off (`cut_off`: "esc", "closed") -- what agents.state answered of the agent layer's
    ActorState before AgentAPI's protocol 7 (step 20c), the same."""
    status = _value(now.code)
    return {"status": status, "turn_over": status not in ("running", "starting"), "asking": _asking(now.asking),
            "failing": _failing(status, now.failing, now.stop), "stopped": now.cut_off}


ASK_KINDS = ("question", "plan", "permission", "menu")      # what agents.state says an agent asks
ASK_CHARS = 2000                                            # the most of its words agents.state says


def _clip(value: Any, chars: int) -> str:
    text = value if isinstance(value, str) else "" if value is None else str(value)
    return text if len(text) <= chars else text[:chars] + "…"


def _asking(view: Any) -> Optional[dict]:
    """What agents.state says an agent asks -- {id, kind (ASK_KINDS), text, options: [{id, label}]} -- of AgentAPI's
    view of it (AskView): a dialog its terminal shows, a menu as it starts or else a permission, in its question's
    words or its title; a permission in what it is for, or its tool; a plan, in its words; a question, in its first
    question's words, with that question's options by their labels (the first 20) -- its words cut to ASK_CHARS (a
    dialog's as its screen shows them)."""
    if not view:
        return None
    kind = view.get("kind")
    if kind == "dialog":
        options = [o if isinstance(o, str) else str(o.get("label") if isinstance(o, dict) else o)
                   for o in view.get("options") or []]
        return {"id": str(view.get("id") or ""), "kind": "menu" if view.get("menu") else "permission",
                "text": view.get("said") or view.get("title") or "",
                "options": [{"id": str(n), "label": label} for n, label in enumerate(options)]}
    options: List[Any] = []
    if kind == "permission":
        said = view.get("said") or view.get("tool") or ""
    elif kind == "plan":
        said = view.get("plan") or ""
    else:
        first = (view.get("questions") or [{}])[0]
        said = first.get("question") or ""
        options = [str(o.get("label")) for o in first.get("options") or []][:20]
        kind = kind if kind in ASK_KINDS else "question"
    return {"id": str(view.get("id") or ""), "kind": kind, "text": _clip(said, ASK_CHARS),
            "options": [{"id": str(n), "label": label} for n, label in enumerate(options)]}


def _failing(status: str, failing: Any, stop: Any) -> Optional[dict]:
    """agents.state's {error, retry_at} of an agent's calls failing (AgentAPI's FailingNow) -- while it is at work, or
    asks, or starts -- or of its error (its turn stopped by one: its record's `stop`, else its calls'); None else."""
    if failing and status not in ("error", "idle", "stopped", "closed"):
        error = failing.get("error")
    elif status == "error":
        error = (stop.get("error") if stop else None) or (failing.get("error") if failing else None)
    else:
        return None
    return {"error": str(error or ""), "retry_at": None}


def _states(c: _Ctx, a: dict) -> Streamed:
    """Each agent's state as it changes ({channel, state}): looked at every STATES_EVERY seconds, until cancelled."""
    def items():
        seen: Dict[str, dict] = {}
        by: Dict[str, dict] = {}
        read = 0.0
        while not c.cancelled():
            if time.time() - read > NAMES_EVERY:              # the home read now and then: names, the group's actors
                by, read = _summaries(c), time.time()
            mine = c.host.agents_of(c.inst)
            channels = mine + ([ch for ch in sorted(by) if ch not in mine] if a.get("all") else [])
            for ch in channels:
                try:
                    now = _state(c, ch, by.get(ch))
                except (AgentAPIError, AppError):
                    continue
                if seen.get(ch) != now:
                    seen[ch] = now
                    yield {"channel": ch, "state": now}
            if c.incoming is not None:
                c.incoming.cancelled.wait(STATES_EVERY)
            else:
                return
    return Streamed(items())


def _harnesses(c: _Ctx, a: dict) -> list:
    """The harnesses an agent can be started on here, as the page's own start menus offer them (those the home can
    start that run in a terminal here: AgentAPI's `harnesses`), the default first."""
    try:
        known = c.agents.harnesses() if c.agents is not None else []
    except AgentAPIError:
        known = []
    return [{"name": h.name, "label": h.label} for h in known if h.terminal]


def _home_own(c: _Ctx) -> None:
    """Refused (409) for an instance of the home's own (app_host.py's HOME): no agent is attached to it."""
    if c.inst is not None and not c.inst.gatherer:
        raise AppError(f"{c.inst.id}: the home's own, in no group -- no agent is attached to it", 409)


def _attach(c: _Ctx, a: dict) -> None:
    from .. import task_links, tasks, tool_gateway
    _home_own(c)
    channel = str(a["channel"])
    if tool_gateway.HOST is not c.host:                     # a host of its own (no server's tasks): attached at once
        return c.host.attach(c.inst.gatherer, c.inst.id, channel, by="app")
    if not task_links.taskable(c.inst.gatherer, tasks.app_item(c.inst.id)):
        label = c.manifest.label
        raise AppError(f"every agent of the group can use {label}: no agent is attached to it", 409)
    task_links.link(c.inst.gatherer, c.inst.id, channel, move=True)


def _detach(c: _Ctx, a: dict) -> None:
    from .. import task_links, tool_gateway
    _home_own(c)
    channel = str(a["channel"])
    if tool_gateway.HOST is not c.host:
        return c.host.detach(c.inst.gatherer, c.inst.id, channel, by="app")
    task_links.unlink(c.inst.gatherer, c.inst.id, channel)


def _send(c: _Ctx, a: dict) -> dict:
    if pane.is_chat(c):                                     # the system tier's: the user's own, as Chat sends it
        return pane.send(c, a)
    channel, text = str(a["channel"]), a["text"]
    if channel in c.host.agents_of(c.inst) and c.manifest.capabilities.message_agents:
        c.host.send_agent(c.app, c.inst, channel, text)
    else:
        if c.host.agents is None:
            raise AppError("this host has no actors to message", 404)
        if not text.strip():
            raise AppError("agents.send: what to say?", 400)
        if channel == GROUP_AGENT:                          # the group's coordinator agent, started if it has none
            channel = coordinators.start(c.agents, c.inst.gatherer)["session_id"]
        c.host.agents.send(c.inst.gatherer, channel, text, sender=c.app)
    return {"channel": channel}


#: How long a message sent from Chat to an agent's terminal opens a turn its state does not have yet: as long as its
#: state counts it at work (galaxia/agents/knowledge/state/step.py's UNSEEN_SECONDS, `_sent_pending`).
OPENING_SECONDS = 15.0


def _interrupt(c: _Ctx, a: dict) -> None:
    """Its turn stopped as Chat's Esc stops it: Esc typed into the terminal the platform runs for it (AgentAPI's
    `type`, as POST /api/terminal/input types the page's key) -- Esc is the key that stops a turn in every harness's
    screen, held by the terminal while the platform's own keys go in (a message pasted: the runtime's STOP_KEYS) --
    and only while it works or asks, or a message sent to it opens its turn: never while it starts (Esc would answer
    its harness's first menu: "No" to trusting its folder) or is idle (Claude Code takes Esc twice for its rewind).
    Refused: no terminal of the platform's (an agent run headless has none to stop it in); nothing to stop."""
    channel = str(a["channel"])
    row = c.agents.session(channel)
    sid = (row or {}).get("session_id")
    if not sid or not row.get("terminal"):
        raise AppError(f"{channel}: no terminal of the platform's to stop its turn in", 404)
    if row.get("status") == "starting":
        raise AppError(f"{channel} is starting: Esc would answer its harness's menu, not stop a turn", 409,
                       kind="busy")
    if not _at_work(c, channel, row):
        raise AppError(f"{channel} is not at work: no turn to stop", 409)
    c.agents.type(sid, ESC)


def _at_work(c: _Ctx, channel: str, row: dict) -> bool:
    """Whether the agent works or asks (its state), or a message sent to its terminal (`row`: its session's, as the
    runtime lists it) opened a turn its state does not have yet -- as Chat's own Esc is sent (apps/chat's esc.ts)."""
    try:
        if _value(c.agents.state(channel).code) in ("running", "asking"):
            return True
    except AgentAPIError:
        pass
    now = time.time()
    return any(isinstance(s, dict) and now - float(s.get("at") or 0) < OPENING_SECONDS for s in row.get("sent") or ())


def _start(c: _Ctx, a: dict) -> str:
    text = a["text"]
    if a.get("attach", True) is not False:
        return c.host.start_agent(c.app, c.inst, text, a.get("name"), a.get("harness"), a.get("model"),
                                  a.get("folder"))
    if c.host.agents is None:
        raise AppError("this host starts no actors", 404)
    if not text.strip():
        raise AppError("agents.start: its first message?", 400)
    where = a.get("folder") or c.inst.folder
    if not where or not os.path.isdir(where):
        raise AppError(f"agents.start: which folder it works in{f' ({where}: no such folder)' if where else ''}", 400)
    spec = StartSpec(group=c.inst.gatherer, cwd=os.path.realpath(where), model=a.get("model"), name=a.get("name"))
    if a.get("harness"):
        spec.harness = a["harness"]                    # (none named: StartSpec's default)
    agent = c.agents.start(spec).agent
    c.host.agents.send(c.inst.gatherer, agent, text, sender=c.app)
    return agent


# ---------------------------------------------------------------- events


def _subscribe(c: _Ctx, a: dict) -> Streamed:
    sub, leave = c.host.subscribe(c.app, c.inst, [str(t) for t in a["types"]], int(a.get("after") or 0), messages=False,
                                  channel=a.get("channel"))

    def items():
        try:
            while not c.cancelled():
                try:
                    kind, value = sub.queue.get(timeout=1.0)
                except queue.Empty:
                    continue
                if kind == "event":
                    yield value
        finally:
            leave()
    return Streamed(items(), cancel=lambda: sub.queue.put(("end", None)))


def _read(c: _Ctx, a: dict) -> list:
    c.host.flush()                                          # what it inserted, readable
    return c.host.read(c.app, c.inst, [str(t) for t in a["types"]], int(a.get("after") or 0), a.get("channel"),
                       int(a.get("limit") or 500))


# ---------------------------------------------------------------- docs


def _docs(c: _Ctx):
    m = c.manifest
    if not m.capabilities.docs:                             # (checked already; a host's own check too)
        raise AppError(f"{c.app} does not ask for the host's shared files (capabilities.docs)", 403)
    if c.host.docs is None:
        raise AppError("this host has no shared files", 404)
    return c.host.docs


def _raw(v: Any) -> Any:
    """A Yjs update (or state vector) the shared files carry as base64, as bytes."""
    if isinstance(v, str):
        try:
            return base64.b64decode(v, validate=True)
        except (binascii.Error, ValueError):
            return v
    if isinstance(v, list):
        return [_raw(x) for x in v]
    return v


def _with_bytes(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _raw(v) if k in ("update", "sv", "aware") else v for k, v in value.items()}
    return value


def _open(c: _Ctx, a: dict) -> Streamed:
    joined = _docs(c).open(a["path"], a["root"], c.seat, int(a["client"]), a.get("hold") or "zone")   # (the default hold)

    def items():
        try:
            while not c.cancelled():
                got = joined.take(1.0)
                if got is None:
                    return
                for name, value in got:
                    yield {"name": name, "value": _with_bytes(value)}
        finally:
            joined.close()
    return Streamed(items())


def _doc(method: str, conn: bool = False, gatherer: bool = False, **named: str) -> Callable[[_Ctx, dict], Any]:
    """docs.<method> of the shared files (app_docs.py's Docs), given the call's arguments by name -- those the definition
    names otherwise than Docs does, `named` (dir -> directory) -- and, `conn`, the connection's seat; `gatherer`, the
    instance's group."""
    def call(c: _Ctx, a: dict) -> Any:
        kw = {named.get(k, k): v for k, v in a.items()}
        if conn:
            kw["conn"] = c.seat
        if gatherer:
            kw["gatherer"] = c.inst.gatherer
        got = getattr(_docs(c), method)(**kw)
        return list(got) if isinstance(got, tuple) else got
    return call


def _no_branch(c: _Ctx, a: dict) -> None:
    """docs.approve, docs.decide: agent branches were removed, and stay in protocol 1.x (definition.py)."""
    raise AppError("no actor works on a branch of its own: agent branches were removed", 404)


# ---------------------------------------------------------------- the table


CALLS: Dict[str, Callable[[_Ctx, dict], Any]] = {
    "agents.attached": lambda c, a: c.host.agents_of(c.inst),
    "agents.list": _list,
    "agents.harnesses": _harnesses,
    "agents.attach": _attach,
    "agents.detach": _detach,
    "agents.state": lambda c, a: _state(c, str(a["channel"])),
    "agents.states": _states,
    "agents.send": _send,
    "agents.answer": lambda c, a: (c.agents.answer(str(a["channel"]), str(a["call"]), dict(a["choice"])), None)[1],
    "agents.interrupt": _interrupt,
    "agents.transcript": lambda c, a: c.agents.transcript(str(a["channel"]), after=a.get("after"),
                                                          before=a.get("before"),
                                                          group=pane.group_of(c, a) if pane.is_chat(c) else
                                                          c.inst.gatherer),
    "agents.start": _start,
    "events.read": _read,
    "events.subscribe": _subscribe,
    "events.insert": lambda c, a: c.host.insert(c.app, c.inst, list(a["events"]), a.get("channel")),
    "tools.call": lambda c, a: c.host.call(c.app, c.inst, str(a["tool"]), dict(a.get("args") or {}),
                                           Caller(gatherer=c.inst.gatherer, panel=c.panel)).to_dict(),
    "notices.send": lambda c, a: c.host.notify(c.app, c.inst, a["title"], a.get("text") or "", a.get("key"),
                                               ("ag",) if a.get("show") is None else a["show"], a.get("where")),
    "notices.clear": lambda c, a: c.host.settle_notice(c.inst.gatherer, c.inst.id, a["which"], by="app", name=c.app),
    "docs.listing": _doc("listing", dir="directory"),
    "docs.about": _doc("about"),
    "docs.create": _doc("create"),
    "docs.files": _doc("files", dir="directory"),
    "docs.open": _open,
    "docs.edit": lambda c, a: _docs(c).edit(a["path"], a["root"], c.seat, bytes(a["update"])),
    "docs.aware": lambda c, a: _docs(c).aware(a["path"], a["root"], c.seat, bytes(a["update"])),
    "docs.hold": _doc("hold", conn=True),
    "docs.state": _doc("state"),
    "docs.view": _doc("view"),
    "docs.put": _doc("put"),
    "docs.save": _doc("save"),
    "docs.settle": _doc("settle"),
    "docs.clear_zone": _doc("clear_zone"),
    "docs.branches": lambda c, a: [],               # agent branches were removed: none (definition.py)
    "docs.approve": _no_branch,
    "docs.decide": _no_branch,
    "docs.changes": _doc("changes", gatherer=True),
    "docs.writers": _doc("writers", dirs="directories"),
    "panels.tell": lambda c, a: c.host.tell(c.inst, a["message"]),
    "panels.count": lambda c, a: c.host.panels_of(c.inst),
    "instances.list": lambda c, a: [i.to_dict() for i in _instances(c)],
    "instances.close": lambda c, a: _close_instance(c),
    "data.folder": lambda c, a: c.host.data_folder(c.app),
    "data.home": lambda c, a: galaxia_home.home(),
    "settings.get": lambda c, a: app_settings.values_of(c.manifest, c.agents.config),
    "badges.set": lambda c, a: _badge(c, a),
    "status.set": lambda c, a: _status(c, a),
    "contributions.watch": lambda c, a: _watch_contributions(c, a),
    "commands.run": lambda c, a: _run_command(c, a),
}


def _badge(c: _Ctx, a: dict) -> None:
    """(1.4) A badge on an actor: an agent attached to the instance, or (the app asking `actors`, as the check said) one
    of its group's."""
    channel = str(a["channel"])
    if channel not in c.host.agents_of(c.inst) and channel not in _summaries(c):
        raise AppError(f"{channel}: no agent of {c.inst.gatherer}", 404)
    c.host.contributions.set_badge(c.app, c.inst, str(a["badge"]), channel, str(a.get("value") or ""),
                                   str(a.get("tip") or ""))


def _status(c: _Ctx, a: dict) -> None:
    c.host.contributions.set_status(c.app, str(a["item"]), str(a.get("text") or ""), str(a.get("tip") or ""))


def _watch_contributions(c: _Ctx, a: dict) -> Streamed:
    return Streamed(c.host.contributions.watch(c.cancelled), cancel=c.host.contributions.wake)


def _run_command(c: _Ctx, a: dict) -> Any:
    """(1.4) A command the user picked: its app's backend's `command` handler given what it was picked on -- once the
    target is of its point's shape (nothing else is handed on) and its app offers the command there."""
    app, name, target = str(a["app"]), str(a["command"]), a["target"]
    m = c.host.hosted(app).manifest                          # (404: no such app)
    point = str(target.get("point") or "")
    try:
        given = target_of(point, target)
    except GalaxiaError as exc:
        raise AppError(str(exc), 400) from None
    if not m.offers(name, point):
        raise AppError(f"{name}: not a command {m.label} offers at {point}", 403 if m.command(name) else 404)
    if point == "status" and not any(x.name == given["item"] and x.command == name for x in m.status):
        raise AppError(f"{given['item']}: not a status item of {m.label}'s running {name}", 403)
    return c.host.backend(app).command(name, given)


def _close_instance(c: _Ctx) -> None:
    """The instance ended by its own app (1.3), as the user closes one (POST /api/apps/close): its agents detached and
    its backend told (`close`), by the host; out of its task, where the host is the server's (task_links.py)."""
    from .. import task_links, tool_gateway
    c.host.close_instance(c.inst.gatherer, c.inst.id, by="app")
    if tool_gateway.HOST is c.host:
        task_links.closed(c.inst.gatherer, c.inst.id)


def _instances(c: _Ctx) -> List[Instance]:
    with c.host.lock:
        return [i for i in c.host.instances.values() if i.app == c.app]


CALLS.update(pane.CALLS)                                    # the system tier's: an agent's pane's (`chat`), pane.py
CALLS.update(home.CALLS)                                    # the home read and followed (`home`), home.py
CALLS.update(organize.CALLS)                                # the home arranged (`organize`), organize.py
CALLS.update(layout.CALLS)                                  # the page's frame host's (`layout`), layout.py
CALLS.update(notifications.CALLS)                           # what wants the user, settled (`notifications`)
CALLS.update(config.CALLS)                                  # ag's settings (`config`), config.py
CALLS.update(manage_apps.CALLS)                             # the app manager (`manage_apps`), manage_apps.py


def served(system: Collection[str] = ()) -> List[str]:
    """The calls the platform serves an app: what its hello lists (its backend's, its panel's) -- and the system
    tier's of the system capabilities `system` (system_of: those an app of Galaxia's own asks), so that its
    `galaxia.has` says them."""
    return sorted(c for c in CALLS if c in definition.CALLS
                  or (c in definition.SYSTEM and definition.SYSTEM[c].capability in system))


def system_of(host: Any, app: str) -> Tuple[str, ...]:
    """The system capabilities app `app` may use, as the host found it: those its manifest asks, if it is first party
    (the installer's first_party: shipped with Galaxia); none, for any other app."""
    from application_layer.installer.finding import first_party
    try:
        m = host.hosted(app).manifest
    except AppError:
        return ()
    if not first_party(m):
        return ()
    return tuple(c for c in definition.SYSTEM_CAPABILITIES if getattr(m.capabilities, c, False))
