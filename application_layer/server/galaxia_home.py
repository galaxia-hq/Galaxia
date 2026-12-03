"""Galaxia's home, and what the platform keeps in it (DESIGN.md, "The end": step 13, and Galaxia's own home; step 21's
layout, "Steps 16-21", 3.8). Galaxia's home is its own, apart from the user's own ag and anything else of theirs:
GALAXIA_HOME, else ~/.galaxia, or the one `galaxia --home DIR` names (galaxia.agents.service.where). Laid out:

    config.toml, groups/, plugins/, log.db, agents/
                          the agent layer's and core's (galaxia/core/home.py): its settings, the log, its own folder --
                          which the application reaches through AgentAPI alone
    galaxia.db            the reader's records of groups and agents: saved, seen, avatars, tasks, hiding, titles
                          (store.py)
    app_settings.json     what the reader chose for each app on the Apps page (app_settings.py)
    app_schedules.json    the apps' schedules: when each last ran, what waits (app_schedules.py)
    app_ports.json        each app's panel's port (app_ports.py)
    uploads/*             images pasted or dropped into a message box, named in the message by path (`save_upload`)
    logs/                 restart.log (`galaxia restart`'s), desktop.log (a platform the desktop app started), and core's
                          processes' logs (the supervisor's, the services', the platform's)
    test_schedules.json   the apps' schedules as a test looks at them (api/test_control.py)
    apps/                 the apps installed (application_layer/installer: finding.py's `apps_dir`), each <name>/ with
                          its data folder (data/), its process's log, its own Python environment
    first_run.json        the home's first run (application_layer/installer/first_run.py)
    run/                  what a running home has (core's): the services' sockets, and the platform's --
      address.json        where the platform serving the home listens: {url, pid, host, cwd} -- what `galaxia stop`,
                          `restart` and `status` find it by (galaxia/cli/restart.py), and `galaxia actors`, `apps`, `tasks`,
                          `groups` and agapps outside an agent (written as it starts, removed as it stops)
      desktop-token       the desktop app's link's secret (desktop.py; frontend/desktop/src/browsers.ts reads it)
    desktop/              the desktop app's profile (frontend/desktop/src/profile.ts)

What the application needs of the agent layer's side of the home comes through AgentAPI, never from its files. The
agents Galaxia runs are told its address (GALAXIA_PLATFORM)."""

import base64
import json
import os
import uuid
from typing import Optional

from galaxia.agents.service import where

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
    """Galaxia's home: its folder."""
    return where.home()


def database() -> str:
    return os.path.join(home(), DATABASE)


def settings_file() -> str:
    return os.path.join(home(), SETTINGS)


def schedules_file() -> str:
    return os.path.join(home(), SCHEDULES)


def ports_file() -> str:
    return os.path.join(home(), PORTS)


def token_file() -> str:
    return os.path.join(home(), "run", TOKEN)


def address_file() -> str:
    return os.path.join(home(), "run", ADDRESS)


def logs_folder() -> str:
    return os.path.join(home(), LOGS)


def test_schedules_file() -> str:
    return os.path.join(home(), TEST_SCHEDULES)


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
    where_to = os.path.join(home(), UPLOADS)
    os.makedirs(where_to, exist_ok=True)
    path = os.path.join(where_to, uuid.uuid4().hex + ext)
    with open(path, "wb") as fh:
        fh.write(base64.b64decode(data, validate=True))
    return {"path": path}


# -- where the platform listens

def write_address(url: str, host: Optional[str] = None) -> Optional[str]:
    """`url` kept as where this platform listens (address_file), with this process, the address it was asked to listen
    on (`host`: url names 127.0.0.1 for 0.0.0.0) and its working directory (where new actors start), for
    galaxia/cli/restart.py to start it again as it was: the file, or None where it could not be written."""
    path = address_file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _write(path, {"url": url, "pid": os.getpid(), "host": host, "cwd": os.getcwd()})
        return path
    except OSError:
        return None


def forget_address(path: str, url: Optional[str]) -> None:
    """The address file taken away, if it still names this platform (`url`, this process): not another's since."""
    try:
        with open(path, encoding="utf-8") as fh:
            kept = json.load(fh)
        if kept.get("url") == url and kept.get("pid") == os.getpid():
            os.remove(path)
    except (OSError, ValueError, AttributeError):
        pass


def serves(url: str, timeout: float = 10) -> bool:
    """Whether the server at `url` (ending in "/") is the platform of this home: its /api/home says so, as the desktop
    app tells its own (frontend/desktop/src/platform.ts)."""
    import urllib.request
    try:
        with urllib.request.urlopen(url + "api/home", timeout=timeout) as answer:
            return json.load(answer).get("home") == home()
    except (OSError, ValueError, AttributeError):
        return False
