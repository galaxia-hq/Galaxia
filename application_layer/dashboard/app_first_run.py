"""A home's first run (DESIGN.md, "Apps: plan" E): the apps of Galaxia's index marked `default` -- Galaxia comes with no
app of its own -- installed from git in the background as the dashboard starts on a home that never had them, the
dashboard usable at once; the Apps page shows each one installing, installed, or failed with why (no network, no access
to a private repository: installing.py's `git_failed`), with a retry.

The home's mark, <home>/galaxia/first_run.json -- {"done": <when>, "apps": {name: {state, error, at}}} -- is written once
every default was tried, whatever came of each, so an app the user uninstalls after is never installed again, and one
that failed stays so (on the Apps page, with its retry) until the user retries it. A default found already (installed by
hand, or on AG_APPS_PATH) counts as installed. A dashboard stopped before every default was tried tries them again at its
next start: those installed by then are found. What an app kept before, in <home>/apps/<name>/data (from when it came
with Galaxia, or actor-gatherer's app of its name), is copied into its data folder as it first asks for it (installing.py's
`data_folder`).

Only `ag dashboard` runs it (__main__.py: `serve(first_run=True)`, as `python -m application_layer.dashboard` and a
restart do); a dashboard a test makes with server.serve never does. Galaxia's test harness reads no index
(GALAXIA_APPS_INDEX empty), nor do Galaxia's tests that start `python -m application_layer.dashboard`, nor its browser
tests: none reaches the apps' repositories.

    FirstRun(host, told)    one dashboard's (`told`: the page told of each change)
      .start()              the defaults not tried yet installed, one after another, in a thread of its own -- unless
                            the home has its mark
      .retry(name)          an app of the index installed now as a default is, in the same thread (the Apps page's
                            Retry of one that failed) -> its state
      .states()             {name: {state: "waiting" | "installing" | "installed" | "failed", error}}: this run's, and
                            those the mark kept"""

import json
import os
import threading
import time
from typing import Callable, Dict, List, Optional

from application_layer.app_kit import finding, installing
from application_layer.app_kit.installing import InstallError

from home_kit import home

MARK = "first_run.json"


def mark_path(root: Optional[str] = None) -> str:
    return os.path.join(root or home.HOME, finding.OWN, MARK)


def read_mark(root: Optional[str] = None) -> dict:
    """The home's mark ({} if it has none, or it can't be read)."""
    try:
        with open(mark_path(root), encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


class FirstRun:
    def __init__(self, host, told: Optional[Callable[[], None]] = None):
        self.host = host
        self.told = told
        self.lock = threading.Lock()
        self._states: Dict[str, dict] = {}
        self._queue: List[dict] = []
        self._thread: Optional[threading.Thread] = None
        self._first: Optional[List[str]] = None       # the defaults this run tries: the mark written once all were

    def states(self) -> Dict[str, dict]:
        with self.lock:
            kept = (read_mark().get("apps") or {}) if self._first is None else {}
            out = {n: {"state": s.get("state", ""), "error": s.get("error", "")} for n, s in kept.items()
                   if isinstance(s, dict) and s.get("state") == "failed"}
            out.update({n: {"state": s["state"], "error": s.get("error", "")} for n, s in self._states.items()})
            return out

    def start(self) -> List[str]:
        """The defaults installed in the background, if the home has no mark -> their names (none: nothing to do)."""
        if read_mark().get("done"):
            return []
        defaults = [e for e in installing.index() if e["default"]]
        if not defaults:
            return []
        with self.lock:
            self._first = [e["name"] for e in defaults]
            for e in defaults:
                self._states[e["name"]] = {"state": "waiting", "error": ""}
            self._queue.extend(defaults)
        self._run()
        return [e["name"] for e in defaults]

    def retry(self, name: str) -> dict:
        entry = next((e for e in installing.index() if e["name"] == name), None)
        if entry is None:
            raise InstallError(f"{name} isn't in Galaxia's index")
        with self.lock:
            now = self._states.get(name, {}).get("state")
            if now not in ("waiting", "installing"):
                self._states[name] = {"state": "waiting", "error": ""}
                self._queue.append(entry)
        self._run()
        self._tell()
        return {"name": name, "state": self.states().get(name, {}).get("state", "waiting")}

    # -- the thread

    def _run(self) -> None:
        with self.lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._installing, name="galaxia-first-run", daemon=True)
            self._thread.start()

    def _installing(self) -> None:
        while True:
            with self.lock:
                if not self._queue:
                    self._thread = None
                    return
                entry = self._queue.pop(0)
                self._states[entry["name"]] = {"state": "installing", "error": ""}
            self._tell()
            state, error = self._install(entry)
            with self.lock:
                self._states[entry["name"]] = {"state": state, "error": error}
                done = self._first is not None and all(
                    self._states.get(n, {}).get("state") in ("installed", "failed") for n in self._first)
            self._keep(entry["name"], state, error, done)
            self._tell()

    def _install(self, entry: dict):
        """One app of the index installed from its source -> (state, why it failed)."""
        name = entry["name"]
        with self.host.lock:
            there = name in self.host.apps
        if there:
            return "installed", ""
        try:
            st = installing.stage(home.HOME, entry["source"])
            try:
                if st.manifest.name != name:
                    raise InstallError(f"{entry['source']} is the app {st.manifest.name}, not {name}")
                installing.install(home.HOME, st.id)
            finally:
                installing.discard(home.HOME, st.id)
        except InstallError as exc:
            self.host.find()
            if name in self.host.apps:                  # installed meanwhile, by the user: so it is
                return "installed", ""
            return "failed", str(exc)
        except Exception as exc:  # noqa: BLE001 - one app's failure is said, and the next tried
            return "failed", f"{type(exc).__name__}: {exc}"
        self.host.find()
        return "installed", ""

    def _keep(self, name: str, state: str, error: str, done: bool) -> None:
        """The mark: this app's outcome kept in it once it is written, and written once every default was tried."""
        mark = read_mark()
        if not mark.get("done") and not done:
            return
        apps = mark.get("apps") if isinstance(mark.get("apps"), dict) else {}
        if done and not mark.get("done"):
            with self.lock:
                apps.update({n: {**s, "at": time.time()} for n, s in self._states.items() if n in (self._first or [])})
            mark["done"] = time.time()
        apps[name] = {"state": state, "error": error, "at": time.time()}
        mark["apps"] = apps
        path = mark_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(mark, fh, indent=1, sort_keys=True)
        os.replace(tmp, path)

    def _tell(self) -> None:
        if self.told is not None:
            try:
                self.told()
            except Exception:  # noqa: BLE001 - the page told or not, the installs go on
                pass
