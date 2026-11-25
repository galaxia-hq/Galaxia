"""The `galaxia` object, defined once (DESIGN.md, "Apps"): every call an app makes of Galaxia, every handler Galaxia
calls of an app, and what each takes and answers. The app library carries them over the app's stdin and stdout
(protocol.py); the panel kit over postMessage. Both use these names; the dashboard checks each call's capability, the
same whichever way it came. Standard library only: an app installs this package and nothing of the dashboard.

    PROTOCOL            (major, minor): within a major only additions -- a call, an optional parameter, a handler,
                        a key of an answer -- each minor recorded as it was released (tests/galaxia_schema/<it>.json)
    CALLS               {name: Call}: what an app asks of Galaxia, "<part>.<what>"
    HANDLERS            {name: Handler}: what Galaxia asks of an app, which it registers on the object
    schema()            all of it as JSON Schema, for generated clients and the per-version schema test

A call's `where`:

    both       the backend (`galaxia.at(instance)`) and the panel (bound to its instance)
    backend    only the backend: what needs no screen and is the app's own (its folder, its panels, the desktop link)
    panel      only the panel: what acts on the page in front of the user (`galaxia.ui`)

Parameters are JSON types: "string", "integer", "number", "boolean", "object", "array", "any", and "bytes" (carried
raw after the message, never as base64); a name ending in "?" is optional. An instance is implied: the backend's
`at(instance)` and the panel's binding add it. `stream`: answered by a stream of items, until either side ends it.
"""

from dataclasses import asdict, dataclass, field
from typing import Dict, Optional, Tuple

PROTOCOL: Tuple[int, int] = (1, 3)
#: What each minor added, for an app that needs it to say so (its manifest's `galaxia`).
ADDED = {
    (1, 1): "ui.request_focus; a request's answer may be a file the dashboard serves (`file`: Response.file_at)",
    (1, 2): "ui.native_stills, ui.native_drawn: a native page's still picture, drawn by its panel while it is covered; "
            "agents.harnesses; agents.list's agents with their hue, said, last and harness; "
            "ui.actors; agents.send to \"gatherer\": the group's coordinator agent, started if it has none; "
            "events.subscribe's channel; data.home; settings.get and the settings_changed handler (the app's own "
            "[[settings]]); the panel_opened and panel_closed handlers, and the panel a request (`panel`) or a tool "
            "call (its caller's `panel`) came from; the error kind \"busy\" (a refusal that may pass later: an "
            "agent's terminal busy); a request answered with frames (Response.stream: each {head, data}); the "
            "capability `context`, which events.insert of a context type (context_stream, environment_update) needs",
    # (1.3 is made of blocks, each a piece of work's own: merged as they land)
    (1, 3): "panel modes: ui.mode, a panel minimized as an actor's pane is, told \"whole\" or \"compact\"; "
            "ui.compact_height, the height its own small form needs (the manifest's [panel] compact); ui.set_mode, "
            "whole or minimized asked for, as the panel's button would; ui.popup, a second frame of the app placed "
            "outside the panel (the manifest's [panel] popups), talking to the panel over a port of their own",
}

BOTH, BACKEND, PANEL = "both", "backend", "panel"
#: The media type of a request's answer that is a stream of frames (1.2: galaxia_app's Response.stream, the panel kit's
#: galaxia.stream): each frame a head (JSON) and data (bytes, or none), framed as frames.py says.
FRAMES = "application/vnd.galaxia.frames"
WHERE = (BOTH, BACKEND, PANEL)
TYPES = ("string", "integer", "number", "boolean", "object", "array", "any", "bytes", "null")


@dataclass(frozen=True)
class Call:
    name: str                                   # "<part>.<what>": agents.send
    where: str                                  # BOTH | BACKEND | PANEL
    params: Dict[str, str] = field(default_factory=dict)    # name ("?" optional) -> type
    returns: str = "null"
    capability: Optional[str] = None            # the manifest's [capabilities] key it needs, if any
    stream: bool = False                        # answered by a stream of items
    doc: str = ""


@dataclass(frozen=True)
class Handler:
    name: str                                   # what the app registers: tools.handle("add", fn) -> "tool"
    params: Dict[str, str] = field(default_factory=dict)
    returns: str = "null"
    where: str = BACKEND                        # who answers it: the backend, the panel (a panel's own tools), or
                                                # both (each is told: settings_changed)
    stream: bool = False
    doc: str = ""


def _calls(*calls: Call) -> Dict[str, Call]:
    return {c.name: c for c in calls}


CALLS: Dict[str, Call] = _calls(
    # -- agents: those attached to the instance; all=True: every actor of its group (capability `actors`)
    Call("agents.attached", BOTH, returns="array", doc="the channels of the agents attached to the instance"),
    Call("agents.list", BOTH, {"all?": "boolean"}, "array",
         doc="the agents, as the dashboard lists them: {channel, name, avatar, folder, status} -- and (1.2) hue (its "
             "avatar's), said (the first line of its latest message from the user), last (when it last did "
             "something), harness, role (\"coordinator\" for a group's coordinator agent); all: the group's"),
    Call("agents.harnesses", BOTH, returns="array",
         doc="the harnesses an agent can be started on here (agents.start's `harness`), the default first: "
             "[{name, label}]. 1.2"),
    Call("agents.attach", BOTH, {"channel": "string"}, doc="an agent attached to the instance"),
    Call("agents.detach", BOTH, {"channel": "string"}),
    Call("agents.state", BOTH, {"channel": "string"}, "object",
         doc="{status, turn_over, asking, failing, stopped, name}: what it is doing"),
    Call("agents.states", BOTH, {"all?": "boolean"}, "object", stream=True,
         doc="each agent's state as it changes: items {channel, state}"),
    Call("agents.send", BOTH, {"channel": "string", "text": "string"}, "object", "message_agents",
         doc="a message to it, as the user, as Chat sends one -> {channel}; an agent not attached: capability "
             "message_actors -- \"gatherer\" its group's coordinator agent, started if it has none (1.2)"),
    Call("agents.answer", BOTH, {"channel": "string", "call": "string", "choice": "object"}, capability="message_agents",
         doc="what it asks answered, as the user"),
    Call("agents.interrupt", BOTH, {"channel": "string"}, capability="message_agents", doc="its turn stopped (Esc)"),
    Call("agents.transcript", BOTH, {"channel": "string", "after?": "integer"}, "object", "transcript",
         doc="what it said and did after a row: {items: [{row_id, type, parts}]}"),
    Call("agents.start", BOTH, {"text": "string", "name?": "string", "harness?": "string", "model?": "string",
                                "folder?": "string", "attach?": "boolean"}, "string", "message_agents",
         doc="a new agent of the group, its first message `text` as the user -> its channel; attached unless "
             "attach=False (capability message_actors)"),
    # -- events: the group's log
    Call("events.read", BOTH, {"types": "array", "after?": "integer", "channel?": "string", "limit?": "integer"},
         "array", doc="its own types, the context types, and those its capability `reads` names; oldest first"),
    Call("events.subscribe", BOTH, {"types": "array", "after?": "integer", "channel?": "string"}, "object",
         stream=True, doc="each as it is stored; channel (1.2): those in that agent's channel alone"),
    Call("events.insert", BOTH, {"events": "array", "channel?": "string"},
         doc="its own types, or context_stream / environment_update for an agent to see (channel: that agent) -- the "
             "context types need capability `context` (1.2)"),
    # -- tools: its own, called as the user
    Call("tools.call", BOTH, {"tool": "string", "args": "object"}, "object"),
    # -- notices: notifications to the user
    Call("notices.send", BOTH, {"title": "string", "text?": "string", "key?": "string", "show?": "array",
                                "where?": "object"}, "string", "notify", doc="-> its id"),
    Call("notices.clear", BOTH, {"which": "string"}, capability="notify", doc="by id, or every one of a key"),
    # -- docs: the files shared live (Files, LaTeX, DocWriter)
    Call("docs.listing", BOTH, {"dir": "string", "root": "string", "since?": "number"}, "object", "docs"),
    Call("docs.about", BOTH, {"path": "string", "root": "string"}, "object", "docs"),
    Call("docs.create", BOTH, {"path": "string", "root": "string", "folder?": "boolean"}, "object", "docs"),
    Call("docs.files", BOTH, {"dir": "string", "root": "string"}, "object", "docs"),
    Call("docs.open", BOTH, {"path": "string", "root": "string", "client": "integer", "hold?": "string"}, "object",
         "docs", stream=True, doc="the open file's stream: init, update, aware, left, state, failed (Yjs updates as bytes)"),
    Call("docs.edit", BOTH, {"path": "string", "root": "string", "update": "bytes"}, "object", "docs"),
    Call("docs.aware", BOTH, {"path": "string", "root": "string", "update": "bytes"}, capability="docs"),
    Call("docs.hold", BOTH, {"path": "string", "root": "string", "how": "string"}, "object", "docs"),
    Call("docs.state", BOTH, {"path": "string", "root": "string"}, "object", "docs"),
    Call("docs.view", BOTH, {"path": "string", "root": "string", "channel?": "string"}, "string", "docs"),
    Call("docs.put", BOTH, {"path": "string", "root": "string", "seen": "string", "wanted": "string", "by": "object",
                            "how": "string"}, "object", "docs"),
    Call("docs.save", BOTH, {"path": "string", "root": "string"}, "object", "docs"),
    Call("docs.settle", BOTH, {"path": "string", "root": "string", "conflict": "string", "take": "string",
                               "text?": "string", "theirs?": "string", "mine?": "string"}, "object", "docs"),
    Call("docs.clear_zone", BOTH, {"path": "string", "root": "string"}, "object", "docs"),
    # Agent branches (an actor in a git worktree of its own, merged into the project's files) were removed: these three
    # stay, as a 1.x keeps every call, and go at the next major -- docs.branches answers [], approve and decide refuse
    # (no actor works on a branch). Their `doc` stays the recorded 1.2's, which the current version must equal
    # (tests/test_galaxia_versions.py): to be said there with the next minor's record.
    Call("docs.branches", BOTH, {"root": "string"}, "array", "docs"),
    Call("docs.approve", BOTH, {"session": "string", "on": "boolean"}, capability="docs"),
    Call("docs.decide", BOTH, {"session": "string", "path": "string", "take": "string"}, capability="docs"),
    Call("docs.changes", BOTH, {"channel": "string", "path": "string", "since": "number", "cwd?": "string"}, "object",
         "docs"),
    Call("docs.writers", BOTH, {"dirs": "array", "since": "number"}, "object", "docs"),
    # -- the backend's own
    Call("panels.tell", BACKEND, {"message": "object"}, doc="to every open panel of the instance (its ui.on_message)"),
    Call("panels.count", BACKEND, returns="integer", doc="how many panels of the instance are open"),
    Call("instances.list", BACKEND, returns="array", doc="the app's open instances, in every group"),
    Call("data.folder", BACKEND, returns="string", doc="its own folder: <home>/galaxia/apps/<name>/data"),
    Call("data.home", BACKEND, returns="string",
         doc="the home the dashboard runs on: its folder (a home copied elsewhere is another). 1.2"),
    # -- settings: the app's own, as its manifest declares them ([[settings]]) and the user sets them (Apps page)
    Call("settings.get", BOTH, returns="object",
         doc="{name: value} of each of its manifest's [[settings]]: the user's, else its default. 1.2"),
    # -- the panel's: the page in front of the user
    Call("ui.selection", PANEL, returns="object", stream=True, doc="the agent in focus, as it changes"),
    Call("ui.actors", PANEL, returns="object", capability="actors", stream=True,
         doc="the group's actors as the dashboard's list shows them, as they change: {agents: [{channel, name, avatar, "
             "status: [kind, words], harness, cwd, role, saved, asking, asked_of, ...}], harnesses: [{name, label}] "
             "(those a new actor can start on), start_cwd (where one starts), home_dir, cwd}. 1.2"),
    Call("ui.theme", PANEL, returns="object", stream=True, doc="{mode, vars}, as it changes"),
    Call("ui.focus", PANEL, {"channel": "string"}, doc="an attached agent's message box focused"),
    Call("ui.show", PANEL, {"channel": "string"}, capability="message_actors", doc="an actor's Chat shown"),
    Call("ui.on_message", PANEL, returns="object", stream=True, doc="what the backend's panels.tell sends"),
    Call("ui.intent", PANEL, {"kind": "string", "data?": "object"}, doc="something asked of whichever app handles it"),
    Call("ui.link", PANEL, {"href": "string"}, doc="any app's link opened"),
    Call("ui.native_place", PANEL, {"place": "object"}, capability="native_view",
         doc="a native page kept over the panel, in the desktop app: {target, x, y, w, h, covered} in the panel's "
             "own coordinates, `covered` while something of the panel's is over it; null: none. Refused outside the "
             "desktop app"),
    Call("ui.native_release", PANEL, capability="native_view"),
    Call("ui.native_stills", PANEL, returns="object", capability="native_view", stream=True,
         doc="the still picture of the native page the panel placed, while something covers it, as the desktop app "
             "sends it: items {target, url} (url null: none, the page shown again). The panel draws it where the "
             "page is, under what covers it, then ui.native_drawn. 1.2"),
    Call("ui.native_drawn", PANEL, {"target": "string"}, capability="native_view",
         doc="the still picture of native page `target` drawn in the panel: the desktop app hides the page. 1.2"),
    Call("ui.spelling_check", PANEL, {"word": "string"}, "object"),
    Call("ui.spelling_learn", PANEL, {"word": "string"}),
    Call("ui.close", PANEL, doc="the panel closed"),
    Call("ui.request_focus", PANEL,
         doc="the keyboard asked for: the page focuses the panel's frame (a frame's script can't take focus from the "
             "page in every browser: Firefox's). 1.1"),
    # -- 1.3, panel modes: a panel minimized by the layout's rules, as an actor's pane is (its button, the bar above or
    #    below it dragged past its least, panels side by side together, never with nothing whole left above or below);
    #    and a popup, a second frame of the app's own the page places outside the panel
    Call("ui.mode", PANEL, returns="string", stream=True,
         doc="the panel's mode as it changes, what is now first: \"whole\", or \"compact\" -- minimized: its own small "
             "form shown, as tall as ui.compact_height asked (an app whose manifest's [panel] says compact), else its "
             "frame kept as it is but out of sight, the page's one-line bar in its place. 1.3"),
    Call("ui.compact_height", PANEL, {"px": "number"}, "number",
         doc="the height, in CSS pixels, the panel's small form needs, as its content changes -> the height it is "
             "given: clamped by the page (28 to 240). 1.3"),
    Call("ui.set_mode", PANEL, {"mode": "string"}, "string",
         doc="the panel whole (\"whole\") or minimized (\"compact\"), as its button would make it: with the panels "
             "beside it, where the layout lets it be (something whole left above or below) -> the mode it has now. 1.3"),
    Call("ui.popup", PANEL, {"name": "string", "anchor?": "object", "place?": "string", "width?": "any",
                             "height?": "any", "close?": "string"}, "object", stream=True,
         doc="popup `name` (one of the manifest's [panel] popups): the app's own page in a second frame, which the page "
             "places outside the panel -- \"below\" (the default) or \"above\" `anchor` ({x, y, w, h}, in the panel's "
             "own coordinates; the whole panel when none), on the other side where that has more room -- `width` and "
             "`height` each a number or [least, most] (its height within them as tall as its page is), and closes on Esc, "
             "on a press away from it and its anchor, or (close \"hover\") once the pointer has left both a moment. "
             "Items: {event: \"placed\", side, w, h}, as it is placed; it ends as the popup closes ({event: \"closed\", "
             "why: \"esc\" | \"away\" | \"hover\" | \"closed\" | \"gone\"} last), and closing the stream closes it. "
             "The panel's kit gives a handle of it (galaxia.d.ts's GalaxiaPopup): a MessagePort of the two frames' own, "
             "which the page hands both and carries nothing over. 1.3"),
)

HANDLERS: Dict[str, Handler] = {h.name: h for h in (
    Handler("open", {"instance": "object", "args": "object"}, "object", doc="a new instance: its title and data set"),
    Handler("close", {"instance": "object"}),
    Handler("sleep", {"instance": "object"}, doc="its task closed: kept, nothing run for it"),
    Handler("folded", {"instance": "object", "was": "string", "title": "string"},
            doc="group `was` merged into the instance's"),
    Handler("tool", {"instance": "object", "tool": "string", "args": "object", "caller": "object"}, "object",
            doc="an agent's call of one of its tools: {content, isError}; where=panel for those its panel answers. "
                "caller: {channel, gatherer, harness, folder} -- and (1.2) panel, the panel the user called it from"),
    Handler("panel_tool", {"tool": "string", "args": "object", "caller": "object"}, "object", where=PANEL),
    Handler("request", {"instance?": "object", "method": "string", "path": "string", "query": "object",
                        "body": "bytes", "panel?": "string"}, "object", stream=False,
            doc="its panel's /api/<path>: {status, headers, body (bytes)}, or a stream (a screen's frames), or (1.1) "
                "{status, headers, file: {path, type, name, download, root?}}: a file on disk the dashboard serves, "
                "ranges and all, if it is under the folders the app may serve (capabilities.served_file); (1.2) a "
                "stream of frames, its head's Content-Type FRAMES and each item {head, data (bytes or null)}, which "
                "the dashboard frames for the panel (galaxia.stream). panel (1.2): the panel that asked, its id as "
                "panel_opened gave it"),
    Handler("attached", {"instance": "object", "channel": "string"}, doc="an agent attached: tell it what it needs"),
    Handler("detached", {"instance": "object", "channel": "string"}),
    Handler("guard", {"instance": "object", "path": "string", "caller": "object"}, "string",
            doc="an agent about to edit `path` with its own tools: why not (capability edit_guard), or null"),
    Handler("scheduled", {"schedule": "string", "due": "number"}, "number", doc="seconds until a retry, or null"),
    Handler("takes_over", {"instance": "object"}, "integer", doc="an instance of an app it `replaces`: how much"),
    Handler("native", {}, "null", stream=True,
            doc="the desktop app's link (capability native_view): CDP messages both ways, until it ends"),
    Handler("panel_opened", {"instance": "object", "panel": "string"},
            doc="a panel of the instance connected (its connection to the dashboard open): its id, which its requests "
                "and its tool calls carry. 1.2"),
    Handler("panel_closed", {"instance": "object", "panel": "string"},
            doc="that panel gone: closed, reloaded, its page left, the dashboard's page gone. 1.2"),
    Handler("settings_changed", {"settings": "object"}, where=BOTH,
            doc="the user changed the app's settings on the Apps page: all of them now, as settings.get answers; "
                "told to its backend and to each of its open panels. 1.2"),
    Handler("notice_opened", {"where": "object", "id": "string"}, where=PANEL),
    Handler("intent", {"kind": "string", "data": "object"}, where=PANEL),
    Handler("link", {"form": "string", "values": "object", "part?": "string"}, where=PANEL),
)}


def check() -> None:
    """Every call and handler well formed: a known `where` and types, a name of two parts for a call. ValueError."""
    for c in CALLS.values():
        part, _, what = c.name.partition(".")
        if not part or not what or c.where not in WHERE:
            raise ValueError(f"call {c.name!r}: a name '<part>.<what>' and a where of {WHERE}")
    for name, kind in [(f"{x.name}.{p}", t) for x in (*CALLS.values(), *HANDLERS.values()) for p, t in x.params.items()]:
        if kind not in TYPES:
            raise ValueError(f"{name}: type {kind!r} is none of {TYPES}")


def _type(kind: str) -> dict:
    if kind == "any":
        return {}
    if kind == "bytes":
        return {"type": "string", "contentEncoding": "raw"}
    return {"type": kind}


def schema() -> dict:
    """The calls and handlers as JSON Schema: what generated clients and the per-version schema test read."""
    def params(given: Dict[str, str]) -> dict:
        names = {p.rstrip("?"): p for p in given}
        return {"type": "object", "properties": {n: _type(given[p]) for n, p in names.items()},
                "required": [n for n, p in names.items() if not p.endswith("?")], "additionalProperties": False}
    return {
        "protocol": "%d.%d" % PROTOCOL,
        "calls": {c.name: {"where": c.where, "params": params(c.params), "returns": _type(c.returns),
                           "capability": c.capability, "stream": c.stream, "doc": c.doc} for c in CALLS.values()},
        "handlers": {h.name: {"where": h.where, "params": params(h.params), "returns": _type(h.returns),
                              "stream": h.stream, "doc": h.doc} for h in HANDLERS.values()},
    }


check()
__all__ = ["PROTOCOL", "ADDED", "CALLS", "HANDLERS", "Call", "Handler", "schema", "BOTH", "BACKEND", "PANEL", "FRAMES",
           "asdict"]
