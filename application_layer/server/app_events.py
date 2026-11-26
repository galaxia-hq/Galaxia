"""An app's event types as the host declares them to ag, by AgentAPI's `insert`: plain data (AgentAPI's EventTypeSpec
and PropertySpec), made of what galaxia_interface's manifest says. An app's events are ag's: ag makes its own types of
these, and the host's records of each app are declared the same way.

    HOST_PROPERTIES     the properties the host puts on every app event, as PropertySpecs
    HOST_TYPES          the host's records of each app (galaxia_interface's HOST_RECORDS), as EventTypeSpecs
    host_type(name)     one of HOST_TYPES, by its name
    event_type(e)       one of an app's [[events]] as the host declares it: the host's properties first
    event_types(m)      every one of an app's own

Standard library, galaxia_interface and AgentAPI's types only: nothing of ag."""

from typing import Tuple

from agent_layer.api import EventTypeSpec, PropertySpec
from galaxia_interface.manifest import HOST_PROPERTIES as _HOST_PROPERTIES
from galaxia_interface.manifest import HOST_RECORDS, EventDef, Manifest

HOST_PROPERTIES: Tuple[PropertySpec, ...] = tuple(PropertySpec(name, required=required, identifies=identifies)
                                                  for name, required, identifies in _HOST_PROPERTIES)
HOST_TYPES: Tuple[EventTypeSpec, ...] = tuple(EventTypeSpec(name, list(HOST_PROPERTIES)) for name in HOST_RECORDS)


def host_type(name: str) -> EventTypeSpec:
    """The host's record `name` (one of HOST_RECORDS) as the host declares it. KeyError: not one."""
    for t in HOST_TYPES:
        if t.name == name:
            return t
    raise KeyError(name)


def event_type(e: EventDef) -> EventTypeSpec:
    """One of an app's [[events]] as the host declares it: the host's properties (HOST_PROPERTIES) before its own. A
    record: no policy groups it, so it never reaches a context."""
    return EventTypeSpec(e.name, [*HOST_PROPERTIES, *(PropertySpec(p.name, required=p.required, identifies=p.identifies)
                                                      for p in e.properties)])


def event_types(m: Manifest) -> Tuple[EventTypeSpec, ...]:
    """Its own event types as the host declares them (`event_type`)."""
    return tuple(event_type(e) for e in m.events)
