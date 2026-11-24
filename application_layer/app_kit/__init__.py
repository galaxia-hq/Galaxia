"""app_kit: what an app is to the dashboard, and what the apps that run in its process are written against until they
move onto galaxia_app (application_layer/galaxia_app: an app in a process of its own, over its stdin and stdout). An app
is a manifest (its app.toml, read by galaxia_app), a backend (an App subclass here, or a process of its own) and a
panel (a web page the host shows in an iframe). It reaches the rest only through the tools agents call and the events
it puts into the gatherer -- ag's events: its types are ag EventTypes, its pollers ag Pollers, its inserts ag's insert
shape, and ag's policies take them unchanged. It imports the standard library, galaxia_app and ag's contract,
ag.ag_interface, and nothing else of ag or of the dashboard (tests/test_app_kit.py).

    manifest.py   galaxia_app's Manifest: load(folder), parse(data); its Tools, event types (plain data, and ag's made of
                  them: event_types), PollerDefs, Handles, Links, Capabilities;
                  tool_name / split_tool_name (<app>_<tool>)
    backend.py    App (what a backend in the host's process subclasses), Host (what the host gives it), Instance, Caller,
                  ToolResult, Response, AppError
    links.py      links to things in apps, `ag://<app>/<path>`: galaxia_app's
    events.py     what an app inserts for agents to see, in ag's own shapes: galaxia_app's
    docs.py       Docs, Joined: the host's files shared live, for an app that asks `docs` (Host.docs())
    schedules.py  Schedule: an app's [[schedules]], when each is due: galaxia_app's
    tex.py        SyncTeX between a PDF and its TeX source, for an app that builds one (LaTeX, DocWriter)
    signin.py     a site signed in to in a Chrome window of its own, its session read from the window (SignIn)
    finding.py    where apps are: find(home), search_path(home), removed(home), origin(folder, home)
    installing.py an app staged from a folder or git URL, installed into <home>/apps, uninstalled
    venvs.py      an app's own Python environment, made as it is installed when it has dependencies
"""

from . import docs, events, finding, installing, links, notices, schedules, venvs  # noqa: F401
from .backend import App, AppError, Caller, Host, Instance, Response, ToolResult  # noqa: F401 - the package's API
from .manifest import (ACCESS, CAPABILITIES, CONTEXT_TYPES, HOST_PROPERTIES, HOST_RECORDS, HOST_TYPES, INSTANCES,  # noqa: F401
                       OFFERS, RESERVED, INTENTS, NOTICE_TYPES, SHOWS, Agent, Backend, Capabilities, Handles, Manifest, ManifestError,
                       PollerDef, Tool, load, parse, split_tool_name, tool_name)
from .events import context_stream, environment_update  # noqa: F401
from .docs import Docs, Joined  # noqa: F401
from .schedules import Schedule  # noqa: F401
