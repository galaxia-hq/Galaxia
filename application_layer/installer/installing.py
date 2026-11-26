"""Installing and uninstalling apps (DESIGN.md, "Apps from outside"): what the dashboard's Apps page, a new home's first
run and `ag apps install` do, apart from any host. An app found is installed and on in every group (finding.py); these
change what is found. A home's apps are in Galaxia's own folder of it, <home>/galaxia/apps/ (finding's `apps_dir`).

    stage(home, source)        a folder or a git URL -- or the name of an app of Galaxia's index, its source -- copied
                               aside, into <home>/galaxia/apps/.incoming/<id>, and its app.toml read with every check
                               `load` makes -> Staged; a bad one is removed again: InstallError
    staged(home, id)           a staged app, read again
    install(home, id)          a staged app moved to <home>/galaxia/apps/<name>/ (beside the data/ it may have there
                               from before), with where it came from (SOURCE), and -- one with dependencies -- its own
                               Python environment made there (venvs.py) -> its Manifest; `update`: in place of the one
                               there, its data/ kept
    discard(home, id)          a staged app removed, not installed
    uninstall(home, name, folder, data=False)   an app found in `folder` uninstalled: one installed in the home, its
                               folder removed but its data/ (`data`: that too); one of AG_APPS_PATH's: InstallError, it
                               is removed there
    data_folder(home, name)    an app's data folder, <home>/galaxia/apps/<name>/data, made -- the first time, a copy of
                               what it kept in <home>/apps/<name>/data before (`took_over`)
    source(folder)             where an installed app came from: {kind: "git"|"folder", source, commit, at}
    latest(url)                a git source's newest commit (its HEAD), or None
    index()                    Galaxia's index of apps to install (index.toml beside this file; GALAXIA_APPS_INDEX
                               names another, "" none): [{name, label, description, source, default, needs}]

An app whose manifest asks a newer protocol than this Galaxia speaks (its `galaxia`, galaxia_interface's `too_new`) is
refused as it is staged, saying which; so is one asking a system capability, which only an app that comes with Galaxia
may (`chat`: galaxia_interface's capabilities.first_party_refusal), saying so.

Standard library, galaxia_app (and the `git` command, for a git source; pip, in an app's own environment) only."""

import json
import os
import re
import shutil
import stat
import subprocess
import time
import tomllib
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from galaxia_interface.capabilities import first_party_refusal

from galaxia_interface.manifest import FILE, Manifest, ManifestError, load, too_new

from . import finding, venvs
from .finding import SHIPPED

INCOMING = ".incoming"                 # <home>/galaxia/apps/.incoming/<id>: staged apps, waiting to be installed
SOURCE = ".ag-installed.json"          # in an installed app's folder: where it came from, and when
KEEP = "data"                          # an app's own files, in its folder: kept when it is uninstalled or updated
#: What a folder installed from is copied without: its data (the app's own, kept), what git and Python keep, and its
#: node_modules -- a TypeScript app's backend runs as one built file with its dependencies in it, they its build's.
NOT_COPIED = ("data", ".git", "__pycache__", ".DS_Store", venvs.VENV, "node_modules")
GIT_WAIT = 120.0                       # seconds a clone may take
LS_WAIT = 20.0                         # and `git ls-remote`
STALE = 24 * 3600.0                    # a staged app older than this is removed when another is staged
GIT_URL = re.compile(r"^(?:https?|ssh|git|file)://|^[\w.-]+@[\w.-]+:|\.git/?$")
HOST_PATH = re.compile(r"^(?:github\.com|gitlab\.com|bitbucket\.org|codeberg\.org)/")
INDEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.toml")   # Galaxia's index of apps
INDEX_ENV = "GALAXIA_APPS_INDEX"       # set: the index read from this file instead ("" none: no app to install, and so
                                       # none on a first run -- what Galaxia's tests and its test harness set)
BEFORE = "apps"                        # <home>/apps/<name>/data: where an app's data was before Galaxia had a folder of
                                       # its own in the home (and where actor-gatherer keeps its apps' still)
#: what git says when it can't reach the host, and when the repository is private (or gone) -- so the user is told which
NO_NETWORK = re.compile(r"could not resolve host|couldn't connect|failed to connect|connection timed out|"
                        r"network is unreachable|unable to access", re.I)
NO_ACCESS = re.compile(r"repository not found|could not read username|authentication failed|permission denied|"
                       r"terminal prompts disabled|access denied|not authorized", re.I)


class InstallError(ValueError):
    """Why an app can't be staged, installed or uninstalled, in words the user reads."""


@dataclass
class Staged:
    id: str
    folder: str
    manifest: Manifest
    source: Dict[str, str] = field(default_factory=dict)


def _apps(home: str) -> str:
    return finding.apps_dir(home)


def _incoming(home: str, staged_id: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{32}", staged_id or ""):
        raise InstallError("no such staged app")
    return os.path.join(_apps(home), INCOMING, staged_id)


def git_url(source: str) -> Optional[str]:
    """A source that is a git repository's URL, as git takes it (a bare github.com/... gets https://); None: not one."""
    s = source.strip()
    if HOST_PATH.match(s):
        return "https://" + s
    return s if GIT_URL.search(s) and not os.path.isdir(os.path.expanduser(s)) else None


def git_failed(url: str, said: str) -> str:
    """Why git couldn't clone `url`, for the user: no network, no access (a private repository, or none there), else
    git's own last words."""
    last = _last_line(said) or "it failed"
    if NO_NETWORK.search(said or ""):
        return f"couldn't reach {url}: no network? ({last})"
    if NO_ACCESS.search(said or ""):
        return (f"no access to {url}: the repository is private or gone -- sign git in to its host (a credential "
                f"helper, or `gh auth login`), then try again ({last})")
    return f"git couldn't clone {url}: {last}"


def stage(home: str, source: str) -> Staged:
    """`source` -- a folder, or a git URL, or an app of the index by its name -- copied into a staging folder and its
    manifest read (module doc)."""
    if not (source or "").strip():
        raise InstallError("say where the app is: a folder, or a git URL")
    named = next((e for e in index() if e["name"] == source.strip()), None)
    if named is not None and not os.path.isdir(os.path.expanduser(source.strip())):
        source = named["source"]                         # `ag apps install notes`: the index's Notes
    _sweep(home)
    staged_id = uuid.uuid4().hex
    dest = _incoming(home, staged_id)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    url = git_url(source)
    try:
        if url:
            got = _git(["clone", "--depth", "1", "--quiet", url, dest], GIT_WAIT)
            if got.returncode != 0:
                raise InstallError(git_failed(url, got.stderr))
            commit = _git(["-C", dest, "rev-parse", "HEAD"], 10).stdout.strip()
            shutil.rmtree(os.path.join(dest, ".git"), ignore_errors=True)
            where = {"kind": "git", "source": url, "commit": commit}
        else:
            path = os.path.realpath(os.path.expanduser(source.strip()))
            if not os.path.isdir(path):
                raise InstallError(f"{source} isn't a folder or a git URL")
            if not os.path.isfile(os.path.join(path, FILE)):
                raise InstallError(f"{source}: no {FILE} in it, so it isn't an app")
            shutil.copytree(path, dest, ignore=shutil.ignore_patterns(*NOT_COPIED), symlinks=True)
            where = {"kind": "folder", "source": path, "commit": ""}
        try:
            m = load(dest)
        except ManifestError as exc:
            raise InstallError(f"{FILE}: {exc}") from None
        newer = too_new(m) or first_party_refusal(m, (SHIPPED,))     # (an app installed is never first party)
        if newer:
            raise InstallError(newer)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    _write_json(os.path.join(dest, SOURCE), {**where, "at": time.time()})
    return Staged(staged_id, dest, m, where)


def staged(home: str, staged_id: str) -> Staged:
    dest = _incoming(home, staged_id)
    if not os.path.isfile(os.path.join(dest, FILE)):
        raise InstallError("no such staged app (it was installed, discarded, or is a day old)")
    try:
        m = load(dest)
    except ManifestError as exc:
        raise InstallError(f"{FILE}: {exc}") from None
    return Staged(staged_id, dest, m, source(dest))


def discard(home: str, staged_id: str) -> None:
    shutil.rmtree(_incoming(home, staged_id), ignore_errors=True)


def install(home: str, staged_id: str, update: bool = False) -> Manifest:
    """The staged app moved into <home>/galaxia/apps/<name>/ (module doc). Refused, unless `update`: one installed there
    already."""
    st = staged(home, staged_id)
    name = st.manifest.name
    target = os.path.join(_apps(home), name)
    there = os.path.isfile(os.path.join(target, FILE))
    if there and not update:
        raise InstallError(f"{name} is installed already: update it instead")
    if update and not there:
        raise InstallError(f"{name} isn't installed, so there's nothing to update")
    os.makedirs(target, exist_ok=True)
    if there:
        _clear(target)
    for entry in os.listdir(st.folder):
        if entry != KEEP:
            shutil.move(os.path.join(st.folder, entry), os.path.join(target, entry))
    shutil.rmtree(st.folder, ignore_errors=True)
    if venvs.dependencies(target):
        try:
            venvs.make(target)
        except venvs.VenvError as exc:
            _clear(target)                                 # not installed after all: nothing it needs is there
            raise InstallError(f"{name} wasn't installed: {exc}") from None
    return load(target)


def uninstall(home: str, name: str, folder: str, data: bool = False) -> str:
    """App `name`, found in `folder`, uninstalled (module doc) -> how: "home"."""
    where = finding.origin(folder, home)
    if where == "galaxia":
        raise InstallError(f"{name} comes with Galaxia: it can't be uninstalled")
    if where == "path":
        raise InstallError(f"{name} is in {os.path.dirname(folder)} (on AG_APPS_PATH): remove it there")
    own = os.path.join(_apps(home), name)
    if data:
        shutil.rmtree(own, ignore_errors=True)
    else:
        _clear(own)
    return where


def data_path(home: str, name: str) -> str:
    """App `name`'s data folder: <home>/galaxia/apps/<name>/data, whether or not it is there yet."""
    return os.path.join(_apps(home), name, KEEP)


def data_folder(home: str, name: str) -> str:
    """App `name`'s data folder (`data_path`), made: the first time -- none there yet -- what the app kept in
    <home>/apps/<name>/data before, copied in (`took_over`)."""
    path = data_path(home, name)
    if not os.path.isdir(path):
        took_over(os.path.join(home, BEFORE, name, KEEP), path)
    os.makedirs(path, exist_ok=True)
    return path


def took_over(was: str, now: str) -> bool:
    """What an app kept at `was` copied to `now` -- never moved: actor-gatherer's dashboard, on the same home, goes on
    using its own copy there, and a Chrome of its may hold a profile open -- whole or not at all (a copy cut off is
    started again the next time), leaving out Chrome's locks (Singleton*: a copy that kept them would name that Chrome
    as the profile's owner) and whatever is not a file, a folder or a link (a socket). Once: `now` there already, or
    nothing at `was`, nothing is done -> whether it was copied."""
    if os.path.lexists(now) or not os.path.isdir(was):
        return False

    def left_out(folder: str, names: List[str]) -> List[str]:
        out = []
        for n in names:
            try:
                mode = os.lstat(os.path.join(folder, n)).st_mode
            except OSError:
                out.append(n)
                continue
            if n.startswith("Singleton") or not (stat.S_ISREG(mode) or stat.S_ISDIR(mode) or stat.S_ISLNK(mode)):
                out.append(n)
        return out

    part = now + ".copying"
    try:
        os.makedirs(os.path.dirname(now), exist_ok=True)
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(was, part, symlinks=True, ignore=left_out)
        os.replace(part, now)
        return True
    except OSError:
        shutil.rmtree(part, ignore_errors=True)        # (tried again next time)
        return False


def source(folder: str) -> Dict[str, str]:
    """Where the app installed in `folder` came from (SOURCE), {} if it doesn't say."""
    try:
        with open(os.path.join(folder, SOURCE), encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def latest(url: str) -> Optional[str]:
    """The newest commit of a git source (its HEAD), None if git can't say (offline, gone)."""
    try:
        got = _git(["ls-remote", url, "HEAD"], LS_WAIT)
    except InstallError:
        return None
    first = (got.stdout or "").split()
    return first[0] if got.returncode == 0 and first else None


def index() -> List[dict]:
    """Galaxia's index of apps to install (INDEX, or the file GALAXIA_APPS_INDEX names; "" none), its [[apps]]: each
    {name, label, description, source, default, needs} -- `default`: installed on a home's first run."""
    path = os.environ.get(INDEX_ENV, INDEX)
    if not path:
        return []
    try:
        with open(path, "rb") as fh:
            entries = tomllib.load(fh).get("apps") or []
    except (OSError, tomllib.TOMLDecodeError):
        return []
    out = []
    for e in entries if isinstance(entries, list) else []:
        if isinstance(e, dict) and isinstance(e.get("name"), str) and isinstance(e.get("source"), str):
            out.append({"name": e["name"], "label": str(e.get("label") or e["name"]),
                        "description": str(e.get("description") or ""), "source": e["source"],
                        "default": e.get("default") is True, "needs": str(e.get("needs") or "")})
    return out


def _clear(folder: str) -> None:
    """Everything in an app's folder removed but its data/."""
    if not os.path.isdir(folder):
        return
    for entry in os.listdir(folder):
        if entry == KEEP:
            continue
        p = os.path.join(folder, entry)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p, ignore_errors=True)
        else:
            os.remove(p)


def _sweep(home: str) -> None:
    """Staged apps a day old removed (never installed or discarded: a page closed mid-install)."""
    root = os.path.join(_apps(home), INCOMING)
    if not os.path.isdir(root):
        return
    now = time.time()
    for entry in os.listdir(root):
        p = os.path.join(root, entry)
        try:
            if now - os.path.getmtime(p) > STALE:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass


def _git(args: List[str], wait: float) -> "subprocess.CompletedProcess":
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}          # never a password prompt nobody sees
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=wait, env=env,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise InstallError("git isn't installed, so an app can't be installed from a git URL") from None
    except subprocess.TimeoutExpired:
        raise InstallError(f"git timed out after {int(wait)} s") from None


def _last_line(text: str) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def _write_json(path: str, value: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(value, fh)
