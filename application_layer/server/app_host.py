"""The platform as the apps' host (DESIGN.md, "Apps: the platform"): it finds the apps, runs their backends, keeps their
instances and the agents attached to them, and puts their events into the gatherers -- ag's events, by AgentAPI's
`insert` (ag's own code, in the agent layer's process), after the checks a host makes, and reads them back by its
`app_events`. It names no
app: what it knows of one is its manifest.

    AppHost         every app found (`find`): `listed(gatherer)`, and the operations the routes call -- `open`,
                    `close`, `attach`, `detach`, `insert`, `read`, `call`, `request`, `subscribe` -- each checked
                    against the app's manifest
    Bound           the Host (app_backend.py's) an app's backend is given: the same operations, for its own instances only

Where apps are found is the installer's `finding` (GALAXIA_APPS_PATH, <home>/apps/), as the agent layer finds their context
sources. An app
whose manifest can't be read is `broken`, with why, and nothing else. What the host keeps of an app is in its folder of
the home, <home>/apps/<name>/ (finding's `apps_dir`): its data folder (data/: installing.py's `data_folder`,
taking over what it kept in <home>/apps/<name>/data before), its process's log (apps/process.py), its agent's folder.

A backend is a process of its own when its manifest says `[backend] command` -- written with galaxia_app, over its
stdin and stdout: apps/process.py's ProcessApp, which this host holds as any backend, each call the app makes served
by apps/calls.py after the one capability check (apps/capabilities.py) -- or, `python`, an app_backend App imported into
this process.

What it keeps, as events of the gatherer an instance was opened in (app_events.py's HOST_TYPES, records no policy groups) --
in the home's one database (AgentAPI's `merged`) every gatherer's together, each instance knowing its own gatherer, and
the context events an app puts in with no channel naming its group (`group`), for the policy to show only to that
group's agents:

    app_opened    {instance}: the instance (its id, folder, title, data), no channel -- its gatherer's
    app_named     {name, by}: what the user called it ("": its own title again) -- the page shows it over its title
    app_regrouped {group, was}: it moved to another group with its task's or folder's actors (groups.py): listed,
                  reached and heard there from then on, as if opened there
    app_closed    {}
    app_attached  {by}: in the agent's channel
    app_detached  {by}
    app_call      {tool, ok}: a tool call it passed to the app, in the caller's channel (none: the user's)
    app_notified  {id, key, title, text, show, where}: a notification the app sent the user (`notify`;
                  app_notices.py), open until
    app_notice_settled  {id or key, how, by}: the app cleared it, or the user dismissed it (`settle_notice`)

A notification is the user's, never an agent's: what the platform shows of an instance's open ones -- in its list, a
pop-up -- it reads from these records (views/home.py's `open_notices`), as it reads an agent's status from its facts;
the page told as each is written (`told`).

A gatherer's are read once, the first time it is asked about (`_load`), and kept in memory after; what this host does
is kept in memory at once and written behind, in order (`_write`) -- and an app's backend told of its agents attached
and detached behind too, in order (`_tell_backend`). An app's own events and the context types it may
insert (galaxia_interface's CONTEXT_TYPES, in the shape ag's policies read: galaxia_interface's events) carry the host's
properties -- `app`, `instance`, and the agent's `channel` -- which the app cannot set itself, and its own types are
declared to ag first (`--types`: their flags as the manifest says).

Live: `subscribe` follows an instance's events as they are stored -- the hub rings `rung` on every change of a
gatherer -- and what its backend tells its panels (`Host.tell_panel`)."""

import importlib.util
import json
import os
import queue
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from dataclasses import replace
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from galaxia.agents.protocols.agent_api import Handlers as AgentAPI
from galaxia.agents.model.errors import AgentAPIError
from application_layer.installer import finding, installing
from galaxia_interface.events import checked as checked_event, context_stream
from galaxia_interface.manifest import (CONTEXT_TYPES, HOST_PROPERTY_NAMES, HOST_RECORDS, NOTICE_TYPES, SYSTEM_SLOTS,
                                        Manifest)

from . import app_events, app_notices, app_ports, app_settings, galaxia_home, home_instances
from .app_events import EventTypeSpec
from .app_backend import App, AppError, Caller, Host, Instance, Response, ToolResult
from .app_docs import Docs
from .apps import process
from .contributions import Contributions

PATH_ENV = finding.PATH_ENV
HELD_RETRY = 2.0                # a new gatherer has no database until its first call: its writes, held, tried this often
HELD_MAX = 1000                 # the most writes held for one such gatherer: the oldest dropped past it
#: The host's records an instance's being open and its agents are read from (`_load`): opened, named, moved, closed,
#: an agent attached or detached.
LOADED = ("app_opened", "app_named", "app_regrouped", "app_closed", "app_attached", "app_detached")
WRITES_TOGETHER = 50            # the most writes queued together written in one insert (`_writing`)
PAGE_WAIT = 30.0                # seconds a tool its panel answers waits for a panel of the instance to be open
TOOL_WAIT = 120.0               # and for the panel's answer
READ_MAX = 2000
NO_DATABASE = "no database for gatherer"
LOG_DOWN = "the log service does not answer"      # (events_log.py's: held and tried again, as NO_DATABASE's)
NAME_CHARS = 120                # the longest name the user gives an instance
#: The group of an instance of the home's own: no group's -- an app that comes with Galaxia alone (first party: Settings,
#: the slots' apps) opens one, which a home with no group has too; kept in the application's database
#: (home_instances.py), not in a group's records; no agent attached to it, no event of its kept.
HOME = ""
TOLD = (*NOTICE_TYPES, "app_closed")   # records that change what the page shows of the gatherer's apps


def stream_of(stream: str, instance: Instance) -> str:
    """The stream an app's message to its agents is told in, named for the instance it is from -- "Browser · work
    (<id>)" -- so an agent that may use several of the app's tells them apart, and names it in a call (`instance`)."""
    return f"{stream} · {instance.name} ({instance.id})" if instance.name else f"{stream} ({instance.id})"


def home_apps() -> str:
    """Where the home's apps are, and what the host keeps of each: <home>/apps (finding's `apps_dir`)."""
    return finding.apps_dir(galaxia_home.home())


class Hosted:
    """One app the host found: its manifest, and its backend once started (`backend`)."""

    def __init__(self, manifest: Manifest):
        self.manifest = manifest
        self.app: Optional[App] = None
        self.lock = threading.Lock()
        self.failed: Optional[str] = None

    @property
    def in_system_slot(self) -> bool:
        """Whether it draws a place of the screen's own (a first party app's `[panel] slot`: Chat's, every agent's pane)
        -- not an app the reader opens, nor one agents are given."""
        return self.manifest.slot in SYSTEM_SLOTS and finding.first_party(self.manifest)


class _Sub:
    """A panel's following of an instance's events: what it reads, from which row on, and its queue of
    (name, value) for the stream (`api/apps.py`)."""

    def __init__(self, app: str, instance: Instance, types: Tuple[str, ...], after: int, messages: bool = True,
                 channel: Optional[str] = None):
        self.app, self.instance, self.types, self.after, self.messages = app, instance, types, after, messages
        self.channel = channel                                 # those in that agent's channel alone (1.2)
        self.queue: "queue.Queue" = queue.Queue()
        self.rung = True


class AppHost:
    """Every app found, their instances and attachments, and their events (module doc). `port` is the platform's:
    where an app in its own process reaches the host. `ports`: each app's panel's port, its origin (app_ports.py: the
    server's, which listens on each app's as it is found; none given, one that only names them). `agents`: AgentAPI, the
    server's -- what the host puts events in, reads them and their groups by; none given (a host made alone: tests), one
    of this process over none of a server's parts, which those calls need none of (`_agents_here`). `write`: how a write
    of (group, properties, events, types) is done -- AgentAPI's `insert`, unless another is given."""

    def __init__(self, port: int = 0,
                 write: Optional[Callable[[str, dict, List[dict], List[EventTypeSpec]], None]] = None,
                 agents: Optional[AgentAPI] = None, ports: Optional[app_ports.Ports] = None):
        self.port = port
        self.ports = ports if ports is not None else app_ports.Ports()
        self.agent_api = agents if agents is not None else _agents_here()
        self.hub = None                 # the server's hub (hub.py), which an app's stream of an agent waits on as the
        #                                 page's stream does (apps/pane.py's agents.view); None: a host of its own
        # the home as the page gets it, fn(woken) (server.py's home_view: one read for every stream a change woke), which
        # agents.view's `actor` lists the agent from; None (a host of its own): the agent layer's home, read each time
        self.home_view: Optional[Callable[[bool], dict]] = None
        self.apps: Dict[str, Hosted] = {}
        self.broken: Dict[str, str] = {}                       # an app's folder -> why it can't be used
        self.instances: Dict[str, Instance] = {}
        self.attached: Dict[str, Set[str]] = {}                # an instance's id -> its agents' channels
        self.loaded: Set[str] = set()                          # the gatherers whose records were read
        self.loaded_then: Optional[Callable[[str], None]] = None   # told each gatherer read (task_links.py's on_load)
        # who may be attached, (gatherer, channel) -> bool: the server's (task_links.py's `attachable`: not a gatherer's
        # own agent, which reaches every app attached to none); none set, anyone
        self.attachable: Optional[Callable[[str, str], bool]] = None
        # who may use an instance, (instance, caller's row-less (gatherer, channel)) -> bool: the server's (access.py's
        # `may_use`, every way in); none set, the agents attached to it
        self.may_use: Optional[Callable[[Instance, Caller], bool]] = None
        # told a gatherer's instances changed -- one opened, closed, renamed or moved to another group -- for what its
        # agents may use to be settled (access.py's `settle`, the server's); none set, nothing
        self.changed: Optional[Callable[[str], None]] = None
        self.subs: List[_Sub] = []
        self.asked: Dict[str, dict] = {}                       # a call its panel answers, by its id: {done, result}
        self.page_wait, self.tool_wait = PAGE_WAIT, TOOL_WAIT
        self.docs: Optional[Docs] = None              # the platform's shared files (app_docs.py), once set
        self.told: Optional[Callable[[str], None]] = None      # the page told a gatherer's notifications or its
                                                               # instances' word changed, as written (the server's
                                                               # hub.ring): the home lists both
        self.agents = None                                     # an app's messages to its agents, and agents it starts
                                                               # (app_agents.py's Messenger: the server's AgentAPI)
        self.first_run = None                                  # the home's first run (the installer's first_run.py)
        self.version = 0                                       # one more each time the apps found change (`find`)
        self.apps_changed: Optional[Callable[[], None]] = None   # told then (the server's: the page reads them again)
        self.lock = threading.RLock()
        # what the apps add to the shared screen, and the values they set (contributions.py: badges.set, status.set)
        self.contributions = Contributions(self)
        self._backends_told: Dict[str, "queue.Queue"] = {}     # each app's: what its backend is to be told, in order
        self._events_log = None                                # (`events_log`)
        self.log_service: Optional[bool] = None                # whether the home runs a log service (the server's
                                                               # word: its agents the home's daemon's); None: where
                                                               # its socket is
        self._write_fn = write or self._insert
        self._writes: "queue.Queue" = queue.Queue()
        self._held: Dict[str, List[tuple]] = {}               # a gatherer with no database yet: its writes, in order
        self._writer = threading.Thread(target=self._writing, name="app-host-writes", daemon=True)
        self._writer.start()
        self._rung: "queue.Queue" = queue.Queue()
        self._follower = threading.Thread(target=self._following, name="app-host-follows", daemon=True)
        self._follower.start()
        self.find()

    # -- the apps

    def find(self) -> Dict[str, List[str]]:
        """The apps found (the installer's `finding`: where the agent layer finds their context sources too), read again: an app already running
        from the same folder, whose manifest is the same, is kept as it is. One no longer found (uninstalled) or
        changed (updated) has its backend stopped, and its instances put aside -- their records stay, so an app
        installed again finds its instances as they were: each gatherer's records are read again for it. -> the
        names {"added": [...], "gone": [...], "changed": [...]}."""
        manifests, broken = finding.find(galaxia_home.home())
        with self.lock:
            was = self.apps
            same = {n for n, m in manifests.items() if n in was and was[n].manifest == m}
            found = {n: was[n] if n in same else Hosted(m) for n, m in manifests.items()}
            stopped = [h for n, h in was.items() if n not in same]
            gone = sorted(n for n in was if n not in manifests)
            changed = sorted(n for n in was if n in manifests and n not in same)
            added = sorted(n for n in manifests if n not in was)
            for i in [i for i, inst in self.instances.items() if inst.app in gone]:
                self.instances.pop(i, None)
                self.attached.pop(i, None)
            moved = bool(added or gone or changed) or set(broken) != set(self.broken)
            self.apps, self.broken = found, broken
            if added:
                self.loaded.clear()                            # their instances, if any, read again as each is asked
            if moved:
                self.version += 1
        if self.ports.listening:
            self.ports.listen(sorted(manifests))               # each app's panel's port, listened on as it is found
        for h in stopped:
            if h.app is not None:
                try:
                    h.app.stop()
                except Exception:  # noqa: BLE001 - one app's stop failing stops none of the rest
                    pass
        if moved:
            self.contributions.wake()                          # (what they add read again by its watchers)
        if moved and self.apps_changed is not None:
            try:
                self.apps_changed()
            except Exception:  # noqa: BLE001 - the page told or not, the apps are found
                pass
        return {"added": added, "gone": gone, "changed": changed}

    def offered(self) -> Dict[str, Hosted]:
        """The apps the reader opens and agents use: every app found but those in a system slot (Hosted's
        in_system_slot), which the page shows itself."""
        with self.lock:
            return {n: h for n, h in self.apps.items() if not h.in_system_slot}

    def hosted(self, name: str) -> Hosted:
        h = self.apps.get(name)
        if h is None:
            raise AppError(f"{name}: no such app", 404)
        return h

    def backend(self, name: str) -> App:
        """The app's backend, started the first time it is needed: its process started (`command`: galaxia_app's
        protocol over its stdin and stdout, apps/process.py), or imported from its folder (`python`: app_backend.py's
        App, in this process). An app with neither has none: AppError."""
        h = self.hosted(name)
        with h.lock:
            if h.app is not None:
                return h.app
            if h.failed:
                raise AppError(f"{name}'s backend failed to start: {h.failed}", 502)
            m = h.manifest
            try:
                if m.backend.command:
                    app = process.ProcessApp(self, name, m.folder, m.backend.command, m.label)
                elif m.backend.python:
                    app = _import(m)
                else:
                    raise AppError(f"{name}: has no backend", 404)
                app.manifest = m
                app.start(Bound(self, name))
            except AppError:
                raise
            except Exception as exc:  # noqa: BLE001 - an app's failure is its own, shown, not the host's
                h.failed = f"{type(exc).__name__}: {exc}"
                raise AppError(f"{name}'s backend failed to start: {h.failed}", 502) from None
            h.app = app
            return app

    def origin(self, name: str) -> str:
        """Its panel's origin: an origin of its own -- a port of its own (app_ports.py) -- so its page can't read the
        platform's or call its API."""
        return self.ports.origin(name)

    def named_at(self, port: int) -> Optional[Hosted]:
        """The app whose panel's port `port` is, if it is found (one uninstalled keeps its port: none)."""
        name = self.ports.name_at(port)
        return self.apps.get(name) if name is not None else None

    def data_folder(self, name: str) -> str:
        """App `name`'s data folder, <home>/apps/<name>/data: made (the installer's installing.py: `data_folder`)."""
        return installing.data_folder(galaxia_home.home(), name)

    def close(self) -> None:
        """Every backend stopped, and what is left to write written. Once: closed again, nothing more."""
        with self.lock:
            if getattr(self, "_closed", False):
                return
            self._closed = True
            for told in self._backends_told.values():
                told.put(None)
        for h in list(self.apps.values()):
            if h.app is not None:
                try:
                    h.app.stop()
                except Exception:  # noqa: BLE001 - stopping the rest matters more
                    pass
        self._writes.put(None)
        self._writer.join(10)
        self._rung.put(None)

    # -- what the page is told

    def listed(self, gatherer: Optional[str] = None) -> dict:
        """Every app found (its manifest, its panel's origin, whether the reader opens it with an agent of its own:
        app_settings.py, whether it comes with Galaxia: `first_party`, opened by the page's own controls), the broken
        ones, and -- for `gatherer` -- its open instances and the agents attached to each."""
        if gatherer:
            self._load(gatherer)
        with self.lock:
            apps = [{**h.manifest.to_dict(), "origin": self.origin(n), "folder": h.manifest.folder,
                     "opens_with_agent": app_settings.opens_with_agent(h.manifest),
                     "first_party": _first_party(h.manifest),
                     "slot": h.manifest.slot if finding.first_party(h.manifest) else "panel",   # (1.4: a first party
                     "failed": h.failed} for n, h in sorted(self.apps.items())]                 # app's alone)
            insts = [i.to_dict() for i in self.instances.values() if gatherer and i.gatherer == gatherer]
            attached = {i["id"]: sorted(self.attached.get(i["id"], ())) for i in insts}
            broken = [{"folder": f, "error": e} for f, e in sorted(self.broken.items())]
        return {"apps": apps, "broken": broken, "instances": insts, "attached": attached}

    # -- instances

    def instances_of(self, gatherer: str, app: Optional[str] = None) -> List[Instance]:
        """The gatherer's open instances (of `app`), as they were opened."""
        self._load(gatherer)
        with self.lock:
            return [i for i in self.instances.values() if i.gatherer == gatherer and (app is None or i.app == app)]

    def open_instances(self) -> Dict[str, dict]:
        """{instance id: the instance as listed (`listed`'s), and the agents attached to it} of every open instance the
        host holds -- those of the groups read so far (`groups`'s; `load_groups` reads every group's, once an app follows
        them: apps/home.py): the home's (server.py's `read_home`), which a stream follows (home.watch), so nothing reads
        `listed` over and over. The home's own (HOME) among them, read first."""
        self._load(HOME)
        with self.lock:
            return {i.id: {**i.to_dict(), "attached": sorted(self.attached.get(i.id, ()))}
                    for i in self.instances.values()}

    def load_groups(self, gatherers: Iterable[str]) -> None:
        """Each group's records read (`_load`, once a group: as the page's first list of its apps reads them), then
        the home's streams told (`told`) of each group whose open instances that read brought, so the home lists
        every group's (home.read and home.watch, following them: apps/home.py). One group's trouble is not the
        others'. In the home's one database, its records read once for them all: each group's read is every group's
        (`_load`), which a home of many groups -- an actor on its own is one -- read again for each."""
        before = self.groups()
        with self.lock:
            left = [g for g in gatherers if g not in self.loaded]
        one = False
        if len(left) > 1:
            try:
                one = self.events_log.one_log()
            except Exception:  # noqa: BLE001 - each read for itself, as before
                one = False
        for n, g in enumerate(left):
            try:
                if one and n:
                    self._loaded_with(g)
                else:
                    self._load(g)
            except Exception as exc:  # noqa: BLE001 - its apps read when the page asks for them, as before
                print(f"platform: {g}'s apps not read now: {exc}", file=sys.stderr, flush=True)
                one = False                                    # (the rest read each for itself)
        now = self.groups()
        brought = sorted({g for i, g in now.items() if before.get(i) != g})
        for g in brought if self.told is not None else ():
            try:
                self.told(g)
            except Exception:  # noqa: BLE001 - the home has them at its next read all the same
                pass

    def groups(self) -> Dict[str, str]:
        """{instance id: its group now} of the open instances the host holds -- those of the groups read so far, which
        are all the page has listed (`listed`): the home's (server.py's `read_home`), so the list puts an app that moved
        where the home has its task, not where it read the app last."""
        with self.lock:
            return {i.id: i.gatherer for i in self.instances.values()}

    def instance(self, gatherer: str, instance_id: str, app: Optional[str] = None) -> Instance:
        self._load(gatherer)
        with self.lock:
            i = self.instances.get(instance_id)
        if i is None or i.gatherer != gatherer or (app is not None and i.app != app):
            raise AppError(f"{instance_id}: no such instance{' of ' + app if app else ''} in {gatherer}", 404)
        return i

    def open(self, name: str, gatherer: str, folder: Optional[str] = None, args: Optional[dict] = None,
             by: str = "user") -> Instance:
        """The app's instance for `gatherer` and `folder`, as its manifest's `instances` says: the open one where
        there is one to be (one per gatherer, folder or checkout), else a new one, opened by its backend (when it has
        one) and kept (`app_opened`)."""
        m = self.hosted(name).manifest
        if gatherer == HOME and not _first_party(m):
            raise AppError(f"{m.label}: only an app that comes with Galaxia has an instance of the home's own (no group)",
                           403)
        self._load(gatherer)
        folder = _folder(folder)
        if m.instances != "many":                        # (each one's checkout found outside the lock: git's)
            key = _instance_key(m.instances, folder)
            with self.lock:
                held = [i for i in self.instances.values() if i.app == name and i.gatherer == gatherer]
            for i in held:
                if _instance_key(m.instances, i.folder) == key:
                    return i
        made = Instance(id=secrets.token_hex(8), app=name, gatherer=gatherer, folder=folder)
        if m.backend.python or m.backend.command:
            got = self.backend(name).open(made, dict(args or {}))
            made = Instance(id=made.id, app=name, gatherer=gatherer, folder=made.folder, title=got.title,
                            data=dict(got.data))                    # the app's title and data; the rest the host's
        with self.lock:
            self.instances[made.id] = made
            self.attached.setdefault(made.id, set())
        self._record(made, "app_opened", {"instance": made.to_dict(), "by": by})
        self._ring(made)
        self._changed(gatherer)
        return made

    def adopt(self, name: str, gatherer: str, instance_id: str, folder: Optional[str], channel: str) -> Instance:
        """An instance the app had before it was an app here -- its actor's stored role, {"<app>": key} -- kept as one
        whose id is that key (its backend finds its own data by it: `open`'s args say `adopted`), the actor attached.
        Once: the instance open already, only the attachment is made, if it is not."""
        self._load(gatherer)
        with self.lock:
            i = self.instances.get(instance_id)
        if i is None:
            if not re.fullmatch(r"[0-9a-f]{16}", instance_id or ""):
                raise AppError(f"{instance_id!r}: not an instance's id")
            m = self.hosted(name).manifest
            made = Instance(id=instance_id, app=name, gatherer=gatherer, folder=_folder(folder))
            if m.backend.python or m.backend.command:
                got = self.backend(name).open(made, {"adopted": True})
                made = Instance(id=made.id, app=name, gatherer=gatherer, folder=made.folder, title=got.title,
                                data=dict(got.data))
            with self.lock:
                self.instances[made.id] = made
                self.attached.setdefault(made.id, set())
            self._record(made, "app_opened", {"instance": made.to_dict(), "by": "adopted"})
            i = made
        elif i.app != name or i.gatherer != gatherer:
            raise AppError(f"{instance_id}: an instance of {i.app} in {i.gatherer}", 409)
        if channel:
            self.attach(gatherer, i.id, channel, by="adopted")
        return i

    def native_link(self, send: Callable[[str], None], close: Callable[[], None]) -> Callable[[Optional[str]], None]:
        """The ag desktop app connected (api/apps.py's /api/desktop; desktop.py): its link handed to each app that asks
        `native_view` (App.native; an app in its own process, a stream both ways) -- each message the app sends tagged with its name
        ("app"), so the desktop app keeps each app's pages apart; each message from the desktop app given to the app it
        names (naming none, as a desktop app from before apps did: the only such app). Returns what takes each message
        from the desktop app (None: the link gone)."""
        takers: Dict[str, Callable[[Optional[str]], None]] = {}
        for name, h in sorted(self.apps.items()):
            m = h.manifest
            if not m.capabilities.native_view or not (m.backend.python or m.backend.command):
                continue
            try:
                took = self.backend(name).native(lambda text, n=name: send(_tagged(text, n)), close)
            except Exception:  # noqa: BLE001 - an app that fails to take it goes without its native pages
                took = None
            if took is not None:
                takers[name] = took

        def got(text: Optional[str]) -> None:
            if text is None:
                for take in takers.values():
                    take(None)
                return
            try:
                name = json.loads(text).get("app")
            except (ValueError, AttributeError):
                return
            if name is None and len(takers) == 1:
                name = next(iter(takers))
            take = takers.get(name)
            if take is not None:
                take(text)
        return got

    def guard(self, gatherer: str, channel: str, path: str) -> Optional[str]:
        """Why the agent must not change `path` with its harness's own edit tools: the first refusal of an app it is
        attached to whose manifest asks `edit_guard` (App.guard); None: it may."""
        for i in self.attached_to(gatherer, channel):
            h = self.hosted(i.app)
            if not h.manifest.capabilities.edit_guard:
                continue
            try:
                said = self.backend(i.app).guard(i, path, Caller(channel=channel, gatherer=gatherer))
            except Exception:  # noqa: BLE001 - an app that fails to say lets the edit be
                said = None
            if said:
                return str(said)
        return None

    def close_instance(self, gatherer: str, instance_id: str, by: str = "user") -> None:
        """The instance closed -- by the user (`by`), its app itself (instances.close), its group's merge: its backend
        told, its agents detached; and the pages told at once (`told`: the home read again, which no longer has it in
        its `app_groups`, and its apps read again: its row gone), not once its record is written; and its panels' pages
        told it closed, and by whom (`closed`), which close it as the user's × does -- but where its group's merge
        closed it ("group"), whose own move shows the panel anew (frontend's apps/host.ts, layout/app-panels.ts)."""
        i = self.instance(gatherer, instance_id)
        m = self.hosted(i.app).manifest
        if m.backend.python or m.backend.command:
            self.backend(i.app).close(i)
        self.tell(i, {"ag": "instance", "attached": [], "name": i.name, "closed": by})   # its pages' panels: by whom
        self.contributions.closed(i.id)                        # its badges taken off
        with self.lock:
            self.instances.pop(i.id, None)
            channels = self.attached.pop(i.id, set())
        for c in sorted(channels):
            self._record(i, "app_detached", {"by": by}, channel=c)
        self._record(i, "app_closed", {"by": by})
        self._ring(i)                                              # (the home told too: `told`, at once)
        self._changed(gatherer)

    def rename(self, gatherer: str, instance_id: str, name: Any, by: str = "user") -> Instance:
        """The instance called `name` by the user -- its spaces made one, NAME_CHARS at most; "": not named, its own title
        shown again (`app_named`) -> it, renamed. Its panels told (`_ring`)."""
        i = self.instance(gatherer, instance_id)
        text = " ".join(str(name or "").split())[:NAME_CHARS].strip()
        if text == i.name:
            return i
        with self.lock:
            i = self.instances[i.id] = replace(self.instances.get(i.id, i), name=text)
        self._record(i, "app_named", {"name": text, "by": by})
        self._ring(i)
        self._changed(gatherer)
        return i

    def regroup(self, gatherer: str, instance_id: str, to: str) -> Instance:
        """The instance moved from group `gatherer` to `to`, with its task's or folder's actors (groups.py): listed,
        reached by its agents and heard by its group's there from now on (`app_regrouped`) -> it, moved. Its panels
        told (`_ring`); a panel opened for its old group is opened again by the page."""
        i = self.instance(gatherer, instance_id)
        if not to or to == gatherer:
            return i
        if gatherer == HOME:
            raise AppError(f"{instance_id}: the home's own, in no group to move from", 409)
        with self.lock:
            i = self.instances[i.id] = replace(self.instances.get(i.id, i), gatherer=to)
        self._record(i, "app_regrouped", {"group": to, "was": gatherer})
        self._ring(i)
        self._changed(gatherer)
        self._changed(to)
        return i

    def folded(self, was: str, instance: Instance, title: str) -> None:
        """The group `was` (its title `title`) merged into `instance`'s (groups.py's `merge`): what the app keeps for
        `was` apart from its instances carried into `instance`'s group (App.folded). An app that fails at it, or knows
        no such call (one in its own process, older than it), is left as it was: the merge is done all the same."""
        m = self.hosted(instance.app).manifest
        if not (m.backend.python or m.backend.command):
            return
        try:
            self.backend(instance.app).folded(instance, was, title)
        except Exception as exc:  # noqa: BLE001 - one app's trouble is not the merge's
            print(f"platform: {instance.app} kept nothing of {was} for {instance.gatherer}: {exc}",
                  file=sys.stderr, flush=True)

    def sleep_instance(self, gatherer: str, instance_id: str) -> None:
        """The instance put to sleep (its task closed: task_links.py): its backend lets go of what runs for it, the
        instance kept open, its agents attached -- used again, it comes back as it was (App.sleep)."""
        i = self.instance(gatherer, instance_id)
        m = self.hosted(i.app).manifest
        if m.backend.python or m.backend.command:
            self.backend(i.app).sleep(i)

    def attach(self, gatherer: str, instance_id: str, channel: str, by: str = "user") -> None:
        """An agent attached to the instance: its tool calls go to it, and the app may tell it what it does. Kept and
        its panels told at once; its backend told after (`_tell_backend`)."""
        i = self.instance(gatherer, instance_id)
        if not channel:
            raise AppError("attach: which agent (its channel)?")
        if gatherer == HOME:
            raise AppError(f"{instance_id}: the home's own -- no agent is attached to it", 409)
        if self.attachable is not None and not self.attachable(gatherer, channel):
            raise AppError(f"{channel} is the coordinator agent, which can use every app without being attached", 403)
        with self.lock:
            if channel in self.attached.setdefault(i.id, set()):
                return
            self.attached[i.id].add(channel)
        self._record(i, "app_attached", {"by": by}, channel=channel)
        self._ring(i)                                              # its panels told first; then its backend, after
        h = self.hosted(i.app)
        if h.manifest.backend.python or h.manifest.backend.command:
            self._tell_backend(i, channel, True)

    def detach(self, gatherer: str, instance_id: str, channel: str, by: str = "user") -> None:
        i = self.instance(gatherer, instance_id)
        with self.lock:
            if channel not in self.attached.get(i.id, set()):
                return
            self.attached[i.id].discard(channel)
        self._record(i, "app_detached", {"by": by}, channel=channel)
        self._tell_backend(i, channel, False)
        self._ring(i)

    # -- what a backend is told of its agents

    def _tell_backend(self, instance: Instance, channel: str, attached: bool) -> None:
        """The app's backend told the agent `channel` was attached to the instance (its backend started for it, if it
        isn't), or detached (only a backend running): after, on a thread of the app's own, in the order they came --
        so whoever attached it, a request (a task made: task_links.py) or an app, is answered at once, whatever the
        backend's handler does (Notepad's reads what it holds, which waits for the host's records written before
        it). One closed meanwhile is told nothing more."""
        with self.lock:
            told = self._backends_told.get(instance.app)
            if told is None:
                told = self._backends_told[instance.app] = queue.Queue()
                threading.Thread(target=self._telling, args=(instance.app, told), name=f"app-host-tells-{instance.app}",
                                 daemon=True).start()
        told.put((instance.id, channel, attached))

    def _telling(self, name: str, told: "queue.Queue") -> None:
        while True:
            item = told.get()
            if item is None:
                return
            if isinstance(item, threading.Event):                  # (`told_backends`)
                item.set()
                continue
            iid, channel, attached = item
            with self.lock:
                i, h = self.instances.get(iid), self.apps.get(name)
                closing = getattr(self, "_closed", False)
            if i is None or h is None or i.app != name or closing:  # closed, its app gone, or the host: nothing to tell
                continue
            try:
                if attached:
                    self.backend(name).attached(i, channel)
                elif h.app is not None:
                    h.app.detached(i, channel)
            except Exception as exc:  # noqa: BLE001 - an app's failure is its own, never the attaching's
                if not getattr(self, "_closed", False):            # (the host closing: its backends stopped)
                    print(f"platform: {name} not told {channel} was {'attached to' if attached else 'detached from'} "
                          f"{iid}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)

    def told_backends(self, timeout: float = 30.0) -> None:
        """Each backend told of every attachment and detachment made so far (`_tell_backend`), waited for: for tests."""
        with self.lock:
            if getattr(self, "_closed", False):
                return
            queues = list(self._backends_told.values())
        for told in queues:
            done = threading.Event()
            told.put(done)
            done.wait(timeout)

    # -- notifications to the user

    def notify(self, name: str, instance: Instance, title: Any, text: Any = "", key: Any = None, show: Any = ("ag",),
               where: Any = None) -> str:
        """A notification of app `name`'s to the user (app_backend.py's Host.notify), for one whose manifest asks `notify`:
        recorded in the instance's gatherer (`app_notified`), the page told once it is written. -> its id."""
        m = self.hosted(name).manifest
        if instance.app != name:
            raise AppError(f"{instance.id}: not an instance of {name}", 403)
        if not m.capabilities.notify:
            raise AppError(f"{m.label} does not ask to send notifications (capabilities.notify)", 403)
        made = app_notices.made(title, text, key, show, where)
        self._record(instance, "app_notified", made)
        return made["id"]

    def settle_notice(self, gatherer: str, instance_id: str, which: Any, by: str = "user",
                      name: Optional[str] = None) -> None:
        """The instance's open notification `which` (its id, or every one of that key) settled: dismissed by the user,
        or cleared by its app (`name`, by "app")."""
        i = self.instance(gatherer, instance_id, name)
        how = "cleared" if by == "app" else "dismissed"
        self._record(i, "app_notice_settled", {**app_notices.settled(which, how), "by": by})

    # -- an app's own messages to its agents

    def send_agent(self, name: str, instance: Instance, channel: Any, text: Any) -> None:
        """A message of app `name`'s to an agent attached to `instance`, as the user (app_backend.py's Host.send_agent), for one
        whose manifest asks `message_agents`."""
        self._may_message(name, instance)
        if channel not in self.agents_of(instance):
            raise AppError(f"{channel}: not an agent attached to this {self.hosted(name).manifest.label}", 403)
        if not isinstance(text, str) or not text.strip():
            raise AppError("send_agent: what to say?")
        self.agents.send(instance.gatherer, str(channel), text, sender=name)

    def start_agent(self, name: str, instance: Instance, text: Any, label: Any = None, harness: Any = None,
                    model: Any = None, folder: Any = None) -> str:
        """A new agent of app `name`'s own, attached to `instance`, started with `text` (app_backend.py's Host.start_agent)
        -> its channel."""
        m = self._may_message(name, instance)
        if not isinstance(text, str) or not text.strip():
            raise AppError("start_agent: its first message?")
        where = folder or instance.folder or os.path.join(home_apps(), name, "agent")
        os.makedirs(where, exist_ok=True)
        return self.agents.start(self, instance, text, str(label or m.agent.name.format(
            app=m.label, folder=os.path.basename(where.rstrip("/")))), harness or None, model or None, where)

    def _may_message(self, name: str, instance: Instance) -> Manifest:
        m = self.hosted(name).manifest
        if instance.app != name:
            raise AppError(f"{instance.id}: not an instance of {name}", 403)
        if not m.capabilities.message_agents:
            raise AppError(f"{m.label} does not ask to message its agents (capabilities.message_agents)", 403)
        if self.agents is None:
            raise AppError("this host has no agents to message", 404)
        return m

    def _may_use(self, instance: Instance, caller: Caller) -> bool:
        if self.may_use is not None:
            return bool(self.may_use(instance, caller))
        return caller.channel in self.agents_of(instance)

    def _reaches(self, instance: Instance, channel: str) -> bool:
        """Whether an app may put events in, or read them from, the channel of the agent `channel`: one attached to the
        instance, or one that may use it (a group's app, used by an agent of the group attached to none)."""
        return channel in self.agents_of(instance) or (self.may_use is not None and self._may_use(
            instance, Caller(channel=channel, gatherer=instance.gatherer)))

    def _changed(self, gatherer: str) -> None:
        if self.changed is not None and gatherer != HOME:          # (the home's own: no agent's access to settle)
            try:
                self.changed(gatherer)
            except Exception as exc:  # noqa: BLE001 - what agents are told is never the change's failure
                print(f"platform: apps' access in {gatherer} not settled: {exc}", file=sys.stderr, flush=True)

    def tell_agent(self, gatherer: str, channel: str, text: str, record: dict) -> None:
        """An agent told of a change of the instances it may use (access.py's `settle`): `text`, a message in its
        conversation from the stream "Apps", and `record` kept beside it (`app_access`), both in its channel."""
        from . import access                                        # (it imports nothing of this module)
        own = {"app": str(record.get("app") or "apps"), "instance": str(record.get("instance") or "")}
        said = {**context_stream(access.STREAM, access.AUTHOR, text), "properties": own}
        self._write(gatherer, {"channel": channel},
                    [said, {"type": "app_access", "payload": {**record, "at": time.time()}, "properties": own}],
                    [app_events.host_type("app_access")])

    def panels_of(self, instance: Instance) -> int:
        """How many panels of the instance are open: its streams that take its backend's messages."""
        with self.lock:
            return sum(1 for s in self.subs if s.instance.id == instance.id and s.messages)

    def agents_of(self, instance: Instance) -> List[str]:
        with self.lock:
            return sorted(self.attached.get(instance.id, ()))

    def attached_to(self, gatherer: str, channel: str) -> List[Instance]:
        """The instances an agent is attached to."""
        self._load(gatherer)
        with self.lock:
            return [self.instances[i] for i, cs in self.attached.items()
                    if channel in cs and i in self.instances and self.instances[i].gatherer == gatherer]

    # -- events

    def insert(self, name: str, instance: Instance, events: List[dict], channel: Optional[str] = None) -> None:
        """An app's `events` (ag's insert shape) put into its instance's gatherer, after the host's checks: each of a
        type it may insert (its own, declared; or a context type, with readable `text`); with `channel`, one of the
        instance's agents'. The host's properties are set here, and its own types declared to ag first."""
        m = self.hosted(name).manifest
        if instance.app != name:
            raise AppError(f"{instance.id}: not an instance of {name}", 403)
        if instance.gatherer == HOME:
            raise AppError(f"{instance.id}: the home's own -- in no group, it keeps no events", 409)
        if channel is not None and not self._reaches(instance, channel):
            raise AppError(f"{channel}: not an agent that may use this {m.label}", 403)
        if not isinstance(events, list) or not events:
            raise AppError("events: a list of {type, payload, ...}")
        out, declared = [], {}
        merged = None                                       # the home's one database: asked once, if an event needs it
        for e in events:
            if not isinstance(e, dict) or not isinstance(e.get("type"), str) or "payload" not in e:
                raise AppError(f"not an event: {str(e)[:120]}")
            t = e["type"]
            if not m.may_insert(t):
                raise AppError(f"{t}: not an event type {name} may insert (its own, declared, or "
                               f"{' or '.join(CONTEXT_TYPES)})", 403)
            if t in CONTEXT_TYPES:                          # in the shape ag's policies read
                try:
                    e = checked_event(e)
                except ValueError as exc:
                    raise AppError(str(exc)) from None
            own = e.get("properties") or {}
            if not isinstance(own, dict) or any(k in HOST_PROPERTY_NAMES for k in own):
                raise AppError(f"{t}: properties are an object, without the host's "
                               f"({', '.join(HOST_PROPERTY_NAMES)})")
            if t not in CONTEXT_TYPES:
                known = {p.name for p in m.event(t).properties}
                extra = [k for k in own if k not in known]
                if extra:
                    raise AppError(f"{t}: declares no property {', '.join(extra)}")
                declared[t] = app_events.event_type(m.event(t))
            # the host's properties on the event itself: ag declares a property an event carries on a type that lacks
            # it (the context types), where one given for the whole insert must be its type's already
            payload = e["payload"]
            if t == "context_stream" and isinstance(payload, dict) and isinstance(payload.get("stream"), str) \
                    and instance.id not in payload["stream"]:            # which one it is from, as tools name it
                with self.lock:
                    now = self.instances.get(instance.id, instance)
                payload = {**payload, "stream": stream_of(payload["stream"], now)}
            if channel is None and t in CONTEXT_TYPES and isinstance(payload, dict):
                merged = self._merged() if merged is None else merged
                if merged:                                  # the home's one database: its group's agents alone
                    payload = {**payload, "group": instance.gatherer}
            ev = {"type": t, "payload": payload, **({"text": e["text"]} if isinstance(e.get("text"), str) else {}),
                  "properties": {**own, "app": name, "instance": instance.id}}
            if e.get("id"):
                ev["id"] = f"{name}:{instance.id}:{e['id']}"     # one app's ids never another's
            out.append(ev)
        self._write(instance.gatherer, {"channel": channel} if channel else {}, out, list(declared.values()))

    def _merged(self) -> bool:
        """Whether every group's log is the home's one database (core's home, events_log.py); AppError if it can't be told."""
        try:
            return self.events_log.one_log()
        except AgentAPIError as exc:
            raise AppError(str(exc), 503) from None

    def read(self, name: str, instance: Instance, types: Sequence[str], after: int = 0,
             channel: Optional[str] = None, limit: int = 500) -> List[dict]:
        """The events of `types` the app may read (its manifest's `may_read`), oldest first: its own types and the
        host's records of it, this instance's only; the context types, those it inserted for this instance; any
        other its capabilities name, its agents' only."""
        m = self.hosted(name).manifest
        if instance.app != name:
            raise AppError(f"{instance.id}: not an instance of {name}", 403)
        refused = [t for t in types if not m.may_read(t)]
        if refused:
            raise AppError(f"{', '.join(refused)}: not event types {name} may read", 403)
        agents = self.agents_of(instance)
        if channel is not None and not self._reaches(instance, channel):
            raise AppError(f"{channel}: not an agent that may use this {m.label}", 403)
        return self._read(instance, types, after, channel, agents, min(max(1, limit), READ_MAX))

    def _read(self, instance: Instance, types: Sequence[str], after: int, channel: Optional[str], agents: List[str],
              limit: int) -> List[dict]:
        """`read`'s events (AgentAPI's `app_events`), each as the app reads it: its own types, the host's records and the
        context types, those the instance's properties name; any other, those in its agents' channels."""
        own = [t for t in types if t.startswith(instance.app + ".") or t in HOST_RECORDS
               or t in CONTEXT_TYPES]
        theirs = [t for t in types if t not in own]
        got = []
        if own:
            got += self.agent_api.app_events(instance.gatherer, own, after=after, agent=channel, limit=limit,
                                             properties={"app": instance.app, "instance": instance.id})
        if theirs and agents:
            got += self.agent_api.app_events(instance.gatherer, theirs, after=after, agent=channel, agents=agents,
                                             limit=limit)
        got.sort(key=lambda e: e.row)
        return [{"row_id": e.row, "type": e.type, "payload": e.payload, "text": e.text, "at": e.at,
                 "properties": e.properties} for e in got[:limit]]

    # -- tools and the panel's own requests

    def call(self, name: str, instance: Instance, tool: str, args: dict, caller: Caller,
             from_panel: bool = False, reaches_all: bool = False) -> ToolResult:
        """A call of the app's tool, by an agent attached to the instance (or the user, through the panel:
        `caller.channel` None; or, `reaches_all`, a gatherer's own agent, attached to none), kept as `app_call`: to its
        backend, or -- a tool its panel answers -- to an open panel of the instance (`ask_panel`). A refusal is an error
        result, as the agent reads it."""
        m = self.hosted(name).manifest
        t = m.tool(tool)
        if instance.app != name or t is None:
            return ToolResult.error(f"{tool}: not a tool of {m.label}")
        if t.handled_by == "panel" and from_panel:
            return ToolResult.error(f"{tool}: its panel answers it, not its backend")
        if caller.channel is not None and not reaches_all and not self._may_use(instance, caller):
            return ToolResult.error(f"you may not use this {m.label}: it is not in your task")
        try:
            got = self.ask_panel(name, instance, tool, dict(args or {}), caller) if t.handled_by == "panel" else \
                self.backend(name).call(instance, tool, dict(args or {}), caller)
        except AppError as exc:
            got = ToolResult.error(str(exc))
        except Exception as exc:  # noqa: BLE001 - an app's bug is its call's error, not the host's
            got = ToolResult.error(f"{tool} failed: {type(exc).__name__}: {exc}")
        self._record(instance, "app_call", {"tool": tool, "ok": not got.is_error}, channel=caller.channel)
        return got

    def ask_panel(self, name: str, instance: Instance, tool: str, args: dict, caller: Caller) -> ToolResult:
        """A tool its panel answers, asked of the instance's open panels -- each told {"ag": "call", id, tool, args,
        caller}; the first answer (`answer_panel`) is the call's. Waits `page_wait` for a panel to be open, then
        `tool_wait` for its answer."""
        label = self.hosted(name).manifest.label
        end = time.time() + self.page_wait
        while not any(s.instance.id == instance.id and s.messages for s in list(self.subs)):
            if time.time() >= end:
                return ToolResult.error(f"{tool}: {label}'s panel answers it, and none is open: ask the user to "
                                        f"open {label}")
            time.sleep(0.2)
        cid = secrets.token_hex(8)
        waiting = {"done": threading.Event(), "result": None, "instance": instance.id}
        with self.lock:
            self.asked[cid] = waiting
        try:
            self.tell(instance, {"ag": "call", "id": cid, "tool": tool, "args": args, "caller": caller.to_dict()})
            if not waiting["done"].wait(self.tool_wait):
                return ToolResult.error(f"{tool}: {label}'s panel did not answer within {self.tool_wait:g} s")
            return waiting["result"]
        finally:
            with self.lock:
                self.asked.pop(cid, None)

    def answer_panel(self, instance: Instance, cid: str, result: dict) -> None:
        """A panel's answer to a call it was asked (`ask_panel`): MCP's result, {content, isError}."""
        with self.lock:
            waiting = self.asked.get(cid)
        if waiting is None or waiting["instance"] != instance.id:
            raise AppError(f"{cid}: no call of this instance waits for an answer", 404)
        if not isinstance(result, dict) or not isinstance(result.get("content"), list):
            raise AppError("result: {content: [...], isError?}")
        waiting["result"] = ToolResult.from_dict(result)
        waiting["done"].set()

    def request(self, name: str, instance: Optional[Instance], method: str, path: str, query: Dict[str, str],
                body: bytes) -> Response:
        return self.backend(name).request(instance, method, path, query, body)

    # -- live

    def subscribe(self, name: str, instance: Instance, types: Sequence[str], after: int = 0,
                  messages: bool = True, channel: Optional[str] = None) -> Tuple[_Sub, Callable]:
        """A panel following the instance: each new event of `types` (`channel`: in that agent's channel alone) as
        ("event", row) and -- with `messages`: one stream of a panel's has them, so a tool call reaches it once -- each
        message its backend sends its panels as ("message", value), on the subscription's queue; and how to stop."""
        m = self.hosted(name).manifest
        refused = [t for t in types if not m.may_read(t)]
        if refused:
            raise AppError(f"{', '.join(refused)}: not event types {name} may read", 403)
        if channel is not None and not self._reaches(instance, channel):
            raise AppError(f"{channel}: not an agent that may use this {m.label}", 403)
        sub = _Sub(name, instance, tuple(types), after, messages, channel)
        with self.lock:
            self.subs.append(sub)
        self._rung.put(instance.gatherer)

        def leave() -> None:
            with self.lock:
                if sub in self.subs:
                    self.subs.remove(sub)
        return sub, leave

    def panel_opened(self, instance: Instance, panel: str) -> Callable[[], None]:
        """A panel of the instance connected (api/panel_socket.py): its backend told (App.panel_opened) -- in a thread
        of the panel's own, which tells it of the panel gone too, after, once the returned function is called."""
        h = self.apps.get(instance.app)
        gone = threading.Event()
        if h is None or not (h.manifest.backend.python or h.manifest.backend.command):
            return gone.set

        def tell() -> None:
            try:
                self.backend(instance.app).panel_opened(instance, panel)
            except Exception as exc:  # noqa: BLE001 - what its backend makes of it is not the panel's trouble
                print(f"platform: {instance.app} not told of its panel {panel}: {exc}", file=sys.stderr, flush=True)
            gone.wait()
            try:
                self.backend(instance.app).panel_closed(instance, panel)
            except Exception:  # noqa: BLE001 - its backend gone meanwhile
                pass
        threading.Thread(target=tell, name=f"app-{instance.app}-panel-{panel}", daemon=True).start()
        return gone.set

    def settings_changed(self, name: str, settings: Dict[str, Any]) -> None:
        """App `name`'s settings changed by the user (app_settings.py): its backend told (App.settings_changed), in a
        thread of its own, if it runs; its open panels told by the server (api/panel_socket.py's `settings_changed`)."""
        h = self.apps.get(name)
        if h is None or h.app is None:
            return
        app = h.app

        def tell() -> None:
            try:
                app.settings_changed(dict(settings))
            except Exception as exc:  # noqa: BLE001 - its own trouble
                print(f"platform: {name} not told of its settings: {exc}", file=sys.stderr, flush=True)
        threading.Thread(target=tell, name=f"app-{name}-settings", daemon=True).start()

    def tell(self, instance: Instance, message: Any) -> None:
        with self.lock:
            subs = [s for s in self.subs if s.instance.id == instance.id and s.messages]
        for s in subs:
            s.queue.put(("message", message))

    def rung(self, gatherer: Optional[str]) -> None:
        """The hub's word that `gatherer` changed (None: any): its subscriptions read again."""
        self._rung.put(gatherer)

    def _ring(self, instance: Instance) -> None:
        """The instance's word -- its name, its agents -- told its pages' panels at once, and the home read again for its
        streams (`told`: the home lists every open instance)."""
        with self.lock:
            now = self.instances.get(instance.id, instance)
        self.tell(instance, {"ag": "instance", "attached": self.agents_of(instance), "name": now.name})
        if self.told is not None:
            try:
                self.told(now.gatherer)
            except Exception:  # noqa: BLE001 - the home has it with its record's write all the same
                pass

    def _following(self) -> None:
        while True:
            g = self._rung.get()
            if g is None:
                return
            time.sleep(0.05)                                       # a burst of rings, read once
            gs = {g}
            while not self._rung.empty():
                more = self._rung.get_nowait()
                if more is None:
                    return
                gs.add(more)
            with self.lock:
                subs = [s for s in self.subs if s.instance.gatherer in gs or None in gs]
            for s in subs:
                while True:                                        # until caught up, a batch at a time
                    try:
                        rows = self.read(s.app, s.instance, s.types, s.after, s.channel)
                    except (AppError, AgentAPIError, sqlite3.Error):
                        break
                    for r in rows:
                        s.after = max(s.after, r["row_id"])
                        s.queue.put(("event", r))
                    if len(rows) < 500:
                        break

    # -- the host's records

    def _record(self, instance: Instance, kind: str, payload: dict, channel: Optional[str] = None) -> None:
        if instance.gatherer == HOME:                              # the home's own: kept in the application's database
            return self._record_home(instance, kind)
        props = {"app": instance.app, "instance": instance.id, **({"channel": channel} if channel else {})}
        self._write(instance.gatherer, props, [{"type": kind, "payload": {**payload, "at": time.time()}}],
                    [app_events.host_type(kind)])

    def _write(self, gatherer: str, properties: dict, events: List[dict], types: List[EventTypeSpec]) -> None:
        self._writes.put((gatherer, properties, events, types))

    @property
    def events_log(self):
        """The platform's writes of events (events_log.py): to the home's log service."""
        if self._events_log is None:
            from . import events_log, galaxia_home
            self._events_log = events_log.EventsLog(galaxia_home.home(), service=self.log_service)
        return self._events_log

    def _insert(self, gatherer: str, properties: dict, events: List[dict], types: List[EventTypeSpec]) -> None:
        """A write, to the log service (events_log.py): in the channel its properties name, with the rest of them."""
        self.events_log.insert(gatherer, events, properties, types)

    def flush(self, timeout: float = 30.0) -> None:
        """Everything handed to be written, written (for tests, and before a read that needs it); at once, closed. A
        write held for a gatherer with no database yet (`_writing`) is not waited for: it can't be read either."""
        if not self._writer.is_alive() or threading.current_thread() is self._writer:   # its own: nothing to wait on
            return
        done = threading.Event()
        self._writes.put(done)
        done.wait(timeout)

    def _writing(self) -> None:
        """The writes, in order -- those queued together written together: each run of one gatherer's in one insert
        (`_write_run`: AgentAPI's, a few milliseconds in the agent layer's process, and a call over its socket) and a
        read waits for every write queued before it (`flush`). A gatherer with no database yet (a new
        one, before its first agent's first call) holds its writes -- the later ones behind the first, in order -- and
        they are tried again every HELD_RETRY seconds once its database is there, never holding up another gatherer's
        writes, nor a flush."""
        while True:
            try:
                item = self._writes.get(timeout=HELD_RETRY if self._held else None)
            except queue.Empty:
                self._retry_held()
                continue
            batch: List[tuple] = []
            while isinstance(item, tuple):                       # what is queued already: up to the next flush or end
                batch.append(item)
                if len(batch) >= WRITES_TOGETHER:
                    item = False
                    break
                try:
                    item = self._writes.get_nowait()
                except queue.Empty:
                    item = False
            n = 0
            while n < len(batch):                                # each run of one gatherer's
                gatherer, m = batch[n][0], n
                while m < len(batch) and batch[m][0] == gatherer:
                    m += 1
                run, n = batch[n:m], m
                if gatherer in self._held:
                    for held in run:
                        self._hold(held)
                    self._retry_held()
                else:
                    self._write_run(run)
            if item is None:
                for gatherer, held in self._held.items():
                    print(f"platform: apps' {len(held)} record(s) not kept in {gatherer}: it has no database yet",
                          file=sys.stderr, flush=True)
                return
            if isinstance(item, threading.Event):
                item.set()

    def _write_run(self, run: List[tuple]) -> None:
        """Writes of one gatherer, in one insert: each event with its write's properties as its own (the channel among
        them), which ag gives it as it gives an insert's (an event's own properties). No database for
        the gatherer: each held, in order; another failure: each written alone, so one bad write loses only itself."""
        if len(run) == 1:
            self._write_one(run[0])
            return
        gatherer = run[0][0]
        events: List[dict] = []
        types: List[EventTypeSpec] = []
        for _, props, evs, tys in run:
            for e in evs:
                own = e.get("properties") if isinstance(e.get("properties"), dict) else {}
                events.append({**e, "properties": {**own, **props}})
            types += [t for t in tys if t not in types]
        try:
            self._write_fn(self.agent_api.runs_under(gatherer), {}, events, types)
        except Exception as exc:  # noqa: BLE001 - written one by one instead: a lost record is a line in the log
            if NO_DATABASE in str(exc) or LOG_DOWN in str(exc):
                for item in run:
                    self._hold(item)
                return
            for item in run:
                self._write_one(item)
            return
        self._written(gatherer, events)

    def _write_one(self, item: tuple) -> bool:
        """One write; False if its gatherer has no database yet (held, then)."""
        gatherer, props, events, types = item
        try:                                          # an actor on its own's: as the group it left (AgentAPI's)
            self._write_fn(self.agent_api.runs_under(gatherer), props, events, types)
        except Exception as exc:  # noqa: BLE001 - a lost record is a line in the log, never the reader's
            if NO_DATABASE in str(exc) or LOG_DOWN in str(exc):
                self._hold(item)
                return False
            print(f"platform: apps' {', '.join(e['type'] for e in events)} not kept in {gatherer}: {exc}",
                  file=sys.stderr, flush=True)
        self._written(gatherer, events)
        return True

    def _written(self, gatherer: str, events: List[dict]) -> None:
        """The hub's word that the gatherer changed (its panels' streams read again), and the page's, for a record
        that changes what it shows (TOLD)."""
        self.rung(gatherer)
        if self.told is not None and any(e["type"] in TOLD for e in events):
            try:
                self.told(gatherer)
            except Exception:  # noqa: BLE001 - the page reads it next time all the same
                pass

    def _hold(self, item: tuple) -> None:
        held = self._held.setdefault(item[0], [])
        held.append(item)
        if len(held) > HELD_MAX:
            del held[0]

    def _retry_held(self) -> None:
        """Each gatherer's held writes, in order, once its database is there."""
        for gatherer in list(self._held):
            try:
                if not self.events_log.has_log(gatherer):
                    continue
            except AgentAPIError:                                   # not told now: tried again later
                continue
            held = self._held.pop(gatherer)
            for n, item in enumerate(held):
                if not self._write_one(item):                       # (held again: the rest after it, as they were)
                    self._held[gatherer] = self._held.get(gatherer, []) + held[n + 1:]
                    break

    def _record_home(self, instance: Instance, kind: str) -> None:
        """An instance of the home's own (HOME) kept as it opens or is named, forgotten as it closes (home_instances.py);
        nothing else of it is kept. A failure is said, never the change's."""
        try:
            if kind in ("app_opened", "app_named"):
                with self.lock:
                    now = self.instances.get(instance.id, instance)
                home_instances.keep(now.to_dict())
            elif kind == "app_closed":
                home_instances.forget(instance.id)
        except Exception as exc:  # noqa: BLE001 - the instance is what the host holds all the same
            print(f"platform: the home's own {instance.app} not kept ({exc})", file=sys.stderr, flush=True)

    def _loaded_with(self, gatherer: str) -> None:
        """The gatherer's records taken as read with another group's of the home's one database (`load_groups`): its
        instances among them, it counted as read, and what follows a group's read told (`loaded_then`)."""
        with self.lock:
            if gatherer in self.loaded:
                return
            self.loaded.add(gatherer)
        if self.loaded_then is not None:
            try:
                self.loaded_then(gatherer)
            except Exception:  # noqa: BLE001 - what is told of it is not what reads it
                pass

    def _load(self, gatherer: str) -> None:
        """The gatherer's apps' records read, once: its open instances and their agents. What the host handed its writer
        is written first: in the home's one database every group's records are read (_host_records), and what is read
        is added to what the host holds -- a detach or a close not yet written would come back. The home's own (HOME):
        those kept in the application's database (home_instances.py), of apps found now."""
        with self.lock:
            if gatherer in self.loaded:
                return
            self.loaded.add(gatherer)
        if gatherer == HOME:
            try:
                kept = home_instances.stored()
            except Exception as exc:  # noqa: BLE001 - none read now: opened again as they are asked for
                print(f"platform: the home's own instances not read ({exc})", file=sys.stderr, flush=True)
                kept = []
            with self.lock:
                for d in kept:
                    try:
                        inst = Instance.from_dict(d)
                    except (KeyError, TypeError):
                        continue
                    if inst.app in self.apps and inst.gatherer == HOME:
                        self.instances.setdefault(inst.id, inst)
                        self.attached.setdefault(inst.id, set())
            return
        self.flush()
        opened: Dict[str, Instance] = {}
        attached: Dict[str, Set[str]] = {}
        for kind, inst, channel, payload in self._host_records(gatherer):
            if kind == "app_opened" and isinstance(payload.get("instance"), dict):
                try:
                    opened[inst] = Instance.from_dict(payload["instance"])
                except (KeyError, TypeError):
                    continue
                attached.setdefault(inst, set())
            elif kind == "app_named" and inst in opened:
                opened[inst] = replace(opened[inst], name=str(payload.get("name") or ""))
            elif kind == "app_regrouped" and inst in opened and payload.get("group"):
                opened[inst] = replace(opened[inst], gatherer=str(payload["group"]))
            elif kind == "app_closed":
                opened.pop(inst, None)
                attached.pop(inst, None)
            elif kind == "app_attached" and inst in opened and channel:
                attached.setdefault(inst, set()).add(channel)
            elif kind == "app_detached" and channel:
                attached.get(inst, set()).discard(channel)
        for i, inst in list(opened.items()):                   # an app no longer found: another that replaces it takes
            if inst.app not in self.apps:                     # its instance, if one wants it
                opened[i] = self._taken_over(inst) or inst
        with self.lock:
            for i, inst in opened.items():
                if inst.app in self.apps:                          # an app no longer found: its instances wait for it
                    self.instances.setdefault(i, inst)
                    self.attached.setdefault(i, set()).update(attached.get(i, ()))
        if self.loaded_then is not None:
            try:
                self.loaded_then(gatherer)
            except Exception:  # noqa: BLE001 - what is told of it is not what reads it
                pass

    def _taken_over(self, inst: Instance) -> Optional[Instance]:
        """An instance of an app no longer found, taken over by an app whose manifest `replaces` that app: the one whose
        backend wants it most (App.takes_over; ties, by name), as its own -- the same id, so its agents stay attached and
        its task, its name and its group are kept -- opened again by it (args {"replaced": the app it was}) and kept so
        (`app_opened`, by "replaced"). Taken by an app of access "group", it leaves its task as its group is read
        (task_links.py's `on_load`: such an app is in no task). None: no app takes it."""
        with self.lock:
            heirs = sorted(n for n, h in self.apps.items() if inst.app in h.manifest.replaces)
        best, most = None, 0
        for n in heirs:
            try:
                want = int(self.backend(n).takes_over(replace(inst, app=n)) or 0)
            except Exception:  # noqa: BLE001 - an app that can't say does not take it
                continue
            if want > most:
                best, most = n, want
        if best is None:
            return None
        try:
            got = self.backend(best).open(replace(inst, app=best), {"replaced": inst.app})
        except Exception:  # noqa: BLE001 - one it can't open waits, as its app's would
            return None
        made = replace(inst, app=best, title=got.title, data=dict(got.data))
        self._record(made, "app_opened", {"instance": made.to_dict(), "by": "replaced", "was": inst.app})
        return made

    def _host_records(self, gatherer: str) -> List[Tuple[str, str, Optional[str], dict]]:
        """(kind, instance, channel, payload) of the gatherer's app records that say which instances are open and who is
        attached (LOADED: `_load` reads no other -- no tool call, no notification, of which a home keeps thousands),
        in order (AgentAPI's `app_events`): each the instance's its properties name."""
        kinds = [k for k in HOST_RECORDS if k in LOADED]
        return [(e.type, e.properties["instance"], e.properties.get("channel"), e.payload)
                for e in self.agent_api.app_events(gatherer, kinds)
                if isinstance(e.payload, dict) and e.properties.get("instance")]

    def moved(self, gatherer: str, instance_id: str) -> Optional[str]:
        """The app the instance is now, once the gatherer's records are read -- another than its agent's role says, if
        an app took it over (`_taken_over`); None, no such instance open."""
        self._load(gatherer)
        with self.lock:
            i = self.instances.get(instance_id)
        return i.app if i is not None else None


def _first_party(m: Manifest) -> bool:
    """Whether app `m` comes with Galaxia (the installer's first_party): the page checks the system tier's calls of its
    own (`where` panel) by it, as the platform checks the rest."""
    from application_layer.installer.finding import first_party
    return first_party(m)


def _tagged(text: str, app: str) -> str:
    """A message of an app's to the desktop app, its name on it ("app")."""
    try:
        m = json.loads(text)
    except ValueError:
        return text
    return json.dumps({**m, "app": app}) if isinstance(m, dict) else text


class Bound(Host):
    """The Host an app's backend is given (app_backend.py's): the host's operations, for this app's instances only."""

    def __init__(self, host: AppHost, name: str):
        self._host, self._name = host, name

    def _own(self, instance: Instance) -> Instance:
        return self._host.instance(instance.gatherer, instance.id, self._name)

    def insert(self, instance, events, channel=None):
        self._host.insert(self._name, self._own(instance), list(events), channel)

    def read(self, instance, types, after=0, channel=None, limit=500):
        self._host.flush()                                          # what it inserted, readable
        return self._host.read(self._name, self._own(instance), list(types), after, channel, limit)

    def attached(self, instance):
        return self._host.agents_of(self._own(instance))

    def tell_panel(self, instance, message):
        self._host.tell(self._own(instance), message)

    def folder(self):
        return self._host.data_folder(self._name)

    def instances(self):
        with self._host.lock:
            return [i for i in self._host.instances.values() if i.app == self._name]

    def panels(self, instance):
        return self._host.panels_of(self._own(instance))

    def notify(self, instance, title, text="", key=None, show=("ag",), where=None):
        return self._host.notify(self._name, self._own(instance), title, text, key, show, where)

    def clear_notice(self, instance, which):
        i = self._own(instance)
        self._host.settle_notice(i.gatherer, i.id, which, by="app", name=self._name)

    def send_agent(self, instance, channel, text):
        self._host.send_agent(self._name, self._own(instance), channel, text)

    def start_agent(self, instance, text, name=None, harness=None, model=None, folder=None):
        return self._host.start_agent(self._name, self._own(instance), text, name, harness, model, folder)

    def docs(self):
        m = self._host.hosted(self._name).manifest
        if not m.capabilities.docs:
            raise AppError(f"{self._name} does not ask for the host's shared files (capabilities.docs)", 403)
        if self._host.docs is None:
            raise AppError("this host has no shared files", 404)
        return self._host.docs

    def instance_of(self, d: dict) -> Instance:
        """The instance an app names ({id, gatherer}): one of its own, as the host has it."""
        return self._host.instance(str(d.get("gatherer") or ""), str(d.get("id") or ""), self._name)


# ---------------------------------------------------------------- helpers


def _folder(folder: Optional[str]) -> Optional[str]:
    """An instance's folder as given -- a path shown with ~ (the new-tab page's), or relative -- made absolute, its links
    followed; none given, None."""
    return os.path.realpath(os.path.expanduser(folder)) if folder else None


_CHECKOUTS: Dict[Tuple[str, ...], str] = {}     # (a folder, git's question) -> its answer (`_git_dir`)
_CHECKOUTS_LOCK = threading.Lock()


def _instance_key(instances: str, folder: Optional[str]) -> Optional[str]:
    """What an instance of an app with `instances` ("one", "per-folder", "per-checkout", "per-repository") at `folder`
    is one of: none, the folder, its checkout's top, or its repository's (a worktree's: as its other worktrees')."""
    if instances == "one" or not folder:
        return None
    real = os.path.realpath(folder)
    if instances == "per-repository":
        got = _git_dir(real, "--path-format=absolute", "--git-common-dir")
        if got:
            return os.path.realpath(os.path.dirname(got) if os.path.basename(got) == ".git" else got)
        instances = "per-checkout"
    if instances == "per-checkout":
        got = _git_dir(real, "--show-toplevel")
        if got:
            return os.path.realpath(got)
    return real


def _git_dir(folder: str, *ask: str) -> Optional[str]:
    """git's answer for `folder` (`git rev-parse <ask>`), "" when it is in no checkout: asked once a folder, as a
    folder's checkout doesn't change -- an answer that failed to come (git missing, or slow past its timeout: None) is
    asked again next time."""
    with _CHECKOUTS_LOCK:
        if (folder, *ask) in _CHECKOUTS:
            return _CHECKOUTS[(folder, *ask)]
    try:
        done = subprocess.run(["git", "-C", folder, "rev-parse", *ask], capture_output=True, text=True, timeout=5,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    got = done.stdout.strip() if done.returncode == 0 else ""
    with _CHECKOUTS_LOCK:
        _CHECKOUTS[(folder, *ask)] = got
    return got


def _import(m: Manifest) -> App:
    """The backend class of an app in the host's process, imported from its folder as a package of its own (so two
    apps' modules of one name never meet): `python = "module:Class"`, module a file or package in the folder. (Not
    galaxia/utils/imports.py's `load`, which puts a folder on sys.path: two apps' modules of one name would be one.)"""
    module, cls = m.backend.python.split(":", 1)
    pkg = f"_ag_app_{m.name}"
    if pkg not in sys.modules:
        spec = importlib.util.spec_from_file_location(pkg, os.path.join(m.folder, "__init__.py"),
                                                      submodule_search_locations=[m.folder])
        mod = importlib.util.module_from_spec(spec)
        sys.modules[pkg] = mod
        if os.path.exists(os.path.join(m.folder, "__init__.py")):
            spec.loader.exec_module(mod)
    found = importlib.import_module(f"{pkg}.{module}")
    app = getattr(found, cls)()
    if not isinstance(app, App):
        raise AppError(f"{m.backend.python}: not an app_backend App")
    return app


def _agents_here() -> AgentAPI:
    """AgentAPI in this process over none of a server's parts: what a host made without the server's reaches its apps'
    events and their groups by (the calls it makes of it need none of those parts)."""
    from galaxia.agents.service import handlers as local
    from galaxia.agents.protocols import loopback     # (only for a host made alone)
    return loopback.chosen(local.alone())
