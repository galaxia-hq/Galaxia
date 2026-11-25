"""FileEdit: the backend of an app that edits a folder's files live (the package's doc) -- each text file shared with
every other page that has it open and with the file on disk, as Galaxia shares them (`galaxia.docs`, capability
`docs`), any other file shown. An app subclasses it, its manifest asking `docs` (and `edit_guard`, for the guard), its
tools those of FILE_TOOLS it names (`TOOLS`, each <app>_<tool>), and its events `<app>.mode` and `<app>.on_disk`; it
adds its own requests by overriding `request` (handing on what it does not take) and its own tools by registering
them in `start`, after FileEdit's. Its panel's requests (`requests.handle`), each answered as JSON ({error} with a
status, refused):

    edit/list, about, raw/<path>, files, choose, reveal, create     the folders, a file's kind (or that it is a
                                                                    folder) and bytes, Go to file's list, the system's
                                                                    dialogs, a new file
    edit/home                                                       the home folder (a path shown with ~)
    edit/opened                                                     a file the panel has open live, or closed: which
                                                                    instance has which file open (`pages`), by the
                                                                    panel's id (Request.panel); a panel gone, its files
                                                                    forgotten (panels.on_close)
    edit/update, save, settle, settle_all, zone/clear               a file open live: the panel's last keys as it goes
                                                                    (one request, which outlives it), saved; a change
                                                                    held settled -- its agent told
    edit/text, put                                                  a file open plain (PLAIN): its text and version, and
                                                                    saved -- refused (409) if it changed on disk since
    mode                                                            its mode: GET it, POST {mode}
    on_disk                                                         how it takes changes on disk: GET it, POST {on_disk}
    branches, branches/approve, branches/decide                     the actors on branches of the project shown
    files/changes                                                   an actor's changes to the file open

A file open live is the panel's own: it opens it over its own connection to Galaxia (`galaxia.docs.open`, its edits
and its cursor `docs.edit`, `docs.aware`), each panel an editor of the file of its own; and tells the backend
(`edit/opened`, its request naming the panel: Request.panel), which keeps which instance has which file open -- for its
agents' tools, the guard, and the mode -- until the panel closes it, or goes (panels.on_close: its files forgotten).

Each instance is on a folder (its own), started with an actor of its own, as the Browser and DocWriter are.

An app may edit its files PLAIN instead (its panel's `plain` part, panel/plain.js's: the Files app): a file read, edited
in the page alone, and saved whole -- no live document, no mode, no conflict zone; a save over a file changed on disk
since it was read is refused, for the reader to reload it or keep theirs (`edit/put`, `force`). Its agents then have
only <app>_open (TOOLS = ("open",)), and no guard (GUARD = False).

Its agents change files with its tools, not their own -- Claude Code's Edit and Write on a file open in one are
refused (`guard`, Galaxia's edit_guard), pointing at <app>_edit. A file no instance of the app has open is read and
written on disk, whatever the mode. One open in one is changed through the shared files, as its MODE says -- the
strictest of the app's instances that have it open:

    live        the change lands at once, in the agent's hue, and is written to the file; what meets the lines the
                user is editing (the conflict zone) is held for them, in a box (docs.put "live")
    review      each change a proposal, shown in place, the user accepting or rejecting it when they choose -- the
                file on disk as it was until they accept (docs.put "propose"); the agent does not wait for them: it
                carries on, reading the file with its proposals in, and is told what they chose when they do
    handsoff    refused: the user is editing it, the agent to ask them first

The mode is only of what its agents change through its tools. Whatever else changes the file on disk -- a shell
command, another harness's edit tool, a sync (Dropbox's, Overleaf's), a co-author -- is taken as the instance's ON_DISK
says, whatever the mode, the strictest of the pages with the file open counting (docs.open's and docs.hold's `hold`:
the backend tells its panels, which hold their files so):

    zone        merged in, but for the lines the user is editing (the conflict zone): held for them, in a box (the
                default)
    ask         each change asked about, not merged in: Reject puts the user's lines back on the file
    never       merged in, the conflict zone too; lines the user changed differently, and did not save, take the file's

The agent that made a change held is told what the user chose (a context_stream message, `_told_settled`); one attached to
an instance that has used its file tools, when its mode changes (another learns it from its tools' answers, or the
guard, when it next changes a file: a message to an agent that never started would list it as one with a
conversation).

    <app>.mode             {mode, by}: the instance's mode (live until one is set)
    <app>.on_disk          {on_disk, by}: how the instance takes the files' changes on disk (zone until one is set)

Standard library only, as galaxia_app is."""

import base64
import functools
import json
import os
import tempfile
import threading
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote

from ..app import App, Caller, Here, Instance, Request, Response, ToolResult
from ..errors import GalaxiaError, Invalid
from ..events import context_stream
from . import chooser

USER = ""                   # `by` of what the user did, in the panel
MODES = ("live", "review", "handsoff")      # strictest last
MODE_SAID = {"live": "Live", "review": "Review", "handsoff": "Hands off"}
ON_DISK = ("never", "zone", "ask")          # how changes on disk are taken (the shared files' holds), strictest last
READ_LINES = 2000                           # the most lines <app>_read gives at once
MAX_WRITE = 2_000_000                       # the largest file its tools write
TOLD_TEXT = 1500                            # the most characters of lines the user wrote in that an agent is told
RAW_HEADERS = {"cache-control": "no-cache", "x-content-type-options": "nosniff", "content-security-policy": "sandbox"}
FILE_TOOLS = ("read", "edit", "write", "open")
STATUS = {"refused": 403, "not_found": 404, "invalid": 400, "gone": 410}   # a call's refusal, as a request's status


class Refusal(Exception):
    """What a panel's request or an agent's tool is refused with: `str(error)` what it is told, `status` the request's
    HTTP status."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def status_of(exc: Exception) -> int:
    """A refusal's HTTP status: a Refusal's own, a GalaxiaError's by its kind."""
    if isinstance(exc, Refusal):
        return exc.status
    return STATUS.get(getattr(exc, "kind", ""), 502)


def body_of(raw: bytes) -> dict:
    """A request's JSON object (Refusal, anything else)."""
    try:
        got = json.loads(raw or b"{}")
    except ValueError:
        raise Refusal("a JSON object, please") from None
    if not isinstance(got, dict):
        raise Refusal("a JSON object, please")
    return got


def _b64(text) -> bytes:
    try:
        return base64.b64decode(str(text or ""), validate=True)
    except ValueError:
        raise Refusal("an update in base64, please") from None


def _opt(body: dict, key: str) -> Optional[str]:
    return body[key] if isinstance(body.get(key), str) else None


def resolve(path: str, root: str) -> str:
    """`path`, with its links followed, if it is under `root` (likewise): what the panel may read or save (as the
    shared files' own check)."""
    if not path or not root or not os.path.isabs(path) or not os.path.isabs(root):
        raise Refusal("an absolute path and the directory it is under, please")
    real, top = os.path.realpath(path), os.path.realpath(root)
    if os.path.commonpath([real, top]) != top:
        raise Refusal(f"{path} is not under {root}")
    return real


class FileEdit(App):
    #: What its agents are told it is: "the user's <CALLED>" (a subclass names itself: "Files app", "LaTeX editor").
    CALLED = "editor"
    #: The file tools its manifest names (each <app>_<tool>): all of FILE_TOOLS, or ("open",) for an app editing plain.
    TOOLS: Tuple[str, ...] = FILE_TOOLS
    #: Whether its agents' own edit tools are refused on a file it has open (its manifest asking `edit_guard`).
    GUARD = True

    @property
    def name(self) -> str:
        """The app's name (its manifest's): its tools <name>_<tool>, its events <name>.mode, <name>.on_disk."""
        return self.galaxia.app if self.galaxia is not None else "fileedit"

    def tool(self, t: str) -> str:
        return f"{self.name}_{t}"

    def start(self, galaxia) -> None:
        super().start(galaxia)
        self.lock = threading.Lock()
        self.modes: Dict[str, str] = {}                          # instance id -> its mode, as its events say
        self.on_disks: Dict[str, str] = {}                       # instance id -> how it takes changes on disk, likewise
        self.used: set = set()                                   # the agents that used its file tools (channels)
        self.pages: Dict[str, Dict[str, Tuple[str, str]]] = {}   # a file open (real path) -> {page: (instance id, root)}
        galaxia.instances.on_open(self.opened)
        galaxia.instances.on_close(self.closed)
        galaxia.panels.on_close(self.panel_closed)
        for t in self.TOOLS:
            galaxia.tools.handle(t, functools.partial(self._call, t))
        galaxia.requests.handle(self._request)
        if self.GUARD:
            galaxia.edits.guard(self.guard)

    # -- its instances

    def opened(self, here: Here, args: dict) -> dict:
        """An instance on a folder: the one it shows first (its title, the folder's name)."""
        folder = here.instance.folder or ""
        if not os.path.isdir(folder):
            raise Invalid(f"no directory {folder or '(none)'}: the {self.CALLED} shows a folder")
        return {"title": os.path.basename(folder.rstrip("/")) or folder}

    def closed(self, here: Here) -> None:
        """An instance closed: the files its pages had open, forgotten."""
        iid = here.instance.id
        with self.lock:
            for real in list(self.pages):
                got = {p: v for p, v in self.pages[real].items() if v[0] != iid}
                if got:
                    self.pages[real] = got
                else:
                    del self.pages[real]
            self.modes.pop(iid, None)
            self.on_disks.pop(iid, None)

    def panel_closed(self, here: Here, panel: str) -> None:
        """A panel gone (closed, reloaded, its page left): the files it had open, forgotten."""
        with self.lock:
            for real in list(self.pages):
                self.pages[real].pop(panel, None)
                if not self.pages[real]:
                    del self.pages[real]

    def mine(self, gatherer: str) -> List[Instance]:
        """The gatherer's instances of this app open."""
        return [Instance.from_dict(i) for i in self.galaxia.instances.list() if i.get("gatherer") == gatherer]

    # -- its panel's requests

    def _request(self, here: Optional[Here], req: Request) -> Response:
        try:
            return self.request(here, req)
        except chooser.Busy as exc:
            return Response.json({"error": str(exc)}, 409)
        except chooser.ChooseError as exc:
            return Response.json({"error": str(exc)}, 400)
        except (Refusal, GalaxiaError) as exc:
            if req.path == "edit/list":             # a folder that cannot be listed can still be left by the dialog
                return Response.json({"error": str(exc), "choose": chooser.name() if req.query.get("_here") == "1"
                                      else None}, status_of(exc))
            return Response.json({"error": str(exc)}, status_of(exc))

    def request(self, here: Optional[Here], req: Request) -> Response:
        """Its panel's request (module doc); a subclass takes its own first, handing on the rest. Refusal or a
        GalaxiaError: answered {error} with a status."""
        path, method, q = req.path, req.method, req.query
        is_here = q.get("_here") == "1"
        if path == "edit/home":                     # the home folder: a path shown with ~ (it is the host's machine's)
            return Response.json({"home": os.path.expanduser("~")})
        if path == "edit/choose" and method == "POST":
            if not is_here:
                raise chooser.ChooseError("The dialog would open on the dashboard's machine, not this one")
            b = body_of(req.body)
            return Response.json({"path": chooser.choose(str(b.get("what") or ""), str(b.get("start") or ""))})
        if here is None:
            raise Refusal("which one? (its gatherer and instance)", 404)
        if path.startswith("edit/raw/"):
            return self._raw(here, "/" + unquote(path[len("edit/raw/"):]).lstrip("/"), q)
        if path == "mode":
            if method == "POST":
                self.set_mode(here, str(body_of(req.body).get("mode") or ""))
            return Response.json({"mode": self.mode(here), "modes": list(MODES)})
        if path == "on_disk":
            if method == "POST":
                self.set_on_disk(here, str(body_of(req.body).get("on_disk") or ""))
            return Response.json({"on_disk": self.on_disk(here), "choices": list(ON_DISK)})
        if path in ("edit/settle", "edit/settle_all") and method == "POST":
            return Response.json(self._settle(here, path, body_of(req.body)))
        if path == "edit/opened" and method == "POST":  # a file the panel has open live, or closed (`open` false)
            return Response.json(self._opened(here, body_of(req.body), req.panel))
        if method == "GET":
            return Response.json(self._get(here, path, q, is_here))
        if method == "POST":
            return Response.json(self._post(here, path, body_of(req.body), is_here))
        raise Refusal(f"{path}: no such request", 404)

    def _get(self, here: Here, path: str, q: Dict[str, str], is_here: bool) -> Any:
        docs = here.docs
        if path == "edit/list":
            try:
                since = float(q["since"]) if q.get("since") else None
            except ValueError:
                raise Refusal("since: seconds, please") from None
            got = docs.listing(q.get("dir", ""), q.get("root", ""), since)
            return {**got, "choose": chooser.name() if is_here else None}
        if path == "edit/text":                     # a file open plain: its text and version (`have`: unchanged, no text)
            real = resolve(q.get("path", ""), q.get("root", ""))
            got = _version(real)
            if got is None:
                return {"version": None, "missing": True}
            if q.get("have") == got:
                return {"version": got, "same": True}
            return {"version": got, "text": _read_file(real)}
        if path == "edit/about":                    # a folder: said so, for the panel to show it in the tree
            real = resolve(q.get("path", ""), q.get("root", ""))
            if os.path.isdir(real):
                return {"path": q.get("path", ""), "real": real, "kind": "folder"}
            return {**docs.about(q.get("path", ""), q.get("root", "")), "reveal": chooser.shower() if is_here else None}
        if path == "edit/files":
            return docs.files(q.get("dir", ""), q.get("root", ""))
        if path == "branches":
            return docs.branches(q.get("root", ""))
        if path == "files/changes":
            try:
                since = float(q.get("since") or 0)
            except ValueError:
                raise Refusal("since: seconds, please") from None
            return docs.changes(q.get("channel", ""), q.get("path", ""), since, cwd=q.get("cwd", "") or None)
        raise Refusal(f"{path}: no such request", 404)

    def _post(self, here: Here, path: str, b: dict, is_here: bool) -> Any:
        docs = here.docs
        p, root = str(b.get("path") or ""), str(b.get("root") or "")
        if path == "edit/update":                   # the panel's last keys as it goes, and (`save`) saved: one request
            state = docs.edit(p, root, _b64(b.get("update")))
            return docs.save(p, root) if b.get("save") else state
        if path == "edit/save":
            return docs.save(p, root)
        if path == "edit/put":                      # a file open plain, saved whole: not over a change made since
            return _put(resolve(p, root), b)
        if path == "edit/zone/clear":
            return docs.clear_zone(p, root)
        if path == "edit/create":
            return docs.create(p, root, folder=bool(b.get("dir")))
        if path == "edit/reveal":
            if not is_here:
                raise chooser.ChooseError("It would open on the dashboard's machine, not this one")
            chooser.reveal(resolve(p, root))
            return {}
        if path == "branches/approve":
            docs.approve(str(b.get("session_id") or ""), bool(b.get("approve")))
            return {}
        if path == "branches/decide":
            docs.decide(str(b.get("session_id") or ""), p, str(b.get("take") or ""))
            return {}
        raise Refusal(f"{path}: no such request", 404)

    def _raw(self, here: Here, path: str, q: Dict[str, str]) -> Response:
        """The bytes of the file, as the shared files' `about` says to serve them -- by its path, so what it names
        beside it (a page's images) is found beside it: inline (an image, a PDF for pdf.js, a video, in ranges), or
        (download) to be saved; served by Galaxia from disk. Sandboxed: a page or an SVG opened here runs nothing that
        reaches the dashboard or the panel."""
        root = q.get("root") or "/"
        got = here.docs.about(path, root)
        return Response.file_at(got["real"], got["type"], got["name"], bool(q.get("download")), RAW_HEADERS, root=root)

    def _opened(self, here: Here, b: dict, panel: Optional[str] = None) -> dict:
        """The panel has the file open live, or (`open` false) no longer: kept, for its agents' tools, the guard and the
        mode (`pages`) -- by the panel its request came from (`panel`: Request.panel), else the id its body gives it
        (`page`: a panel whose connection was not open as it asked, or a test's)."""
        page = str(panel or b.get("page") or "")
        if not page:
            raise Refusal("which page? (its own id)")
        root = str(b.get("root") or "")
        real = resolve(str(b.get("path") or ""), root)
        with self.lock:
            if b.get("open", True):
                self.pages.setdefault(real, {})[page] = (here.instance.id, root)
            else:
                got = self.pages.get(real, {})
                got.pop(page, None)
                if not got:
                    self.pages.pop(real, None)
        return {"on_disk": self.on_disk(here)}

    # -- its mode

    def mode(self, here: Here) -> str:
        """The instance's mode, as its events say (live until one is set)."""
        iid = here.instance.id
        with self.lock:
            if iid in self.modes:
                return self.modes[iid]
        got = here.events.read([f"{self.name}.mode"], limit=5000)
        mode = next((e["payload"].get("mode") for e in reversed(got) if (e["payload"] or {}).get("mode") in MODES),
                    "live")
        with self.lock:                             # (one set meanwhile, while its events were read: that one)
            return self.modes.setdefault(iid, mode)

    def set_mode(self, here: Here, mode: str, by: str = USER) -> None:
        """The instance's mode, set: kept as its event, its panels and its agents told."""
        if mode not in MODES:
            raise Refusal(f"mode {mode!r}: {', '.join(MODES)}")
        if mode == self.mode(here):
            return
        with self.lock:
            self.modes[here.instance.id] = mode
        here.events.insert([{"type": f"{self.name}.mode", "payload": {"mode": mode, "by": by}}])
        try:
            here.panels.tell({"mode": mode})
        except GalaxiaError:
            pass
        edit, write, read = self.tool("edit"), self.tool("write"), self.tool("read")
        said = {"live": f"Live: your edits to files open there ({edit}, {write}) land at once, shown to the user as "
                        f"they land, and are written to the file; one to lines the user is editing is held for them "
                        f"to settle.",
                "review": f"Review: your edits to files open there ({edit}, {write}) are proposals the user accepts "
                          f"or rejects in their own time -- propose and carry on with your task, without waiting for "
                          f"them. The file on disk changes only when they accept; {read} shows your proposals in, so "
                          f"your next edits build on them.",
                "handsoff": f"Hands off: do not change files open there; ask the user first ({edit} and {write} "
                            f"refuse them)."}[mode]
        for channel in here.agents.attached():
            if channel not in self.used:
                continue
            try:
                here.events.insert([context_stream(self.label, "the user",
                                                   f"The user set the {self.CALLED} to {said}")], channel=channel)
            except GalaxiaError:
                pass

    # -- how it takes changes on disk

    def on_disk(self, here: Here) -> str:
        """How the instance takes its files' changes on disk (ON_DISK), as its events say ("zone" until one is set)."""
        iid = here.instance.id
        with self.lock:
            if iid in self.on_disks:
                return self.on_disks[iid]
        got = here.events.read([f"{self.name}.on_disk"], limit=5000)
        how = next((e["payload"].get("on_disk") for e in reversed(got)
                    if (e["payload"] or {}).get("on_disk") in ON_DISK), "zone")
        with self.lock:                             # (one set meanwhile, while its events were read: that one)
            return self.on_disks.setdefault(iid, how)

    def set_on_disk(self, here: Here, how: str, by: str = USER) -> None:
        """How the instance takes changes on disk, set: kept as its event, its panels told -- each holds the files it
        has open so (docs.hold)."""
        if how not in ON_DISK:
            raise Refusal(f"on_disk {how!r}: {', '.join(ON_DISK)}")
        if how == self.on_disk(here):
            return
        with self.lock:
            self.on_disks[here.instance.id] = how
        here.events.insert([{"type": f"{self.name}.on_disk", "payload": {"on_disk": how, "by": by}}])
        try:
            here.panels.tell({"on_disk": how})
        except GalaxiaError:
            pass

    #: What its agents' messages say they come from: its label (a subclass's own).
    label = "Editor"

    def _open_in(self, real: str) -> List[Tuple[Here, str]]:
        """The instances that have the file open now, each with the folder its page opened it under: as their panels
        said (`edit/opened`), of those with a panel open still."""
        with self.lock:
            got = list(self.pages.get(real, {}).values())
        if not got:
            return []
        insts = {i["id"]: i for i in self.galaxia.instances.list()}
        out, seen = [], set()
        for iid, root in got:
            if iid in seen or iid not in insts:
                continue
            here = self.galaxia.at(insts[iid])
            try:
                if here.panels.count() == 0:        # its panels gone without saying so
                    continue
            except GalaxiaError:
                continue
            seen.add(iid)
            out.append((here, root))
        return out

    def file_mode(self, real: str) -> Optional[str]:
        """How an agent's change to the file lands: the strictest mode of those that have it open; None, none has it
        open (its tools write the file on disk)."""
        modes = [self.mode(h) for h, _ in self._open_in(real)]
        return max(modes, key=MODES.index) if modes else None

    # -- its agents' own edit tools, on a file open in it

    def guard(self, here: Here, path: str, caller: Caller) -> Optional[str]:
        real = os.path.realpath(os.path.expanduser(path or ""))
        mode = self.file_mode(real)
        if mode is None:
            return None
        if mode == "handsoff":
            return f"{path} is open in the user's {self.CALLED}, set to Hands off: do not change it; ask the user first."
        return (f"{path} is open in the user's {self.CALLED}: change it with {self.tool('edit')} (or "
                f"{self.tool('write')} for the whole file) instead, so your change goes through it"
                + (" -- shown to the user as it lands." if mode == "live" else
                   " -- it is set to Review: your change is a proposal the user reviews in their own time, and you "
                   "carry on meanwhile."))

    # -- its tools

    def _call(self, tool: str, here: Here, args: dict, caller: Caller) -> ToolResult:
        if caller.channel:
            self.used.add(caller.channel)
        try:
            return getattr(self, f"_tool_{tool}")(here, args, caller)
        except (Refusal, GalaxiaError) as exc:
            return ToolResult.error(str(exc))

    def _path(self, args: dict, caller: Caller) -> str:
        """The tool's file: absolute, or from the agent's folder; its links followed."""
        p = str(args.get("path") or args.get("file_path") or "").strip()
        if not p:
            raise Refusal("which file? (path)")
        p = os.path.expanduser(p)
        if not os.path.isabs(p):
            p = os.path.join(caller.folder or os.getcwd(), p)
        return os.path.realpath(p)

    def _where(self, real: str) -> Tuple[Optional[str], Optional[str]]:
        """(mode, root) of the file: as those that have it open open it, else (None, None) -- not open in one."""
        got = self._open_in(real)
        if not got:
            return None, None
        return max((self.mode(h) for h, _ in got), key=MODES.index), got[0][1]

    def _tool_read(self, here: Here, args: dict, caller: Caller) -> ToolResult:
        real = self._path(args, caller)
        mode, root = self._where(real)
        note = ""
        if mode is not None:
            text = here.docs.view(real, root, channel=caller.channel if mode == "review" else None)
            mine = sum(1 for c in here.docs.state(real, root)["conflicts"] if self._held_by(c, caller.channel))
            note = (f"Open in the user's {self.CALLED} ({MODE_SAID[mode]}): as it is there, with what they typed and "
                    f"have not saved" + (f"; your {mine} change{'s' if mine != 1 else ''} waiting for them shown in"
                                         if mine and mode == "review" else
                                         f"; {mine} change{'s' if mine != 1 else ''} of yours held for them, not in"
                                         if mine else "") + ".")
        else:
            text = _read_file(real)
        lines = text.splitlines()
        try:
            start = max(int(args.get("offset") or 1), 1)
            n = max(int(args.get("limit") or READ_LINES), 1)
        except (TypeError, ValueError):
            raise Refusal("offset and limit: line numbers") from None
        shown = lines[start - 1:start - 1 + n]
        body = "\n".join(f"{k:>6}\t{line}" for k, line in enumerate(shown, start))
        more = len(lines) - (start - 1 + len(shown))
        tail = f"\n({more} more lines: offset {start + len(shown)})" if more > 0 else ""
        return ToolResult.text((note + "\n" if note else "") + (body or "(empty)") + tail)

    def _tool_edit(self, here: Here, args: dict, caller: Caller) -> ToolResult:
        real = self._path(args, caller)
        old, new = args.get("old_string"), args.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str):
            raise Refusal("old_string and new_string, please")
        if old == new:
            raise Refusal("old_string and new_string are the same: nothing to change")
        every = bool(args.get("replace_all"))

        def edited(text: str) -> str:
            if not old:
                raise Refusal(f"old_string is empty: to write a whole file, {self.tool('write')}")
            n = text.count(old)
            if n == 0:
                raise Refusal(f"old_string is not in {real}" + (f" as it is in the {self.CALLED}: read it again"
                                                                 if self._where(real)[0] else ""))
            if n > 1 and not every:
                raise Refusal(f"old_string is in {real} {n} times: give more of the lines around it to say which, "
                              f"or replace_all")
            return text.replace(old, new) if every else text.replace(old, new, 1)
        return self._change(here, real, edited, caller)

    def _tool_write(self, here: Here, args: dict, caller: Caller) -> ToolResult:
        real = self._path(args, caller)
        content = args.get("content")
        if not isinstance(content, str):
            raise Refusal("content, please: the whole file")
        return self._change(here, real, lambda text: content, caller, create=True)

    def _change(self, here: Here, real: str, edited, caller: Caller, create: bool = False) -> ToolResult:
        """An agent's change to the file -- `edited(text)`, the whole of it as the agent wants it -- as its mode says
        (module doc)."""
        mode, root = self._where(real)
        if mode is None:                            # none has it open: on disk
            exists = os.path.isfile(real)
            if not exists and not create:
                raise Refusal(f"{real}: no such file ({self.tool('write')} makes one)")
            text = _read_file(real) if exists else ""
            wanted = edited(text)
            if len(wanted.encode("utf-8")) > MAX_WRITE:
                raise Refusal(f"too large: the most it writes is {MAX_WRITE} bytes")
            _write_file(real, wanted)
            return ToolResult.text(f"{'Wrote' if exists else 'Made'} {real}: the user doesn't have it open, so it is "
                                   f"written on disk.")
        if mode == "handsoff":
            raise Refusal(f"{real} is open in the user's {self.CALLED}, set to Hands off: they are editing it. Ask "
                          f"them first.")
        how = "propose" if mode == "review" else "live"
        seen = here.docs.view(real, root, channel=caller.channel if how == "propose" else None)
        wanted = edited(seen)
        if len(wanted.encode("utf-8")) > MAX_WRITE:
            raise Refusal(f"too large: the most it writes is {MAX_WRITE} bytes")
        by = {"gatherer": caller.gatherer, "channel": caller.channel, "via": self.name, "instance": here.instance.id}
        got = here.docs.put(real, root, seen, wanted, by, how)
        if how == "propose":
            n = len(got["proposed"])
            return ToolResult.text(
                f"Proposed: {real} is open in the user's {self.CALLED}, set to Review, so your change is a proposal "
                f"there ({n} of yours in this file now). Do not wait for the user: carry on with your task. They "
                f"review proposals in their own time, and you are told what they choose when they do. Your next edits "
                f"build on it ({self.tool('read')} shows the file with your proposals in); until they accept, the "
                f"file on disk is without it, so a test or build you run sees it as it was.")
        said = f"Edited {real}: it is open in the user's {self.CALLED}, where your change shows as it lands"
        if got["landed"]:
            said += ", and it is written to the file"
        if got["held"]:
            k = len(got["held"])
            said += (f". {k} of your changes touch lines the user is editing: held for them to settle, not in the "
                     f"file yet. You will be told what they choose")
        return ToolResult.text(said + ".")

    def _tool_open(self, here: Here, args: dict, caller: Caller) -> ToolResult:
        real = self._path(args, caller)
        if not os.path.exists(real):
            raise Refusal(f"{real}: no such file or folder")
        try:
            line = 0 if os.path.isdir(real) else int(args.get("line") or 0)     # a folder: shown in the tree
        except (TypeError, ValueError):
            raise Refusal("line: a line number") from None
        if here.panels.count() == 0:
            raise Refusal(f"the user's {self.CALLED} is not open now: say where to look instead")
        here.panels.tell({"show": {"path": real, "line": line}})
        return ToolResult.text(f"Shown in the user's {self.CALLED}: {real}" + (f", line {line}" if line else "") + ".")

    # -- a change held, settled by the user: its agent told

    def _settle(self, here: Here, path: str, b: dict) -> dict:
        """A conflict settled (edit/settle) -- or every change of one actor's held in the file (edit/settle_all:
        {take: theirs or mine, channel}) -- the agent whose changes they were told what the user chose."""
        docs = here.docs
        p, root = str(b.get("path") or ""), str(b.get("root") or "")
        held = {c["id"]: c for c in docs.state(p, root)["conflicts"]}
        if path == "edit/settle":
            ids = [str(b.get("conflict") or "")]
        else:
            channel = _opt(b, "channel")
            ids = [c["id"] for c in held.values() if self._held_by(c, channel) and (c["agent"] or {}).get("why") == "approve"]
        take, state, done, failed = str(b.get("take") or ""), None, [], ""
        for cid in ids:
            try:
                state = docs.settle(p, root, cid, take, text=_opt(b, "text"), theirs=_opt(b, "theirs"),
                                    mine=_opt(b, "mine"))
                done.append(cid)
            except GalaxiaError as exc:
                if path == "edit/settle":
                    raise
                failed = str(exc)                   # (one changed since: the rest still settled)
        if state is None:
            state = docs.state(p, root)
        if failed:
            state = {**state, "error": failed}
        real = os.path.realpath(p)
        for cid in done:
            c = held.get(cid)
            if c is not None and self._held_by(c, None):
                self._told_settled(real, c, take, _opt(b, "text"))
        return state

    def _held_by(self, c: dict, channel: Optional[str]) -> bool:
        """Whether a conflict of the file's state is an actor's change put in through this app -- that actor's."""
        a = c.get("agent") or {}
        if not a.get("put"):
            return False
        return a.get("via") == self.name and (channel is None or a.get("channel") == channel)

    def _told_settled(self, real: str, c: dict, take: str, text: Optional[str]) -> None:
        """The agent whose change `c` was told what the user chose -- through the instance it made it in, if it is
        still attached to it, else any of this app's it is attached to."""
        a = c["agent"] or {}
        channel = a.get("channel")
        found = []
        for i in self.galaxia.instances.list():
            here = self.galaxia.at(i)
            try:
                if channel in here.agents.attached():
                    found.append(here)
            except GalaxiaError:
                continue
        got = next((h for h in found if h.instance.id == a.get("instance")), None) or (found[0] if found else None)
        if got is None:
            return
        what = "proposed" if a.get("why") == "approve" else "made to lines they were editing"
        lines = (c.get("theirs") or "").strip("\n").splitlines()
        first = lines[0][:80] if lines else "(a deletion)"
        said = {"theirs": "accepted", "mine": "rejected",
                "both": "kept both their lines and yours, yours after theirs, for", "edited": "edited, then accepted"}
        msg = f"The user {said.get(take, take)} the change you {what} in {real} (\"{first}\"...)."
        if take == "edited" and text is not None:
            msg += f" It reads now:\n{text[:TOLD_TEXT]}"
        if take == "mine":
            msg += " The file keeps its lines there."
        try:
            got.events.insert([context_stream(self.label, "the user", msg)], channel=channel)
        except GalaxiaError:
            pass


def _version(real: str) -> Optional[str]:
    """What a file is now, to tell a change on disk by: its modification time (ns) and size; None, no such file."""
    try:
        st = os.stat(real)
    except OSError:
        return None
    if not os.path.isfile(real):
        raise Refusal(f"{real} is a folder")
    return f"{st.st_mtime_ns}-{st.st_size}"


def _put(real: str, b: dict) -> dict:
    """A file open plain, saved: `text` written in place of it, unless it changed on disk since the page read it
    (`base`, its version then; none: it was not there) -- refused then (409, with the version now), the page to reload
    it or keep its own (`force`)."""
    text = b.get("text")
    if not isinstance(text, str):
        raise Refusal("text, please: the whole file")
    if len(text.encode("utf-8")) > MAX_WRITE:
        raise Refusal(f"too large: the most it writes is {MAX_WRITE} bytes")
    now = _version(real)
    if not b.get("force") and now != (b.get("base") or None):
        raise Refusal("changed on disk since you opened it", 409)
    _write_file(real, text)
    return {"version": _version(real)}


def _read_file(real: str) -> str:
    try:
        with open(real, "rb") as fh:
            raw = fh.read(MAX_WRITE + 1)
    except FileNotFoundError:
        raise Refusal(f"{real}: no such file") from None
    except IsADirectoryError:
        raise Refusal(f"{real} is a folder") from None
    except OSError as exc:
        raise Refusal(f"{real}: {exc.strerror or exc}") from None
    if len(raw) > MAX_WRITE:
        raise Refusal(f"{real} is too large to read here ({MAX_WRITE} bytes at most)")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Refusal(f"{real} is not UTF-8 text") from None


def _write_file(real: str, text: str) -> None:
    """`text` written in place of the file (whoever reads it meanwhile reads all of the old or all of the new), its
    mode kept; the folders above it made."""
    folder = os.path.dirname(real)
    os.makedirs(folder, exist_ok=True)
    try:
        mode = os.stat(real).st_mode & 0o7777
    except FileNotFoundError:
        mode = 0o644
    fd, temp = tempfile.mkstemp(prefix="." + os.path.basename(real) + ".", suffix=".ag-edit", dir=folder)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
        os.chmod(temp, mode)
        os.replace(temp, real)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise
