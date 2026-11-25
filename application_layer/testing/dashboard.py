"""A dashboard running in the test's process, on the test's home (home.py), with the given app folders installed -- and
none of the apps that came with Galaxia, unless asked -- as an app's own tests run it.

    with Dashboard(apps=["path/to/my-app"]) as d:      # in a HomeBase test: its home is the one served
        inst = d.open("my_app", "g", folder)           # an instance opened, as the page opens one
        d.get("/api/apps")                             # the dashboard's own routes, as its page asks them (JSON)
        d.app_get("my_app", inst, "count")             # its backend's /api/<path>, on its own origin
        d.panel_tool("my_app", inst, "picked", {})     # a tool its panel answers, called as agent c1 (a Panel answers)
        d.set_settings("my_app", color="blue")         # its settings, as the Apps page sets them
        d.desktop_token()                              # what the desktop app connects to /api/desktop with
        d.host                                         # the apps' host (app_host.AppHost): instances, attach, call...

Its writes go through ag's own code in this process (apps.insert_here), not a command. Stopped -- its server, its apps'
processes -- by `close()`, or leaving the `with`, or (`d.within(test)`) before the HomeBase test's home goes."""

import http.client
import json
import os
import threading
import unittest.mock
from typing import Any, Iterable, Optional, Tuple

from .apps import insert_here, installed


class Dashboard:
    """(module doc) `apps`: app folders installed (AG_APPS_PATH); `builtins`: the apps that came with Galaxia found
    too; `live_updates`: its streams woken by the home's changes, not by their keep-alive alone."""

    def __init__(self, apps: Iterable[str] = (), builtins: bool = False, live_updates: bool = False):
        from application_layer.app_kit import finding
        from application_layer.dashboard import app_host, server
        self._patches = [unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: installed(list(apps))})]
        if not builtins:
            self._patches.append(unittest.mock.patch.object(finding, "BUILTIN", ""))
        for p in self._patches:
            p.start()
        try:
            self.httpd = server.serve("127.0.0.1", 0, live_updates=live_updates)
        except BaseException:
            self._undo()
            raise
        self.httpd.app_host._write_fn = insert_here
        self.host = self.httpd.app_host
        self.port = self.httpd.server_port
        self.url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.httpd.serve_forever, name="galaxia-test-dashboard", daemon=True)
        self._thread.start()
        self._closed = False

    def within(self, test: Any) -> "Dashboard":
        """Closed before a HomeBase test's home goes (its `before_home_goes`)."""
        test.before_home_goes(self.close)
        return self

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.host.close()
        finally:
            self._undo()

    def _undo(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._patches = []

    def __enter__(self) -> "Dashboard":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- the dashboard's own routes, as its page asks them

    def ask(self, method: str, path: str, body: Any = None, port: Optional[int] = None,
            headers: Optional[dict] = None) -> Tuple[int, Any, dict]:
        """(status, its answer -- JSON parsed, else bytes -- its headers) of a request to the dashboard (or `port`)."""
        port = port or self.port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        raw = body if isinstance(body, (bytes, bytearray)) else (json.dumps(body).encode() if body is not None else None)
        conn.request(method, path, raw, {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json",
                                         **(headers or {})})
        r = conn.getresponse()
        data = r.read()
        got_headers = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        if "json" in got_headers.get("content-type", ""):
            data = json.loads(data or b"null")
        return r.status, data, got_headers

    def get(self, path: str) -> Any:
        status, got, _ = self.ask("GET", path)
        if status >= 400:
            raise AssertionError(f"GET {path}: {status} {got!r}")
        return got

    def post(self, path: str, body: Any = None) -> Any:
        status, got, _ = self.ask("POST", path, body if body is not None else {})
        if status >= 400:
            raise AssertionError(f"POST {path}: {status} {got!r}")
        return got

    # -- the apps

    def origin(self, app: str) -> str:
        """App `app`'s panel's origin: http://127.0.0.1:<its own port>."""
        return self.host.origin(app)

    def open(self, app: str, group: str, folder: Optional[str] = None, channel: Optional[str] = None) -> Any:
        """An instance of `app` in `group`, opened as the page opens one (POST /api/apps/open): its Instance."""
        got = self.post("/api/apps/open", {"app": app, "gatherer": group, "folder": folder,
                                           **({"channel": channel} if channel else {})})
        return self.host.instance(group, got["id"], app)

    def app_ask(self, app: str, instance: Any, method: str, path: str, body: Any = None,
                headers: Optional[dict] = None, origin: Optional[str] = None) -> Tuple[int, Any, dict]:
        """Its backend's /api/<path> for `instance` (None: none), on the app's own origin, as its panel asks it."""
        port = int(self.origin(app).rsplit(":", 1)[1])
        where = f"/api/w/{instance.gatherer}/{instance.id}/{path}" if instance is not None else f"/api/{path}"
        return self.ask(method, where, body, port, {"Origin": origin if origin is not None else self.origin(app),
                                                     **(headers or {})})

    def tool(self, app: str, instance: Any, tool: str, args: Optional[dict] = None, caller: Optional[str] = "c1",
             panel: Optional[str] = None) -> dict:
        """Its tool `tool` called as agent `caller` -- one that may use the instance; None: the user, from its panel
        (`panel`: that panel's id) -- as the tools' gateway calls it: MCP's result, {content, isError}. A tool its panel
        answers waits for an open panel's answer (panel_tool)."""
        from application_layer.app_kit import Caller
        who = Caller(channel=caller, gatherer=instance.gatherer, panel=panel)
        return self.host.call(app, instance, tool, dict(args or {}), who, from_panel=caller is None).to_dict()

    def panel_tool(self, app: str, instance: Any, tool: str, args: Optional[dict] = None, caller: str = "c1",
                   wait: Optional[float] = None) -> dict:
        """A tool its panel answers (`handled_by = "panel"`), called as agent `caller`: asked of the instance's open
        panels -- a browser's, or a Panel of the test's answering it (`p.handle("panel_tool", fn)` and `with
        p.serving():`) -- the first answer MCP's result, {content, isError}. `wait`: how long a panel is waited for (the
        host's own, 30 s, by default)."""
        if wait is not None:
            self.host.page_wait = wait
        return self.tool(app, instance, tool, args, caller)

    def set_settings(self, app: str, **values: Any) -> dict:
        """Its settings set as the Apps page sets them (POST /api/apps/settings): checked, kept, its backend and its
        open panels told -> all of them now. AssertionError: refused."""
        return self.post("/api/apps/settings", {"app": app, "settings": values})["settings"]

    def desktop_token(self) -> str:
        """What the desktop app proves itself with as it connects to the dashboard's /api/desktop (the home's token,
        which it reads from the home): for a test playing the desktop app's link to an app asking `native_view`."""
        from application_layer.dashboard import desktop
        return desktop.app_token()

    def app_get(self, app: str, instance: Any, path: str, headers: Optional[dict] = None) -> Any:
        status, got, _ = self.app_ask(app, instance, "GET", path, headers=headers)
        if status >= 400:
            raise AssertionError(f"{app} GET {path}: {status} {got!r}")
        return got


__all__ = ["Dashboard"]
