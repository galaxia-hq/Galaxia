"""Galaxia's own folder of a home, <home>/galaxia/ (DESIGN.md, "The end", step 13a), and what the application keeps in
it -- apart from actor-gatherer's dashboard, which may share the home and keeps its own in <home>/dashboard.db and
<home>/dashboard/:

    galaxia.db            the reader's records of groups and agents: saved, seen, avatars, tasks, hiding, titles
                          (store.py)
    app_settings.json     what the reader chose for each app on the Apps page (app_settings.py)
    app_schedules.json    the apps' schedules: when each last ran, what waits (app_schedules.py)
    app_ports.json        each app's panel's port (app_ports.py)
    desktop-token         the desktop app's link's secret (desktop.py; frontend/desktop/src/browsers.ts reads it)
    uploads/*             images pasted or dropped into a message box, named in the message by path (`save_upload`)
    address.json          where the dashboard that last started on this home listens: {url, pid, host, cwd} -- what
                          `python -m application_layer.server.restart` (restart.py) stops and starts again
    logs/restart.log      `python -m application_layer.server.restart`'s
    test_schedules.json   the apps' schedules as a test looks at them (api/test_control.py)
    apps/, first_run.json the apps installed and the home's first run (application_layer/installer)

and, not the application's: agent_layer/, the agent layer's own (its database, its files: home_kit's own.py), which the
application never opens; desktop/, the desktop app's profile (frontend/desktop/src/profile.ts).

The home is the agent layer's (agent_layer.api.where: AG_HOME's, else ~/.ag, or the one it was pointed at): what the
application needs of the agent layer's side of the home -- ag's files, the agent layer's own folder -- comes through
AgentAPI, never from its files.

`<home>/dashboard/address.json` is no longer written: it is actor-gatherer's dashboard's address, which its `ag dashboard
restart`, and `ag actors` outside an agent, read. The agents Galaxia runs are told its address (AG_DASHBOARD); Galaxia's
copy of ag, outside an agent, reads this folder's (`ag actors`, agapps, `ag home merge`'s check)."""

import base64
import json
import os
import uuid
from typing import Optional

from agent_layer.api import where
from application_layer.installer import finding

OWN = finding.OWN                       # Galaxia's own folder of a home
DATABASE = "galaxia.db"
SETTINGS = "app_settings.json"
SCHEDULES = "app_schedules.json"
PORTS = "app_ports.json"
TOKEN = "desktop-token"
UPLOADS = "uploads"
ADDRESS = "address.json"
LOGS = "logs"
TEST_SCHEDULES = "test_schedules.json"

def home() -> str:
    return where.home()


def folder() -> str:
    return os.path.join(home(), OWN)


def database() -> str:
    return os.path.join(folder(), DATABASE)


def settings_file() -> str:
    return os.path.join(folder(), SETTINGS)


def schedules_file() -> str:
    return os.path.join(folder(), SCHEDULES)


def ports_file() -> str:
    return os.path.join(folder(), PORTS)


def token_file() -> str:
    return os.path.join(folder(), TOKEN)


def address_file() -> str:
    return os.path.join(folder(), ADDRESS)


def logs_folder() -> str:
    return os.path.join(folder(), LOGS)


def test_schedules_file() -> str:
    return os.path.join(folder(), TEST_SCHEDULES)


def _write(path: str, value) -> None:
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(value, fh, indent=1)
    os.replace(tmp, path)


# -- what the page and its message boxes keep

IMAGE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}


def save_upload(mime: str, data: str) -> dict:
    """An image pasted or dropped into a message box (`data`, base64), saved where the agent can read it: {path}."""
    ext = IMAGE_TYPES.get(mime)
    if ext is None:
        raise ValueError(f"unsupported image type: {mime or 'unknown'}")
    where_to = os.path.join(folder(), UPLOADS)
    os.makedirs(where_to, exist_ok=True)
    path = os.path.join(where_to, uuid.uuid4().hex + ext)
    with open(path, "wb") as fh:
        fh.write(base64.b64decode(data, validate=True))
    return {"path": path}


# -- where the dashboard listens

def write_address(url: str, host: Optional[str] = None) -> Optional[str]:
    """`url` kept as where this dashboard listens (address_file), with this process, the address it was asked to listen
    on (`host`: url names 127.0.0.1 for 0.0.0.0) and its working directory (where new actors start), for
    restart.py to start it again as it was: the file, or None where it could not be written."""
    path = address_file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _write(path, {"url": url, "pid": os.getpid(), "host": host, "cwd": os.getcwd()})
        return path
    except OSError:
        return None


def forget_address(path: str, url: Optional[str]) -> None:
    """The address file taken away, if it still names this dashboard (`url`, this process): not another's since."""
    try:
        with open(path, encoding="utf-8") as fh:
            kept = json.load(fh)
        if kept.get("url") == url and kept.get("pid") == os.getpid():
            os.remove(path)
    except (OSError, ValueError, AttributeError):
        pass


def serves(url: str, timeout: float = 10) -> bool:
    """Whether the server at `url` (ending in "/") is a dashboard of this home: its /api/home says so, as the desktop app
    tells its own (frontend/desktop/src/dashboard.ts)."""
    import urllib.request
    try:
        with urllib.request.urlopen(url + "api/home", timeout=timeout) as answer:
            return json.load(answer).get("home") == home()
    except (OSError, ValueError, AttributeError):
        return False


def alive(pid) -> bool:
    """Whether a process with `pid` runs now: signal 0 asks, sending nothing. On Windows, where a signal ends the
    process, it is taken to run."""
    try:
        pid = int(pid)
    except (ValueError, TypeError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:                  # it runs, as another user
        return True
    return True

