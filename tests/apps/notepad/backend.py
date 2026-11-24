"""The test app's backend, written with galaxia_app and run as a process of its own (app.toml's `[backend] command`):
`add` keeps a note as an event and tells the open panels; an agent attached is told what the notepad holds, and the
panels who is attached now (`{"agents": [...]}`); its panel's `remind` notifies the user a few seconds later (the panel
closed meanwhile, or the page left: what a notification is for); `ticks` answers with a stream, a few server-sent
events; `export` writes the notes to a file in its data folder and answers with that file, which the dashboard serves
(Response.file_at: ranges and all); `peek?path=` answers with whatever file it is asked for -- which the dashboard
serves only from the folders the app may serve."""
import os
import threading
import time

from galaxia_app import App, GalaxiaError, Response, ToolResult
from galaxia_app.events import context_stream


class Notepad(App):
    def start(self, galaxia):
        super().start(galaxia)
        galaxia.instances.on_open(self.opened)
        galaxia.tools.handle("add", self.add)
        galaxia.agents.on_attached(self.attached)
        galaxia.agents.on_detached(self.detached)
        galaxia.requests.handle(self.request)

    def opened(self, here, args):
        name = (here.instance.folder or "").rstrip("/").rsplit("/", 1)[-1]
        return {"title": name or "Notepad"}

    def add(self, here, args, caller):
        text = str(args.get("text") or "").strip()
        if not text:
            return ToolResult.error("notepad_add takes the note's `text`")
        here.events.insert([{"type": "notepad.added", "payload": {"text": text},
                             "properties": {"by": caller.channel or "user"}}])
        here.panels.tell({"said": f"kept: {text}"})
        return f"kept: {text}"

    def attached(self, here, channel):
        notes = [e["payload"]["text"] for e in here.events.read(["notepad.added"])]
        said = "The notepad is empty." if not notes else "The notepad holds: " + "; ".join(notes)
        here.events.insert([context_stream("Notepad", "the notepad", said)], channel=channel)
        here.panels.tell({"agents": here.agents.attached()})

    def detached(self, here, channel):
        here.panels.tell({"agents": here.agents.attached()})

    def request(self, here, req):
        if req.path == "count" and here is not None:
            return {"notes": len(here.events.read(["notepad.added"]))}
        if req.path == "ticks":
            return Response.events(ticks(min(max(int(req.query.get("n") or 3), 0), 50)))
        if req.path == "remind" and req.method == "POST" and here is not None:
            after = min(max(float(req.query.get("after") or 5), 0.0), 60.0)
            text = str(req.query.get("text") or "").strip()

            def ring():
                try:
                    here.notices.send("A reminder from your notepad", text or "You asked to be reminded.",
                                      show=["ag", "system"], where={"note": text})
                except GalaxiaError:                          # its instance closed meanwhile
                    pass
            threading.Timer(after, ring).start()
            return {"in": after}
        if req.path == "export" and here is not None:
            notes = [e["payload"]["text"] for e in here.events.read(["notepad.added"])]
            path = os.path.join(self.galaxia.data.folder(), f"{here.instance.id}.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("".join(f"- {n}\n" for n in notes))
            return Response.file_at(path, "text/markdown; charset=utf-8", "notes.md", download=bool(req.query.get("dl")))
        if req.path == "peek":
            return Response.file_at(str(req.query.get("path") or ""))
        return Response(404, b"not found")


def ticks(n):
    """n server-sent events, `tick` {n}, a hundredth of a second apart."""
    for i in range(n):
        time.sleep(0.01)
        yield "tick", {"n": i}
