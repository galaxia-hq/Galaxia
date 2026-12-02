"""The application's hub: what the page's streams (api/stream.py) and the apps' subscriptions (app_host.py's `rung`)
wait on, rung by the application's own changes -- the reader's choices, an app's notifications -- and
by the agent layer's, which come as its `rings` feed brings them (AgentAPI's transitional `rings`). Nothing of the agent
layer's own hub crosses to here: each of its changes comes as a plain value, what group or agent changed with the
version it changed at.

    Watch          one open stream: what it shows -- the home, the actor picked, the page's other actors -- and what
                   of it changed since it last looked
    Hub            the open streams; `ring` marks those a change concerns and wakes them, counts it (`version`: the
                   home one read serves every stream until the next) and tells its listeners (`listen`: the apps' host)
    AgentChanges   the agent layer's changes, rung on a Hub as they come, from a thread of its own until the feed ends
                   (the agent layer shut down); `seen`, the version of the last one rung, and `caught_up(v)`, a wait
                   until it is `v` or later
    LogChanges     the log service's `follow` (galaxia/core/log/service.py), where the home runs one: each commit's
                   events told to the hub's listeners -- the apps' host, its subscriptions read again -- as they are
                   stored, whoever stored them (the agent layer no longer in between); then the agent layer's changes
                   ring the streams alone
"""

import sys
import threading
from typing import Callable, Optional

from galaxia.agents.service import where


def gatherer_key(gatherer: Optional[str]) -> str:
    """The gatherer's directory name, as ag names it (a change names the gatherer as it was given)."""
    return where.group_key(gatherer or "")


class Watch:
    """One open stream: what it shows -- the home, the actor picked (`gatherer`, `channel`), and the page's other actors
    (`also`: [(gatherer, channel)], its other panes) -- and what has changed since it last looked."""

    def __init__(self, gatherer: Optional[str], channel: Optional[str], also=()):
        self.gatherer = gatherer_key(gatherer) if gatherer else None
        self.channel = channel
        self.also = [(gatherer_key(g), c) for g, c in also]
        self.wake = threading.Event()
        self.home = self.agent = True               # a new stream sends them all at once
        self.others = set(range(len(self.also)))
        self.wake.set()

    def take(self):
        """(home changed, agent changed, which of `also` changed: their indexes) since the last take, cleared."""
        self.wake.clear()
        got = self.home, self.agent, self.others
        self.home, self.agent, self.others = False, False, set()
        return got


class Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.watches = set()
        self.version = 0                            # the home's changes rung: one more each
        self.listeners: list = []                   # each told the gatherer of every change (`listen`)
        self.follows_log = False                    # the listeners told of events by the log service's feed (LogChanges)

    def listen(self, fn: Callable[[Optional[str]], None]) -> None:
        """`fn(gatherer)` on every change rung of a group's records (None: any group): the apps' host follows its
        instances' events so."""
        self.listeners.append(fn)

    def watch(self, gatherer: Optional[str], channel: Optional[str], also=()) -> Watch:
        w = Watch(gatherer, channel, also)
        with self.lock:
            self.watches.add(w)
        return w

    def drop(self, w: Watch) -> None:
        with self.lock:
            self.watches.discard(w)

    def shown(self) -> set:
        """The actors the open streams show: {(gatherer, channel)}, the gatherer as ag names its directory."""
        with self.lock:
            watches = list(self.watches)
        picked = {(w.gatherer, w.channel) for w in watches if w.gatherer and w.channel}
        return picked | {a for w in watches for a in w.also}

    def tell(self, gatherer: Optional[str]) -> None:
        """The listeners alone told that `gatherer`'s events changed (None: any group's): LogChanges'."""
        g = gatherer_key(gatherer) if gatherer else None
        for fn in self.listeners:
            fn(g)

    def ring(self, gatherer: Optional[str], channel: Optional[str] = None, what: str = "",
             tell: bool = True) -> None:
        """Something of `gatherer` changed (None: unknown, every gatherer), for `channel` (None: unknown, every
        channel): every stream's home, and the streams watching it. `what` "list": a change no actor need be read again
        for -- what the home shows besides its actors' data (sessions started here, what the reader hid or saved), or
        actors the agent layer read already; "llm": the call log, which the home does not show (not counted); "file",
        what ag wrote ("events", ...) or "": a change of the group's records, which its listeners are told of too."""
        g = gatherer_key(gatherer) if gatherer else None
        concerns = lambda wg, wc: (g is None or g == wg) and (channel is None or channel == wc)   # noqa: E731
        if what not in ("llm", "list") and tell:
            for fn in self.listeners:
                fn(g)
        with self.lock:
            watches = list(self.watches)
            if what != "llm":
                self.version += 1
        for w in watches:
            w.home = True
            if w.gatherer is not None and concerns(w.gatherer, w.channel):
                w.agent = True
            w.others.update(i for i, (wg, wc) in enumerate(w.also) if concerns(wg, wc))
            w.wake.set()


class AgentChanges:
    """The agent layer's changes (AgentAPI's `rings`, from version `since`: 0, all it rang), each rung on `hub` as it
    comes, from a thread of its own until the feed ends -- the agent layer shut down -- or fails (said on stderr)."""

    def __init__(self, hub: Hub, agents, since: int = 0):
        self.hub, self.agents = hub, agents
        self.seen = since
        self._more = threading.Condition()
        self.thread = threading.Thread(target=self._run, args=(since,), name="ag-agent-changes", daemon=True)
        self.thread.start()

    def _run(self, since: int) -> None:
        try:
            for ring in self.agents.rings(since):
                self.hub.ring(ring.group, ring.agent, ring.what, tell=not self.hub.follows_log)
                with self._more:
                    self.seen = ring.v
                    self._more.notify_all()
        except Exception as exc:  # noqa: BLE001 - the page then learns of the agents' changes at its keep-alive only
            print(f"platform: the agent layer's changes no longer followed: {exc!r}", file=sys.stderr, flush=True)

    def caught_up(self, version: int, timeout: float = 5.0) -> bool:
        """Whether the agent layer's changes up to `version` were rung here, waiting `timeout` seconds at most."""
        with self._more:
            return self._more.wait_for(lambda: self.seen >= version, timeout)


class LogChanges:
    """The log service's feed of the home `home` (module doc), told on `hub` until `close()`: each commit's new, revived
    and withdrawn events of a group (its writer's tag) told to the hub's listeners; followed again whenever the service
    restarts, every group told once then (what was written meanwhile)."""

    def __init__(self, hub: Hub, home: str):
        from galaxia.core import home as homes
        from galaxia.core.clients import log as log_client
        self.hub = hub
        self.lost = False
        hub.follows_log = True
        self.feed = log_client.follow(homes.log_socket(home), self._change, self._lost)

    def _change(self, c: dict) -> None:
        if self.lost:
            self.lost = False
            self.hub.tell(None)
        if c.get("kind") in ("rows", "revived", "withdrawn"):
            tag = c.get("tag") if isinstance(c.get("tag"), dict) else {}
            self.hub.tell(tag.get("gatherer") if isinstance(tag.get("gatherer"), str) else None)

    def _lost(self, why: str) -> None:
        if not self.lost:
            print(f"platform: the log service's feed ended ({why}): followed again as it answers", file=sys.stderr,
                  flush=True)
        self.lost = True

    def close(self) -> None:
        self.feed.close()
        self.hub.follows_log = False
