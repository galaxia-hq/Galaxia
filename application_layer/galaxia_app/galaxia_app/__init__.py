"""galaxia_app: what a Galaxia app is written with. An app runs in its own process and talks to Galaxia only through
this library, over its stdin and stdout (protocol.py); its panel through the panel kit. Both carry the calls
`definition.py` defines once.

    definition      the `galaxia` object's calls and an app's handlers, with what each takes and answers
    calls           the object's calls, typed: a class per part, generated from the definition (generate.py)
    parts           what each part builds on: its registrations, and the library's own calls (agents.tell, events.on)
    protocol        the connection: JSON lines, raw bytes after them, requests both ways, events, streams
    frames          a stream of {head, data} frames over one HTTP body (Response.stream, the kit's galaxia.stream)
    app             App, the `galaxia` object (Galaxia, Here), its handlers, `run`
    errors          GalaxiaError and its kinds: Refused (and Busy), NotFound, Gone, Invalid
    events          context_stream, environment_update: what an app tells its agents
    manifest        an app's app.toml, read and checked, as plain data
    capabilities    what an app may call, by its manifest: `check`, which the dashboard and the fake both use
    testing         FakeGalaxia: an app run against an in-memory Galaxia, recording what it did
    conformance     `python -m galaxia_app.conformance -- <the app's command>`: an app checked against the protocol
    run             `python -m galaxia_app.run module:Class`: an App subclass run as an app's process

Standard library only: an app installs this package and nothing of the dashboard. Everything an app uses is importable
from here. An app's backend is a plain program:

    from galaxia_app import Invalid, Response, connect

    def setup(galaxia):
        @galaxia.tools.handle("add")
        def add(here, args, caller):
            return "kept"

        @galaxia.requests.get("count")
        def count(here, query):
            return {"notes": 0}

    if __name__ == "__main__":
        galaxia = connect()
        setup(galaxia)
        galaxia.run()

Imported in a process the dashboard started (NAME_ENV in its environment), it takes the protocol's stdin and stdout at
once: a print, from then on, lands in the app's log."""

import os as _os

from .app import (LIBRARY, NAME_ENV, REGISTERED, UNBOUND, App, Caller, Galaxia, Here, Instance, Link,  # noqa: F401
                  Request, Response, ToolResult, __version__, connect, run, take_stdio)
from .errors import Busy, GalaxiaError, Gone, Invalid, NotFound, Refused  # noqa: F401
from .events import context_stream, environment_update  # noqa: F401
from .parts import Follower  # noqa: F401
from .protocol import VERSION as PROTOCOL_VERSION, Stream  # noqa: F401

if _os.environ.get(NAME_ENV):          # a process the dashboard started: the protocol's stdin and stdout taken now,
    take_stdio()                         # before anything is printed (app.py's take_stdio)

__all__ = ["App", "Galaxia", "Here", "Instance", "Caller", "ToolResult", "Request", "Response", "Link", "Stream",
           "Follower", "GalaxiaError", "Refused", "Busy", "NotFound", "Gone", "Invalid", "context_stream",
           "environment_update", "run", "connect", "PROTOCOL_VERSION", "LIBRARY", "REGISTERED", "UNBOUND",
           "__version__"]
