"""`galaxia update`: Galaxia onto the newer commits of its own repository, with the agents kept running wherever they
can be -- what Settings' Update does (the platform's update.* calls run this command as jobs), and what a terminal can
do the same way.

    galaxia update [--yes] [--force] [--apps a,b] [--to COMMIT]
                        what would change said, and asked (--yes: not); then the update started on its own and followed
                        here until it ends
    galaxia update --plan [--json] [--tests] [--to COMMIT]
                        what an update would do; nothing changes but a `git fetch` (--tests: also the go-live check's
                        plan, the tests the change selects -- slower: it readies the check's worktree)
    galaxia update --start --to COMMIT [--force] [--apps a,b] [--json]
                        the update started in a session of its own; answers at once
    galaxia update --progress [--json]
                        the last update's progress, as <home>/run/update.json keeps it

WHAT IT UPDATES: the git checkout Galaxia runs from (the folder above this package), fast-forwarded to its branch's
upstream -- refused where that checkout is no git checkout, is on no branch following a remote's, has changes of its
own to files git tracks, or can't fast-forward, or where Node is older than the platform needs.

WHAT RESTARTS, from what the commits change (`restarts`): the parts each changed file is in, as the target's own map
of parts says (tests/selection/parts.toml and its model, read out of git at the target), against the parts each of the
home's services runs and every part those depend on (SERVICES): the log service, the machines service, the agent
service, the context service, the hook servers. A change of a contract (AgentAPI's, the machines service's) is a part
those depend on, so both of its sides restart. The platform restarts whenever anything changes. A change to the
supervisor's own code is a full restart: every agent ends, and comes back when it is next messaged. A change to
Galaxia's dependencies (INSTALLED) restarts every Python service. Where the target has no map of parts, every Python
service restarts on any change of a Python file of galaxia/.

THE APPS' BACKENDS (`backends_plan`): a shipped app's backend the supervisor runs is restarted where the code it runs
differs from the target's -- its code, as a hash of the files it runs at a commit (`code_of`): a Node backend's
package and the workspace packages it depends on (bundled into what it runs), a Python one's parts and those they
depend on, by the map. What a running backend runs: as the last update left it (<home>/run/app_backends.json, by its
pid), else the live commit's if it started after its files last changed (the file a Node backend runs, its build's),
else none -- it runs the code of before an earlier update, and restarts. The supervisor restarts it; the platform's
stream to it ends, and it attaches to the new process. A backend running for an app no longer shipped or installed
(<home>/apps, GALAXIA_APPS_PATH) is stopped. An installed app's backend is `galaxia apps update`'s. A full restart
starts every backend again.

HOW IT RUNS (`work`, in a session of its own, so that it outlives every restart it makes -- the supervisor's, in a full
restart, too): the go-live check first (the target's tests/selection `golive`: the tests the range can affect, run on
the target in the worktree <checkout>-worktrees/golive, never in the checkout; --force skips it); in a full restart,
everything stopped (`galaxia stop --all`, on the code of before); the checkout fast-forwarded, Galaxia installed again
where its dependencies changed, pnpm's packages where the lockfile did, the page and the platform built (`node
build.mjs`); the services restarted (`galaxia restart --log --machines --agents --context --hooks --web`, those that
need it, in that order) -- in a full restart, `galaxia start`, where the platform listened before -- then the apps'
backends restarted and stopped, then the apps asked for updated (`galaxia apps update`). Galaxia up to date: the
backends and the apps alone. A failure before anything restarted puts the checkout back as it was, and
builds it again (and, in a full restart, starts Galaxia again on it). Each step is kept in <home>/run/update.json as it
goes, what each command says in <home>/logs/update-<time>.log; one update at a time (<home>/run/update.lock).
"""

import argparse
import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

try:
    import tomllib
except ModuleNotFoundError:                                          # (Python 3.10)
    tomllib = None  # type: ignore[assignment]

#: The services an update may restart, in the order `galaxia restart` takes them: (its name, what it is, the parts
#: whose code it runs -- a name ending in "*", every part named so -- and what restarting it closes, in plain words).
SERVICES: Tuple[Tuple[str, str, Tuple[str, ...], str], ...] = (
    ("log", "the log service", ("core.log",),
     "Events wait while it restarts; a model call in that moment goes out without context management."),
    ("machines", "the machines service", ("core.machines",),
     "Links to your other machines reconnect; what runs on them keeps running."),
    ("agents", "the agent service", ("agents.service",),
     "Agents keep running; Chat and the Sidebar catch up as it starts again."),
    ("context", "the context service", ("agents.context*",),
     "A model call under way goes out without context management (logged as a gap)."),
    ("hooks", "the hook servers", ("agents.model_calls", "agents.harness*"),
     "A reply streaming at that moment is cut."),
)
WEB = ("web", "the platform", "The page and every panel reload; the platform doesn't answer for a few seconds. "
       "Agents keep running.")
FULL = ("Every agent ends and every terminal closes; each agent comes back when you message it. App backends start "
        "again.")
#: what restarting a shipped app's backend closes, and why it restarts; what stopping one whose app is gone closes
BACKEND_CLOSES = "Its open windows reconnect; a call to it at that moment fails."
BACKEND_WHY = {"changes": "its code changes", "stale": "it still runs the code of before an earlier update"}
GONE_CLOSES = "Its app is no longer shipped or installed."
#: a package's files that are not what its backend runs
NOT_RUN_FOLDERS = ("test", "tests", "e2e", "__tests__", "examples")
NOT_RUN_ENDS = (".md", ".test.ts", ".test.tsx", ".test.mjs", ".spec.ts")
SUPERVISOR_PARTS = ("core.supervisor",)
#: without a map of parts: the supervisor's own code
SUPERVISOR_PATHS = ("galaxia/core/supervisor/", "galaxia/utils/terminal/")
#: a change to one of these: Galaxia installed again (pip), and every Python service restarted
INSTALLED = ("pyproject.toml", "setup.py", "requirements.txt")
LOCKFILE = "pnpm-lock.yaml"
NODE_LEAST = (22, 13)
#: the go-live check's rough length, in minutes, with every test selected (Dec 2026, on the user's Mac)
CHECK_MINUTES = 30
CHANGES_SHOWN = 300
#: what an update's commands never inherit: what ties a shell to an agent, or to a session of the supervisor's
CLEAN_ENV = ("AG_ACTOR", "AG_PLATFORM", "AG_HOME", "AG_COMMAND", "GALAXIA_AGENT", "GALAXIA_PLATFORM",
             "GALAXIA_PLATFORM_PID", "PYTHONPATH", "ANTHROPIC_BASE_URL", "GALAXIA_SUPERVISOR",
             "GALAXIA_SUPERVISOR_PID", "GALAXIA_SUPERVISOR_TOKEN", "GALAXIA_CONTEXT_SOCKET", "GALAXIA_LOG_SOCKET",
             "CLAUDE_CODE_SHELL_PREFIX", "VIRTUAL_ENV")


class UpdateError(Exception):
    pass


# ---------------------------------------------------------------------------------------------------- where


def checkout() -> str:
    """The folder Galaxia runs from: the repository above this package (a checkout installed with `pip -e`), found from
    this file's own place (galaxia/cli/update.py) -- the command imports nothing of Galaxia but core's."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def progress_file(home: str) -> str:
    from galaxia.core import home as homes
    return os.path.join(homes.run(home, make=True), "update.json")


def lock_file(home: str) -> str:
    from galaxia.core import home as homes
    return os.path.join(homes.run(home, make=True), "update.lock")


def git(repo: str, *args: str, check: bool = True) -> str:
    # (never a prompt for a password: a fetch with no way in fails, and says so, rather than waits)
    done = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if check and done.returncode != 0:
        raise UpdateError(f"git {' '.join(args)}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


def _is_ancestor(repo: str, a: str, b: str) -> bool:
    return subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", a, b]).returncode == 0


def clean_env(home: str, environ: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The environment every command of an update runs in: this one's (`environ`), less CLEAN_ENV, the home named."""
    env = dict(os.environ if environ is None else environ)
    for name in CLEAN_ENV:
        env.pop(name, None)
    env["GALAXIA_HOME"] = home
    return env


# ---------------------------------------------------------------------------------------------------- what restarts


class Parts:
    """The target's map of parts -- tests/selection's own model and parts.toml, read out of git at `rev` -- each
    changed file's part, and what a part depends on at any depth (its declared deps: every import from one Python part
    into another is declared, tests/test_selection.py holds that)."""

    def __init__(self, repo: str, rev: str):
        if tomllib is None:
            raise UpdateError("no tomllib here")
        model = git(repo, "show", f"{rev}:tests/selection/model.py")
        data = tomllib.loads(git(repo, "show", f"{rev}:tests/selection/parts.toml"))
        tmp = tempfile.mkdtemp(prefix="galaxia-update-map")
        try:
            path = os.path.join(tmp, "model.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(model)
            spec = importlib.util.spec_from_file_location("galaxia_update_parts_model", path)
            if spec is None or spec.loader is None:
                raise UpdateError("the map of parts could not be read")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.map = mod.Map(root=tmp, data=data, files=[])      # (`files` given: no git asked; the map alone is read)
        self.names: Set[str] = set(self.map.parts)

    def part_of(self, path: str) -> Optional[str]:
        return self.map.part_of(path)

    def named(self, patterns: Iterable[str]) -> Set[str]:
        out: Set[str] = set()
        for p in patterns:
            out |= {n for n in self.names if n.startswith(p[:-1])} if p.endswith("*") else ({p} & self.names)
        return out

    def closure(self, roots: Iterable[str]) -> Set[str]:
        seen: Set[str] = set()
        todo = list(roots)
        while todo:
            p = todo.pop()
            if p in seen or p not in self.names:
                continue
            seen.add(p)
            todo.extend(self.map.declared(p))
        return seen


def restarts(files: List[str], parts: Optional[Parts]) -> Dict[str, Any]:
    """What the changed `files` restart (module doc): {services: [name...] in SERVICES' order, why: {name: a file that
    makes it}, full: a file that makes it a full restart or ""}."""
    services: Dict[str, str] = {}
    full = ""
    installed = next((f for f in files if f in INSTALLED), None)
    if installed:                                       # (a dependency's version: every Python process imports them)
        for name, *_ in SERVICES:
            services[name] = installed
    if parts is not None:
        touched: Dict[str, str] = {}
        for f in files:
            part = parts.part_of(f)
            if part:
                touched.setdefault(part, f)
        for name, _, roots, _ in SERVICES:
            hit = sorted(set(touched) & parts.closure(parts.named(roots)))
            if hit and name not in services:
                services[name] = touched[hit[0]]
        sup = sorted(set(touched) & parts.closure(parts.named(SUPERVISOR_PARTS)))
        if sup:
            full = touched[sup[0]]
    else:
        python = next((f for f in files if f.startswith("galaxia/") and f.endswith(".py")), None)
        if python:
            for name, *_ in SERVICES:
                services.setdefault(name, python)
        full = next((f for f in files if f.startswith(SUPERVISOR_PATHS)), "")
    order = [name for name, *_ in SERVICES if name in services]
    return {"services": order, "why": {n: services[n] for n in order}, "full": full}


# ---------------------------------------------------------------------------------------------------- app backends


class Tree:
    """A commit's files, as git has them: {path: blob}, and their text."""

    def __init__(self, repo: str, rev: str):
        self.repo, self.rev = repo, rev
        self.blobs: Dict[str, str] = {}
        for line in git(repo, "ls-tree", "-r", "--full-tree", rev).splitlines():
            meta, _, path = line.partition("\t")
            kind = meta.split()
            if len(kind) == 3 and kind[1] == "blob":
                self.blobs[path] = kind[2]

    def texts(self, paths: List[str]) -> Dict[str, str]:
        """The text of each of `paths` at the commit (git cat-file, once)."""
        paths = [p for p in paths if p in self.blobs]
        if not paths:
            return {}
        done = subprocess.run(["git", "-C", self.repo, "cat-file", "--batch"], capture_output=True,
                              input="".join(f"{self.blobs[p]}\n" for p in paths).encode())
        out, data, at = {}, done.stdout, 0
        for p in paths:
            head_end = data.index(b"\n", at)
            size = int(data[at:head_end].split()[2])
            out[p] = data[head_end + 1:head_end + 1 + size].decode("utf-8", "replace")
            at = head_end + 1 + size + 1
        return out


def shipped(tree: Tree) -> Dict[str, Dict[str, Any]]:
    """The apps Galaxia ships at the tree's commit (apps/<folder>/app.toml): {name: {name, label, folder, command}} --
    `command` its backend's, [] for one with none."""
    manifests = [p for p in tree.blobs if p.startswith("apps/") and p.count("/") == 2 and p.endswith("/app.toml")]
    out: Dict[str, Dict[str, Any]] = {}
    for path, text in tree.texts(manifests).items():
        try:
            m = tomllib.loads(text) if tomllib else {}
        except ValueError:
            continue
        folder = os.path.dirname(path)
        name = str(m.get("name") or os.path.basename(folder))
        command = [str(c) for c in ((m.get("backend") or {}).get("command") or [])]
        out[name] = {"name": name, "label": str(m.get("label") or name), "folder": folder, "command": command}
    return out


def _runs_node(app: Dict[str, Any]) -> bool:
    return bool(app["command"]) and os.path.basename(app["command"][0]) == "node"


def _not_run(path: str) -> bool:
    """A file of a package that is not what its backend runs: a test, an example, a document."""
    return any(f"/{d}/" in f"/{path}" for d in NOT_RUN_FOLDERS) or path.endswith(NOT_RUN_ENDS)


def _node_folders(tree: Tree, app: Dict[str, Any]) -> List[str]:
    """A Node backend's code: its package (the folder of the package.json nearest the file it runs) and the workspace
    packages that one depends on, at any depth -- each bundled into what it runs."""
    run = app["command"][1] if len(app["command"]) > 1 else ""
    here = os.path.normpath(os.path.join(app["folder"], os.path.dirname(run)))
    while here.startswith(app["folder"]) and f"{here}/package.json" not in tree.blobs:
        here = os.path.dirname(here)
    if not here.startswith(app["folder"]):
        return [app["folder"] + "/"]
    packages = {}
    for path, text in tree.texts([p for p in tree.blobs if p.endswith("/package.json")]).items():
        try:
            packages[path[:-len("/package.json")]] = json.loads(text)
        except ValueError:
            continue
    by_name = {str(d.get("name")): folder for folder, d in packages.items() if d.get("name")}
    seen, todo = set(), [here]
    while todo:
        folder = todo.pop()
        if folder in seen:
            continue
        seen.add(folder)
        for dep, version in ((packages.get(folder) or {}).get("dependencies") or {}).items():
            if str(version).startswith("workspace:") and dep in by_name:
                todo.append(by_name[dep])
    return sorted(f + "/" for f in seen)


def code_files(tree: Tree, app: Dict[str, Any], parts: Optional["Parts"]) -> List[str]:
    """What a shipped app's backend runs, as files of the tree: a Node backend's packages (`_node_folders`); a Python
    one's parts and every part they depend on, as the map of parts declares (no map: its folder and galaxia/)."""
    if _runs_node(app):
        folders = tuple(_node_folders(tree, app))
        return sorted(f for f in tree.blobs if f.startswith(folders) and not _not_run(f))
    if parts is None:
        return sorted(f for f in tree.blobs if f.endswith(".py") and f.startswith((app["folder"] + "/", "galaxia/"))
                      and not _not_run(f))
    own = {n for n in parts.names if n == f"app.{app['name']}" or n.startswith(f"app.{app['name']}.")}
    closure = {n for n in parts.closure(own) if not n.endswith(".panel")}
    return sorted(f for f in tree.blobs if f.endswith(".py") and not _not_run(f) and parts.part_of(f) in closure)


def code_of(tree: Tree, app: Dict[str, Any], parts: Optional["Parts"]) -> str:
    """What a shipped app's backend runs at the tree's commit, as one hash: its files' (`code_files`) paths and blobs."""
    h = hashlib.sha256()
    for f in code_files(tree, app, parts):
        h.update(f"{tree.blobs[f]} {f}\n".encode())
    return h.hexdigest()[:16]


def backends_file(home: str) -> str:
    from galaxia.core import home as homes
    return os.path.join(homes.run(home, make=True), "app_backends.json")


def _known(home: str) -> Dict[str, Dict[str, Any]]:
    """What each shipped app's backend runs, as the last update left it: {app: {pid, code}}."""
    try:
        with open(backends_file(home), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep_known(home: str, known: Dict[str, Dict[str, Any]]) -> None:
    path = backends_file(home)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(known, fh, indent=1)
    os.replace(path + ".tmp", path)


def running_backends(home: str) -> Dict[str, Dict[str, Any]]:
    """The apps' backends the home's supervisor runs: {app: {process, pid, started}} ({} where none runs)."""
    try:
        from galaxia.core.clients import supervisor as sv
        if sv.running(home) is None:
            return {}
        client = sv.connect(home)
        try:
            listed = client.list()
        finally:
            client.close()
    except Exception:  # noqa: BLE001 - no supervisor to ask: none runs
        return {}
    out = {}
    for p in listed:
        labels = p.get("labels") or {}
        if labels.get("kind") == "app" and labels.get("app") and p.get("state") in ("running", "waiting", "stopping"):
            out[str(labels["app"])] = {"process": p["name"], "pid": p.get("pid"), "started": p.get("started") or 0}
    return out


def installed_names(home: str) -> Set[str]:
    """The apps installed in the home, and in GALAXIA_APPS_PATH's folders: each a folder holding an app.toml (the
    platform's finding)."""
    names: Set[str] = set()
    folders = [os.path.join(home, "apps")] + [f for f in os.environ.get("GALAXIA_APPS_PATH", "").split(os.pathsep) if f]
    for folder in folders:
        try:
            entries = sorted(os.listdir(folder))
        except OSError:
            continue
        for entry in entries:
            manifest = os.path.join(folder, entry, "app.toml")
            if not os.path.isfile(manifest):
                continue
            try:
                with open(manifest, "rb") as fh:
                    names.add(str((tomllib.load(fh) if tomllib else {}).get("name") or entry))
            except (OSError, ValueError):
                names.add(entry)
    return names


def _started_after(repo: str, tree: Tree, app: Dict[str, Any], parts: Optional["Parts"], started: float) -> bool:
    """Whether a backend started at `started` runs the files on disk: started after each last changed -- the file a
    Node backend runs (its build's), a Python one's own files."""
    if _runs_node(app):
        files = [os.path.join(app["folder"], app["command"][1])] if len(app["command"]) > 1 else []
    else:
        files = code_files(tree, app, parts)
    newest = 0.0
    for f in files:
        try:
            newest = max(newest, os.stat(os.path.join(repo, f)).st_mtime)
        except OSError:
            continue
    return started >= newest


def backends_plan(home: str, repo: str, live: str, target: str,
                  parts: Optional["Parts"]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """The running apps' backends an update restarts, those it stops, and what each shipped one runs after it
    (module doc) -> (restarts [{name, label, closes, why, process, pid}], stops [{name, label, closes, process,
    pid}], known {app: {pid, code}})."""
    running = running_backends(home)
    if not running:
        return [], [], {}
    t_live = Tree(repo, live)
    t_target = t_live if target == live else Tree(repo, target)
    at_live, at_target = shipped(t_live), shipped(t_target)
    known = _known(home)
    restarts_, known_after = [], {}
    for name, proc in sorted(running.items()):
        app = at_target.get(name)
        if app is None or not app["command"]:
            continue                                     # (an installed app's: `galaxia apps update` updates it)
        code = code_of(t_target, app, parts)
        was = known.get(name) or {}
        if was.get("pid") == proc["pid"]:
            runs = was.get("code")
        elif name in at_live and _started_after(repo, t_live, at_live[name], parts, proc["started"]):
            runs = code_of(t_live, at_live[name], parts)
        else:
            runs = None                                  # (started before its files last changed)
        known_after[name] = {"pid": proc["pid"], "code": code}
        if runs != code:
            restarts_.append({"name": name, "label": app["label"], "closes": BACKEND_CLOSES,
                              "why": BACKEND_WHY["changes" if runs else "stale"],
                              "process": proc["process"], "pid": proc["pid"]})
    there = set(at_target) | installed_names(home)
    stops = [{"name": n, "label": n[:1].upper() + n[1:], "closes": GONE_CLOSES, "process": p["process"],
              "pid": p["pid"]} for n, p in sorted(running.items()) if n not in there]
    return restarts_, stops, known_after


# ---------------------------------------------------------------------------------------------------- the plan


def _commit(repo: str, rev: str) -> Dict[str, str]:
    sha, subject, date = git(repo, "log", "-1", "--format=%H%x00%s%x00%cI", rev).split("\x00")
    return {"commit": sha, "short": sha[:8], "subject": subject, "date": date}


def node_version() -> Tuple[Optional[str], bool]:
    """Node's version on the PATH, and whether the platform runs on it."""
    try:
        v = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None, False
    try:
        nums = tuple(int(x) for x in v.lstrip("v").split(".")[:2])
    except ValueError:
        return v or None, False
    return v, nums >= NODE_LEAST


def running(home: str) -> Optional[dict]:
    """The update under way -- its progress -- where its lock is held; else None."""
    try:
        fh = open(lock_file(home), "a+")
    except OSError:
        return None
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        return progress(home) or {"state": "running", "steps": []}
    fcntl.flock(fh, fcntl.LOCK_UN)
    fh.close()
    return None


def plan(home: str, repo: Optional[str] = None, to: Optional[str] = None, fetch: bool = True,
         tests: bool = False) -> Dict[str, Any]:
    """What an update would do (module doc), as Settings' card shows it -- {checkout, home, can, why_not, up_to_date,
    live and target ({commit, short, subject, date}), upstream, changes [{commit, short, subject}] (CHANGES_SHOWN at
    most, `more` not shown), files (how many change), restarts [{name, label, closes, why}] (the platform's last),
    full {why, closes} or null, backends [{name, label, closes, why, process, pid}] (a running shipped app's backend
    whose code changes, or that runs the code of before an earlier update: restarted), stops [{name, label, closes,
    process, pid}] (a running backend whose app is no more: stopped), install {python, packages}, node, check
    (--tests: check_plan's) and running (an update under way: its progress)."""
    repo = repo or checkout()
    out: Dict[str, Any] = {"checkout": repo, "home": home, "can": False, "why_not": None, "up_to_date": False,
                           "live": None, "target": None, "upstream": None, "changes": [], "more": 0, "files": 0,
                           "restarts": [], "full": None, "backends": [], "stops": [],
                           "install": {"python": False, "packages": False},
                           "node": None, "check": None, "running": running(home)}
    try:
        if git(repo, "rev-parse", "--is-inside-work-tree", check=False) != "true":
            raise UpdateError(f"Galaxia runs from {repo}, which isn't a git checkout: update it the way it was "
                              "installed")
        out["live"] = _commit(repo, "HEAD")
        branch = git(repo, "branch", "--show-current", check=False)
        if not branch:
            raise UpdateError(f"{repo} is on no branch (a commit checked out on its own): check its branch out to "
                              "update")
        upstream = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False)
        if "/" not in upstream:
            raise UpdateError(f"{repo}'s branch {branch} follows no remote's branch")
        out["upstream"] = upstream
        if fetch:
            git(repo, "fetch", "-q", upstream.split("/", 1)[0])
        target = to or upstream
        if not git(repo, "rev-parse", "-q", "--verify", f"{target}^{{commit}}", check=False):
            raise UpdateError(f"no such commit: {target}")
        out["target"] = _commit(repo, target)
        sha = out["target"]["commit"]
        if not _is_ancestor(repo, sha, upstream):
            raise UpdateError(f"{sha[:8]} is not on {upstream}")
        if out["live"]["commit"] == sha:
            out["up_to_date"] = True
            _backends_into(out, home, repo, sha, sha, _parts(repo, sha))
            return out
        if not _is_ancestor(repo, "HEAD", sha):
            raise UpdateError(f"{repo} has commits of its own that {upstream} hasn't: it can't fast-forward")
        listed = git(repo, "log", "--first-parent", "--format=%H%x00%s", f"HEAD..{sha}").splitlines()
        out["changes"] = [{"commit": c, "short": c[:8], "subject": s}
                          for c, s in (line.split("\x00", 1) for line in listed[:CHANGES_SHOWN])]
        out["more"] = max(0, len(listed) - CHANGES_SHOWN)
        files = sorted(set(git(repo, "diff", "--name-only", "--no-renames", "HEAD", sha).splitlines()))
        out["files"] = len(files)
        parts = _parts(repo, sha)
        r = restarts(files, parts)
        labels = {name: (label, closes) for name, label, _, closes in SERVICES}
        out["restarts"] = ([{"name": n, "label": labels[n][0], "closes": labels[n][1], "why": r["why"][n]}
                            for n in r["services"]]
                           + [{"name": WEB[0], "label": WEB[1], "closes": WEB[2], "why": ""}])
        if r["full"]:
            out["full"] = {"why": r["full"], "closes": FULL}
        if not r["full"]:                                # (a full restart: every backend starts again)
            _backends_into(out, home, repo, out["live"]["commit"], sha, parts)
        out["install"] = {"python": any(f in INSTALLED for f in files),
                          "packages": LOCKFILE in files or not os.path.isdir(os.path.join(repo, "node_modules"))}
        node, new_enough = node_version()
        out["node"] = node
        if not new_enough:
            raise UpdateError(f"the platform runs on Node {'.'.join(map(str, NODE_LEAST))} or newer: "
                              f"{node or 'no node'} on the PATH")
        if git(repo, "status", "--porcelain", "--untracked-files=no"):
            raise UpdateError(f"{repo} has changes of its own to files git tracks: commit them or put them aside "
                              "first")
        out["can"] = True
        if tests:
            out["check"] = check_plan(repo, out["live"]["commit"], sha)
    except UpdateError as exc:
        out["why_not"] = str(exc)
    return out


def _parts(repo: str, rev: str) -> Optional[Parts]:
    """The map of parts at `rev`; None where it has none, or one this can't read (then by folder)."""
    try:
        return Parts(repo, rev)
    except Exception:  # noqa: BLE001 - a target with no map of parts, or one this can't read: by folder
        return None


def _backends_into(out: Dict[str, Any], home: str, repo: str, live: str, target: str,
                   parts: Optional[Parts]) -> None:
    """The plan's backends and stops (backends_plan), and -- not shown: `_known` -- what each runs after."""
    try:
        out["backends"], out["stops"], out["_known"] = backends_plan(home, repo, live, target, parts)
    except UpdateError:
        pass


def _golive(repo: str, base: str, head: str, extra: List[str], out: Any, env: Optional[Dict[str, str]] = None) -> int:
    """The target's own go-live check (tests/selection's golive, read out of git into a scratch folder and run with this
    checkout named as the repository whose worktree it readies, <repo>-worktrees/golive): 0 passed, 1 failed, 2 not
    run. What it says goes to `out` (a file)."""
    tmp = tempfile.mkdtemp(prefix="galaxia-golive")
    try:
        archive = subprocess.run(["git", "-C", repo, "archive", head, "tests/selection"], capture_output=True)
        if archive.returncode != 0:
            return 2
        subprocess.run(["tar", "-x", "-C", tmp], input=archive.stdout, check=False)
        if not os.path.exists(os.path.join(tmp, "tests", "selection", "golive.py")):
            return 2
        run_env = dict(os.environ if env is None else env)
        for name in ("PYTHONPATH", "GALAXIA_HOME", "GALAXIA_AGENT", "GALAXIA_PLATFORM"):
            run_env.pop(name, None)
        run_env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run([sys.executable, "-B", "-m", "tests.selection", "golive", "--repo", repo, "--base", base,
                               "--head", head, *extra], cwd=tmp, env=run_env, stdin=subprocess.DEVNULL, stdout=out,
                              stderr=subprocess.STDOUT).returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_plan(repo: str, base: str, head: str) -> Optional[Dict[str, Any]]:
    """The go-live check's plan (golive --plan-only's summary): {tests, of, suites {suite: [selected, of]}, minutes
    (rough: CHECK_MINUTES for every test), everything (why every test runs, if it does)}; None where it can't tell."""
    with tempfile.TemporaryFile("w+", encoding="utf-8") as fh:
        rc = _golive(repo, base, head, ["--plan-only"], fh)
        fh.seek(0)
        text = fh.read()
    if rc != 0:
        return None
    return check_said(text)


def check_said(text: str) -> Dict[str, Any]:
    """A plan's summary (tests.selection plan's), read: each suite's line "<suite> <n> of <m>"."""
    suites: Dict[str, List[int]] = {}
    everything = ""
    for line in text.splitlines():
        words = line.split()
        if len(words) == 4 and words[2] == "of" and words[1].isdigit() and words[3].isdigit():
            suites[words[0]] = [int(words[1]), int(words[3])]
        elif line.strip().startswith("every test:"):
            everything = line.strip()[len("every test:"):].strip().split(";")[0].strip()
    n, of = sum(v[0] for v in suites.values()), sum(v[1] for v in suites.values())
    minutes = max(1, round(CHECK_MINUTES * n / of)) if n and of else 0
    return {"tests": n, "of": of, "suites": suites, "minutes": minutes, "everything": everything}


# ---------------------------------------------------------------------------------------------------- progress


def progress(home: str) -> Optional[dict]:
    try:
        with open(progress_file(home), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else None
    except (OSError, ValueError):
        return None


class Progress:
    """An update's progress (<home>/run/update.json), kept as it goes -- written whole, then moved in place, so a
    reader never finds half of it: {state (running, done, failed), said, started, ended, pid, log, from, to, full,
    force, apps, steps [{name, label, state (waiting, running, done, failed, skipped), said, at}], step}."""

    def __init__(self, home: str, data: dict):
        self.home, self.data = home, data
        self.save()

    def save(self) -> None:
        path = progress_file(self.home)
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, indent=1)
        os.replace(path + ".tmp", path)

    def step(self, name: str, state: str, said: str = "") -> None:
        for s in self.data["steps"]:
            if s["name"] == name:
                s.update(state=state, at=time.time())
                if said:
                    s["said"] = said
        if state == "running":
            self.data["step"] = name
        self.save()

    def end(self, state: str, said: str = "") -> None:
        self.data.update(state=state, said=said, ended=time.time(), step=None)
        for s in self.data["steps"]:
            if s["state"] == "running":
                s["state"] = "failed" if state == "failed" else "done"
            elif s["state"] == "waiting" and state == "failed":
                s["state"] = "skipped"
        self.save()


# ---------------------------------------------------------------------------------------------------- the run


def steps_of(p: Dict[str, Any], force: bool, apps: List[str]) -> List[Dict[str, Any]]:
    """An update's steps, as its progress lists them (Galaxia up to date: the backends' and the apps' alone)."""
    full = bool(p.get("full"))
    out = []
    if not p.get("up_to_date"):
        if not force:
            out.append(("check", "Running the tests these changes can affect"))
        if full:
            out.append(("stop", "Stopping everything: every agent ends"))
        out.append(("code", f"Updating the code to {p['target']['short']}"))
        out.append(("build", "Building the page and the platform"))
        if full:
            out.append(("start", "Starting Galaxia again"))
        else:
            out.append(("restart", "Restarting " + ", ".join(r["label"] for r in p["restarts"])))
    if p.get("backends") or p.get("stops"):
        out.append(("backends", backends_said(p)))
    if apps:
        out.append(("apps", "Updating " + ", ".join(apps)))
    return [{"name": n, "label": label, "state": "waiting", "said": "", "at": None} for n, label in out]


def backend_of(label: str) -> str:
    """"Chat's backend", "Sandboxes' backend"."""
    return f"{label}' backend" if label.endswith("s") else f"{label}'s backend"


def backends_said(p: Dict[str, Any], done: bool = False) -> str:
    """The backends step, said: "Restarting Chat's backend, Monitor's backend; stopping Sandboxes' backend" (`done`:
    "Restarted ...; stopped ...")."""
    said_ = []
    for key, doing in (("backends", ("Restarting", "Restarted")), ("stops", ("Stopping", "Stopped"))):
        if p.get(key):
            word = doing[1] if done else doing[0]
            said_.append((word if not said_ else word.lower()) + " "
                         + ", ".join(backend_of(b["label"]) for b in p[key]))
    return "; ".join(said_)


def start(home: str, to: str, force: bool = False, apps: Optional[List[str]] = None,
          repo: Optional[str] = None) -> Dict[str, Any]:
    """The update to `to` started in a session of its own (`work`, which outlives the restarts it makes): {started:
    true, log, pid} once its progress says it runs, or {started: false, why}."""
    repo = repo or checkout()
    under = running(home)
    if under:
        return {"started": False, "why": "an update is running already", "progress": under}
    from galaxia.core import home as homes
    os.makedirs(homes.logs(home), exist_ok=True)
    log = os.path.join(homes.logs(home), f"update-{datetime.datetime.now():%Y%m%d-%H%M%S}.log")
    argv = [sys.executable, "-m", "galaxia.cli.update", "--work", "--home", home, "--repo", repo, "--to", to,
            "--log", log]
    if force:
        argv.append("--force")
    if apps:
        argv += ["--apps", ",".join(apps)]
    with open(log, "ab") as out:
        proc = subprocess.Popen(argv, env=clean_env(home), cwd=repo, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, start_new_session=True)
    end = time.time() + 20                   # (its progress is the first thing it writes: this run's, then)
    while time.time() < end:
        got = progress(home)
        if got and got.get("log") == log:
            return {"started": got.get("state") == "running", "log": log, "pid": proc.pid,
                    **({} if got.get("state") == "running" else {"why": got.get("said") or "it ended at once"})}
        if proc.poll() is not None:
            return {"started": False, "why": f"it ended at once (its log: {log})", "log": log}
        time.sleep(0.1)
    return {"started": True, "log": log, "pid": proc.pid}


class Run:
    """One update, as `work` runs it: each command's output to the log (this process's stdout), each step to its
    progress."""

    def __init__(self, home: str, repo: str, prog: Progress, cwd: str):
        self.home, self.repo, self.prog, self.cwd = home, repo, prog, cwd
        self.env = clean_env(home)
        here = os.path.join(os.path.dirname(sys.executable), "galaxia")
        self.galaxia = [here] if os.path.exists(here) else [sys.executable, "-m", "galaxia.cli"]

    @staticmethod
    def say(text: str) -> None:
        print(f"==> {text}", flush=True)

    def cmd(self, argv: List[str], cwd: Optional[str] = None) -> int:
        print("$ " + " ".join(argv), flush=True)
        return subprocess.run(argv, cwd=cwd or self.repo, env=self.env, stdin=subprocess.DEVNULL, stdout=sys.stdout,
                              stderr=subprocess.STDOUT).returncode

    def gx(self, *args: str) -> int:
        """`galaxia` -- the command of the code on disk now -- on this home, from the platform's own folder."""
        return self.cmd([*self.galaxia, "--home", self.home, *args], cwd=self.cwd)


def web_labels(home: str) -> Dict[str, Any]:
    """The web server's labels as the supervisor keeps them (where it listens, its options, its folder): {} where none
    runs."""
    try:
        from galaxia.core.clients import supervisor as sv
        if sv.running(home) is None:
            return {}
        client = sv.connect(home)
        try:
            web = next((p for p in client.list() if p["name"] == "web"), None)
        finally:
            client.close()
        return dict((web or {}).get("labels") or {})
    except Exception:  # noqa: BLE001 - none to read: started as `galaxia start` starts it
        return {}


def start_options(labels: Dict[str, Any]) -> List[str]:
    """`galaxia start`'s options for the platform as it ran: where it listened, and the options it was given."""
    opts = ["--no-open"]
    if labels.get("host"):
        opts += ["--host", str(labels["host"])]
    if labels.get("port"):
        opts += ["--port", str(labels["port"])]
    return opts + [str(x) for x in labels.get("passed") or [] if str(x) not in ("--no-open", "--open")]


def work(home: str, repo: str, to: str, log: str, force: bool, apps: List[str]) -> int:
    """The update itself (module doc), in a session of its own; what it says to `log` (its stdout)."""
    lock = open(lock_file(home), "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("an update is running already", flush=True)
        return 2
    try:
        known = bool(git(repo, "rev-parse", "-q", "--verify", f"{to}^{{commit}}", check=False))
        p = plan(home, repo, to=to, fetch=not known)       # (the plan shown fetched it: fetched again where it didn't)
        ready = p.get("can") or p.get("up_to_date")
        data = {"state": "running", "said": "", "started": time.time(), "ended": None, "pid": os.getpid(),
                "log": log, "from": p.get("live"), "to": p.get("target"), "full": bool(p.get("full")),
                "force": force, "apps": apps, "steps": steps_of(p, force, apps) if ready else [], "step": None}
        prog = Progress(home, data)
        if p.get("up_to_date") and not apps and not p.get("backends") and not p.get("stops"):
            prog.end("done", "Galaxia is up to date")
            return 0
        if not ready:
            prog.end("failed", p.get("why_not") or "nothing to update")
            return 1
        labels = web_labels(home)
        cwd = str(labels.get("cwd") or "")
        run = Run(home, repo, prog, cwd if os.path.isdir(cwd) else repo)
        try:
            return _work(run, p, labels, force, apps)
        except Exception as exc:  # noqa: BLE001 - said in the progress, whatever it was
            prog.end("failed", f"the update stopped on an error: {exc!r} (its log: {log})")
            raise
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def _work(run: Run, p: Dict[str, Any], labels: Dict[str, Any], force: bool, apps: List[str]) -> int:
    prog = run.prog
    sha = p["target"]["commit"]
    if not p.get("up_to_date"):
        rc = _galaxia(run, p, labels, force)
        if rc != 0:
            return rc
    if p.get("backends") or p.get("stops"):
        rc = _backends(run, p)
        if rc != 0:
            return rc
    if apps:
        prog.step("apps", "running")
        failed = [a for a in apps if run.gx("apps", "update", a, "--yes") != 0]
        if failed:
            prog.step("apps", "failed", "not updated: " + ", ".join(failed))
            prog.end("failed", ("Galaxia is updated, but not every app: " if not p.get("up_to_date") else
                                "not updated: ") + ", ".join(failed))
            return 1
        prog.step("apps", "done")
    prog.end("done", f"Galaxia is updated to {sha[:8]}" if not p.get("up_to_date") else
             f"Updated {', '.join(apps)}" if apps else backends_said(p, done=True))
    run.say("Done")
    return 0


#: seconds a backend restarted has to come back as a new process
BACKEND_BACK = 30


def _backends(run: Run, p: Dict[str, Any]) -> int:
    """The plan's backends restarted -- each by the supervisor, so the platform attaches to the new process -- and its
    stops stopped; what each shipped backend now runs kept (<home>/run/app_backends.json)."""
    from galaxia.core.clients import supervisor as sv
    prog = run.prog
    prog.step("backends", "running")
    known = dict(p.get("_known") or {})
    failed: List[str] = []
    try:
        client = sv.connect(run.home)
    except Exception as exc:  # noqa: BLE001 - said in the progress
        prog.step("backends", "failed", f"the supervisor didn't answer: {exc}")
        prog.end("failed", "Galaxia is updated, but its apps' backends weren't restarted")
        return 1
    try:
        listed = {x["name"]: x for x in client.list()}
        for b in p.get("backends") or []:
            now = listed.get(b["process"])
            if not now or now.get("pid") != b["pid"]:              # (started again meanwhile: on the new code)
                if now and now.get("pid"):
                    known[b["name"]] = {**known.get(b["name"], {}), "pid": now["pid"]}
                continue
            run.say(f"restarting {backend_of(b['label'])} ({b['process']}, pid {b['pid']})")
            client.restart(b["process"])
            pid = _new_pid(client, b["process"], b["pid"])
            if pid is None:
                failed.append(backend_of(b["label"]))
                known.pop(b["name"], None)
            else:
                known[b["name"]] = {**known.get(b["name"], {}), "pid": pid}
        for b in p.get("stops") or []:
            run.say(f"stopping {backend_of(b['label'])} ({b['process']}, pid {b['pid']}): its app is gone")
            try:
                client.stop(b["process"])
                client.wait(b["process"], BACKEND_BACK)
                client.collect(b["process"])
            except Exception as exc:  # noqa: BLE001 - said, and the rest done
                run.say(f"  not stopped: {exc}")
                failed.append(backend_of(b["label"]))
    finally:
        client.close()
    _keep_known(run.home, known)
    if failed:
        prog.step("backends", "failed", "not done: " + ", ".join(failed))
        prog.end("failed", "Galaxia is updated, but not every backend: " + ", ".join(failed))
        return 1
    prog.step("backends", "done")
    return 0


def _new_pid(client: Any, process: str, old: Any) -> Optional[int]:
    """The pid of `process` once the supervisor runs it again, not as `old`; None if not in BACKEND_BACK s."""
    end = time.monotonic() + BACKEND_BACK
    while time.monotonic() < end:
        now = next((x for x in client.list() if x["name"] == process), None)
        if now and now.get("state") == "running" and now.get("pid") and now["pid"] != old:
            return int(now["pid"])
        time.sleep(0.2)
    return None


def _galaxia(run: Run, p: Dict[str, Any], labels: Dict[str, Any], force: bool) -> int:
    """Galaxia's own part of the update (module doc): 0 once it runs on the target."""
    prog = run.prog
    frm, sha = p["live"]["commit"], p["target"]["commit"]
    full = bool(p.get("full"))
    run.say(f"Galaxia {frm[:8]} -> {sha[:8]}" + (" (a full restart: every agent ends)" if full else ""))
    if not force:
        prog.step("check", "running")
        rc = _golive(run.repo, frm, sha, [], sys.stdout, run.env)
        if rc != 0:
            why = ("the go-live check didn't run (another one is running, or the target has none)" if rc == 2
                   else "the go-live check failed")
            prog.step("check", "failed", why)
            prog.end("failed", f"{why}: nothing changed")
            return 1
        prog.step("check", "done", "passed")
    if full:
        prog.step("stop", "running")
        if run.gx("stop", "--all") != 0:
            prog.step("stop", "failed")
            prog.end("failed", "Galaxia didn't stop: nothing changed")
            return 1
        prog.step("stop", "done")
    prog.step("code", "running")
    if run.cmd(["git", "-C", run.repo, "merge", "-q", "--ff-only", sha]) != 0:
        return _failed_before_restart(run, frm, full, labels, "code", "the fast-forward failed")
    changed = set(git(run.repo, "diff", "--name-only", frm, sha).splitlines())
    if changed & set(INSTALLED):
        if run.cmd([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "-e", run.repo],
                   cwd=os.path.expanduser("~")) != 0:
            return _failed_before_restart(run, frm, full, labels, "code", "installing Galaxia again failed")
    if LOCKFILE in changed or not os.path.isdir(os.path.join(run.repo, "node_modules")):
        if run.cmd(["corepack", "pnpm", "install", "--frozen-lockfile"]) != 0:
            return _failed_before_restart(run, frm, full, labels, "code", "pnpm install failed")
    prog.step("code", "done")
    prog.step("build", "running")
    if run.cmd(["node", "build.mjs"]) != 0:
        return _failed_before_restart(run, frm, full, labels, "build", "the build failed")
    prog.step("build", "done")
    if full:
        prog.step("start", "running")
        if run.gx("start", *start_options(labels)) != 0:
            prog.step("start", "failed")
            prog.end("failed", f"Galaxia's code is at {sha[:8]}, but it didn't start again: `galaxia start` in a "
                     "terminal says why")
            return 1
        prog.step("start", "done")
    else:
        prog.step("restart", "running")
        if run.gx("restart", *[f"--{r['name']}" for r in p["restarts"]]) != 0:
            prog.step("restart", "failed")
            prog.end("failed", f"Galaxia's code is at {sha[:8]}, but a restart failed (its log says which)")
            return 1
        prog.step("restart", "done")
    return 0


def _failed_before_restart(run: Run, frm: str, full: bool, labels: Dict[str, Any], step: str, why: str) -> int:
    """A failure before anything restarted: the code put back at `frm` and built again -- and, in a full restart, where
    everything stopped, Galaxia started again on it."""
    run.prog.step(step, "failed", why)
    run.say(f"Putting the code back at {frm[:8]}")
    back = ""
    if run.cmd(["git", "-C", run.repo, "reset", "-q", "--keep", frm]) != 0:
        back = f"the code could not be put back at {frm[:8]}"
    elif run.cmd(["node", "build.mjs"]) != 0:
        back = f"the code is back at {frm[:8]}, but its build failed"
    if full:
        run.gx("start", *start_options(labels))
    run.prog.end("failed", f"{why}: " + (back or f"the code is back at {frm[:8]}"
                                         + (", and Galaxia started again on it" if full else "; nothing restarted")))
    return 1


# ---------------------------------------------------------------------------------------------------- the command


def said(p: Dict[str, Any]) -> str:
    """A plan, for a terminal."""
    if p.get("up_to_date"):
        return "\n".join([f"Galaxia is up to date ({p['live']['short']})."] + _backends_lines(p))
    if p.get("why_not") and not p.get("target"):
        return f"Can't update: {p['why_not']}"
    n = len(p["changes"]) + p["more"]
    out = [f"Galaxia {p['live']['short']} -> {p['target']['short']}: {n} change{'s' if n != 1 else ''}, "
           f"{p['files']} file{'s' if p['files'] != 1 else ''}"]
    out += [f"  {c['short']} {c['subject'][:100]}" for c in p["changes"][:12]]
    if len(p["changes"]) + p["more"] > 12:
        out.append(f"  ... and {len(p['changes']) + p['more'] - 12} more")
    if p.get("full"):
        out.append(f"A FULL RESTART ({p['full']['why']} is the supervisor's code): {p['full']['closes']}")
    else:
        out.append("Restarts:")
        out += [f"  {r['label']}: {r['closes']}" for r in p["restarts"]]
    out += _backends_lines(p)
    if p["install"]["python"]:
        out.append("Galaxia is installed again (pip): its dependencies changed")
    if p["install"]["packages"]:
        out.append("pnpm install: the lockfile changed")
    c = p.get("check")
    if c:
        out.append(f"The go-live check first: {c['tests']} of {c['of']} tests, about {c['minutes']} min")
    if p.get("running"):
        out.append(f"An update is running ({p['running'].get('step') or p['running'].get('state')})")
    if p.get("why_not"):
        out.append(f"Can't update: {p['why_not']}")
    return "\n".join(out)


def _backends_lines(p: Dict[str, Any]) -> List[str]:
    return ([f"  {backend_of(b['label'])} restarts ({b['why']}): {b['closes']}" for b in p.get("backends") or []]
            + [f"  {backend_of(b['label'])} stops: {b['closes']}" for b in p.get("stops") or []])


def public(p: Dict[str, Any]) -> Dict[str, Any]:
    """A plan as it is answered: what is the run's alone (`_known`) left out."""
    return {k: v for k, v in p.items() if not k.startswith("_")}


def progress_said(g: Optional[dict]) -> str:
    if not g:
        return "No update has run on this home."
    lines = [f"Update {(g.get('from') or {}).get('short', '?')} -> {(g.get('to') or {}).get('short', '?')}: "
             f"{g.get('state')}" + (f": {g['said']}" if g.get("said") else "")]
    lines += [f"  [{s['state']}] {s['label']}" + (f": {s['said']}" if s.get("said") else "")
              for s in g.get("steps") or []]
    lines.append(f"  log: {g.get('log')}")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="galaxia update", description="Galaxia onto the newer commits of its "
                                 "repository: what changes, what restarts and what that closes, said first.")
    ap.add_argument("--home", help="Galaxia's home (default: GALAXIA_HOME, or ~/.galaxia)")
    ap.add_argument("--plan", action="store_true", help="say what an update would do; change nothing")
    ap.add_argument("--tests", action="store_true", help="with --plan: also the go-live check's plan (slower)")
    ap.add_argument("--start", action="store_true", help="start the update on its own, and answer at once")
    ap.add_argument("--progress", action="store_true", help="the last update's progress")
    ap.add_argument("--json", action="store_true", help="answer in JSON")
    ap.add_argument("--to", help="the commit to update to (default: the newest of the branch's upstream)")
    ap.add_argument("--force", action="store_true", help="update without the go-live check")
    ap.add_argument("--apps", default="", help="installed apps to update after, their names separated by commas")
    ap.add_argument("--yes", "-y", action="store_true", help="don't ask")
    ap.add_argument("--no-fetch", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--work", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--repo", help=argparse.SUPPRESS)
    ap.add_argument("--log", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    from galaxia.core import home as homes
    home = os.path.abspath(os.path.expanduser(a.home)) if a.home else homes.galaxia_home()
    repo = os.path.abspath(a.repo) if a.repo else checkout()
    apps = [x for x in a.apps.split(",") if x]
    show: Callable[[Any, Callable[[Any], str]], None] = \
        lambda x, text: print(json.dumps(x, indent=1) if a.json else text(x))
    if a.work:
        return work(home, repo, a.to, a.log, a.force, apps)
    if a.progress:
        show(progress(home), progress_said)
        return 0
    if a.start:
        if not a.to:
            print("galaxia update --start: --to names the commit, as the plan said it", file=sys.stderr)
            return 2
        got = start(home, a.to, a.force, apps, repo)
        show(got, lambda g: f"The update runs; its log: {g['log']}" if g.get("started") else f"Not started: {g['why']}")
        return 0 if got.get("started") else 1
    p = plan(home, repo, to=a.to, fetch=not a.no_fetch, tests=a.tests or not a.plan and not a.force)
    if a.plan:
        show(public(p), said)
        return 0 if not p.get("why_not") else 1
    print(said(p))
    if p.get("up_to_date"):
        return 0
    if not p.get("can") or p.get("running"):
        return 1
    if not a.yes:
        try:
            if input("Update? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Not updated.")
                return 1
        except EOFError:
            return 1
    got = start(home, p["target"]["commit"], a.force, apps, repo)
    if not got.get("started"):
        print(f"Not started: {got['why']}", file=sys.stderr)
        return 1
    print(f"The update runs on its own; its log: {got['log']}" + ("" if not p.get("full") else
                                                                    " (a full restart may end this terminal's agent)"))
    last = ""
    while True:
        g = progress(home) or {}
        now = progress_said(g)
        if now != last:
            print(now, flush=True)
            last = now
        if g.get("state") in ("done", "failed"):
            return 0 if g["state"] == "done" else 1
        time.sleep(2)


if __name__ == "__main__":
    sys.exit(main())
