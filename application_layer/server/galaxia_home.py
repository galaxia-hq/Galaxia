"""Galaxia's own folder of a home, <home>/galaxia/ (DESIGN.md, "The end", step 13a), and what the application keeps in
it -- apart from actor-gatherer's dashboard, which may share the home and keeps its own in <home>/dashboard.db and
<home>/dashboard/:

    galaxia.db            the reader's records of groups and agents: saved, seen, avatars, tasks, hiding, titles
                          (store.py)
    app_settings.json     what the reader chose for each app on the Apps page (app_settings.py)
    app_schedules.json    the apps' schedules: when each last ran, what waits (app_schedules.py)
    app_ports.json        each app's panel's port (app_ports.py)
    desktop-token         the desktop app's link's secret (desktop.py; frontend/desktop/src/browsers.ts reads it)
    extracts/             the History view's records of what a group's model made (extracts.py) -- Chat's backend's
                          now (apps/chat/backend), which copied it into its data folder once: removed at the switch
    views/*.js            the reader's own chat views, which the page loads (`view_names`) -- the same: Chat's
                          backend's, <home>/galaxia/apps/chat/data/views/, removed at the switch
    uploads/*             images pasted or dropped into a message box, named in the message by path (`save_upload`)
    address.json          where the dashboard that last started on this home listens: {url, pid, host, cwd} -- what
                          `ag dashboard restart` (restart.py) stops and starts again
    logs/restart.log      `ag dashboard restart`'s
    test_schedules.json   the apps' schedules as a test looks at them (api/test_control.py)
    apps/, first_run.json the apps installed and the home's first run (application_layer/installer)
    copied.json           the mark of what was copied in, once (below)

and, not the application's: agent_layer/, the agent layer's own (its database, its files: home_kit's own.py), which the
application never opens; desktop/ and desktop-copied.json, the desktop app's profile and the mark of its copy
(frontend/desktop/src/profile.ts).

The home is the agent layer's (agent_layer.api.where: AG_HOME's, else ~/.ag, or the one it was pointed at): what the
application needs of the agent layer's side of the home -- ag's files, the agent layer's own folder -- comes through
AgentAPI, never from its files.

What the application kept before in the dashboard's places -- its tables of <home>/dashboard.db, and
<home>/dashboard/'s app_settings.json, app_schedules.json, app_ports.json, extracts/ and views/ -- is COPIED in, once
(`copy_once`): the first time Galaxia runs on a home that is there -- a dashboard as it starts (server.py), before
anything of the application's is read; `ag dashboard --out` -- each one Galaxia's folder does not have yet. Copied,
never moved nor changed: actor-gatherer's dashboard goes on reading its own. Then the mark, copied.json ({at, copied:
[what]}), so that it is never done again, by any process. A read never copies: it finds what is there. Not copied: the desktop token, made anew on first use (the desktop app reads it here); uploads, which
messages name by their path where they are; the address and the logs. A copy that fails is said on stderr, and tried
again by the next process, the mark not written.

`<home>/dashboard/address.json` is no longer written: it is actor-gatherer's dashboard's address, which its `ag dashboard
restart`, and `ag actors` outside an agent, read. The agents Galaxia runs are told its address (AG_DASHBOARD); Galaxia's
copy of ag, outside an agent, reads this folder's (`ag actors`, agapps, `ag home merge`'s check)."""

import base64
import json
import os
import re
import shutil
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Iterator, List, Optional

from agent_layer.api import where
from application_layer.installer import finding

OWN = finding.OWN                       # Galaxia's own folder of a home
DATABASE = "galaxia.db"
SETTINGS = "app_settings.json"
SCHEDULES = "app_schedules.json"
PORTS = "app_ports.json"
TOKEN = "desktop-token"
EXTRACTS = "extracts"
VIEWS = "views"
UPLOADS = "uploads"
ADDRESS = "address.json"
LOGS = "logs"
TEST_SCHEDULES = "test_schedules.json"
MARK = "copied.json"
OLD_DATABASE = "dashboard.db"           # the dashboard's own database, in the home: the application's tables were there
OLD = "dashboard"                       # and its folder, where these were
OLD_FILES = (SETTINGS, SCHEDULES, PORTS)
OLD_FOLDERS = (EXTRACTS, VIEWS)

_lock = threading.Lock()
_copied: set = set()                    # the homes whose copy is done (or was tried), in this process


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


def extracts_folder() -> str:
    return os.path.join(folder(), EXTRACTS)


def views_folder() -> str:
    return os.path.join(folder(), VIEWS)


def address_file() -> str:
    return os.path.join(folder(), ADDRESS)


def logs_folder() -> str:
    return os.path.join(folder(), LOGS)


def test_schedules_file() -> str:
    return os.path.join(folder(), TEST_SCHEDULES)


# -- what was kept before, copied in once

def copy_once(root: Optional[str] = None) -> List[str]:
    """What the application kept before in the home `root` (None: this one) copied into its folder, once (module doc) ->
    what was copied now ([]: nothing, or done before). Nothing while there is no home: nothing of anyone's is there to
    copy."""
    root = root or home()
    with _lock:
        if root in _copied or not os.path.isdir(root):
            return []
        own = os.path.join(root, OWN)
        if os.path.exists(os.path.join(own, MARK)):
            _copied.add(root)
            return []
        try:
            os.makedirs(own, exist_ok=True)
            with _held(os.path.join(own, ".copying")):           # another process's copy waited for, not repeated
                if os.path.exists(os.path.join(own, MARK)):
                    _copied.add(root)
                    return []
                copied = _copy(root, own)
                _write(os.path.join(own, MARK), {"at": time.time(), "copied": copied})
        except Exception as exc:  # noqa: BLE001 - the home stays usable: said, and tried again by the next process
            print(f"galaxia: what {os.path.join(root, OLD)} kept was not copied into {own}: {exc}", file=sys.stderr,
                  flush=True)
            copied = []
        _copied.add(root)
        return copied


def _copy(root: str, own: str) -> List[str]:
    """Each of what was kept before that `own` does not have, copied there -> what was."""
    from . import store                                   # (store.py asks this module where its database is)
    copied = [f"{OLD_DATABASE}: {t}" for t in store.copy_in(os.path.join(root, OLD_DATABASE),
                                                            os.path.join(own, DATABASE))]
    for name in OLD_FILES:
        src, dst = os.path.join(root, OLD, name), os.path.join(own, name)
        if os.path.isfile(src) and not os.path.exists(dst):
            tmp = f"{dst}.{os.getpid()}.tmp"
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
            copied.append(f"{OLD}/{name}")
    for name in OLD_FOLDERS:
        src, dst = os.path.join(root, OLD, name), os.path.join(own, name)
        if os.path.isdir(src) and not os.path.exists(dst):
            tmp = f"{dst}.{os.getpid()}.tmp"
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.copytree(src, tmp, symlinks=True)
            os.rename(tmp, dst)
            copied.append(f"{OLD}/{name}/")
    return copied


@contextmanager
def _held(path: str) -> Iterator[None]:
    """`path` locked for this process (flock), where the system has it."""
    try:
        import fcntl
    except ImportError:                                   # (Windows: one process at a time is the caller's)
        yield
        return
    with open(path, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _write(path: str, value) -> None:
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(value, fh, indent=1)
    os.replace(tmp, path)


# -- what the page and its message boxes keep

IMAGE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}
VIEW_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.js")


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


def view_names() -> List[str]:
    """The reader's own chat views: the .js files in views/, by name; [] when there is none. (With `view_file` and
    `views_folder`, removed at the switch, step 4c: Chat's backend serves them, apps/chat/backend's views.ts.)"""
    d = views_folder()
    return sorted(n for n in os.listdir(d) if VIEW_FILE.fullmatch(n) and os.path.isfile(os.path.join(d, n))) \
        if os.path.isdir(d) else []


def view_file(name: str) -> Optional[str]:
    """The path of the view named `name`, None when it is not one of view_names() (no other path is served)."""
    return os.path.join(views_folder(), name) if name in view_names() else None


# -- where the dashboard listens

def write_address(url: str, host: Optional[str] = None) -> Optional[str]:
    """`url` kept as where this dashboard listens (address_file), with this process, the address it was asked to listen
    on (`host`: url names 127.0.0.1 for 0.0.0.0) and its working directory (where new actors start), for `ag dashboard
    restart` (restart.py) to start it again as it was: the file, or None where it could not be written."""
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

