"""The test app Shelf's backend (app.toml): a plain program, run as its manifest says (`python -m shelf.backend`) --
an instance per folder it is opened on (one gone, refused), every agent of the group's to use; `show` tells its panels
a file to show; its panel's `listing` read from the shared files (capability docs), and `raw/<path...>` a file under
its folder served from disk, sandboxed (Response.file_at, naming its root); an instance of an app gone taken over
(`takes_over`), any folder, though less than an app that wants it more."""
import os

from galaxia_app import NotFound, Response, connect


def setup(galaxia):
    """Shelf's handlers, registered on `galaxia`."""

    @galaxia.instances.on_open
    def opened(here, args):
        folder = here.instance.folder
        if folder and not os.path.isdir(folder):          # a folder gone: nothing to show (an instance left waiting)
            raise NotFound(f"{folder}: no such folder")
        name = (folder or "").rstrip("/").rsplit("/", 1)[-1]
        return {"title": name or "Shelf"}

    @galaxia.tools.handle("show")
    def show(here, args, caller):
        path, line = str(args.get("path") or ""), args.get("line")
        here.panels.tell({"show": path, "line": line})
        return f"shown: {path}" + (f":{line}" if line else "")

    @galaxia.requests.get("listing")
    def listing(here, query):
        if here is None:
            raise NotFound("which shelf? (its gatherer and instance)")
        folder = query.get("dir") or here.instance.folder or "/"
        return here.docs.listing(folder, here.instance.folder or folder)

    @galaxia.requests.get("raw/<path...>")
    def raw(here, query, path):
        if here is None:
            raise NotFound("which shelf? (its gatherer and instance)")
        return Response.file_at("/" + path.lstrip("/"), headers={"content-security-policy": "sandbox"},
                                root=here.instance.folder or "/")

    galaxia.takes_over(lambda instance: 1)


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
