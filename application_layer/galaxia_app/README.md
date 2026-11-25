# Writing a Galaxia app

An app is a folder with three parts: a manifest (`app.toml`), a backend that runs as a process of its own, and a panel
(a web page the dashboard shows beside an agent's conversation). The backend talks to Galaxia through `galaxia_app`
over its stdin and stdout. The panel talks to it through the panel kit over a WebSocket on the app's own port. Both
use the same `galaxia` object, defined once in `galaxia_app/definition.py`.

The example throughout is Notepad, Galaxia's test app (`tests/apps/notepad/`): a notepad the user and their agents
share.

```
notepad/
  app.toml            the manifest
  backend.py          the backend: class Notepad(App)
  panel/index.html    the panel
  e2e/                its browser tests (see "Testing")
```

## The manifest

```toml
name = "notepad"                  # lower case, digits, _: its tools are notepad_<tool>, its events notepad.<what>
label = "Notepad"
version = "1"
description = "a notepad you and your agents share"
instances = "per-folder"          # one | per-folder | per-checkout | per-repository | many
access = "task"                   # who may use an instance: the agents in its task, or "group": every agent there
galaxia = "1.1"                   # the protocol version it needs: refused by an older Galaxia, saying why
instructions = """What its agents are told: Notepad is a notepad the user sees beside your conversation..."""

[backend]
command = ["python", "-m", "galaxia_app.run", "backend:Notepad"]   # run in the app's folder

[panel]
entry = "panel/index.html"

[[tools]]                         # what agents call: notepad_add
name = "add"
description = "Keep a note in the user's notepad."
input_schema = { type = "object", properties = { text = { type = "string" } }, required = ["text"] }

[[tools]]
name = "picked"                   # answered by its panel, not its backend
description = "The note the user has picked in the notepad, if any."
handled_by = "panel"

[[events]]                        # its own event type in the group's log
name = "notepad.added"
properties = ["by"]

[[handles]]                       # an intent it takes: a Markdown file asked for opens here
intent = "open-file"
types = ["text/markdown"]

[[links]]                         # ag://notepad/note/3: a link an agent writes, which opens the panel there
form = "note/<n>"
about = "A note: its number, the first 1."

[capabilities]
notify = true
```

More keys, as other apps use them (`tests/apps/scribe/` and `tests/apps/shelf/` show each):

- `[agent] offered = true`: the app starts an agent of its own. The menu lists it as "Notepad…", and `ag actors new
  --notepad` starts one.
- `mark = "mark.svg"`: its icon, shown on that agent's avatar.
- `[[schedules]]`: work its backend does on its own, at set times.
- `replaces = ["old"]`: it takes over the instances of an app gone.
- `folded = "..."`: what the merge of two groups says it does with the merged group's instance.

## The backend

```python
from galaxia_app import App, Response, ToolResult

class Notepad(App):
    def start(self, galaxia):                      # register handlers; called once, before any is used
        super().start(galaxia)
        galaxia.instances.on_open(self.opened)
        galaxia.tools.handle("add", self.add)
        galaxia.agents.on_attached(self.attached)
        galaxia.requests.handle(self.request)

    def opened(self, here, args):                  # a new instance: its title
        return {"title": os.path.basename(here.instance.folder or "") or "Notepad"}

    def add(self, here, args, caller):             # here = galaxia.at(the instance the call is on)
        here.events.insert([{"type": "notepad.added", "payload": {"text": args["text"]},
                             "properties": {"by": caller.channel or "user"}}])
        here.panels.tell({"said": "kept"})         # to every open panel of the instance
        return "kept"                              # text, JSON, a ToolResult, or ToolResult.error(...)
```

`python -m galaxia_app.run backend:Notepad` runs it. Its stdout belongs to the protocol, so a stray `print` goes to
its log (`<home>/apps/notepad/log`) instead. The dashboard starts it when it is first needed, and restarts it if it
dies.

**Calls.** `galaxia.at(instance)` (`here`) has every call of the definition for that instance, named
`<part>.<what>`, with their parameters in order:

| Part | Calls |
|---|---|
| `agents` | `attached`, `list`, `attach`, `detach`, `state`, `states` (a stream), `send`, `answer`, `interrupt`, `transcript`, `start`, `harnesses` (1.2) |
| `events` | `read`, `subscribe` (a stream), `insert` (its own types, or `context_stream` for an agent to see) |
| `tools` | `call` |
| `notices` | `send`, `clear` |
| `docs` | the files shared live, edited by the user, the agents and the app together (capability `docs`) |
| `panels` | `tell`, `count` |

`galaxia.instances.list()` and `galaxia.data.folder()` (its own folder, `<home>/apps/<name>/data`) belong to the app
as a whole, not one instance. A refusal raises `Refused`, `NotFound`, `Invalid` or `Gone`. `galaxia.has("<call>")`
says whether this dashboard serves a call.

**Handlers:** `tools.handle`, `agents.on_attached` / `on_detached`, `instances.on_open` / `on_close` / `on_sleep` /
`on_folded`, `requests.handle`, `edits.guard` (capability `edit_guard`), `schedules.on`, `native.on_link`
(capability `native_view`), `takes_over`.

## The panel

```html
<script src="/_ag/galaxia.js"></script>
<script>
(async () => {
  const galaxia = await Galaxia.connect();             // bound to the instance the panel shows: galaxia.instance
  galaxia.events.subscribe(["notepad.added"], draw);   // each one so far, then each as it comes
  galaxia.tools.handle("picked", () => picked || "the user has picked no note");
  galaxia.ui.onMessage((m) => show(m));                // what the backend's panels.tell sends
  galaxia.intents.on("open-file", (d) => open(d.path));
  galaxia.links.onOpen((form, values, part) => goTo(values.n));
  await galaxia.events.insert([{ type: "notepad.added", payload: { text }, properties: { by: "user" } }]);
})();
</script>
```

The panel's object has the backend's calls under the same names (camelCase: `docs.clearZone`), and the page's own
under `galaxia.ui`: `selection`, `theme` and `actors` (each a stream that starts with the current value; `actors`, the
group's actors as the dashboard's list shows them, needs capability `actors`), `focus`, `show`,
`intent`, `link`, `close`, and `requestFocus` (ask the page to focus the panel's frame, since Firefox won't let a
frame's own script take focus). A call returns a promise. A stream supports `for await`, `.on(fn)` and `.close()`.
Types are in `app_kit/js/galaxia.d.ts`.

**Native views** (capability `native_view`; the Browser's tabs). In the desktop app a panel can keep a native web page
over part of itself: `galaxia.ui.nativePlace({target, x, y, w, h, covered})` says where, in the panel's coordinates,
as it moves (each frame), `covered` while something of the panel's own is over it; `nativePlace(null)` places none,
and is refused outside the desktop app, which is how a panel learns where it runs. While something covers the page the
desktop app sends a still picture of it (`galaxia.ui.nativeStills`, items `{target, url}`): the panel draws it where
the page is, under what covers it, then says so (`galaxia.ui.nativeDrawn(target)`) and the page is hidden. Its backend
gets the desktop app's link (`native.on_link`): the pages' DevTools protocol, both ways. Protocol 1.2.

The panel asks its own backend over HTTP on its origin: `fetch(`/api/w/${galaxia.instance.group}/${galaxia.instance.id}/count`)`
reaches `requests.handle` as `Request(method, path="count", query, body)`.

## Capabilities

What an app may call beyond its own events, tools and panel, from `[capabilities]`. The dashboard checks every call
against them, from the backend and the panel alike (`galaxia_app/capabilities.py`):

| Capability | Lets it |
|---|---|
| `message_agents` | message, answer and stop the agents attached to it; start one attached |
| `message_actors` | message any actor of the group (`"gatherer"`: its coordinator agent, started if it has none); start one not attached; `ui.show` |
| `actors` | `agents.list(all=True)`, `agents.states(all=True)`, the state of an agent not attached; `ui.actors` |
| `transcript` | read its attached agents' transcripts |
| `reads = [...]` | read event types besides its own and the context types |
| `notify` | `notices.*` |
| `docs` | `docs.*`, and serving a file under a root it names |
| `edit_guard` | refuse its agents' own edit tools on files it holds (`edits.guard`) |
| `native_view` | a native web view over its panel in the desktop app (`ui.native_*`, `native.on_link`) |

## Files

A request handler can answer with a file on disk. The dashboard serves it, with ranges, so a video can seek and a
large PDF loads in parts. The bytes never go through the app's stdout:

```python
def request(self, here, req):
    if req.path == "export":
        path = os.path.join(self.galaxia.data.folder(), f"{here.instance.id}.md")
        ...                                                             # write it
        return Response.file_at(path, "text/markdown", "notes.md", download=bool(req.query.get("dl")))
```

The dashboard serves only a regular file, with links followed, under one of: the app's data folder, the instance's
folder, or the app's own folder. An app with the `docs` capability may also serve a file under a root it names
(`root=`). Anything else is refused with 403.

## An editor of the shared files

An app that shows a folder's files and edits them with the user and its agents need not write its own editor:
`galaxia_app.fileedit` is one, part of the platform. Its backend, `FileEdit`, is an App to subclass: the panel's
requests (`edit/...`: the folder's listing, a file's bytes, the system's Open dialog, a file open live or plain),
its agents' file tools (`<app>_read`, `_edit`, `_write`, `_open`, as its manifest names them: `TOOLS`), the guard on
their own edit tools (`GUARD`, capability `edit_guard`), and its mode (`<app>.mode`: how an agent's change lands) and
how it takes changes on disk (`<app>.on_disk`). Its panel is Galaxia's, served beside the panel kit at
`/_ag/lib/fileedit/`: the app's panel loads its stylesheets and imports `start.js`'s `edStart` (and gives its own parts
to `editor.js`'s `edAdd` first). A file open live is the panel's own, over its own connection (`docs.open`, `edit`,
`aware`: each panel an editor of the file); it tells its backend which files it has open (`edit/opened`). The Files app
and the LaTeX editor are built on it; Galaxia's own tests use `tests/filer/`, an app that is FileEdit alone.

```python
from galaxia_app.fileedit import FileEdit

class Files(FileEdit):
    CALLED = "Files app"        # "the user's Files app", as its agents are told
    label = "Files"
    TOOLS = ("open",)           # its files edited plain (its panel's `plain` part): no live tools, no guard
    GUARD = False
```

## Streams

- A request can answer with a stream: `Response.events(items)` sends server-sent events, each `(name, value)`, and
  `Response.chunks(items)` sends a body piece by piece, for example a screen's frames.
- A call can return one: `events.subscribe`, `agents.states` and `docs.open` give a `Stream` to iterate and then
  `close()`.

Bytes travel raw after each message, never as base64.

## Testing

- **Unit tests:** `galaxia_app.testing.FakeGalaxia(Notepad, folder=".")` runs the backend against an in-memory
  Galaxia that checks every call as the dashboard does, and records what it did.
- **Conformance:** `python -m galaxia_app.conformance --app . -- python -m galaxia_app.run backend:Notepad`.
- **Against a real dashboard, and in a browser:** `application_layer.testing` (its README). `HomeBase` with
  `Dashboard(apps=["."])` runs Python tests. `python -m application_layer.testing.serve --app .` with Galaxia's
  Playwright helpers runs browser tests in Chromium, Firefox and WebKit. Notepad's `e2e/` and `playwright.config.ts`
  are set up this way.

## Versions

The protocol is `<major>.<minor>`, currently 1.2. Within a major, versions only add: a call, an optional parameter, a
handler, or a key of an answer. `definition.ADDED` lists what each minor added, and `tests/galaxia_schema/<v>.json`
records each version, which the schema test holds the definition to.

- An app names the version it needs in its manifest (`galaxia = "1.2"`). An older dashboard refuses to install it,
  saying why.
- The two sides refuse each other when their majors differ.
- Where a call is newer than the app's minimum, check for it first: `if galaxia.has("ui.request_focus")`.

## Installing

- While developing, add the folder that contains the app to `AG_APPS_PATH` and restart the dashboard.
- To install it, run `ag apps install <folder | git URL>`, or use the Apps page. Either one shows what the app may do
  and asks first, then copies it to `<home>/apps/<name>`.
- An app with dependencies (a `requirements.txt`, or `[project] dependencies` in its `pyproject.toml`) gets its own
  environment at `<folder>/.venv` when installed, with `galaxia_app` in it.
- An app with no dependencies runs on Galaxia's own Python.
