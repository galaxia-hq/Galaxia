"""The calls of an agent's pane, the system tier's (definition.SYSTEM; DESIGN.md, "Apps: plan" G and "Apps: the
contract"): what the page's own pane -- Chat, and its other views: Terminal, History, Messages, Transcript, Details --
reads and does, for a first party app asking `chat` (galaxia_interface's capabilities.py checks it, as every call, and
refuses it to any other app), each answered by what answers the page's route: the same
AgentAPI call, or the same function of agent_pane.py where the route does more. Chat reaches any agent of the home,
not only those attached to its instance: an agent's group is the call's `group`, else the group of the agent's session
(started from the platform), else the instance's.

    agents.view           the agent's detail (api/stream.py's `agent`: agent_pane's detail_of, signature), woken by
                          the server's hub as the page's stream is; and (`actor`) the agent as the stream's `home`
                          lists it, with the harnesses' facts (`listed`: the host's home_view, the server's) -- what
                          Chat shows of its conversation is Chat's backend's (step 11b: of agents.events and agents.now)
    agents.detail         GET /api/agent: AgentAPI's detail
    agents.send           POST /api/send (Chat's own: the user's message, its `cid`): AgentAPI's send -- calls.py's
                          `_send` hands an app asking `chat` here
    agents.upload         galaxia_home.py's save_upload (the page's POST /api/upload as was: Chat's alone now)
    agents.terminal       POST /api/terminal (`open`: AgentAPI's open_terminal; else one open resized, as the page sizes
                          one opened elsewhere), then GET /api/terminal: agent_pane's terminal_output
    agents.type, resize   POST /api/terminal/input, /resize: AgentAPI's type, resize
    agents.events         a page of its events: AgentAPI's events (step 11b: what Chat's backend makes its view of)
    agents.watch_events   its events as they are stored: AgentAPI's events from a cursor, woken by the server's hub
    agents.event_body     one body of an event, whole: AgentAPI's event_body
    agents.now            what is its own now and not an event, as the home lists it: its record in the host's home
                          read (home.watch's, the Sidebar's) as AgentAPI's AgentNow says it (`record_now`); AgentAPI's
                          agent_now without one
    agents.image          GET /api/image: AgentAPI's image
    agents.history        GET /api/history (the Messages view): AgentAPI's agent_history
    agents.context        GET /api/context (Details): AgentAPI's read
    agents.rename         POST /api/name: AgentAPI's rename
    agents.close          POST /api/stop (the list's ×: its process closed): AgentAPI's stop
    agents.reopen         POST /api/terminal (the Terminal view's "Open again"): AgentAPI's open_terminal
    agents.discard        POST /api/discard: AgentAPI's discard
    agents.group_events,  a group's history, as the History view reads it -- Chat's backend lays it out, and makes
    tasks, find,          what its model is given (apps/chat/backend/src/history/): AgentAPI's group_events, tasks,
    picked_events,        find, picked_events, stored_events, event_parts (GET /api/event)
    stored_events,
    event_parts
    history.build         POST /api/history/build: AgentAPI's build
    history.complete,     the group's model run over a prompt Chat's backend made of picked history (what the History
    job, stop             view's records are made with, kept by Chat's backend): AgentAPI's complete and job, job,
                          stop_job
    history.save          what the model made, saved where a harness reads it: AgentAPI's save_for_harness

Each is `fn(c, args)`, c being calls.py's _Ctx: its host, app, instance, AgentAPI (`c.agents`) and the call's
`incoming` (a stream's cancel)."""

import base64
import mimetypes
import sys
import time
from typing import Any, Callable, Dict, Optional

from galaxia.agents.model.errors import AgentAPIError, NotFound
from galaxia_interface.protocol import Streamed

from application_layer.server.app_backend import AppError

from .. import agent_pane, galaxia_home
from . import home as home_calls

JOB_WAIT = 60.0               # the longest history.job waits for a job's end
LOOK_EVERY = 1.0              # agents.view, with no hub to wake it (a host made alone): how often it looks


def is_chat(c: Any) -> bool:
    """Whether the app making the call (or the compositor) asks `chat` and is first party: the pane's, reaching any
    agent as the page does."""
    return bool(c.manifest.capabilities.chat) and c.first_party


def group_of(c: Any, a: dict) -> str:
    """The group of the agent (or the read) a call names: its `group`; else its session's (one started from the
    platform); else the instance's -- with none (the compositor's call), refused (400): name its group."""
    if a.get("group"):
        return str(a["group"])
    channel = a.get("channel")
    if channel:
        try:
            got = c.agents.session(str(channel)).get("gatherer")
            if got:
                return str(got)
        except AgentAPIError:
            pass
    if c.inst is None:
        raise AppError(f"{channel or 'its group'}: no session of the platform's, and no group named", 400)
    return c.inst.gatherer


def _session(c: Any, channel: str) -> Optional[dict]:
    """The agent's session, started from the platform (or taken in), as its table has it; None: none."""
    try:
        return c.agents.session(channel)
    except NotFound:
        return None


def _terminal_of(c: Any, channel: str) -> str:
    """The id of the agent's terminal the platform runs (its session's); 404: none."""
    row = _session(c, channel)
    if row is None:
        raise AppError(f"{channel}: no terminal of the platform's", 404)
    return str(row["session_id"])


def _keepalive() -> float:
    from .. import server
    return server.KEEPALIVE


# ---------------------------------------------------------------- Chat


def view(c: Any, a: dict) -> Streamed:
    """The agent as it changes (module doc): `detail`, {detail} at once and each time the agent changes; and, `actor`,
    {actor} (the agent as the home lists it: `listed`) and {harnesses} at once and each time the home does, or time
    alone changes it (Running, Idle), looked at every KEEPALIVE. Refused asking neither."""
    channel, group, detail, actor = str(a["channel"]), group_of(c, a), bool(a.get("detail")), bool(a.get("actor"))
    if not (detail or actor):
        raise AppError("agents.view: neither `detail` nor `actor` asked for", 400)
    hub = getattr(c.host, "hub", None)
    every = _keepalive() if hub is not None else LOOK_EVERY
    held: list = []                                  # its watch on the hub, once the stream runs: woken to cancel

    def items():
        sent: Dict[str, str] = {}
        watch = hub.watch(group, channel) if hub is not None else None
        if watch is not None:
            held.append(watch)
        try:
            while not c.cancelled():
                if watch is not None:                # woken by the hub, as the page's stream is; or KEEPALIVE on
                    woken = watch.wake.wait(every)
                    if c.cancelled():
                        return
                    if woken and sent:
                        time.sleep(_coalesce())      # the rest of a burst (a call stores many events)
                    home, changed, _ = watch.take()
                else:
                    woken = home = changed = True
                reads = []
                # the agent as the home lists it first: what says it can be messaged (Chat's message box), a read of the
                # home every stream shares
                if actor and (home or not woken):
                    reads.append(lambda: listed(c, group, channel, woken))
                if detail and changed:
                    reads.append(lambda: [("detail", agent_pane.detail_of(c.agents, group, channel))])
                for read in reads:
                    for name, value in read():
                        sig = agent_pane.signature(value)
                        if sent.get(name) != sig:
                            sent[name] = sig
                            yield {name: value}
                if watch is None and (c.incoming is None or c.incoming.cancelled.wait(every)):
                    return
        finally:
            if watch is not None:
                hub.drop(watch)
    return Streamed(items(), cancel=lambda: [w.wake.set() for w in held])


def listed(c: Any, group: str, channel: str, woken: bool = False) -> list:
    """The agent as the home lists it -- the page's stream's `home`, the same read (the host's home_view: server.py's,
    one for every stream a change woke) -- its session, state, what it asks and what Esc took back among it: [("actor",
    its record, or None: the home lists no such agent of the group), ("harnesses", {info, default, terminals}: the
    harnesses' facts as the home has them -- their labels, what each says it asks and stopped with -- and whether the
    platform runs agents' terminals, the home's `terminals`, where it says)]. A host of its own: the home read now
    (home.py's `page_home`); the home not read now (the platform's database locked): nothing, read again next time."""
    try:
        home = home_calls.page_home(c, woken)
    except Exception as exc:  # noqa: BLE001 - as the page's stream: the record kept as it was sent, read again later
        print(f"platform: agents.view's actor not read now ({exc})", file=sys.stderr, flush=True)
        return []
    record = next((agent for g in home.get("gatherers") or () if g.get("name") == group
                   for agent in g.get("agents") or () if agent.get("channel") == channel), None)
    return [("actor", record),
            ("harnesses", {"info": home.get("harness_info") or {}, "default": home.get("harness_default"),
                           **({"terminals": home["terminals"]} if "terminals" in home else {})})]


def _coalesce() -> float:
    from .. import server
    return server.COALESCE


def send(c: Any, a: dict) -> dict:
    """The user's message to the agent, as Chat sends it (POST /api/send): typed into its terminal, or one opened for it
    (cols x rows, fullscreen), or given to its agent; one not started here taken in by its group first; `cid` the
    send's id, which the view tells the message it became by -> {channel, queued, terminal}. Refused while its message
    box can't take it (busy: try again)."""
    channel, text = str(a["channel"]), str(a["text"])
    group = None if _session(c, channel) is not None else group_of(c, a)
    try:
        sent = c.agents.send(channel, text, cid=str(a.get("cid") or "") or None, group=group,
                             cols=int(a.get("cols") or 120), rows=int(a.get("rows") or 32),
                             fullscreen=bool(a.get("fullscreen")))
    except AgentAPIError as exc:
        if "box" in exc.details:                         # its terminal's message box can't take it now
            raise AppError(str(exc), 409, kind="busy") from None
        raise
    row = _session(c, channel) or {}
    return {"channel": channel, "queued": bool(getattr(sent, "queued", False)), "terminal": bool(row.get("terminal"))}


def upload(c: Any, a: dict) -> dict:
    """A file pasted into a message, kept in the home for its agent to read (galaxia_home.py's save_upload)
    -> {path}. Its media type `type`, else guessed from `name`."""
    kind = str(a.get("type") or "") or mimetypes.guess_type(str(a.get("name") or ""))[0] or ""
    try:
        return galaxia_home.save_upload(kind, base64.b64encode(bytes(a["data"])).decode("ascii"))
    except ValueError as exc:
        raise AppError(str(exc), 400) from None


# ---------------------------------------------------------------- the terminal


def terminal(c: Any, a: dict) -> Streamed:
    """The agent's terminal, its harness's own screen, cols x rows: opened (`open`; started if it has none, `fullscreen`
    as asked), else the one open now resized to it (0 x 0: left as it is -- a view not drawn yet, as GET /api/terminal
    left it) -- then what it prints, from all that is kept (agent_pane's terminal_output): items {data (bytes), at,
    reset}, then {exit: its code} once its process ends ({exit: null, none: true}: it had none)."""
    channel, cols, rows = str(a["channel"]), int(a["cols"]), int(a["rows"])
    if a.get("open"):
        group = None if _session(c, channel) is not None else group_of(c, a)
        sid = c.agents.open_terminal(channel, cols, rows, fullscreen=bool(a.get("fullscreen")), group=group)
    else:
        row = _session(c, channel)
        sid = str(row["session_id"]) if row is not None else channel
        if row is not None and row.get("terminal") and cols > 0 and rows > 0:
            c.agents.resize(sid, cols, rows)             # one opened elsewhere (a message sent): at the size drawn here
    output = agent_pane.terminal_output(c.agents.output_after, sid)

    def items():
        for got in output:
            if c.cancelled():
                return
            if got is None:
                continue
            name, value = got
            if name == "out":
                yield {"data": bytes(value["data"]), "at": value["at"], "reset": bool(value["reset"])}
            else:
                yield {"exit": value["code"], **({"none": True} if name == "none" else {})}
    return Streamed(items())


def type_(c: Any, a: dict) -> None:
    """What was typed in the agent's terminal, as typed (POST /api/terminal/input: AgentAPI's type)."""
    c.agents.type(_terminal_of(c, str(a["channel"])), bytes(a["data"]))


def resize(c: Any, a: dict) -> None:
    c.agents.resize(_terminal_of(c, str(a["channel"])), int(a["cols"]), int(a["rows"]))


# ---------------------------------------------------------------- what it did: files, the image viewer, its history


def image(c: Any, a: dict) -> dict:
    """The image call `call`'s result holds, as stored in event `row` (GET /api/image): {type, data}."""
    media_type, body = c.agents.image(int(a["row"]), str(a["call"]), group=group_of(c, a))
    return {"type": media_type, "data": bytes(body)}


# ---------------------------------------------------------------- the agent itself


def reopen(c: Any, a: dict) -> None:
    """A closed agent started again with no message: its terminal opened, cols x rows (the Terminal view's Open again:
    AgentAPI's open_terminal), one not started here taken in by its group first."""
    channel = str(a["channel"])
    group = None if _session(c, channel) is not None else group_of(c, a)
    c.agents.open_terminal(channel, int(a.get("cols") or 120), int(a.get("rows") or 32),
                           fullscreen=bool(a.get("fullscreen")), group=group)


def rename(c: Any, a: dict) -> dict:
    """The reader's name for the agent ("": none), as POST /api/name gives it (AgentAPI's rename) -> {name, store,
    error, terminal}."""
    got = c.agents.rename(str(a["channel"]), str(a["name"]), group=group_of(c, a),
                          harness=str(a.get("harness") or "") or None, cwd=str(a.get("cwd") or "") or None)
    return {"name": got.name, "store": got.store, "error": got.error, "terminal": got.terminal}


# ---------------------------------------------------------------- the group's history


def _optional(a: dict, name: str) -> Optional[str]:
    return str(a[name]) if a.get(name) else None


def _number(a: dict, name: str, default: int) -> int:
    return default if a.get(name) is None else int(a[name])


def complete(c: Any, a: dict) -> dict:
    """The group's model run over the prompt, in the background (AgentAPI's complete): the job as it is given."""
    return c.agents.job(c.agents.complete(group_of(c, a), str(a["prompt"]), str(a["instruction"]),
                                          purpose=str(a.get("purpose") or "complete"), agent=_optional(a, "channel")))


def job(c: Any, a: dict) -> dict:
    return c.agents.job(str(a["job"]), wait=max(0.0, min(float(a.get("wait") or 0), JOB_WAIT)))


def save(c: Any, a: dict) -> dict:
    named = {"harness": str(a["harness"])} if a.get("harness") else {}     # (none named: AgentAPI's default)
    return c.agents.save_for_harness(str(a["kind"]), dict(a["made"]), str(a["target"]),
                                     directory=str(a.get("directory") or ""), version=str(a.get("version") or ""),
                                     **named)


def _channel(a: dict) -> str:
    return str(a["channel"])


# ---------------------------------------------------------------- its events, and what is its own beside them (11b)


EVENTS_LIMIT = 2000           # a page's events, unless asked otherwise (AgentAPI's default)
PREVIEW = 4000                # a body's characters sent, unless asked otherwise (0: none cut)


def _events_page(c: Any, a: dict, channel: str, group: str, after: int, turns: Optional[int],
                 reads_after: Optional[int], before: Optional[int] = None) -> dict:
    """AgentAPI's events of the agent, as the call `a` asks them (agents.events'), from `after` on -> its page, JSON."""
    preview = a.get("preview")
    page = c.agents.events(channel, group=group, after=after, before=before,
                           types=[str(t) for t in a["types"]] if a.get("types") is not None else None,
                           skip=[str(t) for t in a["skip"]] if a.get("skip") is not None else None,
                           turns=turns, limit=int(a.get("limit") or EVENTS_LIMIT),
                           preview=PREVIEW if preview is None else (max(0, int(preview)) or None),
                           stored=bool(a.get("stored")), reads_after=reads_after,
                           cwd=str(a["cwd"]) if a.get("cwd") is not None else None,
                           calls=[str(x) for x in a["calls"]] if a.get("calls") is not None else None)
    return page.to_dict()


def events(c: Any, a: dict) -> dict:
    """A page of the agent's events (AgentAPI's `events`): its EventPage, as JSON."""
    channel = _channel(a)
    return _events_page(c, a, channel, group_of(c, a), int(a.get("after") or 0),
                        int(a["turns"]) if a.get("turns") is not None else None,
                        int(a["reads_after"]) if a.get("reads_after") is not None else None,
                        int(a["before"]) if a.get("before") is not None else None)


def watch_events(c: Any, a: dict) -> Streamed:
    """The agent's events as they are stored (module doc): items {page} -- the pages from `after` (or its latest
    `turns`) to the newest at once, the first even when empty; then, each time the hub wakes the stream for the agent
    (and every KEEPALIVE, a ring lost), the pages read on from the last one's `next` (and `reads_next`) that bring
    events or reads, or whose withdrawn events changed. A page `remade` (its database made again) is sent, then the
    agent's events read again from the start."""
    channel, group = _channel(a), group_of(c, a)
    hub = getattr(c.host, "hub", None)
    every = _keepalive() if hub is not None else LOOK_EVERY
    held: list = []

    def items():
        watch = hub.watch(group, channel) if hub is not None else None
        if watch is not None:
            held.append(watch)
        after = int(a.get("after") or 0)
        turns = int(a["turns"]) if a.get("turns") is not None else None
        reads_after = int(a["reads_after"]) if a.get("reads_after") is not None else None
        withdrawn: Optional[list] = None
        first = True
        try:
            while not c.cancelled():
                if not first:
                    if watch is not None:
                        woken = watch.wake.wait(every)
                        if c.cancelled():
                            return
                        if woken:
                            time.sleep(_coalesce())  # the rest of a burst (a call stores many events)
                        watch.take()
                    elif c.incoming is None or c.incoming.cancelled.wait(every):
                        return
                while True:                          # to the newest, a page at a time
                    page = _events_page(c, a, channel, group, after, turns, reads_after)
                    turns = None
                    if first or page["remade"] or page["events"] or page["reads"] or page["withdrawn"] != withdrawn:
                        yield {"page": page}
                    first = False
                    withdrawn = page["withdrawn"]
                    if page["remade"]:               # its database made again: from the start
                        after, reads_after = 0, (-1 if reads_after is not None else None)
                        continue
                    after = page["next"]
                    if reads_after is not None:
                        reads_after = page["reads_next"]
                    if not (page["more"] or page["reads_more"]) or c.cancelled():
                        break
        finally:
            if watch is not None:
                hub.drop(watch)
    return Streamed(items(), cancel=lambda: [w.wake.set() for w in held])


def event_body(c: Any, a: dict) -> dict:
    """One body of an event, whole (AgentAPI's `event_body`): {value}."""
    return {"value": c.agents.event_body(_channel(a), int(a["row"]), list(a["path"]), group=group_of(c, a))}


def now_of(c: Any, group: str, channel: str, woken: bool = False) -> Optional[dict]:
    """What is the agent's own now (agents.now's): its record in the host's home read -- the one home.watch carries to
    the Sidebar (`listed`) -- as an AgentNow, JSON; a host with no home of its own, or a home not read now, AgentAPI's
    agent_now. None: the home lists no such agent."""
    if getattr(c.host, "home_view", None) is not None:
        got = dict(listed(c, group, channel, woken))
        if "actor" in got:
            return record_now(group, got["actor"]) if got["actor"] is not None else None
    try:
        return c.agents.agent_now(channel, group=group).to_dict()
    except NotFound:
        return None


#: The state's own code of a status in the page's words, for a record from before records carried it (`record_now`).
_CODES = {"running": "running", "background": "background", "asking": "asking", "idle": "idle", "error": "error",
          "closed": "closed"}


def record_now(group: str, record: Dict[str, Any]) -> Dict[str, Any]:
    """An agent's record as the home lists it (AgentAPI's AgentRecord: its `status` and the rest, its `state` -- the
    state's own words -- and its `session`, the runtime's row) as agents.now answers it: AgentAPI's AgentNow's fields."""
    state: Dict[str, Any] = record.get("state") or {}
    s: Dict[str, Any] = record.get("session") or {}
    status = str(record.get("status") or "idle")
    return {"agent": str(record["channel"]), "group": group, "status": status,
            "code": str(state.get("code") or _CODES.get(status, "idle")),
            "turn_over": bool(record.get("turn_over", True)), "running": bool(record.get("running")),
            "stopped": record.get("stopped"), "cut_off": state.get("cut_off"), "cut": state.get("cut"),
            "stop": state.get("stop"), "failing": record.get("failing"), "asking": record.get("asking"),
            "background": list(record.get("background") or []), "taken_back": record.get("taken_back"),
            "queued": [str(q) for q in s.get("queued") or []], "sent": list(s.get("sent") or []),
            "ended": float(s.get("ended") or 0.0),
            "terminal": {"open": bool(s.get("terminal")), "shown": s.get("shown"), "box": s.get("box"),
                         "stopped_at": s.get("stopped_at"), "typed": s.get("typed")},
            "harness": record.get("harness") or None, "esc_takes_back": bool(state.get("takes_back")),
            "queue_ends_with_process": bool(state.get("queue_ends"))}


def now(c: Any, a: dict) -> Streamed:
    """What is the agent's own now and not an event (module doc): items {now} at once, and each time it changes -- the
    home changed, or time alone changed it (looked at every KEEPALIVE)."""
    channel, group = _channel(a), group_of(c, a)
    hub = getattr(c.host, "hub", None)
    every = _keepalive() if hub is not None else LOOK_EVERY
    held: list = []

    def items():
        sent: Optional[str] = None
        watch = hub.watch(group, channel) if hub is not None else None
        if watch is not None:
            held.append(watch)
        try:
            while not c.cancelled():
                if watch is not None:
                    woken = watch.wake.wait(every)
                    if c.cancelled():
                        return
                    if woken and sent is not None:
                        time.sleep(_coalesce())
                    home, changed, _ = watch.take()
                    if woken and not (home or changed):
                        continue
                else:
                    woken = False
                value = now_of(c, group, channel, woken)
                sig = agent_pane.signature(value)
                if sig != sent:
                    sent = sig
                    yield {"now": value}
                if watch is None and (c.incoming is None or c.incoming.cancelled.wait(every)):
                    return
        finally:
            if watch is not None:
                hub.drop(watch)
    return Streamed(items(), cancel=lambda: [w.wake.set() for w in held])


CALLS: Dict[str, Callable[[Any, dict], Any]] = {
    "agents.view": view,
    "agents.detail": lambda c, a: c.agents.detail(_channel(a), group=group_of(c, a)),
    "agents.upload": upload,
    "agents.terminal": terminal,
    "agents.type": type_,
    "agents.resize": resize,
    "agents.events": events,
    "agents.watch_events": watch_events,
    "agents.event_body": event_body,
    "agents.now": now,
    "agents.image": image,
    "agents.history": lambda c, a: c.agents.agent_history(_channel(a), int(a["first"]), a.get("last"),
                                                          group=group_of(c, a)),
    "agents.context": lambda c, a: c.agents.read(int(a["read"]), group=group_of(c, a)),
    "agents.rename": rename,
    "agents.close": lambda c, a: (c.agents.stop(_channel(a)), None)[1],
    "agents.reopen": reopen,
    "agents.discard": lambda c, a: (c.agents.discard(_channel(a)), None)[1],
    "agents.group_events": lambda c, a: c.agents.group_events(
        group_of(c, a), agent=a.get("channel"), after=int(a.get("after") or 0),
        limit=_number(a, "limit", 5000), preview=_number(a, "preview", 300)),
    "agents.tasks": lambda c, a: c.agents.tasks(group_of(c, a), agent=a.get("channel")),
    "agents.find": lambda c, a: c.agents.find(group_of(c, a), str(a["q"]), agent=a.get("channel"),
                                              around=_number(a, "around", 90), limit=_number(a, "limit", 2000)),
    "agents.picked_events": lambda c, a: c.agents.picked_events(group_of(c, a), list(a["rows"])),
    "agents.stored_events": lambda c, a: {"events": c.agents.stored_events(group_of(c, a), list(a["rows"]))},
    "agents.event_parts": lambda c, a: c.agents.event_parts(int(a["row"]), group=group_of(c, a)),
    "history.build": lambda c, a: c.agents.build(_channel(a), group=group_of(c, a)),
    "history.complete": complete,
    "history.job": job,
    "history.stop": lambda c, a: (c.agents.stop_job(str(a["job"])), None)[1],
    "history.save": save,
}
