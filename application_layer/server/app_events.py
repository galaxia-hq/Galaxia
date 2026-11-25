"""An app's events as ag registers them: galaxia_interface's manifest says them as plain data, and the host makes ag's
own types of them -- an app's events are ag's, its types ag EventTypes with ag Propertys, and the host's records of each
app ag EventTypes too.

    HOST_PROPERTIES     the properties the host puts on every app event, as ag's Propertys
    HOST_TYPES          the host's records of each app (galaxia_interface's HOST_RECORDS), as ag's EventTypes
    event_type(e)       one of an app's [[events]] as ag registers it: the host's properties first
    event_types(m)      every one of an app's own

Standard library, galaxia_app and ag.ag_interface only."""

from typing import Tuple

from ag.ag_interface import EventType, Property
from galaxia_interface.manifest import HOST_PROPERTIES as _HOST_PROPERTIES
from galaxia_interface.manifest import HOST_RECORDS, EventDef, Manifest

HOST_PROPERTIES = tuple(Property(name, required=required, identifies=identifies)
                        for name, required, identifies in _HOST_PROPERTIES)
HOST_TYPES = tuple(EventType(name, HOST_PROPERTIES) for name in HOST_RECORDS)


def event_type(e: EventDef) -> EventType:
    """One of an app's [[events]] as ag registers it: the host's properties (HOST_PROPERTIES) before its own. A record:
    no policy groups it, so it never reaches a context."""
    return EventType(e.name, HOST_PROPERTIES + tuple(Property(p.name, required=p.required, identifies=p.identifies)
                                                     for p in e.properties))


def event_types(m: Manifest) -> Tuple[EventType, ...]:
    """Its own event types as ag registers them (`event_type`)."""
    return tuple(event_type(e) for e in m.events)
