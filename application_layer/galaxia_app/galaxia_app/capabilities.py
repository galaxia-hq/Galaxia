"""What an app may call, by its manifest's capabilities: checked on every call of the `galaxia` object, whichever way it
came -- the backend's over its connection, the panel's over postMessage -- by the dashboard (its
application_layer/dashboard/apps/capabilities.py calls `check` with what it knows of the instance), and by the fake
Galaxia apps are tested against (testing.py), so a test refuses what the dashboard would.

    check(manifest, call, args, attached=(), side="backend")    raises why the call is refused; None: it may

What each needs, beyond its arguments being those definition.py declares (Invalid) and its `where` (a panel's call is
the panel's alone, a backend's the backend's: Refused):

    agents.send, answer, interrupt     to an agent attached to the instance: message_agents (or message_actors,
                                       which reaches any actor of the group); to any other: message_actors
    agents.start                       message_agents; with attach=False (an actor of the group, not its own):
                                       message_actors
    agents.list, agents.states         all=True (the group's every actor): actors
    agents.state                       of an agent not attached: actors
    agents.transcript                  transcript, of an agent attached to it
    events.read, events.subscribe      types it may read (Manifest.may_read): its own, the context types, the host's
                                       records of it; any other (another app's, the agents' own) named in `reads`
    events.insert                      types it may insert (Manifest.may_insert): its own, and the context types
    the rest                           the capability definition.py names, if any: notices.* notify, docs.* docs,
                                       ui.show message_actors, ui.native_* native_view

Standard library only."""

from typing import Any, Collection, Dict, Optional

from . import definition
from .errors import Invalid, NotFound, Refused

_JSON = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "object": (dict,),
    "array": (list, tuple),
    "bytes": (bytes, bytearray, memoryview),
    "null": (type(None),),
}
#: The arguments the way a call came adds, not the call's own: the instance it is bound to.
CARRIED = ("instance",)


def _has(manifest: Any, capability: str) -> bool:
    return bool(getattr(manifest.capabilities, capability, False))


def _asks(manifest: Any, capability: str) -> str:
    from .manifest import CAPABILITIES                     # (a name's words for the user)
    what = CAPABILITIES.get(capability, capability)
    return f"{manifest.label} does not ask for {what} (capabilities.{capability})"


def arguments(call: "definition.Call", args: Dict[str, Any]) -> None:
    """Invalid unless `args` are the call's: each required one given, none it doesn't take, each of its type."""
    declared = {p.rstrip("?"): (p, t) for p, t in call.params.items()}
    unknown = [k for k in args if k not in declared and k not in CARRIED]
    if unknown:
        raise Invalid(f"{call.name}: takes no {', '.join(sorted(unknown))} (it takes {', '.join(declared) or 'nothing'})")
    for name, (raw, kind) in declared.items():
        if args.get(name) is None:
            if not raw.endswith("?"):
                raise Invalid(f"{call.name}: {name} is required")
            continue
        ok = _JSON.get(kind)
        value = args[name]
        if ok is not None and (not isinstance(value, ok) or (kind in ("integer", "number") and isinstance(value, bool))):
            raise Invalid(f"{call.name}: {name} is {kind}, not {type(value).__name__}")


def check(manifest: Any, call: str, args: Dict[str, Any], attached: Collection[str] = (),
          side: str = definition.BACKEND) -> None:
    """Whether app `manifest` may make `call` with `args` from `side` ("backend" or "panel"), bound to an instance whose
    attached agents are `attached` (module doc): NotFound, no such call; Invalid, not its arguments; Refused, not
    its to make. None: it may."""
    c = definition.CALLS.get(call)
    if c is None:
        raise NotFound(f"{call}: no such call")
    if c.where == definition.PANEL and side != definition.PANEL:
        raise Refused(f"{call}: the panel's alone (galaxia.ui), not the backend's")
    if c.where == definition.BACKEND and side == definition.PANEL:
        raise Refused(f"{call}: the backend's alone, not the panel's")
    arguments(c, args)
    channel = args.get("channel")
    mine = channel in attached
    if call in ("agents.send", "agents.answer", "agents.interrupt"):
        if mine and (_has(manifest, "message_agents") or _has(manifest, "message_actors")):
            return
        if not mine and _has(manifest, "message_actors"):
            return
        raise Refused(_asks(manifest, "message_agents") if mine else
                      f"{channel}: not an agent attached to this {manifest.label}, and {_asks(manifest, 'message_actors')}")
    if call == "agents.start":
        need = "message_agents" if args.get("attach", True) is not False else "message_actors"
        if not _has(manifest, need):
            raise Refused(_asks(manifest, need))
        return
    if call in ("agents.list", "agents.states") and args.get("all") and not _has(manifest, "actors"):
        raise Refused(_asks(manifest, "actors"))
    if call == "agents.state" and not mine and not _has(manifest, "actors"):
        raise Refused(f"{channel}: not an agent attached to this {manifest.label}, and {_asks(manifest, 'actors')}")
    if call == "agents.transcript" and not mine:
        raise Refused(f"{channel}: not an agent attached to this {manifest.label}: only theirs is read")
    if call in ("events.read", "events.subscribe"):
        types = [str(t) for t in args.get("types") or []]
        refused = [t for t in types if not manifest.may_read(t)]
        if refused:
            raise Refused(f"{', '.join(refused)}: not event types {manifest.name} may read (its own, the context "
                          f"types, the host's records of it, and those its capabilities.reads names)")
    if call == "events.insert":
        kinds = [e.get("type") if isinstance(e, dict) else None for e in args.get("events") or []]
        refused = [str(t) for t in kinds if not isinstance(t, str) or not manifest.may_insert(t)]
        if refused:
            raise Refused(f"{', '.join(refused)}: not event types {manifest.name} may insert (its own, declared, or "
                          f"context_stream, environment_update)")
    if c.capability and not _has(manifest, c.capability):
        raise Refused(_asks(manifest, c.capability))


def refusal(manifest: Any, call: str, args: Dict[str, Any], attached: Collection[str] = (),
            side: str = definition.BACKEND) -> Optional[str]:
    """`check`'s refusal in words, None when it may (or the call is not its to refuse but malformed: `check` says)."""
    try:
        check(manifest, call, args, attached, side)
    except Refused as exc:
        return str(exc)
    return None


__all__ = ["check", "refusal", "arguments", "CARRIED"]
