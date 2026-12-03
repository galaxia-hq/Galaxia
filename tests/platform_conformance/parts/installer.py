"""installer/: which apps are installed -- found, staged, installed from a folder, updated, uninstalled; the catalog;
the agents' requests to install (application_layer/installer/ (finding.py, installing.py), app_catalog.py,
api/app_catalog.py's routes, apps/manage_apps.py's calls; `galaxia apps install|uninstall`).

Rules held: the catalog -- every app installed, what it gives agents and costs them, what it may do, where it came
from, its windows open; the folders that could not load; those to install -- by the route and by apps.catalog alike;
a folder staged (what it is, its id), discarded; staged and installed, then in the catalog; uninstalled, its windows
closed, gone from the catalog; a staging that is no app refused; an agent's install asked of the user."""

import os
import shutil


def _copy(s, name: str) -> str:
    """The test app Notepad copied to a folder of the test's, named `name`."""
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "apps", "notepad")
    dest = os.path.join(s.tmp, "src", name)
    shutil.copytree(src, dest)
    toml = os.path.join(dest, "app.toml")
    with open(toml) as fh:
        text = fh.read().replace('name = "notepad"', f'name = "{name}"', 1).replace('"notepad.', f'"{name}.')
    with open(toml, "w") as fh:
        fh.write(text)
    return dest


def scenario_the_catalog(s):
    """GET /api/apps/catalog; apps.catalog the same."""
    s.http("GET", "/api/apps/catalog")
    s.page("apps.catalog", {})


def scenario_staged_discarded_installed_uninstalled(s):
    """A folder staged and discarded; staged and installed; in the catalog; uninstalled."""
    folder = _copy(s, "jotter")
    _, staged = s.http("POST", "/api/apps/stage", {"source": folder})
    s.http("POST", "/api/apps/discard", {"id": (staged or {}).get("id")})
    _, staged = s.http("POST", "/api/apps/stage", {"source": folder}, label="staged again")
    s.http("POST", "/api/apps/install", {"id": (staged or {}).get("id")})
    _, got = s.http("GET", "/api/apps/catalog", label="the catalog after")
    s.saw("installed", sorted(a["name"] for a in (got or {}).get("installed") or []))
    s.http("POST", "/api/apps/uninstall", {"name": "jotter"})
    s.http("POST", "/api/apps/uninstall", {"name": "jotter"}, label="again")


def scenario_what_it_refuses(s):
    """A staging of a folder that is no app, of none; an install of no staging."""
    os.makedirs(os.path.join(s.tmp, "empty"), exist_ok=True)
    s.http("POST", "/api/apps/stage", {"source": os.path.join(s.tmp, "empty")}, label="no app.toml")
    s.http("POST", "/api/apps/stage", {"source": ""}, label="no source")
    s.http("POST", "/api/apps/install", {"id": "nope"}, label="no such staging")


def scenario_an_agent_asks(s):
    """An agent's install asked of the user (`galaxia apps install` from an agent): a request waiting."""
    folder = _copy(s, "scrawl")
    _, staged = s.http("POST", "/api/apps/stage", {"source": folder})
    s.http("POST", "/api/apps/install", {"id": (staged or {}).get("id"), "actor": "c1"})
    s.http("GET", "/api/apps/requests")
