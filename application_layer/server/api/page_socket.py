"""The page's own connection to the server (DESIGN.md, "The end"; its plan's step 3): one WebSocket from the
platform's page, on its own origin, at PATH -- `/_galaxia/ws`, where a panel's is on its app's origin -- carrying the
same messages a panel's does (galaxia_interface's protocol: panel_socket.py's ProtocolSocket, the panel kit's and the
page's @galaxia/protocol Connection), dispatched by the one dispatcher and capability check every app's call goes
through (apps/calls.py's `serve`, apps/capabilities.py's `check`), as a principal of its own: the compositor
(apps/compositor.py) -- Galaxia's own, trusted as a first party app: the system tier's calls and the public calls that
need no instance, bound to no instance unless a call names one. The page's `galaxia` object is made over it
(frontend/compositor/src/core/galaxia/galaxia.ts), so a feature of the page written against it is written as a first party
panel is: moving it into a frame is a change of transport, not a rewrite.

Checked as the page's own routes are: only the platform's own page (`own_page`: from the page's origin -- a browser
always says where a page is -- to this host as named, not a name rebound to it); else closed before it is accepted. Nothing of an app's origin reaches it (api/apps.py's `Origins` answers those)."""

from typing import Any, List
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket

from ..apps import compositor
from .common import named_here
from .panel_socket import PATH, ProtocolSocket

router = APIRouter()


def own_page(ws: WebSocket) -> bool:
    """Whether the socket is the platform's own page's: from its origin (a browser always says where a page is), to
    this host as named (not a name rebound to it)."""
    origin, host = ws.headers.get("origin"), ws.headers.get("host") or ""
    return bool(origin) and urlsplit(origin).netloc == host and named_here(host, ws.app.state.server)


class PageSocket(ProtocolSocket):
    """The page's connection: the compositor's calls, served as compositor.PRINCIPAL makes them; an editor of the
    shared files of its own (`page:<id>`), as a panel's is."""

    what = "page"

    def __init__(self, ws: WebSocket, host: Any):
        super().__init__(ws, host, compositor.PRINCIPAL, "page")

    def calls(self) -> List[str]:
        return list(compositor.SERVED)


@router.websocket(PATH)
async def page_socket(ws: WebSocket) -> None:
    """The page's own connection, speaking the apps' protocol: the compositor's calls of the `galaxia` interface (the
    module's docstring says what)."""
    host = getattr(ws.app.state.server, "app_host", None)
    if host is None or not own_page(ws):
        await ws.close(code=1008)                # refused before it opens
        return
    await ws.accept()
    await PageSocket(ws, host).run()
