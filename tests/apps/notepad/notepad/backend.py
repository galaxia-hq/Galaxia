"""Notepad's backend, written with galaxia_app and run as a process of its own (app.toml's `[backend] command`).

- its tool `add` keeps a note as an event, and tells the open panels;
- an agent attached is told what the notepad holds, and the panels who is attached now (`{"agents": [...]}`);
- its panel's requests, each a route: `count` (how many notes, how many panels open), `remind` (a notification a few
  seconds later -- the panel closed meanwhile, or the page left: what a notification is for -- after the user's
  setting), `ticks` (a few server-sent events), `frames` (a stream of frames, each a head and bytes), `export` (the
  notes written to a file in its data folder, which the dashboard serves: ranges and all), `peek?path=` (whatever file
  it is asked for, which the dashboard serves only from the folders the app may serve);
- its settings ([[settings]]: how long a reminder waits, whether the panel tells its agents what the user adds), read
  once and kept as the user changes them (settings.on_change);
- the panels open, kept as each opens and closes (panels.on_open / on_close)."""
import os
import threading
import time

from galaxia_app import App, GalaxiaError, Invalid, Response, ToolResult


class Notepad(App):
    def start(self, galaxia):
        super().start(galaxia)
        self.panels = {}                                   # an instance's id -> its panels open
        self.settings = None                               # its settings, read once, then as the user changes them
        galaxia.instances.on_open(self.opened)
        galaxia.tools.handle("add", self.add)
        galaxia.agents.on_attached(self.attached)
        galaxia.agents.on_detached(self.detached)
        galaxia.panels.on_open(lambda here, panel: self.panels.setdefault(here.instance.id, set()).add(panel))
        galaxia.panels.on_close(lambda here, panel: self.panels.get(here.instance.id, set()).discard(panel))
        galaxia.settings.on_change(self.settings_changed)
        galaxia.requests.get("count", self.count)
        galaxia.requests.post("remind", self.remind)
        galaxia.requests.get("ticks", lambda here, query: Response.events(ticks(_number(query, "n", 3, 0, 50))))
        galaxia.requests.get("frames", lambda here, query: Response.stream(frames(_number(query, "n", 3, 0, 50))))
        galaxia.requests.get("export", self.export)
        galaxia.requests.get("peek", lambda here, query: Response.file_at(str(query.get("path") or "")))

    def opened(self, here, args):
        name = (here.instance.folder or "").rstrip("/").rsplit("/", 1)[-1]
        return {"title": name or "Notepad"}

    # -- its agents

    def add(self, here, args, caller):
        text = str(args.get("text") or "").strip()
        if not text:
            return ToolResult.error("notepad_add takes the note's `text`")
        here.events.insert([{"type": "notepad.added", "payload": {"text": text},
                             "properties": {"by": caller.channel or "user"}}])
        here.panels.tell({"said": f"kept: {text}"})
        return f"kept: {text}"

    def attached(self, here, channel):
        notes = self.notes(here)
        here.agents.tell("The notepad is empty." if not notes else "The notepad holds: " + "; ".join(notes),
                         channel=channel, author="the notepad")
        here.panels.tell({"agents": here.agents.attached()})

    def detached(self, here, channel):
        here.panels.tell({"agents": here.agents.attached()})

    def notes(self, here):
        return [e["payload"]["text"] for e in here.events.read(["notepad.added"])]

    # -- its settings

    def setting(self, name):
        if self.settings is None:
            self.settings = self.galaxia.settings.get()
        return self.settings.get(name)

    def settings_changed(self, settings):
        self.settings = settings

    # -- its panel's requests

    def count(self, here, query):
        return {"notes": len(self.notes(here)), "panels": len(self.panels.get(here.instance.id, ()))}

    def remind(self, here, body, request):
        """{after?, text?} in its body -- or its query, as a link asks -- a notification after `after` seconds (the
        user's setting, by default)."""
        asked = {**request.query, **body}
        after = _number(asked, "after", float(self.setting("remind_after") or 5), 0.0, 60.0)
        text = str(asked.get("text") or "").strip()

        def ring():
            try:
                here.notices.send("A reminder from your notepad", text or "You asked to be reminded.",
                                  show=["ag", "system"], where={"note": text})
            except GalaxiaError:                          # its instance closed meanwhile
                pass
        timer = threading.Timer(after, ring)
        timer.daemon = True                               # (none keeps its process from ending)
        timer.start()
        return {"in": after}

    def export(self, here, query):
        path = os.path.join(self.galaxia.data.folder(), f"{here.instance.id}.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(f"- {n}\n" for n in self.notes(here)))
        return Response.file_at(path, "text/markdown; charset=utf-8", "notes.md", download=bool(query.get("dl")))


def _number(given, key, default, least, most):
    """`given[key]` as a number between `least` and `most`; `default` where it says none. Invalid: not a number."""
    try:
        got = type(default)(given.get(key) if given.get(key) not in (None, "") else default)
    except (TypeError, ValueError):
        raise Invalid(f"{key}: a number, please") from None
    return min(max(got, least), most)


def ticks(n):
    """n server-sent events, `tick` {n}, a hundredth of a second apart."""
    for i in range(n):
        time.sleep(0.01)
        yield "tick", {"n": i}


def frames(n):
    """n frames, each its number and that many bytes, then one with no data: the end."""
    for i in range(n):
        yield {"n": i}, bytes(range(i + 1))
    yield {"done": True}
