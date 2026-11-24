"""The test app Scribe's backend (app.toml), written with galaxia_app and run as a process of its own: an instance per
start, on a folder; `write` keeps a line as an event and tells its panels; an agent attached or detached, its panels
told who is attached now; a .scribe file guarded from its agents' own edit tools; a web page or a file handed to its
panel posted back here (`open`), what it was handed kept for a test to read (`opened`); the desktop app's link taken,
what came on it kept (`native`); an instance of an app gone taken over (`takes_over`) where its folder holds a .tex
at the top."""
import json
import os
import threading

from galaxia_app import App, Response, ToolResult


class Scribe(App):
    def start(self, galaxia):
        super().start(galaxia)
        self.lock = threading.Lock()
        self.opened = []                       # what its panels were handed, as they posted it here
        self.native = []                       # what came over the desktop app's link
        galaxia.instances.on_open(self.open)
        galaxia.tools.handle("write", self.write)
        galaxia.agents.on_attached(self.agents)
        galaxia.agents.on_detached(self.agents)
        galaxia.edits.guard(self.guard)
        galaxia.requests.handle(self.request)
        galaxia.native.on_link(self.link)
        galaxia.takes_over(self.takes)

    def open(self, here, args):
        name = (here.instance.folder or "").rstrip("/").rsplit("/", 1)[-1]
        return {"title": name or "Scribe"}

    def write(self, here, args, caller):
        text = str(args.get("text") or "").strip()
        if not text:
            return ToolResult.error("scribe_write takes the line's `text`")
        here.events.insert([{"type": "scribe.wrote", "payload": {"text": text},
                             "properties": {"by": caller.channel or "user"}}])
        here.panels.tell({"said": f"wrote: {text}"})
        return f"wrote: {text}"

    def agents(self, here, channel):
        here.panels.tell({"agents": here.agents.attached()})

    def guard(self, here, path, caller):
        if path.endswith(".scribe"):
            return f"{os.path.basename(path)} is the desk's: change it with scribe_write"
        return None

    def link(self, link):
        """The desktop app's link: a target asked for at once, what comes back kept."""
        link.send(json.dumps({"id": 1, "method": "Target.getTargets", "params": {}}))

        def take(text):
            with self.lock:
                self.native.append(json.loads(text) if text is not None else None)
        return take

    def takes(self, instance):
        folder = instance.folder or ""
        return 2 if os.path.isdir(folder) and any(n.endswith(".tex") for n in os.listdir(folder)) else 0

    def request(self, here, req):
        if req.path == "open" and req.method == "POST":
            got = req.json() or {}
            with self.lock:
                self.opened.append(got)
            if here is not None:
                here.panels.tell({"said": f"opened {got.get('url') or got.get('path') or ''}"})
            return {"done": got.get("url") or got.get("path")}
        if req.path == "opened":
            with self.lock:
                return {"opened": list(self.opened)}
        if req.path == "native":
            with self.lock:
                return {"got": list(self.native)}
        if req.path == "listing" and here is not None:      # the shared files: not its to read (no `docs`)
            return here.docs.listing(here.instance.folder or "/", here.instance.folder or "/")
        return Response(404, b"not found")
