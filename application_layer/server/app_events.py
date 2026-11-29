"""An app's event types as the host declares them to the log service before their events (events_log.py): plain data
(EventTypeSpec and PropertySpec, the platform's own since step 19 took AgentAPI's `insert`), made of what
galaxia_interface's manifest says. The host's records of each app are declared the same way.

    HOST_PROPERTIES     the properties the host puts on every app event, as PropertySpecs
    HOST_TYPES          the host's records of each app (galaxia_interface's HOST_RECORDS), as EventTypeSpecs
    host_type(name)     one of HOST_TYPES, by its name
    event_type(e)       one of an app's [[events]] as the host declares it: the host's properties first
    event_types(m)      every one of an app's own

Standard library and galaxia_interface only: nothing of ag."""

from dataclasses import dataclass, field
from typing import List, Tuple
from galaxia_interface.manifest import HOST_PROPERTIES as _HOST_PROPERTIES
from galaxia_interface.manifest import HOST_RECORDS, EventDef, Manifest

@dataclass
class PropertySpec:
    """A property an event type's events may carry: its name (letters, digits and _, not starting with a digit); whether
    every event of the type carries it (`required`); whether it is part of what makes an event the same event, with its
    id (`identifies`)."""
    name: str
    required: bool = False
    identifies: bool = False


@dataclass
class EventTypeSpec:
    """An event type as the host declares it before its events (an app's own, its manifest's [[events]]; the host's
    records): its name and its properties."""
    name: str
    properties: List[PropertySpec] = field(default_factory=list)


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
