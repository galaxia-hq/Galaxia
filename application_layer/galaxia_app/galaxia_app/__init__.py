"""galaxia_app: what a Galaxia app is written with. An app runs in its own process and talks to Galaxia only through
this library, over its stdin and stdout (protocol.py); its panel through the panel kit. Both carry the calls
`definition.py` defines once.

    definition      the `galaxia` object's calls and an app's handlers, with what each takes and answers
    protocol        the connection: JSON lines, raw bytes after them, requests both ways, events, streams
    app             App, the `galaxia` object (Galaxia, Here), its handlers, `run`
    errors          GalaxiaError and its kinds: Refused, NotFound, Gone, Invalid
    manifest        an app's app.toml, read and checked, as plain data
    capabilities    what an app may call, by its manifest: `check`, which the dashboard and the fake both use
    testing         FakeGalaxia: an app run against an in-memory Galaxia, recording what it did
    conformance     `python -m galaxia_app.conformance -- <the app's command>`: an app checked against the protocol
    run             `python -m galaxia_app.run module:Class`: an App subclass run as an app's process

Standard library only: an app installs this package and nothing of the dashboard.

    from galaxia_app import App, run

    class Notepad(App):
        def start(self, galaxia):
            galaxia.tools.handle("add", lambda here, args, caller: "kept")

    if __name__ == "__main__":
        run(Notepad)
"""

from .app import (LIBRARY, REGISTERED, UNBOUND, App, Caller, Galaxia, Here, Instance, Link, Request, Response,  # noqa: F401
                  ToolResult, __version__, connect, run)
from .errors import GalaxiaError, Gone, Invalid, NotFound, Refused  # noqa: F401
from .protocol import VERSION as PROTOCOL_VERSION, Stream  # noqa: F401

__all__ = ["App", "Galaxia", "Here", "Instance", "Caller", "ToolResult", "Request", "Response", "Link", "Stream",
           "GalaxiaError", "Refused", "NotFound", "Gone", "Invalid", "run", "connect", "PROTOCOL_VERSION", "LIBRARY",
           "REGISTERED", "UNBOUND", "__version__"]
