"""Where apps are, for every host that looks for them (the server's app_host.py, ag's catalog of pollers: `ag_pollers`): each a
folder holding an app.toml, in these, in order -- an app found in a later one wins its name:

    AG_APPS_PATH     folders named in it, os.pathsep apart (an app being written: the folder that holds its folder)
    <home>/apps/     the home's own (Galaxia's home): what `galaxia apps install`, the Apps page and a new home's first
                     run put there (installing.py; first_run.py)
    SHIPPED          Galaxia's own, first party (below): last, so none is taken over by an app of the same name

Galaxia comes with its first party apps alone (Chat: every agent's pane; Settings: ag's settings, the look and the app
manager; the Monitor: every actor, full screen; Groups: Manage groups; the Launcher: a new tab's page): those a home
starts with besides are installed from git on its first
run, as any other app is (Galaxia's index, index.toml beside this file).

An app found is INSTALLED, and on in every group: there is no turning one off in a group.

    apps_dir(home)      <home>/apps: the home's apps, each a folder (<name>/) that also holds what the host keeps for
                        it -- its data (data/: the app's data folder), its process's log, its agent's folder
    search_path(home)   the folders apps are found in
    find(home)          ({name: Manifest}, {folder: why it can't be read}) of every app in them
    shipped()           the names of the apps Galaxia ships (SHIPPED's), found on every home
    origin(folder, home)  where an app's folder is: "home" (installed in the home), "galaxia" (shipped with it) or
                        "path" (AG_APPS_PATH's)
    ag_pollers(ag_home) the apps' pollers, as ag's catalog takes them: the entry point Galaxia gives ag
                        (pyproject.toml's `ag.pollers`), which every gatherer of a Galaxia home's ag runs

And the apps Galaxia ships, first party -- the only apps that may ask a capability of the system tier (galaxia_app's
FIRST_PARTY_ONLY: `chat`):

    SHIPPED             where Galaxia keeps them: apps/ at the repository's root -- in a wheel, the copy of it its
                        build puts in this package (installer/apps/: setup.py)
    first_party(m)      whether app `m` is one of them (galaxia_interface's capabilities.first_party, given SHIPPED; for
                        tests, an app in a folder GALAXIA_FIRST_PARTY_APPS names too)

An app whose manifest asks a newer protocol than this Galaxia speaks (galaxia_interface's `too_new`) is found broken,
saying why; so is a second first party app asking a slot of the screen's own another has (1.4: one app a slot, the first
found keeping it -- but the overlay, which shows one of its apps at a time; Chat's "agent" one of them). One not first
party asking one is found, its panel a task's (installing refuses it). Standard library and galaxia_app only."""

import os
from typing import Dict, List, Tuple

from galaxia_interface import capabilities as _rules
from galaxia_interface.manifest import FILE, Manifest, ManifestError, load, too_new

PATH_ENV = "AG_APPS_PATH"
_HERE = os.path.dirname(os.path.abspath(__file__))
_BUILT = os.path.join(_HERE, "apps")                     # a wheel's: the repository's apps/, copied in by its build
SHIPPED = _BUILT if os.path.isdir(_BUILT) else os.path.join(os.path.dirname(os.path.dirname(_HERE)), "apps")
APPS = "apps"                          # the home's apps: <home>/apps/
AG = "ag"                              # ag's home in Galaxia's: <home>/ag/ (galaxia.agents.api.where's `ag_home`)


def apps_dir(home: str) -> str:
    return os.path.join(home, APPS)


def search_path(home: str) -> List[str]:
    given = [p for p in os.environ.get(PATH_ENV, "").split(os.pathsep) if p]
    return [*given, apps_dir(home), SHIPPED]


def origin(folder: str, home: str) -> str:
    """Where an app's folder is: "home" (installed in <home>/apps), "galaxia" (shipped with it: SHIPPED) or
    "path" (AG_APPS_PATH's)."""
    parent = os.path.dirname(os.path.realpath(folder))
    if parent == os.path.realpath(apps_dir(home)):
        return "home"
    return "galaxia" if parent == os.path.realpath(SHIPPED) else "path"


def find(home: str) -> Tuple[Dict[str, Manifest], Dict[str, str]]:
    found: Dict[str, Manifest] = {}
    broken: Dict[str, str] = {}
    for root in search_path(home):
        if not os.path.isdir(root):
            continue
        for entry in sorted(os.listdir(root)):
            folder = os.path.join(root, entry)
            if not os.path.isfile(os.path.join(folder, FILE)):
                continue
            try:
                m = load(folder)
            except ManifestError as exc:
                broken[folder] = str(exc)
                continue
            newer = too_new(m)
            if newer:                                    # one this Galaxia can't run: said, as a broken one is
                broken[folder] = newer
                continue
            found[m.name] = m
    held: Dict[str, str] = {}                            # a slot of the screen's own -> the first party app that has it
    for name, m in list(found.items()):
        if m.slot in ("panel", "overlay") or not first_party(m):
            continue
        if m.slot in held and held[m.slot] != name:
            broken[m.folder] = f"{m.label} asks for the screen's {m.slot} slot, which {held[m.slot]} has: one app a slot"
            del found[name]
            continue
        held[m.slot] = name
    return found, broken


def ag_pollers(ag_home: str) -> Dict[str, Dict[str, dict]]:
    """{app: {"<app>.<name>": its catalog entry}} of the apps found that have pollers (their manifests' [[pollers]]):
    what ag asks of its poller sources (ag/ag_harness/home's POLLER_SOURCES) each time a gatherer's pollers are read,
    `ag_home` ag's home's folder -- every app installed is on in every gatherer, its pollers too. ag's home is
    Galaxia's when it is the `ag/` of Galaxia's (<home>/ag), whose apps are then found; another's (the user's own ag's,
    ~/.ag) has none of Galaxia's apps: {}."""
    if os.path.basename(os.path.normpath(ag_home)) != AG:
        return {}
    manifests, _ = find(os.path.dirname(os.path.normpath(ag_home)))
    return {m.name: {f"{m.name}.{p.name}": p.catalog(m.folder) for p in m.pollers}
            for m in manifests.values() if m.pollers}


def shipped() -> List[str]:
    """The names of the apps Galaxia ships (each a folder of SHIPPED holding an app.toml that reads), sorted."""
    names = []
    for entry in sorted(os.listdir(SHIPPED)) if os.path.isdir(SHIPPED) else []:
        folder = os.path.join(SHIPPED, entry)
        if os.path.isfile(os.path.join(folder, FILE)):
            try:
                names.append(load(folder).name)
            except ManifestError:
                continue
    return sorted(names)


def first_party(m: Manifest) -> bool:
    """Whether app `m` is first party: shipped with Galaxia, read from its folder in SHIPPED (or, for tests, in one
    GALAXIA_FIRST_PARTY_APPS names) -- galaxia_interface's capabilities.first_party, which alone decides it."""
    return _rules.first_party(m, (SHIPPED,))
