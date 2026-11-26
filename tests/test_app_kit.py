"""What an app is to Galaxia, besides galaxia_app's own tests: its manifest as galaxia_app reads it, and the event types
the server declares of it (server/app_events.py: AgentAPI's EventTypeSpecs, plain data, of which ag makes its own
EventTypes); its links and its context events; the panel kit the server serves (app_kit/js/); and the installer, which
imports nothing of any host."""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.server import app_events  # noqa: E402
from ag.ag_harness.home.__main__ import _event_type as ag_event_type  # noqa: E402
from ag.ag_interface import EventType, Property  # noqa: E402
from agent_layer.api import EventTypeSpec, PropertySpec  # noqa: E402
from agent_layer.api.types import plain  # noqa: E402
from galaxia_interface import events, links, manifest  # noqa: E402
from galaxia_interface.manifest import ManifestError  # noqa: E402
from galaxia_interface.manifest import EventDef, PropertyDef  # noqa: E402

FULL = """
name = "notes"
label = "Notes"
version = "1.2.0"
description = "A note pad agents and the user share."
instances = "per-folder"
instructions_file = "instructions.md"

[backend]
python = "notes_app:NotesApp"

[panel]
entry = "panel/index.html"

[[tools]]
name = "add"
description = "Add a note."
input_schema = { type = "object", properties = { text = { type = "string" } }, required = ["text"] }

[[tools]]
name = "pick"
description = "The note the user has picked in the panel."
handled_by = "panel"

[[events]]
name = "notes.added"
properties = ["by", { name = "note", required = true, identifies = true }]
description = "A note was added."

[[pollers]]
name = "inbox"
file = "pollers.py"
class = "InboxPoller"
args = { root = "{cwd}" }

[[handles]]
intent = "open-file"
types = ["text/markdown", "text/*"]

[[links]]
form = "note/<id>"
about = "A note: its id from notes_add. Add #<line> for one line of it."

[[links]]
form = "file/<path...>"

[capabilities]
reads = ["tool_call"]
files = true
"""


def app_folder(toml: str = FULL, files=("panel/index.html", "instructions.md", "pollers.py")) -> str:
    folder = tempfile.mkdtemp()
    for rel in files:
        os.makedirs(os.path.dirname(os.path.join(folder, rel)) or folder, exist_ok=True)
        with open(os.path.join(folder, rel), "w") as fh:
            fh.write("Use notes_add to keep a note.\n" if rel == "instructions.md" else "")
    with open(os.path.join(folder, "app.toml"), "w") as fh:
        fh.write(toml)
    return folder


def without(toml: str, block: str) -> str:
    assert block in toml, block
    return toml.replace(block, "")


class PanelKitTest(unittest.TestCase):
    """The panels' kit (js/kit.js, at /_galaxia/kit.js): served by the host, loaded before each panel's own script, and
    its `el` what each panel builds with. A panel that builds with it loads it before the panel kit
    (/_galaxia/galaxia.js), its colours (kit.css) its first stylesheet; one with an ES module of its own loads it after
    both, which it reads as globals."""
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def panels(self):
        """Every panel's page of the test apps (tests/apps/) that loads the kit: (its app's folder's name, its page)."""
        out = []
        for root in (os.path.join(self.ROOT, "tests", "apps"),):
            for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
                page = os.path.join(root, name, "panel", "index.html")
                if os.path.isfile(page):
                    with open(page, encoding="utf-8") as fh:
                        text = fh.read()
                    if "/_galaxia/kit.js" in text:
                        out.append((name, text))
        return out

    def test_it_is_served_and_every_panel_that_builds_with_it_loads_it_first(self):
        from application_layer.server.api import apps
        for path, says, kind in (("/_galaxia/kit.js", b"window.agKit", "text/javascript"),
                                 ("/_galaxia/kit.css", b'[data-ag-theme="dark"]', "text/css")):   # its colours: the
            with open(apps.KIT_FILES[path], "rb") as fh:                                         # theme's, light and dark
                self.assertIn(says, fh.read())
            self.assertTrue(apps.KIT_TYPES[os.path.splitext(path)[1]].startswith(kind))
        panels = self.panels()
        self.assertIn("shelf", [name for name, _ in panels])          # a test app's, whatever else is here
        for name, page in panels:
            with self.subTest(app=name):
                sdk = page.index('src="/_galaxia/galaxia.js"')
                kit = "/_galaxia/kit"
                self.assertNotIn("/_ag/", page)                                # nothing of the old paths
                self.assertLess(page.index(f'src="{kit}.js"'), sdk)
                first_sheet = page.index('<link rel="stylesheet"')        # the kit's colours, before its own
                self.assertEqual(first_sheet, page.index(f'<link rel="stylesheet" href="{kit}.css">'))
                module = page.find('<script type="module"')
                if module >= 0:                                           # its own module: after the kit and the SDK
                    self.assertLess(sdk, module)

    def test_what_it_serves_ships_with_galaxia(self):
        # An app's own repository tests against Galaxia installed from its repository, a wheel: every file of the
        # panel's library the host serves (KIT_FILES: the kit, its colours, the declarations -- the panel kit's build;
        # galaxia_app.fileedit's panel) is one pyproject.toml's package-data puts in it -- not js/fileedit-src/, what
        # that panel is built from
        import glob
        import tomllib
        import application_layer.server
        from application_layer.server.api import apps
        with open(os.path.join(self.ROOT, "pyproject.toml"), "rb") as fh:
            data = tomllib.load(fh)["tool"]["setuptools"]["package-data"]
        shipped = set()
        for package, root in (("application_layer", os.path.join(self.ROOT, "application_layer")),
                              ("application_layer.server", os.path.dirname(application_layer.server.__file__))):
            shipped |= {os.path.realpath(p) for pattern in data[package]
                        for p in glob.glob(os.path.join(root, pattern), recursive=True) if os.path.isfile(p)}
        served = [os.path.realpath(p) for p in apps.KIT_FILES.values()]
        from application_layer.server import libs
        for d, dirs, files in os.walk(libs.FILEEDIT):
            served += [os.path.realpath(os.path.join(d, f)) for f in files if f != ".DS_Store"]
        self.assertGreater(len(served), len(apps.KIT_FILES))
        for path in served:
            with self.subTest(file=os.path.relpath(path, self.ROOT)):
                self.assertTrue(os.path.exists(path), "not built: python -m application_layer.server.page_build")
                self.assertTrue(path in shipped, "not in pyproject.toml's package-data")

    def test_el_sets_what_it_is_given_and_leaves_out_what_is_not(self):
        if not shutil.which("node"):
            self.skipTest("no node here")
        script = textwrap.dedent("""
            class Node { constructor() { this.attrs = {}; this.kids = []; } setAttribute(k, v) { this.attrs[k] = String(v); }
              addEventListener(k) { this.attrs["on:" + k] = true; } append(k) { this.kids.push(k instanceof Node ? "<node>" : k); } }
            class Input extends Node { constructor() { super(); this.value = ""; } }
            const document = { createElement: (t) => (t === "input" ? new Input() : new Node()) };
            const window = {};
            %s
            const { el } = window.agKit;
            const a = el("button", { class: "b", hidden: false, disabled: true, title: null, "aria-pressed": "false",
                                     onclick: () => {}, text: "Go" }, "x", null, false, [el("i"), ["y"]]);
            const i = el("input", { value: "v", checked: true });
            const j = el("input", { checked: "" }), k = el("input", { checked: 0 });
            console.log(JSON.stringify({ a: [a.className, a.textContent, a.attrs, a.kids],
                                         i: [i.value, i.checked, i.attrs], j: [j.checked, k.checked] }));
        """)
        from application_layer.server.api import apps
        with open(apps.KIT_FILES["/_galaxia/kit.js"], encoding="utf-8") as fh:              # (as it is served)
            script %= fh.read()
        got = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got["a"], ["b", "Go", {"disabled": "", "aria-pressed": "false", "on:click": True},
                                    ["x", "<node>", "y"]])
        self.assertEqual(got["i"], ["v", True, {}])
        self.assertEqual(got["j"], [True, False])            # "" as a present attribute (`cond ? "" : null`)

    def test_a_call_the_page_never_answers_fails_after_its_wait(self):
        # the panel kit in a frame whose page posts nothing back (reloaded, gone), its own connection refused: each call
        # of the page's (its hello, a `ui` call) rejected once its wait is over, and an answer coming after it is
        # ignored; a call for both sides waits on no page (over the panel's connection, it fails as that closes)
        if not shutil.which("node"):
            self.skipTest("no node here")
        script = textwrap.dedent("""
            const timers = [], posted = [], on = {};
            globalThis.setTimeout = (fn, ms) => { timers.push({ fn, ms, live: true }); return timers.length - 1; };
            globalThis.clearTimeout = (i) => { if (timers[i]) timers[i].live = false; };
            globalThis.location = { search: "?host=http%%3A%%2F%%2Fdash", origin: "http://own" };
            globalThis.console.warn = () => {};
            globalThis.WebSocket = class { constructor() { queueMicrotask(() => this.onclose()); } };   // refused
            globalThis.document = { documentElement: { style: { setProperty() {} }, dataset: {} } };
            globalThis.requestAnimationFrame = () => 0;
            const parent = { postMessage: (m) => posted.push(m) };
            globalThis.window = { parent, addEventListener: (k, fn) => { on[k] = fn; } };
            %s
            const fire = (i) => { const t = timers[i]; if (t.live) { t.live = false; t.fn(); } };
            const reply = (m) => on.message({ source: parent, origin: "http://dash", data: { ag: 1, ...m } });
            const hello = { protocol: "1.0", instance: { app: "a", group: "g", id: "i" } };
            (async () => {
              const first = window.Galaxia.connect().then(() => "ok", (e) => e.message);
              fire(0);
              reply({ re: posted[0].id, ok: true, value: hello });   // too late: ignored
              const out = { hello: await first, waits: [timers[0].ms] };
              const again = window.Galaxia.connect();                  // answered in time: its timer cleared
              reply({ re: posted[1].id, ok: true, value: hello });
              await again;
              out.cleared = !timers[1].live;
              const galaxia = await again;
              const n = timers.length;
              const focus = galaxia.ui.focus("c1").then(() => "ok", (e) => e.message);   // the page's
              const read = galaxia.events.read(["x"]).then(() => "ok", (e) => e.message);  // the connection's: closed
              out.waits.push(timers[n].ms);
              out.timers = timers.length - n;
              fire(n);
              out.focus = await focus; out.read = await read;
              console.log(JSON.stringify(out));
            })();
        """)
        from application_layer.server.api import apps
        with open(apps.KIT_FILES["/_galaxia/galaxia.js"], encoding="utf-8") as fh:          # (as it is served: built)
            script %= fh.read()
        got = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got["hello"], "_hello: the dashboard did not answer in 30 s")
        self.assertTrue(got["cleared"])
        self.assertEqual((got["waits"], got["timers"]), ([30000, 30000], 1))   # (none for the connection's call)
        self.assertEqual(got["focus"], "ui.focus: the dashboard did not answer in 30 s")
        self.assertEqual(got["read"], "events.read: the panel's connection is closed")


class SeparateTest(unittest.TestCase):
    def test_the_installer_imports_the_standard_library_the_interface_galaxia_app_and_home_kit_only(self):
        """ag's catalog of pollers finds apps with it (installer/finding.py), as `ag apps` and the server do: it
        imports nothing of any host."""
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "application_layer",
                            "installer")
        for name in os.listdir(root):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(root, name)) as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                mods = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
                for m in mods:
                    if m.split(".")[0] in ("galaxia_interface", "galaxia_app", "home_kit"):
                        pass                                    # the interface, the library apps are written with; the
                        #                                         home
                    else:
                        self.assertIn(m.split(".")[0], sys.stdlib_module_names, f"{name} imports {m}")


class ManifestTest(unittest.TestCase):
    def test_a_full_manifest_reads_as_written(self):
        folder = app_folder()
        m = manifest.load(folder)
        self.assertEqual((m.name, m.label, m.version, m.instances), ("notes", "Notes", "1.2.0", "per-folder"))
        self.assertEqual(m.instructions, "Use notes_add to keep a note.\n")
        self.assertEqual(m.backend.python, "notes_app:NotesApp")
        self.assertEqual(m.panel_path(), os.path.join(os.path.abspath(folder), "panel/index.html"))
        self.assertEqual([t.name for t in m.tools], ["add", "pick"])
        self.assertEqual(m.tool("pick").handled_by, "panel")
        self.assertEqual(m.tool("pick").input_schema, {"type": "object", "properties": {}})
        self.assertEqual(m.events[0], EventDef("notes.added", (PropertyDef("by"),               # plain data, galaxia_app's
                                                                PropertyDef("note", required=True, identifies=True))))
        declared = app_events.event_type(m.events[0])                                    # as the host declares it
        self.assertIsInstance(declared, EventTypeSpec)
        self.assertEqual(declared.properties[3:], [PropertySpec("by"), PropertySpec("note", required=True,
                                                                                    identifies=True)])
        self.assertEqual(ag_event_type(json.loads(json.dumps(plain(declared)))),         # ag's, made of its JSON
                         EventType("notes.added", (Property("app", required=True), Property("instance"),
                                                   Property("channel", identifies=True), Property("by"),
                                                   Property("note", required=True, identifies=True))))
        self.assertEqual(m.pollers[0].catalog(m.folder),
                         {"class": "InboxPoller", "args": {"root": "{cwd}"},
                          "file": os.path.join(m.folder, "pollers.py")})
        self.assertEqual(m.capabilities.reads, ("tool_call",))
        self.assertTrue(m.capabilities.files)
        self.assertEqual(len(m.capabilities.asked()), 2)
        json.dumps(m.to_dict())                                   # all of it is JSON

    def test_a_tool_as_agents_see_it_carries_the_app_s_name(self):
        m = manifest.load(app_folder())
        self.assertEqual(m.tool("add").mcp("notes")["name"], "notes_add")
        self.assertEqual(m.tool("add").mcp("notes")["inputSchema"]["required"], ["text"])
        self.assertIn("instance", m.tool("add").mcp("notes")["inputSchema"]["properties"])     # the host's
        self.assertEqual(m.tool("add").mcp("notes", "Notes")["description"], "Notes: Add a note.")
        self.assertNotIn("instance", m.tool("add").input_schema["properties"])                  # not the manifest's
        self.assertEqual(manifest.split_tool_name("notes_add", ["notes", "browser"]), ("notes", "add"))
        self.assertEqual(manifest.split_tool_name("my_app_go", ["my", "my_app"]), ("my_app", "go"))
        self.assertIsNone(manifest.split_tool_name("other_go", ["notes"]))
        self.assertIsNone(manifest.split_tool_name("notes_", ["notes"]))

    def test_its_event_types_as_the_host_declares_them_carry_the_host_s_properties_first(self):
        types = app_events.event_types(manifest.load(app_folder()))
        self.assertEqual([p.name for p in types[0].properties], ["app", "instance", "channel", "by", "note"])
        self.assertTrue(types[0].properties[0].required)              # app
        self.assertTrue(types[0].properties[2].identifies)            # channel, as on every type of ag's
        self.assertEqual({t.name for t in app_events.HOST_TYPES}, set(manifest.HOST_RECORDS))
        self.assertEqual(app_events.host_type("app_access").properties, list(app_events.HOST_PROPERTIES))
        with self.assertRaises(KeyError):
            app_events.host_type("notes.added")

    def test_what_it_may_insert_and_read(self):
        m = manifest.load(app_folder())
        self.assertTrue(m.may_insert("notes.added"))
        self.assertTrue(m.may_insert("context_stream"))
        self.assertFalse(m.may_insert("notes.removed"))           # not declared
        self.assertFalse(m.may_insert("user_message"))
        self.assertFalse(m.may_insert("app_attached"))            # the host's own
        self.assertTrue(m.may_read("notes.anything"))
        self.assertTrue(m.may_read("app_attached"))
        self.assertTrue(m.may_read("tool_call"))                  # asked for
        self.assertFalse(m.may_read("user_message"))

    def test_an_intent_by_media_type(self):
        h = manifest.load(app_folder()).handles[0]
        self.assertTrue(h.takes("open-file", "text/markdown"))
        self.assertTrue(h.takes("open-file", "text/x-python"))
        self.assertFalse(h.takes("open-file", "application/pdf"))
        self.assertFalse(h.takes("open-url"))
        self.assertTrue(manifest.Handles("open-file").takes("open-file", "application/pdf"))

    def test_a_panel_only_app_with_no_backend(self):
        toml = without(FULL, '[backend]\npython = "notes_app:NotesApp"\n')
        toml = toml.replace('description = "Add a note."', 'description = "Add a note."\nhandled_by = "panel"')
        m = manifest.parse(__import__("tomllib").loads(toml))       # no folder: its files are not looked for
        self.assertIsNone(m.backend.python)
        self.assertEqual({t.handled_by for t in m.tools}, {"panel"})

    def refused(self, toml: str, says: str, files=("panel/index.html", "instructions.md", "pollers.py")):
        with self.assertRaises(ManifestError) as ctx:
            manifest.load(app_folder(toml, files))
        self.assertIn(says, str(ctx.exception))
        self.assertIn("app.toml", str(ctx.exception))

    def test_what_a_manifest_may_not_say(self):
        self.refused(FULL.replace('name = "notes"', 'name = "Notes"'), "name: 'Notes'")
        self.refused(FULL.replace('name = "notes"', 'name = "x"\nhomepage = "y"'), "homepage: not a key here")
        self.refused(FULL.replace('instances = "per-folder"', 'instances = "two"'), "instances: 'two'")
        self.refused(FULL.replace('name = "notes.added"', 'name = "added"'), "events[0].name")
        self.refused(FULL.replace('properties = ["by",', 'properties = ["channel",'), "is the host's")
        self.refused(FULL.replace('properties = ["by",', 'properties = ["9by",'), "properties[0].name")
        self.refused(FULL.replace('required = true', 'required = "yes"'), "properties[1].required")
        self.refused(FULL.replace('properties = ["by",', 'properties = ["note",'), "a property named twice")
        self.refused(FULL.replace('name = "pick"', 'name = "add"'), "'add' twice")
        self.refused(FULL.replace('name = "pick"', 'name = "' + "p" * 60 + '"'), "longer than 64")
        self.refused(FULL.replace('intent = "open-file"', 'intent = "open-door"'), "'open-door'")
        self.refused(FULL.replace('intent = "open-file"', 'intent = "open-url"'), "for open-file only")
        self.refused(FULL.replace("files = true", "network = true"), "capabilities.network: not a key here")
        self.refused(FULL.replace('python = "notes_app:NotesApp"', 'python = "notes_app"'), "\"module:Class\"")
        self.refused(FULL.replace('python = "notes_app:NotesApp"', 'python = "a:B"\ncommand = ["x"]'), "not both")
        self.refused(FULL.replace('instructions_file = "instructions.md"',
                                  'instructions = "hi"\ninstructions_file = "instructions.md"'), "not both")
        self.refused(FULL.replace('input_schema = { type = "object",', 'input_schema = { type = "array",'),
                     "input_schema")
        self.refused(FULL.replace('text = { type = "string" }', 'instance = { type = "string" }'), "the host's argument")
        self.refused(FULL, "panel.entry: panel/index.html: no such file", files=("instructions.md", "pollers.py"))
        self.refused(FULL, "pollers[0].file: pollers.py: no such file", files=("panel/index.html", "instructions.md"))
        self.refused(FULL.replace('entry = "panel/index.html"', 'entry = "../elsewhere.html"'),
                     "is outside the app's folder")
        self.refused(FULL.replace('entry = "panel/index.html"', 'entry = "/etc/hosts"'), "not an absolute one")
        self.refused(FULL.replace("[[pollers]]", "[[pollers]]").replace('class = "InboxPoller"', 'class = "a.B"'),
                     "pollers[0].class")
        self.refused("name = 3", "name: a string, not int")
        self.refused("name = \"x\"\nname2 = ", "app.toml:")             # not TOML

    def test_what_adding_it_to_an_actor_or_a_task_does(self):
        """`on_task`: a task app joins the task unless it says otherwise; a group app, in no task, is not added unless it
        says "folder" -- and can't say "join"."""
        parse = manifest.parse
        self.assertEqual(parse({"name": "x"}).on_task, "join")
        self.assertEqual(parse({"name": "x", "access": "group"}).on_task, "no")
        self.assertEqual(parse({"name": "x", "access": "group", "on_task": "folder"}).on_task, "folder")
        self.assertEqual(parse({"name": "x", "on_task": "no"}).to_dict()["on_task"], "no")      # as the page reads it
        self.refused(FULL.replace('instances = "per-folder"', 'instances = "per-folder"\non_task = "beside"'),
                     "on_task: 'beside'")
        self.refused(FULL.replace('instances = "per-folder"', 'instances = "per-folder"\naccess = "group"\n'
                                  'on_task = "join"'), "is in no task")

    def test_a_tool_the_backend_handles_needs_a_backend_and_a_panel_tool_a_panel(self):
        self.refused(without(FULL, '[backend]\npython = "notes_app:NotesApp"\n'), "tools[0].handled_by")
        no_panel = without(FULL, '[panel]\nentry = "panel/index.html"\n')
        self.refused(no_panel, "tools[1].handled_by")
        self.refused(no_panel.replace('handled_by = "panel"\n', ""), "handles: an app handles intents in its panel")

    def test_its_panel_s_small_form_and_popups(self):
        """(1.3) `[panel] compact`: a small form of its own, minimized (else the page's bar); `popups`: names, each its
        entry's own page in a frame of its own -- both as the page reads them."""
        parse = manifest.parse
        plain = parse({"name": "x", "panel": {"entry": "i.html"}})
        self.assertEqual((plain.compact, plain.popups), (False, ()))
        self.assertEqual({k: plain.to_dict()[k] for k in ("panel", "compact", "popups")},
                         {"panel": "i.html", "compact": False, "popups": []})
        m = parse({"name": "x", "panel": {"entry": "i.html", "compact": True, "popups": ["notes", "peek_2"]}})
        self.assertEqual((m.compact, m.popups), (True, ("notes", "peek_2")))
        self.assertEqual(m.to_dict()["popups"], ["notes", "peek_2"])
        self.assertEqual(parse({"name": "x"}).to_dict()["compact"], False)          # no panel: none
        on = FULL.replace('entry = "panel/index.html"', 'entry = "panel/index.html"\ncompact = true\npopups = ["card"]')
        self.assertEqual(manifest.load(app_folder(on)).popups, ("card",))
        self.refused(on.replace("compact = true", 'compact = "yes"'), "panel.compact: true or false")
        self.refused(on.replace('popups = ["card"]', 'popups = "card"'), "panel.popups: a list of strings")
        self.refused(on.replace('popups = ["card"]', 'popups = ["Card"]'), "panel.popups[0]: 'Card'")
        self.refused(on.replace('popups = ["card"]', 'popups = ["card", "card"]'), "a popup named twice")
        self.refused(on.replace("compact = true", "small = true"), "panel.small: not a key here")

    def test_no_such_folder(self):
        with self.assertRaises(ManifestError):
            manifest.load(os.path.join(tempfile.mkdtemp(), "nothing"))


class LinksTest(unittest.TestCase):
    """Links to things in apps, `ag://<app>/<path>`: an app's [[links]] forms, read, matched and told to agents."""

    def test_its_forms_match_paths_and_hand_back_their_values_decoded(self):
        m = manifest.load(app_folder())
        self.assertEqual([k.form for k in m.links], ["note/<id>", "file/<path...>"])
        self.assertEqual(m.link("note/a1b2")[1], {"id": "a1b2"})
        self.assertEqual(m.link("note/a%20b")[1], {"id": "a b"})
        self.assertIsNone(m.link("note/a1/b2"))                    # <id> is one segment
        self.assertIsNone(m.link("note/"))
        self.assertIsNone(m.link("notes/a1"))
        self.assertEqual(m.link("file//Users/x/a%20b.py")[1], {"path": "/Users/x/a b.py"})   # <path...>: the rest
        self.assertEqual(m.link("file/src/a.py")[0].form, "file/<path...>")
        self.assertEqual(m.to_dict()["links"][0], {"form": "note/<id>",
                                                   "about": "A note: its id from notes_add. Add #<line> for one line of it."})

    def test_a_link_read_and_written(self):
        h = links.parse("ag://notes/note/a1b2?instance=i9#l%203")
        self.assertEqual((h.app, h.path, h.part, h.instance), ("notes", "note/a1b2", "l 3", "i9"))
        self.assertEqual(links.parse("ag://notes").path, "")
        for no in ("https://x.org/a", "ag:notes/x", "ag://Notes/x", "ag://9x/y", "page:abc123", "", None):
            self.assertIsNone(links.parse(no), no)
        made = links.href("notes", "file//Users/x/a b.py", part="L12", instance="i9")
        self.assertEqual(made, "ag://notes/file//Users/x/a%20b.py?instance=i9#L12")
        back = links.parse(made)
        self.assertEqual(manifest.load(app_folder()).link(back.path)[1], {"path": "/Users/x/a b.py"})

    def test_agents_are_told_each_form_after_the_app_s_instructions(self):
        m = manifest.load(app_folder())
        told = m.told()
        self.assertTrue(told.startswith("Use notes_add to keep a note."))
        self.assertIn("`[its name](ag://notes/note/<id>)`, in one of these forms", told)
        self.assertIn("- `ag://notes/note/<id>`: A note: its id from notes_add.", told)
        self.assertIn("- `ag://notes/file/<path...>`", told)
        self.assertIn("`?instance=<its id>`", told)                # several Notes may be open: per-folder
        one = manifest.parse({"name": "x", "instances": "one", "panel": {"entry": "i.html"},
                             "links": [{"form": "a/<b>"}]})
        self.assertNotIn("?instance=", one.told())
        self.assertEqual(manifest.parse({"name": "x"}).told(), "")

    def test_a_form_it_may_not_have(self):
        refused = ManifestTest.refused
        for form, says in (("", "none empty"), ("/note/<id>", "none empty"), ("note/<id>/", "none empty"),
                           ("note//<id>", "none empty"), ("note/<id>/<id>", "<id> twice"),
                           ("<rest...>/x", "comes last"), ("note/<Id>", "neither a word"), ("a b", "neither a word")):
            refused(self, FULL.replace('form = "note/<id>"', f"form = {json.dumps(form)}"), f"links[0].form: ")
            with self.assertRaises(ValueError) as ctx:
                links.form(form)
            self.assertIn(says, str(ctx.exception))
        refused(self, FULL.replace('form = "file/<path...>"', 'form = "note/<id>"'), "links: a form given twice")
        refused(self, FULL.replace('form = "note/<id>"', 'form = "note/<id>"\nopens = "x"'), "links[0].opens: not a key")
        refused(self, without(FULL, '[panel]\nentry = "panel/index.html"\n').replace('handled_by = "panel"\n', "")
                .replace('[[handles]]\nintent = "open-file"\ntypes = ["text/markdown", "text/*"]\n', ""),
                "links: an app opens links in its panel")


class EventsTest(unittest.TestCase):
    """What an app inserts for agents, in the shapes ag's policies read (proactive_context_manager/events.py)."""

    def test_a_context_stream_and_an_environment_update_as_ag_makes_them(self):
        c = events.context_stream("Notes", "the user", "pinned it", timestamp=5.0, id="p1")
        self.assertEqual(c, {"type": "context_stream", "id": "p1", "text": "the user in Notes: pinned it",
                             "payload": {"stream": "Notes", "author": "the user", "text": "pinned it", "timestamp": 5.0}})
        u = events.environment_update("/w/a.md", "saved by the user", source="notes")
        self.assertEqual((u["text"], u["payload"]["source"]), ("/w/a.md: saved by the user", "notes"))
        self.assertIsInstance(u["payload"]["timestamp"], float)               # now, where none was given

    def test_what_is_not_in_the_shape(self):
        for bad in ({"type": "notes.x", "payload": {}}, {"type": "context_stream", "payload": "x"},
                    {"type": "context_stream", "payload": {"stream": "", "author": "a", "text": "t"}},
                    {"type": "environment_update", "payload": {"subject": "s", "what": 3}}):
            with self.assertRaises(ValueError):
                events.checked(bad)


if __name__ == "__main__":
    unittest.main()
