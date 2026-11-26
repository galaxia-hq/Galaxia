"""The page's one stream of the home and the actors it shows (the application's hub wakes it: hub.py).

The home is sent whole once, `home` with `v`, its read's version (the hub's), then as `home-patch` {v, base, changes}:
the changes to it from the read sent before, `base` that one's `v` (application_layer/server/sync: `Version.since`, made once for
every stream at that base). A page that can't make the new home from the one it has reopens the stream, which sends it
whole again."""

import json
import sqlite3
import sys
import threading
import time
from typing import Optional

from agent_layer.api import Refused
from fastapi import APIRouter
from sse_starlette import EventSourceResponse
from starlette.responses import Response

from .. import agent_pane, server, sync
from ..models import Stream
from .common import KEEPALIVE_EVENT, Errors, Events, Parts, blocking, event

router = APIRouter(route_class=Errors)


def pairs(raw: Optional[str]) -> list:
    """A stream's `also`: [[gatherer, channel], ...] as JSON, each a pair of strings; what is not one is left out."""
    try:
        got = json.loads(raw) if raw else []
    except ValueError:
        return []
    if not isinstance(got, list):
        return []
    return [tuple(p) for p in got if isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) for x in p)
            and p[0]][:server.MAX_ALSO]


LEFT = object()                 # a value not read now: the page keeps what it was sent last
signature = agent_pane.signature     # what a stream compares to send only a change (the Chat app's agents.view too)


@router.get("/api/stream", response_model=Stream, response_class=EventSourceResponse,  # the schema's: each event's
            responses={200: {"content": {"text/event-stream": {"schema": {"$ref": "#/components/schemas/Stream"}}}}})   # data
def stream(srv: Parts, gatherer: Optional[str] = None, channel: Optional[str] = None,
           also: Optional[str] = None, chat: bool = True, agent: bool = True) -> Response:
    """Server-sent events, until the page goes: `home` (data.home()) and, with `gatherer` and `channel`, `agent`
    (data.agent(G, C)) and `chat` (what Chat shows of it: chat_view.py's `view`, made from one read) at once -- `chat`
    first, each sent as soon as it is read -- then again each time they change; `chat` also as time alone changes it
    (a send not seen for long), checked every KEEPALIVE.

    Woken by ag's notifications or the fallback check (live.py) -- what the harness's own record of a session says (the
    user writing to it as it works, a question answered in its terminal, Esc) among them, as ag's hook records it --
    and every KEEPALIVE seconds a comment, or `home` if the time alone changed it (Running/Idle). `also` (JSON
    [[G2, C2], ...]): the page's other actors, its other panes, each sent the same way as `actor` {gatherer, channel,
    agent, chat}: one stream for all a page shows, as a browser keeps few open. `chat` false (`chat=0`): no `chat`, nor
    an actor's -- Chat follows its actors itself, through the page's `galaxia` (agents.view); `agent` false (`agent=0`):
    no `agent`, nor an actor's -- the page follows each agent's detail through its `galaxia` (agents.view, `chat` false:
    the Details view's), not read twice. Both false (the page's own): the home alone, no `actor`."""
    others, details = pairs(also), agent
    agents, hub = srv.agent_api, srv.hub                # the application's hub: its changes and the agent layer's
    watch = hub.watch(gatherer, channel, others)
    sent, gone = {}, threading.Event()
    home_sent = None                             # the home's read the page has: its patches are from it

    def agent_of(g: str, c: str) -> dict:
        return agent_pane.detail_of(agents, g, c)

    with_chat = chat

    def chat_of(g: str, c: str) -> dict:
        return agent_pane.chat_of(agents, g, c)

    def home_of(woken: bool):
        """The home's read (sync's `Version`), or LEFT while the dashboard's database stays locked past store.TIMEOUT
        (the application's reads of it, or the agent layer's: its Refused): the page keeps the one it has, and the
        stream reads it again at its next wake, or KEEPALIVE seconds on."""
        try:
            return srv.home_view(woken, versioned=True)
        except (sqlite3.OperationalError, Refused) as exc:
            print(f"dashboard: the home not read now ({exc}); kept as the page has it", file=sys.stderr, flush=True)
            return LEFT

    def home_event(woken: bool) -> Optional[bytes]:
        """The home's event, read: whole first (`home`, with its `v`), then the changes from the read sent last
        (`home-patch`); None if it was not read now, or nothing changed but the time it was read at."""
        nonlocal home_sent
        read = home_of(woken)
        if read is LEFT or read is home_sent:
            return None
        if home_sent is None:
            home_sent = read
            return event("home", {**read.home, "v": read.v})
        changes = read.since(home_sent)
        if sync.quiet(changes):
            return None
        base, home_sent = home_sent, read
        return event("home-patch", {"v": read.v, "base": base.v, "changes": changes})

    def next_events() -> tuple:
        """What to send next, once woken (or KEEPALIVE passed): (woken, [(event, what it is kept as, how it is read)]) --
        the actor's Chat first, then its agent, the other actors and the home last: each sent as soon as it is read, so
        the Chat of an actor just picked, or of a pane just opened beside it, waits for no read of the whole home (every
        actor of every group: the longest read here). The home's is read as its event, kept as nothing here."""
        woken = watch.wake.wait(server.KEEPALIVE)
        if gone.is_set():                        # the page went: nothing more to read for it
            return woken, []
        if woken and (sent or home_sent):        # the stream's first: nothing to wait for
            time.sleep(server.COALESCE)
        home, agent, changed = watch.take()
        out = []
        if with_chat and (agent or not woken) and gatherer and channel is not None:
            out.append(("chat", "chat", lambda: chat_of(gatherer, channel)))
        if details and agent and gatherer and channel is not None:
            out.append(("agent", "agent", lambda: agent_of(gatherer, channel)))
        for i in sorted(changed):
            g, c = others[i]
            if not (with_chat or details):
                continue                         # (nothing of it asked for: the home alone)
            out.append(("actor", ("actor", g, c), lambda g=g, c=c: {
                "gatherer": g, "channel": c, **({"chat": chat_of(g, c)} if with_chat else {}),
                **({"agent": agent_of(g, c)} if details else {})}))
        if home or not woken:                    # unwoken: the time alone may have changed it
            out.append(("home", None, lambda: home_event(woken)))
        return woken, out

    def changed(name: str, kept, value) -> Optional[bytes]:
        """The event to send for a value read: None if it is what was sent last, or was not read now (LEFT)."""
        if value is LEFT:
            return None
        sig = signature(value)
        if sent.get(kept) == sig:
            return None
        sent[kept] = sig
        return event(name, value)

    async def events():
        while True:
            woken, out = await blocking(next_events)
            told = False
            for name, kept, read in out:
                if gone.is_set():
                    break
                value = await blocking(read)
                chunk = value if kept is None else changed(name, kept, value)
                if chunk is not None:
                    told = True
                    yield chunk
            if not told and not woken and not gone.is_set():
                yield KEEPALIVE_EVENT

    def close() -> None:
        """The stream let go: the hub rings it no more, and its wait (in a thread) ends now."""
        gone.set()
        hub.drop(watch)
        watch.wake.set()
    return Events(events(), close=close)
