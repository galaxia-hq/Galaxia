"""The system tier's `home` calls (definition.SYSTEM; DESIGN.md, "The end", step 5): the whole home read and followed,
for Galaxia's own apps -- the Sidebar, Monitor, Groups, Notifications, the Launcher -- and the compositor, each answered
by what answers the page's route:

    home.read       GET /api/home: the host's home_view (server.py's: one read for every stream a change woke), cut to
                    `topics` (sync's home_of) -- every group's open apps read once first, where its `instances` are
                    followed (`_every_group`: as the page reads each group's, listing its apps)
    home.watch      /api/stream's `home` and `home-patch`: woken by the server's hub as the page's stream is, the home
                    whole first ({home, v}), then each read's changes from the one sent before ({v, base, changes}:
                    sync's Version.since, made once for every stream at that base), cut to `topics` (changes_of)
    apps.list       GET /api/apps: the host's `listed`, each app's on_task as the user chose it, the group's tasks
    home.monitor    monitor.py's `actors` (the Monitor's cards: apps/monitor)
    home.seen       POST /api/seen: seen.py's `look`

Each is `fn(c, args)`, c being calls.py's _Ctx: its host (the server's hub and home_view on it), AgentAPI (`c.agents`)
and the call's `incoming` (a stream's cancel)."""

import sqlite3
import sys
import time
from typing import Any, Dict, List, Optional

from galaxia.agents.model.errors import Refused
from galaxia_interface.protocol import Streamed

from application_layer.server.app_backend import AppError

from .. import app_policy, monitor, seen, sync, tasks

LOOK_EVERY = 1.0              # home.watch with no hub to wake it (a host made alone): how often it reads the home


def _topics(a: dict) -> Optional[List[str]]:
    """The home's fields a call follows (`topics`): none named, all of them."""
    got = a.get("topics")
    if got is None:
        return None
    if not all(isinstance(t, str) and t for t in got):
        raise AppError("topics: the home's fields, by name", 400)
    return list(got)


def _every_group(c: Any, topics: Optional[List[str]]) -> None:
    """Every group's open apps read, once (the host's `load_groups`, each group once a process), for a call that
    follows the home's `instances` -- the home lists those of the groups read so far, as the page's list of each
    group's apps reads them. Not read now (the agent layer's trouble): those read so far, as before."""
    load = getattr(c.host, "load_groups", None)
    if load is None or topics is not None and "instances" not in topics:
        return
    try:
        names = c.agents.group_names()
    except Exception as exc:  # noqa: BLE001 - the home lists those read so far
        print(f"platform: the groups' apps not read now ({exc})", file=sys.stderr, flush=True)
        return
    load(names)


def page_home(c: Any, woken: bool = False, versioned: bool = False):
    """The home as the page gets it, each actor with its avatar and hue: the server's shared read (home_view: `woken`,
    the one read every stream a change woke shares, read again only once another change rang); a host of its own, the
    home read now (views/home.py's, as its own Version for a stream). What any call listing agents answers from
    (calls.py's agents.list, pane.py's agents.view), so that an app lists them as the page does."""
    read = getattr(c.host, "home_view", None)
    if read is not None:
        return read(woken, versioned=versioned)
    from ..views import home as views_home
    got = views_home.home(c.agents)
    return sync.Version(0, got) if versioned else got


def read(c: Any, a: dict) -> dict:
    """The home now (GET /api/home), its fields `topics` alone, and `now`."""
    topics = _topics(a)
    _every_group(c, topics)
    got = page_home(c)
    return sync.home_of(got, topics) if topics is not None else got


def watch(c: Any, a: dict) -> Streamed:
    """The home as it changes (module doc): {home, v} first, then {v, base, changes} for each read that changes what is
    followed -- each read once for every stream a change woke, and also as time alone changes it (Running, Idle),
    looked at every KEEPALIVE; a read the platform's database keeps locked past its wait skipped, the next taken."""
    topics = _topics(a)
    hub = getattr(c.host, "hub", None)
    every = _keepalive() if hub is not None else LOOK_EVERY
    held: list = []                                  # its watch on the hub, once the stream runs: woken to cancel

    def items():
        watch = hub.watch(None, None) if hub is not None else None
        if watch is not None:
            held.append(watch)
        sent = None                                  # the read last sent: the changes are from it
        _every_group(c, topics)
        try:
            while not c.cancelled():
                if watch is not None:
                    woken = watch.wake.wait(every)
                    if c.cancelled():
                        return
                    if woken and sent is not None:
                        time.sleep(_coalesce())      # the rest of a burst
                    home, _, _ = watch.take()
                    if not (home or not woken):
                        continue
                else:
                    woken = True
                try:
                    got = page_home(c, woken, True)
                except (sqlite3.OperationalError, Refused) as exc:
                    print(f"platform: home.watch's home not read now ({exc})", file=sys.stderr, flush=True)
                    got = None
                if got is not None and got is not sent:
                    if sent is None:
                        sent = got
                        yield {"home": sync.home_of(got.home, topics) if topics is not None else got.home, "v": got.v}
                    else:
                        changes = got.since(sent)
                        if topics is not None:
                            changes = sync.changes_of(changes, topics)
                        if not sync.quiet(changes):
                            base, sent = sent, got
                            yield {"v": got.v, "base": base.v, "changes": changes}
                if watch is None and (c.incoming is None or c.incoming.cancelled.wait(every)):
                    return
        finally:
            if watch is not None:
                hub.drop(watch)
    return Streamed(items(), cancel=lambda: [w.wake.set() for w in held])


def apps_list(c: Any, a: dict) -> dict:
    """The apps found, those broken, and -- `group` named -- its open instances, the agents attached to each, its tasks
    and when they were read (GET /api/apps)."""
    group = str(a.get("group") or "")
    got = c.host.listed(group or None)
    got = {**got, "apps": app_policy.listed(got["apps"])}
    if not group:
        return got
    now = time.time()                                # (taken before they are read: no later than they are)
    return {**got, "tasks": tasks.of(group), "now": now}


def monitored(c: Any, a: dict) -> dict:
    """What each actor named is doing, its latest turn (the Monitor's cards): [[group, channel, cwd?], ...]."""
    wanted = []
    for p in a["actors"]:
        if not (isinstance(p, list) and len(p) in (2, 3) and all(isinstance(x, str) for x in p[:2]) and p[0]
                and (len(p) == 2 or p[2] is None or isinstance(p[2], str))):
            raise AppError("actors: [[group, channel, cwd?], ...]", 400)
        wanted.append((p[0], p[1], (p[2] if len(p) == 3 else None) or ""))
    return {"actors": monitor.actors(c.host, wanted)}


def looked(c: Any, a: dict) -> Dict[str, Dict[str, float]]:
    """Items of the home the user looked at (POST /api/seen): every one seen, after. Not rung, as the route's: the
    page that looked has it, the others with their next home."""
    try:
        return seen.look(a["seen"])
    except ValueError as exc:
        raise AppError(str(exc), 400) from None


def _keepalive() -> float:
    from .. import server
    return server.KEEPALIVE


def _coalesce() -> float:
    from .. import server
    return server.COALESCE


CALLS = {
    "home.read": read,
    "home.watch": watch,
    "apps.list": apps_list,
    "home.monitor": monitored,
    "home.seen": looked,
}
