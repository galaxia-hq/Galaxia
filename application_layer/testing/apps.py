"""Apps installed for a test; and what Galaxia's own tests of its Python server, run in their process, drive its host
with (`insert_here`) -- never the harness's Platform, a process of its own.

    installed(folders, into)      a folder holding each app folder (a link to it, under its app's name): what
                                  GALAXIA_APPS_PATH names, so a platform finds those apps as installed
    write_app(root, name, toml, backend, panel)   an app's folder written: app.toml, its backend, a panel's page
    insert_here(...)              what the host writes through `ag home insert`, run in this process on the test's home
                                  (an AppHost's `write`: the platform runs ag as a command; a test needs none)
    until(test, seconds)          `test()` true within `seconds` (polled), as a test waits on another thread or process"""

import gc
import json
import os
import tempfile
import threading
import time
import unittest.mock
import warnings
from typing import Callable, Iterable, Optional

from galaxia_interface.manifest import load


def installed(folders: Iterable[str], into: Optional[str] = None) -> str:
    """A folder holding a link to each app folder in `folders`, named after its app (its manifest's name): what
    GALAXIA_APPS_PATH names, so a platform finds them installed. `into`: where (default: a new temporary folder)."""
    into = into or tempfile.mkdtemp(prefix="galaxia-apps-")
    os.makedirs(into, exist_ok=True)
    for folder in folders:
        folder = os.path.abspath(folder)
        name = load(folder).name
        at = os.path.join(into, name)
        if os.path.lexists(at):
            os.remove(at)
        os.symlink(folder, at)
    return into


def write_app(root: str, name: str, toml: str, backend: Optional[str] = None, panel: Optional[str] = None,
              backend_file: str = "backend.py") -> str:
    """App `name`'s folder under `root`: its app.toml `toml`, its backend's file (`backend`, if given) and its panel's
    page (`panel`; a bare page if none) -> the folder."""
    folder = os.path.join(root, name)
    os.makedirs(os.path.join(folder, "panel"), exist_ok=True)
    with open(os.path.join(folder, "app.toml"), "w") as fh:
        fh.write(toml)
    if backend is not None:
        with open(os.path.join(folder, backend_file), "w") as fh:
            fh.write(backend)
    with open(os.path.join(folder, "panel", "index.html"), "w") as fh:
        fh.write(panel if panel is not None else f"<!doctype html><title>{name}</title>")
    return folder


from galaxia.core.log.writes import plain_type as _plain_type  # noqa: E402 - an event type as plain data

_INSERTING = threading.Lock()


def insert_here(gatherer: str, properties: dict, events: list, types: list) -> None:
    """What `ag home insert` does, run here: ag's own code, on the test's home, the types (the platform's EventTypeSpecs, app_events.py)
    given as the JSON ag takes -- what it prints kept from its module's `print` alone. Never outside a temporary folder:
    a host's write landing after a test put the home back (its tearDown run, the write still queued) would otherwise go
    to the real home -- dropped instead."""
    import galaxia.agents.context.home.__main__ as home_module
    from galaxia.agents.context.store import paths
    home = os.path.realpath(paths.HOME or "")
    if not home.startswith(os.path.realpath(tempfile.gettempdir()) + os.sep):
        return
    said = []
    with _INSERTING, unittest.mock.patch.object(home_module, "print", create=True,
                                                new=lambda *a, **k: said.append(" ".join(map(str, a)))):
        try:
            code = home_module.main(["insert", gatherer, "--properties", json.dumps(properties), "--types",
                                     json.dumps([_plain_type(t) for t in types]), "--events", json.dumps(events)])
        finally:
            with warnings.catch_warnings():               # the command's database, which it leaves to its process's
                warnings.simplefilter("ignore", ResourceWarning)   # end: let go here, not in another test's middle
                gc.collect()
    if code:
        raise RuntimeError("\n".join(said))


def until(test: Callable[[], object], seconds: float = 10.0, every: float = 0.05) -> bool:
    """Whether `test()` comes true within `seconds`, asked every `every`."""
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(every)
    return bool(test())


__all__ = ["installed", "write_app", "insert_here", "until"]
