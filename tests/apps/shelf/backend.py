"""The test app Shelf's backend (app.toml), written with galaxia_app and run as a process of its own: an instance per
folder it is opened on (one gone, refused), every agent of the group's to use; `show` tells its panels a file to show;
its panel's `listing` read from the shared files (capability docs); an instance of an app gone taken over
(`takes_over`), any folder, though less than an app that wants it more."""
import os

from galaxia_app import App, NotFound, Response


class Shelf(App):
    def start(self, galaxia):
        super().start(galaxia)
        galaxia.instances.on_open(self.open)
        galaxia.tools.handle("show", self.show)
        galaxia.requests.handle(self.request)
        galaxia.takes_over(lambda instance: 1)

    def open(self, here, args):
        folder = here.instance.folder
        if folder and not os.path.isdir(folder):          # a folder gone: nothing to show (an instance left waiting)
            raise NotFound(f"{folder}: no such folder")
        name = (folder or "").rstrip("/").rsplit("/", 1)[-1]
        return {"title": name or "Shelf"}

    def show(self, here, args, caller):
        path, line = str(args.get("path") or ""), args.get("line")
        here.panels.tell({"show": path, "line": line})
        return f"shown: {path}" + (f":{line}" if line else "")

    def request(self, here, req):
        if req.path == "listing" and here is not None:
            folder = req.query.get("dir") or here.instance.folder or "/"
            return here.docs.listing(folder, here.instance.folder or folder)
        return Response(404, b"not found")
